// Local camera controls. Suggestions only change text when explicitly selected.
(()=>{
 'use strict';
 const $=id=>document.getElementById(id);
 const dialog=$('cameraDialog'),video=$('camVideo'),cam=$('camText'),scan=$('scanText');
 if(!dialog||!cam||!video||window.cameraUI)return;
 const element=(name,cls='',value='')=>{
   const e=document.createElement(name);e.className=cls;e.textContent=value;return e;
 };
 function button(label,title,click){
   const b=element('button','photoTool',label);
   b.type='button';b.title=title;b.onclick=click;return b;
 }
 const style=element('style');
 style.textContent=[
  '#cameraDialog.lamp::backdrop{background:white}#cameraDialog.lamp{box-shadow:none}',
  '#cameraDialog.lamp #camPaper{background:white}',
  '#camQuality{font-size:14px;line-height:1.5;color:#425e6b;font-weight:600;margin:6px 0}',
  '#camQuality[data-state="ready"]{color:#006653}',
  '#camQuality:is([data-state="motion"],[data-state="dark"],[data-state="blur"],[data-state="empty"]){color:#934408}',
  '#cameraDialog .camExtras,.symbolKeys,.ocrHints{display:flex;align-items:center;flex-wrap:wrap;gap:6px}',
  '.symbolKeys[hidden],.ocrHints:empty{display:none!important}',
  '.symbolKeys,.ocrHints:not(:empty){margin:6px 0}.ocrHints{font-size:13px;color:#874304}',
  'button.photoTool{font:inherit;font-size:14px;line-height:1.5;cursor:pointer;color:#184959;background:#f4f8fa;padding:4px 9px;min-height:30px;border-radius:7px;border:1px solid #ccdde1}',
  'button.photoTool:hover,button.photoTool:focus-visible{border-color:#007764;background:#edf8f5}',
  'button.photoTool[aria-pressed="true"]{background:#006a5c;border-color:#006a5c;color:white}',
  '.symbolKeys button.photoTool{min-width:33px;font-size:16px;padding:2px 8px}',
  'button.photoTool.symbolToggle{color:#00695c;background:#f2faf7;border-color:#c7e1db;font-size:14px;white-space:nowrap}',
  '.ocrHints button.photoTool{background:#fff6e4;color:#884509;border-color:#ebd0a0;font-size:13px}',
  '.symbolKeys small{display:block;color:#5e7480;font-size:13px}',
  '#cameraDialog .camExtras button:disabled{cursor:wait;opacity:.65}',
  '#cameraDialog.reviewing #camPaper{align-self:start}',
  '.questionLabel .symbolToggle{margin-right:auto}',
  '#camReview .camEditTools{display:flex;justify-content:space-between;align-items:center;gap:6px}',
  '@media(max-height:800px){#cameraDialog:not(.reviewing) #camPaper video{max-height:46vh}}',
  '@media(max-width:760px){.questionLabel{flex-wrap:wrap}#cameraDialog .camExtras{gap:4px}.camExtras .photoTool{padding-inline:6px}}'
 ].join('\n');
 document.head.append(style);
 const quality=element('div');quality.id='camQuality';quality.hidden=true;
 $('camStatus').after(quality);
 const extra=element('div','camExtras');extra.hidden=true;
 $('camRotate').before(extra);
 let live=false, opened=0;
 const on=b=>b.getAttribute('aria-pressed')==='true';
 function toggle(id,label,title,action){
   const b=button(label,title,()=>{if(live){b.setAttribute('aria-pressed',String(!on(b)));action(on(b))}});
   b.id=id;b.setAttribute('aria-pressed','false');extra.append(b);return b;
 }
 const guide=()=>{if(live){opened=performance.now();window.frameGuide?.start(video)}};
 const lamp=toggle('camLamp','屏幕补光','让预览周围变白，不改变系统亮度',enabled=>{
   dialog.classList.toggle('lamp',enabled);guide();
 });
 const mirror=toggle('camMirror','镜像','仅在预览文字左右颠倒时启用',()=>{orient();guide()});
 const auto=toggle('camAuto','自动拍照','只在画面清晰、稳定后拍一张，仍需手动确认答题',guide);
 function orient(){
   // Mirror the source before rotation, both here and on the captured canvas.
   const raw=video.style.transform.replace(/\s*scaleX\(-1\)$/,'');
   video.style.transform=raw+(on(mirror)?' scaleX(-1)':'');
 }
 $('camRotate').addEventListener('click',()=>{if(live)queueMicrotask(()=>{orient();guide()})});
 video.addEventListener('papersteady',()=>{
   if(live&&dialog.open&&!document.hidden&&on(auto)&&performance.now()-opened>=650&&!$('camShutter').disabled){
     $('camShutter').click();
   }
 });
 function stop(){
   live=false;window.frameGuide?.stop();
   dialog.classList.remove('lamp');extra.hidden=quality.hidden=true;quality.textContent='';
 }
 function view(mode){
   if(mode!=='live'){stop();return}
   live=true;extra.hidden=quality.hidden=false;
   for(const b of extra.children)b.disabled=false;
   dialog.classList.toggle('lamp',on(lamp));orient();guide();
 }
 async function capture(source,active){
   live=false;window.frameGuide?.stop();
   auto.setAttribute('aria-pressed','false');
   for(const b of extra.children)b.disabled=true;
   $('camRotate').hidden=true;
   quality.dataset.state='hold';quality.textContent='正在选取清晰画面，请保持试卷不动…';
   try{return await window.frameGuide?.best(source,active)}
   catch{return null}
 }
 // Keep the original character range, even when a button takes keyboard focus.
 const upper='⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁽⁾ⁿⁱ',lower='₀₁₂₃₄₅₆₇₈₉₊₋₍₎ₙᵢ',plain='0123456789+-()ni';
 function change(area,a,b,content,selection='end'){
   if(area.disabled||area.readOnly||!content)return false;
   if(area.maxLength>0&&area.value.length+content.length-b+a>area.maxLength)return false;
   area.focus({preventScroll:true});area.setRangeText(content,a,b,selection);
   area.dispatchEvent(new Event('input',{bubbles:true}));return true;
 }
 function symbols(area,target){
   if(!area||!target||$(area.id+'Symbols'))return;
   const row=element('div','symbolKeys');row.id=area.id+'Symbols';row.hidden=true;
   const title='在光标处插入符号，或选中数字后转为上标、下标';
   const more=button('x² 符号',title,()=>{row.hidden=!row.hidden;more.setAttribute('aria-expanded',String(!row.hidden))});
   more.classList.add('symbolToggle');more.id=area.id+'SymbolToggle';
   more.setAttribute('aria-controls',row.id);more.setAttribute('aria-expanded','false');
   if(area===cam){
     const header=element('div','camEditTools');target.before(header);header.append(target,more);
   }
   else if(area===scan)area.before(more);
   else target.after(more);
   (area.closest('.searchBox')||area).after(row);
   const notice=element('small','','选中数字可转上标或下标');notice.setAttribute('role','status');
   function insert(key){
     const a=area.selectionStart,b=area.selectionEnd,s=area.value.slice(a,b);
     let typed=key;
     if(key==='上标'||key==='下标'||key==='还原'){
       if(!s){notice.textContent='先选中数字、正负号或括号。';area.focus();return}
       const dest=key==='上标'?upper:key==='下标'?lower:plain;
       typed=Array.from(s,x=>{
         const pos=[plain,upper,lower].reduce((p,t)=>Math.max(p,t.indexOf(x)),-1);
         return pos<0?x:dest[pos];
       }).join('');
       if(typed===s){notice.textContent='可转换数字、正负号、括号及 n、i。';area.focus();return}
     }
     if(['⌈⌉','⌊⌋','√()'].includes(key))typed=key.slice(0,-1)+s+key.slice(-1);
     if(!change(area,a,b,typed)){notice.textContent='文字超出输入限制或暂不可编辑。';return}
     if(typed.endsWith('⌉')||typed.endsWith('⌋')||typed.startsWith('√(')){
       if(!s)area.setSelectionRange(a+typed.length-1,a+typed.length-1);
     }
     notice.textContent='选中数字可转上标或下标';
   }
   for(const key of ['²','³','ⁿ','上标','下标','还原','×','÷','±','√()','≤','≥','≠','≈','⌈⌉','⌊⌋','log₂','π','μ']){
     const b=button(key,['上标','下标','还原'].includes(key)?'转换选中内容的上下标':'插入 '+key,()=>insert(key));
     b.onmousedown=e=>e.preventDefault();row.append(b);
   }
   row.append(notice);
 }
 const saved=new Map();
 function hints(area){
   const box=$(area.id+'Hints');if(!box)return;
   const value=area.value;box.replaceChildren();
   if(!value||value.length>12000)return;
   const original=saved.get(area);
   function offer(at,word,proposal,label){
     if(box.childElementCount>=4||value.slice(at,at+word.length)!==word)return;
     if(!box.childElementCount)box.append('核对后可替换');
     const b=button(word+' → '+proposal,label+'，点击只改这一处',()=>{
       if(area.value!==value)return;
       change(area,at,at+word.length,proposal,'select');
     });
     box.append(b);
   }
   if(original?.items?.length){
     const lines=value.split('\n');
     const source=original.value.split('\n');
     for(const [oldNum,word,proposal] of original.items){
       const line=source[oldNum-1];if(!line||!word||line.split(word).length!==2)continue;
       const num=original.value===value?oldNum:lines.indexOf(line)+1;
       if(!num||lines.lastIndexOf(line)!==num-1)continue;
       const start=lines.slice(0,num-1).reduce((n,s)=>n+s.length+1,0);
       offer(start+line.indexOf(word),word,proposal,'第 '+num+' 行疑似上下标');
     }
   }
   // A tiny raised zero is sometimes returned as a degree symbol. Never
   // change a normal angle such as 90°, or turn ^ in CUDA into exponentiation.
   for(const m of value.matchAll(/[0-9][⁰¹²³⁴⁵⁶⁷⁸⁹]+°(?![CF])/g)){
     offer(m.index,m[0],m[0].slice(0,-1)+'⁰','疑似上标零，请对照原图');
     if(box.childElementCount>=4)break;
   }
   const words={GFU:'GPU',CUD4:'CUDA',kemel:'kernel',threadldx:'threadIdx',blockldx:'blockIdx','blockDim.×':'blockDim.x','gridDim.×':'gridDim.x'};
   for(const m of value.matchAll(/\b(?:GFU|CUD4|kemel|threadldx|blockldx)\b|\b(?:blockDim|gridDim)\.×/g)){
     offer(m.index,m[0],words[m[0]],'第 '+value.slice(0,m.index).split('\n').length+' 行疑似误读');
     if(box.childElementCount>=4)break;
   }
 }
 function remember(area,items,value){
   if(area){saved.set(area,{value,items:items||[]});hints(area)}
 }
 function init(){
   symbols($('q'),document.querySelector('.questionLabel label')||$('q')?.closest('.searchBox'));
   symbols(cam,dialog.querySelector('label[for="camText"]'));symbols(scan,scan);
   for(const a of [cam,scan]){
     if(!a)continue;
     const box=element('div','ocrHints');box.id=a.id+'Hints';a.after(box);
     a.addEventListener('input',()=>hints(a));
   }
   if(scan&&$('scanEdit'))new MutationObserver(()=>{
     if($('scanEdit').hidden)saved.delete(scan);
     hints(scan);
   }).observe($('scanEdit'),{attributes:true,attributeFilter:['hidden']});
 }
 window.cameraUI={view,stop,capture,flipped:()=>on(mirror),check:()=>hints(cam),
   scripts:(items,value)=>remember(cam,items,value),scanScripts:(items,value)=>remember(scan,items,value),
   close:()=>{
     stop();saved.delete(cam);
     for(const b of extra.children)b.setAttribute('aria-pressed','false');
     video.style.transform='';
   }};
 window.addEventListener('DOMContentLoaded',()=>setTimeout(init,0),{once:true});
})();
