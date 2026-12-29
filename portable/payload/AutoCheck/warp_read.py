"""Recognize one unconditional scalar shared-memory load in a small CUDA subset."""
from collections import Counter
import operator
import re

_ID = r'[A-Za-z][A-Za-z0-9_]{0,31}'
_POS = r'[1-9][0-9]{0,3}'
_DECL = re.compile(rf'__shared__\s+(float|int)\s+({_ID})\s*(\[\s*({_POS})\s*\]\s*\[\s*(?:({_POS})\s*\+\s*)?({_ID})(?:\s*\+\s*({_POS}))?\s*\])\s*;')
_KERNEL = re.compile(rf'(?<![A-Za-z0-9_])template\s*<\s*int\s+({_ID})\s*>\s*__global__\s+void\s+({_ID})\s*\(([^()]*)\)\s*\{{([^{{}}]*)\}}')
_INT = r'(?:const\s+)?(?:unsigned\s+)?int\s+'
_PREFIX = re.compile(rf'(?<![A-Za-z0-9_]){_INT}{_ID}\s*=\s*[^;]*;\s*\Z')
_BRACKET = r'\s*\[\s*([^\[\]]+?)\s*\]'
_RESERVED = set(('threadIdx blockDim blockIdx gridDim warpSize int float unsigned void const '
                 'if else return while for do goto break continue switch case default auto template '
                 'class this struct sizeof new delete bool true false nullptr static volatile '
                 'short long char double signed register restrict enum extern using namespace '
                 'union public private protected try catch throw inline typename operator '
                 'and or xor not and_eq or_eq xor_eq not_eq bitand bitor compl constexpr '
                 'alignas alignof asm const_cast dynamic_cast reinterpret_cast '
                 'static_cast decltype noexcept static_assert thread_local typeid wchar_t').split())
_OP = {'+': operator.add, '-': operator.sub, '*': operator.mul, '/': operator.floordiv, '%': operator.mod}
_PREC = {'(': 0, '+': 1, '-': 1, '*': 2, '/': 2, '%': 2}
_TOKEN = re.compile(rf'(?:threadIdx|blockDim)\.[xy]|{_ID}|[0-9]+|[()+*/%-]')


def _compact(s):
    return re.sub(r'\s+', '', s)


def _expression(s, known):
    """Compile only integer arithmetic to postfix, preserving C precedence."""
    if re.search(r'\w\s+\w|\+\+|--', s):
        raise ValueError
    s = _compact(s)
    tokens = _TOKEN.findall(s)
    if ''.join(tokens) != s or len(tokens) > 64:
        raise ValueError
    out, stack, operand = [], [], True
    for tok in tokens:
        if operand:
            if tok == '(':
                stack.append(tok)
                continue
            if tok in known:
                out.append(tok)
            elif re.fullmatch(r'0|[1-9][0-9]{0,8}', tok):
                out.append(int(tok))
            else:
                raise ValueError
            operand = False
        elif tok == ')':
            while stack and stack[-1] != '(':
                out.append(stack.pop())
            if not stack:
                raise ValueError
            stack.pop()
        elif tok in _OP:
            while stack and _PREC[stack[-1]] >= _PREC[tok]:
                out.append(stack.pop())
            stack.append(tok)
            operand = True
        else:
            raise ValueError
    if operand or '(' in stack:
        raise ValueError
    return tuple(out + stack[::-1])


def _value(expr, env):
    stack = []
    for token in expr:
        if token in _OP:
            b, a = stack.pop(), stack.pop()
            v = _OP[token](a, b)
            # Do not guess at signed overflow, unsigned wrap or negative division.
            if not 0 <= v <= 0x7fffffff:
                raise ValueError
            stack.append(v)
        else:
            stack.append(token if isinstance(token, int) else env[token])
    return stack[0]


def _program(body, full):
    body = re.sub(r'\s+', ' ', body)
    decl = _DECL.search(body)
    if not decl:
        return
    ty, array, shape, rows, left, symbol, right = decl.groups()
    if left and right:
        return
    taken = _RESERVED.copy()

    def reserve(name):
        if name in taken:
            raise ValueError
        taken.add(name)
        return name

    reserve(array)
    reserve(symbol)
    params = {}
    if full:
        if symbol != full[1]:
            return
        reserve(full[2])
        for arg in full[3].split(','):
            m = re.fullmatch(rf'(const\s+)?{ty}\s*\*\s*(?:__restrict__\s+)?({_ID})', arg.strip())
            if not m:
                return
            params[reserve(m[2])] = bool(m[1])

    known = {'threadIdx.x','threadIdx.y','blockDim.x','blockDim.y',symbol}
    bindings = []
    store = src = dst = output = None
    declared = synced = False
    code = body.strip()
    if not code.endswith(';'):
        return
    statements = code[:-1].split(';')
    for st in statements[:-1]:
        st = st.strip()
        if _DECL.fullmatch(st + ';') and not declared:
            declared = True
        elif m := re.match(_INT, st):
            for item in st[m.end():].split(','):
                bind = re.fullmatch(rf'\s*({_ID})\s*=\s*(.+)', item, re.S)
                if not bind or len(bindings) >= 24:
                    return
                name = reserve(bind[1])
                bindings.append((name, _expression(bind[2], known)))
                known.add(name)
        elif declared and not store and (m := re.fullmatch(array + _BRACKET*2 + rf'\s*=\s*({_ID})' + _BRACKET, st)):
            src = m[3]
            if not full:
                reserve(src)
            store = tuple(_expression(m[k], known) for k in (1, 2, 4))
        elif store and not synced and re.fullmatch(r'__syncthreads\s*\(\s*\)', st):
            synced = True
        else:
            return
    if not declared or (store and not synced) or (full and not store):
        return
    load = re.fullmatch(rf'(?:(?:const\s+)?{ty}\s+({_ID})|({_ID})' + _BRACKET +
                        rf')\s*=\s*{array}(' + _BRACKET*2 + ')', statements[-1].strip())
    if not load:
        return
    if load[1]:
        reserve(load[1])
    else:
        dst = load[2]
        if not full:
            reserve(dst)
        output = _expression(load[3], known)
    if full and (src == dst or set(params) != ({src, dst} - {None}) or params.get(dst)):
        return
    read = tuple(_expression(load[k], known) for k in (5, 6))
    return dict(ty=ty, array=array, symbol=symbol, shape=_compact(shape), rows=int(rows),
                extra=int(left or right or 0), index=_compact(load[4]), full=bool(full),
                initialized=synced, src=src, dst=dst, bindings=bindings, store=store,
                read=read, output=output)


def read_kernel(text):
    """Return remaining prose and a checked program. A bare load in a fragment
    requires independently established initialization in the prose.
    """
    if not isinstance(text, str) or len(text)>3600 or text.count('__shared__') != 1:
        return
    if re.search(r'//|/\*|\*/|[#\\]', text):
        return
    text = re.sub(r'(?mi)^[ \t]*\x60{3}(?:cuda|cpp|c\+\+|c)?[ \t]*$', '', text)
    full = _KERNEL.search(text)
    if full:
        start, end = full.span()
        body = full[4]
    else:
        start = text.index('__shared__')
        # A fragment may put local index declarations before the array.
        while prefix := _PREFIX.search(text, 0, start):
            start = prefix.start()
        ends = list(re.finditer(r'\]\s*;', text[start:]))
        if len(ends)<2:
            return
        end = start + ends[-1].end()
        body = text[start:end]
    prose = (text[:start] + '\n' + text[end:]).strip()
    # A block dimension such as dim3(...); may legitimately occur in prose.
    if re.search(r'[{}\[\]\x60]|__|(?:\(\s*\)|\+\+|--)\s*;|'
                 r'(?<![A-Za-z0-9_])(?:if|else|for|while|switch|do|return|continue|break|goto|template|threadIdx)\b', prose):
        return
    try:
        info = _program(body, full)
        if info:
            return prose, info
    except ValueError:
        return


def evaluate(info, bx, by, warp, lanes, banks, values):
    """Check the entire block, then count distinct words per bank in one warp."""
    if not isinstance(values, (tuple,list,range)) or not 1 <= len(values) <= 256:
        return
    if any(type(n) is not int or not 0 <= n <= 9999 for n in (bx,by,warp,lanes,banks,*values)):
        return
    n = bx*by
    if not (1 <= lanes <= 128 and 1 <= banks <= 256 and (warp+1)*lanes <= n <= 1024):
        return
    try:
        widths = [info['extra']+v for v in values]
        if min(widths) <= 0:
            return
        reads = None
        # If no address depends on the symbol, verify the narrowest layout once.
        exprs = [e for _,e in info['bindings']] + list(info['read']) + list(info['store'] or ())
        varies = any(info['symbol'] in e for e in exprs + [info['output'] or ()])
        result = []
        for width, v in zip(widths, values):
            if varies or reads is None:
                reads, writes, outputs = [], set(), set()
                for t in range(n):
                    env = {'threadIdx.x':t%bx, 'threadIdx.y':t//bx, 'blockDim.x':bx,
                           'blockDim.y':by, info['symbol']:v}
                    for name, expr in info['bindings']:
                        env[name] = _value(expr, env)
                    if info['store']:
                        r,c,i = (_value(e,env) for e in info['store'])
                        if i >= n or (r,c) in writes:
                            return
                        writes.add((r,c))
                    if info['output']:
                        j = _value(info['output'],env)
                        if j >= n or j in outputs:
                            return
                        outputs.add(j)
                    reads.append(tuple(_value(e,env) for e in info['read']))
                if writes and not writes.issuperset(reads):
                    return
                limit = width if varies else min(widths)
                if any(r >= info['rows'] or c >= limit for r,c in (writes or reads)):
                    return
            words = {r*width+c for r,c in reads[warp*lanes:(warp+1)*lanes]}
            counts = Counter(a % banks for a in words)
            result.append((width,len(counts),max(counts.values())))
        return result
    except (ValueError,KeyError,IndexError,TypeError,ArithmeticError):
        return
