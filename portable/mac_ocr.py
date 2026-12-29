"""Optional macOS adapter for the reader's existing local PNG endpoints.

Vision runs in an isolated worker. Use the Objective-C runtime shipped with
macOS, fixed method signatures on both ABIs and the same Python as the reader.
No new HTTP routes, model downloads, PyObjC, AppleScript or compiler required.
"""
import base64
import json
from pathlib import Path
import struct
import subprocess
import sys

# Local smoke-test image. Black text "线程 CUDA 128", 430x96, one bit per pixel.
_SMOKE = (
    'iVBORw0KGgoAAAANSUhEUgAAAa4AAABgAQMAAAB/rgSpAAAAAXNSR0IArs4c6QAAAARnQU1BAACxjwv8YQUAA'
    'AAGUExURQAAAP///6XZn90AAAAJcEhZcwAADsMAAA7DAcdvqGQAAALtSURBVFjD7dY9btswFABgGgKqDgGIXK'
    'BEb9DsQTj0Ir1CthRIQhkatBTIlSRw8NYrhEKGjqXQoQTK8PVRpH4oOUjqtdJgwKI/ie89PtIETrnsxja2sY3'
    '9X+wZzN0JzApzI/6dGWFuOcB3QvL+rsmAguE1wWcZ7u/8AtgBKJEyMPcU1LuB1SQyimPM35H4Sw4FTZjG9+WG'
    'jIwQHlg2sAwMYS4OD6xD9mDJFYOD/+pGhqPaM5uBJtT5x8xYi+zRnrvIbGZ71gAGp/3EVAbK5pbuE/aEucR3D'
    'gznFZni0HlWf8bf5P7OnB2QqYlpTF5g+IDWs0bCDyiNaFP2aL+Qifk8B2aRVT6REj+Q6YQ9HHz0E4OBOQrSs0'
    'fP5JLRgmCJRtaMDHKQZajbEca+EeZTEusmEyZnrJszx88uBUzlLidWQfUis1fMvsBKqNqBlTbNJC63wGJs1XF'
    'WOS7XDFp3jNGR5Y5WSWxEYMeNM4B8YhKonrK06ACD4RHRHGOODczRdeNY8jITgZkjjUOwJxq02MJLZiLT3Ibh'
    'kT0Zf2N/u2al5QNTwrC0caQh/DcUl8cZD6zA96nInkMHmHv+BAWDEPK8ADjxyLDBhRbztz3g+mrgnKbM56gyA'
    '3N5v+XMGaOOlXBeRVZODDcmv8r9zsWwoRLmsGtY7i7mLI9MDwxDbNfsA3UXh8iakTlcI472DMNaMYAzZq9/zl'
    'iFv0uYgtUkMej33F47EjZC1U9Ug99LFEBgLaxSgldxZ7qR4eAeMe5cvA1llP06Ab1ke3szMtyIeQ01MiUSJhQ'
    'sWGm/dhBjM7iR1nyHjEATyijDYi5SdnDZjPmVofDFNa41Geoh/ZflUsbHZ1aMzB8dGpvEnzgybj+eLY8OkuuP'
    'MwYFwQEK/nwrQz16BiRpU9xLam1gYhqzgIeNP02rOVM8Ybnb6ZsZe/UK5RYY3CfocP298f9GzKRidncC08Kdw'
    'v746nTw5mv+5+lEBhvb2MY2trGNvXqB/QtH8nq1aNGIQgAAAABJRU5ErkJggg=='
)
_MAX = 6 * 1024 * 1024
_BAD = 'Apple Vision 暂不可用。请检查 macOS 版本或改用文字输入。'


def _rows(boxes):
    """Combine pieces of one baseline in a single-question crop, top to bottom."""
    groups = []
    for x, y, h, text in sorted(boxes, key=lambda b: (-b[1], b[0])):
        if groups and abs(groups[-1][0] - y) <= .45 * min(h, groups[-1][1]):
            groups[-1][2].append((x, text))
        else:
            groups.append((y, h, [(x, text)]))
    return '\n'.join(' '.join(s for _, s in sorted(row)) for _, _, row in groups)


def _vision(raw, mode):
    """Use VNRecognizeTextRequest in the worker only. No images written to disk."""
    import ctypes as c
    ptr, size, utf8 = c.c_void_p, c.c_size_t, c.c_char_p
    objc = c.CDLL('/usr/lib/libobjc.A.dylib')
    frameworks = [c.CDLL(f'/System/Library/Frameworks/{name}.framework/{name}')
                  for name in ('Foundation', 'Vision')]
    objc.objc_getClass.argtypes = objc.sel_registerName.argtypes = [utf8]
    objc.objc_getClass.restype = objc.sel_registerName.restype = ptr

    def cls(name):
        value = objc.objc_getClass(name.encode())
        if not value:
            raise RuntimeError(_BAD)
        return value

    def send(target, selector, result=ptr, *args):
        # The objc_msgSend call must use an exact prototype. Variadic calls
        # have a different ABI on Apple Silicon even for pointer arguments.
        if not target:
            raise RuntimeError(_BAD)
        signature = c.CFUNCTYPE(result, ptr, ptr, *(t for t, _ in args))
        msg = signature(('objc_msgSend', objc))
        return msg(target, objc.sel_registerName(selector.encode()), *(v for _, v in args))

    def string(s):
        return send(cls('NSString'), 'stringWithUTF8String:', ptr, (utf8, s.encode()))

    def elements(items):
        for n in range(send(items, 'count', size)):
            yield send(items, 'objectAtIndex:', ptr, (size, n))

    pool = send(cls('NSAutoreleasePool'), 'new')
    try:
        req = send(cls('VNRecognizeTextRequest'), 'new')
        send(req, 'setRecognitionLevel:', None, (size, 0))  # accurate
        send(req, 'setUsesLanguageCorrection:', None, (c.c_bool, False))
        error = ptr()
        identifiers = send(req, 'supportedRecognitionLanguagesAndReturnError:', ptr, (ptr, c.byref(error)))
        supported = [send(item, 'UTF8String', utf8).decode() for item in elements(identifiers)]
        chosen = []
        for language in (['en-US'] if mode == 'code' else ['zh-Hans', 'en-US']):
            name = next((s for s in supported if s == language or s.startswith(language + '-')), None)
            if not name:
                raise RuntimeError('当前系统缺少 Apple Vision 识别语言 ' + language + '。')
            chosen.append(name)
        names = (ptr * len(chosen))(*(string(s) for s in chosen))
        langs = send(cls('NSArray'), 'arrayWithObjects:count:', ptr, (ptr, names), (size, len(names)))
        send(req, 'setRecognitionLanguages:', None, (ptr, langs))
        requests = send(cls('NSArray'), 'arrayWithObject:', ptr, (ptr, req))
        buf = c.create_string_buffer(raw)
        data = send(cls('NSData'), 'dataWithBytes:length:', ptr, (ptr, buf), (size, len(raw)))
        options = send(cls('NSDictionary'), 'dictionary')
        handler = send(send(cls('VNImageRequestHandler'), 'alloc'), 'initWithData:options:',
                       ptr, (ptr, data), (ptr, options))
        if not send(handler, 'performRequests:error:', c.c_bool, (ptr, requests), (ptr, c.byref(error))):
            raise RuntimeError('Apple Vision 未能读取照片，请重拍或裁剪完整题面。')
        boxes = []
        key = string('boundingBox')
        for item in elements(send(req, 'results')):
            best = send(item, 'topCandidates:', ptr, (size, 1))
            if not send(best, 'count', size):
                continue
            candidate = send(best, 'firstObject')
            text = send(send(candidate, 'string'), 'UTF8String', utf8).decode().strip()
            if not text:
                continue
            # Box CGRect as NSValue to avoid architecture-specific struct returns.
            value = send(item, 'valueForKey:', ptr, (ptr, key))
            rect = (c.c_double * 4)()
            send(value, 'getValue:size:', None, (ptr, rect), (size, c.sizeof(rect)))
            x, y, width, height = rect
            boxes.append((x, y + height / 2, height, text))
        result = _rows(boxes)
        if not result:
            raise RuntimeError('图中未识别到文字，请裁剪或放大清晰的题干。')
        return dict(ok=True, text=result, lang=' / '.join(chosen))
    finally:
        send(pool, 'drain', None)


def _valid(raw, mode):
    if mode not in ('code', 'text') or not 32 < len(raw) <= _MAX:
        return False
    if not raw.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'):
        return False
    w, h = struct.unpack('>II', raw[16:24])
    return 0 < w <= 3200 and 0 < h <= 3200 and w * h <= 6600000


def recognize(raw, mode):
    if sys.platform != 'darwin' or not _valid(raw, mode):
        return dict(ok=False, error='请在 macOS 使用有效的单题 PNG 图片。')
    try:
        child = subprocess.run([sys.executable, '-IB', '-X', 'utf8', str(Path(__file__).resolve()),
                                '--worker', mode], input=raw, capture_output=True, timeout=35)
        if child.returncode:
            return dict(ok=False, error=_BAD)
        data = json.loads(child.stdout)
        if data.get('ok') is False:
            return dict(ok=False, error=str(data.get('error') or _BAD)[:150])
        if data.get('ok') is True and isinstance(data.get('text'), str) and data['text'].strip():
            return dict(ok=True, text=data['text'].strip(), lang=str(data.get('lang', '')))
    except subprocess.TimeoutExpired:
        return dict(ok=False, error='识别超过 35 秒，请裁小区域后重试。')
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return dict(ok=False, error=_BAD)


def prepare(root: Path):
    """Exercise the installed native recognizer with a bilingual local fixture."""
    if sys.platform != 'darwin':
        return
    if Path(__file__).resolve().parent != (root / 'portable').resolve():
        raise RuntimeError('请使用本安装目录的 Apple Vision 适配器。')
    result = recognize(base64.b64decode(_SMOKE), 'text')
    if not result['ok']:
        raise RuntimeError(result['error'])
    text = ''.join(result['text'].upper().split())
    if not all(word in text for word in ('线程', 'CUDA', '128')):
        raise RuntimeError('Apple Vision 可调用，但中英文数字识别自检未通过。请用实拍题面核对。')
    print('Apple Vision 离线中英文识别自检通过。')


def _labels(page):
    for before, after in (
        ('Windows 原版', 'Apple Vision'),
        ('Windows OCR', 'Apple Vision'),
        ('本次使用 Windows 识别', '本次使用 Apple Vision 识别'),
        ('Windows 本机识别', 'Apple Vision 本机识别'),
        ('Windows 的相机隐私设置', 'macOS「系统设置」中的「隐私与安全性 → 相机」'),
    ):
        page = page.replace(before.encode(), after.encode())
    return page


def install(root: Path):
    """Call once after cam.install(). Preserve the existing scan limits and lock."""
    if sys.platform != 'darwin':
        return
    import scan_local
    import simple
    if Path(scan_local.__file__).resolve() != (root / 'scan_local.py').resolve() or simple.ROOT != root.resolve():
        raise RuntimeError('当前安装目录和 Apple Vision 识别模块不匹配。')
    scan_local.recognize = recognize
    original = simple.fresh_page
    if not getattr(original, '_vision', False):
        def render(*args, **kwargs):
            return _labels(original(*args, **kwargs))
        render._vision = True
        simple.fresh_page = render


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != '--worker' or sys.platform != 'darwin':
        raise SystemExit('该文件由 macOS 本机答题服务调用。')
    raw = sys.stdin.buffer.read(_MAX + 1)
    if not _valid(raw, sys.argv[2]):
        raise SystemExit(2)
    try:
        output = _vision(raw, sys.argv[2])
    except RuntimeError as exc:
        output = dict(ok=False, error=str(exc))
    print(json.dumps(output, ensure_ascii=True))
