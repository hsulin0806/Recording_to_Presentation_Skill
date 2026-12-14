"""Offline Faster-Whisper Medium with VAD, speaker clusters and review gates."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re

RATE = 16000


def problem(text, seconds):
    compact = ''.join(c for c in text.casefold() if c.isalnum())
    if not compact:
        return 'empty'
    if re.search(r'(.{1,48})\1{4,}', compact) or re.search(r'(.{4,48})\1{3,}', compact):
        return 'repetition'
    if len(compact) > max(24, 20 * seconds):
        return 'low_confidence'
    return None


def intervals(regions, size):
    parts = []
    for region in regions:
        a, b = int(region['start']), min(size, int(region['end']))
        while b-a > 15*RATE:
            parts.append((a, a+12*RATE))
            a += 12*RATE
        if a < b:
            parts.append((a, b))
    return parts


def speaker(a, b, turns):
    labels = list(dict.fromkeys(sid for _, _, sid in turns))
    active = [(x, y, sid) for x, y, sid in turns if x < b and y > a]
    ids = {sid for _, _, sid in active}
    if len(ids) == 1:
        return f'Speaker {labels.index(next(iter(ids)))+1}'
    if len({sid for x, y, sid in active if x <= a and y >= b}) > 1:
        return 'overlap'
    return 'unknown'


def recognize(a, b, infer, retry=False):
    value = infer(a, b, retry)
    text = ' '.join((value or '').split())
    reason = problem(text, (b-a)/RATE)
    if reason and not retry:
        mid = (a+b)//2
        parts = [(a, mid), (mid, b)] if b-a >= 4*RATE else [(a, b)]
        rows, checks = [], []
        for left, right in parts:
            group, audit = recognize(left, right, infer, True)
            rows.extend(group)
            checks.extend(dict(x, original=reason) for x in audit)
        return rows, checks
    item = dict(start=a/RATE, end=b/RATE, retry=retry, status=reason or 'speech')
    rows = [] if reason else [dict(start=a/RATE, end=b/RATE, speaker='unknown', text=text)]
    return rows, [item]


def stamp(t):
    minutes, ms = divmod(round(t*1000), 60000)
    hours, minutes = divmod(minutes, 60)
    sec, ms = divmod(ms, 1000)
    return f'{hours:02}:{minutes:02}:{sec:02},{ms:03}'


def render(rows):
    txt, srt = [], []
    for i, row in enumerate(rows, 1):
        a, b, text = stamp(row['start']), stamp(row['end']), row['text']
        txt.append(f'[{a} - {b}] {text}\n')
        srt.append(f'{i}\n{a} --> {b}\n{text}\n\n')
    doc = dict(title='錄音逐字稿', segments=[dict(row, id=f's{i}') for i, row in enumerate(rows, 1)])
    return {'meeting.txt': ''.join(txt), 'meeting.srt': ''.join(srt),
            'meeting.json': json.dumps(doc, ensure_ascii=False, allow_nan=False)}


def flag_runs(rows, audit):
    from itertools import groupby
    windows = {(w['start'], w['end']): w for w in audit if w['status'] == 'speech'}
    kept = []
    for _, group in groupby(rows, key=lambda row: row['text'].strip().casefold()):
        run = list(group)
        if len(run) < 4:
            kept.extend(run)
        else:
            for row in run:
                windows[row['start'], row['end']]['status'] = 'repetition'
    return kept


def validate(rows, audit, seconds):
    last = 0
    unresolved = False
    speech = []
    for window in audit:
        a, b = window['start'], window['end']
        if not last == a < b <= seconds:
            raise ValueError('gap or overlap in audit')
        last = b
        if window['status'] == 'speech':
            speech.append((a, b))
        elif window['status'] in ('empty', 'repetition', 'low_confidence'):
            unresolved = True
        elif window['status'] != 'vad_skip':
            raise ValueError('unknown audit status')
    if last != seconds or speech != [(x['start'], x['end']) for x in rows]:
        raise ValueError('speech coverage mismatch')
    recent = []
    for x in rows:
        if problem(x['text'], x['end']-x['start']) or stamp(x['start']) == stamp(x['end']):
            raise ValueError('unreliable cue')
        recent.append(x['text'].strip().casefold())
        if len(recent) >= 4 and len(set(recent[-4:])) == 1:
            raise ValueError('repeated cues')
    if not rows:
        return 'FAILED'
    return 'REVIEW_REQUIRED' if unresolved else 'PASS'


def require_pass(quality):
    if quality != 'PASS':
        raise ValueError(quality + ': inspect audit before use')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def publish(out, rows, checks, seconds):
    out.mkdir(exist_ok=False)
    hashes = {}
    manifest = dict(seconds=seconds, windows=checks, estimated=True, hashes=hashes, quality='FAILED')
    try:
        quality = validate(rows, checks, seconds)
        if not rows:
            require_pass(quality)
        for name, text in render(rows).items():
            data = text.encode()
            with (out/name).open('xb') as f:
                f.write(data)
            hashes[name] = digest(data)
        manifest['quality'] = quality
    finally:
        with (out/'meeting-audit.json').open('x', encoding='utf8') as f:
            json.dump(manifest, f, allow_nan=False)
    require_pass(quality)


def verify(out):
    audit = json.loads((out/'meeting-audit.json').read_bytes())
    if audit['quality'] == 'FAILED':
        require_pass('FAILED')
    rows = json.loads((out/'meeting.json').read_bytes())['segments']
    quality = validate(rows, audit['windows'], audit['seconds'])
    if quality != audit['quality']:
        raise ValueError('inconsistent quality')
    for name, text in render(rows).items():
        data = (out/name).read_bytes()
        if data != text.encode() or digest(data) != audit['hashes'][name]:
            raise ValueError('inconsistent output')
    require_pass(quality)
    print('Verified cues:', len(rows))


def normalize(samples):
    import numpy as np
    if not samples.size or not np.isfinite(samples).all():
        raise ValueError('invalid samples')
    peak = float(np.max(np.abs(samples)))
    rms = float(np.sqrt(np.mean(samples**2)))
    gain = min(5.0, 0.97/max(peak, 1e-6), 0.06/max(rms, 1e-6))
    return (samples * gain).astype(np.float32)


def diarize(samples, segmentation, embedding, threads):
    import sherpa_onnx as so
    config = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(segmentation)),
            num_threads=threads, provider='cpu'),
        embedding=so.SpeakerEmbeddingExtractorConfig(model=str(embedding), num_threads=threads,
                                                     provider='cpu'),
        clustering=so.FastClusteringConfig(num_clusters=-1, threshold=0.5))
    if not config.validate():
        raise ValueError('invalid local diarization model configuration')
    diarizer = so.OfflineSpeakerDiarization(config)
    if diarizer.sample_rate != 16000:
        raise ValueError('use a segmentation model for 16 kHz audio')
    return [(t.start, t.end, t.speaker) for t in diarizer.process(samples).sort_by_start_time()]


def run(audio, models, out, threads=4, language='zh'):
    os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    if language == 'zh':
        from opencc import OpenCC
        convert = OpenCC('s2tw').convert
    else:
        convert = str
    if out.exists() or audio.suffix.lower() not in ('.wav', '.m4a', '.mp3'):
        raise ValueError('use local audio and a new output directory')
    with audio.open('rb') as stream:
        samples = normalize(decode_audio(stream, sampling_rate=RATE))
    options = VadOptions(min_silence_duration_ms=500, min_speech_duration_ms=200,
                         max_speech_duration_s=14, speech_pad_ms=240)
    regions = get_speech_timestamps(samples, options)
    segmentation = models/'sherpa-onnx-pyannote-segmentation-3-0'/'model.onnx'
    embedding = models/'nemo_en_titanet_small.onnx'
    turns = diarize(samples, segmentation, embedding, threads) if regions else []
    engine = WhisperModel(str(models/'medium'), device='cpu', compute_type='int8',
                          cpu_threads=threads, local_files_only=True)

    def infer(a, b, retry):
        segments, _ = engine.transcribe(samples[a:b], language=language, beam_size=5 if retry else 3,
                                        vad_filter=False, temperature=0.0, condition_on_previous_text=False,
                                        repetition_penalty=1.12 if retry else 1.0, word_timestamps=False)
        return convert(' '.join(s.text.strip() for s in segments))

    rows, audit = [], []
    pos = 0
    for a, b in intervals(regions, len(samples)):
        if a > pos:
            audit.append(dict(start=pos/RATE, end=a/RATE, status='vad_skip'))
        group, checks = recognize(a, b, infer)
        for row in group:
            row['speaker'] = speaker(row['start'], row['end'], turns)
        rows.extend(group)
        audit.extend(checks)
        pos = b
    if pos < len(samples):
        audit.append(dict(start=pos/RATE, end=len(samples)/RATE, status='vad_skip'))
    publish(out, flag_runs(rows, audit), audit, len(samples)/RATE)
    verify(out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--audio', type=Path)
    parser.add_argument('--models', type=Path)
    parser.add_argument('--language', default='zh')
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    if args.verify:
        verify(args.output)
    elif not args.audio or not args.models or not args.models.is_dir() or args.threads < 1:
        parser.error('specify --audio and --models and a positive thread count')
    else:
        run(args.audio, args.models, args.output, args.threads, args.language)
