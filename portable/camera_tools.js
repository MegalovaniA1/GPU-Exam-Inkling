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
  '#camReview .camEditTools{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:6px}',
  '.questionLabel,.singleTitle{flex-wrap:wrap}.sharedCodeBtns{display:inline-flex;gap:4px;align-items:center;flex-wrap:wrap}',
  '.sharedCodeBtns[hidden],.sharedCodeBtns button[hidden],#sharedCodePanel button[hidden]{display:none!important}',
  'button.photoTool.sharedInsert,#sharedCodePanel .sharedSave{background:#006a5c;color:white}',
  '#sharedCodePanel{box-sizing:border-box;color:#193c4c;width:min(660px,94vw);max-height:92dvh;border:1px solid #cbdbe0;border-radius:14px;padding:20px}',
  '#sharedCodePanel::backdrop{background:#09253388}#sharedCodePanel h2{font-size:19px;margin:0}',
  '#sharedCodePanel p{font-size:14px;line-height:1.55;margin:9px 0;color:#496070}',
  '#sharedCodePanel textarea{box-sizing:border-box;width:100%;height:min(31vh,270px);font:16px/1.5 Consolas,monospace;resize:vertical;padding:8px;color:#153342;background:white;border:1px solid #99acb8;border-radius:8px}',
  '#sharedCodePanel .sharedActions{display:flex;align-items:center;flex-wrap:wrap;gap:8px}#sharedCodeCancel{margin-left:auto}',
  '#sharedCodePanel [hidden]{display:none!important}#sharedCodePanel{overflow:auto}#sharedCodePanel.withPhotos{width:min(1030px,96vw)}',
  '#sharedCodePanel button:disabled{opacity:.53;cursor:default}#sharedCodePanel button{white-space:normal}',
  '#sharedCodePanel .sharedBar{display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin:9px 0}',
  '#sharedCodeSnap{font-weight:650;background:#e2f6ef;border-color:#89c4b4;color:#065e50}',
  '#sharedCodeTrim{background:#fff4df;border-color:#deb56b;color:#7e4604}',
  '#sharedCodePanel .sharedWork{display:grid;grid-template-columns:minmax(0,1fr);gap:10px}',
  '#sharedCodePanel.withPhotos .sharedWork{grid-template-columns:minmax(0,2fr) minmax(0,3fr)}',
  '#sharedCodePanel.withPhotos textarea{height:min(44vh,430px)}#sharedCodePanel textarea{margin:0;tab-size:4}',
  '#sharedCodePanel .sharedPhotos{display:flex;gap:6px;flex-direction:column;min-height:0}',
  '#sharedCodePanel .sharedTabs{display:flex;gap:6px;flex-wrap:wrap;align-items:center;font-size:13px;color:#476877}',
  '#sharedCodePanel .sharedSheet{position:relative;display:block;flex:1;min-height:100px;background:#edf3f5;border-radius:8px;border:1px solid #d6e2e8;padding:0;width:100%;cursor:zoom-in}',
  '#sharedCodePanel .sharedSheet canvas{position:absolute;inset:0;object-fit:contain;width:100%;height:100%}',
  '#sharedCodeZoom{padding:6px;max-width:97vw;max-height:94dvh;overflow:auto;background:white;border:0;border-radius:8px}#sharedCodeZoom::backdrop{background:#0c243acc}',
  '#sharedCodeZoom canvas{display:block;max-width:none;cursor:zoom-out}#sharedCodeZoom button{position:sticky;left:0;top:0;z-index:1}',
  '@media(max-width:730px){#sharedCodePanel{padding:12px}#sharedCodePanel.withPhotos .sharedWork{grid-template-columns:minmax(0,1fr)}#sharedCodePanel .sharedSheet{height:17vh;flex:auto}#sharedCodePanel.withPhotos textarea{height:26vh;font-size:15px}#sharedCodePanel p{margin:5px 0}#sharedCodePanel .sharedActions{gap:5px}}',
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
   const group=$('camTextSharedGroup');
   if(group)group.hidden=mode!=='review'||!!window.closeupCamera?.active();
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
     const b=button(word.replace(/[ \t]+/g,' ')+' → '+proposal,label+'，点击只改这一处',()=>{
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
       offer(start+line.indexOf(word),word,proposal,'第 '+num+' 行疑似误读，请对照原图');
     }
   }
   // A tiny raised zero is sometimes returned as a degree symbol. Never
   // change a normal angle such as 90°, or turn ^ in CUDA into exponentiation.
   for(const m of value.matchAll(/[0-9][⁰¹²³⁴⁵⁶⁷⁸⁹]+°(?![CF])/g)){
     offer(m.index,m[0],m[0].slice(0,-1)+'⁰','疑似上标零，请对照原图');
     if(box.childElementCount>=4)break;
   }
   // Suggestions only. Require the same variable to start the loop condition.
   for(const m of value.matchAll(/\bfor\s*\(\s*((?:int|long|unsigned|size_t)([A-Za-z_]\w{0,20}))\s*=[^;\n]{1,100};\s*([A-Za-z_]\w*)\b/g)){
     if(m[2]===m[3])offer(m.index+m[0].indexOf(m[1]),m[1],m[1].slice(0,-m[2].length)+' '+m[2],'循环变量与类型可能粘在一起');
   }
   for(const m of value.matchAll(/;[ \t]{10,}[A-Za-z][ \t]*$/gm)){
     const before=value.slice(value.lastIndexOf('\n',m.index)+1,m.index);
     if(/(?:\b(?:int|float|double|long|unsigned|size_t)\b|=)/.test(before)&&!/(?:\/\/|\/\*|["'])/.test(before)){
       offer(m.index,m[0],';','第 '+value.slice(0,m.index).split('\n').length+' 行末尾可能混入了杂点');
     }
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
 // Keep the actual editable text as the source of truth. Offsets mark only
 // the newlines inserted by an append, never any characters from the OCR.
 function sharedPages(editor,field,note,refresh){
   const bar=element('div','sharedBar'),work=element('div','sharedWork');
   const photos=element('div','sharedPhotos'),tabs=element('div','sharedTabs');
   const zoom=element('dialog'),sheet=button('','放大当前原图',()=>{});
   sheet.className='sharedSheet';sheet.setAttribute('aria-label','放大当前原图');
   zoom.id='sharedCodeZoom';zoom.setAttribute('aria-label','放大核对共用代码');
   zoom.append(button('关闭大图','返回合并稿',()=>zoom.close()));
   photos.append(tabs,sheet);work.append(photos,field);
   let before='',cuts=[],undo=null,busy=false,session=0,total=0;
   const images=[];
   function tool(id,label,title,fn){
     const b=button(label,title,fn);b.id='sharedCode'+id;bar.append(b);return b;
   }
   const snap=tool('Snap','拍照识别','打开摄像头，采用后接到当前文字末尾',()=>capture());
   const input=element('input');input.type='file';input.id='sharedCodeFile';input.hidden=true;
   input.accept='image/png,image/jpeg,image/webp';
   tool('Browse','选择图片','一次选一张，沿用本机离线识别',()=>input.click());
   input.onchange=()=>{const f=input.files?.[0];input.value='';if(f)capture(f)};
   bar.append(input);
   const swap=tool('Swap','交换前后','交换最后两段文字，不修改段内的代码',()=>{
     if(!cuts.length)return;
     const pos=cuts.pop(),a=(cuts.at(-1)??-1)+1;
     const s=field.value,left=s.slice(a,pos),right=s.slice(pos+1);
     const next=cuts.concat(a+right.length);
     cuts.push(pos);
     changeDraft(s.slice(0,a)+right+'\n'+left,next,a+right.length+1,'已交换最后两段。图片按拍摄顺序编号。');
   });
   const trim=tool('Trim','去掉重叠行','只移除后页开头标出的重复行',()=>{
     const match=overlap();
     if(!match)return;
     const s=field.value;
     changeDraft(s.slice(0,match.start)+s.slice(match.end),cuts.slice(),match.start,
       '已去掉后页开头的 '+match.n+' 行，请检查连接处。');
   });
   const back=tool('Undo','撤销','撤销最近一次加页、调序或去重',()=>{
     if(!undo)return;
     if(undo.after!==field.value&&!confirm('撤销会同时丢弃这一步之后的手动修改。确定撤销吗？'))return;
     const prev=undo;undo=null;cuts=prev.cuts;
     if(prev.added){
       if(images.at(-1)?.no===total)releaseImage(images.pop());
       total--;showImage(images.at(-1));
     }
     write(prev.value,prev.pos,'已恢复操作前的文字。');
   });
   const releaseImage=entry=>{entry.canvas.width=entry.canvas.height=1};
   function showImage(entry){
     tabs.replaceChildren();sheet.replaceChildren();
     photos.hidden=!entry;editor.classList.toggle('withPhotos',!!entry);
     if(!entry)return;
     for(const photo of images){
       const b=button('图 '+photo.no,'按拍摄顺序查看原图',()=>showImage(photo));
       b.setAttribute('aria-pressed',String(photo===entry));tabs.append(b);
     }
     tabs.append(element('span','',total>2?'最近两张 · 点击放大':'点击图片放大'));
     sheet.append(entry.canvas);
   }
   sheet.onclick=()=>{
     if(!sheet.firstChild||zoom.open)return;
     zoom.append(sheet.firstChild);zoom.showModal();zoom.scrollTop=zoom.scrollLeft=0;
   };
   zoom.onclick=e=>{if(e.target.nodeName==='CANVAS')zoom.close()};
   zoom.onclose=()=>{const c=zoom.querySelector('canvas');if(c)sheet.append(c)};
   function preview(image,no){
     if(!image||!image.width||!image.height)return;
     // Only the last two previews survive while this editor is open.
     const scale=Math.min(1,1800/Math.max(image.width,image.height),Math.sqrt(1450000/(image.width*image.height)));
     const canvas=element('canvas');
     canvas.width=Math.max(1,Math.round(image.width*scale));canvas.height=Math.max(1,Math.round(image.height*scale));
     canvas.getContext('2d',{alpha:false}).drawImage(image,0,0,canvas.width,canvas.height);
     images.push({canvas,no});
     if(images.length>2)releaseImage(images.shift());
     showImage(images.at(-1));
   }
   function overlap(){
     if(!cuts.length)return null;
     const s=field.value,pos=cuts.at(-1),start=pos+1;
     const left=s.slice((cuts.at(-2)??-1)+1,pos).split('\n'),right=s.slice(start).split('\n');
     // Never silently collapse repeated braces, statements or whole pages.
     for(let n=Math.min(80,left.length,right.length-1);n>0;n--){
       if(!right[0].trim()||!right[n-1].trim())continue;
       const lines=right.slice(0,n);
       if(lines.every((line,i)=>line.trim()===left[left.length-n+i].trim())&&
          /[a-zA-Z0-9_\u4e00-\u9fff]/.test(lines.join(''))){
         return {start,end:start+lines.join('\n').length+1,n};
       }
     }
     return null;
   }
   function sync(){
     const match=overlap();
     trim.hidden=!match;
     if(match)trim.textContent='去掉重叠 '+match.n+' 行';
     swap.hidden=!cuts.length;
     swap.textContent=cuts.length>1?'交换末两段':'交换前后';
     back.hidden=!undo;
     snap.textContent=field.value.trim()?'拍下一页':'拍照识别';
     return match;
   }
   function write(s,pos,hint){
     before=field.value=s;
     const match=sync();
     refresh();
     if(hint&&!$('sharedCodeSave').disabled){
       note.textContent=(match?'后页开头可能重复 '+match.n+' 行，已保留，核对后可去掉。':hint)+' '+note.textContent;
     }
     field.focus({preventScroll:true});
     field.setSelectionRange(match?.start??pos,match?.end??pos);
     const n=s.slice(0,match?.start??pos).split('\n').length;
     field.scrollTop=Math.max(0,(n-3)*parseFloat(getComputedStyle(field).lineHeight));
   }
   function changeDraft(s,next,pos,hint,added=false){
     undo={value:field.value,cuts:cuts.slice(),pos:field.selectionStart,after:s,added};
     cuts=next;
     write(s,pos,hint);
   }
   field.addEventListener('input',()=>{
     const s=field.value;
     // Keep later page breaks aligned after edits. If a user edits across
     // a join, it becomes one section; never guess where to split it again.
     let a=0,end=before.length,b=s.length;
     while(a<Math.min(end,b)&&before[a]===s[a])a++;
     while(end>a&&b>a&&before[end-1]===s[b-1]){end--;b--}
     cuts=cuts.filter(p=>p<a||p>=end).map(p=>p<a?p:p+b-end)
       .filter(p=>p>0&&p<s.length-1&&s[p]==='\n');
     before=s;sync();refresh();
   });
   function capture(file){
     if(busy||!editor.open)return;
     const key=++session;busy=true;
     const onCancel=()=>{if(key===session)busy=false};
     const onDone=({text,image})=>{
       try{
         if(!busy||key!==session||!editor.open)return;
         busy=false;
         const part=text.replace(/\r\n?/g,'\n').replace(/^\n+|\n+$/g,'');
         if(!part.trim()){note.textContent='没有识别到文字，原稿已保留，请重拍。';return}
         const left=field.value.replace(/\n+$/,'');
         const join=!!left.trim(),pos=join?left.length+1:0;
         total++;
         let warning='';
         try{preview(image,total)}catch{warning='原图预览不可用。'}
         changeDraft((join?left+'\n':'')+part,join?cuts.filter(p=>p<left.length).concat(left.length):[],pos,
           warning+(join?'已接在末尾，请核对两页交接处。':'已录入。可继续拍下一页。'),true);
       }finally{if(image)image.width=image.height=1}
     };
     try{
       if(window.closeupCamera?.captureShared?.({file,onDone,onCancel}))return;
     }catch{/* Keep the editable draft on camera setup failure. */}
     busy=false;note.textContent='未能打开识别窗口。原稿已保留，请检查版本或稍后重试。';
   }
   function release(){
     session++;busy=false;before='';undo=null;cuts=[];total=0;
     if(zoom.open)zoom.close();
     zoom.querySelector('canvas')?.remove();
     images.splice(0).forEach(releaseImage);showImage(null);
     input.value='';
   }
   editor.addEventListener('keydown',e=>{
     if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();e.stopPropagation()}
   });
   editor.append(bar,work,zoom);
   return {busy:()=>busy,release,load(text,frame){
     release();
     if(frame&&frame.width>1&&text.trim()){
       try{preview(frame,++total)}catch{/* Text can still be corrected. */}
     }
     write(text,0);
   }};
 }
 // Nothing is attached at submission time. An explicit insert changes only
 // the visible draft, just like typing. A single slot lasts for this page.
 function sharedCode(q){
   const editor=element('dialog'),field=element('textarea'),note=element('p');
   if(!q||!editor.showModal||$('sharedCodePanel'))return;
   const limit=q.maxLength>0?q.maxLength:12000;
   let memory='',target=null;
   const controls=[];
   editor.id='sharedCodePanel';editor.setAttribute('aria-label','共用代码');
   field.id='sharedCodeText';field.setAttribute('aria-label','共用代码和前提条件');
   field.placeholder='粘贴代码、参数和必要条件。请勿把小问、选项或答案一起暂存。';
   field.autocomplete='off';field.spellcheck=false;
   note.id='sharedCodeMessage';note.setAttribute('role','status');
   const actions=element('div','sharedActions');
   function item(id,label,help,fn){
     const b=button(label,help,fn);b.id='sharedCode'+id;actions.append(b);return b;
   }
   function update(){
     for(const {main,manage} of controls){
       main.textContent=memory?'插入共用代码':'共用代码';
       main.classList.toggle('sharedInsert',!!memory);
       main.title=memory?'插到本题开头，核对后再答题。已暂存 '+memory.length+' 字。':'先选中代码和前提条件，也可以在弹窗中粘贴。';
       manage.hidden=!memory;
     }
   }
   function message(){
     store.disabled=!field.value.trim()||field.value.length>limit;
     note.textContent=field.value.length>limit?'超过 '+limit+' 字，请精简后再暂存。':
       field.value.length+' / '+limit+' 字。'+(memory?'暂存将替换原有材料。':'请保留代码和必要条件。');
   }
   const pick=item('Pick','取本框全文','复制当前题框内的全部文字',()=>{
     if(field.value.trim()&&field.value!==target.value&&!confirm('取本框全文将替换当前编辑稿。确定继续吗？'))return;
     pages.load(target.value,target===cam?$('camFrame'):null);
   });
   const clear=item('Clear','清除暂存','已插入题面的文字会保留',()=>{
     memory='';update();editor.close();
   });
   item('Cancel','取消','保持原样',()=>editor.close());
   const store=item('Save','暂存','只在当前页保留一份，刷新后清除',()=>{
     if(store.disabled)return;
     memory=field.value.replace(/^\n+|\n+$/g,'');update();editor.close();
   });
   store.classList.add('sharedSave');
   const intro=element('p','','先拍代码和条件，跨页就继续拍。下方全文可直接修改。暂存只保留文字，刷新即清。');
   editor.append(element('h2','','共用代码'),intro);
   const pages=sharedPages(editor,field,note,message);
   editor.append(note,actions);
   document.body.append(editor);
   editor.addEventListener('close',()=>{if(!editor.open&&!pages.busy()){pages.release();target=null;field.value=''}});
   window.addEventListener('pagehide',()=>{
     pages.release();memory='';field.value='';target=null;update();if(editor.open)editor.close();
   });
   const canonical=s=>s.split('\n').map(line=>line.trim()).join('\n').trim();
   for(const area of [q,cam]){
     const anchor=$(area.id+'SymbolToggle');
     if(!anchor)continue;
     const group=element('span','sharedCodeBtns');
     group.id=area.id+'SharedGroup';
     const usable=()=>!editor.open&&(area===cam?dialog.open&&!$('camReview').hidden&&!window.closeupCamera?.active():!dialog.open);
     function open(){
       if(!usable())return;
       target=area;
       const selected=area.value.slice(area.selectionStart,area.selectionEnd);
       pick.disabled=!area.value.trim();clear.hidden=!memory;
       editor.showModal();pages.load(selected.trim()?selected:memory,selected.trim()&&area===cam?$('camFrame'):null);
       if(selected.trim())note.textContent='已提取选中的文字。'+note.textContent;
     }
     function insert(){
       if(!usable())return;
       if(!memory){open();return}
       if($('askBtn').disabled||area.disabled||area.readOnly){alert('请等本题答完再修改。');return}
       // Whole lines only: N = 1 is not a duplicate of N = 10.
       if(('\n'+canonical(area.value)+'\n').includes('\n'+canonical(memory)+'\n')){
         alert('题面中已有这段共用代码，无需重复插入。');return;
       }
       const prefix=memory+(area.value.startsWith('\n')?'':'\n');
       if(area.value.length+prefix.length>limit||!change(area,0,0,prefix)){
         alert('合并后将超过 '+limit+' 字，请精简共用代码或题干。');return;
       }
       area.scrollTop=0;
       if(area===cam&&!$('camStatus').hasAttribute('data-warn')){
         $('camStatus').textContent='共用代码已插到题面开头，请核对条件、代码和本题选项。';
       }
     }
     const main=button('共用代码','',insert);
     const manage=button('管理','查看、替换或清除暂存的共用代码。先选中文字可重新提取。',open);
     main.id=area.id+'SharedCode';manage.id=area.id+'SharedManage';
     main.onmousedown=manage.onmousedown=e=>e.preventDefault();
     manage.setAttribute('aria-label','管理共用代码');
     controls.push({main,manage});
     group.append(main,manage);anchor.after(group);
   }
   update();
 }
 function init(){
   symbols($('q'),document.querySelector('.questionLabel label')||$('q')?.closest('.searchBox'));
   symbols(cam,dialog.querySelector('label[for="camText"]'));symbols(scan,scan);
   sharedCode($('q'));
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
   suspendScripts:()=>{
     const before=saved.get(cam);
     return ()=>{if(before)saved.set(cam,before);else saved.delete(cam);hints(cam)};
   },
   scripts:(items,value)=>remember(cam,items,value),scanScripts:(items,value)=>remember(scan,items,value),
   close:()=>{
     stop();saved.delete(cam);
     for(const b of extra.children)b.setAttribute('aria-pressed','false');
     video.style.transform='';
   }};
 window.addEventListener('DOMContentLoaded',()=>setTimeout(init,0),{once:true});
})();
