"""Synthetic ASR device policy tests; no models, network, or GPU required."""
from array import array
from contextlib import redirect_stderr
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve().parents[1] / 'recording-to-presentation/scripts/transcribe.py'
spec = importlib.util.spec_from_file_location('transcribe', SCRIPT)
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.args = NS(device='auto', asr_model=Path('synthetic-model'), threads=1, language='en')
        # Silence followed by a synthetic voiced interval. Never send the full input to the probe.
        self.samples = array('f', [0]) * 80000 + array('f', [0.25, -0.25]) * 32000
        self.turns = [(5, 9, 0)]
        self.log = io.StringIO()
        self.backend = Mock()
        self.backend.model.device = 'cuda'
        self.backend.model.compute_type = 'float16'
        self.segment = NS(words=None, start=5, end=6, text=' example')
        self.backend.transcribe.return_value = (iter([self.segment]), None)

    def run_asr(self, outcome=None):
        def load(path, *, device, **kwargs):
            self.loads.append(device)
            self.backend.model.device = device
            self.backend.model.compute_type = kwargs['compute_type']
            self.assertTrue(kwargs['local_files_only'])
            return self.backend
        self.loads = []
        with patch.dict(sys.modules, faster_whisper=NS(WhisperModel=load)), redirect_stderr(self.log), \
                patch.object(subprocess, 'run', side_effect=outcome) as self.worker:
            return cli.transcribe_segments(self.args, self.samples, self.turns)

    def test_cpu_skips_probe_and_returns_aligned_result(self):
        self.args.device = 'cpu'
        result = self.run_asr()
        self.worker.assert_not_called()
        self.assertEqual(self.loads, ['cpu'])
        self.assertEqual(result, [dict(id='s1', start=5, end=6, text='example', speaker='unknown')])
        self.assertIn('selected=cpu', self.log.getvalue())
        self.assertIn('diarization=cpu', self.log.getvalue())
        self.assertIn('ASR completed backend=cpu status=completed segments=1 ', self.log.getvalue())

    def test_verified_probe_uses_only_voiced_excerpt_then_runs_full_cuda_once(self):
        def ok(cmd, **kwargs):
            clip = array('f'); clip.frombytes(kwargs['input'])
            self.assertGreater(len(clip), 0)
            self.assertLessEqual(len(clip), 3 * 16000)
            self.assertTrue(all(abs(x) == 0.25 for x in clip))
            self.assertGreater(kwargs['timeout'], 0)
            return subprocess.CompletedProcess(cmd, 0, b'cuda-probe-ok\n', b'')
        result = self.run_asr(ok)
        self.assertEqual(result[0]['text'], 'example')
        self.assertEqual(self.loads, ['cuda'])
        self.assertIn('selected=cuda', self.log.getvalue())
        self.assertIn('ASR completed backend=cuda status=completed segments=1 ', self.log.getvalue())
        self.assertIs(self.backend.transcribe.call_args.args[0], self.samples)

    def test_verified_cuda_with_no_emitted_text_reports_no_speech(self):
        blank = NS(words=None, start=5, end=6, text=' \t')
        for decoded in ([], [blank]):
            with self.subTest(decoded=decoded):
                self.log.seek(0); self.log.truncate()
                self.backend.transcribe.return_value = (iter(decoded), None)
                probe = subprocess.CompletedProcess([], 0, b'cuda-probe-ok\n', b'')
                self.assertEqual(self.run_asr([probe]), [])
                self.assertNotIn('ASR completed', self.log.getvalue())
                self.assertIn('backend=cuda status=no_speech segments=0 ', self.log.getvalue())

    def test_probe_crash_timeout_or_missing_success_marker_falls_back(self):
        for request in ('auto', 'cuda'):
            self.args.device = request
            for outcome in ([subprocess.CompletedProcess([], 3221225477, b'', b'')],
                            subprocess.TimeoutExpired([], 90), [subprocess.CompletedProcess([], 0, b'', b'')]):
                with self.subTest(request=request, outcome=outcome):
                    self.log.seek(0); self.log.truncate()
                    self.backend.transcribe.return_value = (iter([self.segment]), None)
                    self.assertEqual(self.run_asr(outcome)[0]['text'], 'example')
                    self.assertEqual(self.loads, ['cpu'])
                    self.assertIn('selected=cpu', self.log.getvalue())
                    self.assertIn('probe', self.log.getvalue())
                    self.assertNotIn('selected=cuda', self.log.getvalue())

    def test_no_speech_turn_means_no_cuda_claim(self):
        self.turns = []
        self.run_asr()
        self.worker.assert_not_called()
        self.assertEqual(self.loads, ['cpu'])
        self.assertIn('voiced', self.log.getvalue())

    def test_full_generator_failure_is_not_retried(self):
        def failing():
            yield self.segment
            raise RuntimeError('full pass failed')
        self.backend.transcribe.return_value = (failing(), None)
        with self.assertRaisesRegex(RuntimeError, 'full pass failed'):
            self.run_asr([subprocess.CompletedProcess([], 0, b'cuda-probe-ok\n', b'')])
        self.assertEqual(self.loads, ['cuda'])
        self.backend.transcribe.assert_called_once()

    def test_probe_exhausts_generator_and_disables_silence_skipping(self):
        def failing():
            yield self.segment
            raise RuntimeError('late CUDA error')
        self.backend.transcribe.return_value = (failing(), None)
        with self.assertRaisesRegex(RuntimeError, 'late CUDA error'):
            cli.exercise_probe(self.backend, self.samples, 'en')
        self.assertIs(self.backend.transcribe.call_args.kwargs['vad_filter'], False)
        self.assertIs(self.backend.transcribe.call_args.kwargs['word_timestamps'], True)

    def test_probe_rejects_cpu_backend_or_empty_decode(self):
        self.backend.model.device = 'cpu'
        with self.assertRaisesRegex(RuntimeError, 'device'):
            cli.exercise_probe(self.backend, self.samples, 'en')
        self.backend.model.device = 'cuda'
        self.backend.transcribe.return_value = (iter([]), None)
        with self.assertRaisesRegex(RuntimeError, 'segment'):
            cli.exercise_probe(self.backend, self.samples, 'en')


if __name__ == '__main__':
    unittest.main()
