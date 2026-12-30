// A second, line-based reading only for unreliable camera input. Keep
// screenshot, document import, dense monospace, and Chinese routing intact.
(()=>{
  'use strict';
  const $=id=>document.getElementById(id);
  const area=$('camText');
  const length=t=>t.replace(/\s+/g,'').length;
  const code=t=>(t.match(/\b(?:int|float|void|double|for|return|unsigned|while|blockDim|gridDim|threadIdx|blockIdx|cuda[A-Z]\w*)\b|__\w+__|<<<|>>>/g)||[]).length;
  const words=t=>(t.match(/[A-Za-z]{3,}/g)||[]).join('').length;
  const labels=t=>(t.match(/^\s*[(（]?[A-H][).、）]/gm)||[]).length;
  const han=t=>(t.match(/[\u3400-\u9fff]/g)||[]).length;
  const notation=t=>(t.match(/\d+(?:\.\d+)?|[+\-*/<>=!^&|%()[\]{};]/g)||[]).join(' ');
  function broken(t){
    const lines=t.trim().split(/\n+/).filter(s=>s.trim());
    const pieces=lines.filter(s=>length(s)<7&&!/^\s*(?:[{}]+|[A-H][.)]\s*\S+)\s*$/.test(s));
    return length(t)<12 || (lines.length>=4&&pieces.length>=lines.length*.4) ||
      (length(t)>35 && words(t)<length(t)*.37 && !code(t));
  }
  function needs(t,confidence){
    if(han(t)>=4)return false;
    if(!t.trim()||broken(t))return true;
    if(Number.isFinite(confidence))return confidence<69;
    return false;
  }
  function prefer(t,other){
    const alt=other.text;
    if(!t.trim())return true;
    if(han(t)>=4 || labels(alt)<labels(t) || length(alt)<length(t)*.78)return false;
    if(code(t)>=2 && (code(alt)<code(t)||notation(alt)!==notation(t)))return false;
    if(code(t)<2 && broken(t) && words(alt)>words(t)*1.45 && words(alt)>35)return true;
    return other.confidence>=.86 && (code(alt)>=code(t)+2 ||
      (words(alt)>words(t)*1.16 && length(alt)>length(t)*1.08));
  }
  let pending=null,button=null;
  function reset(){pending=null;if(button){button.hidden=true;button.onclick=null}}
  function suspend(){
    const state=pending, label=button?.textContent, click=button?.onclick;
    const visible=button&&!button.hidden;
    reset();
    return ()=>{
      reset();pending=state;
      if(visible){button.textContent=label;button.onclick=click;button.hidden=false}
    };
  }
  function location(value){
    const n=pending?.gapAfter;
    if(!n || pending.value!==value)return 0;
    const lines=value.split('\n');
    return n<lines.length?lines.slice(0,n).join('\n').length+1:0;
  }
  async function read(canvas,box,merged,win,active){
    if(!$('cameraDialog')?.open||!$('camReview')?.hidden||$('camFrame')?.hidden||
       $('scanEngine')?.value!=='auto'||!window.photoAssist||!active())return;
    const text=merged?.text||win||'';
    if(merged?.label?.startsWith('等宽代码')||!needs(text,merged?.confidence))return;
    const incomplete='识别结果可能漏行。请对照原图，代码不清晰可选中乱码后点「补拍代码」。';
    const fragment=window.closeupCamera?.active();
    const warn=fragment?'本次代码可能缺行或缺符号，请拉近重拍，检查后再合入。':incomplete;
    pending={value:text,note:warn};
    try{
      const image=await window.photoAssist.region(canvas,...box);
      if(!image||!active())return;
      const r=await fetch('/api/ocr/print',{method:'POST',mode:'same-origin',redirect:'error',
        cache:'no-store',headers:{'Content-Type':'image/png','X-Exam-Print':'code-photo'},body:image});
      const alt=r.ok?await r.json():null;
      if(!active()||!alt?.ok||!alt.codePhoto||!alt.text?.trim()||alt.confidence<.62)return;
      // Use the existing, context-checked CUDA identifier normalizer.
      const fixed=window.CudaScan?.fix?.(alt.text);
      const other={...alt,text:fixed?.text||alt.text};
      const chosen=prefer(text,other);
      const risk=alt.missing || alt.confidence<.80 || broken(other.text);
      const gapAfter=chosen&&!fragment&&Number.isInteger(alt.gapAfter)?alt.gapAfter:0;
      const note=gapAfter?'第 '+gapAfter+' 行后可能漏了多行。点「补拍代码」可插回此处，请先核对位置。':
        risk?warn:'已逐行重读，请核对下标、运算符和行尾。';
      const first=chosen?other.text:text;
      const second=chosen?text:other.text;
      pending={value:first,alternate:second,chosen,gapAfter,note:chosen?note:warn};
      if(!chosen)return;
      return {text:first,label:'英文与代码逐行重读',original:alt.text,notes:[note]};
    }catch{/* The original reading and the option to take another photo survive. */}
  }
  function review(value){
    const state=pending;
    if(!state||state.value!==value)return '';
    const {alternate,chosen,note}=state;
    if(!alternate||alternate===value)return note;
    if(!button){
      button=document.createElement('button');button.type='button';
      button.id='camReading';button.className='discrete';$('camChecks').before(button);
    }
    button.hidden=false;
    let original=true;
    const update=()=>{button.textContent=(original===chosen)?'查看初次识别':'查看逐行重读'};
    update();
    // Switching never overwrites an edit. Keep each editable draft separately.
    let a=value,b=alternate;
    button.onclick=()=>{
      if(original)a=area.value;else b=area.value;
      original=!original;
      area.value=original?a:b;
      area.dispatchEvent(new Event('input',{bubbles:true}));area.focus();
      area.setSelectionRange(0,0);area.scrollTop=0;update();
      $('camStatus').textContent=original&&area.value===value?note:'请对照原图核对文字。可选中乱码后点「补拍代码」。';
    };
    return note;
  }
  window.codePhotoReview={read,review,reset,needs,prefer,location,suspend};
})();
