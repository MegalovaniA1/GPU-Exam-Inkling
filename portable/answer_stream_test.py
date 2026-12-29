"""Exercise the installed request handler on a temporary local port, without inference."""
import http.client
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

            def call(headers=None, path='/api/ask'):
                conn = http.client.HTTPConnection(site, timeout=10)
                try:
                    if headers is None:
                        conn.request('GET', '/')
                    else:
                        conn.request('POST', path, b'{"q":"X","stream":true}', headers)
                    res = conn.getresponse()
                    return res.status, res.getheader('Content-Type'), res.read()
                finally:
                    conn.close()

            status, _, html = call()
            assert status == 200 and html.count(b'async function askInk(') == 1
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
    finally:
        engine.close()


if __name__ == '__main__':
    test(Path(sys.argv[1]).resolve(strict=True))
