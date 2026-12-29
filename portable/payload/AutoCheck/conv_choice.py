"""One explicit, dense, unpadded grouped convolution over a whole batch."""
import re
import unicodedata

from numeric_tools import convolution


# Match complete clauses so that a qualifier, another layer or an unparsed
# number cannot silently change the meaning of a recognised parameter.
_N = r'([0-9]{1,10}|[一二三四五六七八九]?十[一二三四五六七八九]?|[零一二两三四五六七八九])'
_PAIR = _N + r'[×x*]' + _N
_EQ = r'(?:均|都|皆)?(?:为|是|等于|=|:)?'
_IMG = r'(?:图像|图片|特征图)'
_IN = r'(?:已知|给定)?(?:(?:输入|输入图像|输入批次|输入数据)(?:为|是|有|包含|共|共计|:|=)?|对|有|共|将|把)?'
_DIR = r'(?:(?:两|2)个?方向|横纵(?:两个方向)?|纵横(?:两个方向)?|高宽(?:方向)?)?'
_MAC = r'(?:(?:浮点)?乘加(?:运算|操作)?(?:\(mac\))?|mac)'
_FIELDS = (
    ('batch h w cin', _IN + _N + r'张' + _PAIR + r'的?' + _N + r'个?通道' + _IMG),
    ('batch cin h w', _IN + _N + r'张' + _N + r'个?通道' + _PAIR + r'的?' + _IMG),
    ('batch h w', _IN + _N + r'张' + _PAIR + r'的?' + _IMG),
    ('batch cin h w', r'(?:输入(?:张量|图像|数据)?)?(?:形状|尺寸|大小)?(?:为|是|按|:)?(?:nchw|\(nchw\))(?:格式|形状|尺寸)?' + _EQ + _PAIR + r'[×x*]' + _PAIR),
    ('batch', r'(?:输入)?(?:批量(?:大小)?|批大小|批次大小|样本数|batch(?:_?size)?|n)' + _EQ + _N),
    ('batch', _IN + _N + r'张(?:输入)?' + _IMG),
    ('h', r'(?:输入高(?:度)?|h)' + _EQ + _N),
    ('w', r'(?:输入宽(?:度)?|w)' + _EQ + _N),
    ('h w', r'(?:输入(?:图像|特征图)?(?:的)?(?:空间)?(?:大小|尺寸|高宽)?|(?:图像|每张图像|每张)(?:大小|尺寸|分辨率)?|h[×x*]w)' + _EQ + _PAIR),
    ('cin', r'(?:(?:总?输入|每张图像的?)通道(?:总?数)?|c_?in|c)' + _EQ + _N),
    ('cin', r'(?:输入|每张(?:图像)?)(?:共|共有|有|为)?' + _N + r'个?通道'),
    ('cout', r'(?:总?输出通道(?:总?数)?|c_?out)' + _EQ + _N),
    ('cout', r'(?:总)?输出(?:共计|总计|共有|共|有|为|总共|一共|总共有)?' + _N + r'个?通道'),
    ('groups', r'(?:卷积)?(?:组数|分组数|分组数量|groups?|g)' + _EQ + _N + r'组?'),
    ('groups', r'(?:共用|采用|使用)?' + _N + r'组(?:均匀分组|等分)?'),
    ('groups', r'(?:输入[与和及]?输出通道|通道)?(?:共计?|总共|一共|(?:均|均匀|平均)?分[成为]|均分)' + _N + r'组'),
    ('kh kw', r'(?:卷积核|核|kernel(?:_?size)?)(?:的)?(?:大小|尺寸|高宽)?' + _EQ + _PAIR),
    ('kh kw', _PAIR + r'的?卷积核'),
    ('stride', _DIR + r'(?:步长|步幅|stride)' + _EQ + _N),
    ('dilation', _DIR + r'(?:膨胀率|空洞率|dilation)' + _EQ + _N),
    ('pad', r'(?:补零(?:宽度)?|填充(?:宽度)?|padding|pad)' + _EQ + _N),
)
_FLAGS = {
    'pad': r'(?:无|不做|不加|不使用|不)(?:边界)?(?:补零|填充|padding)|valid',
    'dilation': r'(?:无|不使用|不做|不)(?:膨胀|空洞)',
    'bias': r'(?:无|不计|不计算|不加|不含|不考虑|忽略|不使用)(?:偏置(?:项)?|bias)(?:[和与及]激活(?:函数)?)?|bias=false',
    'zero_start': r'(?:从|由)(?:零|0)(?:开始)?累加',
    'uniform': r'(?:各组|每组)?(?:均分|平分|平均分配)输入[与和及]?输出通道|输入[与和及]?输出通道(?:均匀分组|平均分组|均分|平分)',
    'per_item': r'(?:对)?每(?:一|个)?(?:项(?:累加|乘积)?|乘积项?|乘法)(?:执行|记为|记|计为|算作|算|计|进行|对应)?(?:一|1)次?' + _MAC,
    'flop_per_mac': (r'(?:按)?(?:每(?:一|1)?次(?:' + _MAC + r')?|(?:每|一|1)[次个]?' + _MAC + r')'
                     r'(?:按|计为|记为|记|算作|算|计|对应|等于|=|折合)(?:2|两|二)(?:个|次)?flops?(?:计|计算)?'),
}
_LABELS = {
    'batch': '批量（图像张数）', 'h': '图像高', 'w': '图像宽',
    'cin': '总输入通道数', 'cout': '总输出通道数', 'groups': '组数',
    'kh': '卷积核高', 'kw': '卷积核宽', 'stride': '步长',
    'pad': '每侧填充量，无填充填0', 'dilation': '膨胀率，无膨胀填1',
    'bias': '计入偏置填1，无偏置或不计填0', 'per_item': '每项的MAC次数',
    'flop_per_mac': '题中每次MAC计多少FLOP',
}


def _number(s):
    if s.isdecimal():
        return str(int(s))
    digits = '零一二三四五六七八九'
    if '十' in s:
        a, b = s.split('十')
        return str(digits.index(a or '一') * 10 + digits.index(b or '零'))
    return str(digits.index(s.replace('两', '二')))


def _goal(question):
    # Unit mentions in the body only define a conversion, never the target.
    prefix = (r'(?:请问|请计算|计算|请?求出|请?求|问|则|试求)?(?:处理)?'
              r'(?:全批次?|整(?:个)?批次?|(?:该|本|这一|一整)批次?|所有(?:输入)?(?:图像|样本)|'
              r'全部(?:输入)?(?:图像|样本)|整个batch|全batch|整批数据|本批数据)(?:输入|样本|图像)?(?:的)?(?:分组卷积|卷积)?(?:所需)?(?:的)?'
              r'(?:总共|一共|共计|合计|总计|共|总)?(?:需(?:要)?|执行|有|包含|进行)?(?:多少[个次]?)?')
    suffix = r'(?:(?:是|为|等于|有|共计|共|合计|总计)?多少)?'
    for unit, label in (
        ('MAC', r'(?:macs?(?:总数|总次数|次数|数量|数)?|(?:浮点)?乘加(?:运算|操作)?(?:总次数|次数|数)?(?:\(macs?\))?)'),
        ('FLOP', r'(?:flops?(?:总数|总次数|次数|数量|数)?|浮点(?:运算|操作|计算)(?:总次数|次数|量|总量|数)?(?:\(flops?\))?)'),
    ):
        if re.fullmatch(prefix + label + suffix, question):
            if unit == 'FLOP' and not re.search(r'flop|浮点(?:运算|操作|计算)(?:总次数|次数|量|总量|数)|多少次浮点', question):
                continue
            return unit


def _parse(body):
    # Only interpret a four-tuple with an explicit layout.
    body = re.sub(r'n[,×x*]c[,×x*]h[,×x*]w', 'nchw', body).replace('[nchw]', 'nchw')
    body = re.sub(r'^(?:一次|一层)?(?:二维|2d)?分组卷积[:：]', '分组卷积,', body)
    body = re.sub(r'(nchw\)?(?:格式|形状|尺寸)?(?:为|是|:|=)?)(?:\(([0-9]+,[0-9]+,[0-9]+,[0-9]+)\)|'
                  r'\[([0-9]+,[0-9]+,[0-9]+,[0-9]+)\])',
                  lambda m: m[1] + (m[2] or m[3]).replace(',', '×'), body)
    body, count = re.subn(r'(?:已知|给定)?(?:做|进行|执行|采用|使用)?(?:一次|一层)?(?:二维|2d)?分组卷积(?:层)?', ',', body)
    if count != 1:
        return
    values = {}
    for part in re.split(r'[。.,;、\n]+', body):
        if not part:
            continue
        part, direct = re.subn(r'^(?:用|采用|使用|按)?直接(?:卷积(?:算法|法)?|算法|法)', '', part)
        if direct:
            values['direct'] = True
        if not part:
            continue
        for fields, pattern in _FIELDS:
            match = re.fullmatch(pattern, part)
            if match:
                new = dict(zip(fields.split(), map(_number, match.groups()), strict=True))
                break
        else:
            flag = next((k for k, p in _FLAGS.items() if re.fullmatch(p, part)), None)
            if not flag or (flag == 'flop_per_mac' and 'per_item' not in values
                            and not re.search(_MAC, part)):
                return
            new = {flag: {'pad': '0', 'bias': '0', 'flop_per_mac': '2'}.get(flag, '1')}
        if values.keys() & new.keys():
            return
        values.update(new)
    return values


def _choices(opts, unit):
    if not isinstance(opts, dict) or not 2 <= len(opts) <= 8 or set(opts) != set('ABCDEFGH'[:len(opts)]):
        return
    suffixes, numbers = set(), []
    for text in opts.values():
        if not isinstance(text, str) or len(text) > 55:
            return
        m = re.fullmatch(r'([0-9]+)(?:[ \t]*(' + unit + r's?))?', text)
        if not m:
            return
        suffixes.add(m[2])
        numbers.append(int(m[1]))
    if len(suffixes) == 1:
        return numbers


def analyze(core, code, opts):
    if code or not core or len(core) > 2650 or '分组卷积' not in core:
        return
    s = unicodedata.normalize('NFKC', core).strip()
    if re.search(r'[0-9]\s+[0-9]|[0-9]\.[0-9]|FLOPS', s):
        return
    s = re.sub(r'[ \t\r]+', '', s).lower().rstrip('。.')
    if '?' in s[:-1]:
        return
    parts = re.split(r'[。.,;、\n]+', s.removesuffix('?'))
    if not s.endswith('?') and not re.search(r'多少|求|问|^请?计算', parts[-1]):
        return
    unit = _goal(parts[-1])
    if not unit:
        return
    values = _parse(','.join(parts[:-1]))
    if not values or values.get('pad') != '0':
        return
    if not ('direct' in values or 'per_item' in values):
        return
    required = _LABELS.keys() - {'per_item'}
    if unit == 'MAC':
        required.discard('flop_per_mac')
    if not required <= values.keys():
        return
    choices = _choices(opts, unit)
    if not choices:
        return

    def pair(first, second):
        return values[first] + '×' + values[second]

    params = dict(hw=pair('h', 'w'), kernel=pair('kh', 'kw'), step=pair('stride', 'stride'),
                  pad=pair('pad', 'pad'), dilation=pair('dilation', 'dilation'),
                  channels=pair('cin', 'cout'), groups=values['groups'], batch=values['batch'])
    try:
        detail = convolution(params)
    except ValueError:
        return
    # The existing calculator checks positive shapes, divisibility and both
    # axes. With no padding the full and in-bounds MAC counts must agree.
    found = re.search(r'对应 MAC 分别为 ([0-9]+) 和 ([0-9]+) 次', detail)
    if not found or found[1] != found[2]:
        return
    mac = int(found[1])
    answer = mac if unit == 'MAC' else mac * int(values['flop_per_mac'])
    if choices.count(answer) != 1:
        return
    target = '全批乘加次数' if unit == 'MAC' else '全批浮点运算量'
    detail += f'\n全批共 {mac} MAC。'
    if unit == 'FLOP':
        detail += f'每次乘加计 {values["flop_per_mac"]} FLOP，共 {answer} FLOP。'
    slots = {k: (label, values[k]) for k, label in _LABELS.items() if k in values}
    slots['scope'] = ('问全批填batch，单张填image，其他填other', 'batch')
    slots['objective'] = ('所求单位填MAC或FLOP，其他填other', unit)
    return dict(tool='num_conv', target=target, unit=unit, value=str(answer),
                params=params, slots=slots, detail=detail)
