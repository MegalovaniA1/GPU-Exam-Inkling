"""Offline tests: python -IB -X utf8 portable/runtime_tests.py [installed-root backend]."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime_adapter as rt


class RuntimeTests(unittest.TestCase):
    def test_mac_memory(self):
        vm = ('Mach Virtual Memory Statistics: (page size of 16384 bytes)\n'
              'Pages free:  640.\nPages inactive:  128.\nPages speculative:  2.\n')
        self.assertEqual(rt._mac_free(vm), 12)
        with self.assertRaises(ValueError):
            rt._mac_free('Pages free: 6400.\n')
        sample = '100 1 512\n110 100 1024\n114 100 256\n120 110 256\n200 1 4096\n'
        self.assertEqual(rt._mac_rss(sample, 100), (2, 4))
        with self.assertRaises(ValueError):
            rt._mac_rss(sample, 300)

    def test_metal_detection(self):
        with patch.object(rt.subprocess, 'check_output', return_value='Available devices:\n  MTL0: Apple M4\n'):
            self.assertEqual(rt._metal_device('server', {}), 'MTL0')
        with patch.object(rt.subprocess, 'check_output', return_value='init: Metal not available\n'):
            with self.assertRaises(RuntimeError):
                rt._metal_device('server', {})

    def test_host_limits(self):
        d = dict(samples=2, rss_mib=2048, available_mib=11300, commit_free_mib=None)
        rt._check_host(d, RuntimeError, 4096)
        with self.assertRaises(RuntimeError):
            rt._check_host(d, RuntimeError, 8192)
        for update in [dict(rss_mib=13313), dict(available_mib=10), dict(samples=0),
                       dict(last_error='OSError'), dict(commit_free_mib=1024)]:
            with self.assertRaises(RuntimeError):
                rt._check_host({**d, **update}, RuntimeError, 4096)
        with patch.object(rt, '_sample', side_effect=OSError()):
            bad = rt.HostMeter().start().stop()
            self.assertEqual(bad['sample_errors'], 1)
            with self.assertRaises(RuntimeError):
                rt._check_host(bad, RuntimeError, 4096)

    def test_args(self):
        for name, n in [('MTL0', 8192), ('none', 4096)]:
            args = rt._host_args('server', 'weights', 1234, n, name)
            self.assertIn('--offline', args)
            self.assertNotIn('-ot', args)
            self.assertNotIn('-ncmoe', args)
            self.assertEqual('--no-kv-offload' in args, name == 'none')
            for flag, val in {'--host': '127.0.0.1', '-np': 1, '-c': n, '-ngl': 0 if name == 'none' else 99,
                              '--device': name, '-ctk': 'q8_0', '-ctv': 'q8_0',
                              '--reasoning-budget': 1024}.items():
                self.assertEqual(args[args.index(flag)+1], val)

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS only')
    def test_live_mac_meter(self):
        d = rt.HostMeter().start().stop()
        self.assertEqual(d['sample_errors'], 0)
        self.assertGreater(d['rss_mib'], 0)
        self.assertGreater(d['available_mib'], 0)
        self.assertIsNone(d['gpu_mib'])

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS only')
    def test_parent_pipe(self):
        children = rt.MacChildren()
        proc = children.start(['/bin/sleep', '25'], os.environ.copy())
        children.close()
        self.assertIsNotNone(proc.poll())


def check_installed(root, backend):
    """Walk the actual install chain without starting an HTTP service or reading weights."""
    root = root.resolve()
    sys.path.insert(0, str(root/'Photo'))
    rt.prepare(root)
    import single_camera as cam
    app = rt.configure(root, cam.install(), backend)
    engine = app.ReaderEngine(4096)
    try:
        state = engine.info()
        assert state['independent_questions'] and not state['ready']
        assert state['requested_backend'] == backend
        assert engine.set_mode('resident')['changed']
        assert cam.single.simple.set_context(engine, 8192)['changed']
        assert engine.set_mode('lean')['changed']
        assert cam.single.simple.set_context(engine, 4096)['changed']
        assert not engine.runtime.model.live() and engine.runtime.model_calls == 0
        assert engine.runtime.meter.snap()['rss_mib'] > 0
        print('Reader initialization only:', state['backend'], state['count'], 'pages')
    finally:
        engine.close()


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[2] in ('cuda', 'metal', 'cpu'):
        check_installed(Path(sys.argv[1]), sys.argv[2])
    else:
        unittest.main()
