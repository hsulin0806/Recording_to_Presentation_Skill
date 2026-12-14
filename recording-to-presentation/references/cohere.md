# Optional Cohere Transcribe 2 Nano (candidate)

Use the existing Whisper path for speaker clustering. This alternate path targets Mandarin with embedded English, on a CPU. Do not install into the agent interpreter. With consent, provision a separate Linux Python 3.12 environment from `scripts/requirements-cohere.txt` with matching CPU wheels and a local model snapshot (`CohereLabs/cohere-transcribe-2.0-nano`, revision `5c711e69110b7a9759876fe2e1ad4d831ab7bdc8`). Check model licensing before deployment; no model or audio is distributed. Keep both outside the repository. Include processor, tokenizer and alignment tokenizer assets. No remote code or remote inference.

From the skill directory, use an approved self-contained local M4A, WAV or MP3 and a **new** private folder:

```sh
python scripts/cohere_local.py "$AUDIO" "$MODEL_DIR" "$NEW_OUTPUT"
```

Memory scales with clip length. Start with a short pilot. WebRTC classifies 30 ms frames with padding. The recognizer retries questionable windows once with a stronger repetition penalty and, for longer speech, a shorter split. False positives on natural repetition and false negatives on soft speech are possible. The audit records `vad_skip` (not proof of silence), retry reasons and unresolved windows. A quality failure returns nonzero. Keep that audit and use another folder for a new run. Check `quality` before using any output. `PASS` means structural checks passed, not that all words are correct. `REVIEW_REQUIRED` preserves only usable cues in the three working files, with missing ranges and reasons in the audit; do not send these files directly to the renderer. `FAILED` has no usable transcript. Both non-pass outcomes exit nonzero. Technical errors may occur before an audit can be written.

Review `empty` (no usable text), `token_limit` (generation budget exhausted without EOS), `repetition` and `low_confidence` (a density heuristic, not a probability). Retries record the original reason. No filler is inserted for missing speech.

`meeting.json` supplies title and timed segments to the existing review workflow. `meeting.txt`, `meeting.srt` and `meeting-audit.json` are private working files. Times are estimated speech regions, not word boundaries. Speakers are unknown. Review skipped spans, retries, negations and critical terms against audio before editorial use. Passing the structural checks does not establish accuracy.

## IndustrialClaw development copy

Use a separate Dockerfile runtime with dependencies and local weights staged at build time. Include the script in the skill, not the weights, recordings, credentials or output. Use only approved materials, a fresh task output path, and explicit runtime approval. Validate output hashes and audit coverage before accepting a run. Run a synthetic regression and an authorized representative clip before publishing. No production deployment or platform credentials are included here.
