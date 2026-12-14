# Change log

## 1.4.0 — 2026-12-14

- Use Faster-Whisper Medium for the offline quality workflow. Keep the previous Whisper CLI and renderer for compatibility.
- Normalize gain with peak protection, use Silero VAD and retry suspicious speech windows once with shorter inputs.
- Preserve Traditional Chinese text, anonymous speaker clusters, estimated subtitles, JSON and review-only partial results without overwriting prior runs.
