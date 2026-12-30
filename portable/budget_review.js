// Local to the open single question. Never append an older answer to a prompt.
const budgetReview=(()=>{
 const box=$('budgetReview');
 const labels={
   normal:'未见预算触顶',
   near:'接近推理上限',
   likely:'疑似用尽推理预算',
   unknown:'推理用量未知',
   incomplete:'回答未完整生成'
 };
 let pending=null, current=null;
 const applied=data=>data.ink.reasoning_budget_tokens||1024;
 const duration=data=>Number.isFinite(data.elapsed)?' · '+data.elapsed.toFixed(1)+' 秒':'';
 function node(tag,cls,text){
   const n=document.createElement(tag);
   n.className=cls;
   if(text!==undefined)n.textContent=text;
   return n;
 }
 function clear(){
   pending=null;current=null;
   box.hidden=true;box.replaceChildren();
 }
 function history(){
   if(!pending)return [];
   const {data,history}=pending;
   return [...history,{text:data.answer,budget:applied(data),time:duration(data),complete:data.ink.complete}];
 }
 function showPrevious(items){
   for(const [i,old] of items.entries()){
     const label=(i?'第 '+(i+1)+' 次':'首答')+' · '+old.budget+old.time+(old.complete?'':' · 未完整');
     const short=old.text.length<=72&&!old.text.includes('\n');
     const card=node(short?'div':'details','budgetPrevious');
     card.append(node(short?'span':'summary','budgetLabel',label),
                 node(short?'strong':'pre','budgetOldText',old.text));
     box.append(card);
   }
 }
 function start(retry){
   pending=retry;box.hidden=false;
   box.replaceChildren(node('span','budgetPending','正在用 '+retry.next+' 重答，可随时停止。'));
   showPrevious(history());
 }
 function windowSize(){
   const n=document.querySelector('.easyContexts [aria-pressed=true]')?.dataset.ctx;
   return Number(n)||current?.data.ctx;
 }
 function refresh(){
   if(!current||pending)return;
   const {data,request,button,hint}=current;
   const cap=applied(data), ctx=windowSize();
   const target=cap<2048?2048:cap<3072?3072:0;
   const space=ctx-(data.ink.estimated??data.ink.input)-24-256;
   const room=Number.isFinite(space)?Math.max(1024,space):3072;
   const warn=['near','likely'].includes(data.ink.budget_pressure);
   const reason=data.ink.complete?'':'本次输出未完整结束，请检查题目长度或缩短回答。';
   const text=!target?'已是最高档。':room<=cap?
     (ctx===4096?'4K 剩余空间不足，可先切到 8K。':'剩余空间不足，请精简附加材料。'):
     room<target?'本题将按剩余空间调低上限。':'';
   let benefit='';
   if(warn&&target&&room>cap){
     if(cap===1024&&room>=2048&&data.ink.budget_pressure==='likely'){
       benefit='这类题提高预算后，正确率可能明显提升。重答也可能改错，请对照首答。';
     }else if(target===3072){
       benefit='升至 3072 的收益尚未验证。';
     }else benefit='提高预算可能有帮助。';
   }
   hint.textContent=reason||benefit+(warn||target?text:'');
   hint.title=cap===1024&&room>=2048&&data.ink.budget_pressure==='likely'?
     '12 道疑似触顶题实测，1024 答对 4 题，2048 答对 8 题。5 题由错转对，1 题由对转错。':'';
   hint.hidden=!hint.textContent;
   button.hidden=!target||room<=cap||!data.ink.complete;
   button.disabled=$('askBtn').disabled||!!document.querySelector('.easySettings[aria-busy=true]');
   button.textContent=target?'用 '+target+' 重答':'';
   button.onclick=()=>{
     if(button.disabled||button.hidden||current?.button!==button||searchCtrl)return;
     if($('q').value!==request.q||$('codeMode').checked!==request.code_mode||
        (request.code_mode&&$('code').value!==request.code)){
       notice('题目或代码已修改，请重新提交。','warn');return;
     }
     button.disabled=true;
     // Run the same independent question with just one override, without
     // changing the default selector or adding anything to the transcript.
     run(request.q,true,0,true,request.code_mode,
         {request,data,history:current.history,next:target});
   };
 }
 function done(data,request,prior){
   clear();
   const status=data.ink.complete?data.ink.budget_pressure:'incomplete';
   const bar=node('div','budgetBar');
   const badge=node('span','budgetState',labels[status]||labels.unknown);
   badge.dataset.level=status||'unknown';badge.setAttribute('role','status');
   badge.title='根据总生成量扣除可见答案后估计，含少量控制标记。接近上限不代表答错，未触顶也不代表答对。';
   const hint=node('span','budgetHint');
   const button=node('button','budgetRetry');
   button.id='budgetRetry';button.type='button';
   button.title='沿用上次的题目、代码和答题选项，不把上一次的答案发给模型。仅本次提高预算。';
   bar.append(badge);
   if(prior.length){
     const same=data.answer.trim()===prior[0].text.trim();
     bar.append(node('span','budgetChange',same?'重答与首答一致':'重答与首答不同，请核对'));
   }
   bar.append(hint,button);
   box.append(bar);showPrevious(prior);box.hidden=false;
   current={request:{...request},data,history:prior,button,hint};
   refresh();
 }
 // The window can change while a completed answer is still displayed.
 // Re-evaluate room without changing the earlier answer or its budget label.
 const watcher=new MutationObserver(refresh);
 watcher.observe($('askBtn'),{attributes:true,attributeFilter:['disabled']});
 function watchWindow(){
   const row=document.querySelector('.easySettings');
   if(row)watcher.observe(row,{subtree:true,attributes:true,attributeFilter:['aria-pressed','aria-busy']});
 }
 window.addEventListener('load',watchWindow,{once:true});
 return {done,clear,start,history,pending:()=>pending};
})();
