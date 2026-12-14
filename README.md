# Recording to Presentation｜錄音內容整理與呈現

**v1.4.0 候選版**：以 [Faster-Whisper Medium 本機轉錄](recording-to-presentation/references/whisper-quality.md) 處理新錄音，加入音量正規化、語音偵測、分段重試與待核稿保存。保留原有講者分離及離線簡報。

**v1.3.1：會議預設交付會議紀錄；逐頁重點回顧會中討論，不是另擬的上台大綱。** 預設仍交付一份離線 HTML。課程、訪談、腦力激盪及混合型錄音按內容組織，不套用會議模板。

## 給使用者

附上錄音並說「幫我處理這錄音檔」即可開始。Agent 先確認輸入、處理位置、讀者、輸出和裝置偏好，提出範圍後，等你單獨回覆 `執行` 才開始。已提供時間戳逐字稿就跳過語音轉錄。不會自動上傳原音、改驅動或安裝軟體。

預設成果是 **一份可直接以瀏覽器開啟的離線 `review.html`**：
- 先以概述與主題正文說明背景、原因、過程、例子與最後狀態。
- 依據預設折疊，需要確認時展開並在同檔跳到時間戳。
- 摘要、適合時的簡報及完整逐字稿接在正文後，不需多檔並置或解壓。
- 可搜尋逐字稿、切換逐頁簡報；自行選取本機音訊後可依時間戳播放，不內嵌或上傳原音。
- 沒有 JavaScript 仍可閱讀正文、全部簡報與原文；搜尋與音訊定位需 JavaScript。

若只要摘要、正文、簡報或逐字稿，使用對應限定範圍：只交該項 HTML/Markdown 兩檔，沒有暗藏被排除的內容。Word／PowerPoint 仍是看過網頁、另外指定格式後的獨立操作，不因開啟 HTML 而產生。

## v1.3.1 更新

逐頁重點以白話說明會議談了什麼，交付時用一句話說明用途。即使會議正在檢討簡報，也先記錄與會者的建議和已確認的決定；只有使用者明確要求安排上台順序時，才製作「建議簡報大綱」，並標明是整理者的建議。本次不變更播放器、資料格式或匯出方式。

## v1.3.0 更新

- **會議結果優先**：可略過會名、日期等基本資料；首頁先說結論，區分會中建議、正式決議與已承接工作。「未確認」不寫成「沒有」。
- **來源預設收合**：完整網頁可在同一處展開關鍵發言、後段澄清或辨識缺口，再跳到逐字稿。只交摘要等限定輸出不會帶出新增原文節錄。完整 HTML 含逐字稿，轉傳時也會一起分享。
- **導覽直接說明簡報用途**：`deck_title` 同時用於頁首導覽與簡報區標題；舊稿未指定仍顯示「簡報」。每頁不用展開備註也應讀得懂，空備註不顯示，頁數不固定。
- **既有輸出相容**：維持單檔、`--only` 與 `--layout split` 介面；不需重新轉錄或更換模型。

## 整理標準

- 讀完全部原文，合併分散的同題問答，把碎句整理成完整意思，而非縮短逐字稿。
- 按內容選章節：課程保留觀念、推理與例子；訪談保留情境及不同觀點；腦力激盪區分提議、疑慮和否決。沒有行動項目就不補造。
- 對陌生讀者解釋必要術語；額外背景、假設例子和整理者建議要明標，不能偽裝成錄音事實。
- 保留重要數字、限制、後段修正與辨識缺口；不把提案寫成決議、希望寫成已完成、單次訪談寫成普遍結論。
- 正文引用已審閱的 claims，claims 引用真實 segment IDs。**有效引用不等於語意正確**，Agent 仍須逐項審閱，renderer 不會自行理解或總結錄音。

詳見[整理規則](recording-to-presentation/references/editorial.md)、[資料契約](recording-to-presentation/references/contract.md)與[互動流程](recording-to-presentation/references/interactive.md)。

## 安裝與完全虛構的格式示例

下載有權讀取的儲存庫，把 `recording-to-presentation` **整個資料夾**放入你的 Agent 支援的 skills 目錄，不要只複製 `SKILL.md`。沒有原生 skill 支援時，可要求 Agent 閱讀該檔。未測平台不保證相容。

先用不需音訊模型的虛構示例驗證輸出層；目標資料夾必須不存在：

```sh
cd recording-to-presentation
python scripts/render.py templates/transcript.json templates/review.json ../demo-bundle
```

開啟 `../demo-bundle/review.html`。此例為虛構的「週五上線提案被否決」，不是任何真實會議，也不是同意上線。

限定輸出可在命令末尾加入：
- `--only reading`：`reading.html`、`reading.md`，完整正文。
- `--only summary`：`summary.html`、`summary.md`。
- `--only slides`：`slides.html`、`slides.md`。
- `--only transcript`：`transcript.html`、`transcript.md`。

沒有交付逐字稿時，引用顯示可讀時間戳，不連到不存在的頁面。

## 從 v1.1 升級：預設輸出改變

v1.1 預設六檔；v1.2 預設只有 `review.html`，新 review 必須提供 `reading` 正文。需要原六檔的腳本應明確加上：

```sh
python scripts/render.py TRANSCRIPT.json REVIEW.json NEW_OUTPUT_DIR --layout split
```

這會產生 summary/slides/transcript 各 HTML/Markdown，**不包含新正文**。舊 review JSON 仍可渲染，但會標示「舊格式：未提供整理正文」，不會自動捏造文章。`--only` 的精確兩檔交付與不覆寫舊成果的規則不變。

## 本機音訊與隱私

語音辨識需要獨立 runtime、本機模型與相容依賴，依[音訊環境](recording-to-presentation/references/audio.md)準備；本版沒有更換 ASR 模型或新增推論依賴。自動裝置模式先用短段實際語音驗證，CPU 回退須符合核准範圍。

本機轉錄不等於全部離線：使用雲端文字 Agent 時，逐字稿會交給該 Agent。完整離線還需使用本機文字 Agent。原音、逐字稿、review JSON、模型、日誌、憑證及瀏覽器 profile 都不得提交到此儲存庫。HTML 僅呈現核准範圍的內容，並不隱含對外發布授權。

## 測試與已知限制

在儲存庫根目錄執行，不需下載模型：

```sh
python -B -m unittest discover -s tests -p 'test_*.py' -v
python -B recording-to-presentation/scripts/test_render.py -v
```

第二組預設跳過 4 項選用瀏覽器測試。有已安裝的 Firefox/geckodriver 時，可設定執行檔位置並執行：

```sh
RUN_BROWSER_TESTS=1 python -B recording-to-presentation/scripts/test_render.py -v
```

非 PATH 位置可透過 `GECKODRIVER`、`FIREFOX_BINARY` 指定；暫存尊重 `TMPDIR`。不會為測試自動安裝瀏覽器。測試包含明標虛構的講課、訪談、腦力激盪與混合內容、契約驗證、狀態保留、HTML/Markdown 逃逸、CSP、防覆寫、限定輸出與單檔互動。

上述測試驗證交付格式與互動，不會重新執行模型轉錄或量測 GPU 效能。

手寫案例通過不代表對未知錄音的歸納能力、ASR 正確率或真人閱讀理解已驗證。Firefox 的關閉回覆偶有 Marionette decode 警告；測試僅在另外確認瀏覽器程序已退出時接受並保留警告。未宣稱實機手機、Safari 或聊天平台內建預覽相容。先前 v1.1 的硬體轉錄數據仍保留於[歷史實測紀錄](recording-to-presentation/references/linux-validation.md)，不是 v1.2 重新跑過的 benchmark。
