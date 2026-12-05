# Agent handoff: transcript + reviewed content

Two private UTF-8 JSON inputs, authored outside the skill/publishable repository. Timed transcript IDs must be stable and unique; numeric start/end are seconds from the recording, never invented. The renderer makes no external model call. Valid references prove targets exist, not that prose is true.

## Existing fields (backward compatible)
Transcript: `{ "title":"...", "segments":[{"id":"s1","start":0.2,"end":2.1,"speaker":"說話者未確認","text":"..."}] }`.

Review: `{ "title":"...", "claims":[{"id":"c1","kind":"proposal","text":"...","refs":["s1"],"owner":null,"due":null}],"summary":["c1"],"slides":[{"title":"...","claims":["c1"],"notes":"...","rd":"..."}] }`.

Kinds: decision, proposal, rejected, open, action, recommendation, context. Claims require supporting segment IDs. Cite both original and superseding remarks when relevant. Unknown owner/due stay null in data and prose. Empty slides are valid when no presentation is appropriate. The `rd` field is retained for compatibility; it may be empty or hold explicitly labeled audience-specific limitations, not invented engineering detail.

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

## Output scope

```text
python scripts/render.py TRANSCRIPT.json REVIEW.json NEW_OUTPUT_DIR
```
Default: exactly `review.html`, offline and single-file. Lead with `reading` (its quick overview, then organized正文); place the claim-oriented summary, slides if present and transcript afterward so evidence cards do not crowd out the explanation. Citations are same-file fragments; no raw JSON/audio embed. Inputs remain private. With JavaScript disabled, native sections/details remain readable; interactive search/playback require script.

`--only summary`, `--only reading`, `--only slides` or `--only transcript`: exactly the selected `.md`/`.html` pair. Excluded transcript/slide/reading content must not appear secretly in HTML source. Without transcript delivery, citations show readable timestamps, not dead links. `reading` selection requires a supplied organized正文.

`--layout split`: compatibility mode, exactly the original six summary/slides/transcript `.md`/`.html` files. It intentionally does **not** deliver `reading`; do not call it the new complete reading document. Old automation requiring six files must pass this flag explicitly.

New destination directories only; validation happens before creating output. Preserve the exact reviewed pair and output version for revisions/Office. Do not re-transcribe for a prose revision. `templates/` contain only fictional examples; replace them entirely for real work.
