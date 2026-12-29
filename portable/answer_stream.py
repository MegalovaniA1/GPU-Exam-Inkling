"""Adapt the bundled exam client without changing the verified base distribution."""
from pathlib import Path
import hmac
import secrets


def install(app, simple):
    # A page-scoped proof for clients that redact Origin. Never accept "null" alone.
    key = secrets.token_urlsafe(32)
    script = Path(__file__).with_name('answer_stream.js').read_bytes().replace(
        b'__INK_PAGE_KEY__', key.encode('ascii'))
    render = simple.fresh_page

    def page(*args, **kwargs):
        html = render(*args, **kwargs)
        start = b'async function askInk(request,signal){'
        end = b'function showReadingNotes('
        if html.count(start) != 1 or html.count(end) != 1:
            raise RuntimeError('独立答题页面与本地通信组件的版本不一致。')
        left = html.index(start)
        right = html.index(end, left)
        if html[left:right].count(b"fetch('/api/ask'") != 1:
            raise RuntimeError('单题答题入口与当前版本不一致。')
        return html[:left] + script + b'\n' + html[right:]

    class AnswerHandler(app.Handler):
        def access(self):
            if self.command != 'POST' or self.path != '/api/ask':
                return super().access()
            h = self.headers
            if any(len(h.get_all(name, [])) > 1 for name in
                   ('Host', 'Origin', 'Sec-Fetch-Site', 'Sec-Fetch-Mode', 'X-Inkling-Page')):
                return False
            if super().access():
                return True
            # Only the same-origin exam page can provide the local process proof.
            return (h.get('Host') == f'127.0.0.1:{self.server.server_port}'
                    and h.get('Origin') == 'null'
                    and h.get('Sec-Fetch-Site') == 'same-origin'
                    and h.get('Sec-Fetch-Mode') == 'same-origin'
                    and h.get_content_type() == 'application/json'
                    and hmac.compare_digest(h.get('X-Inkling-Page', '').encode('latin1'),
                                            key.encode('ascii')))

        def send_error(self, code, message=None, explain=None):
            if (code == 403 and getattr(self, 'command', '') == 'POST'
                    and getattr(self, 'path', '') == '/api/ask'):
                reason = '来源被隐藏或页面已过期' if self.headers.get('Origin') == 'null' else '请求来源与本机页面不一致'
                self.close_connection = True
                return self.reply(dict(error=f'本机拒绝了请求（HTTP 403，{reason}）。'
                                       '请保留题目，从启动窗口显示的地址新开网页再提交。'), code=403)
            return super().send_error(code, message, explain)

        def send_response(self, code, message=None):
            self._answer_code = int(code)
            super().send_response(code, message)

        def send_header(self, keyword, value):
            super().send_header(keyword, value)
            if keyword.lower() != 'content-type':
                return
            if getattr(self, 'path', '') == '/api/ask' and getattr(self, 'command', '') == 'POST':
                # No prompts, query strings, page keys or browser identifiers.
                origin = self.headers.get('Origin')
                kind = ('hidden' if origin == 'null' else 'absent' if origin is None
                        else 'local' if origin == f'http://127.0.0.1:{self.server.server_port}' else 'other')
                mime = value.split(';')[0]
                print(f'[单题] HTTP {self._answer_code} origin={kind} type={mime}', flush=True)

    simple.fresh_page = page
    app.Handler = AnswerHandler
