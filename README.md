# Recording to Presentation｜會議錄音轉簡報

提供錄音，由 Agent 依原音證據整理主管／PM 與 RD 可共用的繁體中文摘要與簡報，並保留可回聽的逐字稿。**先看網頁、同時提供 Markdown；不預先產生 Word 或 PowerPoint。**

## 給使用者

安裝後將錄音交給 Agent，說「請做會議摘要和逐頁簡報」。預設一場會議一個輸出資料夾，內有六個檔案。將整個資料夾一起複製，跨頁時間戳連結才會有效。

| 檔案 | 用法 |
|---|---|
| `summary.html` / `.md` | 一頁篇幅說明決議、提案、待辦與未決事項；時間戳可定位原文。 |
| `slides.html` / `.md` | 結論式標題與逐頁重點，可投影，附講稿、技術限制與回聽依據。 |
| `transcript.html` / `.md` | 分說話者起訖時間及全文。在網頁自行選取本機原音後可點時間戳播放；不附音檔也可閱讀。 |

三份 HTML 直接以瀏覽器開啟，不需放上網站。若已看過特定版本，可另外要求「只把此版簡報匯出為 PowerPoint」或「只把摘要匯出為 Word」。這是後續、獨立的 Agent 操作，閱讀或渲染網頁不會建立 Office 檔。若執行 Office 匯出需另備相容工具。

## Installation / 使用於其他 Agent

1. 下載此私人儲存庫（需讀取權限），或取得使用者提供的 ZIP 並解壓。只分送 Skill，不分送私有會議或模型。
2. 把 `recording-to-presentation` **整個資料夾**放入該 Agent 支援的 skills 目錄。不要只複製 `SKILL.md`；Hermes 可安裝在使用中 profile 的 `skills/` 下。非原生支援者，直接要求 Agent 閱讀該檔並依指示操作。未實測的平台不保證相容。
3. 先看 [音訊環境說明](recording-to-presentation/references/audio.md)，備妥獨立的本機語音／說話者模型與其必要套件；不會把音檔上傳轉錄。完整離線解讀還需要使用本機的文字 Agent，使用雲端文字 Agent 時逐字稿會提供給該 Agent。
4. 準備好本機模型後，先用短錄音試跑。不需要音訊模型也可使用下列**完全虛構**的文字範例驗證輸出層。請使用尚不存在的輸出路徑：

```sh
cd recording-to-presentation
python scripts/render.py templates/transcript.json templates/review.json ../demo-bundle
```

開啟 `../demo-bundle/summary.html`。範例重點是「提案已否決、無負責人及期限」，不是決議上線。範例逐字稿只是格式示例，並非某場真實會議紀錄。

## Agent workflow

Local audio → timed transcript JSON → **agent reads all segments and checks claims** → reviewed JSON → HTML + Markdown. See [the skill](recording-to-presentation/SKILL.md), [input contract](recording-to-presentation/references/contract.md), [editorial checks](recording-to-presentation/references/editorial.md), [optional Office](recording-to-presentation/references/office.md). Scripts do not invent an approved decision, owner or date; validation of a citation's existence does not prove it supports a claim. Handle changes and uncertainty explicitly. Do not publish meeting data to this repository. No remote publishing is necessary for generating or reading reports.
