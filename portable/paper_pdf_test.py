"""Browser checks for the offline reader, using generated PDFs and an OCR test double.

Usage: python -IB -X utf8 portable/paper_pdf_test.py --temp-root E:/scratch --browser PATH
Runs a separate Chromium profile, no camera, model or course service.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent


def stream(data, extra=b''):
    return b'<< /Length %d '%len(data) + extra + b' >>\nstream\n' + data + b'\nendstream'


def make_pdf(n=2, scan=False, mixed=False):
    # Include CJK via a synthetic inline ToUnicode table, no external fonts.
    cmap = b"""begincmap
/CMapType 2 def
1 begincodespacerange
<00> <ff>
endcodespacerange
3 beginbfchar
<58> <7EBF>
<59> <7A0B>
<5A> <5757>
endbfchar
endcmap"""
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>',
            b'<< /Type /Pages /Kids [ '+b' '.join(b'%d 0 R'%(7+2*i) for i in range(n))+b' ] /Count %d >>'%n,
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding /ToUnicode 4 0 R >>',
            stream(cmap),b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
            stream(zlib.compress((b'\xfa'*590+b'\x20'*10)*700),
                   b'/Type /XObject /Subtype /Image /Width 600 /Height 700 /BitsPerComponent 8 /ColorSpace /DeviceGray /Filter /FlateDecode')]
    for i in range(n):
        content = (b'BT /F1 16 Tf 72 700 Td (F%02d. ) Tj (XYZ) Tj 0 -22 Td '
                   b'(int x = a[i + 1];) Tj 0 -22 Td (A. yes) Tj 0 -22 Td (B. no) Tj ET') % (i+1)
        if scan:
            content = b'q 580 0 0 710 12 14 cm /Scan Do Q'
            if mixed:
                content += b' BT /F2 15 Tf 72 755 Td (Page 1) Tj ET'
        objs.extend([b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources '
                     b'<< /Font << /F1 3 0 R /F2 5 0 R >> /XObject << /Scan 6 0 R >> >> /Contents %d 0 R >>'%(8+2*i),
                     stream(content)])
    raw = bytearray(b'%PDF-1.7\n')
    offsets = []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(raw))
        raw.extend(b'%d 0 obj\n'%i + obj+b'\nendobj\n')
    pos = len(raw)
    raw.extend(b'xref\n0 %d\n0000000000 65535 f \n'%(len(objs)+1))
    raw.extend(b''.join(b'%010d 00000 n \n'%offset for offset in offsets))
    raw.extend(b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF'%(len(objs)+1,pos))
    return raw


JS = r"""
(async () => {
 const assert = (x,why) => { if (!x) throw Error(why) };
 const tests=[];
 const local = async name => new File([await (await fetch('/'+name)).arrayBuffer()],name);
 const read = window.readPaperPages;
 const reject = async (fn, part) => {
   try { await fn(); } catch(e) {
     assert(e.name===part || e.message.includes(part),'unexpected error: '+e.message); return;
   }
   throw Error('expected rejection '+part)
 };
 try {
   const a=await read(await local('text.pdf'));
   assert(a.text==='F01. 线程块\nint x = a[i + 1];\nA. yes\nB. no\n\nF02. 线程块\nint x = a[i + 1];\nA. yes\nB. no',a.text);
   tests.push('2-page CJK + CUDA text');
   const scan=await read(await local('scan.pdf'));
   assert(scan.text.includes('OCR1') && scan.warnings.some(s=>s.includes('OCR')),scan.text);
   const mixed=await read(await local('mixed.pdf'));
   assert(mixed.text.includes('OCR2'),mixed.text);
   tests.push('scan + scan with text header');
   const c=document.createElement('canvas'); c.width=4000;c.height=2500;
   const g=c.getContext('2d');g.font='60px monospace';g.fillText('A. int x = 1;',200,200);
   for (const name of ['png','jpeg','webp']){
     const blob=await new Promise(ok=>c.toBlob(ok,'image/'+name));
     const r=await read(new File([blob],'camera.'+name));
     assert(r.text.includes('OCR'),'missing recognition');
   }
   tests.push('large PNG/JPEG/WebP');
   await reject(()=>read(new File(['<svg/>'],'x.png')), '图片格式');
   await reject(()=>read({size:32*1024*1024+1}), '32 MiB');
   await reject(async()=>read(await local('long.pdf')), '80 页');
   await reject(async()=>read(new File(['abc'],'bad.pdf')), 'PDF');
   tests.push('limits + invalid input');
   const ctrl=new AbortController();
   await reject(async()=>read(await local('scan.pdf'),msg=>{if(msg.includes('OCR'))ctrl.abort()},ctrl.signal),'AbortError');
   tests.push('cancel');
   await fetch('/done',{method:'POST', body:JSON.stringify({tests})});
 } catch(e) {
   await fetch('/done',{method:'POST', body:JSON.stringify({tests,error:String(e)+' '+e.stack})});
 }
})();
"""


def check(browser, scratch):
    vendor = ROOT/'paper_vendor'
    for line in (vendor/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        digest, filename, _ = line.split()
        assert hashlib.sha256((vendor/filename).read_bytes()).hexdigest()==digest
    files={'/text.pdf':make_pdf(),'/scan.pdf':make_pdf(1,True),'/mixed.pdf':make_pdf(1,True,True),
           '/long.pdf':make_pdf(81),'/paper_pdf.js':(ROOT/'paper_pdf.js').read_bytes(),
           '/test.js':JS.encode(),'/':b'<!doctype html><meta charset=utf-8><script src="/paper_pdf.js"></script><script src="/test.js"></script>'}
    for f in vendor.iterdir():
        if f.suffix in ('.js','.mjs','.bcmap','.pfb','.ttf','.wasm','.icc'):
            files['/paper_vendor/'+f.name]=f.read_bytes()
    status={}
    done=threading.Event()
    pngs=[]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send(self, data, mime):
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Content-Security-Policy', "default-src 'self'; font-src 'self' blob: data:; img-src 'self' blob: data:; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path not in files:
                return self.send_error(404)
            mime='text/html' if self.path=='/' else 'text/javascript' if self.path.endswith(('.js','.mjs')) else 'application/wasm' if self.path.endswith('.wasm') else 'application/octet-stream'
            self.send(files[self.path],mime)

        def do_POST(self):
            size=int(self.headers.get('Content-Length',-1))
            if not 0<size<=6*1024*1024:
                return self.send_error(400)
            raw=self.rfile.read(size)
            if self.path=='/done':
                status.update(json.loads(raw))
                self.send(b'OK','text/plain')
                done.set()
            elif self.path=='/api/ocr/text':
                assert self.headers.get_content_type()=='image/png'
                assert raw[:8]==b'\x89PNG\r\n\x1a\n'
                w,h=struct.unpack('>II',raw[16:24])
                assert 0<min(w,h)<=max(w,h)<=3200 and w*h<=6600000
                pngs.append([w,h])
                self.send(json.dumps(dict(ok=True,text=f'OCR{len(pngs)} text example')).encode(),'application/json')
            else:
                self.send_error(404)

    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        cmd=[str(browser),'--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking',
             '--disable-component-update','--disable-default-apps','--disable-sync','--disable-crash-reporter',
             '--user-data-dir='+str(scratch/'profile'),'--disk-cache-dir='+str(scratch/'cache'),
             '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
             f'http://127.0.0.1:{server.server_port}/']
        proc=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            if not done.wait(50):
                raise RuntimeError('Test browser timed out')
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            server.shutdown()
    print(status,pngs)
    assert 'error' not in status and len(pngs)==5


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--browser',required=True,type=Path)
    ap.add_argument('--temp-root',required=True,type=Path)
    args=ap.parse_args()
    with tempfile.TemporaryDirectory(dir=args.temp_root.resolve(),ignore_cleanup_errors=True) as temp:
        check(args.browser,Path(temp))
