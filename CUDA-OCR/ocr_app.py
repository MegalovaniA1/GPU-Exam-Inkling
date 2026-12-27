"""Additional code-scan view for the unmodified GPUExam Windows package."""
from pathlib import Path
import hashlib
import json
import sys
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
APP = ROOT / 'exam8/cudaStudy/ink_main'
STATIC = {
    'mixed.js': 'mixed.js', 'terms.js':'terms.js', 'lookup.js':'lookup.js',
    'ocr.js': 'ocr.js', 'glyph.js': 'glyph.js', 'ocr.css': 'ocr.css',
    'tesseract.min.js': 'vendor/tesseract.min.js', 'worker.min.js': 'vendor/worker.min.js',
    'tesseract-core-lstm.wasm.js': 'vendor/tesseract-core-lstm.wasm.js',
    'eng.traineddata.gz': 'vendor/eng.traineddata.gz',
}
def verify():
    hashes = json.loads((HERE/'checksums.json').read_bytes())
    if not set(STATIC.values()).union({'ocr_app.py','recognise.js'}) <= hashes.keys():
        raise ValueError('缺少 OCR 本地资源清单。')
    for name,digest in hashes.items():
        f=HERE/name
        if not f.resolve().is_relative_to(HERE) or not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=digest:
            raise ValueError('OCR 文件损坏或版本不符，请重新安装增强包。'+name)
    return hashlib.sha256((HERE/'checksums.json').read_bytes()).hexdigest()[:16]

def render(page, prefix, port=18762):
    html=page.decode('utf8')
    def once(old,new):
        nonlocal html
        if html.count(old)!=1:
            raise ValueError('当前答题页面与截图增强包不匹配。可继续使用原 21 入口。')
        html=html.replace(old,new,1)
    def content(name):
        return (HERE/STATIC[name]).read_text(encoding='utf8')
    # Original inline-only scripts/styles remain inline. Permit just the local OCR worker.
    once("connect-src 'self';",f"connect-src 'self'; worker-src http://127.0.0.1:{port}{prefix}worker.min.js;")
    once('</head>', '<style>'+content('ocr.css')+'</style></head>')
    additions=''.join(f'<script data-assets="{prefix}">\n'+content(name)+'\n</script>'
                      for name in ('tesseract.min.js','glyph.js','mixed.js','ocr.js','terms.js','lookup.js'))
    once('</body>',additions+'</body>')
    once('图片识题 · Ctrl+V','图片识题 · CUDA 增强')
    once('async function recognise(){', (HERE/'recognise.js').read_text(encoding='utf8')+'\nasync function recognise(){')
    once('<option value="text">中文题干</option>', '<option value="auto">整题自动</option><option value="text">中文题干</option>')
    once("async function loadScan(file,code){","async function loadScan(file,code,manual=false){")
    once("$('scanKind').value=code?'code':'text';", "if(!manual)$('scanKind').value=code?'code':'auto';")
    once("loadScan(f,$('scanKind').value==='code');","loadScan(f,$('scanKind').value==='code',true);")
    once(" const key=++ticket;\n $('scanAgain').disabled=true;", """ const key=++ticket;
 const kind=$('scanKind').value, whole=kind==='auto', isCode=kind==='code';
 const active=()=>key===ticket;
 function display(result){
  if(!active())return;
  raw.value=result.text;raw.setSelectionRange(0,0);count();$('scanEdit').hidden=false;
  window.CudaScan.review(result);
  status(result.label+'　请校对后'+(whole?'填入题干。':'填入。'));
 }
 window.CudaScan?.clear();
 $('scanAgain').disabled=true;""")
    once("  const tmp=make('canvas'),max=Math.max(w,h)", """  if(isCode && window.CudaScan && $('scanEngine').value!=='windows'){
   const result=await window.CudaScan.read(canvas,[x,y,w,h],active);
   if(!active())return;
   if(result){display(result);return}
  }
  const tmp=make('canvas'),max=Math.max(w,h)""")
    once("  const answer=await fetch('/api/ocr/'+$('scanKind').value,","""  const answer=await fetch('/api/ocr/'+(isCode?'code':'text'),""")
    once("  if(!answer.ok||!result.ok)throw Error(result.error||'请换用清晰的题面。');","""  if(whole&&window.CudaScan&&$('scanEngine').value!=='windows'){
   const win=result.ok?result.text:'';
   if(window.ExamScan.route(win)!=='zh'||$('scanEngine').value==='english'){
    status('整题识别 · 正在核对英文、代码和选项…');
    const merged=await window.CudaScan.read(canvas,[x,y,w,h],active,win);
    if(!active())return;
    if(merged){display(merged);return}
   }
  }
  if(!answer.ok||!result.ok)throw Error(result.error||'请换用清晰的题面。');""")
    once("  status('本机识别完成 · '+result.lang+'　请对照上图校对。');","""  if((isCode||whole)&&window.CudaScan)window.CudaScan.review({text:result.text,original:result.text,notes:['本次使用 Windows 识别，请核对数字、符号和缩进。']});
  status('Windows 本机识别 · '+result.lang+'　请对照上图校对。');""")
    once('  ticket++;canvas.width=canvas.height=1;', '  window.CudaScan?.clear();ticket++;canvas.width=canvas.height=1;')
    return html.encode('utf8')

def integrate():
    version=verify()
    prefix='/cuda-ocr/'+version+'/'
    if not (APP/'ink_app.py').is_file():
        raise ValueError('请先安装至含 run.cmd 的 GPUExam 目录。')
    sys.path.insert(0,str(APP))
    import ink_app
    if ink_app.ROOT != ROOT:
        raise ValueError('当前目录与课程系统不匹配。')
    old=ink_app.Handler
    class View(old):
        def end_headers(self):
            if self.path==prefix+'worker.min.js':
                self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'")
            super().end_headers()
        def do_GET(self):
            if not self.access():return self.send_error(403)
            path=urlsplit(self.path).path
            if path=='/':
                return self.reply(render(self.server.page,prefix,self.server.server_port),'text/html; charset=utf-8')
            if path.startswith(prefix):
                name=path[len(prefix):]
                if name not in ('worker.min.js','eng.traineddata.gz','tesseract-core-lstm.wasm.js'):return self.send_error(404)
                mime='application/javascript' if name.endswith('.js') else 'text/css' if name.endswith('.css') else 'application/octet-stream'
                return self.reply((HERE/STATIC[name]).read_bytes(),mime)
            return super().do_GET()
    # Only the page and a fixed list of GET assets change. All POST endpoints,
    # retrieval, inference, budgets and the original launcher stay upstream.
    ink_app.Handler=View
    return ink_app

if __name__=='__main__' and sys.argv[1:]==['--files']:
    engine=integrate()
    render(engine.ink_ui.render(ROOT),'/cuda-ocr/check/')
    print('CUDA 截图组件完整，已匹配原版界面。请再运行浏览器内的截图自测。')
else:
    engine=integrate()
    web=engine.web
    ReaderEngine=engine.ReaderEngine
    if __name__=='__main__':
        engine.main()
