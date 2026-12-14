# Offline Faster-Whisper Medium

With consent, use an isolated Python 3.12 environment and `python -m pip install -r scripts/requirements-whisper.txt` from the skill directory. Keep trusted model files, audio and private outputs outside the repository. See `audio.md` for the speaker assets. Model root layout:

- `medium/` — `Systran/faster-whisper-medium` snapshot `08e178d48790749d25932bbc082711ddcfdfbc4f` with config.json, model.bin, tokenizer.json and vocabulary.txt.
- `sherpa-onnx-pyannote-segmentation-3-0/model.onnx`
- `nemo_en_titanet_small.onnx`

Use a new folder for each run. No remote recognition or speaker identity inference. Choose `--language en` for English. Default `zh` converts output to Traditional Chinese via OpenCC.

```sh
python scripts/whisper_quality.py "$NEW_DIR" --models "$MODELS" --audio "$AUDIO" --language zh
python scripts/whisper_quality.py "$NEW_DIR" --verify
```

Use a self-contained WAV, MP3 or M4A. The CPU path decodes the whole file, normalizes gain with a peak limit, runs Silero VAD and clusters speakers. Speech intervals are estimated cues, not word timings. Mixed turns may be unknown. Text is checked for repeated sequences, emptiness and implausible density. Suspicious windows are retried once; consecutive identical cues can be quarantined. Legitimate repetitions may be flagged. Inspect gaps and VAD skips against the source.

Check `meeting-audit.json`: `PASS` verifies structure and hashes only. `REVIEW_REQUIRED` saves usable `meeting.json`, `meeting.txt` and `meeting.srt` but exits nonzero. `FAILED` has no accepted transcript. A technical error may precede audit creation. Never summarize partial results as complete. Check names, specialist terms and negations by ear. The default reviewed output remains the offline HTML described in SKILL.md.

On IndustrialClaw use a development copy with pinned models and dependencies provisioned at build time. Approve the exact runtime, test synthetic audio first and verify the audit before publication. Do not put recordings or credentials in the build context.
