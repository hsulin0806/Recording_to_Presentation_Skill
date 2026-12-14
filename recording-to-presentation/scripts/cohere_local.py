"""Optional offline Mandarin ASR. Timings are estimates; no speaker inference."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re

RATE = 16000
FRAME = 480


def problem(text, seconds):
    compact = ''.join(c for c in text.casefold() if c.isalnum())
    if not compact:
        return 'empty'
    if re.search(r'(.{1,48})\1{4,}', compact) or re.search(r'(.{4,48})\1{3,}', compact):
        return 'repetition'
    if len(compact) > max(24, 20 * seconds):
        return 'low_confidence'
    return None


def ranges(flags, size):
    """Pad voiced frames by 240 ms, merge nearby turns and bound inference."""
    groups = []
    for i, voiced in enumerate(flags):
        if not voiced:
            continue
        left, right = max(0, (i - 8) * FRAME), min(size, (i + 9) * FRAME)
        if groups and left <= groups[-1][1]:
            groups[-1][1] = right
        else:
            groups.append([left, right])
    result = []
    for start, end in groups:
        while end - start > 15 * RATE:
            stop = start + 12 * RATE
            result.append((start, stop))
            start = stop
        result.append((start, end))
    return result


def capped(steps, limit, last, eos):
    stops = eos if isinstance(eos, (list, tuple)) else (eos,)
    return steps >= limit and last not in stops


def recognize(a, b, infer, retry=False):
    value = infer(a, b, retry)
    text = ' '.join((value or '').split())
    reason = 'token_limit' if value is None else problem(text, (b-a)/RATE)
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
        elif window['status'] in ('empty', 'token_limit', 'repetition', 'low_confidence'):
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


def decode(path):
    import av
    import numpy as np
    fmt = {'.wav': 'wav', '.m4a': 'mov', '.mp3': 'mp3'}[path.suffix.lower()]
    res = av.AudioResampler(format='s16', layout='mono', rate=RATE)
    parts = []
    with path.open('rb') as stream, av.open(stream, format=fmt, options={'protocol_whitelist': 'file'}) as src:
        for frame in src.decode(audio=0):
            parts.extend(y.to_ndarray().reshape(-1) for y in res.resample(frame))
        parts.extend(y.to_ndarray().reshape(-1) for y in res.resample(None))
    return np.concatenate(parts).astype(np.float32)/32768


def transcribe(audio, model_dir):
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    import torch
    import webrtcvad
    from opencc import OpenCC
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
    torch.set_num_threads(4)
    converter = OpenCC('s2tw')
    vad = webrtcvad.Vad(2)
    pcm = (audio*32768).astype('<i2').tobytes()
    flags = [vad.is_speech(pcm[i:i+960].ljust(960, b'\0'), RATE) for i in range(0, len(pcm), 960)]
    opts = dict(local_files_only=True, trust_remote_code=False)
    proc = AutoProcessor.from_pretrained(str(model_dir), **opts)
    model = AutoModelForSpeechSeq2Seq.from_pretrained(str(model_dir), dtype=torch.float32, **opts).eval()

    def infer(a, b, retry):
        batch = proc.apply_transcription_request(audio[a:b], language='zh', transcript_mode='verbatim')
        batch = batch.to(model.device, dtype=model.dtype)
        cap = max(40, int((b-a)/RATE*18)+24)
        # Count decoding steps without retaining scores or counting prompt tokens.
        steps = 0

        def count_step(input_ids, scores):
            nonlocal steps
            steps += 1
            return scores

        with torch.inference_mode():
            result = model.generate(**batch, return_alignment_logits=True, do_sample=False,
                                    logits_processor=[count_step], max_new_tokens=cap,
                                    repetition_penalty=1.12 if retry else 1.04)
        sequence = result.sequences
        # Reject possible cap exhaustion rather than accepting a truncated cue.
        if capped(steps, cap, sequence[0, -1].item(), model.generation_config.eos_token_id):
            return None
        return converter.convert(proc.decode(sequence, skip_special_tokens=True)[0])

    rows, audit = [], []
    pos = 0
    for a, b in ranges(flags, len(audio)):
        if a > pos:
            audit.append(dict(start=pos/RATE, end=a/RATE, status='vad_skip'))
        group, checks = recognize(a, b, infer)
        rows.extend(group)
        audit.extend(checks)
        pos = b
    if pos < len(audio):
        audit.append(dict(start=pos/RATE, end=len(audio)/RATE, status='vad_skip'))
    return flag_runs(rows, audit), audit


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio', type=Path)
    parser.add_argument('model', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if not args.model.is_dir() or not args.audio.is_file() or args.output.exists():
        parser.error('supply local audio, local model directory and a new output directory')
    samples = decode(args.audio)
    cues, windows = transcribe(samples, args.model)
    publish(args.output, cues, windows, len(samples)/RATE)
    verify(args.output)
