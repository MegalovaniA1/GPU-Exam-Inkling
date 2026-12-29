"""Materialize this private repository's 15 LFS objects, never the model weights."""
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit

_SLUG = 'MegalovaniA1/GPU-Exam-Inkling'
_ORIGIN = f'https://github.com/{_SLUG}.git'
_ENDPOINT = _ORIGIN + '/info/lfs'
_MANIFEST = '96bf6e5fc0427725682e037f35eb0d6d4e93979e116f16e13fd738fe25a0816c'
_CANN = {
    'CANN39.zip.part01': ('f9d159c81c9272991378a53fe014f61e24292bc2b37dc34574f7428d5dba2dac', 100663296),
    'CANN39.zip.part02': ('0a8198ae774ccee24a7fccf3d867695289befdd33a94085837979a899729064f', 90510409),
}
_HELP = (
    '请在本机用可读该私库的账号登录 GitHub CLI（gh auth login --hostname github.com）后重试。'
    '也可以用已配置的 Git LFS 在新目录克隆 '
    + _ORIGIN + ' 并执行 git lfs pull。不要在聊天中发送令牌。'
)


def _specs(repo):
    manifest = (repo / 'PARTS.sha256').read_bytes().replace(b'\r\n', b'\n')
    if hashlib.sha256(manifest).hexdigest() != _MANIFEST:
        raise ValueError('分片清单版本不符，请重新获取同一版本的下载目录。')
    files = {}
    for i, line in enumerate(manifest.decode('ascii').splitlines(), 1):
        oid, rel = line.split()
        files[Path(rel).name] = (oid, 134217728 if i < 13 else 122267471)
    return {**files, **_CANN}


def _pointer(oid, size):
    return f'version https://git-lfs.github.com/spec/v1\noid sha256:{oid}\nsize {size}\n'.encode()


def _pending(path, spec):
    """Only accept missing files or the exact project pointer. Preserve local changes."""
    if path.is_symlink() or path.is_junction():
        raise ValueError(f'分片路径有重定向，停止操作 {path}')
    if not path.exists():
        return True
    if path.is_file():
        length = path.stat().st_size
        if length == spec[1]:
            return False  # The installer hashes every full object before extraction.
        if length <= 256 and path.read_bytes().replace(b'\r\n', b'\n') == _pointer(*spec):
            return True
    raise ValueError(f'分片长度异常或指针不匹配，已保留原文件 {path}。请改用干净的下载目录。')


def _command(cmd, repo, timeout=25):
    """Never print Git diagnostics, signed URLs or credential-helper output."""
    exe = shutil.which(cmd[0])
    if not exe or Path(exe).resolve().is_relative_to(repo.resolve()):
        return b''
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='Never')
    try:
        result = subprocess.run([exe, *cmd[1:]], cwd=repo, env=env, capture_output=True, stdin=subprocess.DEVNULL,
                                timeout=timeout, check=False)
        return result.stdout.strip() if result.returncode == 0 else b''
    except (OSError, subprocess.TimeoutExpired):
        return b''


def _pull(repo, missing):
    if not (repo / '.git').exists() or not shutil.which('git'):
        return
    remote = _command(['git', 'remote', 'get-url', 'origin'], repo)
    origins = (_ORIGIN, f'git@github.com:{_SLUG}.git', f'ssh://git@github.com/{_SLUG}.git')
    if remote not in {url.encode() for v in origins for url in (v, v.removesuffix('.git'))}:
        raise ValueError('下载目录的 Git 远端与原私库不同，保留现场。' + _HELP)
    if not _command(['git', 'lfs', 'version'], repo):
        return
    # Restrict LFS to the expected endpoint AND the HEAD blobs we verified.
    endpoints = [s.split('=', 1)[1].split(' ', 1)[0] for s in
                 _command(['git', 'lfs', 'env'], repo).decode('utf8', 'replace').splitlines()
                 if s.startswith('Endpoint') and '=' in s]
    if not endpoints or any(e != _ENDPOINT for e in endpoints):
        return
    names = ['parts/' + name for name in missing]
    for rel, spec in zip(names, missing.values()):
        if _command(['git', 'show', 'HEAD:' + rel], repo) != _pointer(*spec).strip():
            return
    print(f'Git LFS 正在补齐 {len(names)} 个课程分片…', flush=True)
    _command(['git', '-c', 'lfs.concurrenttransfers=3', 'lfs', 'pull',
              '--include=' + ','.join(names), '--exclude=', 'origin'], repo, timeout=3600)


def _ticket(token, oid, size):
    # A single scoped request per object keeps expiring storage URLs fresh.
    data = {'operation': 'download', 'transfers': ['basic'], 'objects': [{'oid': oid, 'size': size}]}
    mime = 'application/vnd.git-lfs+json'
    auth = base64.b64encode(b'x-access-token:' + token).decode('ascii')
    conn = http.client.HTTPSConnection('github.com', timeout=40)
    try:
        conn.request('POST', f'/{_SLUG}.git/info/lfs/objects/batch', json.dumps(data).encode(),
                     {'Accept': mime, 'Content-Type': mime, 'Authorization': 'Basic ' + auth})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f'GitHub 未授权下载课程分片或配额受限（HTTP {response.status}）。' + _HELP)
        records = json.loads(response.read(65536))['objects']
        obj, = records
        if obj['oid'] != oid or obj['size'] != size or 'error' in obj:
            raise ValueError('GitHub LFS 对象不可用，请核对仓库权限和配额。')
        part = obj['actions']['download']
        u = urlsplit(part['href'])
        if (u.scheme != 'https' or u.netloc != 'github-cloud.githubusercontent.com'
                or not u.path.startswith('/') or part.get('header') or u.fragment):
            raise ValueError('LFS 下载位置与已验证的 GitHub 存储不一致，已停止。' + _HELP)
        return u
    finally:
        conn.close()


def _download(path, spec, token):
    oid, size = spec
    for i in range(3):
        tmp = None
        try:
            target = _ticket(token, oid, size)
            # Never pass GitHub credentials to storage. HTTPSConnection does not redirect.
            conn = http.client.HTTPSConnection(target.netloc, timeout=90)
            try:
                conn.request('GET', target.path + ('?' + target.query if target.query else ''))
                resp = conn.getresponse()
                if resp.status != 200:
                    raise OSError('LFS object unavailable')
                h = hashlib.sha256()
                with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.course-', delete=False) as f:
                    tmp = Path(f.name)
                    remaining = size
                    while remaining:
                        block = resp.read(min(remaining, 1024 * 1024))
                        if not block:
                            raise OSError('LFS download incomplete')
                        f.write(block)
                        h.update(block)
                        remaining -= len(block)
                    if resp.read(1) or h.hexdigest() != oid:
                        raise OSError('LFS digest mismatch')
            finally:
                conn.close()
            if _pending(path, spec):
                tmp.replace(path)
            return
        except (KeyError, AttributeError, IndexError, TypeError, json.JSONDecodeError, UnicodeError):
            raise RuntimeError('GitHub LFS 返回的分片信息不完整。' + _HELP) from None
        except (OSError, http.client.HTTPException):
            if i == 2:
                raise RuntimeError(f'下载或校验 {path.name} 失败，已保留其他分片。请检查网络和空间再重试。') from None
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)


def ensure(repo: Path, *, offline: bool = False, login: bool = False) -> None:
    parts = repo / 'parts'
    if not parts.is_dir() or parts.is_symlink() or parts.is_junction():
        raise ValueError('缺少实际的 parts 分片目录，请使用完整的仓库下载目录。')
    specs = _specs(repo)
    missing = {k: v for k, v in specs.items() if _pending(parts / k, v)}
    if not missing:
        return
    if offline:
        raise RuntimeError(f'离线模式缺少 {len(missing)} 个真实课程分片，先联网完成安装。')
    if shutil.disk_usage(parts).free < sum(s for _, s in missing.values()):
        raise OSError('磁盘空间不足，不能补齐课程分片。')
    _pull(repo, missing)
    missing = {k: v for k, v in missing.items() if _pending(parts / k, v)}
    if not missing:
        return
    if login:
        from gh_login import sign_in
        token=sign_in(repo)
    else:
        token = _command(['gh', 'auth', 'token', '--hostname', 'github.com'], repo)
    if not token or not token.isascii() or any(c <= 32 for c in token):
        raise RuntimeError(f'还有 {len(missing)} 个未下载的 Git LFS 分片。请在联网安装命令后加 --login，'
                           '由安装器准备 GitHub CLI 并由本人在浏览器登录。' + _HELP)
    for i, (name, spec) in enumerate(missing.items(), 1):
        print(f'GitHub LFS 课程分片 {i}/{len(missing)}  {name}', flush=True)
        _download(parts / name, spec, token)
