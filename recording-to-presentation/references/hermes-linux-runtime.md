# Hermes Linux runtime and review checks

Use an isolated runtime outside the skill and outside the delivery folder. Do not install audio packages into Hermes's own interpreter. Keep recordings, private JSON, logs and browser profiles out of the skill and any publishable repository.

## Local CUDA setup

- Prefer a compatible existing Python and `uv`. Python 3.12 with `faster-whisper==1.2.1`, `sherpa-onnx==1.12.39`, `av==15.1.0` and `ctranslate2==4.6.0` is a working Linux x86-64 combination. Keep a resolved requirements lock; do not assume a different interpreter has these packages.
- CTranslate2 GPU inference also needs compatible CUDA user-space libraries. When authorized to prepare them, `nvidia-cublas-cu12` and `nvidia-cudnn-cu12` can live in the isolated environment without changing the host driver. Add that environment's `nvidia/cublas/lib`, `nvidia/cudnn/lib` and, if installed, `nvidia/cuda_nvrtc/lib` directories to the inference process's `LD_LIBRARY_PATH`; do not change global linker settings.
- Use locally staged multilingual ASR weights when the language is unknown. `Systran/faster-whisper-large-v3` is an available multilingual option; pin its revision and verify model.bin against the upstream LFS SHA-256, and smaller files against their Git blob hashes. Retain tokenizer, vocabulary, config and preprocessor files. Verify diarization downloads against the checksums in audio.md before extracting only the intended regular model file.
- Set Hugging Face offline/telemetry-off variables for the whole inference process tree. Preserve the original input hash and store a durable private copy when the attachment lives in an expiring cache.
- Run a short real speech pilot with `--device auto` before the full recording. Require both `selected=cuda` and a successful nonempty completion in stderr before calling the pilot GPU-tested. Report full-run device separately; a GPU name or loaded model is not decoding evidence.

## Review failures honestly

- Severe speaker over-segmentation is a failed diarization result, not a large meeting. Preserve original cluster labels in private raw JSON, but use unconfirmed speaker labels in delivery; identify automatic overlap flags as uncertain. Never infer identities or attendance counts.
- Run the entire recording once, then read every segment. Re-decode bounded, relevant contexts for negation, technical values and corrections when needed. A second decode by the same ASR is not independent ground truth or human listening; disclose that limit.
- If no reliable text exists between recognized regions, retain a clearly labeled non-spoken gap annotation with the known interval. Do not call it silence without evidence, fabricate missing speech, or quietly pretend full processing means complete word coverage.
- Preserve earlier statements and later corrections together. Existing paper notes must not become 'no records'; a discussed numeric limit must not become an implemented setting; a conditional agreement to share material must not become unconditional source-code delivery.

## Deliver and verify

- Validate the reviewed JSON with the installed renderer and assert the delivery directory contains exactly the approved HTML/Markdown files. Check citation targets and confirm rendered content matches the same reviewed inputs.
- Keep the main overview and organized正文 readable. Put supporting claim text/status/timestamps in native expandable evidence, not a dense wall of citations. Explain material limitations compactly; move detailed technical caveats below the main story without hiding conclusion-changing uncertainty.
- Use an existing local browser with an isolated private profile for rendering checks. Do not send private pages to a remote browser service. A screenshot verifies loading/layout, not audio seeking, keyboard controls or every page state; name what was actually tested.
- Default chat delivery is the single offline `review.html`, not an archive. Verify copying it alone preserves citations/reading. Audio remains user-selected local blob data. Only package a requested legacy multi-file output when explicitly in scope; exclude raw audio, private JSON, models, logs and browser profiles and verify archive entries/bytes. Office remains opt-in.
- Use an existing local browser/driver, localhost-only driver and isolated private profile. Block external HTTP(S) when testing offline claims. Report measured `innerWidth`/client widths: a requested narrow window may be clamped. Test source links after a no-match search, native details/no-JavaScript reading, copied-file deep links, actual audio seeking and slide mode only when claimed. Preserve teardown warnings and verify cleanup; screenshots alone do not prove interaction or comprehension.
