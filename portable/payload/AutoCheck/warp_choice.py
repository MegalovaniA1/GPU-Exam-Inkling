"""Optional one-warp shared-memory read check. No question or answer lookup."""
import re
import warp_read

WARP=r'(?:warp|线程束)'
BANK=r'(?:banks?|存储体)'
POS=r'([1-9][0-9]{0,3})'
def one(s,*patterns):
    groups=[m.groups() for p in patterns for m in re.finditer(p,s,re.I)]
    return groups[0] if len(groups)==1 else None

def roles(prose,info):
    if re.search(r'[0-9]\s+[0-9]',prose):return
    p=re.sub(r'\s+','',prose)
    # Exclude alternate models, unresolved predicates, counterfactuals and
    # scopes for which counting the touched words is not the requested value.
    if re.search(r'掩码|谓词|部分线程|奇数|偶数|奇偶|分支|活跃|退出|越界|屏蔽|仅有|仅前|只有前|前半|后半|'
                 r'不考虑bank|不计bank|不求|不必|不需要|假定改|仅限|除了|忽略.{0,5}线程|跳过|未对齐|不连续|另一个|额外约束|'
                 r'错位|扇区|字节地址|合并读|不相同的访问|不独立|别名|指向同|共享同一|同一数组|指针重叠|重叠区域|'
                 r'(?:前|后|仅|只有)\d+个?线程|半个?warp|多端口|双端口|向量|多次|多条|交叉|异或|xor|'
                 r'广播|多播|重放|事务|重排|重映射|额外偏移|右移|左移|间隔加载|跨步|假如|除外|例外|'
                 r'无法|不能|不应|不允许|不满足|不会消除|并非|未必|不一定|不可能|有冲突的|反例|'
                 r'最(?:大|少几轮)|最大值|几路|度为|冲突度|冲突次数|写入冲突|从1(?:开始)?(?:编号|计)|'
                 r'从一开始|所有warp|每个warp都|任一warp|一共几个|字节数|内存容量|不同(?:的)?数组|'
                 r'64位|8字节|宽(?:度)?(?:为|=)?8B|不足|最接近|无须|按y优先|y(?:维|方向)?变化最快',p,re.I):
        return
    block=one(p,rf'dim3(?:block)?\({POS},{POS}(?:,1)?\)',
              rf'(?:线程块(?:形状|大小|尺寸)?|blockDim)(?:为|是|=|:)\({POS},{POS}(?:,1)?\)')
    order=re.search(r'(?:threadIdx\.)?x(?:维|方向)?(?:优先|变化最快|最快变化|最先递增|最快递增)',p,re.I)
    lanes=one(p,rf'{WARP}(?:的)?(?:大小|宽度|宽|size)?(?:是|有|包含|含|为|=|:)'+POS+r'(?:个?线程|个?lane)?',
          POS+rf'个?(?:连续)?线程(?:组成|构成|划为|为)一?个?{WARP}', POS+rf'个?线程的{WARP}')
    banks=one(p,POS+rf'个?{BANK}(?!数)',rf'{BANK}(?:个数|数|数量)(?:为|=|是|:)'+POS)
    if not (block and order and lanes and banks):return
    bx,by=map(int,block); w=int(lanes[0]); b=int(banks[0])
    if not (w<=128 and b<=256 and w<=bx*by<=1024):return
    # Explicit modulo or an explicit consecutive-word mapping. No inferred
    # bank width when the given word size could change the address function.
    formula=re.findall(r'(?:mod|%|取模)(\d+)',p,re.I)
    if formula:
        if formula!=[str(b)] or not re.search(r'(?:字(?:地址|号|偏移)|word).{0,20}(?:映射|bank|%|mod)',p,re.I):return
    elif not re.search(r'(?:连续|相邻)(?:的)?(?:float|int|32位字|4字节字).{0,13}(?:连续|相邻|循环|依次).{0,8}bank|按(?:32位|4字节)?字交错|连续.{1,10}按bank循环映射',p,re.I):return
    if re.search(r'(?:bank宽度?|float占|int占)(?:为|=|一个)?(?!4字节|4B|32位)\d+(?:字节|B|位)',p,re.I):return
    if not info['initialized'] and not re.search(r'已(?:经)?初始化|初始化完成|初始化过',p):return
    if info['full'] and info['dst'] and not re.search(r'独立|不重叠|不别名|互不|不同的?数组|独立分配',p):return
    if not re.search(r'(?:标量|单个(?:float|int)).{0,9}(?:读|加载|load)|(?:读|加载|load).{0,7}标量',p,re.I):return
    if re.search(r'同时.{0,10}写|写和读|读写|写操作|写指令|全局内存读|写入时|写入的bank|读取前|转置前',p,re.I):return
    explicit=one(p,rf'{WARP}(?:编号为|号为|编号|#|=)?([0-9]{{1,4}})(?!\d|个?线程|个?lane)',
                 rf'(?:编号为|编号是)([0-9]{{1,4}})的{WARP}')
    first=re.findall(r'(?:第[1一]个?|首个)'+WARP,p,re.I)
    if explicit and not first:which=int(explicit[0])
    elif len(first)==1 and not explicit:which=0
    else:return
    if which*w+w>bx*by:return
    if re.search(r'warp从(?!0)|第[二三四五六七八九十]|第[2-9]\d*个?warp|lane(?:号|编号|为|=|#)?\d|warp\d+(?:和|与|以及|、|及|或)\d',p,re.I):return
    if not re.search(r'(?:无|没有|不发生|不存在|不产生|消除|避免).{0,12}(?:bank)?(?:冲突|conflicts?)|(?:各自|分别|两两|都).{0,6}不同的?bank',p,re.I):return
    if re.search(r'(?:不|未|无法)(?:是|能|可|可以|会|需|要求|考虑).{0,12}(?:冲突|conflict)|(?:冲突|conflict).{0,6}(?:无法|不成立|为假)',p,re.I):return
    tail=re.split(r'[。;!]',p.rstrip('。;!?\n'))[-1]
    if not re.search(r'哪|多少|应选|选用|取值|为几|应取|选出|求',tail):return
    sym=re.escape(info['symbol'])
    pad=bool(info['extra'])
    asks_pad=bool(re.search(r'(?:最少|额外|新增|增加|补|填充)(?:要|的|列数|列|量|几个|多少|填充|几|加|多少个){0,5}(?:列|float|int|个|量|多少|几)|额外填充|padding',tail,re.I))
    if pad:
        if not asks_pad and not re.search(sym,tail):return
        if re.search(r'实际(?:跨度|行宽)|(?:每行)?总(?:列数|长度)|总行宽|总跨度',tail):return
    else:
        if asks_pad or not (re.search(sym,tail) or re.search('行跨度|行宽|每行列数|pitch|stride',tail,re.I)):return
    minimal=bool(re.search(r'最小|最少|至少|尽量小',tail))
    return bx,by,which,w,b,pad,minimal

def analyze(core,code,opts):
    if not opts or not 2<=len(opts)<=8 or not all(re.fullmatch(r'(?:0|[1-9][0-9]{0,4})',v) for v in opts.values()):return
    text=core+'\n'+code
    if not re.search(r'bank|存储体',text,re.I) or text.count('__shared__')!=1:return
    values=[int(s) for s in opts.values()]
    if len(set(values))!=len(values):return
    read=warp_read.read_kernel(text)
    if not read:return
    prose,k=read
    fields=roles(prose,k)
    if not fields:return
    bx,by,warp,lanes,banks,padding,minimal=fields
    result=warp_read.evaluate(k,bx,by,warp,lanes,banks,values)
    if not result or len(result)!=len(values):return
    distinct=bool(re.search(r'不同的?\s*bank',prose,re.I))
    def meets(row):
        _,count,degree=row
        return degree==1 and (not distinct or count==lanes)
    good=[v for v,row in zip(values,result) if meets(row)]
    if not good or len(good)>1 and not minimal:return
    value=min(good)
    if minimal:
        # Do not confuse the smallest listed value with the true minimum.
        if value>128:return
        for trial in range(0 if padding else 1,value):
            smaller=warp_read.evaluate(k,bx,by,warp,lanes,banks,[trial])
            if smaller and meets(smaller[0]):return
    symbol=k['symbol']
    name='额外填充列数' if padding else '行跨度'
    target=f'warp {warp} 无冲突的'+('最小' if minimal else '')+name
    detail=[f'只计算 {k["array"]}{k["index"]} 的一次读取。线程线性编号为 {warp*lanes} 到 {(warp+1)*lanes-1}，x = 编号 % {bx}，y = 编号 // {bx}。',
            f'bank = (行下标 × 实际行宽 + 列下标) % {banks}。基址只平移 bank 编号，冲突度取同一 bank 的最大不同字数。']
    for label,v,(stride,count,degree) in zip(opts,values,result):
        detail.append(f'{label}. {symbol}={v}，行宽 {stride}，访问 {count} 个 bank，冲突度 {degree}。')
    detail.append(f'{target}为 {value}。')
    slots=dict(bx=('线程块 x 维大小',str(bx)),by=('线程块 y 维大小',str(by)),
               lanes=('每个 warp 的线程数',str(lanes)),banks=('共享内存 bank 数',str(banks)),
               warp=('题目只考察的 warp 编号，编号从 0 开始',str(warp)),
               shape=('按声明照抄共享数组的两组方括号及内容，去掉空格',k['shape']),
               index=('按原文抄写最后一次共享数组读取右侧的两组下标，含方括号，去掉空格',k['index']),
               objective=('所求为额外填充列数填 pad，行跨度填 stride，其他填 other','pad' if padding else 'stride'))
    return dict(tool='lane_banks',value=str(value),unit='',target=target,detail='\n'.join(detail),
                slots=slots,params={key:item[1] for key,item in slots.items()})
