"""Pinned upstream binaries for the two supported operating systems."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

WIN='win-x64'
ARM='mac-arm64'
INTEL='mac-x64'
LLAMA='https://github.com/ggml-org/llama.cpp/releases/download/b13681/'
PACKS={
    WIN:(LLAMA+'llama-b13681-bin-win-cpu-x64.zip','786bab26212902096b83a302f2cc6b80e45ebde00129965084f0624902338d33'),
    ARM:(LLAMA+'llama-b13681-bin-macos-arm64.tar.gz','7394369cf68fb72757fe7308c6a0546b1f764e6f152010f68e0888e8ee02f1fd'),
    'ollama':('https://github.com/ollama/ollama/releases/download/v0.40.25/ollama-darwin.tgz',
              '156f23311c9c6fe4c103f9f8dcbb9333856993d670991ab77205cfe23eadd988')
}

def identify():
    machine=platform.machine().lower()
    if sys.maxsize<=2**32:
        raise RuntimeError('请使用原生 64 位 Python。')
    if sys.platform=='win32' and machine in ('amd64','x86_64'):
        return WIN
    if sys.platform=='darwin' and machine in ('arm64','x86_64'):
        if int(platform.mac_ver()[0].split('.')[0])<14:
            raise RuntimeError('此版本需要 macOS 14 或以上。')
        if machine=='x86_64':
            arm=subprocess.run(['/usr/sbin/sysctl','-in','hw.optional.arm64'],capture_output=True)
            if arm.stdout.strip()==b'1':
                raise RuntimeError('请用 bash ./install.command 启动原生 ARM64 解释器。')
        return ARM if machine=='arm64' else INTEL
    raise RuntimeError('仅支持 Windows x64 和 macOS（Apple 芯片或 Intel）。')

def digest(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def asset(key,cache,offline):
    url,sha=PACKS[key]
    target=cache/url.rsplit('/',1)[1]
    if not target.is_file():
        if offline:
            raise RuntimeError('离线缺少推理引擎缓存 '+str(target))
        cache.mkdir(exist_ok=True,parents=True)
        print('下载并核验',target.name,flush=True)
        curl=Path(os.environ['SystemRoot'])/'System32/curl.exe' if os.name=='nt' else Path('/usr/bin/curl')
        with tempfile.TemporaryDirectory(dir=cache) as d:
            tmp=Path(d)/'download'
            subprocess.run([str(curl),'-q','-fsSL','--proto','=https','--proto-redir','=https',
                            '--retry','3','--connect-timeout','25','--max-time','900','-o',str(tmp),url],check=True)
            if digest(tmp)!=sha:
                raise ValueError('引擎下载校验不符，请检查网络重试。')
            tmp.rename(target)
    if target.is_symlink() or digest(target)!=sha:
        raise ValueError('引擎缓存校验失败，请移开后重新安装 '+str(target))
    return target

def extract(key,package,dest,root):
    # Only SHA-pinned official archives are accepted. Preserve macOS dylib links.
    if digest(package)!=PACKS[key][1]:
        raise ValueError('引擎包校验失败。')
    if key==WIN:
        with zipfile.ZipFile(package) as z:
            for name in z.namelist():
                if name.endswith('.dll') or name=='llama-server.exe' or name.startswith('LICENSE'):
                    if Path(name).name!=name or ':' in name:
                        raise ValueError(name)
                    z.extract(name,dest)
        original=root/'exam8/cudaStudy/trio/engine'
        for p in original.glob('*140*.dll'):
            if not (dest/p.name).exists():
                shutil.copyfile(p,dest/p.name)
    else:
        with tarfile.open(package,'r:gz') as tar:
            tar.extractall(dest,filter='data')
        if key==ARM:
            folder=dest/'llama-b13681'
            for p in folder.iterdir():
                p.rename(dest/p.name)
            folder.rmdir()
    exe=dest/('llama-server.exe' if key==WIN else 'ollama' if key=='ollama' else 'llama-server')
    if not exe.is_file() or exe.is_symlink():
        raise ValueError('缺少引擎程序 '+str(exe))
    if key!=WIN:
        exe.chmod(0o755)
    return exe

def _files(path):
    result={}
    for p in path.rglob('*'):
        if p.is_symlink() and not p.resolve(strict=True).is_relative_to(path):
            raise ValueError('运行库存在外部链接。')
        if p.is_file():
            result[p.relative_to(path).as_posix()]=digest(p)
    return result

def _bundle(root,kind,cache,offline):
    dest=root/'portable-bin'
    if kind=='ollama':
        dest=dest/'ollama-dist'
    stamp=dest/('package-'+kind+'.json')
    if not dest.exists():
        path=asset(kind,cache,offline)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            staged=Path(tmp)/'files'
            staged.mkdir()
            extract(kind,path,staged,root)
            marker=dict(sha=PACKS[kind][1],files=_files(staged))
            (staged/stamp.name).write_text(json.dumps(marker),encoding='utf8')
            staged.rename(dest)
    if dest.is_symlink() or dest.is_junction() or not stamp.is_file():
        raise ValueError('请使用空白安装目录。引擎目录不匹配 '+str(dest))
    data=json.loads(stamp.read_bytes())
    if data['sha']!=PACKS[kind][1] or not data['files']:
        raise ValueError('引擎版本与安装清单不符。')
    for name,h in data['files'].items():
        p=dest/name
        if not p.resolve().is_relative_to(dest) or not p.is_file() or digest(p)!=h:
            raise ValueError('推理组件损坏 '+str(p))

def ensure(root,system,cache,offline):
    if system==INTEL:
        import intel_engine
        intel_engine.ensure(root,offline=offline)
    else:
        _bundle(root,system,cache,offline)
    if system!=WIN:
        _bundle(root,'ollama',cache,offline)

def run_binary(path,*args):
    env={k:v for k,v in os.environ.items() if not k.startswith(('LLAMA_ARG_','OLLAMA_'))}
    state=Path(os.environ['TMPDIR'])
    env.update(HOME=str(state),USERPROFILE=str(state),LLAMA_CACHE=str(state/'llama'),
               OLLAMA_NO_CLOUD='1',OLLAMA_HOST='127.0.0.1:1')
    return subprocess.check_output([str(path),*args],timeout=45,env=env,
                                   stderr=subprocess.STDOUT,text=True,errors='replace')

def device(output,kind):
    if kind==WIN and re.search(r'(?mi)^\s*CUDA0\s*:',output):
        return 'cuda'
    if kind==ARM and re.search(r'(?mi)^\s*(?:MTL|Metal)\d*\s*:',output):
        return 'metal'
    return 'cpu'

def select(root,system,requested='auto'):
    host=root/'portable-bin'/('llama-server.exe' if system==WIN else 'llama-server')
    ollama=root/('bin/ollama.exe' if system==WIN else 'portable-bin/ollama-dist/ollama')
    if not host.is_file() or not ollama.is_file():
        raise RuntimeError('推理组件缺失，请运行完整安装。')
    accelerator=root/'exam8/cudaStudy/trio/engine/llama-server.exe' if system==WIN else host
    selected='cpu'
    if requested!='cpu' and system!=INTEL:
        try:
            detected=run_binary(accelerator,'--list-devices')
            selected=device(detected,system)
            free=re.search(r'(?mi)^\s*CUDA0\s*:.*?\b(\d+)\s+MiB free',detected)
            if selected=='cuda' and requested=='auto' and free and int(free[1])<3540:
                print('CUDA0 当前空余显存不足以安全启动 4K，自动选择 CPU。')
                selected='cpu'
        except (OSError,subprocess.SubprocessError):
            print('未能枚举可用加速设备，检查 CPU 后端。')
    if requested not in ('auto',selected):
        raise ValueError(f'未检测到指定后端 {requested}，可用 {selected}。')
    server=accelerator if selected=='cuda' else host
    version=run_binary(server,'--version')
    if not re.search(r'(13681|1d113fe07)',version) and system!=INTEL:
        raise ValueError('无法确认 llama.cpp 版本。')
    flags=run_binary(server,'--help')
    for name in ('--no-cache-prompt','--reasoning-budget','--reasoning-effort','--load-mode','--no-ui'):
        if name not in flags:
            raise RuntimeError(f'引擎不支持所需参数 {name}')
    if '0.40.25' not in run_binary(ollama,'--version'):
        raise RuntimeError('向量引擎版本不符。')
    print(f'系统 {system}，推理后端 {selected.upper()}，llama.cpp b13681，Ollama 0.40.25。',flush=True)
    return selected
