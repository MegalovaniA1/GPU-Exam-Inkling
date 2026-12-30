"""One Windows/macOS installer and a local-only independent reader."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import webbrowser

REPO=Path(__file__).resolve().parent
HOME=REPO/'.portable'
sys.path[:0]=[str(REPO/'portable'),str(REPO)]
import deploy
import engines
import weights

def cli():
    ap=argparse.ArgumentParser(description="GPU 课程 · 双平台安装与独立答题")
    ap.add_argument('--root',type=Path,help='新程序目录，默认 .portable/GPUExam')
    ap.add_argument('--reuse',type=Path,help='仅复用本机原 GPUExam 中通过校验的模型')
    ap.add_argument('--offline',action='store_true',help='不访问网络获取组件或模型')
    ap.add_argument('--login',action='store_true',help='仅当缺少分片且匿名访问受限时启动 GitHub 官方网页登录')
    ap.add_argument('--backend',choices=('auto','cuda','metal','cpu'),default='auto')
    ap.add_argument('--ctx',type=int,choices=(4096,8192),default=4096)
    ap.add_argument('--lean',action='store_true',help='从省内存模式启动')
    ap.add_argument('--port',type=int,default=18770)
    ap.add_argument('--no-browser',action='store_true')
    g=ap.add_mutually_exclusive_group()
    g.add_argument('--prepare-only',action='store_true',help='完整安装并检测页面后退出')
    g.add_argument('--platform-check',action='store_true',help='仅实测平台、课程、OCR 和页面，不下载权重，不能代替推理测试')
    g.add_argument('--check',action='store_true',help='完整离线校验，不启动推理')
    g.add_argument('--smoke',action='store_true',help='联网准备后运行向量、问答实测，配合 --offline 可断网实测')
    g.add_argument('--preload',action='store_true',help='打开网页前加载主模型，不提交题目')
    return ap.parse_args()

@contextmanager
def lock(path):
    """Use a kernel lock. It is released even if the installer is interrupted."""
    with path.open('a+b') as fd:
        if fd.tell()==0:
            fd.write(b'0')
            fd.flush()
        fd.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(fd.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('当前目录已有安装器或答题服务运行，请使用原窗口。') from exc
        yield

def request(port,path,body=None,*,timeout=600):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout)
    try:
        conn.request('GET' if body is None else 'POST',path,
            body=None if body is None else json.dumps(body,ensure_ascii=False).encode(),
            headers={'Origin':f'http://127.0.0.1:{port}','Content-Type':'application/json'})
        res=conn.getresponse()
        raw=res.read()
        if res.status!=200:
            raise RuntimeError(f'本地 {path} 返回 {res.status}，请检查配置与资源余量。')
        if path in ('/','/paper'):
            return raw.decode('utf8')
        if path=='/api/ask':
            for line in raw.splitlines():
                event=json.loads(line)
                if event.get('type')=='done':
                    return event['data']
                if event.get('type')=='error':
                    raise RuntimeError(str(event.get('text') or event.get('error') or '推理失败')[:200])
            raise RuntimeError('未收到完整答题回执。')
        return json.loads(raw)
    finally:
        conn.close()

def reopen(port,no_browser):
    """Reopen the local reader without touching its paper, mode or running request."""
    try:
        info=request(port,'/api/home',timeout=3)
        if not (isinstance(info,dict) and info.get('engine')=='Inkling 2 Mini'
                and info.get('independent_questions') and info.get('count')==1422):
            raise ValueError('不是本应用')
        state=request(port,'/api/memory',timeout=3)
        if not isinstance(state,dict) or state.get('mode') not in ('resident','lean'):
            raise ValueError('未知的内存模式')
    except ConnectionRefusedError:
        return False
    except (OSError,ValueError,http.client.HTTPException,RuntimeError) as exc:
        raise RuntimeError(f'无法确认端口 {port} 上的服务。请检查原窗口，未启动第二个模型。') from exc
    url=f'http://127.0.0.1:{port}/'
    mode='常驻' if state['mode']=='resident' else '省内存'
    print(f'本机已有答题服务，沿用原窗口设置和试卷。{info.get("backend")} · {info.get("ctx")} · {mode}',flush=True)
    if not (info.get('ready') and info.get('running') and state.get('loaded')):
        print('原服务的模型尚未就绪。若已卸载，将在下次提交时加载。',flush=True)
    print(url,flush=True)
    if not no_browser:
        webbrowser.open(url)
    return True

def preload(engine):
    """Use the normal load path and its resource guards, without a generated answer."""
    rt=engine.runtime
    print('正在加载本机 Inkling 2 Mini，请保留此窗口…',flush=True)
    with rt.lock:
        rt.load(lambda kind,msg: print(msg,flush=True),lambda:None)
        info=engine.info()
        if not (info.get('running') and info.get('ready') and info.get('independent_questions')):
            raise RuntimeError('主模型尚未就绪，请检查模型和可用内存。')
        mode='省内存' if rt.model.lean else '常驻'
        print(f'模型已就绪 · {info["backend"].upper()} · {info["ctx"]//1024}K · {mode} · 独立答题',flush=True)

def smoke(engine,port):
    rt=engine.runtime
    if not rt.embed_ready(engine.course,lambda:None):
        raise RuntimeError('向量引擎未启动，请检查模型、索引与可用内存。')
    import rag
    try:
        vector=rag.embed(['共享内存的 bank 冲突'])
        if len(vector)!=1 or len(vector[0])!=1024:
            raise RuntimeError('向量维度异常。')
        print('本地向量服务通过，1024 维。',flush=True)
    finally:
        rt.clear_embed()
    start=time.perf_counter()
    reply=request(port,'/api/ask',dict(
        q='【单选】在 CUDA 中哪个内置变量表示线程在线程块内的索引？\nA. gridDim\nB. threadIdx\nC. blockIdx\nD. blockDim',
        code='',choice='auto',code_mode=False,wide=False,cann_mode='auto',lecture_only=False,
        grounded=False,auto_check=True,stream=True))
    info=request(port,'/api/home')
    if not reply.get('ink',{}).get('complete') or not info['ready'] or not info['running']:
        raise RuntimeError('未完成真实推理，请核对驱动、内存和可用资源。')
    answer=reply['answer'].strip()
    print(f'独立答题实测 {info["backend"]}，窗口 {reply["ctx"]}，{time.perf_counter()-start:.2f} 秒，选项 {answer[:8]}。')
    if answer!='B':
        raise RuntimeError('回答与自测题参考选项不一致，请检查实际输出。')

def check_ocr(system,root):
    if system==engines.WIN:
        from first_start import ocr_languages
        if not ocr_languages(root):
            raise RuntimeError('未确认中文 OCR 组件。')
    else:
        import mac_ocr
        mac_ocr.prepare(root)

def serve(root,system,backend,args):
    os.chdir(root)
    sys.path[:0]=[str(root/'portable'),str(root/'Photo'),str(root)]
    import runtime_adapter
    runtime_adapter.prepare(root)
    import single_camera as cam
    app=cam.install()
    runtime_adapter.configure(root,app,backend)
    import answer_stream
    answer_stream.install(app,cam.single.simple)
    import reasoning_budget
    reasoning_budget.install(app,cam.single)
    if system!=engines.WIN:
        import mac_ocr
        mac_ocr.install(root)
    render=cam.single.simple.fresh_page
    badge=(REPO/'portable/backend.js').read_bytes()
    def page(*args,**kwargs):
        return render(*args,**kwargs).replace(b'</body>',b'<script>'+badge+b'</script></body>',1)
    cam.single.simple.fresh_page=page
    test=args.smoke or args.check or args.prepare_only or args.platform_check
    ocr_error=None
    if test or not (root/'state'/'.ocr-ready').is_file():
        try:
            check_ocr(system,root)
            (root/'state'/'.ocr-ready').touch()
        except (RuntimeError,OSError) as exc:
            ocr_error=exc
            print(f'识别功能未通过自检。{exc} 仍可使用文字答题。')
    engine=app.ReaderEngine(args.ctx)
    papers=None
    printer=None
    try:
        import paper_web
        import ocr_setup
        if ocr_setup.prepare(HOME,offline=args.offline or args.check):
            import printed_exam
            printer=printed_exam.Reader(HOME/'exam-ocr')
            print('印刷选择题识别已就绪，按需使用 CPU。',flush=True)
        else:
            print('当前使用系统 OCR 和原代码识别。',flush=True)
        papers=paper_web.install(app,cam.single.simple,engine,HOME/'paper-current.json',printer)
        engine.set_mode('lean' if args.lean else 'resident')
        with app.web(engine,0 if test else args.port) as srv:
            srv.attached=False
            srv.cann_assets,srv.diagrams=cam.single.simple.assets()
            port=srv.server_port
            url=f'http://127.0.0.1:{port}/'
            info=request(port,'/api/home')
            html=request(port,'/')
            if (not info.get('independent_questions') or info['count']!=1422 or
                    info.get('banks') != {'exam':130, 'practice':2186} or
                    any(link in html for link in ('href="/past"', '往年题原图', '查看往年题')) or
                    not all(k in html for k in ('cameraOpen','camShutter','camAnswer','nextQuestion','portable-backend','paperOpen','reasoningBudget'))):
                raise RuntimeError('单题服务、讲义或拍照页面检查失败。')
            if '/paper.js' not in request(port,'/paper'):
                raise RuntimeError('整卷答题页面检查失败。')
            print(f'本机独立答题页面通过。实际选择 {info["backend"].upper()}，{info["ctx"]//1024}K。',flush=True)
            if info.get('backend_notice'):print(info['backend_notice'])
            print(runtime_adapter.resource_report(engine.runtime), flush=True)
            if args.smoke:
                smoke(engine,port)
            elif args.platform_check:
                print('仅通过平台检查，未验证模型推理。')
            elif test:
                print('文件与页面已检查。请用 --offline --smoke 验证真实问答。')
            else:
                if args.preload:
                    preload(engine)
                print('单题和资料库',url,'\n整卷答题',url+'paper','  关闭此终端或按 Ctrl+C 结束。',flush=True)
                if not args.no_browser:webbrowser.open(url)
                while True:time.sleep(1)
            if ocr_error:
                raise RuntimeError('上述测试已执行，但 OCR 自检未通过。'+str(ocr_error))
    finally:
        if printer is not None:
            printer.close()
        if papers is not None:
            papers.close()
        engine.close()

def main():
    args=cli()
    system=engines.identify()
    if sys.version_info[:2] not in ((3,12),(3,13)):
        raise RuntimeError('请使用 install.cmd 或 install.command 获取配套 Python。')
    if not 1024<=args.port<=65535:
        raise ValueError('端口范围为 1024 到 65535。')
    if args.preload and reopen(args.port,args.no_browser):
        return
    root=(args.root or HOME/'GPUExam').expanduser().absolute()
    if root.is_symlink() or root.is_junction():
        raise ValueError('请选择实际安装目录。')
    root=root.resolve()
    reuse=args.reuse.expanduser().resolve() if args.reuse else None
    offline=args.offline or args.check
    if offline and args.login:
        raise ValueError('离线检查不能启动网页登录。')
    tmp=HOME/'tmp'
    tmp.mkdir(parents=True,exist_ok=True)
    os.environ.update(TMPDIR=str(tmp),TEMP=str(tmp),TMP=str(tmp),PYTHONDONTWRITEBYTECODE='1')
    # Installer authentication must not be forwarded to model or OCR subprocesses.
    if args.check and not root.is_dir():
        raise FileNotFoundError(f'请先联网安装，未找到 {root}')
    root.parent.mkdir(parents=True,exist_ok=True)
    with lock(HOME/'install.lock'), lock(root.parent / ('.'+root.name+'.gpu.lock')):
        deploy.ensure(root,system,offline,args.check,args.login)
        if args.smoke:
            deploy.validate(root,system,True)
        for key in ('GH_TOKEN','GITHUB_TOKEN','GIT_ASKPASS','GITHUB_PAT'):
            os.environ.pop(key,None)
        engines.ensure(root,system,HOME/'downloads',offline)
        backend=engines.select(root,system,args.backend)
        if not args.platform_check:
            weights.ensure(root,offline=offline,reuse=reuse)
        serve(root,system,backend,args)

if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('已停止。')
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError,http.client.HTTPException) as exc:
        sys.exit('准备或运行未完成。'+str(exc))
