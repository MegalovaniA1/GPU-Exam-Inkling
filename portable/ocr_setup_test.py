"""Setup behaviour tests, no network or real models."""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import ocr_setup as ocr


class Setup(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.dst=self.home/'exam-ocr'
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(ocr,'MODEL_SHA',hashlib.sha256(b'model').hexdigest()))
        self.enterContext(patch.object(ocr,'DET_SHA',hashlib.sha256(b'det').hexdigest()))
        self.enterContext(patch.object(ocr.sys,'platform','win32'))
        self.run_proc=self.enterContext(patch.object(ocr.subprocess,'run',side_effect=AssertionError('unexpected pip')))

    def fake_build(self,work,dst):
        dst.mkdir()
        for package in ('numpy','onnxruntime','cv2'):
            (dst/package).mkdir()
            (dst/package/'__init__.py').touch()
        for fn in ('LICENSE.rapidocr','MODEL_LICENSES.md'):
            (dst/fn).touch()
        (dst/'rec.onnx').write_bytes(b'model')
        (dst/'det.onnx').write_bytes(b'det')
        (dst/ocr.MARK).write_text(json.dumps(ocr._stamp()),encoding='utf8')

    def test_offline_no_install_or_writes(self):
        self.assertFalse(ocr.prepare(self.home,offline=True))
        self.assertEqual(list(self.home.iterdir()),[])
        self.run_proc.assert_not_called()

    def test_published_build_offline_and_cached(self):
        with patch.object(ocr,'_build',side_effect=self.fake_build) as build:
            self.assertTrue(ocr.prepare(self.home))
            self.assertTrue(ocr.ready(self.home))
            self.assertTrue(ocr.prepare(self.home,offline=True))
            self.assertTrue(ocr.prepare(self.home))
            self.assertEqual(build.call_count,1)
        self.assertEqual(list(self.home.iterdir()),[self.dst])

    def test_corrupt_model_and_missing_package(self):
        self.fake_build(self.home,self.dst)
        (self.dst/'rec.onnx').write_bytes(b'bad')
        self.assertFalse(ocr.prepare(self.home,offline=True))
        with patch.object(ocr,'_build',side_effect=self.fake_build):
            self.assertTrue(ocr.prepare(self.home))
        (self.dst/'cv2/__init__.py').unlink()
        self.assertFalse(ocr.prepare(self.home,offline=True))

    def test_preserve_unmanaged_directory(self):
        self.dst.mkdir()
        (self.dst/'local.txt').write_bytes(b'keep')
        self.assertFalse(ocr.prepare(self.home))
        self.assertEqual((self.dst/'local.txt').read_bytes(),b'keep')
        self.run_proc.assert_not_called()

    def test_upgrade_detector_only_and_offline_fallback(self):
        self.fake_build(self.home,self.dst)
        det=self.dst/'det.onnx'
        det.unlink()
        with patch.object(ocr,'_build',side_effect=RuntimeError('no network')) as add:
            self.assertTrue(ocr.prepare(self.home,offline=True))
            add.assert_not_called()
            self.assertTrue(ocr.prepare(self.home))
            self.assertTrue(add.call_args.kwargs['det_only'])
        self.assertFalse(det.exists())
        self.assertEqual((self.dst/'rec.onnx').read_bytes(),b'model')
        det.write_bytes(b'other')
        self.assertFalse(ocr.detector_ready(self.dst))
        self.assertTrue(ocr.prepare(self.home))
        self.assertEqual(det.read_bytes(),b'other')

    def test_failed_build_keeps_previous(self):
        self.fake_build(self.home,self.dst)
        (self.dst/'rec.onnx').write_bytes(b'previous')
        with patch.object(ocr,'_build',side_effect=RuntimeError('no wheel')):
            self.assertFalse(ocr.prepare(self.home))
        self.assertEqual((self.dst/'rec.onnx').read_bytes(),b'previous')
        self.assertEqual(list(self.home.iterdir()),[self.dst])

    def test_failed_publish_rolls_back(self):
        self.fake_build(self.home,self.dst)
        (self.dst/'rec.onnx').write_bytes(b'previous')
        rename=Path.rename
        def failed(src,target):
            if src.name=='new':
                raise OSError('file busy')
            return rename(src,target)
        with patch.object(ocr,'_build',side_effect=self.fake_build),patch.object(Path,'rename',failed):
            self.assertFalse(ocr.prepare(self.home))
        self.assertEqual((self.dst/'rec.onnx').read_bytes(),b'previous')

    def test_unsupported_mac_does_not_download(self):
        with patch.object(ocr.sys,'platform','darwin'):
            for machine,release in [('x86_64','15.2'),('arm64','14.3')]:
                with patch.object(ocr.platform,'machine',return_value=machine), \
                     patch.object(ocr.platform,'mac_ver',return_value=(release,(),machine)):
                    self.assertFalse(ocr.prepare(self.home))
        self.run_proc.assert_not_called()


if __name__=='__main__':
    unittest.main()
