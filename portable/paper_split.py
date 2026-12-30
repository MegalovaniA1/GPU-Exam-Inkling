"""Conservative, line-oriented GPU exam import. Never execute document content."""
from collections import Counter
from dataclasses import dataclass, field
import html
import re

import paper_shared

_KIND = (r'(?:不定项(?:选择)?|多(?:项)?选(?:择)?|单(?:项)?选(?:择)?|'
         r'问答|简答|论述|填空|编程|计算|判断)题?')
_OPEN_TAG = r'[【\[（(〖〔「『]'
_CLOSE_TAG = r'[】\]）)〗〕」』]'
_TAG = re.compile(rf'^\s*{_OPEN_TAG}\s*({_KIND})\s*{_CLOSE_TAG}\s*')
_BARE = re.compile(rf'^\s*(?:[—–\-·]\s*)?({_KIND})(?=\s|[：:·]|[（(]\s*\d+\s*分|$)[：:·]?\s*')
# Only repair a broken ID or comma separator alongside a confirmed type tag.
# Elsewhere these spaces, commas and digits can be part of the problem itself.
_TYPED_ID = re.compile(r'^((?:[A-Za-z]{1,3}[ \t]{0,3})?[0-9０-９](?:[ \t]{0,3}[0-9０-９]){0,3})'
                       r'[ \t]{0,4}[.,，．、:：·)）]?[ \t]{0,4}')
_SPACED_TAG = re.compile(rf'^{_OPEN_TAG}([ \t\u4e00-\u9fff]{{2,20}}){_CLOSE_TAG}\s*')
_TYPED = re.compile(_KIND)
_LIST_TAIL = re.compile(r'\d\s*[、,，]\s*$')
_LIST_NEXT = re.compile(r'^\d(?:[ \t]{0,3}\d){0,7}\s*[、,，]\s*\d')
_SOFT_NUMBER = re.compile(r'^\d{1,4}\s+(?=[^\s.．:：、·)）])')
_SECTION = re.compile(rf'^(?:[一二三四五六七八九十]+[、.．]\s*)?({_KIND})'
                      r'\s*(?:[（(].{0,80}[)）]|[：:]?\s*(?:共|每题|每小题).{1,80})?$')
_NUMBER = r'(?:[a-zA-Z]{0,3}[0-9０-９]{1,4})'
# These identifiers often land at the start of a wrapped PDF line.
_GPU_NAME = re.compile(r'(?:L[123]|(?:FP|BF|INT|U)(?:4|8|16|32|64)|(?:SM|CC|GPU|RTX|GTX)\d+)')
_SEP = r'(?:[.．](?![0-9０-９])|[、:：)）·])'
_HEAD = re.compile(
    rf'^(?:第\s*({_NUMBER}|[零〇一二三四五六七八九十]{{1,3}})\s*小?题\s*(?:{_SEP})?|[（(\[【]({_NUMBER})[）)\]】]'
    rf'|({_NUMBER})\s*{_SEP}|([a-zA-Z]{{1,3}}[0-9０-９]{{1,4}})(?=\s|[·【\[]|$)'
    r'|([0-9０-９]{1,4})(?=\s|[【\[]|$))\s*(?:·\s*)?')
_INLINE = re.compile(rf'(?<=\s)(?=第\s*{_NUMBER}\s*题|{_NUMBER}{_SEP})')
_RANGE = re.compile(rf'(?:第\s*)?({_NUMBER})\s*(?:小?题\s*)?([—–－\-~～至到、,，和])\s*'
                    rf'(?:第\s*)?({_NUMBER})\s*(?:小?题)?')
_EN_RANGE = re.compile(rf'\bquestions?\s+({_NUMBER})\s*([—–－\-~～]|to|through|and)\s*({_NUMBER})\b',re.I)
_SHARED = re.compile(r'共用|共享以下|共享下列|共读|共同使用|公共题干|'
                     r'回答|适用|据此|供\s*(?:第|\d)|用于第|完成下列|(?:代码|材料|程序).{0,8}供')
_OPTION = re.compile(r'(?<!\S)(?:[（(]\s*([A-HＡ-Ｈ])\s*[)）]|([A-HＡ-Ｈ])\s*(?:[.．、)）·]|[:：](?![:：])))\s*')
_WIDE = str.maketrans('０１２３４５６７８９ＡＢＣＤＥＦＧＨ', '0123456789ABCDEFGH')
_CODE = re.compile(r'^(?:(?:__\w+__|struct|void|double|char|float\d?|int\d?|unsigned|size_t|'
                   r'const|auto|return|else|if|for|while|switch|case|break|printf|dim3)\b'
                   r'|[{}]|#(?:include|define|pragma)|//|/\*|\*/|[A-Za-z_]\w*(?:\s*\[|\.\w+|\s*\())')
_ANSWER = (r'(?:本题|本小题)?(?:(?:正确|参考|标准)?答案(?:(?:与|及|和|、)?解析)?|正确选项|题解|'
           r'解答|试题解析|参考解析|解析|详解|参考解答|解题思路|解题依据|解题过程|'
           r'answer|explanation|solution)')
_CUT = re.compile(rf'(?:[【\[（(]\s*{_ANSWER}\s*[】\]）)]|'
                  rf'{_ANSWER}\s*(?:[：:]|(?:为|是)\s*[:：]?\s*(?=[A-H](?![a-z]))))', re.I)
_OWN = re.compile(rf'^{_ANSWER}(?:\s+[A-H](?:[A-H、,， ]*[A-H])?[。.]?)?$', re.I)
_TABLE = re.compile(r'^(?:附[录件]?\s*[：:]?\s*)?(?:(?:本卷|全卷|试卷|选择题)\s*)?'
                    r'(?:参考|标准|正确)?答案\s*(?:(?:速查|汇总|一览|表|区|汇编|对照表)(?:\s|$|[：:（(])'
                    r'|(?:及|与|和|、)解析\s*[：:]?$)|^answer\s*key\b'
                    r'|^\|\s*(?:题号|(?:参考|正确|标准)?答案)\s*\|', re.I)
_PAIR = rf'(?:第\s*)?{_NUMBER}(?:\s*(?:题|[.:：、．)）·])\s*|\s+)[A-HＡ-Ｈ]{{1,8}}'
_KEYS = re.compile(rf'^{_PAIR}(?:[\s|,，、;；]+{_PAIR}(?=\s|[|,，、;；]|$)|'
                   rf'[。.]?$|[。；;]?\s*[【\[]?(?:解析|详解|解释|解题思路)[】\]:：])')
_MARK = re.compile(r'(?:[\[【（(]\s*(?:正确答案|正确选项|正确|[✓✔√])\s*[\]】）)]|[✓✔√])'
                   r'(?=\s*(?:$|[A-H][.．、:：)）]))')
_FENCE = re.compile(r'^\s*(`{3,}|~{3,})')
_REMOVED = '已移除疑似答案或解析，请核对题干和选项是否完整。'
_LIMIT = 1_200_000
_TOO_LONG = '单题过长，请检查分题位置或分段导入。'


def _kind(label):
    return {'不': '不定项', '单': '单选', '多': '多选'}.get(label[0], '问答')


def _markup(line):
    # Strip emphasis only around headings and labels. Preserve double pointers.
    if not re.match(r'^\s*#\s*(?:include|define|pragma|if|else|endif|undef|error)\b',line):
        line = re.sub(r'^\s*#{1,6}\s+', '', line)
    line = re.sub(r'^\s*[-*+]\s+(?=[A-H][.．、:：)）]|【|\*\*[A-H][.．、:：)）])', '', line)
    line = re.sub(r'\\([\[*_])', r'\1', line)
    line = re.sub(r'^\s*\*\*([^*]{1,100})\*\*', r'\1', line)
    line = re.sub(r'\*\*((?:答案|正确答案|参考答案|解析|[A-H])[.．:：、]?)\*\*', r'\1 ', line)
    return re.sub(r'&(?:lt|gt|amp|quot|apos|nbsp|#\d{1,7}|#x[\da-fA-F]{1,6});',
                  lambda m: html.unescape(m[0]), line)


def _clean(line):
    """Return remaining line, enter answer mode, warning. Line must be outside a fence."""
    stripped = line.strip()
    if _OWN.fullmatch(stripped) or _TABLE.match(stripped) or _KEYS.match(stripped):
        return '', True, True
    n = 0
    if _OPTION.match(stripped):
        line, n = _MARK.subn('', line)
        if n:
            line = line.rstrip()
    for cut in _CUT.finditer(line):
        # Requests for an answer and quoted program output are question text.
        left = line[max(0,cut.start()-32):cut.start()].rstrip()
        if re.search(r'(?:选|选择|选出|给出|填写|填入|写出|输出|找出)(?:下列|一个|全部|所有|可能的)?$',left):
            continue
        before = line[:cut.start()].rstrip()
        if _OPTION.fullmatch(before.lstrip()) or before.count('"')%2:
            continue
        return before, True, True
    return line, False, bool(n)


def strip_answers(text: str) -> tuple[str, list[str]]:
    """Remove a solution suffix from a single structured question, not from its code."""
    if len(text) > _LIMIT:
        raise ValueError('文本过长，请分段导入。')
    lines = []
    fence = ''
    warnings = []
    for line in text.splitlines():
        if len(line)>12_100:
            raise ValueError(_TOO_LONG)
        match = _FENCE.match(line)
        if match:
            if not fence:
                fence = match[1][0]
            elif fence == match[1][0]:
                fence = ''
        elif not fence:
            plain = _markup(line)
            clean, stop, changed = _clean(plain)
            if changed:
                warnings = [_REMOVED]
                line = clean
            if stop:
                if line:
                    lines.append(line)
                break
        lines.append(line)
    return '\n'.join(lines).strip('\n'), warnings


def _id(src):
    if re.fullmatch(r'[零〇一二三四五六七八九十]{1,3}', src):
        digits = '零一二三四五六七八九'
        left, ten, right = src.replace('〇','零').partition('十')
        if ten and left in digits and right in digits:
            return str((digits.index(left) if left else 1)*10+digits.index(right))
        if not ten:
            return ''.join(str(digits.index(c)) for c in left)
    return src.translate(_WIDE).upper()


def _head(line):
    """Separate IDs and type tags without interpreting bare line numbers as headings."""
    s = line.strip()
    number = _TYPED_ID.match(s)
    if number:
        tail = s[number.end():]
        tag = _SPACED_TAG.match(tail) or _BARE.match(tail)
        if tag:
            label = ''.join(tag[1].split())
            if _TYPED.fullmatch(label):
                return _id(''.join(number[1].split())), _kind(label), tail[tag.end():]
    t = _TAG.match(s)
    if t:
        s = s[t.end():]
    s = re.sub(r'^(?:题目|题号|question)\s*[:：]?\s*(?=\d)', '', s, flags=re.I)
    h = _HEAD.match(s)
    key = ''
    if h:
        key = _id(next(v for v in h.groups() if v))
        body = s[h.end():]
        if h[3] or h[4] or h[5]:
            if h[4] and not (t or _TAG.match(body) or _BARE.match(body)) and (
                    _GPU_NAME.fullmatch(key) or re.match(r'[=+\-<>*/%&|]',body)):
                return None
            if _KEYS.match(s) or re.fullmatch(r'[A-H]{1,8}',body):
                return None
            if re.search(r'(?i)^[A-H]\d+[\.:][a-z_]',s) and not h[5]:
                return None
            if re.search(r'(?:;|[{}])\s*(?://.*)?$',body):
                return None
            if _CODE.match(body) and not re.search('[?？\u4e00-\u9fff]',body):
                return None
            if h[5] and body and not (t or _TAG.match(body) or _BARE.match(body)):
                # A soft line break before "32 个 lane" must not create question 32.
                if (re.match(r'^(?:个|字节|位|条|组|行|列|次|线程|[kKmMgG]?i?[bB]\b)',body) or
                        not re.search('[?？\u4e00-\u9fff]',body)):
                    return None
        s = body
    if h and not t:
        t = _TAG.match(s) or _BARE.match(s)
        if t:
            s = s[t.end():]
    if not h and not t:
        return None
    return key, _kind(t[1]) if t else '', s


def _options(line):
    """Normalize option markers, including several choices in a single paragraph."""
    if re.match(r'^\s*[A-H]、[A-H](?![.、])',line) or re.match(r'^\s*[A-H]\.[a-zA-Z_]\w*\s*[+\-*/=;(]',line):
        return line, []
    opts = list(_OPTION.finditer(line))
    if not opts:
        return line, []
    labels = [_id(m[1] or m[2]) for m in opts]
    if line[:opts[0].start()].strip() and not (len(opts) >= 2 and labels[:2] == ['A','B']):
        return line, []
    parts = [line[:opts[0].start()].rstrip()] if opts[0].start() else []
    for i, m in enumerate(opts):
        end = opts[i+1].start() if i+1 < len(opts) else len(line)
        parts.append(labels[i]+'. '+line[m.end():end].strip())
    return '\n'.join(parts), labels


def _range(line):
    # "5、11、17 个线程没有共用指令" describes data, not a question range.
    match = None
    if _SHARED.search(line) or re.search(r'阅读(?:以下|下列|下面)?(?:程序|代码|材料)|(?:以下|下列)(?:程序|代码|材料)[：:]\s*$',line):
        match = next((m for m in _RANGE.finditer(line)
                      if '题' in m[0] or m[0].startswith('第') or m[1].upper().startswith('Q')), None)
    if not match and re.search(r'\b(?:refer|use|using|share|following|based on|answer|for)\b',line,re.I):
        match = _EN_RANGE.search(line)
    if not match:
        return None
    left, sep, right = (_id(s) for s in match.groups())
    a = re.fullmatch(r'([A-Z]*)(\d+)', left)
    b = re.fullmatch(r'([A-Z]*)(\d+)', right)
    if b[1] and a[1] != b[1]:
        return None
    lo, hi = int(a[2]), int(b[2])
    if lo > hi:
        return None
    return a[1], lo, hi, sep in '、,，和' or sep == 'AND'


def _paragraphs(text):
    """Avoid splitting on an inline numeral unless one option set precedes another."""
    fence = ''
    for raw in text.splitlines():
        marker = _FENCE.match(raw)
        if marker:
            if not fence:
                fence = marker[1][0]
            elif marker[1][0] == fence:
                fence = ''
        if fence or marker or raw.count('A') + raw.count('Ａ') < 2:
            yield raw
            continue
        begin = prev = 0
        last = ''
        for op in _OPTION.finditer(raw):
            label = _id(op[1] or op[2])
            if label == 'A' and last in ('B','C','D','E','F','G','H'):
                boundary = _INLINE.search(raw,prev,op.start())
                if boundary:
                    yield raw[begin:boundary.start()].rstrip()
                    begin = boundary.start()
            prev, last = op.end(), label
        yield raw[begin:]


@dataclass
class _Shared:
    scope: tuple
    content: str
    seen: set = field(default_factory=set)
    family: str | None = None

    def applies(self, key):
        prefix, lo, hi, pair = self.scope
        m = re.fullmatch(r'([A-Z]*)(\d+)', key)
        if not m or (prefix and m[1] != prefix) or self.family not in (None,m[1]):
            return False
        k = int(m[2])
        if k in self.seen or not (k in (lo,hi) if pair else lo <= k <= hi):
            return False
        self.seen.add(k)
        self.family = m[1]
        return True


def split_text(text: str) -> dict:
    """Parse exam text into editable questions. Items keep source IDs, even duplicates."""
    if not isinstance(text,str) or not text.strip():
        raise ValueError('没有可拆分的题面。')
    if len(text)>_LIMIT:
        raise ValueError('文本过长，请分段导入。')
    text = text.lstrip('\ufeff').replace('\r\n','\n').replace('\r','\n')
    outer = re.fullmatch(r'(?is)\s*(`{3}|~{3})(?:markdown|md|text|txt)?[ \t]*\n(.*)\n\1\s*',text)
    if outer and outer[1] not in outer[2]:
        text = outer[2]
    items, warnings, shared = [], [], []
    starts, boundaries = {}, set()
    current = kind = section = fence = ''
    pending = None
    buf, opts = [], []
    active = skip = False
    total = 0

    def warn(message):
        if message not in warnings:
            warnings.append(message)

    def check_size(size, expanded):
        if size > 11_950:
            raise ValueError(_TOO_LONG)
        if expanded > _LIMIT:
            raise ValueError('共用材料展开后过长，请分段导入。')

    def finish():
        nonlocal buf, opts, pending, active, total
        content = '\n'.join(buf).strip('\n')
        if pending:
            shared.append(_Shared(pending,content))
            if len(shared) > 300:
                raise ValueError('共用材料过多，请分段导入。')
            pending = None
        elif content or active:
            if len(items) >= 300:
                raise ValueError('一次最多导入 300 题，请分批导入。')
            if not active and items:
                warn('发现未编号的文字，已单列，请检查是否属于前后题。')
            item_id = current if active and current else str(len(items)+1)
            item_kind = (kind if active else section) or '自动'
            labels = opts
            notes = []
            if not current or not active:
                notes.append('缺少明确题号，已按出现顺序编号。')
            lines = 0
            for material in shared:
                if material.applies(item_id):
                    if content and material.content and ('\n'+material.content+'\n') not in ('\n'+content+'\n'):
                        size = len(content) + len(material.content) + 1
                        check_size(size,total+size)
                        content = material.content+'\n'+content
                        lines += material.content.count('\n')+1
            if not buf:
                notes.append('题号后未识别到题目，请补全。')
            if labels and labels != list('ABCDEFGH'[:len(labels)]):
                notes.append('选项重复或不连续，可能包含多道题，请检查。')
            if len(labels)<2 and (labels or item_kind in ('单选','多选','不定项')):
                notes.append('选择题的选项可能缺失。')
            if any(re.fullmatch(r'[A-H]\.\s*',s) for s in content.splitlines()):
                notes.append('选项内容可能为空。')
            if len(content)>11_950:
                raise ValueError(_TOO_LONG)
            total += len(content)
            if total>_LIMIT:
                raise ValueError('题面总长度已超出限制，请分段导入。')
            items.append({'id':item_id,'kind':item_kind,'q':content,'warnings':notes})
            if paper_shared.prefix_lines(content, lines):
                items[-1]['shared_lines'] = lines
        buf = []
        opts = []
        active = False

    def split_intro(next_stem):
        nonlocal buf
        if active and not skip:
            pos = paper_shared.between(buf, opts, next_stem)
            if pos:
                buf, tail = buf[:pos], buf[pos:]
                finish()
                buf = tail

    for raw in _paragraphs(text):
        if len(raw)>12_100:
            raise ValueError(_TOO_LONG)
        marker = _FENCE.match(raw)
        if marker:
            if not fence:
                fence = marker[1][0]
            elif marker[1][0] == fence:
                fence = ''
            continue
        if fence:
            if not skip:
                buf.append(raw)
            continue
        if not raw.strip():
            continue
        s = _markup(raw)
        t = s.strip()
        if _TABLE.match(t) or _KEYS.match(t):
            warn(_REMOVED)
            break
        sec = _SECTION.fullmatch(t)
        title = bool(re.match(r'^#{1,3}\s+',raw.strip())) and bool(re.search(r'[（(]\s*(?:共\s*)?\d+\s*题.{0,20}[）)]$',t))
        if sec or title:
            if active and not buf and sec:
                if kind == '自动':
                    kind = _kind(sec[1])
                else:
                    buf.append(t)
                continue
            if active or pending:
                finish()
            boundaries.add(len(items))
            if sec:
                section = _kind(sec[1])
            skip = False
            continue
        scope = _range(t)
        if scope:
            split_intro('')
            if active or pending:
                finish()
            boundaries.add(len(items))
            pending = scope
            skip = False
            buf = buf+[t] if paper_shared.Program.identify('\n'.join(buf)) else [t]
            continue
        h = _head(s)
        if h and not h[1] and active and buf and not skip:
            # A wrapped list of numeric operands is still part of the prior line.
            # Don't drop the first operand by parsing it as the next question ID.
            if _LIST_TAIL.search(buf[-1]) and _LIST_NEXT.match(t):
                h = None
            elif (kind in ('单选','多选','不定项') and not opts
                  and _SOFT_NUMBER.match(t)
                  and not re.search(r'[?？。;；!！]$', buf[-1])):
                # A bare number inside an unfinished choice stem is weak evidence.
                h = None
        if skip and h and h[0] and h[0] == current and not h[1]:
            # Numbered explanation lines may repeat the just-finished question ID.
            continue
        if h:
            if active and not buf and (not h[0] or not current):
                current = h[0] or current
                kind = h[1] or kind
            else:
                split_intro(h[2])
                if active or pending:
                    finish()
                elif buf:
                    preamble = '\n'.join(buf).strip('\n')
                    if opts:
                        finish()
                    elif paper_shared.Program.identify(preamble):
                        starts[len(items)] = preamble
                        boundaries.add(len(items))
                    elif re.search(r'[;{}]|共用|阅读|以下代码|下列代码',preamble):
                        warn('首题前有未标明范围的内容，已保留在首题。请检查共用材料。')
                    else:
                        warn('已跳过卷首说明，请确认题数及共用材料。')
                        buf = []
                current = h[0]
                kind = h[1] or section or '自动'
            s = h[2]
            active = True
            skip = False
            if not s:
                continue
        if skip:
            continue
        s,skip,changed = _clean(s)
        if changed:
            warn(_REMOVED)
        if s.strip():
            cooked, labels = _options(s)
            opts.extend(labels)
            buf.append(cooked)
    finish()
    paper_shared.distribute(items, starts, boundaries, warn, check_size)
    if fence:
        warn('发现未闭合的代码块，后续题号可能未被识别。')
    if not items or not any(item['q'].strip() for item in items):
        raise ValueError('未找到题面，可能只有答案或说明。')
    cover = '\n'.join(line for line in text[:600].splitlines()
                      if not _SECTION.fullmatch(_markup(line).strip()))
    expected = re.search(r'共\s*([0-9０-９]{1,4})\s*(?:道|小)?题',cover)
    if expected and int(expected[1]) != len(items):
        warn(f'卷首标有 {expected[1]} 题，拆出 {len(items)} 题，请检查分题和漏题。')
    repeated = Counter(i['id'] for i in items)
    previous = None
    for item in items:
        if repeated[item['id']]>1:
            item['warnings'].append('题号重复，请核对编号和分题位置。')
        number = re.fullmatch(r'([A-Z]*)(\d+)', item['id'])
        if (previous and number and previous[1] == number[1]
                and int(number[2]) < int(previous[2])):
            warn('题号顺序有回退，请对照原卷检查分栏、题干和选项归属。')
        previous = number
    if shared:
        warn('已按题号范围分配共用材料，请核对范围和代码。')
        for material in shared:
            prefix,lo,hi,pair = material.scope
            if len(material.seen) != (2 if pair and lo!=hi else hi-lo+1):
                warn('有共用材料未匹配全部指定题号，请手动核对。')
    if any(i['warnings'] for i in items):
        warn('部分题面需要校对，请查看题号旁的提示。')
    return {'items':items,'warnings':warnings}
