"""Exercise the installed request handler on a temporary local port, without inference."""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import time
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import answer_stream
import runtime_adapter


def test(root):
    sys.path[:0] = [str(root / 'Photo'), str(root)]
    runtime_adapter.prepare(root)
    import single_camera as cam
    app = runtime_adapter.configure(root, cam.install(), 'cpu')
    answer_stream.install(app, cam.single.simple)
    engine = app.ReaderEngine(4096)
    calls = []

    def check(payload, event, abort):
        calls.append(payload['q'])
        return {'answer': 'B', 'ink': {'complete': True}}

    engine.answer = check
    try:
        with app.web(engine, 0) as srv:
            srv.attached = False
            srv.cann_assets, srv.diagrams = cam.single.simple.assets()
            site = '127.0.0.1:' + str(srv.server_port)
            origin = 'http://' + site

            def call(headers=None, path='/api/ask', body=b'{"q":"X","stream":true}'):
                conn = http.client.HTTPConnection(site, timeout=10)
                try:
                    if headers is None:
                        conn.request('GET', '/')
                    else:
                        conn.request('POST', path, body, headers)
                    res = conn.getresponse()
                    return res.status, res.getheader('Content-Type'), res.read()
                finally:
                    conn.close()

            status, _, html = call()
            assert status == 200 and html.count(b'async function askInk(') == 1
            assert html.count(b'window.cameraUI?.capture(video,valid)')==1
            assert b"phase==='starting'||phase==='burst'" in html
            assert b"ctx.drawImage(best||video" in html and b"window.cameraUI?.stop()" in html
            assert b"window.cameraUI?.check();" in html
            assert '__INK_PAGE_KEY__' not in html.decode('utf8')
            token, = re.findall(rb"'X-Inkling-Page':'([a-zA-Z0-9_-]+)'", html)
            h = {'Content-Type': 'application/json', 'Origin': 'null',
                 'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin',
                 'X-Inkling-Page': token}
            for change in [{'Origin': 'https://example.invalid'}, {'Host': 'localhost:1'},
                           {'Sec-Fetch-Site': 'cross-site'}, {'Sec-Fetch-Site': 'same-site'},
                           {'Sec-Fetch-Mode': 'no-cors'}, {'X-Inkling-Page': 'wrong'},
                           {'Content-Type': 'text/plain'}]:
                status, typ, body = call({**h, **change})
                assert status == 403 and typ.startswith('application/json') and '403' in json.loads(body)['error']
            assert call({k: v for k, v in h.items() if k != 'X-Inkling-Page'})[0] == 403
            assert call(h, '/api/chat')[0] == 403
            assert not calls
            for headers in (h, {'Origin': origin, 'Content-Type': 'application/json'}):
                status, typ, body = call(headers)
                assert status == 200 and typ.startswith('application/x-ndjson')
                assert json.loads(body.splitlines()[-1])['data']['answer'] == 'B'
            assert calls == ['X', 'X']
            print('HTTP checks passed. Two accepted, nine rejected, no model loaded.')
            # Simulate a stalled verifier before response headers and after a partial
            # SSE line. Use the real model HTTP client with no weights or process.
            import ink_runtime as ir
            entered, released = threading.Event(), threading.Event()
            class Blocked(BaseHTTPRequestHandler):
                def do_POST(self):
                    self.rfile.read(int(self.headers['Content-Length']))
                    if self.path.endswith('partial'):
                        self.send_response_only(200)
                        self.send_header('Connection', 'close')
                        self.end_headers()
                        self.wfile.write(b'data: {')
                        self.wfile.flush()
                    entered.set()
                    if not self.connection.recv(1):
                        released.set()

            with ThreadingHTTPServer(('127.0.0.1', 0), Blocked) as server:
                from types import SimpleNamespace
                local = ir.Local()
                local.port = server.server_port
                local.proc = SimpleNamespace(poll=lambda: None)
                worker = threading.Thread(target=server.serve_forever,daemon=True)
                worker.start()
                try:
                    for i, phase in enumerate(('headers', 'partial')):
                        entered.clear()
                        released.clear()
                        def blocked(payload,event,abort):
                            event('status','复核选项')
                            try:
                                c, response = local.request('/'+phase, {}, timeout=6, stream=True)
                                try:
                                    response.readline()
                                finally:
                                    response.close()
                                    c.close()
                            except OSError:
                                pass
                            return {'answer':'late', 'ink':{'complete':True}}
                        engine.answer = blocked
                        headers = {**h,'X-Inkling-Attempt':str(i+1)*32}
                        def stop(**extra):
                            return call({**headers, **extra},'/api/ask/stop', b'')
                        result=[]
                        client = threading.Thread(target=lambda: result.append(call(headers)))
                        client.start()
                        assert entered.wait(3)
                        assert stop(**{'X-Inkling-Page':'invalid'})[0] == 403
                        assert not json.loads(stop(**{'X-Inkling-Attempt':'0'*32})[2])['stopping']
                        assert client.is_alive()
                        start=time.monotonic()
                        assert json.loads(stop()[2])['stopping']
                        client.join(2)
                        assert not client.is_alive() and released.wait(1)
                        assert result[0][0]==200 and b'late' not in result[0][2]
                        assert not json.loads(stop()[2])['stopping']
                        assert not engine.runtime.lock.locked()
                        engine.answer=check
                        assert b'"answer":"B"' in call({**h,'X-Inkling-Attempt':'a'*32})[2]
                        print('Interrupted',phase,'and accepted following request in',
                              round(time.monotonic()-start,3),'s')
                finally:
                    server.shutdown()
                    worker.join(2)
    finally:
        engine.close()


if __name__ == '__main__':
    test(Path(sys.argv[1]).resolve(strict=True))
