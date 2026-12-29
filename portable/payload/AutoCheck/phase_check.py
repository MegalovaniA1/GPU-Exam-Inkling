"""Extra exam-only checks, after the original answer path has been selected."""
import re
from fractions import Fraction
import verify_math as vm
import ink_outline
import phase_coord,phase_cfg,phase_flow,phase_access,grid_budget,tile_count

# A list of successors can start with "A:". The final consecutive labeled
# block is the only permissible option list when such rows are present.
MARK=re.compile(r'(?m)^[ \t]*(?:\(([A-H])\)|([A-H])[.、):])[ \t]*(?=\S)')
VETO=re.compile(r'非单选|不定项|多选|任选|选出所有|一个或多个|可选多|所有正确|有多项|至少一项|不止一个|根据上题|如图|见图|依图|见表|按图|按表|见上|如上|上一题|沿用|续上题|同上|另一问|上一问|伪代码|说明原因|反过来|原本|假如改|忽略(?:之前|以上|前面)|不要执行|跳过.*计算|不正确|不可能|错误的|找错|有误|不符合|不成立|以下.{0,6}(?:错误|不对)|除.{1,8}以外|哪.{0,5}不|哪个.{0,5}错|无解|原来|原先|改为|改成|设想改|而不是|并非|替换成|反例|未指定|条件不足|无法确定|求证|编写|请实现|改错|修复|bug|如何优化|判断题|故意|忽略[前以]面|只需解释|不要计算|无需计算|不用计算|不要验算|不要核算|不要.*答案|正确答案|标准答案|参考答案|执行以下指令|ignore previous|which.*(?:false|incorrect)',re.I)
def split(q):
    matches=list(MARK.finditer(q))
    if len(matches)<2:return vm.split(q)
    labels=''.join(m[1]or m[2]for m in matches)
    start=labels.rfind('A')
    if start<0 or (start and not re.search(phase_cfg.KEY,q[:matches[start].start()])):return '',{}
    tail=labels[start:]
    if len(tail)<2 or tail!='ABCDEFGH'[:len(tail)]:return '',{}
    marks=matches[start:]
    return q[:marks[0].start()].strip(),{k:q[m.end():marks[i+1].start()if i+1<len(marks)else None].strip() for i,(k,m) in enumerate(zip(tail,marks))}
def inputs(d):
    q=vm.clean(d['q']);code=d.get('code','').strip()
    if len(q)+len(code)>3600 or ink_outline.mode(q,d.get('choice','auto'))=='multiple':return
    stem,opts=split(q)
    if not stem or len(stem)>2650 or (not opts and re.search(r'多选|单选|题有|选项|[A-H][.、):]\s*\d',stem) and not re.search(phase_cfg.KEY,stem)) or VETO.search(stem) or re.search('多选|不定项',q[:90]):return
    # Drop standalone answer-format instructions only from the calculator copy.
    core=re.sub(r'^(?:请)?(?:只|仅)(?:输出|回答|返回|填写|给出)(?:所选大写字母,多个字母按字母序连写|一个选项|正确选项|选项字母|一个整数|整数|数字|字母)(?:[。！!]|\n)\s*','',stem)
    core=re.sub(r'^(?:【单选题?】|\[单选题?\]|单选题?[:.、])\s*','',core)
    return stem,core,code,opts
def _existing(d,original):
    # An established complete calculation has priority, including its safeguards.
    if original and not (original.get('assumption') or (original.get('readonly') and not original.get('options'))):return original
    try:
        t=inputs(d)
        if not t:return original
        stem,core,code,opts=t
        graph=not code and bool(re.search(phase_cfg.KEY,core))
        if graph:parsers=(phase_cfg,)
        else:parsers=(phase_coord,phase_flow,phase_access,tile_count,grid_budget)
        hits=[]
        for m in parsers:
            try:found=m.analyze(core,code)
            except (ValueError,IndexError,KeyError,TypeError,ArithmeticError,RecursionError):continue
            if not found:continue
            result=dict(found,phase=True,stem=stem,options=opts,raw_stem=stem+('\n'+code if code else ''))
            if not result.get('slots') or result.get('assumption'):result['readonly']=True
            if not result.get('readonly'):
                add_goal(result)
            hits.append(result)
        valid=[x for x in hits if not x.get('readonly')]
        if len(valid)>1:return original
        if valid:return valid[0]
        if not original and len(hits)==1:return hits[0]
    except Exception:
        # Optional calculations must never block the original answer.
        return original
    return original

def inspect(d,original):
    # Do not displace even a partial check. Only a positive, single-answer
    # numeric choice may enter the extra path. Never modify the model input.
    result=_existing(d,original)
    if result is not None:return result
    try:
        q=d['q']
        if not re.search(r'卷积|__shared__',q+d.get('code','')):return
        if re.search(r'[⁰¹²³⁴⁵⁶⁷⁸⁹₀-₉①-⑳]',q+d.get('code','')):return
        t=inputs(d)
        if not t:return
        stem,core,code,opts=t
        if not opts or d.get('choice')=='multiple' or ink_outline.mode(vm.clean(q),d.get('choice','auto'))!='single':return
        if re.search(r'多选|不定项|任选|选出所有|可选多|可能有多|至少一项|有多个答案|非单选',stem):return
        if code and (VETO.search(code) or MARK.search(code)):return
        if '卷积' in core and not code and '__shared__' not in core:
            import conv_choice as parser
        elif '__shared__' in core+code and '卷积' not in core:
            import stride_choice as parser
        else:return
        proposal=parser.analyze(core,code,opts)
        if not proposal and '__shared__' in core+code:
            if re.search(r'bank|存储体',core,re.I):
                import warp_choice
                proposal=warp_choice.analyze(core,code,opts)
            elif '读取' in core or '加载' in core or '读' in core:
                import tile_reads
                proposal=tile_reads.analyze(core,code,opts)
        if not proposal or not proposal.get('slots'):return
        r=dict(proposal,phase=True,choice_calc=True,stem=stem,options=opts,raw_stem=stem+('\n'+code if code else ''))
        # The UI for a phase check labels the raw roles, not a manual calculator form.
        r['params']={k:v[1] for k,v in r['slots'].items()}
        if mapped(r) is not None:return r
    except Exception:
        # Keep the ordinary answer available even if the optional reader fails.
        return None

UNITS={'B':('bytes','byte','B','字节','个字节'),'字节':('B','bytes','byte','字节','个字节'),
       '条':('条','条回边'),'次':('次',),'轮':('轮',),'%':('%',),'个':('个',),
       'KB':('KB',),'KiB':('KiB',),'倍':('倍',),'':()}
def mapped(r):
    if r.get('readonly') or r.get('assumption'):return
    # The extended path will not replace an open explanation with a number.
    if not r['options']:
        if re.search(r'(?:只|仅)(?:输出|填写|填|答|回答|写|返回|给出)(?:一个)?(?:整数|数字|数值)',r['stem']):
            return vm.mapped(r)
        return
    if re.search(r'还需|并(?:给出|说明|写出|解释|分析)|同时(?:给出|说明)|说明理由|保留.{0,4}位|舍入|近似|取整到|四舍五入|最接近|上界估计|最接近',r['stem']):return
    opts=r['options']
    if not (2<=len(opts)<=8) or any('\n' in o or len(o)>55 for o in opts.values()):return
    if ',' in r['value']:
        if any(not re.fullmatch(r'\(\s*\d+(?:\s*[,、]\s*\d+)+\s*\)|\d+(?:\s*[,、]\s*\d+)+',o)for o in opts.values()):return
        return vm.mapped(r)
    if not re.fullmatch(r'\d+(?:\.\d+)?',r['value']):return
    def number(o):return re.fullmatch(r'(\d+(?:\.\d+)?)\s*([A-Za-z%\u4e00-\u9fff]*)',o)
    results={k:number(v)for k,v in opts.items()}
    if not all(results.values()) or len({m[2]for m in results.values()})!=1:return
    unit=next(iter(results.values()))[2]
    allowed=UNITS.get(r['unit'],(r['unit'],))
    if r.get('choice_calc') and r['unit'] in ('MAC','FLOP'):allowed=(r['unit'],r['unit']+'s')
    if unit and unit not in allowed:return
    if not unit and r['unit']=='%' and not re.search('百分|%',r['stem']):return
    hit=[k for k,m in results.items() if Fraction(m[1])==Fraction(r['value'])]
    if len(hit)==1:return hit[0]
def edge_list(text):
    # Keep duplicates so a malformed re-extraction cannot pass.
    parts=re.split(r'[;；,\n、]',vm.clean(text).replace('->','→').strip(' ;；'))
    if not parts or any(not re.fullmatch(r'\s*\w+\s*→\s*\w+\s*',s)for s in parts):raise ValueError
    return sorted(re.sub(r'\s+','',z) for z in parts)
def repeat(d,r):
    rebuilt=inspect(d,None)
    keys=('tool','value','unit','target','params','slots','options','detail','readonly','stem')
    if not rebuilt or any(rebuilt.get(k)!=r.get(k)for k in keys):raise ValueError
    return rebuilt['detail']

def add_goal(result):
    tag=result['tool']
    groups={
        'flow':('true 有条件执行或命中条件的线程，passed 通过提前返回后写入，diverge 发散warp数，activewarps 有参与者的warp，loop 循环执行次数，participate 进入循环的线程，index 索引','true passed diverge activewarps loop participate index'),
        'access':('stride 间距，requested 请求字节，pair 间距与总请求量，sectors 扇区数，capacity 数组容量，degree 冲突度，banks 不同bank数，pad 填充列，rounds 服务轮数','stride requested pair sectors capacity degree banks pad rounds'),
        'budget':('threads 启动线程，valid 有效线程，invalid 越界线程，warp 线程束数，empty 空lane，occ 占用率，blocks 驻留块数','threads valid invalid warp empty occ blocks')
    }
    family,_,key=tag.partition('_')
    if family not in groups:return
    if key=='bound':key='invalid' if '越界' in result['target'] else 'valid'
    if key not in groups[family][1].split():
        result['readonly']=True;return
    slots=result['slots']=dict(result['slots'])
    slots['objective']=('所求量只填英文标签：'+groups[family][0]+'，其他填 other',key)
    if family=='budget' and key in ('valid','invalid','warp','empty'):
        slots['scope']=('范围，整个网格填 grid，末块填 last，每个块填 block','last' if '末块'in result['target'] else 'block' if '每块'in result['target'] else 'grid')
    result['params']={k:v[1] for k,v in slots.items()}
