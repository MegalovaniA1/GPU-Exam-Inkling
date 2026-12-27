"""Install the verified offline OCR module or upgrade the unmodified previous edition."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

SRC = Path(__file__).resolve().parent / 'CUDA-OCR'
BASE = 'e1f90bcefa109d6e3e7bbb41c7f7584170d1759f3da1b24aabc1d93048d38bc6'
PREVIOUS = '726add29c1bface02bd541ef51275997d60069fb405814ad4918226d3a145af3'
BUNDLE = '9c1e7b4327515ee8919cad7f07b8883a5fda437c9fc25ebd8293d339c408494f'


def sha(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()


def safe(root, item):
    if not item.is_relative_to(root) or not item.resolve().is_relative_to(root):
        raise ValueError(f'路径越界，停止操作  {item}')
    for part in (item, *item.parents):
        if part.is_symlink() or part.is_junction():
            raise ValueError(f'发现重定向路径  {part}')
        if part == root:
            break
    return item


def verify_file(path, expected):
    if not path.is_file() or sha(path) != expected:
        raise ValueError(f'文件缺失或内容不同，未覆盖  {path}')


def verify_bundle(folder, expected):
    manifest = safe(folder, folder/'checksums.json')
    verify_file(manifest, expected)
    files = json.loads(manifest.read_bytes())
    files['checksums.json'] = expected
    allowed = set()
    for rel, digest in files.items():
        item = safe(folder, folder/rel)
        verify_file(item, digest)
        allowed.add(item)
        allowed.update(item.parents)
    # No extra user files, links or unknown directories may be moved during upgrade.
    for item in folder.rglob('*'):
        if item not in allowed:
            raise ValueError(f'组件目录存在清单外的内容，保留现场  {item}')
    return files


def launchers(files):
    return {r: v for r, v in files.items() if r.endswith('.cmd')}


def check_page(root, folder):
    cmd = [sys.executable, '-IB', '-X', 'utf8', str(folder/'ocr_app.py'), '--files']
    if subprocess.run(cmd, cwd=root).returncode:
        raise ValueError('页面校验未通过，保留原安装。可继续使用 21 入口。')


def install(root, check=False):
    if sys.platform != 'win32' or sys.version_info < (3, 12):
        raise ValueError('请使用 Windows x64 和 Python 3.12 或 3.13。')
    root = Path(os.path.abspath(root))
    if root.resolve() != root:
        raise ValueError('请直接提供实际安装路径，不要使用重定向目录。')
    index = safe(root, root/'files.sha256.json')
    verify_file(index, BASE)
    originals = json.loads(index.read_bytes())
    for rel in ['run.cmd', 'study.html', 'course_app.py', 'scan_local.py', 'ocr_windows.ps1',
                *['exam8/cudaStudy/ink_main/'+x for x in ['ink_app.py','ink_ui.py','ink_ui.js']]]:
        verify_file(safe(root, root/rel), originals[rel])

    new = verify_bundle(SRC, BUNDLE)
    live = safe(root, root/'CUDA-OCR')
    backup = root/('CUDA-OCR.previous-' + PREVIOUS[:8])
    active = None
    if live.exists():
        manifest = safe(root, live/'checksums.json')
        active = sha(manifest) if manifest.is_file() else None
        if active not in (BUNDLE, PREVIOUS):
            raise ValueError(f'无法确认已安装版本，请保留原目录  {live}')
        installed = verify_bundle(live, active)
        if active == PREVIOUS:
            if check:
                raise ValueError('当前为上一版。请先关闭答题服务，去掉 --check 再安装。')
            if os.path.lexists(backup):
                raise ValueError(f'已有同名备份，未覆盖  {backup}')
            if launchers(installed) != launchers(new):
                raise ValueError('新旧启动器不一致，请核对版本。')
    elif check:
        raise ValueError(f'尚未安装  {live}')

    missing = []
    for rel, digest in launchers(new).items():
        dst = safe(root, root/rel)
        if os.path.lexists(dst) or check or active == PREVIOUS:
            verify_file(dst, digest)
        else:
            missing.append(dst)

    if active == BUNDLE:
        check_page(root, live)
    else:
        # Stage on the same volume, with the same parent as the final module.
        with tempfile.TemporaryDirectory(dir=root, prefix='.ocr-') as name:
            stage = safe(root, Path(name))
            for rel in new:
                path = stage/rel
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('xb') as out:
                    out.write((SRC/rel).read_bytes())
            verify_bundle(stage, BUNDLE)
            check_page(root, stage)
            verify_bundle(stage, BUNDLE)
            if active == PREVIOUS:
                verify_bundle(live, PREVIOUS)
                live.rename(backup)
            try:
                # Windows rename never overwrites a concurrently created destination.
                stage.rename(live)
            except OSError:
                if active == PREVIOUS and not os.path.lexists(live):
                    backup.rename(live)
                raise
            if active == PREVIOUS:
                print(f'上一版完整保留在 {backup}，启动器未改。')
    for dst in missing:
        with tempfile.TemporaryDirectory(dir=root, prefix='.ocr-launch-') as name:
            path = Path(name)/dst.name
            path.write_bytes((live/dst.name).read_bytes())
            verify_file(path, new[dst.name])
            path.rename(dst)
    print(f'OCR 核验完成。请在 {root} 打开 25，点“图片识题 → 离线自测”。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True, help='含 run.cmd 的程序目录')
    parser.add_argument('--check', action='store_true', help='只核对当前版本，不复制或升级')
    args = parser.parse_args()
    try:
        install(args.root, args.check)
    except (OSError, ValueError, RuntimeError, KeyError) as err:
        print('未完成  '+str(err), file=sys.stderr)
        sys.exit(1)
