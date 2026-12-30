"""Adapt the bundled exam client without changing the verified base distribution."""
from pathlib import Path
from contextlib import contextmanager
import hmac
import http.client
import re
import secrets
import socket
import sys
import threading


_thread = threading.local()


def _cancelled():
    return getattr(sys.modules.get('ink_runtime'), 'Cancelled', RuntimeError)


class _Connection(http.client.HTTPConnection):
    """Retain only this request's loopback socket, even while awaiting headers."""
    def connect(self):
        state = getattr(_thread, 'state', None)
        if not state or self.host != '127.0.0.1':
            return super().connect()
        if state.stop.is_set():
            raise _cancelled()('本题已停止。')
        super().connect()
        state.track(self.sock)


class _Transport:
    # Scope the connection factory to the bundled model client only. Other
    # HTTP clients and threads never acquire the current answer's cancel handle.
    def __getattr__(self, name):
        if name == 'HTTPConnection' and getattr(_thread, 'state', None):
            return _Connection
        return getattr(http.client, name)


class _Pending:
    def __init__(self, stop):
        self.stop = stop
        self.finished = threading.Event()
        self.sock = None
        self.watcher = None

    def track(self, sock):
        self.sock = sock
        if self.stop.is_set():
            self.interrupt()
            raise _cancelled()('本题已停止。')
        if self.watcher is None:
            self.watcher = threading.Thread(target=self.watch, name='answer-stop', daemon=True)
            self.watcher.start()

    def interrupt(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # The owner may have already closed this particular socket.

    def watch(self):
        while not self.finished.wait(.05):
            if self.stop.is_set():
                self.interrupt()
                return


@contextmanager
def interruptible(runtime, stop):
    """Wake a blocked model read without killing the model or unlocking early."""
    previous = getattr(_thread, 'state', None)
    state = _thread.state = _Pending(stop)
    try:
        if stop.is_set():
            raise _cancelled()('本题已停止。')
        yield
    finally:
        state.finished.set()
        _thread.state = previous
        if state.watcher:
            state.watcher.join(timeout=.2)


def install(app, simple):
    ir = sys.modules.get('ink_runtime')
    if ir and getattr(ir, 'http', None) is http.client:
        ir.http = _Transport()
    attempts = {}
    guard = threading.Lock()
    # A page-scoped proof for clients that redact Origin. Never accept "null" alone.
    key = secrets.token_urlsafe(32)
    script = Path(__file__).with_name('answer_stream.js').read_bytes().replace(
        b'__INK_PAGE_KEY__', key.encode('ascii'))
    photo = b'\n'.join(Path(__file__).with_name(name).read_bytes()
                       for name in ('photo_capture.js', 'camera_tools.js','camera_closeup.js'))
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
        html = html[:left] + script + b'\n' + html[right:]
        if b'id="camReview"' in html:
            # Camera files in older installs are immutable, verified course components.
            html = html.replace(b'width:{ideal:1920},height:{ideal:1080}',
                                b'width:{ideal:3840},height:{ideal:2160}', 1)
            html = html.replace(b"const track=stream.getVideoTracks()[0];",
                                b"const track=stream.getVideoTracks()[0];window.photoAssist?.focus(track);", 1)
            html = html.replace(b"view('live');message(",b"view('live');message(window.photoAssist?.guide(video)||",1)
            # Only switch on multi-frame capture if this camera has the entire
            # matching lifecycle, including cancellation and visibility handling.
            burst = {
                b'function release(){': b'function release(){window.cameraUI?.stop();',
                b'phase=mode;': b'phase=mode;window.cameraUI?.view(mode);',
                b'function take(){': b'async function take(){',
                b'const scale=Math.min(1,4000/Math.max(w,h));': b"""
   const current=stream, token=gen;
   const valid=()=>active(token)&&stream===current&&phase==='burst';
   phase='burst';shutter.disabled=true;device.hidden=true;
   const best=await window.cameraUI?.capture(video,valid);
   if(!valid()){if(best)best.width=best.height=1;return}
   const scale=Math.min(1,2560/Math.max(w,h),Math.sqrt(4900000/(w*h)));""",
                b'ctx.drawImage(video,-u/2,-v/2,u,v);': b"""
   if(window.cameraUI?.flipped())ctx.scale(-1,1);
   ctx.drawImage(best||video,-u/2,-v/2,u,v);
   if(best)best.width=best.height=1;""",
                b"phase==='live'||phase==='starting'": b"phase==='live'||phase==='starting'||phase==='burst'",
                b"checkText();flagLines();": b"checkText();flagLines();window.cameraUI?.check();",
            }
            prefix, marker, camera=html.partition(b'<dialog id="cameraDialog"')
            if marker and all(anchor in camera for anchor in burst):
                for anchor, replacement in burst.items():
                    camera=camera.replace(anchor,replacement,1)
                closeup = {
                    b'function commit(send){': b'function commit(send){if(window.closeupCamera?.active())return;',
                    b"$('nextQuestion').click();": b"""$('nextQuestion').click();
  const type=$('camChoice');
  if(type&&!type.hidden&&type.value!=='auto'){
   $('choiceMode').value=type.value;
   $('choiceMode').dispatchEvent(new Event('change',{bubbles:true}));
  }""",
                    b'function view(mode){': b'function view(mode){window.closeupCamera?.view(mode);',
                    b'text.oninput=()=>{checkText();flagLines()};': b"""text.oninput=()=>{checkText();flagLines()};
 window.closeupCamera?.mount({start,review,clean,view,readPage:blob=>recognise(blob,gen),
  original:blob=>originalPhoto(blob,gen),phase:()=>phase,reset(){
  ++gen;unwatch();release();discardScan();window.photoAssist?.reset();
 }});""",
                }
                if all(anchor in camera for anchor in closeup):
                    for anchor,replacement in closeup.items():
                        camera=camera.replace(anchor,replacement,1)
                html=prefix+marker+camera
            html = html.replace('转到截图框选'.encode(),'框选一道题'.encode(),1)
            html = html.replace(b'<div id="camReview" hidden>',
                                b'<div id="camReview" hidden><div id="camPick" hidden></div>', 1)
            html = html.replace(b"review($('scanText').value);return",
                                b"review($('scanText').value,window.photoAssist?.review($('scanText').value));return", 1)
            html = html.replace(b"function recognise(blob,t){", b"""function recognise(blob,t){
  if(!active(t))return;
  window.photoAssist?.reset();
  if(!window.closeupCamera?.first?.(blob,()=>active(t)))originalPhoto(blob,t);
 }
 function originalPhoto(blob,t){""", 1)
            html = html.replace(b"++gen;unwatch();release();",b"++gen;unwatch();release();window.photoAssist?.reset();window.cameraUI?.close();",1)
            html = html.replace(b'</body>',b'<script>'+photo+b'</script></body>',1)
        return html

    class AnswerHandler(app.Handler):
        def abort(self):
            if getattr(self, '_answer_stop', None) and self._answer_stop.is_set():
                raise _cancelled()('本题已停止。')
            return super().abort()

        def do_POST(self):
            if self.path not in ('/api/ask', '/api/ask/stop'):
                return super().do_POST()
            values = self.headers.get_all('X-Inkling-Attempt', [])
            if not values and self.path == '/api/ask':
                return super().do_POST()
            if not self.access():
                return self.send_error(403)
            if len(values) != 1 or not re.fullmatch('[a-f0-9]{32}', values[0]):
                return self.send_error(400)
            attempt = values[0]
            if self.path == '/api/ask/stop':
                self.close_connection = True
                keys = self.headers.get_all('X-Inkling-Page', [])
                if len(keys) != 1 or not hmac.compare_digest(keys[0].encode('latin1'), key.encode()):
                    return self.send_error(403)
                if self.headers.get('Transfer-Encoding') or self.headers.get('Content-Length', '0') != '0':
                    return self.send_error(400)
                with guard:
                    stop = attempts.get(attempt)
                    if stop:
                        stop.set()
                return self.reply(dict(stopping=bool(stop)))
            with guard:
                if attempt in attempts:
                    return self.send_error(409)
                self._answer_stop = attempts[attempt] = threading.Event()
            try:
                with interruptible(self.server.engine.runtime, self._answer_stop):
                    return super().do_POST()
            finally:
                with guard:
                    attempts.pop(attempt, None)
                self._answer_stop = None

        def access(self):
            if self.command != 'POST' or self.path not in ('/api/ask', '/api/ask/stop'):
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
