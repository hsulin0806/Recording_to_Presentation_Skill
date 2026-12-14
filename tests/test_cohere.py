import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'recording-to-presentation' / 'scripts'))
import cohere_local as asr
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

    def test_voice_ranges(self):
        self.assertEqual(asr.ranges([False]*100, 48000), [])
        self.assertEqual(asr.ranges([True]*10, 4800), [(0, 4800)])
        pairs = asr.ranges([True]*950, 456000)
        self.assertEqual(pairs[-1][1], 456000)
        self.assertTrue(all(a < b and b-a <= 240000 for a,b in pairs))
        self.assertTrue(all(x[1] == y[0] for x,y in zip(pairs,pairs[1:])))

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

    def test_cap_and_empty_are_distinct(self):
        self.assertTrue(asr.capped(40, 40, 7, [1, 2]))
        self.assertFalse(asr.capped(40, 40, 2, [1, 2]))
        self.assertFalse(asr.capped(39, 40, 7, 1))
        for value, status in [(None, 'token_limit'), ('', 'empty'), ('確認'*15, 'repetition')]:
            rows, checks = asr.recognize(0, 48000, lambda *_: value)
            self.assertFalse(rows)
            self.assertEqual(checks[0]['status'], status)
            self.assertEqual(checks[0]['original'], status)

    def test_failed_is_audit_only(self):
        import json
        with TemporaryDirectory() as d:
            p = Path(d) / 'failed'
            with self.assertRaisesRegex(ValueError, 'FAILED'):
                asr.publish(p, [], [dict(start=0, end=2, status='token_limit')], 2)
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
            audit[-1]['status'] = 'loop'
            with self.assertRaises(ValueError):
                asr.publish(Path(d)/'bad', rows, audit, 6)


if __name__ == '__main__':
    unittest.main()
