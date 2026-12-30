"""Local, file-only paper import and progress endpoints for the independent reader."""
from __future__ import annotations

import hmac
import json
from pathlib import Path
import re
import secrets
import sys
from threading import BoundedSemaphore
from urllib.parse import unquote, urlsplit

from paper_queue import PaperQueue
from paper_files import parse_file

HERE = Path(__file__).resolve().parent
TYPES = {'.js': 'text/javascript', '.mjs': 'text/javascript', '.bcmap': 'application/octet-stream',
         '.wasm': 'application/wasm', '.icc': 'application/octet-stream', '.css': 'text/css',
         '.ttf': 'font/ttf', '.pfb': 'application/octet-stream', '.woff2': 'font/woff2'}
# Home uses the release's inline-only policy. Keep it intact.
ENTRY = b''.join(b'<script>' + (HERE/file).read_bytes() + b'</script>'
                 for file in ('paper_entry.js','choice_guard.js'))
PRINT_CALL = b"""  let tryPhoto=false;
  if(whole && window.readPrintedExam && window.CudaScan && $('scanEngine')?.value==='auto'){
    const printed=await window.readPrintedExam(png);
    if(!active())return;
    if(printed){window.photoAssist?.remember(printed);display(printed);return}
    tryPhoto=!!window.photoAssist;
  }
"""
COMPARE = b"""  if(tryPhoto && active()){
    const other=answer.ok && result.ok ? result.text : '';
    if(window.photoAssist.needsPhoto(other)){
      const source=await window.photoAssist.region(canvas,x,y,w,h);
      if(!active())return;
      const recovered=source && await window.readPrintedExam(source,undefined,false,true);
      if(!active())return;
      if(recovered && window.photoAssist.prefer(recovered,other)){
        window.photoAssist.remember(recovered);display(recovered);return
      }
    }
  }
"""
CAP = 16 * 1024 * 1024
PHOTO_CODE = b"""    const better=await window.codePhotoReview?.read(canvas,[x,y,w,h],merged,win,active);
    if(!active())return;
    if(better){display(better);return}
    if(merged){display(merged);return}"""


def install(app, simple, engine, state_path, printer=None):
    def ask(req, event, stop):
        from answer_stream import interruptible

        def abort():
            if stop.is_set():
                cancelled = getattr(sys.modules.get('ink_runtime'), 'Cancelled', RuntimeError)
                raise cancelled('已停止本题。')
        # Same validation, lock, independent reader, auto checks and backend as /api/ask.
        data = app.validate(req)
        while not engine.runtime.lock.acquire(timeout=.4):
            abort()
        try:
            abort()
            with interruptible(engine.runtime, stop):
                return engine.answer(data, event, abort)
        finally:
            engine.runtime.lock.release()

    queue = PaperQueue(state_path, ask)
    token = secrets.token_hex(24)
    imports = BoundedSemaphore(1)
    render = simple.fresh_page

    def page(*args, **kwargs):
        html=render(*args, **kwargs)
        entry=ENTRY
        if printer:
            hook=b"  const answer=await fetch('/api/ocr/'+(isCode?'code':'text'),"
            compare=b"  if(whole&&window.CudaScan&&$('scanEngine').value!=='windows'){"
            if html.count(hook)==1 and html.count(compare)==1:
                html=html.replace(hook,PRINT_CALL+hook,1)
                html=html.replace(compare,COMPARE+compare,1)
                entry+=b'<script>'+ (HERE/'print_pass.js').read_bytes()+b'</script>'
                original=b'    if(merged){display(merged);return}'
                if html.count(original)==1 and b'id="camReview"' in html:
                    html=html.replace(original,PHOTO_CODE,1)
                    html=html.replace(b'uncertain:result.uncertain};',
                                      b'uncertain:result.uncertain,confidence:result.confidence};',1)
                    html=html.replace(b'window.CudaScan={clear,read,review,test};',
                                      b'window.CudaScan={clear,read,review,test,fix};',1)
                    entry+=b'<script>'+ (HERE/'code_photo.js').read_bytes()+b'</script>'
        return html.replace(b'</body>', entry + b'</body>', 1)

    class PaperHandler(app.Handler):
        def _paper_reply(self, data, mime, status=200):
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Referrer-Policy', 'same-origin')
            self.send_header('X-Content-Type-Options', 'nosniff')
            if mime.startswith('text/html'):
                self.send_header('Content-Security-Policy',
                    "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
                    "font-src 'self' blob: data:; worker-src 'self'; img-src 'self' blob: data:; "
                    "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(data)

        def _paper_access(self):
            keys = self.headers.get_all('X-Paper-Key', [])
            return (len(keys) == 1 and hmac.compare_digest(keys[0].encode('latin1'), token.encode())
                    and len(self.headers.get_all('Host', [])) == 1 and self.access())

        def _reject_post(self, code, message=None):
            # HTTPConnection can send headers and body separately. On Windows
            # closing the socket with unread request bytes may reset the reply.
            # Send the rejection first. Discard only a bounded tail, never parse
            # it or wait for the entire advertised size of an invalid upload.
            self.close_connection = True
            if message is None:
                self.send_error(code)
            else:
                self.reply(dict(error=message, busy=code==409), code=code)
            try:
                self.wfile.flush()
                length = int(self.headers.get('Content-Length',0))
                if length > 0:
                    self.connection.settimeout(.2)
                    self.rfile.read(min(length, 128*1024))
            except (OSError, ValueError):
                pass

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/api/paper/state':
                if not self._paper_access():
                    return self.send_error(403)
                return self.reply(queue.state(self.headers.get('X-Paper-Rev')))
            if path not in ('/paper', '/paper.js', '/paper.css', '/paper_pdf.js',
                            '/choice_guard.js','/print_pass.js') and not path.startswith('/paper_vendor/'):
                return super().do_GET()
            if not self.access():
                return self.send_error(403)
            if path == '/paper':
                html = (HERE / 'paper.html').read_bytes().replace(b'__PAPER_KEY__', token.encode())
                if not printer:
                    html=html.replace(b'<script defer src="/print_pass.js"></script>',b'')
                return self._paper_reply(html, 'text/html; charset=utf-8')
            if path.startswith('/paper_vendor/') and not re.fullmatch(r'/paper_vendor/[\w.-]+', path):
                return self.send_error(404)
            p = HERE / path[1:]
            if p.suffix not in TYPES or not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(HERE):
                return self.send_error(404)
            return self._paper_reply(p.read_bytes(), TYPES[p.suffix])

        def do_POST(self):
            if self.path=='/api/ocr/print':
                self.close_connection=True
                mode=self.headers.get('X-Exam-Print')
                if (not self.access() or mode not in ('page','question','photo','code-photo','mixed-photo') or
                        len(self.headers.get_all('Host',[]))!=1):
                    return self._reject_post(403)
                try:
                    size=int(self.headers.get('Content-Length','0'))
                except ValueError:
                    size=0
                if (self.headers.get('Transfer-Encoding') or not 0<size<=6*1024*1024 or
                        self.headers.get_content_type()!='image/png' or
                        len(self.headers.get_all('Content-Length',[]))!=1):
                    return self._reject_post(400)
                data=self.rfile.read(size)
                result=None
                if printer and len(data)==size:
                    if mode=='code-photo':
                        result=printer.read(data,code_photo=True)
                    elif mode=='mixed-photo':
                        result=printer.read(data,mixed_photo=True)
                    else:
                        result=printer.read(data,photo=True) if mode=='photo' else printer.read(data,mode=='page')
                return self.reply(result or dict(ok=False))
            if self.path not in ('/api/paper/import', '/api/paper/command'):
                if self.path in ('/api/context','/api/memory/mode','/api/memory/release','/api/ask','/api/chat','/api/search') and queue.running:
                    if not self.access():
                        return self._reject_post(403)
                    return self._reject_post(409,'整卷正在运行，请先在整卷答题页暂停。')
                return super().do_POST()
            self.close_connection = True
            if not self._paper_access():
                return self._reject_post(403)
            try:
                if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length', [])) != 1:
                    return self._reject_post(400,'文件长度不明确。')
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= CAP:
                    return self._reject_post(400,'文件为空或超过 16 MiB，请分卷导入。')
                if self.path == '/api/paper/import':
                    if queue.running or not imports.acquire(blocking=False):
                        return self._reject_post(409,'请等待当前任务完成或先暂停。')
                    try:
                        if self.headers.get_content_type() != 'application/octet-stream':
                            return self._reject_post(400,'请使用本机文件或纯文本。')
                        name = unquote(self.headers.get('X-Paper-Name', ''))
                        if not 0 < len(name) <= 512:
                            return self._reject_post(400,'请检查文件名。')
                        data = self.rfile.read(size)
                        if len(data) != size:
                            raise ValueError('文件传输不完整，请重新选择。')
                        result = parse_file(name, data)
                    finally:
                        imports.release()
                else:
                    if self.headers.get_content_type() != 'application/json':
                        return self._reject_post(400,'请求格式错误。')
                    body = json.loads(self.rfile.read(size))
                    if not isinstance(body, dict):
                        raise ValueError('请求格式错误。')
                    result = queue.command(body)
                return self.reply(result)
            except (ConnectionError, BrokenPipeError):
                return
            except (UnicodeError, json.JSONDecodeError, RecursionError):
                return self.reply(dict(error='正文编码或结构无效，请导出为 UTF-8 文本后重试。'), code=400)
            except ValueError as exc:
                return self.reply(dict(error=str(exc)[:350]), code=400)
            except OSError:
                return self.reply(dict(error='读写失败，请检查本地目录权限和磁盘空间。'), code=503)
            except Exception:
                return self.reply(dict(error='无法处理这份文件。请导出为纯文本后重试。'), code=400)

    simple.fresh_page = page
    app.Handler = PaperHandler
    return queue
