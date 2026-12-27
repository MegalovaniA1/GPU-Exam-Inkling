"""Verify the original course archive, unpack in a new folder and run the supplied file check."""
import argparse
import tempfile
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ARCHIVE = "GPUExam-20261227.zip"
SHA256 = "411d00eef6a48c5a98faf385d57260d2154b83b1b1d7d8e072d265f4b6c83195"
SIZE = 1_732_880_207
ROOT = Path(__file__).resolve().parent


def verify(path):
    if not path.is_file() or path.stat().st_size != SIZE:
        raise ValueError(f"需要完整的 {ARCHIVE}（{SIZE:,} 字节）。若只有几百字节，请在仓库执行 git lfs pull。")
    with path.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if actual != SHA256:
        raise ValueError(f"ZIP 校验不符，停止解压。实测 SHA-256 为 {actual}")
    print(f"ZIP 大小与 SHA-256 匹配  {actual}", flush=True)


def combine(target):
    rows = (ROOT / "PARTS.sha256").read_text(encoding="ascii").splitlines()
    if len(rows) != 13:
        raise ValueError("分片清单不完整，请重新核对仓库。")
    entries = []
    for i, row in enumerate(rows, start=1):
        digest, name = row.split()
        if name != f"parts/{ARCHIVE}.part{i:02}":
            raise ValueError("分片顺序或路径异常。")
        item = ROOT / name
        if not item.is_file() or item.stat().st_size < 1024:
            raise ValueError(f"缺失分片或只有 LFS 指针  {name}。请在仓库重新执行 git lfs pull。")
        entries.append((item, digest))
    full = hashlib.sha256()
    total = 0
    for part, expected in entries:
        current = hashlib.sha256()
        with part.open("rb") as src:
            while chunk := src.read(1024 * 1024):
                current.update(chunk)
                full.update(chunk)
                total += len(chunk)
                if target is not None:
                    target.write(chunk)
        if current.hexdigest() != expected:
            raise ValueError(f"{part.name} 校验不符，请从仓库重新获取该分片。")
    if total != SIZE or full.hexdigest() != SHA256:
        raise ValueError("完整 ZIP 校验不符，已停止。")
    print(f"13 个分片及原始 ZIP 校验通过  {total:,} 字节  {SHA256}", flush=True)


@contextmanager
def package(path, dest):
    if path is not None:
        verify(path)
        yield path
    elif dest is None:
        combine(None)
        yield None
    else:
        # TemporaryFile goes next to the new installation and closes on every exit.
        with tempfile.TemporaryFile(dir=dest.parent) as temp:
            combine(temp)
            temp.seek(0)
            yield temp


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archive", type=Path, help="已有完整 ZIP 时指定其路径，默认使用仓库中的 13 个分片")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="只检查 ZIP")
    mode.add_argument("--dest", type=Path, help="新建的程序目录，例如 D:\\GPUExam")
    args = ap.parse_args()
    if sys.version_info < (3, 12) or sys.maxsize <= 2**32:
        raise ValueError("请使用 64 位 Python 3.12 或 3.13。")
    if args.dest:
        if sys.platform != "win32":
            raise ValueError("运行环境需要 Windows x64。")
        import tkinter
        dst = args.dest.absolute()
        if os.path.lexists(dst) or dst.is_junction():
            raise ValueError(f"{dst} 已存在，不覆盖。若已安装，请进入原目录运行 tools/selfcheck.py --files。")
        if not dst.parent.is_dir():
            raise ValueError(f"请先确认父目录 {dst.parent} 存在。")
    if args.check:
        with package(args.archive, None):
            return 0
    with package(args.archive, dst) as source_zip, zipfile.ZipFile(source_zip) as archive:
        entries = archive.infolist()
        if shutil.disk_usage(dst.parent).free < sum(i.file_size for i in entries):
            raise ValueError("磁盘空间不足，安装、下载模型前建议另留 20 GiB。")
        # The verified ZIP already has a GPUExam/ root. Only populate the new target.
        dst.mkdir()
        for entry in entries:
            if not entry.filename.startswith("GPUExam/") or "\\" in entry.filename or ":" in entry.filename:
                raise ValueError("压缩包目录异常。")
            rel = entry.filename.removeprefix("GPUExam/")
            path = dst / rel
            if not path.resolve().is_relative_to(dst.resolve()):
                raise ValueError("文件路径越界。")
            if entry.is_dir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as source, path.open("xb") as target:
                shutil.copyfileobj(source, target, 1024 * 1024)
    rc = subprocess.run([sys.executable, "-IB", "-X", "utf8", "tools/selfcheck.py", "--files"], cwd=dst).returncode
    if rc:
        raise ValueError(f"解压后自检失败。请核对 {dst}，不要在不完整的目录内继续。")
    # Keep every byte of the original package intact. The extra UI has a separate manifest.
    if not (ROOT/'install_ocr.py').is_file() or not (ROOT/'CUDA-OCR/checksums.json').is_file():
        raise ValueError("原课程文件已解压。仓库缺少 CUDA-OCR，请更新仓库并单独运行 install_ocr.py --root 指向此安装位置，无需重复解压。")
    if subprocess.run([sys.executable, "-IB", "-X", "utf8", str(ROOT/'install_ocr.py'), "--root", str(dst)]).returncode:
        raise ValueError("原课程文件已解压，截图增强安装尚未完成。请核对报错后单独运行 install_ocr.py，无需重复解压。")
    print(f"完成。下一步请进入 {dst}，在联网状态下运行 01_联网准备模型.cmd。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ImportError, ValueError, zipfile.BadZipFile) as err:
        print(f"准备失败  {err}", file=sys.stderr)
        sys.exit(1)
