"""Offline audio-to-transcript CLI; see references/audio.md."""
import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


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


def transcribe(args):
    import sherpa_onnx as so
    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio

    config = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(args.segmentation)),
            num_threads=args.threads),
        embedding=so.SpeakerEmbeddingExtractorConfig(model=str(args.embedding), num_threads=args.threads),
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
    asr = WhisperModel(str(args.asr_model.resolve()), device='cpu', compute_type='int8',
                       cpu_threads=args.threads, local_files_only=True)
    segments, _ = asr.transcribe(samples, language=args.language, word_timestamps=True,
                                 vad_filter=True, condition_on_previous_text=False)
    return dict(title=args.title or args.audio.stem, segments=align(segments, turns, len(samples) / 16000))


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
    main()
