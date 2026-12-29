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
        d = dict(samples=2, rss_mib=2048, available_mib=12672, commit_free_mib=None)
        self.assertEqual(rt._check_host(d, RuntimeError, 4096), 512)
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

    def test_cold_vs_resident(self):
        # A resident model is not charged for its own cold start again.
        d = dict(samples=1, rss_mib=8800, commit_free_mib=17000, available_mib=512)
        self.assertEqual(rt._check_host(d, RuntimeError), 512)
        with self.assertRaises(RuntimeError):
            rt._check_host({**d, 'available_mib': 511}, RuntimeError)
        for ctx in (4096, 8192):
            for layers in (18, 19, 20, 21, 22, None):
                need = rt._model_cost(ctx, layers) + 512
                with self.subTest(ctx=ctx, layers=layers):
                    self.assertEqual(rt._check_host({**d, 'available_mib': need}, RuntimeError,
                                                    ctx, layers), 512)
                    with self.assertRaisesRegex(RuntimeError, '还差 1 MiB'):
                        rt._check_host({**d, 'available_mib': need - 1}, RuntimeError, ctx, layers)
        self.assertEqual(rt._model_cost(4096, 18), 8960)
        self.assertEqual(rt._model_cost(4096, 22), 10752)
        self.assertGreater(rt._model_cost(8192), rt._model_cost(4096))

    def test_preflight_margins(self):
        for left, label in [(512, '极限可试'), (1023, '极限可试'), (1024, '余量偏紧'),
                            (2047, '余量偏紧'), (2048, '可试')]:
            self.assertEqual(rt._margin_label(left), label)
        for ctx, host_min, cuda_min, cuda_max in [(4096, 12672, 9472, 11264),
                                                  (8192, 12800, 9600, 11392)]:
            for layers, need in [(None, host_min), (18, cuda_min), (22, cuda_max)]:
                self.assertEqual(rt._model_cost(ctx, layers) + rt.RAM_FLOOR, need)

    def test_display_margin_and_commit(self):
        d = dict(samples=1, rss_mib=12, available_mib=19000, gpu_free_mib=192,
                 gpu_mib=6144, commit_free_mib=14336)
        self.assertEqual(rt._check_gpu(d, RuntimeError), 192)
        for item in ({'gpu_mib': 6145}, {'gpu_free_mib': 191}, {'gpu_free_mib': None}):
            with self.assertRaises(RuntimeError):
                rt._check_gpu({**d, **item}, RuntimeError)
        rt._check_host(d, RuntimeError, 4096, 18)
        with self.assertRaisesRegex(RuntimeError, '提交额度'):
            rt._check_host({**d, 'commit_free_mib': 14335}, RuntimeError, 4096, 18)
        rt._check_host({**d, 'commit_free_mib': 2100}, RuntimeError, 4096)
        with self.assertRaisesRegex(RuntimeError, '提交额度'):
            rt._check_host({**d, 'commit_free_mib': 2099}, RuntimeError, 4096)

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


def check_installed_limits(engine):
    """Drive the real load/fallback paths with synthetic samples and no inference."""
    import ink_runtime as ir
    reader = engine.runtime
    cuda = reader.backend == 'cuda'
    d = dict(samples=5, rss_mib=70, gpu_mib=0 if cuda else None, available_mib=17000,
             gpu_free_mib=5400 if cuda else None, commit_free_mib=18000)
    if cuda:
        for ctx, extra in ((4096, 0), (8192, 90)):
            for i, limit in enumerate([5180, 4770, 4360, 3950, 3540]):
                assert ir.placement(ctx, limit + extra) == 18 + i
                low = limit + extra - 1
                if i == 4:
                    with unittest.TestCase().assertRaises(ir.Budget):
                        ir.placement(ctx, low)
                else:
                    assert ir.placement(ctx, low) == 19 + i
    def snap(fresh=False):
        return d.copy()

    # Hold the same lock as /api/ask so the idle loop never sees these doubles.
    with reader.lock, patch.object(reader.meter, 'snap', side_effect=snap), \
            patch.object(reader, 'model') as model, patch.object(reader, 'embed') as embed:
        model.live.return_value = False
        model.proc = None
        embed.live.return_value = False
        assert '4K 可试' in rt.resource_report(reader)
        need = 9472 if cuda else 12672
        d['available_mib'] = need
        report = rt.resource_report(reader)
        assert '4K 极限可试（预计剩余 512 MiB）' in report and '8K 暂不可用' in report
        reader._resources(4096)
        d['available_mib'] -= 1
        assert '还差 1 MiB' in rt.resource_report(reader)
        with unittest.TestCase().assertRaises(ir.Budget):
            reader._resources(4096)
        d['available_mib'] = 1024
        reader.guard()
        d['available_mib'] = 511
        assert '4K 暂不可用' in rt.resource_report(reader)
        with unittest.TestCase().assertRaises(ir.Budget):
            reader.guard()
        d.update(available_mib=2815)
        assert not reader._vector_fits()
        d.update(available_mib=2816)
        assert reader._vector_fits()
        d.update(available_mib=1800)
        reader.guard()  # warm reuse, not charged for a second copy
        assert not reader._vector_fits()
        embed.live.return_value = True
        reader.embedded = True
        with patch.object(rt.time, 'monotonic', return_value=20):
            reader._vector_hot_until = 21
            assert reader._vector_fits()
            reader._vector_hot_until = 19
            assert not reader._vector_fits()
        def release():
            embed.live.return_value = False
            d.update(available_mib=3100)
        embed.end.side_effect = release
        reader.guard()
        assert embed.end.called and reader._vector_hot_until == 0
        # 8K load enters the guard with low free memory. Its process is
        # released before 4K starts, but the cached sample is still stale.
        if reader.backend == 'metal':
            return
        d.update(available_mib=17000)
        launched = []
        def launch(args, check, env, guard, abort):
            n = args[args.index('-c')+1]
            launched.append(n)
            model.proc = object()
            if n == 8192:
                d.update(available_mib=511)
            guard()
        def end():
            model.proc = None
        def refresh(fresh=False):
            if launched == [8192] and fresh:
                d.update(available_mib=17000)
            return snap(fresh)
        reader.meter.snap.side_effect = refresh
        reader.verified = True
        reader.preferred = 8192
        model.launch.side_effect = launch
        model.end.side_effect = end
        model.request.return_value = dict(default_generation_settings={'n_ctx':4096}, total_slots=1)
        with patch.object(ir, 'physical', return_value=(17000, 18000)):
            reader.load(lambda *args: None, lambda: None)
        assert launched == [8192, 4096] and reader.ctx == 4096 and reader.window_fallback
        assert reader.backend == ('cuda' if cuda else 'cpu')
        assert reader.model_calls == 0
        model.proc = None
        reader.verified = False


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
        print(rt.resource_report(engine.runtime))
        check_installed_limits(engine)
        print('Reader initialization only:', state['backend'], state['count'], 'pages')
    finally:
        engine.close()


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[2] in ('cuda', 'metal', 'cpu'):
        check_installed(Path(sys.argv[1]), sys.argv[2])
    else:
        unittest.main()
