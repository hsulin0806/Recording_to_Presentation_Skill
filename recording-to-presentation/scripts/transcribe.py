"""Offline audio-to-transcript CLI; see references/audio.md."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile
from time import perf_counter


RATE = 16000
PROBE_SAMPLES = 3 * RATE
PROBE_OK = 'cuda-probe-ok'


def align(segments, turns, duration):
    """Join ordered ASR words to acoustic intervals, not to speaker identities."""
    turns = sorted(turns)
    labels = {}
    for _, _, sid in turns:
        labels.setdefault(sid, f'Speaker {len(labels) + 1}')
    out = []
    cursor = 0
    for seg in segments:
        group = None
        for w in seg.words or [None]:
            atom = w if w is not None else seg
            start, end = (round(min(duration, max(0, t)), 3) for t in (atom.start, atom.end))
            end = max(start, end)
            text = w.word if w is not None else seg.text
            if not text.strip():
                continue
            mid = (start + end) / 2
            while cursor < len(turns) and turns[cursor][1] <= start:
                cursor += 1
            active = set()
            for i in range(cursor, len(turns)):
                a, b, sid = turns[i]
                if a > mid:
                    break
                if a <= mid < b:
                    active.add(sid)
            label = 'unknown'
            if w is not None and active:
                label = labels[next(iter(active))] if len(active) == 1 else 'overlap'
            if group and group['speaker'] == label and start - group['end'] <= 1.0:
                group['end'] = max(group['end'], end)
                group['text'] += text
            else:
                group = dict(id=f's{len(out)+1}', start=start, end=end, speaker=label, text=text)
                out.append(group)
    for group in out:
        group['text'] = group['text'].strip()
    return out


def load_asr(model_path, threads, device):
    from faster_whisper import WhisperModel
    return WhisperModel(str(model_path.resolve()), device=device,
                        compute_type='float16' if device == 'cuda' else 'int8',
                        cpu_threads=threads, local_files_only=True)


def check_backend(asr, expected):
    if asr.model.device != expected:
        raise RuntimeError(f'expected ASR device {expected}, got {asr.model.device}')


def exercise_probe(asr, clip, language):
    check_backend(asr, 'cuda')
    segments, _ = asr.transcribe(clip, language=language, word_timestamps=True,
                                 vad_filter=False, condition_on_previous_text=False)
    # Do not short-circuit: a later generator step can raise a CUDA error.
    if not sum(1 for seg in segments if seg.text.strip()):
        raise RuntimeError('voiced probe produced no text segments')


def probe_worker(model, threads, language):
    import numpy as np
    data = sys.stdin.buffer.read(PROBE_SAMPLES * 4 + 1)
    if not 0 < len(data) <= PROBE_SAMPLES * 4:
        raise ValueError('invalid probe size')
    exercise_probe(load_asr(Path(model), int(threads), 'cuda'),
                   np.frombuffer(data, dtype=np.float32), language or None)
    print(PROBE_OK, flush=True)


def select_device(args, samples, turns):
    if args.device == 'cpu':
        return 'cpu', 'CPU requested or default'
    # The longest acoustic turn is evidence of speech, unlike the file prefix.
    a, b, _ = max(turns, key=lambda t: t[1] - t[0], default=(0, 0, None))
    start, stop = max(0, int(a * RATE)), min(len(samples), int(b * RATE))
    length = min(PROBE_SAMPLES, stop - start)
    if length <= 0:
        return 'cpu', 'no voiced interval for CUDA probe'
    start += (stop - start - length) // 2
    cmd = [sys.executable, '-B', str(Path(__file__).resolve()), '--_cuda-probe',
           str(args.asr_model.resolve()), str(args.threads), args.language or '']
    try:
        probe = subprocess.run(cmd, input=samples[start:start + length].tobytes(),
                               capture_output=True, timeout=90)
    except subprocess.TimeoutExpired:
        return 'cpu', 'CUDA probe timed out (90s)'
    except OSError as exc:
        return 'cpu', f'could not run CUDA probe: {exc}'
    if probe.returncode or probe.stdout.strip() != PROBE_OK.encode():
        lines = probe.stderr.decode(errors='replace').splitlines()
        detail = lines[-1][:300] if lines else 'no completion marker'
        return 'cpu', f'CUDA probe failed (exit {probe.returncode}): {detail}'
    return 'cuda', 'voiced CUDA probe completed'


def transcribe_segments(args, samples, turns):
    device, reason = select_device(args, samples, turns)
    asr = load_asr(args.asr_model, args.threads, device)
    check_backend(asr, device)
    print(f'ASR requested={args.device} selected={device} compute_type={asr.model.compute_type} '
          f'diarization=cpu reason={reason}', file=sys.stderr, flush=True)
    start = perf_counter()
    segments, _ = asr.transcribe(samples, language=args.language, word_timestamps=True,
                                 vad_filter=True, condition_on_previous_text=False)
    result = align(segments, turns, len(samples) / RATE)
    count = len(result)
    status = 'completed' if count else 'no_speech'
    print(f'ASR {status} backend={device} status={status} segments={count} audio_s={len(samples) / RATE:.3f} '
          f'asr_s={perf_counter() - start:.3f}', file=sys.stderr, flush=True)
    return result


def transcribe(args):
    import sherpa_onnx as so
    from faster_whisper.audio import decode_audio

    config = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(args.segmentation)),
            num_threads=args.threads, provider='cpu'),
        embedding=so.SpeakerEmbeddingExtractorConfig(model=str(args.embedding), num_threads=args.threads,
                                                     provider='cpu'),
        clustering=so.FastClusteringConfig(num_clusters=-1, threshold=args.cluster_threshold))
    if not config.validate():
        raise ValueError('invalid local diarization model configuration')
    diarizer = so.OfflineSpeakerDiarization(config)
    if diarizer.sample_rate != 16000:
        raise ValueError('use a segmentation model for 16 kHz audio')
    with args.audio.open('rb') as stream:
        samples = decode_audio(stream, sampling_rate=16000)
    if samples.size == 0:
        raise ValueError('input contains no audio samples')
    turns = [(t.start, t.end, t.speaker) for t in diarizer.process(samples).sort_by_start_time()]
    del diarizer
    return dict(title=args.title or args.audio.stem, segments=transcribe_segments(args, samples, turns))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('audio', type=Path, help='local, self-contained audio file')
    p.add_argument('--output', type=Path, required=True, help='destination UTF-8 JSON')
    p.add_argument('--asr-model', type=Path, required=True, help='local CTranslate2 Whisper directory')
    p.add_argument('--segmentation', type=Path, required=True, help='local sherpa pyannote segmentation ONNX')
    p.add_argument('--embedding', type=Path, required=True, help='local sherpa speaker embedding ONNX')
    p.add_argument('--language', help='language code (default: model detection)')
    p.add_argument('--title', help='default: input filename without extension')
    p.add_argument('--threads', type=int, default=4)
    p.add_argument('--device', choices=('auto', 'cpu', 'cuda'), default='cpu',
                   help='ASR only (default: cpu); auto and cuda probe CUDA then fall back to CPU on short-probe failure')
    p.add_argument('--cluster-threshold', type=float, default=0.5, help='speaker clustering distance, default 0.5')
    args = p.parse_args()
    if args.threads < 1 or not 0 < args.cluster_threshold <= 2:
        p.error('threads must be positive and cluster-threshold must be in (0, 2]')
    inputs = [args.audio, args.segmentation, args.embedding,
              *(args.asr_model / f for f in ('model.bin', 'config.json', 'tokenizer.json'))]
    for path in inputs:
        if not path.is_file():
            p.error(f'local file required: {path}')
    if os.path.lexists(args.output):
        p.error('output already exists; choose a new transcript path')
    dest = args.output.parent.resolve() / args.output.name
    if dest in {f.resolve() for f in inputs} or dest.is_relative_to(args.asr_model.resolve()):
        p.error('output must not replace audio or model files')
    os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
    tmp = None
    try:
        result = transcribe(args)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=dest.parent, delete=False) as handle:
            tmp = Path(handle.name)
            json.dump(result, handle, ensure_ascii=False, allow_nan=False, indent=2)
            handle.write('\n')
        # Publish atomically without replacing a file created during inference.
        os.link(tmp, dest)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        p.exit(1, f'transcription failed: {exc}\n')
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--_cuda-probe']:
        probe_worker(*sys.argv[2:])
    else:
        main()
