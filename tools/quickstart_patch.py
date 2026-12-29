"""Offline launcher-only patch for the three published 2026-12-29 builds."""
import argparse
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BACKUP = 'install.py.before-quickstart-20261230'
OLD_RUNTIME = 'd86d1872a4e9fd6e0bf2c8e0ab5d30e98daea987d6911570f53158447c6417ab'
NEW_RUNTIME = 'f87fad2f6a1fc78f7014cb12190d0fbd2dd0cb2ed3a582a5819f1529c1a42a12'
# Version, original and patched installer SHA-256 (LF), compatible runtime.
VERSIONS = [
    ('v2026.12.29', '167ec7fd31586bcfa3319e4394e0d95060db227f6038ded14df67d49e12a5b86',
     '077bc111b83a186e08e3d30d86263106a9b36e20fd5fd615a819a613a6e378cc', OLD_RUNTIME),
    ('v2026.12.29.1', '8d632fff8173d36879a286b4a01787dd6a64b844cfd985828cb25e6cf2f2d843',
     '2194bcb2ad6ad76a028a027bc9864019aa553a580985aad1450de6448cd40df4', OLD_RUNTIME),
    ('v2026.12.29.2', 'd7adc0b742005ae934582cfb20afcc684986469aaf3ac91454e70415424ca02a',
     '01992e156d08686aedc9eb6b2269be1d51332c1f81902dc33f3a1cf4fa301c01', NEW_RUNTIME),
]
LAUNCHERS = {
    '一键启动-Windows.cmd': '52d58db62f794f71618647b4213890590339ae097b5910d4e103d35a8efff52d',
    '一键启动-Mac.command': '63c8301eee9c83cb6cbc90e51aceb09d656c030a6bbf891e50513009b739e055',
}
BASE = {
    'install.cmd': '06100726557867496a83900d813c3459adf0c8a5de742ad6893dbf092a20297a',
    'install.ps1': 'c9b8e33a78296ba163e847963f1be239fe96f0a8b2298882f930210f3d14e146',
    'install.command': '9dd5266a3efaa2fadb77125f9133cd56fe72357ab85abfde221954021d147454',
}


def read(path, expected=None):
    if path.is_symlink() or path.resolve() != path or not path.is_file() or path.stat().st_size > 256*1024:
        raise ValueError(f'缺少普通文件或路径异常：{path}')
    data = path.read_bytes()
    digest = hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest()
    if expected and digest != expected:
        raise ValueError(f'文件被改动或版本不符，保留原文件：{path}')
    return data, digest


@contextmanager
def idle(root):
    # Cooperate with the same installation lock used by install.py.
    lock = root / '.portable' / 'install.lock'
    if not lock.exists():
        yield
        return
    if lock.resolve() != lock or not lock.is_file():
        raise ValueError('安装锁路径异常。')
    with lock.open('r+b') as f:
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError('请先在原终端退出答题服务或等待安装完成。') from exc
        yield


def write(path, data, *, replace=False, mode=0o644):
    if replace:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            stage = Path(f.name)
            f.write(data)
        try:
            stage.chmod(mode)
            os.replace(stage, path)
        finally:
            stage.unlink(missing_ok=True)
    else:
        with path.open('xb') as f:
            f.write(data)
        path.chmod(mode)


def run(root, action):
    entry, backup = root / 'install.py', root / BACKUP
    original, digest = read(entry)
    version = next((v for v in VERSIONS if digest in v[1:3]), None)
    if not version:
        raise ValueError('无法匹配已发布的 install.py。请核对所选目录，不要强行覆盖。')
    label, before, after, adapter = version
    for name, expected in BASE.items():
        read(root/name, expected)
    read(root/'portable/runtime_adapter.py', adapter)
    if label != 'v2026.12.29' and not (root/'portable/paper_web.py').is_file():
        raise ValueError('原目录缺少整卷组件，请检查是否完整解压。')
    exists = os.path.lexists(backup)
    saved = read(backup, before)[0] if exists else None
    if digest == before and exists and saved != original:
        raise ValueError('备份与原文件不同，不覆盖已有备份。')
    present = [k for k in LAUNCHERS if os.path.lexists(root/k)]
    for name in present:
        read(root/name, LAUNCHERS[name])
    if digest == before and present and not exists:
        raise ValueError('发现已有同名启动脚本，请先核对其来源。')
    print(f'目标 {root}，基础版本 {label}，原启动器备份 {"有" if exists else "无"}。')
    if action == 'rollback':
        if not exists:
            raise ValueError('没有本补丁的备份，未进行回滚。')
        if digest == after:
            write(entry, saved, replace=True, mode=entry.stat().st_mode & 0o777)
        for name in present:
            read(root/name, LAUNCHERS[name])
            (root/name).unlink()
        if read(entry, before)[0] != saved:
            raise ValueError('请核对原启动器，备份已保留。')
        print('ROLLED_BACK  已恢复原入口，备份已保留。')
        return
    ready = digest == after and len(present) == len(LAUNCHERS)
    if action == 'check':
        print('ALREADY_INSTALLED  已集成一键启动。' if ready else 'COMPATIBLE  可安装一键启动补丁。')
        return
    payload = HERE/'payload'
    updated = read(payload/(label+'.py'), after)[0]
    compile(updated, 'install.py', 'exec')
    files = {n: read(payload/n, h)[0] for n, h in LAUNCHERS.items()}
    if digest == before and not exists:
        write(backup, original, mode=entry.stat().st_mode & 0o777)
        read(backup, before)
    for name, data in files.items():
        if name not in present:
            write(root/name, data, mode=0o755 if name.endswith('.command') else 0o644)
    if digest == before:
        read(entry, before)
        write(entry, updated, replace=True, mode=entry.stat().st_mode & 0o777)
    if os.name != 'nt':
        mac = root/'一键启动-Mac.command'
        mac.chmod((mac.stat().st_mode & 0o777) | 0o100)
    read(entry, after)
    for name, expected in LAUNCHERS.items():
        read(root/name, expected)
    print('ALREADY_INSTALLED' if ready else 'INSTALLED', ' 启动文件已核对。尚未启动模型。')


def main():
    parser = argparse.ArgumentParser(description='GPU 考试助手一键启动补丁。请指定含 install.py 的旧版目录。')
    parser.add_argument('target', type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    for action in ('check', 'install', 'rollback'):
        group.add_argument('--'+action, dest='action', action='store_const', const=action)
    args = parser.parse_args()
    root = args.target.expanduser().resolve(strict=True)
    with idle(root):
        run(root, args.action)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, SyntaxError) as exc:
        sys.exit('未完成。'+str(exc))
