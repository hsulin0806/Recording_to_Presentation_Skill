# ASR device selection

`--device cpu` is the default: the existing CPU validation path uses int8 and never launches a CUDA probe. `--device auto` and `--device cuda` both prefer CUDA (float16) with safe fallback. `cuda` is a preference, **not** a guarantee. Speaker segmentation and embedding always run on CPU.

From the repository root in PowerShell, using the staged synthetic QA recording and local models:

```powershell
$R = (Resolve-Path ..\Recording_to_Presentation_Runtime).Path
$py = "$R\.venv\Scripts\python.exe"
& $py -B recording-to-presentation/scripts/transcribe.py "$R\qa\meeting.wav" `
  --device auto --language en --output "$R\qa\device-auto.json" `
  --asr-model "$R\models\small.en" `
  --segmentation "$R\models\sherpa-onnx-pyannote-segmentation-3-0\model.onnx" `
  --embedding "$R\models\nemo_en_titanet_small.onnx"
```

Use a fresh output name for every run. For a CPU baseline change both `--device auto` to `--device cpu` and `device-auto.json` to `device-cpu.json`. For an explicit CUDA preference use `--device cuda` and `device-cuda.json`. The CLI neither installs drivers nor downloads models.

The probe sends at most three seconds from the center of the longest detected speaker turn to a local child process, via stdin. It loads the requested model, checks its CTranslate2 device, disables VAD so speech isn't skipped, and consumes the word-timestamp decode to the end. No clip file or probe transcript is written. A missing turn, empty decode, worker exception, native crash, missing success marker, or 90-second timeout selects CPU. After selection the full decode runs **once**; a full-run failure exits without retrying or publishing a partial transcript. Existing output is never replaced.

For endpoint QA, inspect **stderr**, not just the exit code. `selected=cuda` identifies the loaded backend. Count a CUDA transcription as successful only if that selection is followed by `ASR completed backend=cuda status=completed segments=N` with **N > 0** and the CLI exits with code 0. A successful probe or CPU fallback alone is not GPU evidence.

`segments` counts aligned text segments emitted in the transcript, not raw decoder segments. If none remain, stderr reports `status=no_speech segments=0` instead of completion. Silence still produces the usual JSON object with `title` and `segments: []`. Both outcomes report `audio_s` and `asr_s` (full ASR plus timestamp alignment; excludes model loading, probe and diarization).

Policy tests: `python -B tests/test_devices.py`. They use synthetic samples and backend doubles; they do not certify a particular GPU or driver.
