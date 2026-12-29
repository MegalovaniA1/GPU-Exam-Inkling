"""Local LFS tests. No user authentication or network calls."""
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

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

    def test_offline_and_existing(self):
        with self.assertRaisesRegex(RuntimeError, '离线'):
            cp.ensure(self.repo, offline=True)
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
        cp.ensure(self.repo)
        self.assertEqual(self.part.read_bytes(), self.content)
        self.assertEqual([c.args[0] for c in self.http.call_args_list],
                         ['github.com', 'github-cloud.githubusercontent.com'])
        batch, download = self.conn.request.call_args_list
        self.assertEqual(batch.args[:2], ('POST', f'/{cp._SLUG}.git/info/lfs/objects/batch'))
        self.assertEqual(json.loads(batch.args[2])['operation'], 'download')
        self.assertIn('Authorization', batch.args[3])
        self.assertEqual(download.args, ('GET', '/lfs?x=private'))
        self.assertFalse(download.kwargs)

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

    def test_missing_auth(self):
        self.cmd.return_value = b''
        with self.assertRaisesRegex(RuntimeError, 'gh auth login'):
            cp.ensure(self.repo)
        self.http.assert_not_called()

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
