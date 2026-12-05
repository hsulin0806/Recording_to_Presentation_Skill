# Local audio → timestamped transcript

Run `scripts/transcribe.py` with a local audio file and three explicit model paths. ASR defaults to CPU and also supports CUDA preference with CPU fallback as described in devices.md; diarization remains CPU-only. Inference reads no ground truth, sends nothing to a service, and requires neither an account nor a microphone. Provision packages and weights separately before going offline. Keep the runtime, weights, inputs and generated JSON outside the skill repository.

## Run with the staged runtime

PowerShell, from the repository root with its sibling runtime already provisioned:

```powershell
$R = (Resolve-Path ..\Recording_to_Presentation_Runtime).Path
$py = "$R\.venv\Scripts\python.exe"
$m = "$R\models"
& $py -B recording-to-presentation/scripts/transcribe.py "$R\qa\meeting.wav" `
  --output "$R\qa\rerun.json" --title 'Synthetic pilot discussion' --language en `
  --asr-model "$m\small.en" `
  --segmentation "$m\sherpa-onnx-pyannote-segmentation-3-0\model.onnx" `
  --embedding "$m\nemo_en_titanet_small.onnx"
```

Replace the audio path, output path, title and language for other jobs. The example model is English only; select a multilingual local CTranslate2 model for other languages. Use a **self-contained** file (e.g. WAV; the input is decoded with PyAV), not a playlist or URL. The CLI decodes the whole file to 16 kHz mono and runs both models on that same timeline. Memory use grows with recording length. `--help` lists the CPU thread and clustering threshold options. On Unix use `RUNTIME/.venv/bin/python`, native paths and shell quoting; install compatible wheels on the destination rather than copying a Windows virtual environment. Only the Windows runtime was exercised here.

### 中文會議

The staged Windows runtime also includes `models/medium` (multilingual Systran/faster-whisper-medium). For Mandarin pass `--language zh --asr-model "$m\medium"` instead of the English flags; leave out `--language` for detection. The multilingual model was exercised with locally synthesized Taiwanese Mandarin: proposed Friday rollout, subsequent rejection, no owner, no delivery date. Real overlapping or mixed-language meetings need additional review. On another machine, download `config.json`, `model.bin`, `tokenizer.json`, and `vocabulary.txt` from the multilingual model repository into a local `medium` directory before offline use. On the original installation the provisioned runtime is under `~/Projects/Recording_to_Presentation_Runtime`; do not rely on that convention on another machine.

### Output and review

UTF-8 JSON with exactly `title` and `segments`. Each segment has `id` (`s1`, `s2`, …), `start` and `end` (seconds from file start), `speaker` and `text`. An empty segment list represents no recognized speech. Use a new destination on a filesystem supporting hard links (e.g. local NTFS). Publication is atomic and never overwrites an existing transcript; if unsupported, choose a different local work folder. An omitted title defaults to the input stem; set an explicit neutral title if the filename is sensitive.

Speaker labels (`Speaker 1`, etc.) index acoustic clusters by first appearance, not people or roles. The number of speakers is estimated, not supplied. A word midpoint in no acoustic turn is `unknown`; multiple simultaneously active clusters yield `overlap`. Untimed ASR text stays `unknown`. These labels are not evidence of identity; overlap does not imply both voices were transcribed. Check negation, commitments, dates and speaker changes against the waveform before summarizing. Do not infer an owner or due date from who spoke.

## Reproduce the tests

```powershell
& $py -B tests/audio_unit.py
& $py -B tests/audio_e2e.py --runtime $R --out-dir "$R\qa-new"
```

The first test needs only Python. The second uses genuine local Piper LibriTTS synthesis via sherpa-onnx (two voice IDs, alternating twice), writes `meeting.wav` and independent `ground-truth.json`, invokes the production CLI as a subprocess and scores its `transcript.json`. It checks schema, IDs, bounds, ordered timestamps, proposal/rejection and unassigned owner/deadline language, word agreement, and a stable distinct majority speaker for each voice. No transcript or expected speaker count is supplied to inference. Synthesis may vary slightly across runs; word similarity is not a confidence measure or a benchmark on natural meetings. Use a fresh output directory to preserve a prior run. Run tests without Python's `-O` flag.

## Provision a new runtime (network required only here)

First check for a compatible existing Python, uv wheel cache, `HF_HOME`/Hugging Face cache and local model directories. Reuse verified files if available. For a fresh Windows runtime with `uv` on PATH:

```powershell
$R = [IO.Path]::GetFullPath((Join-Path $PWD '..\Recording_to_Presentation_Runtime'))
$env:UV_PYTHON_INSTALL_DIR = "$R\python"
uv python install 3.12.15
uv venv --python 3.12.15 "$R\.venv"
$py = "$R\.venv\Scripts\python.exe"
# If you have the staged requirements.lock, use uv pip sync --python $py "$R\requirements.lock" instead.
uv pip install --python $py faster-whisper==1.2.1 sherpa-onnx==1.12.39 av==15.1.0
```

The PyAV pin matters: version 19.0.2 rejected the `metadata_errors` argument used by this faster-whisper version. The staged `requirements.lock` records all resolved package versions. Do not install these into your system/agent interpreter.

Stage the following files under `$R/models`. Review the upstream model cards for intended use and licenses. The multi-voice TTS bundle is only required for QA.

```powershell
$m = "$R\models"
New-Item -ItemType Directory -Force "$m\small.en" | Out-Null
$w = 'https://huggingface.co/Systran/faster-whisper-small.en/resolve/4e49ce629e3fa4c3da596c602b212cb026910443'
foreach ($f in 'config.json','model.bin','tokenizer.json','vocabulary.txt') { curl.exe -fL "$w/$f" -o "$m\small.en\$f"; if ($LASTEXITCODE) { throw "Could not fetch $f" } }
$b = 'https://github.com/k2-fsa/sherpa-onnx/releases/download'
curl.exe -fL "$b/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2" -o "$m\segmentation.tar.bz2"
curl.exe -fL "$b/speaker-recongition-models/nemo_en_titanet_small.onnx" -o "$m\nemo_en_titanet_small.onnx"
curl.exe -fL "$b/tts-models/vits-piper-en_US-libritts_r-medium.tar.bz2" -o "$m\voices.tar.bz2"
```

Compare SHA-256 digests (`Get-FileHash`) before extracting or loading. Observed hashes:

| File | SHA-256 |
|---|---|
| `small.en/model.bin` | `62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a` |
| `segmentation.tar.bz2` | `24615ee884c897d9d2ba09bb4d30da6bb1b15e685065962db5b02e76e4996488` |
| `nemo_en_titanet_small.onnx` | `ad4a1802485d8b34c722d2a9d04249662f2ece5d28a7a039063ca22f515a789e` |
| `voices.tar.bz2` | `10dc268f3e371696d721486123e2705a9fc1faa113491979fde4d88dba1f1b1c` |

```powershell
tar -xjf "$m\segmentation.tar.bz2" -C $m sherpa-onnx-pyannote-segmentation-3-0/model.onnx
tar -xjf "$m\voices.tar.bz2" -C $m
```

After staging, disconnect if desired. The CLI rejects missing local weights/tokenizer and sets Hugging Face offline mode before loading inference libraries. It does not require an HF cache at runtime.
