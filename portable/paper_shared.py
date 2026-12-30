"""Shared code in a paper stays visible in q. Never fetch or execute a program."""
from __future__ import annotations

from dataclasses import dataclass
import re

# These are evidence for a *group*, not a vocabulary of test questions.
_LEAD = re.compile(
    r'^[（(][一二三四五六七八九十]+[）)]|^(?:共享|共用|公共)(?:程序|代码|材料|题干)|'
    r'(?:以下|下列|下面|如下|阅读|给定|考虑|观察|分析|参照).{0,45}(?:程序|函数|代码|算子|kernel)|'
    r'(?:程序|函数|代码|算子|kernel).{0,10}(?:如下|如下所示|见下)|'
    r'(?:read|consider|given|following|use|refer to).{0,50}\b(?:program|kernel|code|function)\b',re.I)
_SIGNATURE = re.compile(
    r'(?m)^[ \t]*(?:(?:__\w+__|extern|static|inline|constexpr|const|unsigned|long|short|'
    r'void|int|float|bool|double|char|size_t|auto|def|function|kernel|[a-zA-Z_]\w*_t)\b[ \t*&]+){1,12}'
    r'([a-zA-Z_]\w*)[ \t]*\(')
# A signature can also be printed on a separate line from its return type.
_DEFINITION = re.compile(r'(?m)^[ \t]*([a-zA-Z_]\w*)[ \t]*\([^(){};]{0,600}\)\s*\{')
_CONTROL = {'if','else','for','do','while','switch','return','sizeof'}
_PC = re.compile(r'(?<![a-zA-Z0-9_])PC\s*(?:[=＝:：]|为)\s*([a-zA-Z0-9_]+)',re.I)
_WORD = re.compile(r'[a-zA-Z_][a-zA-Z0-9_]*')
_CALL = re.compile(r'(?<![a-zA-Z0-9_])([a-zA-Z_][a-zA-Z0-9_]*)[ \t]*\(')
_FIELD = r'(?<![a-zA-Z0-9_])([a-zA-Z_][a-zA-Z0-9_]*\.[a-zA-Z_][a-zA-Z0-9_]*)'
_MEMBERS = re.compile(_FIELD)
_GIVEN = re.compile(_FIELD + r'\s*(?:==?|＝|为|取)\s*[+\-]?\d')
_CODE = re.compile(r'(?m)^[ \t]*(?:#\s*(?:include|define)|__\w+__\s|(?:if|for|while)\s*\(|'
                   r'(?:[A-Za-z_]\w*[ \t*&]+){0,5}[a-zA-Z_]\w*(?:\[[^;\n]*?\])?[ \t]*=[^=].*;|[{}])')
_OPTION = re.compile(r'(?m)^[ \t]*[A-HＡ-Ｈ][.、．:：)）]\s*')
_BREAK = re.compile(r'(?:另(?:一|外一|有一)|新的|不同的|更换|换用)\s*(?:段|个|份)?\s*(?:CUDA\s*)?'
                    r'(?:代码|核?函数|程序|内核|kernel|算子)|独立题|与上题无关|'
                    r'\b(?:another|different|new) (?:CUDA )?(?:code|kernel|program|function)\b',re.I)
_REFERENCE = re.compile(
    r'(?:上(?:述|面|文)|以上|这段|前述|该|此|本|同一|给定的)\s*(?:段|个|份)?\s*(?:CUDA\s*)?'
    r'(?:代码|核?函数|程序|内核|kernel|算子)|'
    r'\b(?:above|this|the same|previous|given|preceding) (?:CUDA )?(?:code|kernel|program|function)\b',re.I)
_COUNT = re.compile(r'(?:回答|完成|共用|供)\s*(?:下列|以下|下面|接下来)?\s*(\d{1,3}|[一二两三四五六七八九十])\s*(?:道|个)?小?题'
                    r'|\b(?:the )?(?:following|next)\s+(\d{1,3})\s+questions?\b',re.I)
_NUMBER = re.compile(r'([A-Z]*)(\d{1,4})')
_REVIEW = '请核对共用代码和适用范围，可点「共用代码」调整。'


def prefix_lines(q, n):
    """The optional boundary is display metadata, never a second source of text."""
    if type(n) is not int or n<=0 or n>q.count('\n'):
        return 0
    parts=q.split('\n',n)
    return n if any(s.strip() for s in parts[:-1]) and parts[-1].strip() else 0


def _names(text):
    return (set(_SIGNATURE.findall(text)) | set(_DEFINITION.findall(text))) - _CONTROL


def _program(text):
    return bool(_names(text) or _CODE.search(text) and (';' in text or '{' in text or '}' in text))


def _lead(line):
    return (not re.search(r'[?？]',line) and bool(_LEAD.search(line.strip()[:240])))


def between(lines, options, next_stem):
    """Separate a new introduction after an earlier question, before the next ID."""
    if len(lines)<2:
        return 0
    after=1
    if options:
        for j in range(len(lines)-1, -1, -1):
            if _OPTION.match(lines[j]):
                after=j+1
                break
    # An ordinary code listing inside an option or an unfinished question is
    # not the beginning of a new group.
    if options and (len(options)<2 or after<=1 or not _OPTION.sub('',lines[after-1],count=1).strip()):
        return 0
    for i in range(after,len(lines)):
        # Without options, a question can introduce its own program after
        # the question mark. Require a distinct group heading to move it.
        if not options and not re.match(r'^(?:[（(][一二三四五六七八九十]+[）)]|(?:共用|公共|共享)(?:代码|程序|材料|题干))',lines[i].strip()):
            continue
        if _lead(lines[i]):
            return i if _program('\n'.join(lines[i:])) else 0
    # A bare function immediately after a completed option set needs an
    # explicit reference in the *next* stem. Otherwise leave the option alone.
    if options and after<len(lines) and next_stem:
        tail='\n'.join(lines[after:])
        if (_CODE.match(tail) or _SIGNATURE.match(tail) or _DEFINITION.match(tail)):
            if _names(tail) & set(_WORD.findall(_OPTION.split(next_stem,1)[0])):
                return after
    return 0


def numbered_prefix(q):
    """A numbered first question can introduce a complete listing before its stem."""
    stem=_OPTION.split(q,1)[0]
    lines=stem.splitlines()
    if len(lines)<2 or not _program(stem):
        return ''
    # Require an introduction or a function definition, and a distinct local
    # question *after* the code. Never carry the first question or its options.
    if not (_lead(lines[0]) or _names(stem)):
        return ''
    for pos in range(len(lines)-2,-1,-1):
        if re.search(r'[};]\s*(?://.*)?$',lines[pos]):
            prefix='\n'.join(lines[:pos+1])
            if (not re.search('[?？]',prefix) and _program(prefix)
                    and re.search(r'[?？]|求|判断|哪|多少|计算|指出|解释', '\n'.join(lines[pos+1:]))):
                return prefix
            break
    return ''


@dataclass
class Program:
    names: set
    labels: set
    members: set
    count: int

    @classmethod
    def identify(cls,text):
        if not text or not _program(text):
            return None
        # Do not turn a cover instruction for the whole exam into a scope.
        intro='\n'.join(line for line in text[:500].splitlines()
                         if not re.search(r'全卷|本卷|试卷|考试|exam\b',line,re.I))
        count=_COUNT.search(intro)
        size=(count[1] or count[2]).replace('两','二') if count else '0'
        size=int(size) if size.isdecimal() else '零一二三四五六七八九十'.index(size)
        return cls(_names(text), set(_PC.findall(text)),set(_MEMBERS.findall(text)),size)

    def applies(self,stem,established):
        # Never infer a reference from an answer choice, or from an unrelated
        # program sharing common syntax such as threadIdx.x.
        if _BREAK.search(stem) or _names(stem) or re.search(r'__global__|\{[^{}]*;[^{}]*\}',stem):
            return False
        if self.count:
            return True
        if self.names & set(_WORD.findall(stem)):
            return True
        if self.names and any(name not in _CONTROL and not name.startswith('__')
                              for name in _CALL.findall(stem)):
            return False
        refs=set(_PC.findall(stem))
        if refs:
            return refs <= self.labels
        # A follow-up can supply concrete values for multiple fields used by
        # an established group. A common identifier or a lone index is weak.
        if established and not _program(stem):
            given=set(_GIVEN.findall(stem))
            if len(given)>=2 and given<=self.members:
                return True
        return bool(_REFERENCE.search(stem))


def distribute(items, starts, boundaries, warn, check):
    """Attach only to consecutive, supported questions within a single section."""
    total=sum(len(row['q']) for row in items)
    for i,row in enumerate(items):
        if row.get('shared_lines'):
            continue
        prefix=starts.get(i)
        explicit_intro=bool(prefix)
        if not prefix:
            prefix=numbered_prefix(row['q'])
        source=Program.identify(prefix)
        prev=_NUMBER.fullmatch(row['id'])
        if not source or not prev or not row['q'].startswith(prefix+'\n'):
            continue
        n=prefix.count('\n')+1
        if not prefix_lines(row['q'],n):
            continue
        end=i+1
        for j in range(i+1,len(items)):
            target=items[j]
            if j in boundaries or j in starts or target.get('shared_lines'):
                break
            here=_NUMBER.fullmatch(target['id'])
            if not here or here[1]!=prev[1] or int(here[2])!=int(prev[2])+1:
                break
            if source.count and j-i>=source.count:
                break
            body=target['q']
            stem=_OPTION.split(body,1)[0]
            if not stem.strip() or '\n'+prefix+'\n' in '\n'+body+'\n':
                break
            if not source.applies(stem, j-i>=2):
                break
            added=len(prefix)+1
            check(len(body)+added,total+added)
            target['q']=prefix+'\n'+body
            target['shared_lines']=n
            total+=added
            prev=here
            end=j+1
        if explicit_intro or end>i+1:
            row['shared_lines']=n
            warn(_REVIEW)
        if source.count and end-i<source.count:
            warn('共用代码标注的小题数与连续题号不符，请核对范围。')
