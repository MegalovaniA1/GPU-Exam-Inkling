"""Install exactly the two model revisions used to build the offline course reader."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import types


# setup/models.py is a member of the verified base archive, identical on both platforms.
# Reuse its HTTPS/range checks, pinned manifests, full SHA-256s and .part format.
_SETUP_SHA256 = "9413d0b273b66d7a697c05116713c0a305a39c2010655b55023d5c1319bc15e2"


def _regular(root: Path, relative: str) -> Path:
    path = root
    for component in Path(relative).parts:
        path /= component
        if path.is_symlink() or path.is_junction():
            raise ValueError(f"模型路径含重定向位置，请使用独立目录。{path}")
    if path.exists() and not path.is_file():
        raise ValueError(f"需要普通文件。{path}")
    return path


def _loader(root: Path):
    path = _regular(root, "setup/models.py")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != _SETUP_SHA256:
        raise ValueError(f"基础包模型安装器校验不符，请检查安装版本。{path}")
    # Use exactly the checked bytes, without importing a namesake or stale bytecode.
    module = types.ModuleType("_gpu_exam_pinned_models")
    module.__file__ = str(path)
    exec(compile(data, str(path), "exec"), vars(module))
    module.CHUNK = 8 * 1024**2
    return module


def _local_copy(m, root, spec, source):
    dest, part = m.write_target(root, spec)
    dest.parent.mkdir(exist_ok=True, parents=True)
    if spec in (m.MAIN, m.VECTOR) and not part.exists():
        try:
            os.link(source, dest)
        except FileExistsError:
            raise
        except OSError:
            pass  # Another disk, or a filesystem without hard links.
        else:
            m.say(f"[复用] {dest} 与原文件共享存储，请勿原地改写权重。")
            return
    # Copy metadata independently. Keep any previous interrupted download usable.
    offset = part.stat().st_size if part.exists() else 0
    if offset > spec.size:
        raise ValueError(f"未完成文件超出预期大小，请保留并移走后再试。{part}")
    if shutil.disk_usage(root).free < spec.size - offset:
        raise OSError(f"空间不足，复制 {source.name} 还需 {spec.size-offset:,} 字节。")
    with source.open("rb") as src, part.open("ab" if part.exists() else "xb") as out:
        src.seek(offset)
        shutil.copyfileobj(src, out, length=1024**2)
        out.flush()
        os.fsync(out.fileno())
    # A full .part is checked and published without an HTTP request.
    if part.stat().st_size != spec.size:
        raise OSError(f"复制期间文件发生变化，请勿同时运行多个安装器。{part}")
    m.download_one(root, spec)


def ensure(root: Path, *, offline: bool = False, reuse: Path | None = None) -> None:
    """Check/install both models in this installation only. No daemon or global cache."""
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"需要安装目录。{root}")
    old = Path(reuse).resolve(strict=True) if reuse is not None else None
    if old and not old.is_dir():
        raise ValueError("复用路径必须是已有 GPUExam 根目录。")
    m = _loader(root)
    _regular(root, "course_data/library.json")
    m.check_index(root)
    missing = []
    for spec in m.ALL:
        path = _regular(root, spec.path)
        if path.exists():
            m.say(f"[校验] {path}")
            m.verify_file(path, spec)
        else:
            _, part = m.write_target(root, spec)
            if part.is_junction():
                raise ValueError(f"临时文件路径含重定向。{part}")
            missing.append(spec)
    if not missing:
        m.say("[模型] Inkling 2 Mini 与 Qwen3 向量模型已核验。")
        return

    def no_network(*args, **kwargs):
        raise ValueError("离线模式不下载模型，请先联网安装或指定已有安装目录。")

    if offline:
        m.get = no_network
    sources = {}
    if old and old != root:
        for spec in missing:
            source = _regular(old, spec.path)
            if source.exists():
                m.verify_file(source, spec)
                sources[spec] = source
        if not sources and all(spec in missing for spec in (m.MAIN, m.VECTOR)):
            raise ValueError(f"找不到可复用模型，请核对 GPUExam 路径。{old}")

    # Do not start a download until all existing source and destination files pass.
    for spec, source in sources.items():
        _local_copy(m, root, spec, source)

    remaining = [s for s in missing if s not in sources]
    if offline:
        # Rebuild the two local tags from a verified upstream manifest if needed.
        # Never turn a missing model into an empty .part during an offline check.
        for spec in remaining:
            part = m.unfinished(root / spec.path)
            if part.exists() and part.stat().st_size == spec.size:
                m.download_one(root, spec)
            elif spec in (m.TAG, m.V2) and (root / m.ORIGIN.path).is_file():
                m.download_one(root, spec)
            elif spec == m.ORIGIN and (root / m.V2.path).is_file():
                m.download_one(root, spec)
            else:
                raise ValueError(f"离线缺少 {spec.path}，请联网准备模型或指定已有安装目录。")
    else:
        need = 0
        for spec in remaining:
            _, part = m.write_target(root, spec)
            need += max(0, spec.size - (part.stat().st_size if part.exists() else 0))
        if shutil.disk_usage(root).free < need:
            raise OSError(f"安装分区空间不足，下载模型还需 {need:,} 字节。")
        for spec in remaining:
            m.download_one(root, spec)
    m.say("[模型] Inkling 2 Mini 与 Qwen3 向量模型已核验。")
