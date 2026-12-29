"""Check a numeric choice of row stride for one explicitly scoped CUDA load."""
from collections import Counter
import re
import unicodedata

POS = r'[1-9][0-9]{0,3}'
ID = r'[A-Za-z][A-Za-z0-9_]{0,31}'
DECL = re.compile(rf'__shared__\s+(float|int)\s+({ID})\s*\[\s*({POS})\s*\]\s*\[\s*({ID})\s*\]\s*;')
SIZE = r'(?:32位|4(?:字节|B))'
CONST = r'编译(?:期|时)常(?:量|数)'
WARP = r'(?:(?i:warp)|线程束)'
BANK = r'(?i:bank)'
SHARED = r'共享(?:内存|数组|存储器?)'
CONFLICT = rf'(?:{BANK}(?:冲突|(?i:conflicts?))|冲突)'


def _conditions(text, ty, symbol):
    """Consume independent constraints in any order. Never skip unknown text."""
    if re.search(r'[0-9]\s+[0-9]',text):
        return
    text = re.sub(r'\s+','',text).strip('。.,;:?、')
    block = r'(?:线程块|(?i:block(?:dim)?))'
    dim = rf'(?:dim3)?\(({POS}),({POS})(?:,1)?\)'
    first = rf'(?:(?:第[一1]个?|首个){WARP}|{WARP}(?:号|编号)?=?0)'
    access = r'(?:(?:这次|本次|该|此次)(?:读取|读操作|读指令|读)的?)?'
    count = r'(?:为|有|含|包含|是|共|=|:)'
    units = r'个?(?:线程|lane)'
    ask = rf'(?:哪(?:个|一个|种)(?:{CONST})?{symbol}|{symbol}取哪(?:个|一个)值(?:时)?)'
    roles = {
        'shape':rf'(?:CUDA)?(?:转置|矩阵转置)?(?:核函数|内核)?'
                rf'(?:{block}(?:大小|尺寸|维度|blockDim)?(?:为|是|=|:)?{dim}|(?:仅|只)?启动(?:一个|1个){dim}的?{block}|dim3block\(({POS}),({POS})(?:,1)?\))',
        'order':r'(?:线程(?:按|以))?(?:threadIdx\.)?x(?:维|方向)?(?:优先|变化最快|最快变化|最快递增)(?:的顺序组成|组成|递增|排列)?',
        'lanes':rf'(?:(?:每个?)?{WARP}的?(?:大小|宽度|(?i:size))?{count}({POS})(?:{units})?|({POS}){units}的?{WARP})',
        'banks':rf'(?:(已初始化的)?{SHARED}的?)?(?:{BANK}(?:个数|数|数量){count}({POS})个?|(?:{count}|分为)?({POS})个?{BANK}s?)',
        'mapping':rf'(?:连续|相邻)的?({SIZE}的?字|{ty})(?:(?:依次|循环)?映射(?:到|至)(?:连续|相邻)的?{BANK}(?:并循环)?|按{BANK}循环映射)',
        'interleave':r'按(?:32位|4字节)?字交错(?:映射)?',
        'width':rf'(?:每个?)?{BANK}宽度?(?:为|是|=|:)?{SIZE}',
        'size':rf'{ty}(?:占用|占|为|是|=){SIZE}',
        'constant':rf'(?:下面|其中)?{symbol}(?:是|为){CONST}',
        'init':rf'{SHARED}已(?:经)?初始化',
        'scope':rf'(?:只|仅)?(?:看|考虑|分析|考察|统计|关注|针对)(?:(?:线程)?块内的?)?{first}'
                rf'(在最后一行执行的|对(?:下面|该)?(?:共享)?数组的|执行的|的)'
                r'(?:单条|一次|一条)?(?:共享内存)?标量(?:共享内存)?读(?:取指令|取|指令|操作)?',
        'goal':rf'(?:请问|请|问)?(?:以下|下列)?(?:选择|选)?{ask}(?:能|可以|可|能够)'
               rf'(?:(?:消除|避免){access}{CONFLICT}|(?:让|使|使得){access}(?:无|没有|不发生|不产生){CONFLICT})',
        'intro':r'(?:如下|以下|下列|下面)(?:的)?(?:CUDA)?代码(?:片段)?|(?:代码|程序)(?:片段)?如下',
    }
    found = {}
    while text:
        for key, pattern in roles.items():
            m = re.match(r'(?:设|已知|假设|且|并且)?'+pattern+r'[。.,;:?、]*',text)
            if m:
                if key in found:
                    return
                found[key] = m.groups()
                text = text[m.end():]
                break
        else:
            return
    if not {'shape','order','lanes','banks','scope','goal'} <= found.keys():
        return
    if 'mapping' in found:
        if 'interleave' in found or (found['mapping'][0]!=ty and 'size' not in found):
            return
    elif not {'width','interleave'} <= found.keys():
        return
    bx,by = [int(v) for v in found['shape'] if v]
    lanes = int(found['lanes'][0] or found['lanes'][1])
    banks = int(found['banks'][1] or found['banks'][2])
    initialized = bool(found['banks'][0]) or 'init' in found
    if lanes <= bx*by <= 1024:
        return bx,by,lanes,banks,initialized,found['scope'][0].startswith('在')


def _indices(src, ty, array, symbol, bx, by, initialized, last):
    """Direct coordinates or the two exact x/y bindings. No alias inference."""
    used = {'threadIdx','x','y','int','float','__syncthreads'}
    if not src.endswith(';') or symbol==array or {array,symbol} & used:
        return
    used.update((array,symbol))
    itype = r'(?:const\s+)?(?:unsigned\s+)?int\s+'
    binding = re.match(rf'{itype}({ID})\s*=\s*threadIdx\.x\s*(?:,\s*|;\s*{itype})({ID})\s*=\s*threadIdx\.y\s*;',src)
    x,y = binding.groups() if binding else ('threadIdx.x','threadIdx.y')
    if binding:
        if x==y or x=='y' or y=='x' or ({x,y} & (used-{'x','y'})):
            return
        used.update((x,y))
    plain,transposed = f'[{y}][{x}]',f'[{x}][{y}]'
    linear = re.escape(f'[{y}*{bx}+{x}]')
    if binding:
        src = src[binding.end():]
    parts = src[:-1].split(';')
    load = parts.pop().strip()
    local = re.match(r'(?:const\s+)?'+ty+r'\s+',load)
    if local:
        load = load[local.end():]
    if re.search(r'\w\s+\w',';'.join(parts+[load])):
        return
    # An optional producer must cover the read domain, with a full barrier
    # before the final load. Never pool banks from these two instructions.
    if parts:
        if not last or initialized:
            return
        store = re.fullmatch(rf'{array}{re.escape(plain)}=({ID}){linear};__syncthreads\(\)',
                             re.sub(r'\s+','',';'.join(parts)))
        if not store or store[1] in used:
            return
        used.add(store[1])
    lhs = rf'({ID})' if local else rf'({ID}){linear}'
    m = re.fullmatch(rf'{lhs}={array}(\[.+\])',re.sub(r'\s+','',load))
    if not m or m[1] in used or m[2] not in (plain,transposed):
        return
    if parts and m[2]==transposed and bx!=by:
        return
    return m[2],m[2]==transposed


def analyze(core,code,opts):
    if not isinstance(core,str) or not isinstance(code,str) or len(core)+len(code)>3600:
        return
    if not isinstance(opts,dict) or not 2<=len(opts)<=8 or set(opts)!=set('ABCDEFGH'[:len(opts)]):
        return
    if not all(isinstance(v,str) and re.fullmatch(POS,v) for v in opts.values()) or len(set(opts.values()))!=len(opts):
        return
    text = unicodedata.normalize('NFKC',core+'\n'+code).strip()
    text = re.sub(r'(?mi)^[ \t]*\x60{3}(?:cuda|cpp|c\+\+|c)?[ \t]*$', '', text)
    if 'bank' not in text.lower() or text.count('__shared__')!=1:
        return
    decl = DECL.search(text)
    if not decl:
        return
    ty,array,rows,symbol = decl.groups()
    # The question can precede or follow the snippet. A semicolon in the
    # following prose is not the end of the shared-memory load.
    ends = list(re.finditer(r'\]\s*;',text))
    if len(ends)<2:
        return
    end = ends[-1].end()
    roles = _conditions(text[:decl.start()]+','+text[end:],ty,symbol)
    if not roles:
        return
    bx,by,lanes,banks,initialized,last = roles
    read = _indices(text[decl.end():end].strip(),ty,array,symbol,bx,by,initialized,last)
    if not read:
        return
    index,transpose = read
    height,width = (bx,by) if transpose else (by,bx)
    if int(rows)<height or min(map(int,opts.values()))<width:
        return
    coords = [(i%bx,i//bx) for i in range(lanes)]
    if not transpose:
        coords = [(y,x) for x,y in coords]
    lines = [f'首个 warp 的 lane i 从 0 到 {lanes-1}，x = i % {bx}，y = i // {bx}。',
             f'读 {array}{index}，字偏移 = 行下标 × {symbol} + 列下标。按字偏移 mod {banks} 分组，基址只平移 bank 编号。']
    good = []
    for label,v in opts.items():
        # Each (row,col) is distinct and in bounds, hence no broadcast.
        stride = int(v)
        counts = Counter((row*stride+col)%banks for row,col in coords)
        degree = max(counts.values())
        lines.append(f'{label}. {symbol}={v}，访问 {len(counts)} 个 bank，单个 bank 最大不同字数为 {degree}。')
        if degree==1:
            good.append(v)
    if len(good)!=1:
        return
    lines.append(f'只有 {symbol}={good[0]} 时每个 bank 至多读一个字，无冲突。')
    slots = {
        'bx':('线程块 dim3 的第一个数',str(bx)),
        'by':('线程块 dim3 的第二个数',str(by)),
        'lanes':('一个 warp 的线程数',str(lanes)),
        'banks':('共享内存 bank 数',str(banks)),
        'shape':('共享数组声明的两组方括号及内容，去空格',f'[{rows}][{symbol}]'),
        'index':('共享数组读操作右侧的两组方括号及内容，照抄去空格',index),
        'objective':('求无冲突的行跨度填 stride，求新增列数填 pad，其他填 other','stride'),
    }
    return dict(tool='lane_banks',value=good[0],unit='',target=f'首个 warp 标量读无冲突的行跨度 {symbol}',
                detail='\n'.join(lines),params={k:v[1] for k,v in slots.items()},slots=slots)
