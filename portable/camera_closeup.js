// A second photograph is an editable fragment, never an independent request.
(()=>{
 'use strict';
 const $=id=>document.getElementById(id);
 let draft=null, refresh=null;
 function mount({start,review,reset,phase}){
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
   const begin=button('camCloseup','补拍代码',$('camAdjust'),()=>{
     if(draft||!dialog.open||phase()!=='review')return;
     const value=area.value,a=area.selectionStart,b=area.selectionEnd;
     const image=document.createElement('canvas');
     image.width=frame.width;image.height=frame.height;
     try{image.getContext('2d',{alpha:false}).drawImage(frame,0,0)}
     catch{status.textContent='未能保留原图。请先校对当前文字。';return}
     // Keep the original split-question buttons and their selection handlers.
     const gap=a===b?window.codePhotoReview?.location(value):0;
     draft={value,a,b,gap,image,resume:window.codePhotoReview?.suspend(),top:area.scrollTop,scroll:area.scrollLeft,
       picked:[...pick.childNodes],hidden:pick.hidden,notice:status.textContent};
     pick.replaceChildren();pick.hidden=true;
     cancel.textContent='取消补拍';
     start();
   });
   begin.title='选中乱码可替换。没有选区时，会提示插入疑似漏行处或追加到题末。';
   begin.onmousedown=e=>e.preventDefault();
   const revert=button('camCloseupUndo','撤销补拍',$('camAdjust'),()=>{
     if(!undo||draft||phase()!=='review')return;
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
     if(!draft||!dialog.open)return;
     if(apply){
       if(phase()!=='review')return;
       update();if(merge.disabled)return;
     }
     const {image,value,a,b,picked,hidden,notice,top,scroll,resume}=draft;
     const [next,pos,len]=apply?combined():[value,a,b-a];
     // Invalidate any pending permission, camera burst, file decode or OCR.
     reset();
     frame.width=image.width;frame.height=image.height;
     frame.getContext('2d',{alpha:false}).drawImage(image,0,0);
     image.width=image.height=1;
     frame.classList.remove('enlarged');
     pick.replaceChildren(...picked);pick.hidden=hidden;
     draft=null;cancel.textContent=cancelLabel;
     restored=true;
     if(apply)undo={before:value,after:next,a,b,resume,notice};
     else resume?.();
     window.cameraUI?.scripts([],next);
     review(next,apply?'已合入，标出的文字来自补拍。请核对下标、运算符和选项。':notice);
     area.setSelectionRange(pos,pos+len);
     if(!apply){area.scrollTop=top;area.scrollLeft=scroll}
   }
   function back(e){
     if(!draft)return;
     e.preventDefault();e.stopImmediatePropagation();restore(false);
   }
   cancel.addEventListener('click',back,true);
   dialog.addEventListener('cancel',back,true);
   // start() clears the native scan panel before the close-up. Rehydrate it
   // only if requested and let its normal crop action take over the dialog.
   $('camAdjust').addEventListener('click',e=>{
     if(draft){e.stopImmediatePropagation();return}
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
     if(document.hidden&&draft&&phase()!=='review')restore(false);
   },true);
   dialog.addEventListener('close',()=>{
     if(dialog.open)return;
     if(draft)draft.image.width=draft.image.height=1;
     draft=undo=null;restored=false;cancel.textContent=cancelLabel;
   });
   refresh=mode=>{
     if(!dialog.open||phase()!==mode)return;
     const reviewing=mode==='review';
     type.hidden=!reviewing||!!draft;
     if(!draft&&mode==='starting'){undo=null;restored=false}
     begin.hidden=!reviewing||!!draft;
     revert.hidden=!reviewing||!!draft||!undo;
     merge.hidden=!reviewing||!draft;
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
 window.closeupCamera={mount,active:()=>!!draft,view(mode){queueMicrotask(()=>refresh?.(mode))}};
})();
