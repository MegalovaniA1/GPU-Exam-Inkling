"""Turn the verified 39 base into a separate, versioned installation."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import tempfile
import unicodedata
import zipfile
import course_parts
import engines
import install_39
import install_ocr
import prepare

HERE=Path(__file__).resolve().parent
REPO=HERE.parent
STAMP='.course-install.json'
OVERLAY=('mac_ocr.py','runtime_adapter.py','runtime_guard.py')
WIN_ONLY=('bin/','exam8/cudaStudy/trio/engine/')

def extras():
    pairs={f'portable/{name}':HERE/name for name in OVERLAY}
    for folder,names in {
        'Photo':['camera.css','camera.html','camera.js','single_camera.py'],
        'AutoCheck':['conv_choice.py','phase_check.py','stride_choice.py','tile_reads.py','warp_read.py','warp_choice.py']
    }.items():
        for name in names:
            rel=f'{folder}/{name}'
            pairs[rel]=HERE/'payload'/rel
    return pairs

def version(system):
    inputs=[prepare.SHA256,install_39.PROGRAM,install_39.PICTURES,install_ocr.BUNDLE,system]
    inputs.extend(engines.digest(p) for p in extras().values())
    return hashlib.sha256('\n'.join(inputs).encode('ascii')).hexdigest()

def read(p):
    return json.loads(p.read_bytes())

def included(k,system):
    return system==engines.WIN or not k.startswith(WIN_ONLY)

def base(stage,system):
    with prepare.package(None,stage) as joined, zipfile.ZipFile(joined) as z:
        files=z.infolist()
        if shutil.disk_usage(stage).free<sum(x.file_size for x in files)+220*1024**2:
            raise RuntimeError('磁盘空间不足，请留出至少 22 GiB 后重试。')
        for x in files:
            if not x.filename.startswith('GPUExam/') or '\\' in x.filename or ':' in x.filename:
                raise ValueError('基础包有异常路径。')
            rel=x.filename[len('GPUExam/'):]
            if x.is_dir() or not included(rel,system):
                continue
            out=stage/rel
            if '..' in Path(rel).parts or not out.resolve().is_relative_to(stage):
                raise ValueError('基础包路径越界。')
            out.parent.mkdir(exist_ok=True,parents=True)
            with z.open(x) as stream,out.open('xb') as dst:
                shutil.copyfileobj(stream,dst,1024**2)
    install_ocr.verify_file(stage/'files.sha256.json',install_ocr.BASE)
    manifest=read(stage/'files.sha256.json')
    for k,h in manifest.items():
        if included(k,system):
            install_ocr.verify_file(stage/k,h)
    return {k:h for k,h in manifest.items() if included(k,system)}

def build(stage,system):
    originals=base(stage,system)
    # The legacy wrapper requires Windows. Reuse its bundle and path checks directly.
    ocr=install_ocr.verify_bundle(install_ocr.SRC,install_ocr.BUNDLE)
    for name in ocr:
        out=stage/'CUDA-OCR'/name
        out.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(install_ocr.SRC/name,out)
    for launch in install_ocr.launchers(ocr):
        shutil.copyfile(install_ocr.SRC/launch,stage/launch)
    install_39.inspect_or_copy(stage,stage)
    for name,source in extras().items():
        path=stage/name
        if path.exists() and name!='AutoCheck/phase_check.py':
            raise ValueError('模块路径重复 '+name)
        path.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,path)
    for folder in ('temp','state','models'):
        (stage/folder).mkdir(exist_ok=True)
    manifest={'files.sha256.json':install_ocr.BASE,**originals}
    for p in stage.rglob('*'):
        if p.is_file():
            rel=unicodedata.normalize('NFC',p.relative_to(stage).as_posix())
            if rel not in manifest or rel in ('AutoCheck/phase_check.py',):
                manifest[rel]=engines.digest(p)
    data=dict(version=version(system),system=system,files=manifest)
    (stage/STAMP).write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf8')

def validate(root,system,full):
    marker=root/STAMP
    if root.is_symlink() or root.is_junction() or not marker.is_file() or marker.is_symlink():
        raise ValueError(f'已有目录不是本版的完整安装，请保留目录并指定新的 --root。{root}')
    data=read(marker)
    if data['version']!=version(system) or data['system']!=system:
        raise RuntimeError('安装版本或平台有变化，请换用新 --root 并用 --reuse 指定旧模型目录。')
    check=data['files']
    install_ocr.verify_file(root/'files.sha256.json',install_ocr.BASE)
    for k,h in read(root/'files.sha256.json').items():
        if included(k,system) and check.get(k)!=h:
            raise ValueError('基础文件清单不同 '+k)
    if len(check)<2600:
        raise ValueError('安装清单不完整。')
    for k,p in extras().items():
        if engines.digest(p)!=check.get(k):
            raise ValueError('组件与安装清单不一致 '+k)
    for k,h in check.items():
        if not full and not k.endswith(('.py','.js','.html','.css','.ps1','.exe','.dll')):continue
        p=root/k
        if not p.resolve().is_relative_to(root) or p.is_symlink() or not p.is_file() or engines.digest(p)!=h:
            raise ValueError('程序或课程文件校验不符，未覆盖 '+str(p))
    if len(read(root/'course_data/library.json')['rows'])!=1422:
        raise ValueError('课程索引数量不符。')
    print(f'课程文件 {"完整校验" if full else "启动检查"}通过，共 {len(check)} 个文件，1422 张讲义图。',flush=True)

def ensure(root,system,offline,check=False,login=False):
    if os.path.lexists(root):
        validate(root,system,check)
        return
    if check:
        raise FileNotFoundError(f'请先联网安装，未找到 {root}')
    course_parts.ensure(REPO,offline=offline,login=login)
    root.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='.gpu-staging-',dir=root.parent) as tmp:
        stage=Path(tmp)/'app'
        stage.mkdir()
        build(stage,system)
        validate(stage,system,True)
        if os.path.lexists(root):
            raise FileExistsError('目标已存在，未覆盖。')
        stage.rename(root)
