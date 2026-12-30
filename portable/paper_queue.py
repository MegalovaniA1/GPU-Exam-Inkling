"""A single independent reader, with persistent selection and progress per paper."""
from __future__ import annotations

from copy import deepcopy
from functools import partial
from pathlib import Path
import re
import secrets
import threading
import time
import unicodedata

from paper_shelf import Shelf
from paper_shared import prefix_lines

KINDS = ('单选', '多选', '不定项', '问答', '自动')
PREFIX = '请只输出所选大写字母，多个字母按字母序连写。\n'
MAX_CHARS = 1_200_000
MAX_QUESTIONS = 300
_OPTION = re.compile(r'(?:^|[ \t])[*_]{0,2}[\(（]?([A-H])[.．、:：)）][*_]{0,2}', re.M)


def _options(q):
    return set(_OPTION.findall(unicodedata.normalize('NFKC', q)))


def request_for(item, settings):
    q, kind = item['q'], item['kind']
    choice = kind in KINDS[:3] or (kind == '自动' and {'A', 'B'} <= _options(q))
    if choice and not q.startswith(PREFIX):
        label = '' if kind == '自动' or re.match(r'^【(?:单选|不定项|多选)题?】', q) else f'【{kind}】'
        q = PREFIX + label + q
    if len(q) > 12000:
        raise ValueError(f"第 {item['id']} 题过长。请精简题面，给题型说明留出空间。")
    # Keep the same per-question path, prompt and options as ExamDF/retest.py.
    return dict(q=q, code='', choice='auto', code_mode=False, wide=False, cann_mode='auto',
                lecture_only=False, grounded=settings['grounded'], auto_check=settings['auto_check'], stream=True)


def choice_letters(text, question, kind):
    # Never infer a choice from the middle of an explanation or silently repair duplicates.
    lines = unicodedata.normalize('NFKC', text).strip().upper().replace('**', '').replace(chr(96), '').splitlines()
    if not lines:
        return ''
    m = re.fullmatch(r'(?:(?:故|所以|因此)?(?:最终)?(?:答案|选择|正确选项|选项|选)(?:是|为)?[: ]*)?([A-H](?:[A-H ,、和及\t]*[A-H])?)[。.!]?', lines[-1].strip())
    if not m:
        return ''
    found = re.findall('[A-H]', m[1])
    opts = _options(question)
    if (len(set(found)) != len(found) or (kind == '单选' and len(found) != 1)
            or (len(opts) >= 2 and not set(found) <= opts)):
        return ''
    return ''.join(sorted(found))


def record_answer(item, req, data, elapsed):
    ink = data.get('ink') or {}
    raw = data.get('answer', '')
    check = data.get('verification') or {}
    caution = data.get('error') or ''
    picks = req['q'].startswith(PREFIX)
    answer = choice_letters(raw, item['q'], item['kind']) if picks else raw.strip()
    if not ink.get('complete') or not raw.strip():
        caution = caution or '未收到完整输出，请核对或单独重答。'
        answer = ''
    elif not answer:
        caution = caution or '末行选项不明确，请核对原答。'
    elif item['kind'] == '多选' and len(answer) == 1:
        caution = caution or '多选只给出一项，请核对是否漏选。'
    return dict(answer=answer, raw=raw, seconds=round(elapsed, 3), warning=caution,
                check=check.get('state', ''), original=check.get('original', raw),
                detail=check.get('detail', ''), tool=check.get('tool', ''),
                sources=ink.get('sources', []), calls=ink.get('calls'), backend=ink.get('backend'),
                ctx=data.get('ctx'), grounded=bool(ink.get('grounded')),
                requested_retrieval=req['grounded'], auto_check=req['auto_check'])


def _clean(x, maximum, label):
    if not isinstance(x, str) or not x.strip() or len(x) > maximum or '\0' in x:
        raise ValueError(f'{label}需为 1 至 {maximum} 字的文本。')
    x.encode('utf-8')
    return x.strip('\r\n')


def _blank():
    return dict(uid='', rev=secrets.token_hex(12), title='', items=[], warnings=[], message='',
                settings=dict(grounded=False, auto_check=True))


def _archive(row):
    if 'result' in row:
        row.setdefault('history', []).append(dict(q=row['q'],kind=row['kind'],result=row['result']))
        row['previous'] = row.pop('result')


def _draft(doc, old):
    from paper_split import strip_answers
    if not isinstance(doc, dict) or not isinstance(doc.get('items'), list):
        raise ValueError('没有可保存的试卷。')
    if not 1 <= len(doc['items']) <= MAX_QUESTIONS:
        raise ValueError('每卷支持 1 至 300 题，请分卷处理。')
    state = _blank()
    state['uid'] = old['uid'] or secrets.token_hex(12)
    state['title'] = _clean(doc.get('title'), 160, '卷名')
    state['warnings'] = _warnings(doc)
    settings = doc.get('settings', {})
    if not isinstance(settings, dict) or any(type(settings.get(k)) is not bool for k in state['settings']):
        raise ValueError('答题设置无效。')
    state['settings'] = {k: settings[k] for k in state['settings']}
    seen, used, total = set(), set(), 0
    stored = {x['key']: x for x in old['items']}
    for n, item in enumerate(doc['items'], 1):
        if not isinstance(item, dict) or item.get('kind') not in KINDS:
            raise ValueError(f'请检查第 {n} 题的格式和题型。')
        qid = _clean(item.get('id'), 48, f'第 {n} 项题号').strip()
        if qid in seen or any(ord(c) < 32 for c in qid):
            raise ValueError(f'第 {n} 项的题号重复或含控制符，请修改。')
        seen.add(qid)
        q = _clean(item.get('q'), 12000, f'第 {qid} 题').replace('\r\n','\n').replace('\r','\n')
        total += len(q)
        if total > MAX_CHARS:
            raise ValueError('题面总长度超过 120 万字，请分卷。')
        key = item.get('key')
        if key is not None and (not isinstance(key, str) or key not in stored or key in used):
            raise ValueError('本地进度已变化，请刷新页面。')
        prev = stored.get(key)
        if not prev or q != prev['q']:
            cleaned, why = strip_answers(q)
            if cleaned.strip() != q.strip():
                raise ValueError(f'第 {qid} 题可能带有答案或解析，请移除后再提交。')
        row = dict(key=key or secrets.token_hex(10), id=qid, q=q, kind=item['kind'],
                   warnings=_warnings(item), status='pending', original_q=prev['original_q'] if prev else q)
        inherited = prev.get('shared_lines') if prev and prev['q'] == q else None
        shared = prefix_lines(q, item.get('shared_lines', inherited))
        if shared:
            row['shared_lines'] = shared
        for field, default in (('selected',True),('reviewed',False),('flag',False)):
            value = item.get(field, prev[field] if prev else default)
            if type(value) is not bool:
                raise ValueError(f'第 {qid} 题的勾选或审核状态无效。')
            row[field] = value
        used.add(row['key'])
        if prev:
            same = (q, row['kind']) == (prev['q'], prev['kind'])
            if not same:
                prev = deepcopy(prev)
                _archive(prev)
                row['reviewed'] = False
            for name in ('previous','history') + (('status','result') if same else ()):
                if name in prev:
                    row[name] = prev[name]
        request_for(row, state['settings'])
        state['items'].append(row)
    return state


def _warnings(doc):
    ws = doc.get('warnings', [])
    if not isinstance(ws, list):
        raise ValueError('提示信息格式错误。')
    return [v[:400] for v in ws[:40] if isinstance(v, str)]


def _restore(saved):
    """Don't overwrite a damaged checkpoint, even if the JSON still parses."""
    if (not isinstance(saved, dict) or not isinstance(saved['rev'], str) or not saved['rev']
            or not isinstance(saved['message'], str) or not isinstance(saved['items'], list)
            or not 1 <= len(saved['items']) <= MAX_QUESTIONS):
        raise ValueError
    _clean(saved['title'], 160, '卷名')
    _warnings(saved)
    if any(type(saved['settings'][k]) is not bool for k in ('grounded','auto_check')):
        raise ValueError
    used = set()
    for row in saved['items']:
        key, status = row['key'], row['status']
        if (not isinstance(key,str) or not key or key in used or row['kind'] not in KINDS
                or status not in ('active','pending','interrupted','review','error','done')
                or (status in ('review','done','error')) != ('result' in row)):
            raise ValueError
        used.add(key)
        _clean(row['id'],48,'题号')
        _clean(row['q'],12000,'题面')
        if not prefix_lines(row['q'], row.get('shared_lines')):
            row.pop('shared_lines', None)
        for field,default in (('selected',True),('reviewed',False),('flag',False)):
            if type(row.setdefault(field, default)) is not bool:
                raise ValueError
        row.setdefault('original_q',row['q'])
        if 'previous' in row and 'history' not in row:
            row['history'] = [dict(q=row['q'],kind=row['kind'],result=row['previous'])]
        if not isinstance(row.get('history',[]),list):
            raise ValueError
        row['warnings'] = _warnings(row)
        if 'result' in row and (not isinstance(row['result']['seconds'], (int,float))
                                or not isinstance(row['result']['answer'], str)):
            raise ValueError
        if status == 'active':
            row['status'] = 'interrupted'
            saved['message'] = '有一道题未收到完整回执，已暂停。请检查后单独重答，不会自动重复发送。'
    return saved


class PaperQueue:
    """A write-ahead marker distinguishes interrupted questions from unsent ones."""
    def __init__(self, path: Path, ask):
        self.shelf = Shelf(path,_restore)
        self.ask = ask
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self._cancel = None
        self._attempt = ''
        self.running = self.pausing = False
        self.live = ''
        self.thread = None
        self.doc = self.shelf.load() or _blank()
        if self.shelf.damaged:
            self.doc['message'] = '上次的进度文件无法读取，原件已保留。请另存备份后清空。'
            self.doc['damaged'] = True

    @property
    def path(self):
        return self.shelf.path(self.doc['uid']) if self.doc['uid'] else self.shelf.pointer

    def _commit(self, doc):
        self.shelf.save(doc, doc['uid'] != self.doc['uid'])
        self.doc = doc

    def state(self, since=None):
        with self.lock:
            status = dict(running=self.running, pausing=self.pausing, live=self.live,
                          attempt=self._attempt, stopping=self._cancel is not None and self._cancel.is_set(),
                          rev=self.doc['rev'], message=self.doc['message'])
            if since != self.doc['rev']:
                status['paper'] = deepcopy(self.doc)
                status['library'] = self.shelf.list()
                status['unreadable'] = self.shelf.unreadable
            return status

    def command(self, req):
        action = req.get('action')
        with self.lock:
            if 'current' in req and req['current'] != self.doc['uid']:
                raise ValueError('另一页面已切换试卷，请刷新后再操作。')
            if action == 'stop':
                # A mark changes the revision mid-question. A retry reuses the
                # same row key. Only the exact in-flight attempt can be stopped.
                if (not self._attempt or req.get('attempt') != self._attempt
                        or req.get('current') != self.doc['uid']):
                    raise ValueError('本次作答已结束，未停止其他题目。请核对当前进度。')
                self.pausing = True
                self.live = '正在停止本题…'
                self._cancel.set()
                return self.state()
            if action == 'mark':
                # A click may span a worker checkpoint. Target the immutable row,
                # never the current index or an old copy of the whole paper.
                doc = deepcopy(self.doc)
                row = next((q for q in doc['items'] if q['key'] == req.get('key')), None)
                if row is None or type(req.get('flag')) is not bool:
                    raise ValueError('试卷已变化，请刷新后重试。')
                row['flag'] = req['flag']
                self._commit(doc)
                return self.state()
            if action == 'pause' and self.running:
                self.pausing = True
                return self.state()
            if req.get('rev') != self.doc['rev']:
                raise ValueError('另一页面或答题进度已更新，请刷新后继续。')
            if self.running:
                raise ValueError('请先暂停，等当前题完成后再操作。')
            if action == 'pause':
                return self.state()
            if action == 'clear':
                self.doc = self.shelf.remove(self.doc['uid']) or _blank()
                self.live = ''
                return self.state()
            if self.doc.get('damaged'):
                raise ValueError('请先备份并清空损坏的进度。')
            if action == 'open':
                self.doc = self.shelf.open(req.get('uid'))
                self.live = ''
                return self.state()
            if action not in ('new','save', 'start', 'retry'):
                raise ValueError('未知试卷操作。')
            doc = _draft(req.get('paper'), _blank() if action=='new' else self.doc)
            if action in ('new','save'):
                self._commit(doc)
                return self.state()
            if req.get('confirmed') is not True:
                raise ValueError('请先核对题面、题型与选项，再确认作答。')
            idx = req.get('index')
            if action == 'retry' and (type(idx) is not int or not 0 <= idx < len(doc['items'])):
                raise ValueError('请选择需要重答的题目。')
            plan = [idx] if action == 'retry' else [i for i, q in enumerate(doc['items'])
                                                  if q['selected'] and q['status']=='pending']
            if not plan or any(not doc['items'][i]['selected'] for i in plan):
                raise ValueError('请先勾选要答的题。已有回答的题可单独重答。')
            for i in plan:
                doc['items'][i]['reviewed'] = True
            self._commit(doc)
            self.live = ''
            self.running = True
            self.pausing = False
            self.thread = threading.Thread(target=self._worker, args=(plan,), daemon=True, name='paper')
            self.thread.start()
            return self.state()

    def _event(self, cancel, kind, text):
        if kind == 'status':
            with self.lock:
                if self._cancel is cancel and not cancel.is_set():
                    self.live = str(text)[:140]

    def _worker(self, plan):
        try:
            for i in plan:
                with self.lock:
                    if self.pausing or self.stop.is_set():
                        break
                    draft = deepcopy(self.doc)
                    row = draft['items'][i]
                    _archive(row)
                    row['status'] = 'active'
                    draft['message'] = ''
                    self.live = '准备本机模型…'
                    self._commit(draft)
                    req = request_for(row, draft['settings'])
                    self._cancel = cancel = threading.Event()
                    self._attempt = secrets.token_hex(12)
                start = time.perf_counter()
                try:
                    data = self.ask(req, partial(self._event, cancel), cancel)
                    result = record_answer(row, req, data, time.perf_counter() - start)
                    status = 'review' if result['warning'] else 'done'
                except Exception as exc:
                    reason = str(exc)[:240] if isinstance(exc, (ValueError, RuntimeError)) else ''
                    result = dict(raw='', answer='', warning=reason or '本题处理被中断，请单独重答。',
                                  seconds=round(time.perf_counter() - start, 3))
                    status = 'error'
                with self.lock:
                    draft = deepcopy(self.doc)
                    self._cancel = None
                    self._attempt = ''
                    self.live = ''
                    if cancel.is_set():
                        # An answer may arrive after cancellation, even when the
                        # backend never checked abort(). Keep earlier attempts only.
                        draft['items'][i]['status'] = 'interrupted'
                        draft['message'] = f"第 {row['id']} 题已停止，整卷已暂停。可单独重答，继续整卷会跳过此题。"
                        self._commit(draft)
                        break
                    draft['items'][i].update(status=status, result=result)
                    if status == 'error':
                        draft['message'] = f"第 {row['id']} 题失败，已暂停。请检查后单独重答，继续整卷将跳过此题。"
                    self._commit(draft)
                    if status == 'error':
                        break
        except Exception:
            with self.lock:
                for row in self.doc['items']:
                    if row['status'] == 'active':
                        row['status'] = 'interrupted'
                self.doc['rev'] = secrets.token_hex(12)
                self.doc['message'] = '进度未能写入，已暂停。请导出现有答案并检查可用空间。'
        finally:
            with self.lock:
                self.running = self.pausing = False
                self._cancel = None
                self._attempt = ''
                self.live = ''

    def close(self):
        with self.lock:
            self.stop.set()
            if self._cancel is not None:
                self._cancel.set()
        if self.thread:
            self.thread.join(timeout=8)
