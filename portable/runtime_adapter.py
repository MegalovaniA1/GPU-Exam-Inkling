"""Runtime boundary for the single-question reader. No model, prompt or corpus changes."""
import hashlib
import http.client
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import types

MIB = 1024 * 1024
RSS_LIMIT = 13 * 1024
# MiB. This is free physical memory, not installed RAM or private commit.
RAM_TARGET = 2048
# Only the main reader may use the last GiB of the old margin. A fresh
# embedding process must leave the larger reserve for the reader.
RAM_FLOOR = 512
VECTOR_RESERVE = 1536
VECTOR_MIB = 1280
GPU_LIMIT = 6144
DISPLAY_FLOOR = 192


def _model_cost(ctx, cpu_layers=None):
    """Full cold working set, rounded up from the fixed GGUF's local traces."""
    if ctx not in (4096, 8192):
        raise ValueError('只支持 4K 与 8K。')
    if cpu_layers is None:
        # CPU mmap and unified memory must budget for the whole model.
        return 12160 if ctx == 4096 else 12288
    if not 18 <= cpu_layers <= 22:
        raise ValueError('不支持的专家层分配。')
    return 8960 + 448 * (cpu_layers - 18) + (128 if ctx == 8192 else 0)


def _mac_free(output):
    size = re.search(r'page size of (\d+) bytes', output)
    fields = dict(re.findall(r'^Pages (free|inactive):\s+(\d+)', output, re.M))
    if not size or len(fields) != 2:
        raise ValueError('无法读取 macOS 内存页统计。')
    # Conservative estimate. Purgeable and speculative pages may overlap these.
    return sum(map(int, fields.values())) * int(size[1]) / MIB


def _mac_rss(output, root):
    tree, rss = {}, {}
    for line in output.splitlines():
        items = line.split()
        if len(items) == 3 and all(x.isdecimal() for x in items):
            pid, parent, size = map(int, items)
            tree.setdefault(parent, []).append(pid)
            rss[pid] = size
    if not rss.get(root):
        raise ValueError('无法读取本地答题进程的工作集。')
    stack, seen = [root], set()
    while stack:
        pid = stack.pop()
        if pid not in seen:
            seen.add(pid)
            stack.extend(tree.get(pid, ()))
    return sum(rss[pid] for pid in seen) / 1024, len(seen)


def _system(*command):
    return subprocess.check_output(command, timeout=4, text=True, env={**os.environ, 'LC_ALL': 'C'})


def _sample():
    if sys.platform == 'darwin':
        remaining = _mac_free(_system('/usr/bin/vm_stat'))
        rss, count = _mac_rss(_system('/bin/ps', '-axo', 'pid=,ppid=,rss='), os.getpid())
        return dict(rss_mib=rss, available_mib=remaining, processes=count,
                    gpu_method='unified_or_cpu', private_commit_mib=None, commit_free_mib=None)
    import metering
    import ink_runtime
    ids = metering._tree()
    rss, committed, miss = metering._memory(ids)
    if rss <= 0:
        raise ValueError('无法读取 Windows 工作集。')
    remaining, commit = ink_runtime.physical()
    return dict(rss_mib=rss, available_mib=remaining, processes=len(ids),
                private_commit_mib=committed, commit_free_mib=commit,
                unreadable_pids=miss, gpu_method='cpu')


class HostMeter:
    """Sample on load, decode and UI checks. No fake VRAM measurements on unified memory."""
    def __init__(self):
        self.lock = threading.Lock()
        self.last = None
        self.closed = False
        self.data = dict(samples=0, sample_errors=0, rss_peak_mib=0, gpu_mib=None,
                         gpu_peak_mib=None, gpu_free_mib=None, private_commit_peak_mib=None)

    def start(self):
        self.snap()
        return self

    def snap(self, fresh=False):
        with self.lock:
            now = time.monotonic()
            d = self.data
            if not self.closed and (fresh or self.last is None or now - self.last >= 0.35):
                self.last = now
                try:
                    d.update(_sample())
                    d['samples'] += 1
                    d['rss_peak_mib'] = max(d['rss_peak_mib'], d['rss_mib'])
                    if d['private_commit_mib'] is not None:
                        d['private_commit_peak_mib'] = max(d['private_commit_peak_mib'] or 0, d['private_commit_mib'])
                    d.pop('last_error', None)
                except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
                    d['last_error'] = type(exc).__name__
                    d['sample_errors'] += 1
                    d.setdefault('rss_mib', 0)
            return d.copy()

    def stop(self):
        with self.lock:
            self.closed = True
            return self.data.copy()


class MacChildren:
    def __init__(self):
        self.proc = None

    def start(self, args, env):
        guard = Path(__file__).with_name('runtime_guard.py')
        self.proc = subprocess.Popen(
            [sys.executable, '-IB', '-X', 'utf8', str(guard), *map(str, args)],
            env=env, stdin=subprocess.PIPE, start_new_session=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=guard.parent)
        return self.proc

    def close(self):
        if self.proc is not None:
            self.proc.stdin.close()
            try:
                self.proc.wait(7)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                self.proc.wait(6)
            self.proc = None


def prepare(root):
    """The Windows-only meter is imported at module scope, before the reader is installed."""
    if sys.platform not in ('win32', 'darwin') or sys.maxsize <= 2**32:
        raise RuntimeError('独立答题仅支持 64 位 Windows 和 macOS。')
    if sys.platform == 'darwin':
        current = sys.modules.get('metering')
        if current is not None and getattr(current, 'Meter', None) is not HostMeter:
            raise RuntimeError('当前解释器已加载其他计量模块，请在独立进程启动。')
        if 'ink_runtime' in sys.modules and sys.modules['ink_runtime'].ROOT != Path(root).resolve():
            raise RuntimeError('当前解释器已有其他答题实例。')
        module = types.ModuleType('metering')
        module.Meter = HostMeter
        sys.modules['metering'] = module


def _metal_device(server, env):
    output = subprocess.check_output([str(server), '--list-devices'], env=env, timeout=25,
                                     text=True, errors='replace', stderr=subprocess.STDOUT)
    match = re.search(r'^\s*((?:MTL|Metal)\d*)\s*:', output, re.M | re.I)
    if not match:
        raise RuntimeError('当前推理引擎没有列出 Metal 设备。')
    return match[1]


def _host_args(server, model, port, ctx, device):
    metal = device != 'none'
    threads = max(1, min(8, os.cpu_count() or 4))
    return [server, '--offline', '-m', model, '--alias', 'inkling', '--host', '127.0.0.1',
            '--port', port, '-c', ctx, '-np', 1, '-b', 256, '-ub', 128,
            '--device', device, '-ngl', 99 if metal else 0,
            *([] if metal else ['--no-kv-offload']),
            '--fit', 'off', '--load-mode', 'mmap', '--cache-ram', 0,
            '-fa', 'on', '-ctk', 'q8_0', '-ctv', 'q8_0', '-t', threads, '-tb', threads,
            '--jinja', '--reasoning-effort', 'low', '--reasoning-budget', 1024,
            '--no-context-shift', '--no-ui']


def _check_host(d, budget, ctx=None, cpu_layers=None):
    """A running model already consumes RAM. Charge its load cost only once."""
    if d.get('last_error') or not d.get('samples') or d.get('available_mib') is None:
        raise budget('无法读取可用内存，已停止本次推理。请稍后重试。')
    if d['rss_mib'] > RSS_LIMIT:
        raise budget('答题进程工作集超过 13 GiB，已停止本次推理。')
    free = d['available_mib']
    cost = _model_cost(ctx, cpu_layers) if ctx is not None else 0
    if free < cost + RAM_FLOOR:
        stage = f'加载 {ctx // 1024}K 前' if ctx else '运行中'
        raise budget(f'{stage}可用内存 {int(free)} MiB，至少需要 {cost + RAM_FLOOR} MiB'
                     f'（含预留 {RAM_FLOOR} MiB），还差 {cost + RAM_FLOOR - int(free)} MiB。'
                     '请关闭占内存的程序后重试。')
    if ctx is not None:
        # Windows CUDA uses --load-mode none, CPU uses file-backed mmap.
        required = 14336 if cpu_layers is not None else 2100
        commit = d['commit_free_mib']
        if commit is not None and commit < required:
            raise budget(f'Windows 剩余提交额度 {int(commit)} MiB，需要 {required} MiB。'
                         '请关闭大程序并检查分页文件设置。')
    return free - cost


def _check_gpu(d, budget):
    free = d.get('gpu_free_mib')
    if free is None or d.get('gpu_mib') is None:
        raise budget('无法读取专用显存，已停止本次推理。')
    if d['gpu_mib'] > GPU_LIMIT or free < DISPLAY_FLOOR:
        raise budget(f'专用显存已用 {d["gpu_mib"]:.0f} MiB，设备剩余 {free:.0f} MiB。'
                     '推理预算 6 GiB，至少保留 192 MiB。请关闭占显存的程序。')
    return free


def _remaining(d, backend, ir, ctx=None):
    layers = None
    if backend == 'cuda':
        free = _check_gpu(d, ir.Budget)
        if ctx is not None:
            layers = ir.placement(ctx, free)
    return _check_host(d, ir.Budget, ctx, layers)


def _margin_label(left):
    if left >= RAM_TARGET:
        return '可试'
    if left >= 1024:
        return '余量偏紧'
    return '极限可试'


def resource_report(runtime):
    """Read-only install/startup estimate; a real --smoke remains mandatory for acceptance."""
    import ink_runtime as ir
    if not runtime.meter:
        return '资源预检无法读取设备。请检查驱动后运行 --offline --smoke。'
    try:
        d = runtime.meter.snap(fresh=True)
        if d.get('last_error') or not d.get('samples'):
            raise ir.Budget('未取得有效的内存读数。')
        fields = [f'当前可用内存 {d["available_mib"] / 1024:.2f} GiB']
        if runtime.backend == 'cuda':
            fields.append(f'可用显存 {d["gpu_free_mib"]:.0f} MiB')
        if d.get('commit_free_mib') is not None:
            fields.append(f'剩余提交额度 {d["commit_free_mib"] / 1024:.2f} GiB')
        failures = []
        for n in (4096, 8192):
            try:
                left = _remaining(d, runtime.backend, ir, n)
                result = f'{_margin_label(left)}（预计剩余 {int(left)} MiB）'
            except ir.Budget as exc:
                failures.append(str(exc))
                result = '暂不可用'
            fields.append(f'{n // 1024}K {result}')
        next_step = (failures[0] + '安装可继续，释放资源后再自测。'
                     if len(failures) == 2 else f'最低预留 {RAM_FLOOR} MiB。建议先用 4K 自测。')
        return '资源预检 · ' + '，'.join(fields) + '。' + next_step
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        return f'资源预检暂不可用（{exc}）。请检查后运行 --offline --smoke。'


def configure(root, app, backend):
    """After single_camera.install(), keep all reader layers and replace platform-bound hooks."""
    import ink_runtime as ir
    from memory_reader import IDLE_SECONDS
    root = Path(root).resolve()
    mac = sys.platform == 'darwin'
    if backend not in (('metal', 'cpu') if mac else ('cuda', 'cpu')):
        raise ValueError('后端与操作系统不匹配。')
    if app.ROOT != root or ir.ROOT != root or app.Runtime.__name__ != 'SingleRuntime':
        raise RuntimeError('请从新安装的独立单题入口启动。')
    server = root / 'portable-bin' / ('llama-server' if mac else 'llama-server.exe')
    if mac:
        ir.Children = MacChildren

    if backend == 'cuda':
        class CudaMeter(ir.Meter):
            def __init__(self):
                self._poll = threading.Lock()
                super().__init__()

            def _tick(self):
                # The GPU counters are shared with the regular 250 ms sampler.
                with self._poll:
                    available, commit = ir.physical()
                    super()._tick()
                    with self._lock:
                        self._data.update(available_mib=available, commit_free_mib=commit)
                        self._data.pop('last_error', None)

            def snap(self, fresh=False):
                if fresh:
                    try:
                        self._tick()
                    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                        raise ir.Budget('无法刷新内存和显存读数，请稍后重试。') from exc
                return super().snap()

    class PortableRuntime(app.Runtime):
        requested_backend = backend
        backend_notice = ''
        device = None
        _starting_cuda = None
        _vector_active = False
        _vector_hot_until = 0

        def initialize_meter(self):
            self.backend = backend
            if backend == 'cuda':
                try:
                    self.meter = CudaMeter().start()
                except (OSError, RuntimeError, subprocess.SubprocessError):
                    self.warning = '无法读取 NVIDIA 显存或系统内存，仍可检索资料。'
                if self.meter is not None or not server.is_file():
                    return
                self.backend_notice = 'NVIDIA 显存监控不可用，改用 CPU。'
                self.backend = 'cpu'
            self.meter = HostMeter().start()

        def _resources(self, ctx=None, event=None):
            if self.meter is None:
                raise ir.Budget(self.warning or '无法读取系统可用资源。')
            # The retrieved passages are already in the request. Releasing the
            # vector worker here does not change them or the answer prompt.
            for attempt in range(2):
                # A failed 8K launch can leave a cached measurement of the
                # previous worker. Re-read before charging the retry for 4K.
                d = self.meter.snap(fresh=ctx is not None or bool(attempt))
                can_free = not attempt and not self._vector_active and self.embed.live()
                try:
                    left = _remaining(d, self.backend, ir, ctx)
                except ir.Budget:
                    if not can_free:
                        raise
                else:
                    if left >= RAM_TARGET:
                        return
                    if not can_free:
                        if event is not None:
                            event('status', f'{_margin_label(left)}，预计加载后可用内存约 {int(left)} MiB。'
                                  f'低于 {RAM_FLOOR} MiB 时将停止推理。')
                        return
                self.clear_embed()
                time.sleep(.55)  # let both the OS and the sampler see the release

        def guard(self):
            # The bundled CUDA launcher calls guard after verification and
            # unloading the previous context, immediately before placement.
            if self._starting_cuda and self.model.proc is None:
                ctx, event = self._starting_cuda
                return self._resources(ctx, event)
            self._resources()

        def _idle(self):
            # The request lock also protects context changes and paper answers.
            # Never take a worker away from an in-flight request.
            while not self.exit_idle.wait(1):
                if self.lock.locked() or self._vector_active or not self.meter:
                    continue
                if not (self.model.live() or self.embed.live()):
                    continue
                d = self.meter.snap()
                if (not d.get('last_error') and d.get('available_mib', 0) >= RAM_TARGET
                        and d['rss_mib'] <= RSS_LIMIT
                        and (d['gpu_free_mib'] is None or d['gpu_free_mib'] >= DISPLAY_FLOOR)
                        and (d['gpu_mib'] or 0) <= GPU_LIMIT
                        and not (self.model.lean and time.monotonic() - self.last >= IDLE_SECONDS)):
                    continue
                if not self.lock.acquire(blocking=False):
                    continue
                try:
                    if self._vector_active or not (self.model.live() or self.embed.live()):
                        continue
                    if self.model.lean and time.monotonic() - self.last >= IDLE_SECONDS:
                        self.drop_locked()
                        continue
                    try:
                        self._resources()
                    except ir.Budget:
                        self.drop_locked()
                finally:
                    self.lock.release()

        def verify(self):
            if self.backend == 'cuda':
                return super().verify()
            if self.verified:
                return
            if not server.is_file():
                raise RuntimeError('缺少本机推理引擎，请重新执行部署检查。')
            if not ir.MODEL.is_file() or ir.MODEL.stat().st_size != 11663310784:
                raise RuntimeError('Inkling 2 Mini 模型文件不完整，请联网修复。')
            with ir.MODEL.open('rb') as f:
                if hashlib.file_digest(f, 'sha256').hexdigest() != ir.SHA:
                    raise RuntimeError('Inkling 模型校验失败，请检查模型版本和文件完整性。')
            self.verified = True

        def _host_start(self, n, event, abort):
            if n not in (4096, 8192):
                raise ValueError('上下文不在可用范围。')
            if self.model.live() and self.ctx == n:
                self.guard()
                return
            event('status', f'准备 {self.backend.upper()} 推理 · {n // 1024}K，正在检查模型…')
            self.verify()
            abort()
            if self.model.proc:
                self.model.end()
                time.sleep(.55)
            self._resources(n, event)
            self.model.port = ir.port()
            env = ir.localenv()
            env['LLAMA_API_KEY'] = self.model.secret
            self.device = _metal_device(server, env) if self.backend == 'metal' else 'none'
            args = _host_args(server, ir.MODEL, self.model.port, n, self.device)
            try:
                self.model.launch(args, '/health', env, self.guard, abort)
                meta = self.model.request('/props')
                if meta['default_generation_settings']['n_ctx'] != n or meta['total_slots'] != 1:
                    raise RuntimeError('推理引擎实际窗口或并行数不符。')
                self.ctx = n
                self.moe = None
                self.guard()
            except ir.Budget:
                self.model.end()
                raise
            except RuntimeError as exc:
                self.model.end()
                raise RuntimeError(f'{self.backend.upper()} 推理启动或检查失败，请确认引擎版本、系统内存和模型完整性。') from exc
            except BaseException:
                self.model.end()
                raise

        def start(self, n, event, abort):
            try:
                if self.backend_notice and not self.model.live():
                    event('status', self.backend_notice)
                try:
                    if self.backend == 'cuda':
                        self._starting_cuda = (n, event)
                        try:
                            return super().start(n, event, abort)
                        finally:
                            self._starting_cuda = None
                    return self._host_start(n, event, abort)
                except (ir.Budget, ir.Cancelled, ConnectionError):
                    raise
                except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
                    # Allow the inherited 8K -> 4K policy to run first. Never
                    # bypass bad weights, cancellation or the original budget.
                    if self.backend == 'cpu' or not self.verified or n != 4096 or not server.is_file():
                        if isinstance(exc, subprocess.SubprocessError):
                            raise RuntimeError('推理后端设备探测失败。') from exc
                        raise
                    self.backend_notice = f'{self.backend.upper()} 运行库加载失败，改用 CPU。'
                    event('status', self.backend_notice)
                    abort()
                    self.model.end()
                    self.clear_embed()
                    self.meter.stop()
                    self.meter = HostMeter().start()
                    self.backend = 'cpu'
                    self._host_start(n, event, abort)
            finally:
                self.touch()

        def generate(self, *args, **kw):
            try:
                answer, meta = super().generate(*args, **kw)
            except ir.Budget:
                self.clear_embed()
                self.model.end()
                raise
            if self.backend != 'cuda':
                meta.update(expert_layout=self.backend, cpu_layers=None, ubatch=128)
            meta['backend'] = self.backend
            return answer, meta

        def clear_embed(self):
            self._vector_hot_until = 0
            super().clear_embed()

        def _vector_fits(self):
            if not self.meter:
                return False
            d = self.meter.snap()
            # /api/tags proves the server is up, not that the weights are
            # resident. Stop counting them as warm before rag's 10m keep_alive.
            warm = self.embed.live() and self.embedded and time.monotonic() < self._vector_hot_until
            return (not d.get('last_error') and d.get('samples', 0) > 0 and
                    d.get('available_mib', 0) >= VECTOR_RESERVE + (0 if warm else VECTOR_MIB))

        def embed_ready(self, course, abort):
            if not self._vector_fits():
                if self.embed.live():
                    self.clear_embed()
                return False
            self._vector_active = True
            try:
                return self._start_vector(course, abort)
            finally:
                self._vector_active = False

        def embed_api(self, name, body):
            self._vector_active = True
            try:
                if not self._vector_fits():
                    raise ir.Budget('系统可用内存不足，暂不加载向量模型。')
                self.guard()
                data = super().embed_api(name, body)
                self._vector_hot_until = time.monotonic() + 9 * 60
                return data
            except ir.Budget:
                self.clear_embed()
                raise
            finally:
                self._vector_active = False

        def _start_vector(self, course, abort):
            if not self.embed.live():
                self._vector_hot_until = 0
            if not mac:
                return super().embed_ready(course, abort)
            if self.embed.live() and self.embedded:
                return True
            import rag
            exe = root / 'portable-bin' / 'ollama-dist' / 'ollama'
            d = self.meter.snap()
            if (not exe.is_file() or not (root / 'models').is_dir()
                    or d.get('last_error') or d['rss_mib'] > 11700 or d['available_mib'] < 2100):
                return False
            try:
                self.clear_embed()
                self.embed.port = ir.port()
                env = ir.localenv()
                env.update(OLLAMA_HOST=f'127.0.0.1:{self.embed.port}', OLLAMA_MODELS=str(root / 'models'),
                           OLLAMA_NO_CLOUD='1', OLLAMA_NUM_PARALLEL='1', OLLAMA_MAX_LOADED_MODELS='1',
                           OLLAMA_KEEP_ALIVE='15m', CUDA_VISIBLE_DEVICES='-1')
                self.embed.launch([exe, 'serve'], '/api/tags', env, self.guard, abort)
                tags = self.embed.request('/api/tags')['models']
                if not any(t['name'] == rag.EMBED and t['digest'] == course.index['digest'] for t in tags):
                    raise RuntimeError('向量模型版本与课程索引不一致。')
                rag.api = self.embed_api
                self.embedded = True
                return True
            except (RuntimeError, OSError, ValueError, http.client.HTTPException, KeyError):
                self.clear_embed()
                return False

    class PortableReader(app.ReaderEngine):
        def info(self):
            rt = self.runtime
            info = super().info()
            # The base flag means the GGUF digest was checked. A later failed
            # driver launch must not be mistaken for a ready, usable service.
            info['ready'] = bool(rt.verified and rt.model.live())
            if rt.backend != 'cuda':
                info['model'] = bool(rt.meter and ir.MODEL.is_file() and server.is_file())
            info.update(backend=rt.backend, requested_backend=rt.requested_backend,
                        backend_notice=rt.backend_notice or rt.warning, backend_device=rt.device)
            return info

    app.Runtime = PortableRuntime
    app.ReaderEngine = PortableReader
    return app
