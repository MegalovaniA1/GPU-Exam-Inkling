"""Count source-level scalar loads into two shared matrices in one CUDA tile."""
import operator
import re
import unicodedata

_NAME = r'[A-Za-z_][A-Za-z_0-9]{0,39}'
_POS = r'[1-9][0-9]{0,3}'
_OP = {'<': operator.lt, '<=': operator.le, '>': operator.gt, '>=': operator.ge,
       '==': operator.eq, '!=': operator.ne}
_RESERVED = set(('int const unsigned if else for while do return void signed float double '
                 'short long bool char auto struct class true false break continue static '
                 'threadIdx blockIdx blockDim gridDim warpSize __shared__ __syncthreads '
                 'alignas alignof and and_eq asm bitand bitor case catch compl concept '
                 'consteval constexpr constinit const_cast co_await co_return co_yield '
                 'decltype default delete dynamic_cast enum explicit export extern false '
                 'friend goto inline mutable namespace new noexcept not not_eq nullptr '
                 'operator or or_eq private protected public register reinterpret_cast '
                 'requires sizeof static_assert static_cast switch template this thread_local '
                 'throw try typedef typeid typename union using virtual volatile wchar_t '
                 'xor xor_eq char8_t char16_t char32_t').split())


def _require(ok):
    if not ok:
        raise ValueError


class _Snippet:
    """A closed grammar. Never execute the supplied source or ignore unknown tokens."""

    def __init__(self, src):
        tokens = re.findall(r'[a-zA-Z_]\w*|[0-9]+|<=|>=|==|!=|&&|\+\+|\+=|\S', src, re.ASCII)
        self.tokens = iter(tokens)
        self.peek = next(self.tokens, '')
        self.used = _RESERVED.copy()
        self.axis = {}
        self.shape = {}
        self.loads = {}

    def take(self, *choices):
        token = self.peek
        _require(token and (not choices or token in choices))
        self.peek = next(self.tokens, '')
        return token

    def accept(self, token):
        if self.peek != token:
            return False
        self.take()
        return True

    def name(self):
        name = self.take()
        _require(re.fullmatch(_NAME, name) and name not in self.used and
                 '__' not in name and not re.match(r'_[A-Z]', name))
        self.used.add(name)
        return name

    def number(self, zero=False):
        v = self.take()
        _require((zero and v == '0') or re.fullmatch(_POS, v))
        return int(v)

    def pair(self, parser):
        self.take('[')
        a = parser()
        self.take(']')
        self.take('[')
        b = parser()
        self.take(']')
        return a, b

    def coordinate(self):
        if self.accept('threadIdx'):
            self.take('.')
            return 'threadIdx.' + self.take('x', 'y')
        return self.take(*self.axis.values())

    def declarations(self):
        while self.accept('__shared__'):
            self.take('float', 'double', 'int')
            while True:
                key = self.name()
                self.shape[key] = self.pair(self.number)
                if not self.accept(','):
                    break
            self.take(';')
        _require(len(self.shape) == 2)
        while self.peek in ('const', 'int', 'unsigned'):
            self.accept('const')
            self.accept('unsigned')
            self.take('int')
            while True:
                alias = self.name()
                self.take('=')
                self.take('threadIdx')
                self.take('.')
                axis = self.take('x', 'y')
                _require(axis not in self.axis)
                self.axis[axis] = alias
                if not self.accept(','):
                    break
            self.take(';')
        for axis in ('x', 'y'):
            self.axis.setdefault(axis, 'threadIdx.' + axis)
        self.yx = self.axis['y'], self.axis['x']

    def term(self):
        return self.number(zero=True) if self.peek.isdigit() else self.coordinate()

    def load(self):
        predicates = []
        guard = ''
        braces = False
        if self.accept('if'):
            self.take('(')
            while True:
                wrapped = self.accept('(')
                left = self.term()
                op = self.take(*_OP)
                right = self.term()
                _require(isinstance(left, int) != isinstance(right, int))
                predicates.append((left, op, right))
                raw = f'{left}{op}{right}'
                if wrapped:
                    self.take(')')
                    raw = '(' + raw + ')'
                guard += raw
                if not self.accept('&&'):
                    break
                guard += '&&'
            self.take(')')
            braces = self.accept('{')
        dest = self.take(*self.shape)
        _require(dest not in self.loads and self.pair(self.coordinate) == self.yx)
        self.take('=')
        src = self.name()
        _require(self.pair(self.coordinate) == self.yx)
        self.take(';')
        if braces:
            self.take('}')
        self.loads[dest] = (src, guard, predicates)

    def loop(self):
        self.take('__syncthreads')
        self.take('(')
        self.take(')')
        self.take(';')
        self.take('for')
        self.take('(')
        self.take('int')
        k = self.name()
        self.take('=')
        self.take('0')
        self.take(';')
        self.take(k)
        op = self.take('<', '<=')
        depth = self.number(zero=True) + int(op == '<=')
        self.take(';')
        if self.accept('++'):
            self.take(k)
        else:
            self.take(k)
            self.take('++')
        self.take(')')
        braces = self.accept('{')
        self.name()  # scalar accumulator
        self.take('+=')
        axes = {}
        for i in range(2):
            if i:
                self.take('*')
            dest = self.take(*self.shape)
            ix = self.pair(lambda: self.take(k) if self.peek == k else self.coordinate())
            axes[ix] = dest
        self.take(';')
        if braces:
            self.take('}')
        _require(not self.peek)
        y, x = self.yx
        a, b = axes[(y, k)], axes[(k, x)]
        _require(a != b)
        return depth, a, b

    def count(self, bx, by, depth, a, b):
        # For [y][x] stores each cell has one possible writer. Check all
        # consumers using the product of their index ranges, without an
        # O(threads * depth) inner loop. Padding cells can also be loaded.
        _require(0 < depth <= min(bx, by))
        total = 0
        lines = [f'线程块 {bx}×{by}，逐线程检查同步之前的两条加载语句。']
        for dest, (src, guard, predicates) in self.loads.items():
            rows, cols = self.shape[dest]
            needed = (by, depth) if dest == a else (depth, bx)
            hits = 0
            for y in range(by):
                for x in range(bx):
                    env = {'threadIdx.x': x, 'threadIdx.y': y, self.axis['x']: x, self.axis['y']: y}
                    read = all(_OP[op](env.get(lhs, lhs), env.get(rhs, rhs))
                               for lhs, op, rhs in predicates)
                    if read:
                        _require(y < rows and x < cols)
                        hits += 1
                    else:
                        _require(y >= needed[0] or x >= needed[1])
            total += hits
            label = '满足 ' + guard + ' 的线程' if guard else '所有线程'
            lines.append(f'{label}各读 {src} 一个标量，共 {hits} 个。')
        lines.append(f'乘加循环只读共享数组 {a}、{b}。本分片共从全局内存读取 {total} 个标量。')
        return total, '\n'.join(lines)


def _question(text, snippet):
    """Consume each clause once. Unknown qualifiers make the scope uncertain."""
    _require(not re.search(r'\d\s+\d', text))
    text = re.sub(r'\s+', '', text)
    text = re.sub(r'^(?:【单选题?】|\[单选题?\]|单选题?[:.、])', '', text)
    y, x = map(re.escape, snippet.yx)
    p, q = (re.escape(z[0]) for z in snippet.loads.values())
    pair = rf'(?:{p}(?:、|和|与|及|,){q}|{q}(?:、|和|与|及|,){p})'
    tile = r'(?:[Kk](?:维|方向|维度)?的?)?(?:分片|切片|分块|tile)'
    one = rf'(?:这一个|这个|单个|单一|一个|1个|本|该|此){tile}'
    loc = rf'(?:在?{one}(?:中|内|里)?)'
    digit = rf'({_POS})'
    size = rf'(?:dim3)?\({digit},{digit}(?:,1)?\)'
    total = r'(?:标量(?:元素)?|元素)(?:的)?(?:总数|总个数|个数|数量|总量)(?:是|为|有|等于)?多少'
    load = r'(?:读取|读入|加载|读)'
    roles = {
        'intro':r'(?:请)?(?:阅读|读|分析|考虑|考察|看)?(?:以下|下列|下面|如下)?(?:的)?(?:CUDA)?'
                r'(?:分块(?:矩阵)?乘法|矩阵分块乘法|矩阵乘法|分块矩阵乘|矩阵乘|GEMM)(?:的)?(?:代码)?(?:片段|代码|程序)?',
        'shape':rf'(?:CUDA)?(?:线程块|块|blockDim|block)(?:的)?(?:形状|大小|尺寸|维度)?(?:为|是|=|:)?{size}',
        'output':rf'每个?线程(?:负责)?(?:计算|算|产生)(?:一个|1个)(?:输出(?:元素)?|({_NAME})\[{y}\]\[{x}\])',
        'boundary':r'(?:没有|无|不涉及|忽略|不考虑)(?:边界|越界)(?:情况|判断|问题|处理)?(?:(?:或|与|和|及)跨块共享)?|(?:所有)?线程均有效',
        'sharing':r'(?:没有|无|不涉及|忽略|不考虑)跨块共享',
        'scope':rf'(?:(?:以下|下列|下面|这段|该段|所示)?(?:代码|片段|程序)(?:片段)?)?(?:只|仅)?'
                rf'(?:是|为|表示|对应|涉及|考虑|计算|统计|分析|处理)?{one}',
        'goal':rf'(?:请问|问|求)?({loc})?(?:该线程块|该块|每个线程块)?(?:实际|一共|共|总共|合计){{0,2}}'
               rf'从全局(?:内存|存储器)(?:中)?(?:实际|一共|共|总共|合计){{0,2}}{load}(?:了)?(?:矩阵|数组)?'
               rf'(?:{pair})?的?(?:{total}|(?:总共|共|一共)?多少个?(?:标量(?:元素)?|元素))',
        'rule':rf'(?:只|仅)?(?:按照|按|以)(?:源代码|源码|源程序)(?:中|中的|层面|的)?'
               rf'(?:{load}(?:标量|元素)(?:的)?次数|(?:标量|元素){load}次数|{load}次数)?(?:来|为准|为单位)?(?:计算|统计|计数|计)?',
        'ignore':r'(?:不计|忽略|不考虑|不计入)(?:缓存|cache)(?:及|和|与|、|,)(?:编译器?优化)',
        'lead':r'(?:代码|代码片段|程序)如下|(?:如下|以下|下列|下面)(?:的)?(?:CUDA)?代码(?:片段)?',
    }
    seen = {}
    text = text.strip('。.,;:?、')
    while text:
        for key, pat in roles.items():
            match = re.match(r'(?:假设|设|已知)?' + '(?:' + pat + r')(?=$|[。.,;:?、])', text)
            if match:
                _require(key not in seen)
                seen[key] = match.groups()
                text = text[match.end():].lstrip('。.,;:?、')
                break
        else:
            raise ValueError
    _require({'shape', 'boundary', 'goal', 'rule'} <= seen.keys())
    _require('scope' in seen or seen['goal'][0])
    if 'output' in seen and seen['output'][0]:
        _require(seen['output'][0] not in snippet.used)
    bx, by = map(int, seen['shape'])
    _require(bx * by <= 1024)
    return bx, by


def analyze(core, code, opts):
    if not isinstance(core, str) or not isinstance(code, str) or len(core) + len(code) > 3600:
        return
    if not isinstance(opts, dict) or not 2 <= len(opts) <= 8 or set(opts) != set('ABCDEFGH'[:len(opts)]):
        return
    # This guards the input format only. The count and slots never read choices.
    choices = [re.fullmatch(r'(0|[1-9][0-9]{0,5})[ \t]*(个?)', v) for v in opts.values() if isinstance(v, str)]
    if len(choices) != len(opts) or not all(choices):
        return
    if len({m[2] for m in choices}) != 1 or len({m[1] for m in choices}) != len(choices):
        return
    text = core + '\n' + code
    if '__shared__' not in text or re.search(r'[⁰¹²³⁴⁵⁶⁷⁸⁹₀-₉①-⑳]', text):
        return
    text = text.strip()
    text = re.sub(r'(?mi)^[ \t]*\x60{3}(?:cuda|cpp|c\+\+|c)?[ \t]*\r?$', '', text)
    start = text.index('__shared__')
    end = max(text.rfind(';'), text.rfind('}')) + 1
    if end <= start or not text[start:end].isascii():
        return
    try:
        s = _Snippet(text[start:end])
        s.declarations()
        s.load()
        s.load()
        loop = s.loop()
        prose = unicodedata.normalize('NFKC', text[:start] + ',' + text[end:])
        bx, by = _question(prose, s)
        value, detail = s.count(bx, by, *loop)
    except (ValueError, KeyError):
        return
    slots = {
        'bx': ('线程块形状的第一个数', str(bx)),
        'by': ('线程块形状的第二个数', str(by)),
        'x': ('绑定到 threadIdx.x 的变量名，直接使用则填 threadIdx.x', s.axis['x']),
        'y': ('绑定到 threadIdx.y 的变量名，直接使用则填 threadIdx.y', s.axis['y']),
    }
    for i, (_, guard, _) in enumerate(s.loads.values(), 1):
        slots[f'guard{i}'] = (f'第{i}条从全局到共享的赋值语句的 if 括号内条件，照抄去空格，无条件填无', guard or '无')
    slots.update(scope=('计数范围，填单分片、全矩阵或其他', '单分片'),
                 objective=('所求量，填全局标量读取总数、共享读取数、事务数、字节数或其他', '全局标量读取总数'))
    return dict(tool='tile_rectangle', value=str(value), unit='个', target='单块单分片按源码从全局内存读取的标量总数',
                detail=detail, params={k: v[1] for k, v in slots.items()}, slots=slots)
