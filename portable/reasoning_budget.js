// Mounted beside the existing 4K/8K selector, local to this page only.
const budgetBox=el('div','ram-modes');
budgetBox.id='reasoningBudget';
const budgetPair=setting('推理预算',budgetBox);
budgetPair.id='reasoningPair';
row.insertBefore(budgetPair,release);
tip(budgetPair.firstChild,'推理预算 · 单题',
    '限制模型思考时最多使用的 token 数。题目较长时会自动调低，给最终答案留空间。',
    '本页下一次提交生效，无需重载。新题沿用，刷新恢复 1024。');
function selectBudget(n){
  budgetBox.dataset.value=String(n);
  for(const b of budgetBox.children)b.setAttribute('aria-pressed',String(b.value===String(n)));
}
for(const [n,title,note] of [
  [1024,'默认','普通选择题、概念题先用这一档，沿用原来的答题设置。'],
  [2048,'多步计算','遇到代码追踪、计算或多个条件，可以给模型更多推理时间。'],
  [3072,'复杂推演','适合较难的多步推演。可能等得更久，长题在 4K 下可能用不满。']
]){
  const b=chip('',String(n));
  b.value=String(n);
  b.onclick=()=>selectBudget(n);
  tip(b,n+' · '+title,note,'只影响本页后续单题作答。预算越高不一定越准。');
  budgetBox.append(b);
}
selectBudget(1024);
