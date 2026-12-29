"""Local x86_64 macOS CPU build for the same llama.cpp revision as the GPU engines."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile

BUILD = 13681
COMMIT = '1d113fe07aaf9ab8cd2348b386df10c6df711374'
SOURCE_SHA = 'eb50c0a9eb424c87c7b091691f1b8afd17bad00ffbd437df04638d5fd6591fa0'
CMAKE_SHA = 'be9f3faeeaf7921cc2d77cea711dd5e6f72c63af2810cacd9205b3ce8d1593c9'
CMAKE_ARCHIVE = 'cmake-3.31.10-macos-universal'
SOURCE_URL = f'https://codeload.github.com/ggml-org/llama.cpp/tar.gz/{COMMIT}'
CMAKE_URL = f'https://github.com/Kitware/CMake/releases/download/v3.31.10/{CMAKE_ARCHIVE}.tar.gz'
IDENTITY = {'build': BUILD, 'commit': COMMIT, 'arch': 'x86_64', 'backend': 'cpu',
            'source_sha256': SOURCE_SHA, 'cmake_sha256': CMAKE_SHA}
# Force the release ID. A source archive extracted inside another Git checkout
# must not inherit that checkout's unrelated build number.
OPTIONS = (
    '-DCMAKE_BUILD_TYPE=Release', '-DBUILD_SHARED_LIBS=OFF',
    f'-DLLAMA_BUILD_NUMBER={BUILD}', f'-DLLAMA_BUILD_COMMIT={COMMIT[:9]}',
    '-DLLAMA_BUILD_TOOLS=ON', '-DLLAMA_BUILD_SERVER=ON', '-DLLAMA_BUILD_APP=OFF',
    '-DLLAMA_BUILD_TESTS=OFF', '-DLLAMA_BUILD_EXAMPLES=OFF',
    '-DLLAMA_BUILD_UI=OFF', '-DLLAMA_USE_PREBUILT_UI=OFF', '-DLLAMA_OPENSSL=OFF',
    '-DGGML_METAL=OFF', '-DGGML_CUDA=OFF', '-DGGML_OPENMP=OFF',
    '-DGGML_NATIVE=ON', '-DGGML_CCACHE=OFF', '-DFETCHCONTENT_FULLY_DISCONNECTED=ON',
)


def _sha(path: Path) -> str:
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def _targets(root: Path) -> tuple[Path, Path]:
    dest = root / 'portable-bin'
    if dest.is_symlink() or dest.resolve().parent != root.resolve():
        raise RuntimeError('拒绝使用重定向的 portable-bin 目录。')
    return dest / 'llama-server', dest / 'intel-llama.json'


def verify(root: Path) -> Path:
    """Check the local build receipt on reuse, without network or developer tools."""
    exe, receipt = _targets(root)
    if any(p.is_symlink() or not p.is_file() for p in (exe, receipt)):
        raise RuntimeError('Intel Mac CPU 引擎或本机编译记录缺失。')
    if (json.loads(receipt.read_bytes()) != {**IDENTITY, 'sha256': _sha(exe)}
            or not os.access(exe, os.X_OK)):
        raise RuntimeError('Intel Mac 引擎版本、文件校验或执行权限不符，已保留原文件。')
    return exe


def _fetch(url: str, target: Path, size: int, digest: str) -> None:
    print(f'下载并验证 {target.name}…', flush=True)
    subprocess.run(['/usr/bin/curl', '-q', '--fail', '--silent', '--show-error', '--location',
                    '--proto', '=https', '--proto-redir', '=https', '--retry', '3',
                    '--connect-timeout', '25', '--max-time', '720', '--max-filesize', str(size),
                    '--output', str(target), url], check=True)
    if target.stat().st_size != size or _sha(target) != digest:
        raise RuntimeError(f'{target.name} 长度或 SHA-256 校验失败，已停止构建。')


def _unpack(archive: Path, stage: Path, *, cmake: bool = False) -> Path:
    base = CMAKE_ARCHIVE + '/CMake.app/Contents' if cmake else 'llama.cpp-' + COMMIT
    with tarfile.open(archive, 'r:gz') as source:
        selected = []
        for member in source:
            if cmake and not (member.name == base + '/bin/cmake' or
                              member.name.startswith(base + '/share/')):
                # The GUI, Qt and framework links aren't needed for the CLI.
                continue
            if (not (member.name == base or member.name.startswith(base + '/'))
                    or '..' in Path(member.name).parts or '\\' in member.name
                    or not (member.isdir() or member.isfile())):
                raise RuntimeError(f'{archive.name} 含非预期路径或文件类型。')
            selected.append(member)
        source.extractall(stage, members=selected, filter='data')
    result = stage / base
    if not (result / ('bin/cmake' if cmake else 'CMakeLists.txt')).is_file():
        raise RuntimeError(f'{archive.name} 缺少构建入口。')
    return result / 'bin/cmake' if cmake else result


def _tools(env: dict) -> list[str]:
    def query(*args):
        return subprocess.check_output(['/usr/bin/xcrun', '--no-cache', *args], env=env,
                                       text=True, stderr=subprocess.PIPE, timeout=30).strip()
    try:
        subprocess.run(['/usr/bin/xcode-select', '-p'], env=env, capture_output=True,
                       timeout=15, check=True)
        return ['-DCMAKE_C_COMPILER=' + query('--find', 'clang'),
                '-DCMAKE_CXX_COMPILER=' + query('--find', 'clang++'),
                '-DCMAKE_MAKE_PROGRAM=' + query('--find', 'make'),
                '-DCMAKE_OSX_SYSROOT=' + query('--sdk', 'macosx', '--show-sdk-path')]
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError('Intel Mac 首次构建需要 Apple 命令行工具。请执行 xcode-select --install，'
                           '完成系统安装并确认许可后重新运行。') from exc


def _build(stage: Path) -> Path:
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(stage), TMPDIR=str(stage),
               LC_ALL='C', GIT_CEILING_DIRECTORIES=str(stage), CLANG_MODULE_CACHE_PATH=str(stage/'modules'))
    tool_flags = _tools(env)
    if shutil.disk_usage(stage).free < 2 * 1024**3:
        raise RuntimeError('Intel Mac 首次编译需要至少 2 GiB 临时空间。')
    tree = stage / 'llama-source.tar.gz'
    kit = stage / 'cmake-universal.tar.gz'
    _fetch(SOURCE_URL, tree, 41824577, SOURCE_SHA)
    _fetch(CMAKE_URL, kit, 79508153, CMAKE_SHA)
    source = _unpack(tree, stage)
    cmake = _unpack(kit, stage, cmake=True)
    build = stage / 'build'
    print('正在为本机 Intel CPU 编译 llama-server，首次准备可能需要几分钟。', flush=True)
    subprocess.run([cmake, '-S', source, '-B', build, '-G', 'Unix Makefiles',
                    '-DCMAKE_OSX_ARCHITECTURES=x86_64', *tool_flags, *OPTIONS],
                   cwd=stage, env=env, check=True)
    subprocess.run([cmake, '--build', build, '--target', 'llama-server', '--parallel',
                    str(min(4, os.cpu_count() or 2))], cwd=stage, env=env, check=True)
    exe = build / 'bin/llama-server'
    info = subprocess.check_output([exe, '--version'], env=env, stderr=subprocess.STDOUT,
                                   cwd=stage, timeout=60, text=True)
    if f'build {BUILD}' not in info or COMMIT[:9] not in info:
        raise RuntimeError('本机编译的 llama-server 版本不符。')
    return exe


def ensure(root: Path, *, offline: bool = False) -> None:
    """Install without touching system packages or replacing an existing executable."""
    if sys.platform != 'darwin' or platform.machine() != 'x86_64':
        raise RuntimeError('此 CPU 构建入口仅适用于 Intel Mac。')
    root = root.resolve(strict=True)
    exe, receipt = _targets(root)
    if os.path.lexists(exe) or os.path.lexists(receipt):
        verify(root)
        return
    if offline:
        raise RuntimeError('尚未准备 Intel Mac CPU 引擎，请先联网运行安装程序。')
    exe.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.intel-build-', dir=root) as temp:
        stage = Path(temp)
        built = _build(stage)
        meta = stage / receipt.name
        meta.write_text(json.dumps({**IDENTITY, 'sha256': _sha(built)}), encoding='utf8')
        # Publish only verified outputs, never overwriting earlier work.
        os.link(built, exe)
        try:
            os.link(meta, receipt)
        except BaseException:
            if exe.samefile(built):
                exe.unlink()
            raise
    verify(root)
