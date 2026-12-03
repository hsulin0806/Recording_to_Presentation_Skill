"""Run with python -B tests/audio_unit.py (no ML dependencies)."""
import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

SCRIPT = Path(__file__).resolve().parents[1] / 'recording-to-presentation/scripts/transcribe.py'


class Alignment(unittest.TestCase):
    def test_boundaries_overlap_and_missing_evidence(self):
        align = runpy.run_path(str(SCRIPT))['align']
        words = [NS(start=i, end=i+1, word=' '+text) for i, text in enumerate(('I', 'agree.', 'Wait.', 'Who?', 'Neither.'))]
        result = align([NS(words=words)], [(0, 3, 13), (2, 4, 6)], 5)
        self.assertEqual([(s['id'], s['start'], s['end'], s['speaker'], s['text']) for s in result], [
            ('s1', 0, 2, 'Speaker 1', 'I agree.'), ('s2', 2, 3, 'overlap', 'Wait.'),
            ('s3', 3, 4, 'Speaker 2', 'Who?'), ('s4', 4, 5, 'unknown', 'Neither.')])

    def test_no_words_preserves_unattributed_text_and_unicode(self):
        align = runpy.run_path(str(SCRIPT))['align']
        result = align([NS(words=None, start=0, end=3, text=' 謝謝。')], [(0, 3, 9)], 2.5)
        self.assertEqual(result, [dict(id='s1', start=0, end=2.5, speaker='unknown', text='謝謝。')])


if __name__ == '__main__':
    unittest.main()
