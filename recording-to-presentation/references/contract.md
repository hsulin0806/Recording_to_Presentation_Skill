# Agent handoff: transcript + reviewed content

Two private UTF-8 JSON inputs, authored outside the skill/publishable repository. Timed transcript IDs must be stable and unique; numeric start/end are seconds from the recording, never invented. The renderer makes no external model call. Valid references prove targets exist, not that prose is true.

## Existing fields (backward compatible)
Transcript: `{ "title":"...", "segments":[{"id":"s1","start":0.2,"end":2.1,"speaker":"說話者未確認","text":"..."}] }`.

Review: `{ "title":"...", "claims":[{"id":"c1","kind":"proposal","text":"...","refs":["s1"],"owner":null,"due":null}],"summary":["c1"],"slides":[{"title":"...","claims":["c1"],"notes":"...","rd":"..."}] }`.

Optional review-level `deck_title` (string) names the deck in navigation and the standalone section heading; missing or whitespace-only retains 「簡報」. Anchors and filenames are unchanged. `notes` and `rd` remain strings; blank notes produce no panel or Markdown label.

Kinds: decision, proposal, rejected, open, action, recommendation, context. Claims require supporting segment IDs. Cite both original and superseding remarks when relevant. Unknown owner/due stay null in data and prose. Empty slides are valid when no presentation is appropriate. The `rd` field is retained for compatibility; it may be empty or hold explicitly labeled audience-specific limitations, not invented engineering detail.

## 可選關鍵節錄：不改舊稿或限定交付
`claim.excerpts` 是整理者挑選的有序清單，例如 `[{"role":"earlier","refs":["s2","s3"]},{"role":"clarification","refs":["s9"]}]`。role 限 key（關鍵發言）、earlier、clarification、gap。只填角色和來源 ID，不另抄或修正引文。每組必須是該 claim 原 refs 中、在逐字稿相鄰且依序的完整片段；跨組不可重疊或倒序。gap 僅用於 speaker 以「系統註記」開頭的非發言列，不能與語音合併。時間範圍取自逐字稿；連結定位至首段，不代表已校正語音或會在範圍末端停止播放。

完整單檔 HTML 在既有來源展開區先顯示帶時間範圍的節錄，再依逐字稿連續性列其他引用範圍。未選節錄的 claims 保留原時間戳。`--only` 以及舊版 `--layout split` 不新增節錄；不將排除的文字塞入 Markdown、HTML 原始碼或隱藏資料。

## New reviews require organized `reading`
Add this object to the review (legacy reviews without it remain renderable, but are labeled as lacking organized正文):

```json
{
  "reading": {
    "genre": "brainstorm",
    "audience": "未參與、不了解背景的讀者",
    "overview": [
      {"text": "虛構示例：這段討論評估是否週五上線，最後沒有採納該提議。", "claims": ["c1"]}
    ],
    "sections": [
      {"id": "outcome", "title": "虛構示例：討論最後留下什麼",
       "paragraphs": [{"text": "週五上線的提案已被否決，不能當成開發承諾。", "claims": ["c1"]}]}
    ]
  }
}
```

- `genre`: meeting, lecture, interview, brainstorm, conversation or mixed. It describes the recording; it does not generate fixed section names or missing action items.
- `audience`: nonempty intended audience. `overview`: nonempty paragraph list. `sections`: nonempty list of uniquely identified sections, each with a nonempty title and paragraph list. Section IDs must match `[A-Za-z0-9][A-Za-z0-9_-]*`; rendered anchors use `reading-section-` as a prefix.
- Each paragraph has nonempty `text` and a nonempty `claims` list referencing existing claims. Paragraphs can integrate several related claims. Use ordinary plain text; the renderer escapes markup. Examples/reasoning belong in paragraphs rather than extra unrequested schema layers.
- The agent checks that **all** substantive sentences and titles follow from cited claims and original speech. A reference validator cannot detect semantic overreach. Recommendations, added explanations and hypothetical examples must be explicitly labeled in visible prose, not only in hidden metadata.
- Human-readable quality limitations can be source-grounded paragraphs near the overview/footer. System gap annotations may be added as clearly labeled **non-speech** transcript rows with distinct IDs and actual known bounds; preserve all original ASR segment IDs/text/times separately and disclose annotation count. Never invent speech inside gaps.

## 新會議紀錄（僅 `reading.genre=meeting`）
新會議在 `reading` 內加入 `minutes`；未含這個欄位的舊稿照原樣渲染，不會自動重分類。非會議不可帶 `minutes`。`overview` 是目的／主題與結果摘要，`sections` 仍是有依據的議題正文，不必再手寫追蹤清單。`minutes` 僅在交付正文時顯示。

`{"header":{},"decisions":[],"proposals":[],"open":[],"actions":[],"next":[]}`：所有鍵皆須提供。`header` 支援會議名稱、日期、時間、地點、主持人、記錄人、出席、缺席。每個已確認值只用一種來源，例如 `"地點":{"claim":"c1"}`（有錄音依據的 context claim，其文字提供該欄值）或 `"出席":{"user":"使用者另提供的名單"}`（顯示來源，不假造錄音引文）。未知欄位省略，不要寫成無人出席／缺席；部分已知只顯示已知欄，全空不顯示基本資料區或缺項清單。整理標題不填入正式會議名稱。

清單元素是人工選定的 claim ID，不自動掃描全部 claims。`decisions` 只接受 decision 或 rejected，`proposals` 只接受 proposal，`open` 只接受 open，`actions` 只接受 action，`next` 只接受明確約定下次安排的 context 或 decision。沒有證據填 `[]`；只為有內容的組別加標題，其餘合成一句「錄音未確認：…」，不暗示已否決。完整會議頁先顯示 `overview` 會議結果，再顯示背景；後段「重點與依據」依 `summary` 順序排除 overview 已引用的相同 claim ID，沒有剩餘項目則不顯示該區和導覽連結。不同 ID 但語意相同要由編輯去重。`--only summary` 仍保留所選摘要，不套用完整頁的去重。用途不明的日期只可依原意留在逐字稿或待確認事項。負責人與期限不明維持 null，行動清單顯示「未指定／未訂」。檢查種類與連結不能代替逐項語意審閱。完整虛構範例：`templates/meeting-transcript.json` 與 `templates/meeting-review.json`。

## Output scope

```text
python scripts/render.py TRANSCRIPT.json REVIEW.json NEW_OUTPUT_DIR
```
Default: exactly `review.html`, offline and single-file. Lead with `reading` (its quick overview, then organized正文); place the claim-oriented summary, slides if present and transcript afterward so evidence cards do not crowd out the explanation. HTML shows source lists in closed native details; a prose paragraph already has one evidence disclosure, never nest a second. Status, owner, due and transcript time controls remain visible. Folding is not redaction. Markdown keeps readable citations. Standalone citations are same-file fragments; no raw JSON/audio embed. Inputs remain private. With JavaScript disabled, native sections/details remain readable; interactive search/playback require script.

`--only summary`, `--only reading`, `--only slides` or `--only transcript`: exactly the selected `.md`/`.html` pair. Excluded transcript/slide/reading content must not appear secretly in HTML source. Without transcript delivery, citations show readable timestamps, not dead links. `reading` selection requires a supplied organized正文.

`--layout split`: compatibility mode, exactly the original six summary/slides/transcript `.md`/`.html` files. It intentionally does **not** deliver `reading`; do not call it the new complete reading document. Old automation requiring six files must pass this flag explicitly.

New destination directories only; validation happens before creating output. Preserve the exact reviewed pair and output version for revisions/Office. Do not re-transcribe for a prose revision. `templates/` contain only fictional examples; replace them entirely for real work.
