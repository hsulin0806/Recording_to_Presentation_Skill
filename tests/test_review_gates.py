"""Release regressions: immutable transcripts and polarity-sensitive fixture."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import audio_e2e as qa
sys.path.insert(0, str(qa.SCRIPT.parent))
import transcribe as asr


class ReleaseGates(unittest.TestCase):
    def test_preexisting_transcript_is_not_touched(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ('wave', 'seg', 'emb', 'model.bin', 'config.json', 'tokenizer.json'):
                (root/name).touch()
            dest = root/'approved.json'
            dest.write_bytes(b'approved transcript')
            argv = ['transcribe', str(root/'wave'), '--output', str(dest), '--asr-model', str(root), '--segmentation', str(root/'seg'), '--embedding', str(root/'emb')]
            # Destination must be outside the model directory to exercise the overwrite gate.
            model = root/'models'; model.mkdir()
            for name in ('model.bin', 'config.json', 'tokenizer.json'): (root/name).rename(model/name)
            argv[argv.index('--asr-model')+1] = str(model)
            with mock.patch.object(sys, 'argv', argv), mock.patch.object(asr,'transcribe',return_value={}) as run:
                with self.assertRaises(SystemExit): asr.main()
                run.assert_not_called()
            self.assertEqual(dest.read_bytes(), b'approved transcript')

    def test_reversed_outcome_is_not_accepted(self):
        truth=[dict(voice_id=v,start=i*4,end=i*4+3,text=t) for i,(v,t) in enumerate(qa.TURNS)]
        rows=[dict(id=f's{i+1}',start=t['start'],end=t['end'],text=t['text'],speaker=f'Speaker {1+i%2}') for i,t in enumerate(truth)]
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'transcript.json'
            def save(): path.write_text(json.dumps(dict(title=qa.TITLE,segments=rows)), encoding='utf8')
            save(); qa.check(path.parent, truth)
            rows[1]['text']='I do not reject that plan. We should open the library on Sunday mornings.'
            save()
            with self.assertRaises(AssertionError): qa.check(path.parent, truth)
