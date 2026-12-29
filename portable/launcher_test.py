"""One-click startup contract. These checks never submit a question."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install


class LauncherTest(unittest.TestCase):
    def test_defaults(self):
        with patch.object(sys, 'argv', ['install.py', '--offline', '--preload']):
            a = install.cli()
        self.assertTrue(a.offline and a.preload)
        self.assertFalse(a.lean or a.no_browser or a.smoke)
        self.assertEqual((a.backend, a.ctx, a.port), ('auto', 4096, 18770))

    def test_load_only(self):
        lock = threading.Lock()
        def load(event, abort):
            self.assertTrue(lock.locked())
            abort()
            event('status', 'loading')
        runtime = SimpleNamespace(lock=lock, load=Mock(side_effect=load),
                                  model=SimpleNamespace(lean=False))
        info = dict(ready=True, running=True, independent_questions=True, backend='metal', ctx=4096)
        engine = SimpleNamespace(runtime=runtime, info=lambda:info)
        with patch.object(install, 'request', side_effect=AssertionError):
            install.preload(engine)
            runtime.load.assert_called_once()
            info['running'] = False
            with self.assertRaises(RuntimeError):
                install.preload(engine)
            runtime.load.side_effect = RuntimeError('memory low')
            with self.assertRaisesRegex(RuntimeError, 'memory low'):
                install.preload(engine)
        self.assertFalse(lock.locked())

    @patch.object(install.webbrowser, 'open')
    @patch.object(install, 'request')
    def test_reopen(self, get, browser):
        info = dict(engine='Inkling 2 Mini', count=1422, independent_questions=True,
                    ready=True, running=True, backend='cuda', ctx=4096)
        get.side_effect = [info, dict(loaded=True, mode='resident')]
        self.assertTrue(install.reopen(18770, False))
        browser.assert_called_once_with('http://127.0.0.1:18770/')
        self.assertEqual([c.args for c in get.call_args_list],
                         [(18770,'/api/home'), (18770,'/api/memory')])

    @patch.object(install.webbrowser, 'open')
    @patch.object(install, 'request')
    def test_closed_or_foreign_port(self, get, browser):
        get.side_effect = [ConnectionRefusedError(), {'engine':'unrelated'}, TimeoutError()]
        self.assertFalse(install.reopen(18770, False))
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                install.reopen(18770, False)
        browser.assert_not_called()


if __name__=='__main__':
    unittest.main()
