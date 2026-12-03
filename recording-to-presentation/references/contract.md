# Agent handoff: two UTF-8 JSON inputs

Generate the transcript locally or use an already supplied timed transcript. IDs must be stable, unique and simple ASCII identifiers. Numeric start/end are seconds from the original recording; keep real bounds, never infer a missing timestamp. Example files for a short, **invented** conversation are under `templates/`. Replace their contents entirely for real work.

Transcript: `{ "title":"...", "segments":[{"id":"s1","start":0.2,"end":2.1,"speaker":"A","text":"..."}] }`.

Review: `{ "title":"...", "claims":[{"id":"c1","kind":"proposal","text":"...","refs":["s1"],"owner":null,"due":null}],"summary":["c1"],"slides":[{"title":"...","claims":["c1"],"notes":"...","rd":"..."}] }`. Allowed kinds: decision, proposal, rejected, open, action, recommendation, context. Use actual IDs, not the text of timestamps. Cite both the original and superseding remarks where needed. An action without an explicit owner or deadline retains null; do not put guesses in the text either.

The review is written by the consuming agent after inspecting speech. The renderer is deliberately deterministic and makes no external model call; it cannot decide whether a valid reference supports a claim. Keep the two matching inputs alongside, not inside, the six-file bundle. Use one reviewed pair for both HTML and Markdown. If a reviewer requests edits, revise the pair and regenerate into a new folder. Preserve the exact version the user read before exporting Office.