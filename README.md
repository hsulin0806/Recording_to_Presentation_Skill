# Recording to Presentation｜會議錄音轉簡報

提供錄音，由 Agent 依原音證據整理主管／PM 與 RD 可共用的繁體中文摘要與簡報，並保留可回聽的逐字稿。**先看網頁、同時提供 Markdown；不預先產生 Word 或 PowerPoint。**

## 給使用者

安裝後，附上錄音並說 **「幫我處理這錄音檔」** 即可開始互動，不必輸入 Skill 名稱。Agent 先確認來源、處理位置、輸出及裝置偏好。可補充「只看主管要決定的事」或「這次只用 CPU」；確認後單獨回覆 `執行` 才開始。自動模式只嘗試本機已配置的 GPU，不會為了加速自動上傳音檔或安裝驅動。見[互動範例](recording-to-presentation/references/interactive.md)。預設一場會議一個輸出資料夾，內有六個檔案。完整交付時，請一起複製六檔以保留跨頁連結。若指定「只要摘要」，只會收到 `summary.md` 和 `summary.html`；兩檔保留可讀時間戳，不連結或內嵌逐字稿、投影片，聊天也只顯示摘要。

| 檔案 | 用法 |
|---|---|
| `summary.html` / `.md` | 一頁篇幅說明決議、提案、待辦與未決事項；時間戳可定位原文。 |
| `slides.html` / `.md` | 結論式標題與逐頁重點，可投影，附講稿、技術限制與回聽依據。 |
| `transcript.html` / `.md` | 分說話者起訖時間及全文。在網頁自行選取本機原音後可點時間戳播放；不附音檔也可閱讀。 |

三份 HTML 直接以瀏覽器開啟，不需放上網站。若已看過特定版本，可另外要求「只把此版簡報匯出為 PowerPoint」或「只把摘要匯出為 Word」。這是後續、獨立的 Agent 操作，閱讀或渲染網頁不會建立 Office 檔。若執行 Office 匯出需另備相容工具。

## v1.1.0 實測範圍

- **Intel／RTX A5000：** 已驗證短檔與約 30 分鐘長檔的 CPU、CUDA 轉錄。
- **Jetson Orin Nano Super：** 已驗證短檔 CPU 轉錄與六檔輸出。現有套件無 CUDA 支援，實測回退 CPU；長檔因當時記憶體不足以符合測試安全門檻而未啟動。

詳見[測試條件、數據與限制](recording-to-presentation/references/linux-validation.md)。

## Installation / 使用於其他 Agent

1. 下載此私人儲存庫（需讀取權限），或取得使用者提供的 ZIP 並解壓。只分送 Skill，不分送私有會議或模型。
2. 把 `recording-to-presentation` **整個資料夾**放入該 Agent 支援的 skills 目錄。不要只複製 `SKILL.md`；Hermes 可安裝在使用中 profile 的 `skills/` 下。非原生支援者，直接要求 Agent 閱讀該檔並依指示操作。未實測的平台不保證相容。
3. 先看 [音訊環境說明](recording-to-presentation/references/audio.md)，備妥獨立的本機語音／說話者模型與其必要套件；不會把音檔上傳轉錄。完整離線解讀還需要使用本機的文字 Agent，使用雲端文字 Agent 時逐字稿會提供給該 Agent。
4. 準備好本機模型後，先用短錄音試跑。不需要音訊模型也可使用下列**完全虛構**的文字範例驗證輸出層。請使用尚不存在的輸出路徑：

```sh
cd recording-to-presentation
python scripts/render.py templates/transcript.json templates/review.json ../demo-bundle
```

只需單一項目時，在指令末尾加上 `--only summary`、`--only slides` 或 `--only transcript`，並指定尚不存在的輸出資料夾。

開啟 `../demo-bundle/summary.html`。範例重點是「提案已否決、無負責人及期限」，不是決議上線。範例逐字稿只是格式示例，並非某場真實會議紀錄。

## Agent workflow

Local audio → timed transcript JSON → **agent reads all segments and checks claims** → reviewed JSON → HTML + Markdown. See [the skill](recording-to-presentation/SKILL.md), [input contract](recording-to-presentation/references/contract.md), [editorial checks](recording-to-presentation/references/editorial.md), [optional Office](recording-to-presentation/references/office.md). Scripts do not invent an approved decision, owner or date; validation of a citation's existence does not prove it supports a claim. Handle changes and uncertainty explicitly. Do not publish meeting data to this repository. No remote publishing is necessary for generating or reading reports.
