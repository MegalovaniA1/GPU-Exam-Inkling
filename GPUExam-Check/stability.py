"""Run the existing GPUExam self-check and fixed-window tests. No scoring/model changes."""
from pathlib import Path
import argparse, datetime, json, math, os, statistics, subprocess, sys, time

QUICK = ['C01','C17','C18','C20','C23']
ALL = [f'C{i:02}' for i in range(1,51)]
PY = [sys.executable,'-IB','-X','utf8','-u']

def read(path):
    return json.loads(path.read_bytes())

def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]

def require(ok, why):
    if not ok:
        raise RuntimeError(why)

def inspect_selfcheck(doc, switch):
    require(doc.get('ok') is True, doc.get('error','自检没有成功完成'))
    require(doc['options']=={'files':False,'ctx':4096,'switch':switch} and doc['actual']==4096,
            '自检档位与任务不匹配')
    line = f"4K 实答 {doc['reply'].strip()}，讲义 {doc['retrieval']}，{doc['cann']}，命中 {doc['cann_count']} 条。"
    if switch:
        y = doc['long']
        require(y['ctx']==8192,'自动切换未进入 8192')
        line += f"长代码实际窗口 {y['ctx']}，输入 {y['input']} token，实答 {y['answer'].strip()}。"
    return line

def inspect_run(folder, n, ids):
    cfg = read(folder/'fixed.json')
    events = rows(folder/'events.jsonl')
    answers = rows(folder/'answers.jsonl')
    stats = read(folder/'summary.json')
    count = len(ids)
    starts = [e for e in events if e.get('start')]
    stops = [e for e in events if e.get('stop')]
    require(cfg['paper']==stats['paper']=='C' and cfg['ctx']==stats['ctx']==n and cfg['ids']==ids,
            '配置、试卷或实际档位不一致')
    require(stats['finished'] and events[-1].get('finished') and len(starts)==len(stops)==1 and starts[0]['at']==0,
            '未取得本次从首题连续运行至结束的记录')
    require(all(e.get('ctx')==n for e in events) and stops[0]['initialized'] and stops[0]['calls']==count,
            '档位、启动状态或调用次数异常')
    require([a['id'] for a in answers]==ids and stats['rows']==stats['total']==count and
            all(a['ctx']==n and a['ink']['calls']==1 for a in answers), '题目缺失、重复或实际窗口异常')
    p = stops[0]['peak']
    require(p and p['samples']>0 and p['sample_errors']==0, '资源采样有缺口，不能据此判断余量')
    require(p['gpu_peak_mib']<=6144 and p['rss_peak_mib']<=13312, '答题进程组超出原有资源预算')
    times = [float(a['elapsed']) for a in answers]
    slow = sorted(answers,key=lambda x:x['elapsed'],reverse=True)[:3]
    lines = [f"实际 {n}，连续记录 {len(answers)}/{count}，完整输出 {stats['complete']}/{count}。",
             f"工作集峰值 {p['rss_peak_mib']:.0f} MiB，专用显存峰值 {p['gpu_peak_mib']:.0f} MiB，"
             f"私有提交峰值 {p['private_commit_peak_mib']:.0f} MiB，最低剩余显存 {p['gpu_min_free_mib']:.0f} MiB。",
             f"均时 {statistics.mean(times):.2f} 秒，中位 {statistics.median(times):.2f} 秒，"
             f"P90 {sorted(times)[math.ceil(.9*count)-1]:.2f} 秒，累计答题 {sum(times)/60:.1f} 分钟。",
             "最慢三题　"+'，'.join(f"{a['id']} {a['elapsed']:.1f} 秒" for a in slow)]
    if len(times)>=20:
        lines.append(f"前十题中位 {statistics.median(times[:10]):.1f} 秒，末十题中位 {statistics.median(times[-10:]):.1f} 秒。题目难度不同，差异仅供排查。")
    if stats['accuracy'] is not None and not stats['pending']:
        lines.append(f"原评分程序　满分题 {stats['correct']}/{count}，正确率 {stats['accuracy']:.2f}%，得分 {stats['score']:g}/{stats['max']:g}。")
    else:
        lines.append('有待阅项，见原报告。')
    if stats['warnings']:
        lines.append("有答题提示　"+'、'.join(stats['warnings'])+"，请在 report.html 核对。")
    missing = [a['id'] for a in answers if not a['complete'] or not a['answer'].strip()]
    if missing:
        lines.append('未完整生成或空答　'+'、'.join(missing))
    if p.get('unreadable_pid_samples'):
        lines.append('有进程无法读取，请检查 events.jsonl。')
    return lines, not missing and stats['complete']==count and not p.get('unreadable_pid_samples')

def child(root, *args):
    return subprocess.Popen(PY+list(args),cwd=root)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    ap.add_argument('--mode',choices=['choose','quick','full','4k','8k','files'],default='choose')
    args = ap.parse_args()
    root = args.root.resolve()
    for rel in ['run.cmd','tools/selfcheck.py','bench/run.py','bench/grade.py','bench/papers.json']:
        require((root/rel).is_file(),'目录缺少 '+rel+'，请把 GPUExam-Check 文件夹放到有 run.cmd 的目录。')
    print('请插电，手动断开外网，保留考试时会打开的浏览器和讲义，退出 21、22、23 及其他批测。')
    print('本工具不会断网、下载模型或调整预算。答题错误和电脑运行异常分开统计。')
    mode = args.mode
    if mode=='choose':
        print('1　快速检查，两档各 5 题\n2　考场演练，两档各 50 题\n3　只跑 4K 整卷\n4　只跑 8K 整卷（含 4K 基础自检）\n5　只核文件与题面')
        mode = {'1':'quick','2':'full','3':'4k','4':'8k','5':'files'}.get(input('输入数字后按回车，直接回车退出　').strip())
        if not mode:
            return 2
    temp = root/'temp'
    temp.mkdir(exist_ok=True)
    for key in ['TMP','TEMP','TMPDIR']:
        os.environ[key]=str(temp)
    if mode=='files':
        require(child(root,'tools/selfcheck.py','--files').wait()==0,'文件自检失败')
        for n in (4096,8192):
            for ids in (QUICK,ALL):
                require(child(root,'bench/run.py','--paper','C','--ctx',str(n),'--name','drycheck','--check','--ids',','.join(ids)).wait()==0,'题面核验失败')
        print('仅文件和题面检查完成，没有加载模型。')
        return 0
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+str(os.getpid())
    label = 'stability_'+stamp
    report = temp/(label+'.txt')
    print('本次报告保存在',report,flush=True)
    with report.open('x',encoding='utf-8-sig') as log:
        def note(msg):
            print(msg,flush=True)
            print(msg,file=log,flush=True)
        def preflight(switch):
            proc = child(root,'tools/selfcheck.py',*(['--switch'] if switch else ['--ctx','4096']))
            rc = proc.wait()
            files = list(temp.glob(f'preflight_*_{proc.pid}.json'))
            require(files,'找不到本次自检记录，查看终端错误。')
            current = max(files,key=lambda f:f.stat().st_mtime_ns)
            note('自检记录　'+current.name)
            doc = read(current)
            if doc.get('before'):
                note('设备　'+doc['before']['gpu'])
            require(rc==0,doc.get('error','自检退出异常'))
            note(inspect_selfcheck(doc,switch))
        note(f'GPUExam　本机检查 {stamp}　{mode}\n是否物理断网由使用者确认。未出现“检查结束”表示本次尚未完成。')
        try:
            preflight(False)
            if mode!='4k':
                preflight(True)
            ids = QUICK if mode=='quick' else ALL
            targets = {'4k':[4096],'8k':[8192]}.get(mode,[4096,8192])
            all_done = True
            for n in targets:
                name = label+'_'+str(n)
                folder = temp/'bench'/name
                require(not folder.exists(),'同名目录已存在，请稍后重新运行')
                note(f'\n开始固定 {n}　{len(ids)} 题　temp\\bench\\{name}')
                start=time.monotonic()
                cmd=['bench/run.py','--paper','C','--ctx',str(n),'--name',name]
                if mode=='quick':
                    cmd+=['--ids',','.join(ids)]
                require(child(root,*cmd).wait()==0,'批测未完成，保留最后一个结果目录。核对 progress.json、partial.txt 和 events.jsonl，不自动重答。')
                note(f"含初始化和退出耗时 {(time.monotonic()-start)/60:.1f} 分钟。")
                require(child(root,'bench/grade.py','--name',name).wait()==0,'评分失败，请核对原始记录。')
                lines,ok = inspect_run(folder,n,ids)
                for line in lines:
                    note(line)
                note('逐题报告　'+str(folder/'report.html'))
                note(f'{n}　'+('本轮连续完成，采样峰值在原预算内。' if ok else '存在输出或采样问题，需复核。'))
                all_done &= ok
            note('\n检查结束。'+('五题仅供排障，建议再跑整卷。' if mode=='quick' else '结合最慢题和考试时间判断速度是否可接受。'))
            note('资源峰值为答题进程组，私有提交单列。固定窗口批测不包含浏览器手动操作。')
            return 0 if all_done else 1
        except (Exception,KeyboardInterrupt) as exc:
            note('本次中止或未能核实　'+(str(exc) or type(exc).__name__))
            note('保留上面已完成的档位和原始记录。8K 失败时可独立选 3 检查 4K，不能把回退当成 8K 成功。')
            return 1
        finally:
            print('报告　',report,flush=True)

if __name__=='__main__':
    sys.exit(main())
