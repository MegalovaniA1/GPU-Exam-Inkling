"""Conservative visual hints for digits flattened by line OCR. No text edits."""
from __future__ import annotations

import re
import unicodedata


_CODE = re.compile(
    r'[][;{}#_^]|<<|>>|&&|\|\||::|//|/\*|==|!=|\+\+|--|->'
    r'|[A-Za-z]\.[A-Za-z]|\b(?:int|float|double|char|return|dim3|void|'
    r'thread[Iil1]dx|block[Iil1]dx|blockDim|gridDim)\b'
)
_TOKEN = re.compile(
    r'(?<![a-zA-Z0-9_.¹²³⁰-₉])(?:[0-9]{2,6}|[A-Za-z][0-9]{1,3})'
    r'(?![a-zA-Z0-9_¹²³⁰-₉]|\.\d)'
)
_UP = str.maketrans('0123456789', '⁰¹²³⁴⁵⁶⁷⁸⁹')
_DOWN = str.maketrans('0123456789', '₀₁₂₃₄₅₆₇₈₉')


def _advance(ch):
    # Approximate horizontal position only. Interpretation requires actual ink.
    if ch in " ilIjtf'.,:;!|":
        return .3
    if ch in 'WmMw':
        return .85
    if unicodedata.east_asian_width(ch) in ('W', 'F'):
        return 1.
    return .56


def _script(boxes, token, ink):
    """A single step from one baseline to another, with no touching glyphs."""
    x, top, w, height = boxes[0]
    if height < 11 or not .16*height <= w <= 1.11*height:
        return
    right = x+w
    kind = None
    for k, (left, y, width, h) in enumerate(boxes[1:], 1):
        if not 0 <= left-right <= .45*height or not .13*h <= width <= 1.05*h:
            return
        right = left+width
        # Require a visibly smaller digit AND a displaced bounding box.
        dy = (y-top)/height
        ratio = h/height
        if kind is None and .85 <= ratio <= 1.15 and abs(dy) <= .15:
            if not token[0].isdigit():
                return
            continue
        if h < 6 or not .42 <= ratio <= .82:
            return
        # A disconnected stroke on the same columns can make a full-size
        # number look like a small digit. Reject rather than joining strokes.
        extra = ink[max(0, y-height//2):y, left:right].sum()
        extra += ink[y+h:y+h+height//2, left:right].sum()
        if extra >= 2:
            return
        if -.56 <= dy <= .09 and dy+ratio <= .76 and dy+ratio/2 <= .29:
            direction = _UP
        elif dy >= .26 and 1.06 <= dy+ratio <= 1.5 and dy+ratio/2 >= .71:
            direction = _DOWN
        else:
            return
        if kind is None:
            kind, split, first_y, first_h = direction, k, y, h
        elif kind is not direction or abs(y-first_y) > .13*height or abs(h-first_h) > .15*height:
            return
    if kind is not None:
        return token[:split] + token[split:].translate(kind)


def script_hints(gray, text, cv, np):
    """Return [plain, suggested] pairs for a single, rectified line.

    Skip poor contrast, repeated strings, uncertain positions and code. Only
    existing digits can be raised or lowered, and only on explicit user review.
    """
    if (not text or len(text) > 240 or _CODE.search(text) or gray is None
            or gray.ndim != 2 or gray.dtype != np.uint8):
        return []
    matches = [m for m in _TOKEN.finditer(text) if text.count(m[0]) == 1]
    if not 1 <= len(matches) <= 10:
        return []
    h, w = gray.shape
    if h < 12 or w < 9 or h*w > 400000 or int(gray.max())-int(gray.min()) < 58:
        return []
    _, ink = cv.threshold(gray, 0, 1, cv.THRESH_BINARY_INV + cv.THRESH_OTSU)
    if not .005 <= ink.mean() <= .40:
        return []
    n, _, stats, _ = cv.connectedComponentsWithStats(ink, 8)
    if not 3 <= n <= 1200:
        return []
    boxes = sorted((int(x), int(y), int(bw), int(bh)) for x, y, bw, bh, area in stats[1:]
                   if bh >= max(5, h*.115) and area >= 6 and .12*h < y+bh*.5 < .88*h)
    if not 2 <= len(boxes) <= 420:
        return []
    # Restrict matching to a small neighbourhood of the token. Never attach
    # a detected exponent to a different number just because the shape fits.
    x0 = boxes[0][0]
    span = max(x+bw for x, _, bw, _ in boxes)-x0
    advances = [0.]
    for ch in text.strip():
        advances.append(advances[-1]+_advance(ch))
    scale = span/advances[-1]
    offset = len(text)-len(text.lstrip())
    result = []
    for m in matches:
        word = m[0]
        predicted = x0 + advances[m.start()-offset]*scale
        hits = []
        for i, (x, y, bw, bh) in enumerate(boxes):
            if abs(x-predicted) > .60*bh or i+len(word) > len(boxes):
                continue
            group = boxes[i:i+len(word)]
            changed = _script(group, word, ink)
            if changed:
                patch = gray[max(0,y-bh//2):y+bh+bh//2, x:group[-1][0]+group[-1][2]]
                contrast = int(patch.max()) - int(patch.min())
                if contrast >= 58 and cv.Laplacian(patch, cv.CV_32F).std() > .09*contrast:
                    hits.append(changed)
        if len(hits) == 1:
            result.append([word, hits[0]])
    return result
