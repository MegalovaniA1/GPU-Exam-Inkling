"""Verify and add the independent reader to a verified GPUExam installation."""
import argparse
import contextlib
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
PROGRAM = '8be88416ac1428e0263137274a6f813bf1f364540e8b9ad125cf9c34a7689362'
PICTURES = '3f2a2145882281a003f76eed0d8a2502e559b80ec28b3ddb4e2c481132e12697'
PARTS = {
    'CANN39.zip.part01': 'f9d159c81c9272991378a53fe014f61e24292bc2b37dc34574f7428d5dba2dac',
    'CANN39.zip.part02': '0a8198ae774ccee24a7fccf3d867695289befdd33a94085837979a899729064f',
}
LAUNCH = '39_独立答题.cmd'
TARGETS = ('AutoCheck','LowMemory','FreeChat','Simple',LAUNCH)


def require(cond, message):
    if not cond:
        raise ValueError(message)


def sha(p):
    with p.open('rb') as src:
        return hashlib.file_digest(src,'sha256').hexdigest()


def verify_inputs(output=None):
    program = HERE/'Independent39.zip'
    require(sha(program)==PROGRAM, '独立答题程序包校验失败，请重新下载仓库。')
    full = hashlib.sha256()
    for name, expected in PARTS.items():
        one = hashlib.sha256()
        with (HERE/'parts'/name).open('rb') as src:
            while block:=src.read(1024*1024):
                one.update(block)
                full.update(block)
                if output is not None:
                    output.write(block)
        require(one.hexdigest()==expected, name+' 不完整，请在下载目录执行 git lfs pull。')
    require(full.hexdigest()==PICTURES, '配图包整体哈希不符。')
    if output is not None:
        output.seek(0)
    return program


def inspect_or_copy(root, stage):
    count=0
    with tempfile.TemporaryFile(dir=root) as media:
        program=verify_inputs(media)
        for file in (program, media):
            with zipfile.ZipFile(file) as z:
                for item in z.infolist():
                    name=item.filename
                    rel=Path(name)
                    require(rel.parts and rel.parts[0] in TARGETS and not rel.drive and '\\' not in name
                            and ':' not in name and '..' not in rel.parts and not item.is_dir(), '包内路径异常')
                    path=(root if stage is None else stage)/rel
                    require(path.resolve().is_relative_to(root),'文件路径越界')
                    with z.open(item) as src:
                        if stage is None:
                            require(path.is_file() and not path.is_symlink()
                                    and sha(path)==hashlib.file_digest(src,'sha256').hexdigest(),
                                    '文件缺失或与包内版本不同，未覆盖 '+str(rel))
                        else:
                            path.parent.mkdir(parents=True,exist_ok=True)
                            with path.open('xb') as dst:
                                shutil.copyfileobj(src,dst)
                    count+=1
    require(count==1114, '组件文件数量不符')
    return count


def run(*argv,root):
    subprocess.run([sys.executable,'-IB','-X','utf8',*map(str,argv)],cwd=root,check=True)


def install(root,check=False):
    require(sys.platform=='win32' and sys.version_info>=(3,12) and sys.maxsize>2**32, '需 Windows x64 和 64 位 Python 3.12 以上。')
    root=root.absolute()
    require(root.is_dir() and root==root.resolve() and not root.is_junction(), '请选择实际安装目录。')
    require(sha(root/'files.sha256.json')=='ea0b56473129a9e7dec2b4a2effdcf0c7648cb0c90ac5d93525c25b5e64faf02','基础课程版本不一致。')
    paths=[root/n for n in TARGETS]
    for p in paths:
        require(not p.is_symlink() and not p.is_junction(), '发现重定向目录 '+str(p))
    existing=[os.path.lexists(p) for p in paths]
    require(all(existing) or (not check and not any(existing)), '缺少完整的 39 组件或存在同名文件。请保留旧目录并另选新目录。')
    if not all(existing):
        verify_inputs()
    run('tools/selfcheck.py','--files',root=root)
    run(HERE/'install_ocr.py','--root',root,*(['--check'] if check else []),root=root)
    if not all(existing):
        with tempfile.TemporaryDirectory(dir=root,prefix='.independent-') as temp:
            stage=Path(temp)
            inspect_or_copy(root,stage)
            moved=[]
            try:
                for target in paths:
                    (stage/target.name).rename(target)
                    moved.append(target)
                inspect_or_copy(root,None)
            except BaseException:
                for target in reversed(moved):
                    target.rename(stage/target.name)
                raise
    else:
        inspect_or_copy(root,None)
    print('独立答题 39 校验完成。保留原有入口。联网核验模型后再启动 '+LAUNCH+'。')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,required=True)
    ap.add_argument('--check',action='store_true')
    args=ap.parse_args()
    try:
        install(args.root,args.check)
    except (OSError,ValueError,subprocess.CalledProcessError,zipfile.BadZipFile) as ex:
        sys.exit('安装或检查未完成  '+str(ex))
