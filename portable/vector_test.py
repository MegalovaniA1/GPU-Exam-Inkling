"""Mac runner check: verify published ranges and a real vector request on the native backend."""
from pathlib import Path
import os
import sys

REPO=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(REPO/'portable'),str(REPO)]
import deploy
import weights
import engines

def verify():
    root=REPO/'.portable/GPUExam'
    system=engines.identify()
    if system not in (engines.ARM,engines.INTEL) or os.environ.get('GITHUB_ACTIONS')!='true':
        raise RuntimeError('这是专用的 macOS CI 测试，请在自己的电脑使用 --smoke。')
    tmp=REPO/'.portable/tmp'
    os.environ.update(TMPDIR=str(tmp),TEMP=str(tmp),TMP=str(tmp))
    if Path('/etc/ssl/cert.pem').exists():
        os.environ.setdefault('SSL_CERT_FILE','/etc/ssl/cert.pem')
    deploy.validate(root,system,True)
    models=weights._loader(root)
    models.probe()
    for spec in models.ALL:
        if spec==models.MAIN:continue
        if not (root/spec.path).is_file():
            models.download_one(root,spec)
        models.verify_file(root/spec.path,spec)
    backend=engines.select(root,system)
    os.chdir(root)
    sys.path[:0]=[str(root/'portable'),str(root/'Photo'),str(root)]
    import runtime_adapter
    runtime_adapter.prepare(root)
    import single_camera as cam
    app=runtime_adapter.configure(root,cam.install(),backend)
    engine=app.ReaderEngine(4096)
    try:
        import rag
        rt=engine.runtime
        if not rt.embed_ready(engine.course,lambda:None):
            raise RuntimeError('向量引擎或索引核对未通过。')
        vector=rag.embed(['线程块与线程束'])
        assert len(vector)==1 and len(vector[0])==1024
        assert rt.model_calls==0 and rt.embedding_calls==1
        print('向量实测通过。未运行主模型。')
    finally:
        engine.close()

if __name__=='__main__':
    verify()
