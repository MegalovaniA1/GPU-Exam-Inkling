"""Loopback integration of the real paper adapter with an isolated reader stub."""
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_web


class Stub(BaseHTTPRequestHandler):
    def access(self):
        return self.headers.get('Host') == '127.0.0.1:%s' % self.server.server_port

    def log_message(self, *args):
        pass

    def reply(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.reply(dict(ordinary=True))

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length',0)))
        self.reply(dict(ordinary=True))


class Web(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name)/'paper-current.json'
        self.enter, self.release = threading.Event(), threading.Event()
        self.requests = []
        self.app = SimpleNamespace(Handler=Stub, validate=lambda r: dict(r, validated=True))
        self.simple = SimpleNamespace(fresh_page=lambda: b'<body>home</body>')
        self.runtime = SimpleNamespace(lock=threading.Lock())
        engine = SimpleNamespace(runtime=self.runtime, answer=self.answer)
        self.queue = paper_web.install(self.app, self.simple, engine, self.file)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), self.app.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.queue.close)
        self.addCleanup(self.release.set)
        status, page = self.call('/paper')
        self.assertEqual(status, 200)
        self.key = re.search('name="paper-key" content="([a-f0-9]+)"', page)[1]

    def answer(self, req, event, abort):
        assert self.runtime.lock.locked()
        assert req['validated']
        self.requests.append(req)
        self.enter.set()
        self.release.wait(5)
        abort()
        return dict(answer='B', ink=dict(complete=True))

    def call(self, path, body=None, **headers):
        conn = HTTPConnection('127.0.0.1', self.server.server_port, timeout=6)
        if isinstance(body, dict):
            body = json.dumps(body).encode()
            headers['Content-Type'] = 'application/json'
        if hasattr(self, 'key'):
            headers.setdefault('X-Paper-Key',self.key)
        try:
            conn.request('GET' if body is None else 'POST', path, body=body, headers=headers)
            reply = conn.getresponse()
            raw = reply.read()
            return reply.status, (json.loads(raw) if reply.getheader('Content-Type','').startswith('application/json')
                                  else raw.decode('utf-8',errors='replace'))
        finally:
            conn.close()

    def test_local_and_bounded(self):
        self.assertIn(b'paperOpen',self.simple.fresh_page())
        for path in ('/paper.js','/paper.css','/paper_pdf.js','/paper_vendor/pdf.min.mjs'):
            self.assertEqual(self.call(path)[0],200)
        for path in ('/paper_vendor/../paper.js','/paper_vendor/%2e%2e%2fpaper.js','/paper_vendor/NOTICE.md'):
            self.assertEqual(self.call(path)[0],404)
        self.assertEqual(self.call('/api/paper/state', **{'X-Paper-Key':'unknown'})[0],403)
        self.assertEqual(self.call('/api/paper/command', {}, **{'X-Paper-Key':'unknown'})[0],403)
        self.assertEqual(self.call('/api/paper/import', b'1', **{'Content-Length':str(paper_web.CAP+1)})[0],400)
        self.assertEqual(self.call('/api/paper/import',b'x'*65536)[0],400)
        self.assertEqual(self.call('/api/paper/import', b'bad')[0],400)
        self.assertEqual(self.call('/api/paper/command', {'action':'start'})[0],400)
        self.assertFalse(self.file.exists())
        self.assertFalse(self.requests)

    def test_stop_interrupts_active_attempt_and_keeps_service_available(self):
        command = '/api/paper/command'
        state = '/api/paper/state'
        initial = self.call(state)[1]
        paper = dict(title='模拟',settings=initial['paper']['settings'],items=[
            dict(id='1', q='first', kind='问答'),dict(id='2', q='second', kind='问答')])
        self.assertEqual(self.call(command, dict(action='start',rev=initial['rev'],paper=paper,
                                                  confirmed=True))[0],200)
        self.assertTrue(self.enter.wait(5))
        active = self.call(state)[1]
        stop = dict(action='stop',current=active['paper']['uid'],attempt=active['attempt'])
        self.assertEqual(self.call(command,stop,**{'X-Paper-Key':'wrong'})[0],403)
        code, result = self.call(command,stop)
        self.assertEqual(code,200)
        self.assertTrue(result['stopping'] and result['pausing'])
        self.release.set()
        self.queue.thread.join(5)
        done = self.call(state)[1]
        self.assertFalse(done['running'] or done['stopping'] or done['attempt'])
        self.assertEqual([r['status'] for r in done['paper']['items']],['interrupted','pending'])
        self.assertNotIn('result',done['paper']['items'][0])
        self.assertEqual(len(self.requests),1)
        self.assertEqual(self.call(command,stop)[0],400)
        self.assertFalse(self.runtime.lock.locked())
        self.assertEqual(self.call('/api/ask',{})[1],{'ordinary':True})

    def test_stop_while_waiting_does_not_release_another_request_lock(self):
        ready = threading.Event()
        validate = self.app.validate

        def signal(req):
            ready.set()
            return validate(req)

        self.app.validate = signal
        state = self.queue.state()
        paper = dict(title='模拟', settings=state['paper']['settings'],
                     items=[dict(id='1', q='first', kind='问答')])
        with self.runtime.lock:
            self.queue.command(dict(action='start', rev=state['rev'], paper=paper, confirmed=True))
            self.assertTrue(ready.wait(5))
            active = self.queue.state()
            self.queue.command(dict(action='stop', current=active['paper']['uid'], attempt=active['attempt']))
            self.queue.thread.join(3)
            self.assertFalse(self.queue.thread.is_alive())
            self.assertTrue(self.runtime.lock.locked())
        self.assertFalse(self.requests)
        self.assertEqual(self.queue.state()['paper']['items'][0]['status'], 'interrupted')

    def test_verified_single_reader_and_no_key(self):
        s = self.call('/api/paper/state')[1]
        data = [{'q':'1 + 1 ?', 'options':['0','2'], 'answer':'NEVER', 'explanation':'NEVER'},
                {'q':'UNSELECTED', 'options':['x','y']}]
        code, paper = self.call('/api/paper/import',json.dumps(data).encode(),
            **{'X-Paper-Name':quote('试卷.json'),'Content-Type':'application/octet-stream'})
        self.assertEqual(code,200)
        self.assertNotIn('NEVER',str(paper))
        self.assertFalse(self.file.exists())
        paper.update(title='测试',settings=s['paper']['settings'])
        self.assertEqual(self.call('/api/ask',{})[1],{'ordinary':True})
        code,s = self.call('/api/paper/command',dict(action='new',rev=s['rev'],paper=paper))
        self.assertEqual(code,200)
        self.assertFalse(self.requests)
        paper = s['paper']
        paper['items'][1].update(selected=False,flag=True)
        start = dict(action='start',rev=s['rev'],paper=paper)
        self.assertEqual(self.call('/api/paper/command',start)[0],400)
        self.assertFalse(self.requests)
        start['confirmed'] = True
        self.assertEqual(self.call('/api/paper/command',start)[0],200)
        self.assertTrue(self.enter.wait(5))
        for path in ('/api/context','/api/memory/mode','/api/ask','/api/chat'):
            self.assertEqual(self.call(path,{})[0],409)
        status, reason = self.call('/api/ask', {'q':'试题'*5000})
        self.assertEqual(status,409)
        self.assertTrue(reason['busy'])
        self.assertIn('先在整卷答题页暂停',reason['error'])
        self.assertEqual(self.call('/api/paper/command',start)[0],400)
        self.release.set()
        self.queue.thread.join(5)
        s = self.call('/api/paper/state')[1]
        self.assertFalse(s['running'])
        self.assertEqual(len(self.requests),1)
        self.assertNotIn('NEVER',str(self.requests))
        self.assertNotIn('UNSELECTED',str(self.requests))
        self.assertEqual(s['paper']['items'][0]['result']['answer'],'B')
        self.assertTrue(s['paper']['items'][0]['reviewed'])
        self.assertEqual(s['paper']['items'][1]['status'],'pending')
        self.assertFalse(s['paper']['items'][1]['selected'])
        self.assertTrue(s['paper']['items'][1]['flag'])
        self.assertEqual(s['library'][0]['selected'],1)
        self.assertEqual(s['library'][0]['done'],1)
        self.assertEqual(self.call('/api/ask',{})[1],{'ordinary':True})
        self.assertEqual(self.call('/api/paper/command',{'action':'clear','rev':s['rev']})[0],200)
        self.assertFalse(self.file.exists())


if __name__ == '__main__':
    unittest.main()
