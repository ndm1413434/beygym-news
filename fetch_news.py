#!/usr/bin/env python3
"""BEYBLADE X 官方最新消息 → docs/news.json

由 GitHub Actions 定時執行（見 .github/workflows/news.yml），只用 Python 標準函式庫。
來源：
  1. 官網新聞（beyblade.takaratomy.co.jp/beyblade-x/news/newsYYMMDD.html 這種網址）
  2. 官方 YouTube「BEYTUBE」頻道的 RSS
可選：設定 GEMINI_API_KEY（或 ANTHROPIC_API_KEY）時，把日文標題翻成繁體中文並寫一句摘要。

只存標題、日期、分類、連結、自己寫的短摘要；不轉貼全文、不下載官方圖片。
"""
import html
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "news.json")
UA = "Mozilla/5.0 (compatible; BeyGymNewsBot/1.0; +https://github.com)"
MAX_ITEMS = 120

OFFICIAL_BASE = "https://beyblade.takaratomy.co.jp"
OFFICIAL_PAGES = [
    OFFICIAL_BASE + "/beyblade-x/news/",
    OFFICIAL_BASE + "/beyblade-x/",
    OFFICIAL_BASE + "/",
]
NEWS_HREF = re.compile(r'<a\b[^>]*href="([^"]*?/beyblade-x/news/news(\d{6})(?:_(\d+))?\.html)"[^>]*>(.*?)</a>', re.S | re.I)

YT_HANDLE = "https://www.youtube.com/@BEYBLADEOfficialYouTube"
YT_CHANNEL_ID = os.environ.get("YT_CHANNEL_ID", "")   # 找不到時可以手動指定 UCxxxx
YT_MAX = 15


def get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ja,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        cs = r.headers.get_content_charset() or "utf-8"
    try:
        return raw.decode(cs, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def clean(s):
    s = re.sub(r"<(script|style)\b.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


# ---------- 分類 ----------
CODE = re.compile(r"\b([BUC]X-\d{1,3})\b")
CATS = [
    ("新品", ["発売", "新商品", "スターター", "ブースター", "セット", "ラインナップ", "予約", "抽選", "限定", "release", "Starter", "Booster"]),
    ("大會", ["大会", "チャンピオンシップ", "CHAMPIONSHIP", "GP", "バトル", "トーナメント", "エントリー", "G1", "G2", "G3", "公認大会"]),
    ("動畫", ["アニメ", "放送", "配信", "エピソード", "話"]),
    ("活動", ["イベント", "キャンペーン", "コラボ", "展示", "ストア", "ショップ"]),
]


def classify(title, source):
    if CODE.search(title):
        return "新品"
    for cat, kws in CATS:
        if any(k.lower() in title.lower() for k in kws):
            return cat
    return "影片" if source == "YouTube" else "其他"


# ---------- 官網 ----------
def official():
    items, seen = [], set()
    for page in OFFICIAL_PAGES:
        try:
            body = get(page)
        except Exception as e:
            print("官網讀取失敗", page, e, file=sys.stderr)
            continue
        for href, ymd, sub, inner in NEWS_HREF.findall(body):
            url = urllib.request.urljoin(page, href).split("#")[0]
            if url in seen:
                continue
            title = clean(inner)
            # 連結文字裡常混著日期，例如「2026.07.10 ○○○」
            title = re.sub(r"^\d{4}[./]\d{1,2}[./]\d{1,2}\s*", "", title).strip()
            if len(title) < 4:
                continue   # 「詳しくはこちら」之類的短連結先跳過，之後有完整標題的連結會補上
            seen.add(url)
            d = "20%s-%s-%s" % (ymd[0:2], ymd[2:4], ymd[4:6])
            items.append({"id": "web:" + ymd + ("_" + sub if sub else ""), "date": d, "source": "官網", "title": title, "url": url})
        if items:
            break   # 第一個有抓到新聞的頁面就夠了
    return items


# ---------- YouTube ----------
def yt_channel_id():
    if YT_CHANNEL_ID:
        return YT_CHANNEL_ID
    body = get(YT_HANDLE)
    for pat in (r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"', r'"channelId":"(UC[\w-]{22})"', r'"externalId":"(UC[\w-]{22})"'):
        m = re.search(pat, body)
        if m:
            return m.group(1)
    raise RuntimeError("找不到 YouTube 頻道 ID")


def youtube():
    try:
        cid = yt_channel_id()
        xml = get("https://www.youtube.com/feeds/videos.xml?channel_id=" + cid)
    except Exception as e:
        print("YouTube 讀取失敗", e, file=sys.stderr)
        return []
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    root = ET.fromstring(xml)
    items = []
    for en in root.findall("a:entry", ns)[:YT_MAX]:
        vid = en.findtext("yt:videoId", "", ns)
        title = (en.findtext("a:title", "", ns) or "").strip()
        pub = (en.findtext("a:published", "", ns) or "")[:10]
        if not vid or not title:
            continue
        items.append({"id": "yt:" + vid, "date": pub, "source": "YouTube", "title": title, "url": "https://www.youtube.com/watch?v=" + vid})
    return items


# ---------- 翻譯（可選） ----------
# GEMINI_API_KEY（Google AI Studio，有免費額度）優先；沒有的話用 ANTHROPIC_API_KEY；都沒有就不翻譯
PROMPT = ("以下是 BEYBLADE X 官方新聞或影片的標題（多為日文）。請逐行翻成自然的繁體中文（台灣用語），"
          "陀螺名稱保留官方英文或日文型號（例如 BX-01、3-60F）。\n"
          "只輸出 JSON 陣列，每個元素 {\"i\":編號,\"zh\":\"中文標題\",\"sum\":\"20 字內的一句說明\"}。\n\n")


def post_json(url, body, headers, timeout=90):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=dict(headers, **{"content-type": "application/json"}))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def ask_gemini(key, prompt):
    model = os.environ.get("NEWS_MODEL") or "gemini-flash-lite-latest"
    res = post_json("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % model,
                    {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}},
                    {"x-goog-api-key": key})
    return "".join(p.get("text", "") for p in res["candidates"][0]["content"]["parts"])


def ask_claude(key, prompt):
    model = os.environ.get("NEWS_MODEL") or "claude-haiku-5-5"
    res = post_json("https://api.anthropic.com/v1/messages",
                    {"model": model, "max_tokens": 4000, "messages": [{"role": "user", "content": prompt}]},
                    {"x-api-key": key, "anthropic-version": "2023-06-01"})
    return res["content"][0]["text"]


def translate(items):
    gkey, akey = os.environ.get("GEMINI_API_KEY"), os.environ.get("ANTHROPIC_API_KEY")
    todo = [it for it in items if "zh" not in it]
    if not (gkey or akey) or not todo:
        return
    print("翻譯 %d 則（%s）" % (len(todo), "Gemini" if gkey else "Claude"))
    for i in range(0, len(todo), 20):
        if i > 0:
            time.sleep(6)   # 免費額度每分鐘次數有限，慢慢送
        batch = todo[i:i + 20]
        lines = "\n".join("%d\t%s" % (k, it["title"]) for k, it in enumerate(batch))
        try:
            text = ask_gemini(gkey, PROMPT + lines) if gkey else ask_claude(akey, PROMPT + lines)
            arr = json.loads(text[text.index("["):text.rindex("]") + 1])
            for o in arr:
                k = int(o["i"])
                if 0 <= k < len(batch):
                    batch[k]["zh"] = str(o.get("zh", "")).strip()
                    if o.get("sum"):
                        batch[k]["summary"] = str(o["sum"]).strip()
        except Exception as e:
            print("翻譯失敗", e, file=sys.stderr)


def main():
    old = {"items": []}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
    byid = {it["id"]: it for it in old.get("items", [])}
    fresh = official() + youtube()
    print("官網 %d 則、YouTube %d 則" % (sum(1 for x in fresh if x["source"] == "官網"), sum(1 for x in fresh if x["source"] == "YouTube")))
    added = 0
    for it in fresh:
        codes = sorted(set(CODE.findall(it["title"])))
        it["cat"] = classify(it["title"], it["source"])
        if codes:
            it["codes"] = codes
        if it["id"] in byid:
            keep = byid[it["id"]]
            for k in ("zh", "summary"):        # 保留之前翻好的內容
                if k in keep and keep.get("title") == it["title"]:
                    it[k] = keep[k]
            it["first"] = keep.get("first", it["date"])
        else:
            it["first"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
            added += 1
        byid[it["id"]] = it
    items = sorted(byid.values(), key=lambda x: (x.get("date", ""), x.get("first", "")), reverse=True)[:MAX_ITEMS]
    translate(items)
    if added == 0 and old.get("items") == items:
        print("沒有新消息")
        return
    out = {"version": 1, "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "items": items}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("新增 %d 則，共 %d 則" % (added, len(items)))


if __name__ == "__main__":
    main()
