"""Isolated offline queue regression tests. No model, server or installed course assets."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paper_queue import PaperQueue, PREFIX, choice_letters, record_answer, request_for


Q = '哪些是线程索引？\nA. threadIdx.x\nB. threadIdx.y\nC. gridDim.x'
SETTINGS = {'auto_check': True, 'grounded': False}


def paper():
    return dict(title='回归', settings=SETTINGS.copy(), items=[
        dict(id='F01', q=Q, kind='不定项'),
        dict(id='F02', q='是否需要同步？\nA. 是\nB. 否', kind='单选'),
        dict(id='F03', q='解释 __syncthreads() 的作用。', kind='问答'),
    ])


def output(answer='A', complete=True):
    return dict(answer=answer, ink=dict(complete=complete), ctx=4096)


class Answers(unittest.TestCase):
    def test_only_unambiguous_final_answers(self):
        for raw, expected in [('推导 A\n最终答案：Ｂ、Ａ。', 'AB'), ('**C**', 'C'),
                              ('b 和 a', 'AB'), ('BA', 'AB'), ('D', ''), ('AA', ''),
                              ('B 和', ''), ('A，B，', ''), ('A 或 B', ''), ('A\n原因略', '')]:
            with self.subTest(raw=raw):
                self.assertEqual(choice_letters(raw, Q, '不定项'), expected)
        self.assertEqual(choice_letters('AB', Q, '单选'), '')

    def test_review_not_fabricated(self):
        item = dict(q=Q, kind='多选')
        req = request_for(item, SETTINGS)
        for reply, expected in [(output('B'), 'B'), (output('AB', False), ''), (output('A 或 B'), '')]:
            result = record_answer(item, req, reply, 1.234)
            self.assertTrue(result['warning'])
            self.assertEqual(result['raw'], reply['answer'])
            self.assertEqual(result['answer'], expected)

    def test_auto_choice_and_explanation(self):
        item = dict(q=Q, kind='自动')
        self.assertEqual(request_for(item, SETTINGS)['q'], PREFIX + Q)
        item['kind'] = '问答'
        req = request_for(item, SETTINGS)
        self.assertEqual(req['q'], Q)
        text = 'threadIdx 是块内索引。\n请留意边界。'
        self.assertEqual(record_answer(item, req, output(text), .1)['answer'], text)


class Queue(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='paper-queue-')
        self.addCleanup(temp.cleanup)
        self.pointer = Path(temp.name) / 'paper-current.json'
        self.calls = []
        self.reply = output
        self.load()

    def load(self):
        self.queue = PaperQueue(self.pointer, self.ask)
        self.addCleanup(self.queue.close)

    def ask(self, req, event, stop):
        self.calls.append(req)
        event('status', '作答中')
        return self.reply()

    def send(self, action, **kw):
        s = self.queue.state()
        kw.setdefault('paper', s['paper'])
        if action in ('start', 'retry'):
            kw.setdefault('confirmed', True)
        return self.queue.command(dict(action=action, rev=s['rev'], **kw))

    def finish(self):
        self.queue.thread.join(timeout=5)
        self.assertFalse(self.queue.thread.is_alive())
        state = self.queue.state()
        self.assertFalse(state['running'])
        self.assertEqual(state['paper'], json.loads(self.queue.path.read_bytes()))
        self.assertEqual(json.loads(self.pointer.read_bytes())['current'], state['paper']['uid'])
        return state['paper']['items']

    def test_sequence_and_no_untrusted_results_or_context(self):
        doc = paper()
        doc['items'][0].update(status='done', result=dict(answer='FORGED'), previous={}, reason='EXPLANATION')
        doc['items'][1]['answer'] = 'KEY'
        self.send('start', paper=doc)
        rows = self.finish()
        self.assertEqual([r['status'] for r in rows], ['done'] * 3)
        self.assertEqual(self.calls, [request_for(i, SETTINGS) for i in paper()['items']])
        self.assertEqual(rows[0]['result']['answer'], 'A')
        self.assertNotIn('previous', rows[0])
        self.assertNotIn('answer', rows[1])
        with self.assertRaises(ValueError):
            self.send('start')
        self.assertEqual(len(self.calls), 3)

    def test_manual_confirmation_and_empty_selection(self):
        state = self.send('new', paper=paper())
        self.assertTrue(all(r['selected'] and not r['reviewed'] for r in state['paper']['items']))
        for action in ('start', 'retry'):
            cmd = dict(action=action, rev=state['rev'], paper=state['paper'], index=0)
            for controls in ({}, {'confirmed':False}, {'confirmed':'true'}, {'confirmed':1}):
                with self.subTest(action=action, controls=controls), self.assertRaises(ValueError):
                    self.queue.command({**cmd, **controls})
        self.assertEqual(self.queue.state(), state)
        for row in state['paper']['items']:
            row['selected'] = False
        state = self.send('save', paper=state['paper'])
        for action in ('start', 'retry'):
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.send(action, index=1)
        self.assertEqual(self.queue.state(), state)
        self.assertEqual(self.calls, [])

    def test_partial_batch_reload_and_additional_selection(self):
        first = self.send('new', paper=paper())['paper']
        first['items'][0].update(flag=True, reviewed=False)
        first['items'][1].update(selected=False, reviewed=True)
        first['items'][2].update(selected=False, reviewed=False, flag=True)
        saved = self.send('save', paper=first)['paper']
        self.load()
        self.assertEqual(self.queue.state()['paper']['items'], saved['items'])
        self.assertFalse(self.calls)
        with self.assertRaises(ValueError):
            self.send('retry', index=1)
        self.send('start')
        partial = self.finish()
        self.assertEqual([r['status'] for r in partial], ['done','pending','pending'])
        self.assertEqual([r['reviewed'] for r in partial], [True,True,False])
        self.assertEqual([r['selected'] for r in partial], [True,False,False])
        self.assertEqual([r['flag'] for r in partial], [True,False,True])
        self.assertEqual(self.calls, [request_for(first['items'][0], SETTINGS)])
        self.load()
        state = self.queue.state()
        self.assertEqual(state['paper']['items'], partial)
        self.assertEqual(len(state['library']), 1)
        entry = state['library'][0]
        self.assertEqual((entry['uid'], entry['title'], entry['total'], entry['selected'], entry['done']),
                         (first['uid'], first['title'], 3, 1, 1))
        with self.assertRaises(ValueError):
            self.send('start')
        state['paper']['items'][2]['selected'] = True
        self.send('start', paper=state['paper'])
        rows = self.finish()
        self.assertEqual(self.calls, [request_for(first['items'][i], SETTINGS) for i in (0,2)])
        self.assertEqual(rows[0], partial[0])
        self.assertEqual(rows[1], partial[1])
        self.assertTrue(rows[2]['reviewed'] and rows[2]['flag'])
        self.assertEqual(rows[2]['status'], 'done')

    def test_same_title_separate_files_stale_tab_and_deletion(self):
        first = self.send('new', paper=paper())['paper']
        first['items'][1]['selected'] = False
        self.send('retry', paper=first, index=0)
        original_rows = self.finish()
        old = self.queue.state()
        path = self.queue.path
        self.assertEqual(path.name, first['uid'] + '.json')
        self.assertEqual(path.parent, self.pointer.parent / 'papers')
        duplicate = paper()
        duplicate['settings'].update(grounded=True, auto_check=False)
        duplicate['items'][0]['q'] = '同名卷，同题号，题面不同。\nA. 甲\nB. 乙'
        second = self.send('new', paper=duplicate)
        uid = second['paper']['uid']
        other_path = self.queue.path
        self.assertNotEqual(uid, first['uid'])
        self.assertNotEqual(path, other_path)
        self.assertTrue(path.is_file() and other_path.is_file())
        self.assertEqual({e['uid'] for e in second['library']}, {uid, first['uid']})
        self.assertTrue(all('result' not in row for row in second['paper']['items']))
        for action in ['new','save','start','clear','open']:
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.queue.command(dict(action=action, rev=old['rev'], uid=first['uid'],
                                        paper=paper(), confirmed=True))
        with self.assertRaises(ValueError):
            self.send('open', uid='../paper-current')
        self.assertEqual(self.queue.state(), second)
        self.load()
        self.assertEqual(self.queue.state()['paper']['uid'], uid)
        restored = self.send('open', uid=first['uid'])['paper']
        self.assertEqual(restored['items'], original_rows)
        self.assertEqual(restored['settings'], SETTINGS)
        with self.assertRaises(ValueError):
            self.queue.command(dict(action='save',rev=old['rev'],paper=old['paper']))
        with self.assertRaises(ValueError):
            self.send('mark',current=uid,key=restored['items'][0]['key'],flag=True)
        self.load()
        self.assertEqual(self.queue.state()['paper']['uid'], first['uid'])
        self.send('clear')
        self.assertFalse(path.exists())
        self.assertTrue(other_path.is_file())
        self.load()
        remaining = self.queue.state()
        self.assertEqual([e['uid'] for e in remaining['library']], [uid])
        if remaining['paper'].get('uid') != uid:
            remaining = self.send('open', uid=uid)
        self.assertEqual(remaining['paper']['items'], second['paper']['items'])
        self.assertEqual(remaining['paper']['settings'], duplicate['settings'])
        self.assertEqual(len(self.calls), 1)

    def test_legacy_progress_is_not_lost_or_duplicated(self):
        legacy = paper()
        legacy.update(rev='old-rev', message='', warnings=[])
        for i, row in enumerate(legacy['items']):
            row.update(key=f'old-{i}', status='pending', flag=False, warnings=[])
        first = legacy['items'][0]
        first.update(status='done', flag=True,
                     result=record_answer(first,request_for(first,SETTINGS),output('AB'),2.5))
        self.pointer.write_text(json.dumps(legacy),encoding='utf-8')
        self.load()
        upgraded = self.queue.state()
        self.assertEqual(len(upgraded['library']),1)
        self.assertEqual(upgraded['paper']['items'][0]['result'], first['result'])
        self.assertTrue(upgraded['paper']['items'][0]['flag'])
        self.assertTrue(all(row['selected'] for row in upgraded['paper']['items']))
        self.assertEqual([r['key'] for r in upgraded['paper']['items']], ['old-0','old-1','old-2'])
        self.load()
        self.assertEqual(len(self.queue.state()['library']),1)
        self.assertEqual(self.queue.state()['paper']['uid'],upgraded['paper']['uid'])
        self.assertFalse(self.calls)
        self.send('start')
        restored = self.finish()
        self.assertEqual(restored[0]['result'],first['result'])
        self.assertEqual(self.calls, [request_for(r,SETTINGS) for r in legacy['items'][1:]])

    def test_pause_at_boundary_reload_and_no_repeat(self):
        active, resume = threading.Event(), threading.Event()
        self.addCleanup(resume.set)

        def blocked():
            active.set()
            if not resume.wait(5):
                raise RuntimeError('timed out')
            return output('AB')

        self.reply = blocked
        self.send('start', paper=paper())
        self.assertTrue(active.wait(5))
        self.assertEqual(json.loads(self.queue.path.read_bytes())['items'][0]['status'], 'active')
        self.assertEqual(self.queue.state()['live'], '作答中')
        row = self.queue.state()['paper']['items'][0]
        self.send('mark', key=row['key'], flag=True)
        self.assertTrue(self.send('pause')['pausing'])
        for action in ['start', 'clear', 'save', 'retry', 'new', 'open']:
            with self.assertRaises(ValueError):
                self.send(action, index=0, uid=self.queue.state()['paper']['uid'])
        resume.set()
        self.assertEqual([r['status'] for r in self.finish()], ['done', 'pending', 'pending'])
        self.load()
        self.reply = output
        self.assertTrue(self.queue.state()['paper']['items'][0]['flag'])
        self.send('start')
        self.assertEqual(self.finish()[0]['result']['answer'], 'AB')
        self.assertEqual(len(self.calls), 3)

    def test_stop_while_pausing_discards_late_result_and_preserves_history(self):
        self.send('retry', index=0, paper=paper())
        first = self.finish()[0]
        self.send('retry', index=1)
        previous = self.finish()[1]['result']
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        events, cancels = [], []

        def late(req, event, stop):
            events.append(event)
            cancels.append(stop)
            event('status', '复核选项')
            entered.set()
            release.wait(5)
            return output('B')

        self.queue.ask = late
        self.send('retry', index=1)
        self.assertTrue(entered.wait(5))
        active = self.queue.state()
        uid, attempt = active['paper']['uid'], active['attempt']
        self.assertTrue(attempt)
        self.assertFalse(active['stopping'])
        self.send('mark', key=active['paper']['items'][1]['key'], flag=True)
        self.assertTrue(self.send('pause')['pausing'])
        self.assertFalse(cancels[0].is_set())
        for invalid in [dict(current=uid), dict(current='another', attempt=attempt),
                        dict(current=uid, attempt='stale')]:
            with self.assertRaises(ValueError):
                self.send('stop', **invalid)
        self.assertFalse(cancels[0].is_set())
        stopped = self.queue.command(dict(action='stop', rev=active['rev'], current=uid, attempt=attempt))
        self.assertTrue(stopped['running'] and stopped['stopping'] and cancels[0].is_set())
        events[0]('status', 'late event')
        self.assertNotIn('late event', self.queue.state()['live'])
        with self.assertRaises(ValueError):
            self.send('retry', index=1)
        release.set()
        rows = self.finish()
        self.assertEqual(rows[0], first)
        self.assertEqual([r['status'] for r in rows], ['done', 'interrupted', 'pending'])
        self.assertNotIn('result', rows[1])
        self.assertTrue(rows[1]['flag'] and rows[1]['selected'])
        self.assertEqual(rows[1]['history'][0]['result'], previous)
        self.load()
        self.assertEqual(self.queue.state()['paper']['items'], rows)
        self.send('start')
        self.assertEqual([r['status'] for r in self.finish()], ['done', 'interrupted', 'done'])
        # A delayed stop from the first attempt cannot cancel a retry of the same row.
        self.queue.ask = late
        entered.clear()
        release.clear()
        self.addCleanup(release.set)
        self.send('retry', index=1)
        self.assertTrue(entered.wait(5))
        with self.assertRaises(ValueError):
            self.send('stop', current=uid, attempt=attempt)
        self.assertFalse(cancels[1].is_set())
        events[0]('status', 'late event')
        self.assertEqual(self.queue.state()['live'], '复核选项')
        release.set()
        final = self.finish()[1]
        self.assertEqual(final['result']['answer'], 'B')
        self.assertEqual(final['history'], rows[1]['history'])

    def test_uncertain_inflight_on_restart_requires_manual_retry(self):
        saved = self.send('save', paper=paper())['paper']
        saved['items'][0]['status'] = 'active'
        self.queue.path.write_text(json.dumps(saved), encoding='utf8')
        self.load()
        self.assertFalse(self.queue.state()['running'])
        self.send('start')
        self.assertEqual(self.finish()[0]['status'], 'interrupted')
        self.assertEqual(self.calls, [request_for(x, SETTINGS) for x in paper()['items'][1:]])
        self.send('retry', index=0)
        self.assertEqual(self.finish()[0]['status'], 'done')
        self.assertEqual(len(self.calls), 3)

    def test_failure_stops_and_explicit_retry_preserves_last_attempt(self):
        def fail():
            raise RuntimeError('模型未就绪')

        self.reply = fail
        self.send('start', paper=paper())
        rows = self.finish()
        self.assertEqual([r['status'] for r in rows], ['error', 'pending', 'pending'])
        self.assertEqual(rows[0]['result']['warning'], '模型未就绪')
        self.reply = lambda: output('A 或 B')
        self.send('retry', index=0)
        self.assertEqual(self.finish()[0]['status'], 'review')
        self.reply = lambda: output('C')
        self.send('retry', index=0)
        row = self.finish()[0]
        self.assertEqual(row['previous']['raw'], 'A 或 B')
        self.assertEqual(row['result']['answer'], 'C')
        self.assertEqual([entry['result']['raw'] for entry in row['history']], ['', 'A 或 B'])
        self.load()
        self.assertEqual(self.queue.state()['paper']['items'][0], row)
        self.assertEqual(len(self.calls), 3)

    def test_edits_invalidate_only_affected_answers(self):
        self.send('start', paper=paper())
        rows = self.finish()
        doc = self.queue.state()['paper']
        doc['items'][0]['result']['answer'] = 'FORGED'
        doc['items'][0].update(flag=True, id='new-id')
        doc['items'][1]['q'] += '\n请确认。'
        doc['items'][2]['kind'] = '自动'
        saved = self.send('save', paper=doc)['paper']['items']
        self.assertEqual(saved[0]['result'], rows[0]['result'])
        self.assertTrue(saved[0]['flag'])
        for row in saved[1:]:
            self.assertEqual(row['status'], 'pending')
            self.assertNotIn('result', row)
            self.assertFalse(row['reviewed'])
            self.assertEqual(len(row['history']), 1)
        self.assertEqual(saved[1]['original_q'], rows[1]['q'])
        self.assertEqual(saved[1]['history'][0]['q'], rows[1]['q'])
        self.assertEqual(saved[1]['history'][0]['result'], rows[1]['result'])
        self.assertEqual(saved[2]['history'][0]['kind'], rows[2]['kind'])
        self.load()
        self.assertEqual(self.queue.state()['paper']['items'], saved)

    def test_reject_invalid_drafts_atomically(self):
        saved = self.send('save', paper=paper())
        for fields in [dict(id='F02'), dict(q=' '), dict(q=Q+'\n参考答案：A'), dict(key='forged'),
                       dict(selected='false'), dict(reviewed=1), dict(flag=[]),
                       dict(kind='unknown'), dict(q='x'*12000), dict(key=saved['paper']['items'][1]['key'])]:
            doc = deepcopy(saved['paper'])
            doc['items'][0].update(fields)
            with self.subTest(fields=list(fields)), self.assertRaises(ValueError):
                self.send('start', paper=doc)
        for index in (-1, True, 3):
            with self.assertRaises(ValueError):
                self.send('retry', index=index)
        self.assertEqual(self.queue.state(), saved)
        self.assertEqual(self.calls, [])

    def test_windows_line_endings(self):
        doc = paper()
        doc['items'][0]['q'] = Q.replace('\n', '\r\n')
        rows = self.send('save', paper=doc)['paper']['items']
        self.assertEqual(rows[0]['q'].splitlines(), Q.splitlines())

    def test_cannot_overwrite_newer_progress_or_damaged_file(self):
        stale = self.queue.state()['rev']
        s = self.send('save', paper=paper())
        self.assertNotIn('paper', self.queue.state(s['rev']))
        with self.assertRaises(ValueError):
            self.queue.command(dict(action='clear', rev=stale))
        path = self.queue.path
        path.write_bytes(b'{"items":')
        self.load()
        self.assertGreater(self.queue.state()['unreadable'],0)
        other = self.send('new',paper=paper())
        self.assertNotEqual(self.queue.path,path)
        self.assertEqual(path.read_bytes(), b'{"items":')
        path.write_bytes(b'{"rev":"x","items":[]}')
        self.load()
        self.assertEqual(self.queue.state()['unreadable'],1)
        self.assertEqual(self.queue.state()['paper']['uid'],other['paper']['uid'])
        self.assertEqual(self.queue.state()['library'],other['library'])
        self.assertEqual(path.read_bytes(), b'{"rev":"x","items":[]}')

    def test_corrupt_legacy_pointer_not_silently_replaced(self):
        self.pointer.write_bytes(b'{"items":')
        self.load()
        self.assertTrue(self.queue.state()['paper']['damaged'])
        with self.assertRaises(ValueError):
            self.send('save', paper=paper())
        self.assertEqual(self.pointer.read_bytes(), b'{"items":')
        self.send('clear')
        self.assertFalse(self.pointer.exists())


if __name__ == '__main__':
    unittest.main()
