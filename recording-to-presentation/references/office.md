# Office is opt-in, after review

No Office dependency is needed to render/read the default single `review.html` or an explicitly selected HTML/Markdown pair. Opening a page, choosing local audio or accepting recording processing is **not** consent to Office generation. Obtain an explicit format request after web review and identify the reviewed version. Do not export both formats when only one is requested.

Use the exact approved transcript/review pair, not a fresh interpretation. If the user edited exported Markdown, reconcile it with the review source and show any changed content before export. Never re-transcribe for Office.

- **Word**: for the complete organized document, use the reviewed `reading` overview/sections as the source (or an approved `--only reading` Markdown pair). Preserve headings, prose, status/recommendation labels and timestamps. Do not replace the正文 with a claim checklist. If the user asked only for summary or transcript, export only that approved view.
- **PowerPoint**: one slide per reviewed `slides` entry; preserve titles, claim order and status. Move the already reviewed notes, audience-specific limitations and source timestamps into speaker notes. Do not introduce new facts to fit slides.
- Use a compatible installed Office tool only when required and authorized. Reopen the result to check content and notes. If an optional dependency is missing, explain the blocker; the reviewed HTML remains usable.

The six-file `--layout split` is legacy compatibility output and omits the new `reading`正文. It is not automatically a substitute for a reviewed full-document Word export.
