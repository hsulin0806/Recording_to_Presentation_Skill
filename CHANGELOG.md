# Change log

## 1.4.0 — unreleased

- Separate token exhaustion from empty results and preserve review-only partial files with explicit gap reasons. Incomplete results still fail acceptance.

- Add an optional CPU-only Mandarin transcription CLI, WebRTC voice detection, bounded retries, and quality gates for repetition, empty recognition and implausible text density.
- Provide Traditional Chinese text, estimated SRT cues, compatible JSON and an audit of VAD exclusions and retries. Speaker attribution is unavailable on this path.
- Retain the existing Whisper, review and rendering workflows. Device evaluation and listening review are release gates.
