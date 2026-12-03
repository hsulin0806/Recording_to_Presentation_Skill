"""Synthesize -> transcribe (separate process) -> score independent ground truth."""
import argparse
from collections import Counter
import difflib
import json
from pathlib import Path
import re
import subprocess
import sys
import wave

SCRIPT = Path(__file__).resolve().parents[1] / 'recording-to-presentation/scripts/transcribe.py'
TITLE = 'Synthetic pilot discussion'
# Voice IDs are used only by the fixture generator, never supplied to ASR.
TURNS = [(0, 'I propose a pilot program. My plan is to open the library on Sunday mornings.'),
         (3, 'I reject that plan. We should not open the library on Sunday mornings.'),
         (0, 'Understood. The pilot is rejected. The owner is still unassigned. Nobody owns this project.'),
         (3, 'There is no deadline. We have not set a date.')]


def synthesize(models, folder):
    import numpy as np
    import sherpa_onnx as s
    root = models / 'vits-piper-en_US-libritts_r-medium'
    vits = s.OfflineTtsVitsModelConfig(model=str(root/'en_US-libritts_r-medium.onnx'),
                                       tokens=str(root/'tokens.txt'), data_dir=str(root/'espeak-ng-data'),
                                       noise_scale=0.35, noise_scale_w=0.4)
    model = s.OfflineTtsModelConfig(vits=vits, num_threads=2)
    tts = s.OfflineTts(s.OfflineTtsConfig(model=model))
    truth = []
    rate = tts.sample_rate
    with wave.open(str(folder/'meeting.wav'), 'wb') as wav:
        wav.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        for sid, text in TURNS:
            wav.writeframes(bytes(2 * rate))
            start = wav.getnframes() / rate
            audio = tts.generate(text, sid=sid, speed=0.85)
            assert audio.sample_rate == rate and len(audio.samples) > rate
            pcm = np.rint(np.clip(audio.samples, -1, 1) * 32767).astype('<i2')
            wav.writeframes(pcm.tobytes())
            truth.append(dict(voice_id=sid, start=start, end=wav.getnframes()/rate, text=text))
        wav.writeframes(bytes(2 * rate))
    (folder/'ground-truth.json').write_text(json.dumps(truth, indent=2)+'\n', encoding='utf-8')
    return truth


def words(text):
    return re.findall(r'[a-z]+', text.lower())


def check(folder, truth):
    obj = json.loads((folder/'transcript.json').read_text(encoding='utf-8'))
    assert set(obj) == {'title', 'segments'} and obj['title'] == TITLE
    turns = [[] for _ in truth]
    previous = 0
    for i, seg in enumerate(obj['segments'], 1):
        assert set(seg) == {'id', 'start', 'end', 'speaker', 'text'} and seg['id'] == f's{i}'
        a, b = seg['start'], seg['end']
        assert previous <= a <= b <= truth[-1]['end'] + 1 and seg['text'].strip()
        previous = a
        center = (a+b)/2
        idx = min(range(len(truth)), key=lambda j: max(truth[j]['start']-center, center-truth[j]['end'], 0))
        turns[idx].append(seg)
    owners = {}
    for expected, fragments, cues in zip(truth, turns, [('i propose a pilot program', 'open the library'), ('i reject that plan', 'we should not open the library'),
                                                       ('the pilot is rejected', 'the owner is still unassigned', 'nobody owns this project'), ('there is no deadline', 'we have not set a date')]):
        text = ' '.join(' '.join(words(f['text'])) for f in fragments)
        score = difflib.SequenceMatcher(None, words(expected['text']), words(text)).ratio()
        assert score >= 0.80 and all(c in text for c in cues), (expected, text, score)
        counts = Counter()
        for f in fragments:
            counts[f['speaker']] += len(words(f['text']))
        label, n = counts.most_common(1)[0]
        assert re.fullmatch(r'Speaker \d+', label) and n >= 0.75 * sum(counts.values()), counts
        assert owners.setdefault(expected['voice_id'], label) == label, owners
        print(f"voice {expected['voice_id']} -> {label}; word similarity {score:.3f}; {text}")
    assert len(set(owners.values())) == 2, owners


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runtime', required=True, type=Path)
    p.add_argument('--out-dir', type=Path, help='new directory only; default: RUNTIME/qa')
    args = p.parse_args()
    m = args.runtime.resolve()/'models'
    q = (args.out_dir or args.runtime/'qa').resolve()
    if q.is_relative_to(SCRIPT.parents[2]):
        p.error('QA artifacts must be outside the repository')
    if q.exists():
        p.error('QA output directory already exists; choose a new one')
    q.mkdir(parents=True, exist_ok=False)
    truth = synthesize(m, q)
    subprocess.run([sys.executable, '-B', str(SCRIPT), str(q/'meeting.wav'), '--output', str(q/'transcript.json'),
                    '--asr-model', str(m/'small.en'), '--segmentation', str(m/'sherpa-onnx-pyannote-segmentation-3-0/model.onnx'),
                    '--embedding', str(m/'nemo_en_titanet_small.onnx'), '--language', 'en', '--title', TITLE], check=True)
    check(q, truth)


if __name__ == '__main__':
    main()
