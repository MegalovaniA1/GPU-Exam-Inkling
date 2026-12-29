"""Optional CPU-only line reader. Keep its wheels outside the model environment."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import zipfile

MODEL_SHA = '6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884'
MODEL = 'rapidocr/models/PP-OCRv6_rec_small.onnx'
DET = 'rapidocr/models/PP-OCRv6_det_small.onnx'
DET_SHA = '090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f'
RAPID = 'rapidocr==3.10.1'
MARK = '.exam-ocr.json'
# Wheel SHA-256 values published by PyPI for native CPython 3.12/3.13.
WHEELS = {
    'numpy==2.6.0': (
        'd1d547b9a856331708e9d722ff6c291d93b79730d27103513b63590e186befeb',
        'ab5d5c7f89194f1d0dc7c3595ec2394e47e3ff2633d954393bf2a2de84e209e4',
        'fbc338f1c27a76fa66412bd5fb8673ed1e55294463dda15a49deaf59aeec2fa0',
        '7fb5108428ca11eee17d8323ffaa75a9e3b27dcf5a24d59195eaecbbc7a7a6a3'),
    'onnxruntime==1.32.0': (
        'd52510bbbcc880c13b826f7d75cdf33ac5cf0bb864d960000fc29ce73f0cb83e',
        'efe7456952c243a05a53d5b8732953625144642c2f3989094277f6217f0c0c40',
        '27bf5dad46355a8a435c9c4e1556464d99ca834ea44e0f452909712068b8821b',
        'c7f9aa98036ba2a47aa041a4a8c6d0a1f7bfe1bde44c131dcd15ce334f2f148d'),
    'opencv-python-headless==5.1.0.95': (
        '512f5c704eeedd0c550cf2daca42e4312f6d30bb047680f1563c661eb9ee7e82',
        '2fd11ce2e88feb28869ad5762a31546ce0062e7c55c130c425ccd3918a19e4fa'),
    'flatbuffers==26.12.11': ('d66fbef33012bcb895eed8254f91ced8c3d5ef4ed6019ae3fe96195edd53e6b3',),
    'packaging==26.4': ('81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2',),
    'protobuf==7.37.1': (
        'e68478a816f168492354ee05fea56fd114ecf3d19014a9e8bd2afb15ecb82713',
        '95e9203bdda228df098d4edee78602d00d31939189cddebd488e2c3990834cc8',
        '4bd055200f6efc2ce1a7bdfc73c9849092b2c12b3a3f6be4d39cc1d1c4a7331d'),
    RAPID: ('2ee479ab844a802aaffb22b8dd3ae05b5a5f73094578cfdd533c16bf8431a31d',),
}

_PROBE = r"""
from pathlib import Path
import sys
base=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(base))
import numpy as np, cv2, onnxruntime as ort
if not all(Path(x.__file__).resolve().is_relative_to(base) for x in (np,cv2,ort)):
    raise RuntimeError('unexpected OCR module path')
opt=ort.SessionOptions()
opt.intra_op_num_threads=1
opt.inter_op_num_threads=1
ort.disable_telemetry_events()
sess=ort.InferenceSession(str(base/'rec.onnx'),sess_options=opt,providers=['CPUExecutionProvider'])
inp,=sess.get_inputs()
if inp.shape[1:3]!=[3,48] or sess.get_providers()!=['CPUExecutionProvider']:
    raise RuntimeError('unexpected OCR model interface')
out,=sess.run(None,{inp.name:np.zeros((1,3,48,320),dtype=np.float32)})
if out.ndim!=3 or out.shape[0]!=1 or out.shape[2]!=18710 or not np.isfinite(out).all():
    raise RuntimeError('unexpected OCR output')
if len(sess.get_modelmeta().custom_metadata_map['character'].split('\n'))+2!=out.shape[2]:
    raise RuntimeError('unexpected OCR dictionary')
det=ort.InferenceSession(str(Path(sys.argv[2])),sess_options=opt,providers=['CPUExecutionProvider'])
mask,=det.run(None,{det.get_inputs()[0].name:np.zeros((1,3,128,192),dtype=np.float32)})
if mask.shape!=(1,1,128,192) or not np.isfinite(mask).all():
    raise RuntimeError('unexpected detector output')
"""

def _stamp():
    return dict(python=sys.implementation.cache_tag,system=sys.platform,
                machine=platform.machine().lower(),model=MODEL_SHA,wheels=list(WHEELS))


def _local_dir(p):
    return p.is_dir() and not p.is_symlink() and not p.is_junction()


def ready(home):
    """A successfully probed matching build with the original model is present."""
    dst=Path(home)/'exam-ocr'
    try:
        if not _local_dir(dst) or json.loads((dst/MARK).read_bytes())!=_stamp():
            return False
        for name in ('rec.onnx','LICENSE.rapidocr','MODEL_LICENSES.md',
                     'cv2/__init__.py','numpy/__init__.py','onnxruntime/__init__.py'):
            f=dst/name
            if not f.is_file() or not f.resolve().is_relative_to(dst.resolve()):
                return False
        with (dst/'rec.onnx').open('rb') as f:
            return hashlib.file_digest(f,'sha256').hexdigest()==MODEL_SHA
    except (OSError,ValueError,RuntimeError):
        return False


def _run(work,args,task,timeout):
    env=dict(os.environ,TEMP=str(work),TMP=str(work),TMPDIR=str(work),
             PIP_CONFIG_FILE=os.devnull,PIP_CACHE_DIR=str(work/'cache'),
             PYTHONDONTWRITEBYTECODE='1')
    for k in ('GH_TOKEN','GITHUB_TOKEN','GITHUB_PAT','GIT_ASKPASS'):
        env.pop(k,None)
    proc=subprocess.run([sys.executable,'-IB','-X','utf8',*args],cwd=work,env=env,
                        stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout,
                        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if proc.returncode:
        raise RuntimeError(task+'失败，可在联网时重新运行安装脚本。')


def detector_ready(directory):
    path=directory/'det.onnx'
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size>12*1024*1024:
            return False
        with path.open('rb') as f:
            return hashlib.file_digest(f,'sha256').hexdigest()==DET_SHA
    except OSError:
        return False


def _build(work,dst,det_only=False):
    wheels=work/'wheels'
    wheels.mkdir()
    req=work/'requirements.txt'
    req.write_text(''.join(pkg+''.join(' --hash=sha256:'+h for h in hashes)+'\n'
                           for pkg,hashes in WHEELS.items() if not det_only or pkg==RAPID),encoding='ascii')
    pip=['-m','pip','--isolated','--no-cache-dir','--disable-pip-version-check','--no-input']
    flags=['--only-binary=:all:','--no-deps']
    _run(work,[*pip,'download',*flags,'--retries','1','--timeout','20',
               '--index-url','https://pypi.org/simple','--require-hashes',
               '-r',str(req),'--dest',str(wheels)],'OCR 组件下载或校验',300)
    wheel=wheels/'rapidocr-3.10.1-py3-none-any.whl'
    # Both networks are in the original pinned wheel. Never import a downloader at inference time.
    with zipfile.ZipFile(wheel) as z:
        detector=z.read(DET)
    if hashlib.sha256(detector).hexdigest()!=DET_SHA:
        raise RuntimeError('拍照文字检测组件校验失败。')
    if det_only:
        stage=work/'det.onnx'
        stage.write_bytes(detector)
        _run(work,['-S','-c',_PROBE,str(dst),str(stage)],'拍照文字检测自检',40)
        if os.path.lexists(dst/'det.onnx'):
            raise RuntimeError('已存在其他检测文件，未覆盖。')
        stage.rename(dst/'det.onnx')
        return
    _run(work,[*pip,'install',*flags,'--no-index','--no-compile','--ignore-installed',
               '--target',str(dst),*(str(p) for p in wheels.glob('*.whl') if p!=wheel)],
         '独立 OCR 依赖安装',150)
    with zipfile.ZipFile(wheel) as z:
        model=z.read(MODEL)
        if hashlib.sha256(model).hexdigest()!=MODEL_SHA:
            raise RuntimeError('OCR 模型校验失败。')
        (dst/'rec.onnx').write_bytes(model)
        for src,filename in [('LICENSE','LICENSE.rapidocr'),('MODEL_LICENSES.md','MODEL_LICENSES.md')]:
            (dst/filename).write_bytes(z.read('rapidocr-3.10.1.dist-info/licenses/'+src))
    (dst/'det.onnx').write_bytes(detector)
    _run(work,['-S','-c',_PROBE,str(dst),str(dst/'det.onnx')],'OCR 离线 CPU 识别自检',40)
    (dst/MARK).write_text(json.dumps(_stamp()),encoding='utf8')


def prepare(home,offline=False):
    """Called under the project install lock. Any failure leaves native OCR usable."""
    home=Path(home).absolute()
    dst=home/'exam-ocr'
    try:
        if ready(home):
            if not detector_ready(dst):
                if not offline and not os.path.lexists(dst/'det.onnx'):
                    print('正在补齐拍照文字检测组件，下载约 27 MB，保留原识别器。',flush=True)
                    with tempfile.TemporaryDirectory(prefix='ocr-photo-',dir=home) as temp:
                        _build(Path(temp),dst,det_only=True)
                else:
                    print('未启用拍照文字检测模型，保留原印刷识别与本地分行。',flush=True)
            return True
        if offline:
            return False
        if sys.platform=='darwin':
            if platform.machine()!='arm64' or int(platform.mac_ver()[0].split('.')[0])<15:
                raise RuntimeError('当前可选识别组件仅支持 Apple 芯片的 macOS 15 及以上版本和 Windows x64。')
        if dst.is_symlink() or dst.is_junction() or (dst.exists() and not (dst/MARK).is_file()):
            raise RuntimeError('保留已有的非托管 exam-ocr 目录。')
        home.mkdir(parents=True,exist_ok=True)
        print('正在安装可选文字识别组件，约 110 MB，首次检测使用 CPU。',flush=True)
        with tempfile.TemporaryDirectory(prefix='ocr-setup-',dir=home) as temp:
            work=Path(temp)
            stage=work/'new'
            _build(work,stage)
            # Publish by local rename only after successful CPU inference.
            old=None
            if dst.exists():
                old=home/(work.name+'-previous')
                dst.rename(old)
            try:
                stage.rename(dst)
            except OSError:
                if old is not None:
                    old.rename(dst)
                raise
            if old is not None:
                # Only our old build, already verified as managed, goes to the temp cleanup.
                old.rename(work/'previous')
        return True
    except (OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError,zipfile.BadZipFile) as exc:
        if ready(home):
            print(f'未补齐拍照文字检测，保留原印刷识别与本地分行。{exc}',flush=True)
            return True
        print(f'可选文字识别组件未启用，保留系统 OCR。{exc}',flush=True)
        return False


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='安装或检查独立 OCR 组件')
    parser.add_argument('--home',type=Path,default=Path(__file__).resolve().parents[1]/'.portable')
    parser.add_argument('--offline',action='store_true')
    args=parser.parse_args()
    ok=prepare(args.home,args.offline)
    print('独立 OCR 组件已就绪。' if ok else '使用系统 OCR。')
    if ok:
        print('拍照文字检测器已就绪。' if detector_ready(args.home/'exam-ocr') else '拍照文字检测器未就绪。')
    raise SystemExit(0 if ok else 1)
