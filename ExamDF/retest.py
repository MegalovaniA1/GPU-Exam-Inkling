"""GPU 课程 D/F 卷。run 只读试题，grade 只读已完成的两档回执和答案。"""
import argparse
import datetime
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
import statistics
import sys
import time

HERE = Path(__file__).resolve().parent
WINDOWS = (4096, 8192)
HOST = '127.0.0.1'
FILES = {
    'papers/D.json': 'd0ade8050d87ab95b5f1a564db1cb8bee0d8d557a8fab3eb2a3f4932c63a17f1',
    'papers/F.json': 'f7bffdb3615f6fc5261c43f1728b59405f0ef51b7615dd258fc5cccfc440d740',
    'answers/D.json': '81a5a866c843f5cf1caae7f1225da2688a4371443695f414e2442bc2aac46f22',
    'answers/F.json': '1c5512f2a2213f722cdf14e4b9c3f6231af2fe8ad5a25a3c666bf0f2921f1f9d',
    'answers/reference.json': '0dc2aec69837b581a0de9713977d07d906879f2b638e730a4006c6b873d1ed72',
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def packaged(name):
    data = (HERE / name).read_bytes()
    require(digest(data) == FILES[name], f'{name} 与封存字节不一致，请检查版本与换行符。')
    return json.loads(data)


def paper(group):
    rows = packaged(f'papers/{group}.json')
    prefix = 'X' if group == 'D' else 'F'
    require([x['id'] for x in rows] == [f'{prefix}{i:02}' for i in range(1, 51)], '题号或顺序不符')
    require(all(set(x) == {'id', 'q'} for x in rows), '题面含额外信息')
    return rows


def request_body(q):
    return dict(q=q, code='', choice='auto', code_mode=False, wide=False,
                cann_mode='auto', lecture_only=False, grounded=False, auto_check=True, stream=True)


def create(path, obj):
    data = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
    with path.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return digest(data)


def get(port, path):
    conn = http.client.HTTPConnection(HOST, port, timeout=10)
    try:
        conn.request('GET', path)
        res = conn.getresponse()
        require(res.status == 200, f'{path} 返回 HTTP {res.status}')
        return json.loads(res.read())
    finally:
        conn.close()


def state(port):
    home = get(port, '/api/home')
    memory = get(port, '/api/memory')
    return {
        'home': {k: home[k] for k in ('engine', 'independent_questions', 'ctx', 'model', 'running', 'ready')},
        'memory': {k: memory[k] for k in ('ctx', 'busy', 'mode', 'embedding', 'loaded', 'rss', 'gpu')},
    }


def check_state(snapshot, ctx):
    h, m = snapshot['home'], snapshot['memory']
    require(h['engine'] == 'Inkling 2 Mini' and h['independent_questions'] is True, '请启动 39 独立答题。')
    require(h['model'] is True, '主模型、运行库或显存监测未就绪。')
    require(h['ctx'] == m['ctx'] == ctx, f'要求窗口 {ctx}，服务返回 {h["ctx"]} 和 {m["ctx"]}。请检查设置。')
    require(m['mode'] == 'resident' and m['busy'] is False, '需要空闲的常驻模式。')
    require(m['embedding'] is False, '向量服务仍在运行，请先检查讲义检索状态。')
    require(h['running'] == m['loaded'] and (not m['loaded'] or h['ready']), '模型状态不稳定。')
    require(m['rss'] is not None and m['gpu'] is not None and m['rss'] <= 13312 and m['gpu'] <= 6144,
            '无法核实采样值或已超出 13 GiB 工作集 / 6 GiB 显存预算。')


def stream_result(lines):
    parts, notices = [], []
    for line in lines:
        event = json.loads(line)
        kind = event['type']
        if kind == 'status':
            notices.append(event['text'])
        elif kind == 'delta':
            parts.append(event['text'])
        elif kind == 'error':
            require(event['text'], '收到空错误事件')
            return None, event['text'], notices
        elif kind == 'done':
            data = event['data']
            require(''.join(parts) == data['answer'], '流式文本与最终回答不一致')
            return data, '', notices
    raise ValueError('响应中断，没有收到 done 或 error。')


def ask(port, body):
    conn = http.client.HTTPConnection(HOST, port, timeout=300)
    try:
        conn.request('POST', '/api/ask', body=json.dumps(body, ensure_ascii=False).encode('utf-8'),
                     headers={'Origin': f'http://{HOST}:{port}', 'Content-Type': 'application/json',
                              'Accept': 'application/x-ndjson'})
        res = conn.getresponse()
        require(res.status == 200, f'/api/ask 返回 HTTP {res.status}')
        return stream_result(res)
    finally:
        conn.close()


def check_receipt(row, ctx):
    check_state(row['after'], ctx)
    seconds = row['seconds']
    require(math.isfinite(seconds) and seconds > 0, '耗时无效')
    a = row['data']
    notices = ' '.join(row['notices'] + [row['error'], (a or {}).get('error', '')])
    require(not any(x in notices for x in ('回到 4K', '切回 4K', '改用 4K', '检索可选原文')), '发现降档或检索提示。')
    if a is None:
        require(bool(row['error']), '无回答且缺少错误记录')
        return
    require(not row['error'] and a['ctx'] == ctx, '实际作答窗口不符')
    require(row['after']['home']['ready'] is True, '模型校验状态异常')
    ink = a['ink']
    require(ink['grounded'] is False and ink['sources'] == [], '回答包含参考材料')
    require(a['bank_hits'] == {'past': [], 'lab': []} and a['refs'] == a['hits'] == a['bank_refs'] == [],
            '检测到题库命中、检索结果或引用')
    require(1 <= ink['calls'] <= 2 and ink['input'] + ink['output'] <= ctx, '调用数或 token 数异常')
    require(not any(a.get(k) or ink.get(k) for k in ('history', 'messages', 'pairs', 'window_fallback', 'fallback')),
            '返回了历史或降档标志')


def inspect_run(out, group, ctx, questions, port=None):
    """校验已派题的连续前缀。任何缺口、残缺记录或串卷都不能被跳过。"""
    folder = out / group / str(ctx)
    ids = [item['id'] for item in questions]
    sent_ids = {p.stem for p in folder.glob('*.sent')}
    received = {p.stem for p in folder.glob('*.json') if p.name != 'complete.json'}
    require(sent_ids == received, f'{group} {ctx} 派题和回执不成对 {sorted(sent_ids ^ received)}，禁止重发。')
    require(sent_ids == set(ids[:len(sent_ids)]), f'{group} {ctx} 记录不连续或混入其他题目。')
    rows, hashes = [], {}
    for item in questions[:len(sent_ids)]:
        k = item['id']
        sent, receipt = ((folder / (k + ext)).read_bytes() for ext in ('.sent', '.json'))
        s, r = json.loads(sent), json.loads(receipt)
        if port is None:
            port = s['port']
        require(s['id'] == r['id'] == k and s['ctx'] == ctx and s['port'] == port
                and s['paper'] == FILES[f'papers/{group}.json']
                and s['req'] == request_body(item['q']) and r['sent'] == digest(sent),
                f'{k} 的请求、回执或试卷不符。')
        check_state(s['before'], ctx)
        check_receipt(r, ctx)
        hashes[k] = digest(receipt)
        rows.append((s, r))
    mark = folder / 'complete.json'
    if mark.exists():
        require(len(rows) == 50 and json.loads(mark.read_bytes()) == hashes, f'{group} {ctx} 完成记录不符。')
    return rows, hashes


def run(out, group, ctx, port):
    questions = paper(group)
    folder = out / group / str(ctx)
    folder.mkdir(parents=True, exist_ok=True)
    rows, _ = inspect_run(out, group, ctx, questions, port)
    for item in questions[len(rows):]:
        k = item['id']
        before = state(port)
        check_state(before, ctx)
        if not before['memory']['loaded']:
            print(f'{k} 模型尚未加载，本题耗时包括冷启动。', flush=True)
        body = request_body(item['q'])
        sent = create(folder / (k + '.sent'), dict(
            id=k, ctx=ctx, port=port, req=body, paper=FILES[f'papers/{group}.json'], before=before,
            time=datetime.datetime.now().astimezone().isoformat(timespec='seconds')))
        start = time.perf_counter()
        data, error, notices = ask(port, body)
        elapsed = time.perf_counter() - start
        row = dict(id=k, sent=sent, seconds=elapsed, data=data, error=error, notices=notices, after=state(port))
        create(folder / (k + '.json'), row)
        check_receipt(row, ctx)
        message = error or data['error'] or '已收卷'
        print(f'{group} {ctx}  {k}/50  {elapsed:.2f} 秒  {message}', flush=True)
    _, hashes = inspect_run(out, group, ctx, questions, port)
    require(len(hashes) == 50, '未收齐 50 份回执。')
    if not (folder / 'complete.json').exists():
        create(folder / 'complete.json', hashes)
    print(f'{group} {ctx} 已收齐 50 题。记录保存在 {folder}')


# 与大纲卷 score.py 的 parse 函数保持逐字一致。
def parse(answer):
 s=answer.strip().upper().replace('**','').replace(chr(96),'')
 if not s:return ''
 last=s.splitlines()[-1].strip()
 m=re.fullmatch(r'(?:(?:故|所以|因此)?(?:最终)?(?:答案|选择|正确选项|选)(?:是|为)?[：: ]*)?([ABCD][ABCD ，,、和及]*)[。.!！]?',last)
 if not m:return ''
 result=''.join(re.findall('[ABCD]',m[1]))
 if len(set(result))!=len(result):return ''
 return ''.join(sorted(result))


def grading_material(group, questions):
    keys = packaged(f'answers/{group}.json')
    ref = packaged('answers/reference.json')[group]
    ids = [x['id'] for x in questions]
    require([x['id'] for x in keys] == ids and all(list(ref[str(n)]) == ids for n in WINDOWS),
            '答案、开发机参考或题号不一致。')
    require(all(parse(x['answer']) == x['answer'] and x['answer'] and x['why'] for x in keys), '答案格式不符')
    return {x['id']: x['answer'] for x in keys}, ref


def mark(sent, row, gold, reference):
    a = row['data'] or {}
    ink = a.get('ink', {})
    error = row['error'] or a.get('error') or ''
    done = bool(ink.get('complete')) and not error
    actual = parse(a.get('answer', '')) if done else ''
    layout = [ink.get(k) for k in ('cpu_layers', 'expert_layout', 'ubatch')]
    return dict(id=sent['id'], actual=actual, gold=gold, reference=reference,
                ok=bool(done and actual == gold), complete=done, error=error,
                seconds=row['seconds'], cold=not sent['before']['memory']['loaded'],
                layout=layout, calls=ink.get('calls'))


def summarize(rows):
    require(len(rows) == 50, '每档必须按 50 题计分。')
    right = sum(x['ok'] for x in rows)
    times = [x['seconds'] for x in rows]
    return dict(n=50, right=right, accuracy=100 * right / 50, points=2 * right,
                mean=statistics.mean(times), median=statistics.median(times), seconds=sum(times),
                wrong=[x['id'] for x in rows if not x['ok']],
                invalid=[x['id'] for x in rows if not x['actual']],
                complete=sum(x['complete'] for x in rows),
                different=[x['id'] for x in rows if x['actual'] != x['reference']],
                layout_changed_or_unknown=[x['id'] for x in rows if x['layout'] != [18, 'loop', 512]],
                cold=[x['id'] for x in rows if x['cold']])


def grade(out, group):
    questions = paper(group)
    paired = {}
    for ctx in WINDOWS:
        require((out / group / str(ctx) / 'complete.json').is_file(), f'缺少 {group} {ctx} 完成记录，未阅卷。')
        paired[ctx], _ = inspect_run(out, group, ctx, questions)
    # 仅当该卷两档都已收齐且校验完毕，才读取答案及开发机参考选项。
    keys, ref = grading_material(group, questions)
    result = {}
    for ctx in WINDOWS:
        rows = [mark(s, r, keys[s['id']], ref[str(ctx)][s['id']]) for s, r in paired[ctx]]
        t = summarize(rows)
        result[str(ctx)] = dict(summary=t, records=rows)
        print(f'{group} {ctx}  答对 {t["right"]}/50  正确率 {t["accuracy"]:.0f}%  得分 {t["points"]}/100'
              f'  均值 {t["mean"]:.2f} 秒  中位数 {t["median"]:.2f} 秒  合计 {t["seconds"]:.2f} 秒')
        print('  与开发机选项不同的题目', ' '.join(t['different']) or '无')
        if t['cold']:
            print('  包含冷启动的题目', ' '.join(t['cold']))
        if t['layout_changed_or_unknown']:
            print('  布局与开发机不同或未知，不能作严格同配置对照', ' '.join(t['layout_changed_or_unknown']))
    path = out / group / 'score.json'
    if path.exists():
        require(json.loads(path.read_bytes()) == result, '已有不同的成绩文件，未覆盖。')
    else:
        create(path, result)
    print(f'逐题结果保存在 {path}')


def check():
    for group in ('D', 'F'):
        questions = paper(group)
        grading_material(group, questions)
        print(f'{group} 卷 50 题、答案解析及两档参考选项的文件校验通过。')
    for text, expected in [('D', 'D'), ('B、A', 'AB'), ('AA', ''), ('AB?', ''), ('分析\n选择：C', 'C')]:
        require(parse(text) == expected, '选项解析自检失败')
    require(stream_result([b'{"type":"delta","text":"B"}',
                           b'{"type":"done","data":{"answer":"B"}}'])[0]['answer'] == 'B', '流解析自检失败')
    print('解析自检通过。未连接服务，未执行模型测试。')


def main():
    parser = argparse.ArgumentParser(description='GPU 课程 D/F 卷独立答题复测')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('check', help='离线核对文件与解析器')
    answer = commands.add_parser('run', help='调用已启动的 39，逐题作答或续跑')
    score = commands.add_parser('grade', help='同一卷两档完成后离线判分')
    for sub in (answer, score):
        sub.add_argument('group', choices=('D', 'F'), help='试卷')
        sub.add_argument('--out', type=Path, default=HERE.parent / 'df-results', help='本轮结果根目录')
    answer.add_argument('ctx', type=int, choices=WINDOWS, help='页面上已选的实际窗口')
    answer.add_argument('--port', type=int, default=18766, help='39 的本机端口')
    args = parser.parse_args()
    if args.command == 'check':
        check()
        return
    out = args.out.expanduser().resolve()
    if args.command == 'run':
        require(0 < args.port <= 65535, '端口无效')
        run(out, args.group, args.ctx, args.port)
    else:
        grade(out, args.group)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        sys.exit('已中断。保留现有记录，未收回的派题禁止重发。')
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as e:
        sys.exit(f'已停止，未自动重发。{e}')
