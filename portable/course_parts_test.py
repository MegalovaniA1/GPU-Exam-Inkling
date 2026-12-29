"""Local LFS tests. No user authentication or network calls."""
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import course_parts as cp


class Response(BytesIO):
    status = 200


class Objects(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.repo = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        (self.repo / 'parts').mkdir()
        self.part = self.repo / 'parts/sample.part01'
        self.content = b'ab' * 666
        self.spec = sha256(self.content).hexdigest(), len(self.content)
        self.pointer = cp._pointer(*self.spec)
        self.part.write_bytes(self.pointer)
        stack.enter_context(patch.object(cp, '_specs', return_value={self.part.name: self.spec}))
        self.cmd = stack.enter_context(patch.object(cp, '_command', return_value=b'dummy'))
        self.http = stack.enter_context(patch.object(cp.http.client, 'HTTPSConnection'))
        self.conn = self.http.return_value
        self.ticket = {
            'oid': self.spec[0], 'size': self.spec[1],
            'actions': {'download': {'href': 'https://github-cloud.githubusercontent.com/lfs?x=private'}}
        }

    def batch(self):
        return Response(json.dumps({'objects': [self.ticket]}).encode())

    def denied(self, status=401):
        res = Response()
        res.status = status
        return res

    def test_offline_and_existing(self):
        with self.assertRaisesRegex(RuntimeError, '离线'):
            cp.ensure(self.repo, offline=True, login=True)
        self.part.write_bytes(self.content)
        cp.ensure(self.repo)
        cp.ensure(self.repo, offline=True)
        self.cmd.assert_not_called()
        self.http.assert_not_called()

    def test_corrupt_pointer_not_replaced(self):
        bad = self.pointer.replace(b'sha256', b'wrong_')
        self.part.write_bytes(bad)
        with self.assertRaises(ValueError):
            cp.ensure(self.repo)
        self.assertEqual(self.part.read_bytes(), bad)
        self.cmd.assert_not_called()

    def test_zip_download(self):
        self.conn.getresponse.side_effect = [self.batch(), Response(self.content)]
        with patch.object(cp.shutil, 'which', return_value=None):
            cp.ensure(self.repo)
        self.cmd.assert_not_called()
        self.assertEqual(self.part.read_bytes(), self.content)
        self.assertEqual([c.args[0] for c in self.http.call_args_list],
                         ['github.com', 'github-cloud.githubusercontent.com'])
        batch, download = self.conn.request.call_args_list
        self.assertEqual(batch.args[:2], ('POST', f'/{cp._SLUG}.git/info/lfs/objects/batch'))
        self.assertEqual(json.loads(batch.args[2])['operation'], 'download')
        self.assertNotIn('Authorization', batch.args[3])
        self.assertEqual(download.args, ('GET', '/lfs?x=private'))
        self.assertFalse(download.kwargs)

    def test_no_login_needed_even_with_flag(self):
        self.conn.getresponse.side_effect = [self.batch(), Response(self.content)]
        auth = MagicMock()
        with patch.dict(sys.modules, {'gh_login': auth}):
            cp.ensure(self.repo, login=True)
        auth.sign_in.assert_not_called()
        self.cmd.assert_not_called()

    def test_authorized_cli_fallback(self):
        self.conn.getresponse.side_effect = [self.denied(403), self.batch(), Response(self.content)]
        cp.ensure(self.repo)
        self.cmd.assert_called_once_with(['gh', 'auth', 'token', '--hostname', 'github.com'], self.repo)
        public, authorized, download = self.conn.request.call_args_list
        self.assertNotIn('Authorization', public.args[3])
        self.assertIn('Authorization', authorized.args[3])
        self.assertEqual(len(download.args), 2)
        self.assertFalse(download.kwargs)
        self.assertEqual(self.part.read_bytes(), self.content)

    def test_explicit_browser_fallback(self):
        self.ticket['error'] = {'code': 401}
        restricted = self.batch()
        del self.ticket['error']
        self.conn.getresponse.side_effect = [restricted, self.batch(), Response(self.content)]
        auth = MagicMock()
        auth.sign_in.return_value = b'dummy'
        with patch.dict(sys.modules, {'gh_login': auth}):
            cp.ensure(self.repo, login=True)
        auth.sign_in.assert_called_once_with(self.repo)
        self.cmd.assert_not_called()
        self.assertEqual(self.part.read_bytes(), self.content)

    def test_service_failure_never_requests_credentials(self):
        self.conn.getresponse.side_effect = [self.denied(503)] * 3
        with self.assertRaises(RuntimeError):
            cp.ensure(self.repo)
        self.cmd.assert_not_called()
        self.assertEqual(self.part.read_bytes(), self.pointer)

    def test_wrong_oid_never_requests_credentials(self):
        self.ticket['oid'] = '0' * 64
        self.ticket['error'] = {'code': 401}
        self.conn.getresponse.return_value = self.batch()
        with self.assertRaisesRegex(ValueError, '清单不一致'):
            cp.ensure(self.repo)
        self.cmd.assert_not_called()
        self.assertEqual(self.part.read_bytes(), self.pointer)

    def test_invalid_body_retry_atomic(self):
        self.conn.getresponse.side_effect = [self.batch(), Response(b''), self.batch(),
            Response(b'w' * len(self.content)), self.batch(), Response(self.content + b'!')]
        with self.assertRaises(RuntimeError) as error:
            cp.ensure(self.repo)
        self.assertNotIn('private', str(error.exception))
        self.assertEqual(self.part.read_bytes(), self.pointer)
        self.assertEqual(list(self.part.parent.iterdir()), [self.part])

    def test_reject_foreign_destinations(self):
        for uri in ['http://github-cloud.githubusercontent.com/bad',
                    'https://github-cloud.githubusercontent.com.example.invalid/lfs',
                    'https://other.invalid/lfs']:
            self.ticket['actions']['download']['href'] = uri
            self.conn.getresponse.return_value = self.batch()
            with self.assertRaises(ValueError):
                cp.ensure(self.repo)
        self.assertTrue(all(c.args[0] == 'github.com' for c in self.http.call_args_list))
        self.cmd.assert_not_called()

    def test_missing_auth(self):
        self.cmd.return_value = b''
        self.conn.getresponse.return_value = self.denied()
        with self.assertRaisesRegex(RuntimeError, '--login'):
            cp.ensure(self.repo)
        self.assertNotIn('Authorization', self.conn.request.call_args.args[3])
        self.assertEqual(self.part.read_bytes(), self.pointer)

    def test_git_repo(self):
        (self.repo / '.git').mkdir()
        with patch.object(cp.shutil, 'which', return_value='git'):
            self.cmd.side_effect = [b'https://github.com/example/mismatch.git']
            with self.assertRaises(ValueError):
                cp.ensure(self.repo)

            def git(args, *a, **kw):
                if args[1] == 'remote':
                    return cp._ORIGIN.encode()
                if args[-1] == 'version':
                    return b'git-lfs'
                if args[-1] == 'env':
                    return ('Endpoint=' + cp._ENDPOINT + ' (auth=none)').encode()
                if args[1] == 'show':
                    return self.pointer.strip()
                self.assertIn('pull', args)
                self.assertIn('--include=parts/sample.part01', args)
                self.assertEqual(args[-1], 'origin')
                self.part.write_bytes(self.content)
                return b''
            self.cmd.side_effect = git
            cp.ensure(self.repo)
        self.http.assert_not_called()


if __name__ == '__main__':
    unittest.main()
