// A second photograph is an editable fragment, never an independent request.
(()=>{
 'use strict';
 const $=id=>document.getElementById(id);
 let draft=null, shared=null, refresh=null;
 function mount({start,review,reset,phase,clean,view,readPage,original}){
   const dialog=$('cameraDialog'),area=$('camText'),frame=$('camFrame'),pick=$('camPick');
   const cancel=$('camCancel'),status=$('camStatus'),retry=$('camRetry');
   if(refresh||!dialog||!area||!frame||!pick||!retry||!cancel)return;
   const cancelLabel=cancel.textContent;
   // Make the existing question type selectable on this photo. A previous
   // question must not silently determine the next question's type.
   const source=$('choiceMode'),type=source.cloneNode(true);
   type.id='camChoice';type.hidden=true;
   type.setAttribute('aria-label','本题题型');
   type.title='本题题型。题干里有明确标注时以题干为准。不定项保留自动。';
   type.querySelector('option[value="auto"]').textContent='题型 · 自动';
   $('camFill').before(type);
   $('cameraOpen').addEventListener('click',()=>{
     if(!dialog.open)type.value=$('q').value.trim()||$('code').value.trim()?'auto':source.value;
   },true);
   let undo=null,restored=false;
   function button(id,label,before,handler){
     const b=document.createElement('button');
     b.type='button';b.className='discrete';b.id=id;b.hidden=true;
     b.textContent=label;b.onclick=handler;before.before(b);return b;
   }
   // Only one OCR pass in flight. The backup is decoded on demand from the
   // retained full-size frame. Once available both drafts remain editable.
   let pair=null,request=null,loadingOriginal=false,fallback=false;
   const available=()=>!!window.readPrintedExam&&!!window.photoAssist?.region;
   const enhance=button('camEnhance','看原稿',retry,switchReading);
   function label(){
     enhance.disabled=!!request||loadingOriginal;
     enhance.textContent=request?'识别中…':!pair?'重试增强':pair.showing?'看原稿':'看增强稿';
     enhance.title=pair?.showing&&!pair.other?'首次点击用这张照片运行原版识别，会保留手改。':
       '两份文字都能修改，只采用当前显示的一份。';
   }
   function resetRead(){
     request?.abort();
     if(loadingOriginal)cancel.textContent=pair.cancelLabel;
     request=pair=null;
     loadingOriginal=fallback=false;
     label();
   }
   function note(message){
     status.textContent=message;status.setAttribute('data-warn','');
   }
   function saveReading(){
     return {text:area.value,start:area.selectionStart,end:area.selectionEnd,
       top:area.scrollTop,left:area.scrollLeft,notice:status.textContent,warn:status.hasAttribute('data-warn'),
       scripts:window.cameraUI?.suspendScripts?.(),resume:window.codePhotoReview?.suspend(),
       picked:[...pick.childNodes],hidden:pick.hidden};
   }
   function showReading(next){
     pick.replaceChildren(...next.picked);pick.hidden=next.hidden;
     area.value=next.text;
     area.dispatchEvent(new Event('input',{bubbles:true}));
     area.setSelectionRange(next.start,next.end);
     area.scrollTop=next.top;area.scrollLeft=next.left;
     next.scripts?.();next.resume?.();
     status.textContent=next.notice;
     status.toggleAttribute('data-warn',next.warn);
   }
   function swapRead(){
     const next=pair.other;
     pair.other=saveReading();pair.showing=!pair.showing;
     showReading(next);label();
   }
   function png(){
     return new Promise(resolve=>frame.toBlob(resolve,'image/png'));
   }
   async function switchReading(){
     if(!dialog.open||phase()!=='review'||request||loadingOriginal)return;
     if(!pair){readEnhanced();return}
     if(pair.other){swapRead();return}
     const current=pair;
     current.other=saveReading();
     current.cancelLabel=cancel.textContent;
     cancel.textContent='取消切换';
     loadingOriginal=true;label();
     view('reading');
     status.textContent='正在用同一张照片识别原稿，增强稿已保留。';
     try{
       const blob=await png();
       if(!blob)throw Error();
       if(pair===current&&loadingOriginal&&dialog.open&&phase()==='reading'){
         window.photoAssist.reset();original(blob);
       }
     }catch{
       if(pair===current&&loadingOriginal&&dialog.open)review('','原稿未能读取。');
     }
   }
   // The ordinary reader calls review() for both success and failure.
   function finishOriginal(){
     loadingOriginal=false;
     cancel.textContent=pair.cancelLabel;
     if(area.value.trim()){
       pair.showing=false;
       status.textContent='原稿 · '+status.textContent;
     }else{
       const saved=pair.other;
       pair.other=null;
       showReading(saved);
       if(!pair.cancelled)note('原版未读出文字，已恢复增强稿。'+saved.notice);
       pair.cancelled=false;
     }
     label();
   }
   function displayEnhanced(data){
     const text=data.text;
     const count=c=>text.split(c).length-1;
     const unbalanced=count('{')!==count('}')||count('(')!==count(')')||count('[')!==count(']');
     const weak=data.weak?.length?'重点核对第 '+data.weak.slice(0,5).join('、')+' 行。':'';
     const alert=count('{')>count('}')?'左花括号多 '+(count('{')-count('}'))+' 个，请核对行尾或下一页。':
       unbalanced?'括号数量不匹配，请核对末尾和跨页处。':
       data.partial||data.missing?'可能漏行，请对照整张原图。':'请核对数字、下标和运算符。';
     window.photoAssist.reset();
     const warning=window.photoAssist.review(text);
     window.cameraUI?.scripts(data.corrections||[],text);
     review(text,'增强稿 · '+alert+weak+(warning||''));
   }
   async function readEnhanced(first=null){
     const controller=request=new AbortController(),before=area.value;
     const live=()=>request===controller&&dialog.open&&phase()===(first?'reading':'review')&&(!first||first.active());
     const timeout=setTimeout(()=>controller.abort(),22000);
     label();
     try{
       const image=await window.photoAssist.region(frame,0,0,frame.width,frame.height);
       if(!image||!live())throw Error();
       const read=async mode=>{
         const r=await fetch('/api/ocr/print',{method:'POST',mode:'same-origin',redirect:'error',cache:'no-store',
           signal:controller.signal,headers:{'Content-Type':'image/png','X-Exam-Print':mode},body:image});
         if(!r.ok)throw Error();
         return r.json();
       };
       let data=await read('mixed-photo');
       if(!live())return;
       if(!data?.ok||typeof data.text!=='string'||!data.text.trim()){
         // The mixed reader intentionally declines code-only pictures.
         data=await read('code-photo');
         if(!live())return;
         if(!data?.codePhoto||!(data.confidence>=.8))throw Error();
       }else if(!data.mixedPhoto)throw Error();
       const text=data.text;
       if(!data.ok||typeof text!=='string'||!text.trim()||text.length>12000)throw Error();
       if(first){
         pair={showing:true,other:null};
         restored=true;
         displayEnhanced(data);
       }else{
         // Keep any edits made during an explicit retry.
         const edited=area.value!==before;
         pair={showing:true,other:saveReading()};
         displayEnhanced(data);
         if(edited){swapRead();note('已保留手改。点「看增强稿」可切换。')}
       }
     }catch{
       if(!live())return;
       if(first){
         pair=null;fallback=true;
         status.textContent='增强未取得可用结果，正在用原版识别…';
         original(first.blob);
       }else note('重读未取得可用结果，已保留当前文字。请拉近重拍或分段拍摄。');
     }finally{
       clearTimeout(timeout);
       if(request===controller){request=null;label()}
     }
   }
   window.closeupCamera.first=(blob,active)=>{
     resetRead();
     if(!available())return false;
     readEnhanced({blob,active});
     return true;
   };
   function copyFrame(){
     const image=document.createElement('canvas');
     image.width=frame.width;image.height=frame.height;
     try{image.getContext('2d',{alpha:false}).drawImage(frame,0,0)}
     catch{status.textContent='未能保留原图。请先校对当前文字。';return}
     return image;
   }
   function snapshot(){
     const image=copyFrame();
     if(!image)return;
     const value=area.value,a=area.selectionStart,b=area.selectionEnd;
     // Keep the original split-question buttons and their selection handlers.
     const gap=a===b?window.codePhotoReview?.location(value):0;
     const saved={value,a,b,gap,image,pair,resume:window.codePhotoReview?.suspend(),top:area.scrollTop,scroll:area.scrollLeft,
       picked:[...pick.childNodes],hidden:pick.hidden,notice:status.textContent,warn:status.hasAttribute('data-warn'),
       scripts:window.cameraUI?.suspendScripts?.(), enlarged:frame.classList.contains('enlarged')};
     resetRead();pick.replaceChildren();pick.hidden=true;
     return saved;
   }
   const begin=button('camCloseup','补拍代码',$('camAdjust'),()=>{
     if(shared||draft||!dialog.open||phase()!=='review')return;
     draft=snapshot();
     if(!draft)return;
     cancel.textContent='取消补拍';
     start();
   });
   begin.title='选中乱码可替换。没有选区时，会提示插入疑似漏行处或追加到题末。';
   begin.onmousedown=e=>e.preventDefault();
   const revert=button('camCloseupUndo','撤销补拍',$('camAdjust'),()=>{
     if(!undo||shared||draft||phase()!=='review')return;
     const {before,after,a,b,resume,notice}=undo;
     if(area.value!==after&&!confirm('撤销将恢复补拍前的文字，之后的修改会丢失。继续吗？'))return;
     undo=null;revert.hidden=true;
     area.value=before;area.dispatchEvent(new Event('input',{bubbles:true}));
     area.focus();area.setSelectionRange(a,b);
     resume?.();
     status.textContent='已恢复补拍前的题面。'+notice;
   });
   const merge=button('camMerge','合入原题',$('camFill'),()=>restore(true));
   merge.className='btn primary';

   function combined(){
     const {value,a,b,gap}=draft;
     const part=area.value.replace(/^\n+|\n+$/g,'');
     if(gap)return [value.slice(0,gap)+part+'\n'+value.slice(gap),gap,part.length];
     if(a===b){
       const start=value+(value&&!value.endsWith('\n')?'\n':'');
       return [start+part,start.length,part.length];
     }
     const old=value.slice(a,b);
     const replacement=(old.startsWith('\n')&&a>0?'\n':'')+part+
       (old.endsWith('\n')&&b<value.length?'\n':'');
     return [value.slice(0,a)+replacement+value.slice(b),a,replacement.length];
   }
   function update(){
     if(!draft||phase()!=='review')return;
     const max=$('q').maxLength,overflow=max>0&&combined()[0].length>max;
     merge.disabled=overflow||!area.value.trim();
     merge.textContent=overflow?'超出字数上限':draft.gap?'插入原题第 '+(draft.value.slice(0,draft.gap).split('\n').length-1)+' 行后':
       draft.a===draft.b?'追加到原题末尾':'替换原题选区';
   }
   area.addEventListener('input',update);

   function restore(apply){
     if(shared||!draft||!dialog.open)return;
     if(apply){
       if(phase()!=='review')return;
       update();if(merge.disabled)return;
     }
     const saved=draft;
     const {value,a,b}=saved;
     const [next,pos,len]=apply?combined():[value,a,b-a];
     draft=null;
     restoreQuestion(saved,apply,next,pos,len);
   }
   function restoreQuestion(saved,apply=false,next=saved.value,pos=saved.a,len=saved.b-saved.a){
     const {image,value,a,b,picked,hidden,notice,top,scroll,resume}=saved;
     // Invalidate any pending permission, camera burst, file decode or OCR.
     reset();resetRead();pair=saved.pair;label();
     frame.width=image.width;frame.height=image.height;
     frame.getContext('2d',{alpha:false}).drawImage(image,0,0);
     image.width=image.height=1;
     frame.classList.toggle('enlarged',saved.enlarged);
     pick.replaceChildren(...picked);pick.hidden=hidden;
     cancel.textContent=cancelLabel;
     restored=true;
     if(apply)undo={before:value,after:next,a,b,resume,notice};
     else resume?.();
     window.cameraUI?.scripts([],next);
     review(next,apply?'已合入，标出的文字来自补拍。请核对下标、运算符和选项。':notice);
     area.setSelectionRange(pos,pos+len);
     if(!apply){
       area.scrollTop=top;area.scrollLeft=scroll;
       status.textContent=notice;
       status.toggleAttribute('data-warn',saved.warn);
       saved.scripts?.();
     }
   }
   // A code page borrows the existing camera and OCR lifecycle. It never
   // enters commit(), the question draft, or any answer request.
   const take=button('camSharedTake','采用本页',$('camFill'),()=>finishPage(true));
   take.className='btn primary';
   function checkPage(){
     const limit=$('q').maxLength;
     take.disabled=!area.value.trim()||(limit>0&&area.value.length>limit);
   }
   area.addEventListener('input',()=>{if(shared)checkPage()});
   async function fromFile(session,file){
     reset();
     area.value='';frame.width=frame.height=1;frame.classList.remove('enlarged');
     view('reading');
     const live=()=>shared===session&&dialog.open&&phase()==='reading';
     let image;
     try{
       if(!file.size||file.size>24000000)throw Error();
       // The single-question page intentionally disallows blob: image URLs.
       // Decode the local File directly, then release the bitmap after drawing.
       image=await createImageBitmap(file);
       if(!live())return;
       const w=image.width,h=image.height;
       if(!w||!h)throw Error();
       const scale=Math.min(1,2560/Math.max(w,h),Math.sqrt(4900000/(w*h)));
       frame.width=Math.max(1,Math.round(w*scale));frame.height=Math.max(1,Math.round(h*scale));
       const ctx=frame.getContext('2d',{alpha:false});
       ctx.fillStyle='#fff';ctx.fillRect(0,0,frame.width,frame.height);
       ctx.imageSmoothingQuality='high';ctx.drawImage(image,0,0,frame.width,frame.height);
       image.close();image=null;
       const blob=await new Promise(resolve=>frame.toBlob(resolve,'image/png'));
       if(!live())return;
       if(!blob)throw Error();
       readPage(blob);
     }catch{
       if(!live())return;
       view('failed');
       status.textContent='图片过大或无法读取。请返回并选择 24 MB 以内的 PNG、JPEG 或 WebP 图片。';
       status.toggleAttribute('data-warn',true);
     }finally{
       image?.close();
     }
   }
   window.closeupCamera.captureShared=({file,onDone,onCancel})=>{
     const editor=$('sharedCodePanel');
     if(shared||draft||!editor?.open||document.hidden||$('askBtn').disabled||
        (file&&!/^image\/(?:png|jpe?g|webp)$/i.test(file.type)))return false;
     let original;
     if(dialog.open){
       if(phase()!=='review'||!(original=snapshot()))return false;
       editor.close();
     }else{
       if(!$('scanPane').hidden&&(!$('scanPreview').hidden||$('scanAgain').disabled)){
         if(!confirm('识别共用代码会替换截图识别区的图片和文字。原题和已暂存的代码会保留，继续吗？'))return false;
         $('scanClear').click();
       }
       dialog.showModal();
     }
     shared={editor,original,onDone,onCancel,file:!!file};
     cancel.textContent='取消本页';
     if(file)fromFile(shared,file);else start();
     return true;
   };
   function finishPage(apply){
     if(!shared)return;
     let page;
     if(apply){
       if(!dialog.open||phase()!=='review')return;
       checkPage();if(take.disabled)return;
       const image=copyFrame();if(!image)return;
       page={text:area.value,image};
     }
     const {editor,original,onDone,onCancel}=shared;
     shared=null;take.hidden=true;cancel.textContent=cancelLabel;
     if(original){
       restoreQuestion(original);
       if(!editor.open)editor.showModal();
     }else clean();
     if(page)onDone(page);else onCancel();
   }
   function back(e){
     if(loadingOriginal){
       e.preventDefault();e.stopImmediatePropagation();
       reset();
       pair.cancelled=true;
       review('','已取消切换。');
       return;
     }
     if(!shared&&!draft)return;
     e.preventDefault();e.stopImmediatePropagation();
     if(shared)finishPage(false);else restore(false);
   }
   cancel.addEventListener('click',back,true);
   dialog.addEventListener('cancel',back,true);
   // When the switch button becomes hidden, keyboard focus can leave the
   // dialog. Some native close requests are not cancelable at that point.
   document.addEventListener('keydown',e=>{
     if(e.key==='Escape'&&!e.isComposing&&loadingOriginal&&dialog.open)back(e);
   },true);
   // start() clears the native scan panel before the close-up. Rehydrate it
   // only if requested and let its normal crop action take over the dialog.
   $('camAdjust').addEventListener('click',e=>{
     if(shared||draft){e.stopImmediatePropagation();return}
     if(!restored||phase()!=='review')return;
     const canvas=$('scanCanvas'),raw=$('scanText');
     try{
       $('showScan').click();
       canvas.width=frame.width;canvas.height=frame.height;
       canvas.getContext('2d',{alpha:false}).drawImage(frame,0,0);
       $('scanKind').value='auto';
       if($('scanEngine'))$('scanEngine').value='auto';
       $('scanPreview').hidden=$('scanEdit').hidden=false;
       raw.value=area.value;raw.setSelectionRange(0,0);
       raw.dispatchEvent(new Event('input',{bubbles:true}));
       $('scanStatus').textContent='原题与校对稿已保留。重新识别会覆盖校对稿。';
       window.dispatchEvent(new Event('resize'));
     }catch{
       e.preventDefault();e.stopImmediatePropagation();$('scanClear').click();
       status.textContent='无法恢复框选，请先保留校对稿。';
     }
   },true);
   // A backgrounded camera is released without discarding the first draft.
   document.addEventListener('visibilitychange',()=>{
     if(!document.hidden)return;
     if(shared)finishPage(false);
     else if(draft&&phase()!=='review')restore(false);
   },true);
   window.addEventListener('pagehide',()=>{if(shared)finishPage(false)},true);
   dialog.addEventListener('close',()=>{
     if(dialog.open)return;
     resetRead();
     if(draft)draft.image.width=draft.image.height=1;
     draft=undo=null;restored=false;cancel.textContent=cancelLabel;
   });
   refresh=mode=>{
     if(!dialog.open||phase()!==mode)return;
     const reviewing=mode==='review';
     if(!reviewing&&mode!=='reading')resetRead();
     if(reviewing&&loadingOriginal)finishOriginal();
     if(reviewing&&fallback){
       fallback=false;
       note('增强识别未成功，已切换到原版。'+status.textContent);
     }
     enhance.hidden=!reviewing||!available();
     label();
     type.hidden=!reviewing||!!draft||!!shared;
     if(!draft&&!shared&&mode==='starting'){undo=null;restored=false}
     begin.hidden=!reviewing||!!draft||!!shared;
     revert.hidden=!reviewing||!!draft||!!shared||!undo;
     merge.hidden=!reviewing||!draft;
     take.hidden=!reviewing||!shared;
     if(shared){
       for(const id of ['camFill','camAnswer','camAdjust','camFile','camPick'])$(id).hidden=true;
       if(shared.file)retry.hidden=true;
       $('camHeading').textContent=reviewing?'核对本页共用代码':'识别共用代码';
       $('camFoot').textContent=reviewing?'可以直接改字。采用后回到共用代码窗口，不会提交题目。':'取消本页会保留已有内容。';
       if(mode==='live')status.textContent='靠近代码，保留行首、行尾。跨页可重叠一两行，方便核对。';
       if(mode==='reading'&&!loadingOriginal)status.textContent='正在本机识别这页代码…';
       if(reviewing){
         checkPage();
         if(area.value.trim()&&(!status.hasAttribute('data-warn')||/拍到了多道题|缺选项/.test(status.textContent))){
           status.textContent='请对照原图逐行核对代码、下标和运算符，保留必要的初始条件。';
         }
       }
       return;
     }
     if(!draft){
       if(reviewing&&restored)$('camAdjust').hidden=false;
       return;
     }
     for(const id of ['camFill','camAnswer','camAdjust','camFile'])$(id).hidden=true;
     $('camHeading').textContent=reviewing?'核对补拍的代码':'补拍代码';
     if(mode==='live')status.textContent='请拉近，只拍要补充的代码，保留行首和行尾。';
     if(reviewing){
       const {value,a,b,gap}=draft;
       $('camFoot').textContent=gap?'将插在「'+value.slice(gap).split('\n')[0].slice(0,30)+'」前。位置不对请取消补拍。':
         a===b?'将另起一行追加到原题末尾。需要替换时请取消补拍，先选中原题中的乱码。':
         '仅替换原题选中的 '+(b-a)+' 字「'+value.slice(a,Math.min(b,a+26)).replace(/\s+/g,' ')+(b-a>26?'…':'')+'」。';
       update();
     }
   };
 }
 window.closeupCamera={mount,active:()=>!!draft||!!shared,view(mode){queueMicrotask(()=>refresh?.(mode))}};
})();
