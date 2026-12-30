"""Per-question limits for the primary answer only. Keep the base install immutable."""
from contextvars import ContextVar
from http.client import HTTPException
from pathlib import Path

DEFAULT = 1024
LEVELS = (DEFAULT, 2048, 3072)
ANSWER_RESERVE = 256
# These scopes end before option checking, follow-up extraction or the next question.
_selected = ContextVar('ink_selected_budget', default=DEFAULT)
_sending = ContextVar('ink_completion_budget', default=None)
_interactive = ContextVar('ink_single_page', default=False)


def pressure(result, model):
    """Estimate pressure only. Usage includes text, thinking and control tokens."""
    info = result['ink']
    if not info.get('complete'):
        return 'incomplete'
    total = info.get('output')
    budget = info.get('reasoning_budget_tokens', DEFAULT)
    if not total or not info.get('reasoning') or not budget:
        return 'unknown'
    if total * 10 < budget * 9:
        return 'normal'
    # The model's token counters belong to the original answer, even when
    # verification subsequently replaces the displayed answer.
    visible = (result.get('verification') or {}).get('original', result['answer'])
    if not isinstance(visible, str) or not visible.strip():
        return 'unknown'
    # Short answers can be classified without even calling the tokenizer.
    # Subtract a conservative upper bound on their visible token count.
    if total - len(visible.encode('utf-8')) >= budget:
        return 'likely'
    try:
        tokens = model.request('/tokenize', {
            'content': visible, 'add_special': False, 'parse_special': False,
        }, timeout=1)['tokens']
        if not isinstance(tokens, list) or not 0 < len(tokens) <= total:
            return 'unknown'
    except (OSError, RuntimeError, HTTPException, ValueError, TypeError, KeyError):
        return 'unknown'
    hidden = total - len(tokens)
    if hidden >= budget:
        return 'likely'
    return 'near' if hidden * 10 >= budget * 9 else 'normal'


def limits(ctx, size, cap, selected):
    """Reserve final text and the same 24-token margin as the original generator."""
    if selected == DEFAULT:
        return DEFAULT, cap
    available = ctx - size - 24
    # The default 4K output cap itself is 3072. Raise it only when necessary
    # to make room for the requested thinking AND a visible answer.
    output = min(available, max(cap, selected + ANSWER_RESERVE))
    if output <= DEFAULT:
        raise ValueError('题目过长，请减少附加材料或切换到 8K。')
    # At the very edge of the original input allowance, keep at least the
    # original answer space (the base generator permits down to 1208 total).
    return min(selected, max(DEFAULT, output - ANSWER_RESERVE)), output


def install(app, single):
    class BudgetHandler(app.Handler):
        def do_POST(self):
            if self.path != '/api/ask':
                return super().do_POST()
            token = _interactive.set(True)
            try:
                return super().do_POST()
            finally:
                _interactive.reset(token)

    class BudgetReader(app.ReaderEngine):
        def answer(self, d, *args, **kwargs):
            selected = d.get('reasoning_budget_tokens', DEFAULT)
            if type(selected) is not int or selected not in LEVELS:
                raise ValueError('推理预算请选择 1024、2048 或 3072。')
            token = _selected.set(DEFAULT if kwargs.get('baseline') else selected)
            try:
                result = super().answer(d, *args, **kwargs)
                if _interactive.get() and not kwargs.get('baseline'):
                    result['ink']['budget_pressure'] = pressure(result, self.runtime.model)
                return result
            finally:
                _selected.reset(token)

    class BudgetRuntime(app.Runtime):
        def generate(self, mm, size, cap, event, abort):
            requested = _selected.get()
            if requested == DEFAULT:
                return super().generate(mm, size, cap, event, abort)
            _selected.set(DEFAULT)  # consume the override on the primary pass
            applied, cap = limits(self.ctx, size, cap, requested)
            if applied != requested:
                event('status', f'当前窗口需为答案留出空间，推理上限从 {requested} 调整为 {applied}。')
            token = _sending.set(applied)
            try:
                answer, info = super().generate(mm, size, cap, event, abort)
            finally:
                _sending.reset(token)
            info.update(reasoning_budget_tokens=applied, reasoning_budget_requested=requested)
            return answer, info

    class BudgetLocal(single.FreshLocal):
        def request(self, path, data=None, timeout=35, stream=False):
            budget = _sending.get()
            if budget is not None and path == '/v1/chat/completions':
                data = {**data, 'reasoning_budget_tokens': budget}
            return super().request(path, data, timeout=timeout, stream=stream)

    render = single.simple.fresh_page
    def asset(name):
        return Path(__file__).with_name(name).read_text(encoding='utf-8')

    script = asset('reasoning_budget.js')
    review = asset('budget_review.js')
    style = asset('budget_review.css')

    def page(*args, **kwargs):
        html = render(*args, **kwargs).decode('utf-8')

        def replace(before, replacement):
            nonlocal html
            if html.count(before) != 1:
                raise RuntimeError('独立答题页面与推理预算组件的版本不一致。')
            html = html.replace(before, replacement, 1)

        def insert(before, addition):
            replace(before, addition + before)

        insert("window.addEventListener('resize',hideTip);", script + '\n')
        html = html.replace('切换后保留题目和对话，下次提问时加载模型。设置对本次服务的全部标签页生效。',
                            '内存模式与上下文由所有标签页共用。推理预算只影响本页之后提交的单题，刷新恢复 1024。', 1)
        insert('modes.inert=release.inert=working||pending;',
               'for(const button of budgetBox.children) button.disabled=working||pending;\n')
        insert("async function askInk(request,signal){", review + '\n')
        insert('<p id="inkWarning"', '<div id="budgetReview" hidden></div>\n')
        insert("window.verifyPanel?.clear();\n completedInk=null;", "budgetReview.clear();\n ")
        insert("discardResult(!!completedInk);", """
 const interrupted=budgetReview.pending();
 if(interrupted){
   discardResult();
   $('inkAnswer').hidden=false;
   finishInk(interrupted.data,interrupted.request,interrupted.history);
   return;
 }
 """)
        replace("function finishInk(data,request){","function finishInk(data,request,prior=[]){")
        insert("completedInk={q:request.q,", "budgetReview.done(data,request,prior);\n ")
        replace("async function run(raw,ask=false,initial=0,push=true,coding=false){",
                "async function run(raw,ask=false,initial=0,push=true,coding=false,retry=null){")
        replace("request.auto_check=$('autoCheck').checked;", """
   request.auto_check=$('autoCheck').checked;
   const budget=Number($('reasoningBudget')?.dataset.value||1024);
   if(retry) Object.assign(request,retry.request,{reasoning_budget_tokens:retry.next});
   else if(budget!==1024) request.reasoning_budget_tokens=budget;
   """)
        insert("const data=await askInk(request,signal);","if(retry)budgetReview.start(retry);\n   ")
        replace("finishInk(data,request);", "finishInk(data,request,budgetReview.history());")
        insert("$('inkMeta').textContent=[({single:", """
 const applied=ink.reasoning_budget_tokens||1024;
 const budgetNote=ink.reasoning_budget_requested>applied
   ? '推理上限 '+ink.reasoning_budget_requested+' → '+applied+'（预留答案空间）'
   : '推理上限 '+applied;
 """)
        insert("ink.grounded?'附资料':'直接答题',duration", "budgetNote,")
        insert('</head>', '<style>\n' + style + """
.easySettings #reasoningBudget button{font-variant-numeric:tabular-nums;min-width:50px;padding:5px 8px}
.easySettings[slot] #reasoningPair{display:none}
@media(max-width:960px){.easySettings:not([slot]){flex-wrap:wrap;gap:10px 14px}}
@media(max-width:510px){.easySettings #reasoningPair{align-items:center;flex-direction:row;gap:8px}}
</style>""")
        return html.encode('utf-8')

    single.FreshLocal = BudgetLocal
    app.Handler = BudgetHandler
    app.Runtime = BudgetRuntime
    app.ReaderEngine = BudgetReader
    single.simple.fresh_page = page
