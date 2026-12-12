# BeyGym 最新消息（news feed）

GitHub Actions 每 6 小時抓一次 BEYBLADE X 官方消息，整理成 `docs/news.json`，用 GitHub Pages 免費公開。遊戲啟動時讀這個 JSON，首頁「最新情報」顯示。

來源：官網新聞（beyblade.takaratomy.co.jp/beyblade-x/news/…）、官方 YouTube「BEYTUBE」的 RSS。
只存標題、日期、分類、連結和短摘要，不轉貼全文、不存官方圖片。

## 第一次設定（約 5 分鐘）

1. 在 GitHub 建一個 **Public** repo（這個 repo 就是 `ndm1413434/beygym-news`；GitHub Pages 免費版需要 Public）。
2. 放上 `fetch_news.py`、`.github/workflows/news.yml`、`.gitignore`、`README.md`。
3. repo → **Settings → Pages**：Source 選「Deploy from a branch」，Branch 選 `main`、資料夾 `/docs` → Save。
   網址會是 `https://ndm1413434.github.io/beygym-news/news.json`。
4. repo → **Actions** → 「BEYBLADE X 最新消息」→ **Run workflow**，先手動跑一次，確認 `docs/news.json` 有更新。
5. 把第 3 步的網址填進 `Assets/Scripts/BattleManagerNews.cs` 的 `NewsFeedUrl`，重新輸出 Xcode。

## 選填：自動翻成繁體中文

repo → Settings → Secrets and variables → Actions → New repository secret：
名稱 `ANTHROPIC_API_KEY`，值是 Anthropic API 金鑰。每則新消息只翻一次，費用很低。

或改用 **Gemini（有免費額度）**：名稱 `GEMINI_API_KEY`，值是 Google AI Studio 建立的 API 金鑰。兩個都設的話用 Gemini。
想換模型可在 Variables 分頁新增 `NEWS_MODEL`（Gemini 預設 `gemini-flash-lite-latest`，Claude 預設 `claude-haiku-5-5`）。

## 選填：YouTube 頻道 ID

腳本會自己從 `@BEYBLADEOfficialYouTube` 找頻道 ID。如果 Actions 的紀錄出現「找不到 YouTube 頻道 ID」，
到 Settings → Secrets and variables → Actions → **Variables** 新增 `YT_CHANNEL_ID`（UC 開頭那串）。

## news.json 格式

```json
{ "version": 1, "updated": "2026-12-12T14:00:00Z",
  "items": [ { "id": "web:260710", "date": "2026-07-10", "source": "官網", "cat": "新品",
               "title": "日文原標題", "zh": "中文標題（有翻譯才有）", "summary": "一句說明（有翻譯才有）",
               "codes": ["CX-00"], "url": "https://…", "first": "第一次抓到的時間" } ] }
```

## 官網改版時

只要改 `fetch_news.py` 裡的 `OFFICIAL_PAGES` / `NEWS_HREF`，推上去就好，不用重新送審 App。
