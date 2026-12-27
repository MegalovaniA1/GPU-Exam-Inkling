// A standalone, local reference. The question, prompt and retrieval results stay untouched.
(()=>{
'use strict';
const find=id=>document.getElementById(id), el=(tag,text,cls)=>{
 const node=document.createElement(tag);
 if(text!==undefined)node.textContent=text;
 if(cls)node.className=cls;
 return node;
};
const entries=window.ExamTerms, keys=new Map();
for(const item of entries){
 for(const name of [item.name,...(item.aliases||[])]){
  if(!keys.has(name))keys.set(name,[]);
  if(!keys.get(name).includes(item))keys.get(name).push(item);
 }
}
function parse(input){
 const names=[];
 for(const match of input.slice(0,24000).matchAll(/[A-Za-z_]\w*(?:(?:::|\.|->)[A-Za-z_]\w*)*/g)){
  const word=match[0],last=word.split(/::|\.|->/).pop();
  const exact=keys.get(word)||keys.get(last);
  if(!exact)continue;
  // Do not turn ordinary English verbs into operator matches inside prose.
  if(!keys.has(word)&&/^(?:asc|ascendc)[.:]/i.test(word)&&!/^AscendC::/.test(word))continue;
  if(!word.includes('.')&&!word.includes(':')&&/^(?:Add|Sub|Div|Abs|Get|Set|Init|Copy|Process|Exp|Min|Max|Mul|T|Run)$/.test(word)&&
   input.trim()!==word&&!/^\s*[<(]/.test(input.slice(match.index+word.length)))continue;
  for(const e of exact)if(!names.includes(e))names.push(e);
 }
 return names;
}
const panel=el('details');panel.id='apiLocal';
const summary=el('summary','函数速查 · CUDA / CANN');
const sub=el('div','输入名称或调用语句，或选中题面中的词。此处只查本机词表，不提交问题。','api-sub');
const bar=el('div',undefined,'api-bar');
const field=el('input');field.id='apiTerm';field.type='search';field.autocomplete='off';field.spellcheck=false;
field.setAttribute('aria-label','查 CUDA 或 CANN 函数');field.placeholder='例如 cudaMemcpyAsync、AscendC::DataCopy、q.EnQue(x)';
field.maxLength=600;
field.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();e.stopPropagation();show()}});
const press=(text,fn)=>{
 const b=el('button',text,'btn');b.type='button';b.onclick=fn;return b;
};
const area=el('div');area.id='apiCards';const info=el('div','','api-sub');info.setAttribute('role','status');
const chips=el('div',undefined,'api-chips');chips.id='apiFound';
const note=el('div','例子为用法片段，参数类型和可用性需结合课程环境及 SDK 版本。CANN 的 C 编号可在“CANN 专查”中查原文。','api-sub');
const getBoxes=()=>['scanText','q','code'].map(find).filter(e=>e&&!e.closest('[hidden]'));
const selected=()=>{
 for(const e of getBoxes()){
  const value=e.value.slice(e.selectionStart,e.selectionEnd).trim();
  if(value)return value.slice(0,600);
 }
 return '';
};
function enter(term){
 field.value=term;panel.open=true;show();panel.scrollIntoView({block:'nearest'});
}
function names(){
 const seen=getBoxes().flatMap(e=>parse(e.value));
 const items=[...new Set(seen.map(x=>x.name))];
 chips.replaceChildren();
 for(const name of items.slice(0,32))chips.append(press(name,()=>enter(name)));
 if(!items.length)chips.append(el('span','题面暂无精确命中。可以输入单个函数名，核对大小写与下划线。','api-sub'));
}
function show(){
 area.replaceChildren();const str=field.value.trim();
 if(!str){info.textContent='题面中识别到的名称';names();return}
 const hits=parse(str);
 let type='精确命中';
 if(!hits.length&&str.length>1){
  type='没有精确匹配。下列为相关拼写，请保留题目原文';
  const normalized=s=>s.toLowerCase().replace(/[1il|]/g,'l').replace(/0/g,'o');
  const input=normalized(str.replace(/\(.*$/,'').trim());
  if(input.length>=2)for(const [key,values] of keys){
   if(normalized(key).includes(input))for(const e of values)if(!hits.includes(e))hits.push(e);
  }
 }
 info.textContent=hits.length?(type+'　'+hits.length+' 条'+(hits.length>10?'，显示前 10 条':'')):'没有匹配到词条。请检查拼写，或到课程检索中继续查找。未收录不代表函数无效。';
 for(const item of hits.slice(0,10)){
  const card=el('div',undefined,'api-one');
  card.append(el('strong',item.name),el('span',item.group,'api-domain'),el('p',item.use),el('pre',item.example),el('div',item.source,'api-sub'));
  area.append(card);
 }
}
const scan=()=>{const t=selected();field.value=t||'';names();show()};
field.oninput=show;
bar.append(field,press('查选中词 / 题面',scan));
panel.append(summary,sub,bar,chips,info,area,note);
find('scanPane').after(panel);
panel.addEventListener('toggle',()=>{if(panel.open){names();show()}});
for(const box of getBoxes().concat(find('code'),find('scanText'))){
 box.addEventListener('input',()=>{if(panel.open)names()});
}
const pick=press('查识别出的函数',()=>{panel.open=true;scan();panel.scrollIntoView({block:'center'})});
pick.id='apiFromScan';find('toCode').after(pick);
})();
