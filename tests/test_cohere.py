import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'recording-to-presentation' / 'scripts'))
import cohere_local as asr
sys.path.pop(0)


class Quality(unittest.TestCase):
    def test_loop(self):
        self.assertEqual(asr.problem('請確認資料。' * 20, 15), 'loop')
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
