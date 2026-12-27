"""Install the local CUDA screenshot extension beside the untouched course files."""
from pathlib import Path
import sys
import argparse
import hashlib
import json
import os
import subprocess
import tempfile

SRC = Path(__file__).resolve().parent / 'CUDA-OCR'
BASE = 'e1f90bcefa109d6e3e7bbb41c7f7584170d1759f3da1b24aabc1d93048d38bc6'
BUNDLE = '726add29c1bface02bd541ef51275997d60069fb405814ad4918226d3a145af3'


def sha(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()


def check_path(root, item):
    if not item.resolve().is_relative_to(root):
        raise ValueError(f'路径不属于安装目录  {item}')
    for parent in [item, *item.parents]:
        if parent == root:
            break
        if parent.is_symlink() or parent.is_junction():
            raise ValueError(f'发现重定向路径  {parent}')


def install(root, check=False):
    root = root.resolve()
    if sys.platform != 'win32' or sys.version_info < (3,12):
        raise ValueError('请使用 Windows x64 和 Python 3.12 或 3.13。')
    if not (root/'run.cmd').is_file() or not (root/'files.sha256.json').is_file():
        raise ValueError('请选择含 run.cmd、bench、tools 的解压后程序目录。')
    if sha(root/'files.sha256.json') != BASE:
        raise ValueError('基础包与本仓库版本不符，不覆盖文件。请核对 2026-12-27 原始课程包。')
    originals = json.loads((root/'files.sha256.json').read_bytes())
    for path in ['run.cmd','study.html','course_app.py','scan_local.py','ocr_windows.ps1',
                 *['exam8/cudaStudy/ink_main/'+x for x in ['ink_app.py','ink_ui.py','ink_ui.js']]]:
        if sha(root/path) != originals[path]:
            raise ValueError(f'原文件有改动，停止安装  {path}')
    manifest = SRC/'checksums.json'
    if not manifest.is_file() or sha(manifest) != BUNDLE:
        raise ValueError('仓库中的 CUDA-OCR 目录不完整或版本不匹配。请重新获取工具目录。')
    hashes = json.loads(manifest.read_bytes())
    hashes['checksums.json'] = BUNDLE
    entries = []
    for rel, expected in hashes.items():
        source = SRC/rel
        if sha(source)!=expected:
            raise ValueError(f'下载的 OCR 组件校验不通过  {rel}')
        destinations = [root/'CUDA-OCR'/rel]
        if rel.endswith('.cmd'):
            destinations.append(root/rel)
        for dst in destinations:
            check_path(root,dst)
            if os.path.lexists(dst):
                if not dst.is_file() or sha(dst)!=expected:
                    raise ValueError(f'同名文件内容不同，保留现场，未覆盖  {dst}')
            elif check:
                raise ValueError(f'尚未安装  {dst}')
            else:
                entries.append((source,dst,expected))
    for source,dst,expected in sorted(entries,key=lambda e:e[1].parent==root):
        dst.parent.mkdir(parents=True,exist_ok=True)
        check_path(root,dst)
        with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as tmp:
            tmp.write(source.read_bytes())
            part=Path(tmp.name)
        try:
            if sha(part)!=expected:
                raise ValueError(f'复制校验不通过  {dst}')
            # On Windows, rename cannot replace a file created by another installer.
            part.rename(dst)
        finally:
            if part.exists():
                part.unlink()
    cmd = [sys.executable,'-IB','-X','utf8','CUDA-OCR/ocr_app.py','--files']
    if subprocess.run(cmd,cwd=root).returncode:
        raise ValueError('OCR 页面加载校验未通过，请保留原始目录，原 21 入口仍可用。')
    print(f'OCR 核验完成，本次补充 {len(entries)} 个文件。请在 {root} 打开 25，点“图片识题 → 离线自测”。')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True,help='含 run.cmd 的程序目录')
    parser.add_argument('--check',action='store_true',help='只核对安装，无复制操作')
    args=parser.parse_args()
    try:
        install(args.root, args.check)
    except (OSError, ValueError, KeyError) as err:
        print('未完成  '+str(err),file=sys.stderr)
        sys.exit(1)
