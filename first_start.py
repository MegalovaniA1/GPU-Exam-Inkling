"""Run the existing Windows installation steps in order, with explicit model download."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent


def step(label, script, *args, cwd=HERE):
    print('\n' + label, flush=True)
    subprocess.run([sys.executable, '-IB', '-X', 'utf8', str(script), *map(str, args)],
                   cwd=cwd, check=True)


def fetch_range(root, start, end):
    # Keep the original HTTPS and range checks. Limit wall time as well as idle
    # time: a very slow response can otherwise keep a single request open.
    code = ("import sys; sys.path.insert(0, 'setup'); import models; "
            "sys.stdout.buffer.write(models.get(models.MAIN, int(sys.argv[1]), "
            "int(sys.argv[2]), attempts=1))")
    for attempt in range(5):
        try:
            proc = subprocess.run([sys.executable, '-IB', '-X', 'utf8', '-c', code,
                                   str(start), str(end)], cwd=root, timeout=40,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if proc.returncode or len(proc.stdout) != end - start + 1:
                raise OSError('下载源未返回完整的指定区间')
            return proc.stdout
        except (OSError, subprocess.TimeoutExpired) as exc:
            if attempt == 4:
                raise OSError(f'区间 {start}–{end} 重试后仍未完成，请保留分片再续传。') from exc
            print(f'区间 {start}–{end} 等待重试 {attempt+1}/4', flush=True)
            time.sleep(2**attempt)


def small_parts(root):
    # Only append consecutive ranges to the original .part. The stock downloader
    # alone verifies the full SHA-256 and renames it to the final model name.
    sys.path.insert(0, str(root/'setup'))
    try:
        import models
    finally:
        sys.path.pop(0)
    spec = models.MAIN
    if (root/spec.path).exists():
        return
    _, part = models.write_target(root, spec)
    part.parent.mkdir(parents=True, exist_ok=True)
    start = part.stat().st_size if part.exists() else 0
    if start > spec.size or shutil.disk_usage(root).free < spec.size - start:
        raise OSError('请检查主模型分片长度和剩余空间。')
    print(f'主模型小分片续传，起点 {start:,} / {spec.size:,} 字节', flush=True)
    block = 8 * 1024**2
    segments = iter(range(start, spec.size, block))
    pending = deque()
    with part.open('ab' if part.exists() else 'xb') as out, ThreadPoolExecutor(4) as pool:
        while True:
            while len(pending) < 4:
                pos = next(segments, None)
                if pos is None:
                    break
                end = min(pos + block, spec.size) - 1
                pending.append((pos, pool.submit(fetch_range, root, pos, end)))
            if not pending:
                break
            pos, job = pending.popleft()
            data = job.result()
            if out.tell() != pos or os.fstat(out.fileno()).st_size != pos:
                raise OSError('分片已变化，请勿同时启动多个下载器。')
            out.write(data)
            out.flush()
            done = out.tell()
            if done == spec.size or done // (16*block) != pos // (16*block):
                print(f'  {done/spec.size:6.1%}  {done:,} / {spec.size:,}', flush=True)
        os.fsync(out.fileno())


def ocr_languages(root):
    exe = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        response = subprocess.run(
            [str(exe), '-NoLogo', '-NoProfile', '-NonInteractive', '-File',
             str(root/'ocr_windows.ps1'), '-Mode', 'status'], cwd=root, check=True,
            stdin=subprocess.DEVNULL, capture_output=True, timeout=35)
        info = json.loads(response.stdout)
        languages = info.get('languages', [])
        print('Windows OCR 语言', ', '.join(languages) or '无')
        if info.get('ok') and any(x.lower().startswith('zh') for x in languages):
            return True
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        print('无法读取 Windows OCR 语言。', exc)
    print('中文 OCR 尚未确认。请在联网时检查系统的中文 OCR 语言功能和脚本权限。')
    return False


def main():
    ap = argparse.ArgumentParser(description='使用本包原有安装器准备独立答题版。不会修改系统设置或启动答题服务。')
    ap.add_argument('--root', required=True, type=Path, help='安装目录，例如 D:\\GPUExam')
    ap.add_argument('--download', action='store_true', help='允许从指定的模型仓库下载缺失文件，并续传已有分片')
    ap.add_argument('--small-parts', action='store_true', help='配合 --download 使用，主模型改为 4 路 8 MiB 分段续传')
    opts = ap.parse_args()
    if opts.small_parts and not opts.download:
        ap.error('--small-parts 需要同时指定 --download')
    if sys.platform != 'win32' or sys.version_info < (3, 12) or sys.maxsize <= 2**32:
        sys.exit('请使用 Windows 64 位 Python 3.12 或 3.13，含 Tcl/Tk。')
    import tkinter
    print('安装解释器', sys.executable, sys.version.split()[0], 'Tk', tkinter.TkVersion)
    root = opts.root.absolute()
    if root.resolve() != root or root.is_junction() or root == HERE or HERE.is_relative_to(root):
        sys.exit('请选择独立、本地、未重定向的安装目录，不能与下载目录相同。')
    if not root.parent.is_dir():
        sys.exit('请先准备好安装目录的父目录。')
    if os.path.lexists(root) and not (root/'run.cmd').is_file():
        sys.exit('目录已存在且没有 run.cmd。请保留原目录，另选一个不存在的目录。')
    print('安装分区剩余 %.2f GiB' % (shutil.disk_usage(root.parent).free / 2**30))
    with tempfile.TemporaryDirectory(dir=root.parent, prefix='.gpu-setup-') as temp:
        os.environ.update(TEMP=temp, TMP=temp, TMPDIR=temp, PYTHONDONTWRITEBYTECODE='1')
        step('检查 D/F 卷的题面、答案和评分器', 'ExamDF/retest.py', 'check')
        if not root.exists():
            step('解压基础包，安装 OCR', 'prepare.py', '--dest', root)
        step('安装独立答题组件', 'install_39.py', '--root', root)
        step('检查安装后的文件', 'install_39.py', '--root', root, '--check')
        languages_ok = ocr_languages(root)
        if opts.download:
            if opts.small_parts:
                step('准备向量模型', 'setup/models.py', 'download', '--only', 'embedding', cwd=root)
                small_parts(root)
            step('下载缺失的权重，已有文件先核验', 'setup/models.py', 'download', cwd=root)
        step('核验两种模型的完整文件', 'setup/models.py', 'verify', cwd=root)
    print('\n文件和权重准备完毕。还需按 README 第 4 节运行本机实测。')
    if not languages_ok:
        print('保留中文截图识别待核实项。键盘输入不依赖 Windows OCR。')
    with socket.socket() as sock:
        sock.settimeout(1)
        if sock.connect_ex(('127.0.0.1', 18766)) == 0:
            print('18766 已有服务。先保存需要的内容、退出旧窗口，避免打开另一份安装。')
    print('测试后使用', root/'39_独立答题.cmd')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ImportError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit('准备中止。保留当前文件，按上方报错排查后继续。\n' + str(exc))
