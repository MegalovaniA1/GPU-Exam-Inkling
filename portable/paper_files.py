"""Offline document readers for 整卷答题. No extraction to disk or external requests."""
from collections import Counter
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import PurePosixPath
import re
import stat
import struct
import xml.etree.ElementTree as ET
import zipfile
import zlib

from paper_split import split_text, strip_answers
from paper_shared import prefix_lines


MAX_FILE = 16 * 1024 * 1024
MAX_QUESTIONS = 300
MAX_Q = 12000
_FORMATS = ('.jsonl', '.ndjson', '.json', '.md', '.markdown', '.txt', '.docx', '.html', '.htm')
_ANSWERS = re.compile(r'答案|解析|参考解答|题解|答案卡|答题卡|评分|对照|(?:^|[/_.\s-])'
                      r'(?:answers?|solutions?|explanations?|key|grades?|results?|score|rubric)(?:$|[/_.\s-])', re.I)
_OPT = re.compile(r'^[ \t]*([A-HＡ-Ｈ])[ \t]*[.．、:：)）]', re.M)
_QUESTIONS = ('q', 'question', 'stem', '题干', '题面', '问题', '题目', 'text', 'prompt')
_MEDIA = '存在图片、图表或公式，可能缺少内容。请对照原件补全后再答。'


def _text(blob):
    if blob.startswith((b'\xfe\xff', b'\xff\xfe')):
        return blob.decode('utf-16')
    try:
        return blob.decode('utf-8-sig')
    except UnicodeDecodeError:
        return blob.decode('gb18030')


def _first(row, keys, default=''):
    return next((row[k] for k in keys if k in row and row[k] is not None), default)


def _number(n, fmt):
    if fmt in ('upperLetter', 'lowerLetter', 'A', 'a') and 1 <= n <= 26:
        return chr(n + (96 if fmt in ('lowerLetter', 'a') else 64))
    return str(n)


def _kind(value, q):
    t = str(value).strip().lower()
    if not t or t in ('自动', 'auto'):
        label = re.search(r'[【\[]\s*(单选|多选|不定项|问答)(?:选择)?题?\s*[\]】]', q)
        t = label[1] if label else ''
    if '不定项' in t:
        return '不定项'
    if '多选' in t or '多项选择' in t or t in ('multiple', 'multiple_choice', 'multi'):
        return '多选'
    if '单选' in t or '单项选择' in t or t in ('single', 'single_choice'):
        return '单选'
    return '问答' if t in ('问答', '问答题', '简答', '简答题', 'open', 'essay') else '自动'


def _options(values, number):
    """Project option text only, never serialize correctness or rationale fields."""
    if isinstance(values, str):
        return values
    if not isinstance(values, (dict, list)) or not 1 <= len(values) <= 8:
        raise ValueError(f'第 {number} 题的选项格式不明。请用 A 到 H 的字典或数组。')
    out, seen = [], set()
    for i, (key, value) in enumerate(values.items() if isinstance(values, dict) else enumerate(values)):
        label = key if isinstance(values, dict) else chr(65 + i)
        if isinstance(value, dict):
            label = _first(value, ('label', 'key', 'letter', '选项号'), label)
            value = _first(value, ('text', 'content', 'value', '内容', '选项'))
        label = str(label).strip().upper().rstrip('.．、:：)）')
        if not isinstance(value, (str, int, float)) or not str(value).strip() or not re.fullmatch('[A-H]', label) or label in seen:
            raise ValueError(f'第 {number} 题的选项 {i+1} 内容缺失、标号无效或重复。')
        seen.add(label)
        content = str(value)
        if re.match(r'^\s*' + label + r'[.．、:：)）]', content):
            out.append(content)
        else:
            out.append(f'{label}. {content}')
    return '\n'.join(out)


def _records(text, ext):
    if ext in ('.jsonl', '.ndjson'):
        rows = []
        for lineno, line in enumerate(text.split('\n'), 1):
            if not line.strip():
                continue
            if len(rows) >= MAX_QUESTIONS:
                raise ValueError('每次最多导入 300 题，请拆分试卷。')
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                raise ValueError(f'JSONL 第 {lineno} 行无法解析。每行应为一条完整题目。') from None
        return rows
    value = json.loads(text)
    if isinstance(value, dict):
        wrapped = _first(value, ('questions', 'items', '试题', '题目', '题面', 'data'), None)
        if isinstance(wrapped, list):
            value = wrapped
        elif any(key in value for key in _QUESTIONS):
            value = [value]
        elif value and all(isinstance(v, dict) for v in value.values()):
            value = [{'id': key, **row} for key, row in value.items()]
    if not isinstance(value, list):
        raise ValueError('JSON 请使用题目数组或含 questions 数组的对象。')
    return value


def _structured(text, ext):
    rows = _records(text, ext)
    if len(rows) > MAX_QUESTIONS:
        raise ValueError('每次最多导入 300 题，请拆分试卷。')
    items = []
    for i, row in enumerate(rows, 1):
        if isinstance(row, str):
            row = {'q': row}
        if not isinstance(row, dict):
            raise ValueError(f'第 {i} 题应是题干字符串或题目对象。')
        q = _first(row, _QUESTIONS)
        code = _first(row, ('code', '代码'))
        shared = _first(row, ('shared', '共用材料'))
        if not isinstance(q, str) or not q.strip() or not isinstance(code, str):
            raise ValueError(f'第 {i} 题缺少文本题干或代码格式错误，请使用 q 或 question 字段。')
        if not isinstance(shared, str):
            raise ValueError(f'第 {i} 题的共用材料 shared 应为文本。')
        if max(len(q), len(code), len(shared)) > MAX_Q:
            raise ValueError(f'第 {i} 题超过 12000 字，请拆分后重试。')
        ident = _first(row, ('id', 'no', 'number', '题号'), i)
        if not isinstance(ident, (int, str)) or not str(ident).strip() or len(str(ident)) > 48:
            raise ValueError(f'第 {i} 题的题号不合法。')
        q, extra = strip_answers(q)
        if shared.strip() and not q.strip():
            raise ValueError(f'第 {i} 题缺少题干，请检查共用材料和题面。')
        if code.strip() and code not in q:
            first = _OPT.search(q)
            pos = first.start() if first else len(q)
            q = q[:pos].rstrip('\n') + '\n' + code + ('\n' + q[pos:] if first else '')
        opts = _first(row, ('options', 'choices', '选项'), None)
        if opts is None and 'A' in row and 'B' in row:
            opts = {k: row[k] for k in 'ABCDEFGH' if k in row}
        if opts:
            if len(_OPT.findall(q)) >= 2:
                extra.append('题干中已有选项，已使用原文，请核对选项是否完整。')
            else:
                q += '\n' + _options(opts, i)
        if len(q) > MAX_Q:
            raise ValueError(f'第 {i} 题超过 12000 字，请拆分后重试。')
        q, warnings = strip_answers(q)
        kind = _kind(_first(row, ('kind', 'type', '题型')), q)
        if kind in ('单选', '多选', '不定项') and len(_OPT.findall(q)) < 2:
            extra.append('未能定位完整选项，请对照确认。')
        # Keep option detection and answer stripping local to each field. A solution
        # suffix in the shared text must not consume the following question.
        if shared.strip():
            shared, notes = strip_answers(shared)
            extra.extend(notes)
            # Match whole lines only: "n=1" is not a duplicate of "n=10".
            if shared.strip() and f'\n{shared}\n' not in f'\n{q}\n':
                q = shared + '\n' + q
        if any(row.get(k) for k in ('image', 'images', '图片', 'diagram')):
            extra.append(_MEDIA)
        items.append(dict(id=str(ident).strip(), kind=kind, q=q, warnings=list(dict.fromkeys(warnings + extra))))
        # An explicit JSON field is specific to this row. Missing entries do
        # not inherit anything. Exported papers already carry the prefix in q.
        n = row.get('shared_lines')
        if shared.strip():
            n = shared.count('\n') + 1 if q.startswith(shared+'\n') else 0
        if prefix_lines(q, n):
            items[-1]['shared_lines'] = n
    return dict(items=items, warnings=[])


class _HTML(HTMLParser):
    """Convert static HTML into paragraph text. Never render or evaluate the document."""
    _blocks = set('address article aside blockquote br div dl dt dd fieldset figcaption figure footer '
                  'h1 h2 h3 h4 h5 h6 header hr li main ol p pre section table tbody td th tr ul'.split())
    _void = set('area base br col embed hr img input link meta param source track wbr'.split())
    _skip = set('head title style script noscript template iframe svg object canvas math video audio'.split())

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines, self.lists, self.warnings = [], [], []
        self.skipped = []
        self.pre = 0

    def handle_starttag(self, tag, attrs):
        if self.skipped:
            if tag not in self._void:
                self.skipped.append(tag)
            return
        attrs = dict(attrs)
        if tag in ('img', 'object', 'canvas', 'svg', 'math', 'embed') and _MEDIA not in self.warnings:
            self.warnings.append(_MEDIA)
        answer = re.search(r'(?:^|\s)(?:solution|explanation|answer|answer[-_]key|correct[-_]answer)(?:\s|$)',
                           (attrs.get('class') or '')+' '+(attrs.get('id') or ''), re.I)
        note = '已跳过标注为答案或解析的区块。'
        if answer and note not in self.warnings:
            self.warnings.append(note)
        if (answer or tag in self._skip or 'hidden' in attrs or attrs.get('aria-hidden') == 'true'
                or re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)', attrs.get('style') or '', re.I)):
            if tag not in self._void:
                self.skipped.append(tag)
            return
        if tag in self._blocks and not (tag == 'p' and self.lines and re.fullmatch(r'(?:\d+|[A-Za-z])\. ',self.lines[-1])):
            self.lines.append('\n')
        if tag == 'pre':
            self.pre += 1
        if tag in ('ol', 'ul'):
            start = attrs.get('start') or '1'
            fmt = attrs.get('type') or ('A' if self.lists else '1')
            self.lists.append([int(start) if re.fullmatch(r'\d{1,4}', start) else 1, fmt if tag == 'ol' else ''])
        if tag == 'li' and self.lists:
            count, fmt = self.lists[-1]
            if fmt:
                self.lines.append(_number(count, fmt) + '. ')
                self.lists[-1][0] += 1

    def handle_endtag(self, tag):
        if self.skipped:
            if tag == self.skipped[-1]:
                self.skipped.pop()
            elif tag == self.skipped[0]:
                self.skipped.clear()
            return
        if tag == 'pre':
            self.pre = max(0, self.pre - 1)
        if tag in ('ol', 'ul') and self.lists:
            self.lists.pop()
        if tag in self._blocks:
            self.lines.append('\n')

    def handle_data(self, data):
        if not self.skipped:
            self.lines.append(data if self.pre or data.strip() else ' ')


def _entries(z):
    # Bound both the outer package and the nested Word package, without extracting either.
    if len(z.infolist()) > 1024:
        raise ValueError('压缩包内条目过多。')
    entries, total = {}, 0
    for info in z.infolist():
        p = PurePosixPath(info.filename)
        if ('\\' in info.orig_filename or ':' in info.filename or re.search(r'[\x00-\x1f]', info.orig_filename)
                or '..' in p.parts or p.is_absolute() or stat.S_ISLNK(info.external_attr >> 16)):
            raise ValueError('压缩包中含有不安全的路径。')
        if info.flag_bits & 1:
            raise ValueError('不支持加密压缩包。')
        if info.is_dir() or '__MACOSX' in p.parts or p.name.startswith('._'):
            continue
        total += info.file_size
        if total > 128 * 1024 * 1024 or info.file_size > max(1024 * 1024, 300 * info.compress_size):
            raise ValueError('压缩包解压后体积过大或压缩比例异常。')
        if p in entries:
            raise ValueError('压缩包包含重名条目，无法确定题面。')
        entries[p] = info
    return entries


def _read(z, entry, limit=MAX_FILE):
    if entry.file_size > limit or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise ValueError('题面文件过大或使用不支持的压缩方式。')
    with z.open(entry) as f:
        result = f.read(limit+1)
    if len(result) != entry.file_size:
        raise ValueError('压缩包中的题面不完整。')
    return result


def _zip(data):
    with zipfile.ZipFile(BytesIO(data)) as z:
        candidates = {}
        volumes = set()
        for p, entry in _entries(z).items():
            ext = p.suffix.lower()
            if ext not in _FORMATS or p.stem.lower() in ('readme', '说明', '使用说明', 'manifest', 'metadata', 'license'):
                continue
            if _ANSWERS.search(re.sub('无答案|不含答案', '', str(p))):
                continue
            # Accept different representations of a single named paper.
            dirs = [v for v in p.parts[:-1] if v.lower() not in ('数据', 'markdown', 'html', 'json', 'jsonl', 'text', 'txt', 'data')]
            stem = re.sub(r'^(?:\d{1,3}[\s._-]+)?纯?题面$', '题面', p.stem)
            volumes.add((tuple(dirs), stem))
            candidates.setdefault(ext, []).append((p, entry))
        if not candidates:
            raise ValueError('ZIP 中没有可读取的纯题面文件，请直接导入题面。')
        if len(volumes) != 1 or any(len(v) != 1 for v in candidates.values()):
            raise ValueError('ZIP 中可能有多份试卷，请直接导入其中一份纯题面。')
        ext = next(x for x in _FORMATS if x in candidates)
        p, entry = candidates[ext][0]
        blob = _read(z, entry)
    result = _parse(ext, blob)
    result['warnings'].insert(0, f'压缩包仅使用了题面文件 {str(p)[:150]}。')
    return result


def _xml(data):
    # XML parts are Word UTF-8/UTF-16. Reject declarations of DTDs and entities.
    text = data.decode('utf-16') if data.startswith((b'\xff\xfe', b'\xfe\xff')) else data.decode('utf-8-sig')
    if '\x00' in text or re.search(r'<!\s*(?:DOCTYPE|ENTITY)', text, re.I):
        raise ValueError('不支持含自定义 XML 实体的文档。')
    root = ET.fromstring(text)
    # Ignore prefix differences between transitional and strict OOXML.
    for node in root.iter():
        node.tag = node.tag.rsplit('}', 1)[-1]
        node.attrib = {k.rsplit('}', 1)[-1]:v for k, v in node.attrib.items()}
    return root


def _val(parent, path, default=''):
    n = parent.find(path)
    return n.get('val', default) if n is not None else default


def _docx(data):
    with zipfile.ZipFile(BytesIO(data)) as z:
        entries = _entries(z)
        def part(name):
            ent = entries.get(PurePosixPath('word', name+'.xml'))
            return _xml(_read(z, ent, 8 * 1024 * 1024)) if ent else ET.Element(name)
        body = part('document').find('body')
        if body is None:
            raise ValueError('没有找到 Word 正文，请检查文件格式。')
        nums, styles = part('numbering'), part('styles')
    levels, active, starts, counters = {}, {}, {}, {}
    for abstract in nums.findall('abstractNum'):
        for level in abstract.findall('lvl'):
            levels[(abstract.get('abstractNumId'), level.get('ilvl','0'))] = level
    for num in nums.findall('num'):
        numid = num.get('numId')
        active[numid] = _val(num, 'abstractNumId')
        for override in num.findall('lvlOverride'):
            starts[(numid, override.get('ilvl','0'))] = _val(override, 'startOverride', '1')
    style_nums = {n.get('styleId'): n.find('pPr/numPr') for n in styles.findall('style')}
    warnings = set()
    if any(n.tag in ('oMath', 'oMathPara', 'drawing', 'object', 'pict', 'sym', 'altChunk') for n in body.iter()):
        warnings.add(_MEDIA)
    for parent in body.iter():
        for child in list(parent):
            if child.tag in ('del','moveFrom','drawing','pict','object'):
                parent.remove(child)
    lines = []
    for p in body.iter('p'):
        line = ''.join((n.text or '') if n.tag == 't' else
                       {'br':'\n', 'cr':'\n', 'tab':'\t', 'noBreakHyphen':'-'}.get(n.tag,'') for n in p.iter())
        props = p.find('pPr/numPr')
        if props is None:
            props = style_nums.get(_val(p,'pPr/pStyle'))
        if props is not None:
            numid, level = _val(props,'numId'), _val(props,'ilvl','0')
            if numid and numid != '0':
                ref = levels.get((active.get(numid),level))
                if ref is None:
                    warnings.add('部分自动编号格式缺失，请核对题号和选项。')
                    ref = ET.Element('lvl')
                fmt = _val(ref, 'numFmt', 'decimal')
                if fmt in ('upperLetter','lowerLetter','decimal','decimalZero'):
                    key = (numid,level)
                    start = starts.get(key,_val(ref,'start','1'))
                    n = counters.get(key,int(start) if re.fullmatch(r'\d{1,5}',start) else 1)
                    counters[key] = n+1
                    if level == '0':
                        for sub in '12345678':
                            counters.pop((numid,sub),None)
                    line = _number(n,fmt) + '. ' + line
                elif fmt not in ('none','bullet'):
                    warnings.add('文档含特殊编号，请核对题号和选项。')
        lines.append(line)
    return '\n'.join(lines), sorted(warnings)


def _parse(ext, data):
    warnings = []
    if ext == '.zip':
        return _zip(data)
    if ext == '.docx':
        text, warnings = _docx(data)
    else:
        text = _text(data)
        if '\x00' in text:
            raise ValueError('文件不像纯文本，请检查文件类型。')
        if ext in ('.json', '.jsonl', '.ndjson'):
            return _structured(text, ext)
        if ext in ('.html', '.htm'):
            parser = _HTML()
            parser.feed(text)
            parser.close()
            text, warnings = ''.join(parser.lines), parser.warnings
        elif ext in ('.md', '.markdown') and re.search(r'!\[[^]\n]*\]\(|<img\b',text,re.I):
            warnings.append(_MEDIA)
    if not text.strip():
        raise ValueError('没有找到可读取的题面文字。若是图片，请先识别或粘贴文字。')
    result = split_text(text)
    result['warnings'] = warnings + result['warnings']
    return result


def parse_file(filename: str, data: bytes) -> dict:
    """Import a single paper into an editable preview. This does not dispatch questions."""
    if not data or len(data) > MAX_FILE:
        raise ValueError('文件为空或超过 16 MiB。')
    ext = PurePosixPath(filename).suffix.lower()
    if ext not in (*_FORMATS, '.zip'):
        raise ValueError('请选择 TXT、Markdown、HTML、DOCX、JSON、JSONL 或 ZIP 题面。')
    try:
        result = _parse(ext, data)
    except UnicodeError:
        raise ValueError('文字编码无法识别，请将文件另存为 UTF-8 后重试。') from None
    except json.JSONDecodeError as e:
        raise ValueError(f'JSON 格式错误，请检查第 {e.lineno} 行第 {e.colno} 列。') from None
    except (zipfile.BadZipFile, RuntimeError, zlib.error, struct.error, NotImplementedError, EOFError,
            ET.ParseError, OSError, OverflowError, AssertionError):
        raise ValueError('文件结构无效或不支持，请检查原件或改为粘贴纯文本。') from None
    if not result['items'] or len(result['items']) > MAX_QUESTIONS:
        raise ValueError('每次应包含 1 到 300 题，请检查题面或拆分后重试。')
    ids = Counter(item['id'] for item in result['items'])
    for i, item in enumerate(result['items'],1):
        if not item['q'].strip() or len(item['q']) > MAX_Q:
            raise ValueError(f'第 {i} 题为空或超过 12000 字，请检查题面。')
        try:
            display = item['id'] + item['q']
            display.encode('utf-8')
        except UnicodeEncodeError:
            raise ValueError(f'第 {i} 题包含无效字符。') from None
        if '\x00' in display or re.search(r'[\x00-\x1f]', item['id']):
            raise ValueError(f'第 {i} 题包含无效控制字符。')
        if ids[item['id']] > 1 and not any('重复' in note for note in item['warnings']):
            item['warnings'].append('题号重复，请核对。')
    if sum(len(q['q']) for q in result['items']) > 1_200_000:
        raise ValueError('题面总长度超过 120 万字，请分卷。')
    return result
