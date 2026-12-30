"""Exercise the actual installed pipeline with only the model transport stubbed out."""
import http.client
import io
import json
from pathlib import Path
import sys
from unittest.mock import Mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import answer_stream
import reasoning_budget as budget
import runtime_adapter


def pressure_checks():
    """The same number of generated tokens can mean long prose or long thinking."""
    def run(output, text='A', **kwargs):
        data = {'answer': text, 'ink': dict(complete=True, output=output, reasoning=50)}
        data['ink'].update(kwargs)
        return budget.pressure(data, model)

    model = Mock()
    assert run(320) == 'normal'
    assert run(1032) == 'likely'
    assert run(1033, 'ABC') == 'likely'
    assert run(2056, reasoning_budget_tokens=2048) == 'likely'
    assert run(1024, reasoning_budget_tokens=2048) == 'normal'
    assert run(0) == run(1032, reasoning=0) == 'unknown'
    assert run(3072, complete=False) == 'incomplete'
    model.request.assert_not_called()
    model.request.return_value = {'tokens': [5]}
    assert run(922) == 'normal' and run(923) == 'near'
    assert run(1024) == 'near'
    assert run(1530, reasoning_budget_tokens=1616) == 'near'
    model.request.return_value = {'tokens': [1] * 725}
    assert run(1032, '长回答' * 250) == 'normal'
    # Use pre-verification text when a tool changed a long answer to a letter.
    result = dict(answer='B', verification={'original':'长回答' * 250},
                  ink=dict(complete=True, output=1032, reasoning=50))
    assert budget.pressure(result, model) == 'normal'
    model.request.assert_called_with('/tokenize',
        {'content':result['verification']['original'],'parse_special':False,'add_special':False},timeout=1)
    model.request.side_effect = TimeoutError()
    assert budget.pressure(result, model) == 'unknown' and result['answer'] == 'B'
    print('PASS: short and long answers, near/capped, incomplete, tool correction, missing usage and tokenizer failure.')


def fixture(root):
    sys.path[:0] = [str(root / 'Photo'), str(root)]
    runtime_adapter.prepare(root)
    import single_camera as cam
    app = runtime_adapter.configure(root, cam.install(), 'cpu')
    answer_stream.install(app, cam.single.simple)
    budget.install(app, cam.single)
    engine = app.ReaderEngine(4096)
    rt = engine.runtime
    calls = []

    def fake(path, data=None, timeout=35, stream=False):
        assert path == '/v1/chat/completions' and stream
        calls.append(data)
        line = dict(choices=[dict(delta=dict(content='B', reasoning_content='sample'), finish_reason='stop')],
                    usage=dict(prompt_tokens=320, completion_tokens=1032))
        return io.BytesIO(), io.BytesIO(b'data: '+json.dumps(line).encode()+b'\ndata: [DONE]\n')

    import ink_runtime
    ink_runtime.Local.request = staticmethod(fake)
    rt.load = lambda event, abort: None
    rt.guard = lambda: None
    rt.tokens = lambda mm: 320
    rt.moe, rt.classic = 0, False
    return app, cam.single.simple, engine, calls


def http_checks(app, simple, engine, calls):
    with app.web(engine, 0) as srv:
        srv.attached = False
        srv.cann_assets, srv.diagrams = simple.assets()
        origin = 'http://127.0.0.1:' + str(srv.server_port)

        def call(request=None):
            conn = http.client.HTTPConnection('127.0.0.1', srv.server_port, timeout=5)
            try:
                if request is None:
                    conn.request('GET', '/')
                else:
                    conn.request('POST', '/api/ask', json.dumps(request),
                                 {'Origin': origin, 'Content-Type': 'application/json'})
                res = conn.getresponse()
                assert res.status == 200
                return res.read()
            finally:
                conn.close()

        html = call()
        for marker in (b'id="budgetReview"', b'const budgetReview=', b'async function askInk(',
                       b'budgetReview.done(', b'budgetReview.start('):
            assert html.count(marker) == 1
        entry = dict(q='Which? A. x B. y', stream=True)
        for budget_value, state in [(1024, 'likely'), (2048, 'normal'), (1024, 'likely')]:
            body = dict(entry)
            if budget_value != 1024:
                body['reasoning_budget_tokens'] = budget_value
            reply = json.loads(call(body).splitlines()[-1])['data']
            assert reply['answer'] == 'B' and reply['ink']['budget_pressure'] == state
            assert calls[-1].get('reasoning_budget_tokens', 1024) == budget_value
        assert calls[-1] == calls[-3] and calls[-1]['messages'] == calls[-2]['messages']
        assert 'budget_pressure' not in engine.answer(app.validate(entry))['ink']
        print('PASS: installed page, three HTTP answers, independent prompts and non-web isolation.')


def test(root):
    app, simple, engine, calls = fixture(root)
    try:
        rt = engine.runtime
        q = app.validate(dict(q='1+1=? A.1 B.2', auto_check=False))
        field = 'reasoning_budget_tokens'
        for invalid in [True, -1, 0, '2048', 1024.0, None, 3073]:
            try:
                engine.answer({**q, field: invalid})
                raise AssertionError('Invalid input accepted')
            except ValueError:
                pass
        assert not calls
        for selected in (None, 2048, 3072, 1024, None):
            req = q if selected is None else {**q, field: selected}
            info = engine.answer(req)['ink']
            body = calls[-1]
            assert body['cache_prompt'] is False
            assert body['max_tokens'] == (3328 if selected == 3072 else 3072)
            assert body.get(field) == (selected if selected in (2048, 3072) else None)
            assert info.get(field) == body.get(field)
            assert info['complete']
            assert {k:v for k,v in body.items() if k != field} == {**calls[0], 'max_tokens': body['max_tokens']}
        assert calls[0] == calls[-1] == calls[-2]
        rt.tokens = lambda mm: 2200
        result = engine.answer({**q, field: 3072})
        assert result['ink'][field] == 1616 and result['ink']['reasoning_budget_requested'] == 3072
        assert calls[-1]['max_tokens'] == 1872 and calls[-1][field] == 1616
        # In the same request, later tool/extraction passes must use old caps.
        parent = type(engine).__mro__[1]
        original = parent.answer
        def two_pass(self, data):
            for i in range(2):
                rt.generate([], 100, 2048, lambda *a: None, lambda: None)
        parent.answer = two_pass
        engine.answer({**q, field: 2048})
        assert calls[-2][field] == 2048 and field not in calls[-1]
        assert calls[-1]['max_tokens'] == 2048
        parent.answer = original
        def abort():
            raise RuntimeError('stop')
        try:
            engine.answer({**q, field: 3072}, abort=abort)
            raise AssertionError('should have stopped')
        except RuntimeError as exc:
            assert str(exc) == 'stop'
        engine.answer(q)
        assert field not in calls[-1] and budget._sending.get() is None
        rt.ctx = 8192
        info = engine.answer({**q, field: 3072})['ink']
        assert info[field] == 3072 and calls[-1]['max_tokens'] == 4096
        rt.ctx = 4096
        rt.tokens = lambda mm: 320
        http_checks(app, simple, engine, calls)
        for ctx, base in [(4096, 3072), (8192, 4096)]:
            for size in range(0, ctx-1232+1):
                cap = min(base, ctx-size-24)
                for value in budget.LEVELS:
                    actual, limit = budget.limits(ctx, size, cap, value)
                    assert 1024 <= actual <= value
                    assert cap <= limit <= ctx-size-24
                    assert limit-actual >= min(256, cap-1024)
        print('PASS: validated requests, identical default, no prompt changes, 4K/8K limits, verification and cancellation isolation.')
    finally:
        engine.close()


if __name__ == '__main__':
    pressure_checks()
    test(Path(sys.argv[1]).resolve(strict=True))
