"""Run with python -IB -X utf8 portable/mac_ocr_test.py on the target machine."""
import base64
import json
from pathlib import Path
from types import SimpleNamespace
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mac_ocr as ocr

FIXTURE = base64.b64decode(ocr._SMOKE, validate=True)


class TestBridge(unittest.TestCase):
    def test_rows(self):
        self.assertEqual(ocr._rows([
            (.5, .82, .06, 'threadIdx.x;'), (.02, .5, .05, 'A. 128'),
            (.01, .81, .07, 'int t ='), (.02, .2, .04, 'B. 256'),
        ]), 'int t = threadIdx.x;\nA. 128\nB. 256')

    def test_png_bounds(self):
        for mode in ('code', 'text'):
            self.assertTrue(ocr._valid(FIXTURE, mode))
        with patch.object(sys, 'platform', 'darwin'), patch.object(subprocess, 'run') as run:
            self.assertFalse(ocr.recognize(b'', 'code')['ok'])
            self.assertFalse(ocr.recognize(FIXTURE, 'path')['ok'])
            self.assertFalse(ocr.recognize(FIXTURE.ljust(ocr._MAX+1, b'\x00'), 'text')['ok'])
            for w, h in [(0, 24), (800, 3300), (3200, 2800)]:
                self.assertFalse(ocr.recognize(FIXTURE[:16]+struct.pack('>II', w, h)+FIXTURE[24:], 'text')['ok'])
            run.assert_not_called()

    def test_communication(self):
        result = dict(ok=True, lang='zh-Hans / en-US', text='线程 CUDA 128')
        child = SimpleNamespace(returncode=0, stdout=json.dumps(result).encode())
        with patch.object(sys, 'platform', 'darwin'), patch.object(subprocess, 'run', return_value=child) as run:
            self.assertEqual(ocr.recognize(FIXTURE, 'text'), result)
            self.assertEqual(run.call_args.args[0][-2:], ['--worker', 'text'])
            self.assertEqual(run.call_args.kwargs['input'], FIXTURE)
            self.assertNotIn('shell', run.call_args.kwargs)
            child.returncode = 1
            self.assertFalse(ocr.recognize(FIXTURE, 'text')['ok'])
            child.returncode = 0
            for bad in [b'not json', b'null', b'{"ok":true}', b'{"ok":true,"text":" "}']:
                child.stdout = bad
                self.assertFalse(ocr.recognize(FIXTURE, 'text')['ok'])
            run.side_effect = subprocess.TimeoutExpired('ignored', 35)
            self.assertIn('35', ocr.recognize(FIXTURE, 'code')['error'])
            run.side_effect = FileNotFoundError()
            self.assertFalse(ocr.recognize(FIXTURE, 'code')['ok'])

    def test_integration(self):
        page = "['windows','Windows 原版'] Windows 本机识别 Windows OCR Windows 的相机隐私设置".encode()
        scan = SimpleNamespace(__file__=str(HERE.parent/'scan_local.py'), recognize=None)
        simple = SimpleNamespace(ROOT=HERE.parent, fresh_page=lambda data, attached=False: data)
        with patch.dict(sys.modules, scan_local=scan, simple=simple):
            with patch.object(sys, 'platform', 'win32'):
                ocr.install(HERE.parent)
                self.assertIsNone(scan.recognize)
                self.assertEqual(simple.fresh_page(page), page)
            with patch.object(sys, 'platform', 'darwin'):
                for _ in range(2):
                    ocr.install(HERE.parent)
                self.assertIs(scan.recognize, ocr.recognize)
                label = simple.fresh_page(page, False).decode()
                self.assertIn("['windows','Apple Vision']", label)
                self.assertNotIn('Windows', label)
                self.assertIn('macOS', label)
                with self.assertRaises(RuntimeError):
                    ocr.install(HERE)

    @unittest.skipUnless(sys.platform == 'darwin', 'Requires actual Apple Vision')
    def test_macos(self):
        ocr.prepare(HERE.parent)
        code = ocr.recognize(FIXTURE, 'code')
        self.assertTrue(code['ok'], code)
        self.assertIn('128', code['text'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
