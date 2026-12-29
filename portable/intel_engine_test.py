"""Offline unit tests. Place TEMP or TMPDIR on a disposable project volume."""
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import intel_engine as engine


class IntelBuildTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix='intel-test-')
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve() / '带空格的 路径'
        self.root.mkdir()
        system = patch.object(engine.sys, 'platform', 'darwin')
        processor = patch.object(engine.platform, 'machine', return_value='x86_64')
        self.addCleanup(system.stop)
        self.addCleanup(processor.stop)
        system.start()
        processor.start()

    @staticmethod
    def emit(stage):
        f = stage / 'fake.exe'
        f.write_bytes(b'local test')
        f.chmod(0o755)
        return f

    def test_reuse_is_offline_and_checks_hash(self):
        with patch.object(engine, '_build', side_effect=self.emit) as build:
            engine.ensure(self.root)
            engine.ensure(self.root, offline=True)
            engine.ensure(self.root)
            build.assert_called_once()
            exe = engine.verify(self.root)
            exe.write_bytes(b'changed')
            with self.assertRaises(RuntimeError):
                engine.ensure(self.root)
            self.assertEqual(exe.read_bytes(), b'changed')
        self.assertEqual([x.name for x in self.root.iterdir()], ['portable-bin'])

    def test_declines_missing_or_unmanaged_binary(self):
        with patch.object(engine, '_build') as build:
            with self.assertRaises(RuntimeError):
                engine.ensure(self.root, offline=True)
            with patch.object(engine.platform, 'machine', return_value='arm64'):
                with self.assertRaises(RuntimeError):
                    engine.ensure(self.root)
            exe, _ = engine._targets(self.root)
            exe.parent.mkdir()
            exe.write_bytes(b'other service')
            with self.assertRaises(RuntimeError):
                engine.ensure(self.root)
            self.assertEqual(exe.read_bytes(), b'other service')
            build.assert_not_called()

    def test_failure_leaves_no_binary(self):
        with patch.object(engine, '_build', side_effect=RuntimeError('test error')):
            with self.assertRaises(RuntimeError):
                engine.ensure(self.root)
        self.assertFalse(any(x.is_file() for x in self.root.rglob('*')))

    def test_release_hash_before_build(self):
        path = self.root / 'source.tar.gz'
        path.write_bytes(b'bad')
        with patch.object(engine.subprocess, 'run'):
            for size in (3, 5):
                with self.assertRaises(RuntimeError):
                    engine._fetch(engine.SOURCE_URL, path, size, engine.SOURCE_SHA)

    def test_extract_filters(self):
        archive = self.root / 'test.tar.gz'
        source = 'llama.cpp-' + engine.COMMIT
        for path in (source + '/../other.txt', 'wrong/CMakeLists.txt'):
            with tarfile.open(archive, 'w:gz') as t:
                entry = tarfile.TarInfo(path)
                entry.size = 5
                t.addfile(entry, io.BytesIO(b'hello'))
            with self.assertRaises(RuntimeError):
                engine._unpack(archive, self.root)
            self.assertFalse((self.root / 'other.txt').exists())

    def test_no_implicit_backend_or_ui_download(self):
        for flag in ('-DBUILD_SHARED_LIBS=OFF', '-DGGML_METAL=OFF',
                     '-DLLAMA_USE_PREBUILT_UI=OFF', '-DLLAMA_OPENSSL=OFF'):
            self.assertIn(flag, engine.OPTIONS)


if __name__ == '__main__':
    unittest.main()
