"""Exercise render manifest checks without creating media or running FFmpeg."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import check_video


class RenderManifestTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.video = Path(temp.name) / 'input.bin'
        self.video.write_bytes(b'fixture')
        self.manifest = self.video.with_name('run.json')
        self.report = self.video.with_name('check.json')
        self.spec = dict(width=64, height=48, fps=8, frames=4, duration=0.5, audio=False)

    def check(self, expected):
        data = dict(status='RENDERED', video_sha256=check_video.sha256(self.video), expected=expected)
        self.manifest.write_text(json.dumps(data), encoding='utf-8')
        args = ['check_video.py', str(self.video), '--manifest', str(self.manifest), '--out', str(self.report)]
        header = dict(has_video=True, has_audio=False, width=64, height=48, fps=8, duration=0.5)
        with patch.object(sys, 'argv', args), patch.object(sys, 'stdout', io.StringIO()), \
                patch.object(check_video, 'ffmpeg_path', return_value='unused'), \
                patch.object(check_video, 'probe', return_value=header), \
                patch.object(check_video, 'decode_frames', return_value=4):
            return check_video.main()

    def test_invalid_specs_do_not_write_reports(self):
        cases = [None, [], {}, dict(self.spec, fps=float('nan')), dict(self.spec, duration='0.5'),
                 dict(self.spec, frames=True), dict(self.spec, audio=0)]
        for key in self.spec:
            partial = self.spec.copy()
            del partial[key]
            cases.append(partial)
        for index, spec in enumerate(cases):
            with self.subTest(spec=spec):
                self.report = self.video.with_name(f'check-{index}.json')
                with self.assertRaisesRegex(ValueError, 'expected'):
                    self.check(spec)
                self.assertFalse(self.report.exists())

    def test_complete_spec_passes(self):
        self.assertEqual(self.check(self.spec), 0)
        self.assertEqual(json.loads(self.report.read_text(encoding='utf-8'))['status'], 'PASS')

    def test_complete_spec_still_checks_frame_count(self):
        self.assertEqual(self.check(dict(self.spec, frames=5)), 1)
        self.assertEqual(json.loads(self.report.read_text(encoding='utf-8'))['status'], 'FAIL')
