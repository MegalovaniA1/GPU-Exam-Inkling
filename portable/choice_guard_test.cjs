'use strict';
const assert = require('node:assert/strict');
const guard = require('./choice_guard.js');
let checks=0;
function ok(q,kind) {
  assert.equal(guard.hint(q,kind),'',q);
  checks++;
}
function warn(q,reason,kind) {
  assert.match(guard.hint(q,kind),reason,q);
  checks++;
}

// Never infer the number of alternatives from the rest of a paper.
ok('A::load(x);\nB::store(y);');
ok('【单选】threadIdx.x\nA. 0xFF\nB. 0x22');
warn('【单选】哪项是合法数字？\nA. 0xFFE\nB. OxFFF',/易混/);
warn('【单选】哪个是线程号？\nA. threadldx.x\nB. blockIdx.x',/易混/);
ok('【单选】哪个成立？\nA. 甲\nB. 乙\nC. 丙');
ok('选两项。\nA. 甲\nB. 乙\nC. 丙\nD. 丁\nE. 戊','多选');
ok('请选择\nA、是 B、否','单选');
ok('【多选】甲乙丙？\n（Ａ）甲\n（Ｂ）乙\n（Ｃ）丙');
ok('【单选】甲乙丙？ A.1 B.2 C.3');
ok('【单选】选择合适答案 A. 甲\nB. 乙\nC. 丙');
ok('选择合适答案 A. 甲\nB. 乙\nC. 丙');
ok('以下哪个选项正确？\nA. 向量 A.x\nB. 向量 B.y');
ok('示例代码\nA.foo();\nC.bar();');
ok('【单选】\n**A.** 1\n**B.** 2');
ok('【单选】\nA.\n  1\nB.\n  2');
ok('【单选】\nA. a.x + b.y\nB. B.x\nC. (a) == (b)');
ok('【单选】\nA.foo[0]\nB.foo[1]\nC.foo[2]');
ok('【单选】\nA.cudaMemcpy(dst,src,n,kind)\nB.cudaFree(dst)');
ok('【单选】\nA. a[i] > b.y\nB. v.x == v.y\nC. (c)');
ok('【单选】\nA. (a + b)\nB. (a) == (b)');
ok('【多选】\nA.\n~~~cpp\nA.x=a.w;\n~~~\nB. 其他');
ok('解释下列代码。\nint n = a.x + b.y;\nx = (a) + (b);\nfoo(a);');
ok('输出是什么？\n~~~cpp\nA. not an option\nc. not an option\n~~~');
ok('为什么这里需要同步？\nA.x = B.y;\nB.z = A.w;');
ok('如何选优化策略？\nfloat x = static_cast<float>(f);\nif (a) return (c);');
ok('解释这个代码片段\nA. something\nC. something','问答');
ok('请给出两个方案\nA. 写核函数\nC. 写测试','编程');
ok('这是一道普通问答题。');
ok('');
ok('','单选');

// Coverage includes OCR punctuation, broken labels and typed fixes.
warn('〖 单选 〕 图中线程有几个？',/未识别到选项/);
warn('（不定项 〕 图中线程有几个？',/未识别到选项/);
warn('多项选择题：哪些成立？',/未识别到选项/);
warn('哪些说法成立？',/未识别到选项/,'不定项');
warn('下列哪个选项正确？',/未识别到选项/);
warn('【单选】只有一项\nA. 128',/仅读到选项 A/);
warn('【单选】三个分支\nA. x\nB. y\nD. z',/缺少 C/);
warn('单选题：以下四个选项中正确的是？\nA. x\nB. y\nC. z',/缺少 D/);
warn('【单选】\nA. 1\nC. 3\nD. 4',/缺少 B/);
warn('A. a B. b D. d',/缺少 C/);
warn('B. 2\nC. 3',/缺少 A/);
warn('A. 1\nD. 4',/缺少 B、C/);
warn('A. foo\nB. bar\nA. baz\nD. qux',/A 重复/);
warn('A. foo\nB. bar\nA. baz\nD. qux',/缺少 C/);
warn('A. 2\nC. 1\nB. 1',/顺序异常/);
warn('A. 2\nb. 1\nC. 1',/小写标记 b/);
warn('A. 2\nB. \nC. 1',/B 内容为空/);
warn('A.    B. 123    C. 1',/A 内容为空/);
warn('A. 2\nB. 1\nC. ',/C 内容为空/);
warn('【不定项】\n[A] 甲\n[C] 丙',/缺少 B/);
warn('【单选】\n(Ａ) 1\n(Ｃ) 3',/缺少 B/);
warn('【单选】\nA. -2\nB. -1\nD. 0',/缺少 C/);

const row={id:'N3',q:'A. 1\nC. 3',kind:'单选',warnings:['选项重复或不连续，可能包含多道题，请检查。','共用材料。']};
const original=JSON.stringify(row);
assert.match(guard.summary([row]),/N3/);
assert.deepEqual(guard.hints(row),['共用材料。','请核对选项，缺少 B。']);
assert.equal(JSON.stringify(row),original);
row.reviewed=true;
assert.equal(guard.summary([row]),'');
assert.match(guard.hints(row).join(''),/缺少 B/);
row.reviewed=false;
row.q='A. 1\nB. 2\nC. 3';
assert.deepEqual(guard.hints(row),['共用材料。']);
assert.equal(guard.summary([row]),'');
row.kind='问答';
row.q='A. a\nD. d';
assert.equal(guard.summary([row]),'');
row.kind='单选';
assert.match(guard.summary([row]),/N3/);
const rows=Array.from({length:20},(_,i)=>({...row,id:String(i+1)}));
assert.match(guard.summary(rows),/等 20 题/);
console.log('Choice guard passed '+checks+' text cases and 10 live row checks.');
