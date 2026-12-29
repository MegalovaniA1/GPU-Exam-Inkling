"""No-network checks with tiny local fixtures. Run with --root <unpacked GPUExam>."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import weights

BASE = Path(__file__).resolve().parents[1]
loader = weights._loader


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class WeightChecks(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.app = Path(td.name) / "新 目录"
        self.old = Path(td.name) / "旧 目录"
        self.app.mkdir()
        self.old.mkdir()
        script = "setup/models.py"
        dst = self.app / script
        dst.parent.mkdir()
        shutil.copyfile(BASE / script, dst)
        self.payload = {}
        self.fetches = []
        self.official = loader(self.app)
        self.m = self.miniature(self.app)
        self.index = self.app / "course_data/library.json"
        write(self.index, json.dumps(dict(digest=self.m.EMBED_SHA, model=self.m.LABEL)).encode())
        p = patch.object(weights, "_loader", side_effect=self.miniature)
        p.start()
        self.addCleanup(p.stop)

    def miniature(self, path):
        m = loader(path)
        m.say = lambda _: None
        m.CHUNK = 64

        def small(spec, data):
            if spec.url:
                self.payload[spec.url] = data
            return spec._replace(size=len(data), sha=digest(data),
                                 first32=digest(data[:32]) if spec.first32 else "")

        manifest = b'{"mediaType":"manifest","layers":[]}'
        m.EMBED_SHA = digest(manifest)
        m.ORIGIN = small(m.ORIGIN, manifest)
        m.CONFIG = small(m.CONFIG, b'{ "example":true }')
        m.VECTOR = small(m.VECTOR, b"vector" * 72)
        m.TAG = small(m.TAG, m.local_tag(manifest))
        m.V2 = small(m.V2, manifest)
        m.MAIN = small(m.MAIN, b"GGUF" * 101)
        m.ALL = (m.ORIGIN, m.CONFIG, m.VECTOR, m.TAG, m.V2, m.MAIN)

        def mock_fetch(url, start, end, total, partial):
            self.fetches.append((url, start, end))
            data = self.payload[url]
            self.assertEqual(len(data), total)
            return data[start:end + 1]

        m.fetch = mock_fetch
        return m

    def test_version_and_index(self):
        self.assertEqual(sum(x.size for x in self.official.ALL), 12_302_463_395)
        write(self.index, b"{}")
        with self.assertRaises(ValueError):
            weights.ensure(self.app)
        self.assertFalse(self.fetches)
        write(self.app / "setup/models.py", b'raise RuntimeError("must not execute")')
        with self.assertRaises(ValueError):
            weights.ensure(self.app)

    def test_download_resume_and_recheck(self):
        part = self.m.unfinished(self.app / self.m.MAIN.path)
        write(part, self.payload[self.m.MAIN.url][:47])
        weights.ensure(self.app)
        self.assertEqual(next(lo for url, lo, _ in self.fetches if url == self.m.MAIN.url), 47)
        self.assertFalse(part.exists())
        self.fetches.clear()
        weights.ensure(self.app, offline=True)
        weights.ensure(self.app)
        self.assertFalse(self.fetches)

    def test_reuse_and_rebuild_missing_tags(self):
        for spec in self.m.ALL:
            if spec.url:
                write(self.old / spec.path, self.payload[spec.url])
        weights.ensure(self.app, offline=True, reuse=self.old)
        for spec in self.m.ALL:
            self.m.verify_file(self.app / spec.path, spec)
        self.assertFalse(self.fetches)
        self.assertFalse((self.app / self.m.CONFIG.path).samefile(self.old / self.m.CONFIG.path))

    def test_reuse_cross_volume(self):
        for spec in self.m.ALL:
            if spec.url:
                write(self.old / spec.path, self.payload[spec.url])
        original = weights.os.link

        def on_disk(a, b):
            if Path(a).is_relative_to(self.old):
                raise OSError("different volume")
            original(a, b)

        with patch.object(weights.os, "link", on_disk):
            weights.ensure(self.app, offline=True, reuse=self.old)
        self.assertFalse((self.app / self.m.MAIN.path).samefile(self.old / self.m.MAIN.path))
        weights.ensure(self.app, offline=True)
        self.assertFalse(self.fetches)

    def test_missing_and_damaged_inputs(self):
        with self.assertRaises(ValueError):
            weights.ensure(self.app, offline=True)
        src = self.old / self.m.MAIN.path
        bad = b"X" * self.m.MAIN.size
        write(src, bad)
        with self.assertRaises(ValueError):
            weights.ensure(self.app, reuse=self.old)
        dest = self.app / self.m.MAIN.path
        self.assertFalse(dest.exists())
        write(dest, bad)
        with self.assertRaises(ValueError):
            weights.ensure(self.app)
        self.assertEqual(dest.read_bytes(), bad)
        self.assertFalse(self.fetches)

    def test_bad_part_never_promoted(self):
        dest = self.app / self.m.MAIN.path
        part = self.m.unfinished(dest)
        write(part, b"X" * 23)
        with self.assertRaises(ValueError):
            weights.ensure(self.app)
        self.assertFalse(dest.exists())
        self.assertTrue(part.exists())

    def test_linked_partial_rejected(self):
        part = self.m.unfinished(self.app / self.m.VECTOR.path)
        outside = self.old / "other"
        write(part, b"old")
        weights.os.link(part, outside)
        with self.assertRaises(ValueError):
            weights.ensure(self.app)
        self.assertEqual(outside.read_bytes(), b"old")
        self.assertFalse(self.fetches)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=BASE)
    BASE = parser.parse_args().root.resolve(strict=True)
    unittest.main(argv=[sys.argv[0]], verbosity=2)
