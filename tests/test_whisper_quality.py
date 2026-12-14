import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'recording-to-presentation' / 'scripts'))
import whisper_quality as asr
sys.path.pop(0)


class Quality(unittest.TestCase):
    def test_loop(self):
        self.assertEqual(asr.problem('請確認資料。' * 20, 15), 'repetition')
        self.assertIsNone(asr.problem('可以，可以，但不要刪除。', 3))
        self.assertEqual(asr.problem('...', 2), 'empty')

    def test_redecode(self):
        def infer(a, b, retry):
            return '請確認。' * 20 if not retry else '保留原始資料。'
        rows, audit = asr.recognize(0, 96000, infer)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['end'], rows[1]['start'])
        self.assertTrue(all(x['retry'] for x in audit))
        rows, audit = asr.recognize(0, 96000, lambda *_: '')
        self.assertFalse(rows)
        self.assertTrue(all(x['status'] == 'empty' for x in audit))

    def test_intervals(self):
        parts = asr.intervals([{'start': 16000, 'end': 516000}], 520000)
        self.assertEqual(parts[0][0], 16000)
        self.assertEqual(parts[-1][1], 516000)
        self.assertTrue(all(0 < b-a <= 240000 for a,b in parts))
        self.assertTrue(all(x[1] == y[0] for x,y in zip(parts,parts[1:])))
        self.assertEqual(asr.intervals([], 16000), [])

    def test_speakers(self):
        turns = [(0, 2, 3), (1, 3, 8), (4, 6, 3)]
        self.assertEqual(asr.speaker(0, 1, turns), 'Speaker 1')
        self.assertEqual(asr.speaker(1, 2, turns), 'overlap')
        self.assertEqual(asr.speaker(0, 3, turns), 'unknown')
        self.assertEqual(asr.speaker(4, 6, turns), 'Speaker 1')

    def test_partial_is_saved_but_not_accepted(self):
        import json
        with TemporaryDirectory() as d:
            p = Path(d) / 'review'
            rows, checks = asr.recognize(0, 32000, lambda *_: '保留原始資料。')
            checks.append(dict(start=2, end=4, status='empty'))
            with self.assertRaisesRegex(ValueError, 'REVIEW_REQUIRED'):
                asr.publish(p, rows, checks, 4)
            audit = json.loads((p/'meeting-audit.json').read_bytes())
            self.assertEqual(audit['quality'], 'REVIEW_REQUIRED')
            self.assertEqual(len(audit['hashes']), 3)
            self.assertEqual(len(json.loads((p/'meeting.json').read_bytes())['segments']), 1)
            with self.assertRaisesRegex(ValueError, 'REVIEW_REQUIRED'):
                asr.verify(p)
            (p/'meeting.txt').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'inconsistent'):
                asr.verify(p)

    def test_empty_and_repetition(self):
        for value, status in [('', 'empty'), ('確認'*15, 'repetition')]:
            rows, checks = asr.recognize(0, 48000, lambda *_: value)
            self.assertFalse(rows)
            self.assertEqual(checks[0]['status'], status)
            self.assertEqual(checks[0]['original'], status)

    def test_failed_is_audit_only(self):
        import json
        with TemporaryDirectory() as d:
            p = Path(d) / 'failed'
            with self.assertRaisesRegex(ValueError, 'FAILED'):
                asr.publish(p, [], [dict(start=0, end=2, status='empty')], 2)
            self.assertFalse((p/'meeting.json').exists())
            self.assertEqual(json.loads((p/'meeting-audit.json').read_bytes())['quality'], 'FAILED')

    def test_repeated_cues_keep_unaffected_speech(self):
        rows, checks = [], []
        for i, text in enumerate(['早安'] * 4 + ['請保留資料']):
            group, audit = asr.recognize(i*16000, (i+1)*16000, lambda *_: text)
            rows.extend(group)
            checks.extend(audit)
        rows = asr.flag_runs(rows, checks)
        self.assertEqual([r['text'] for r in rows], ['請保留資料'])
        self.assertEqual([w['status'] for w in checks], ['repetition']*4 + ['speech'])
        self.assertEqual(asr.validate(rows, checks, 5), 'REVIEW_REQUIRED')

    def test_publish(self):
        with TemporaryDirectory() as d:
            rows, audit = asr.recognize(0, 96000, lambda *_: '不要刪除 AI Agent。')
            p = Path(d) / 'new'
            asr.publish(p, rows, audit, 6)
            asr.verify(p)
            with self.assertRaises(FileExistsError):
                asr.publish(p, rows, audit, 6)
            (p/'meeting.srt').write_bytes(b'corrupt')
            with self.assertRaises(ValueError):
                asr.verify(p)
            audit[-1]['status'] = 'unknown'
            with self.assertRaises(ValueError):
                asr.publish(Path(d)/'bad', rows, audit, 6)


if __name__ == '__main__':
    unittest.main()