// One local scan at a time. The original frame and all recognized text stay on the device.
(() => {
  'use strict';
  const by=id=>document.getElementById(id);
  const label=/^\s*(?:[(（【\[]\s*[A-HＡ-Ｈ]\s*[\])）】]|[A-HＡ-Ｈ][.．、:：)）])/;
  const heading=/^\s*(?:第\s*)?\d{1,3}(?:[.．、：:题）)\s]|(?=[A-Z\u3400-\u9fff]))/;
  const count=s=>s.split('\n').filter(t=>label.test(t)).length;
  const size=s=>s.replace(/\s+/g,'').length;
  let last=null;

  async function focus(track){
    try{
      if(track?.getCapabilities?.()?.focusMode?.includes('continuous')){
        await track.applyConstraints({...track.getConstraints(),advanced:[{focusMode:'continuous'}]});
      }
    }catch{/* Some webcams expose the control but cannot change it. */}
  }
  function guide(video){
    if(!video.videoWidth)return '';
    const dims=video.videoWidth+'×'+video.videoHeight;
    return dims+(Math.max(video.videoWidth,video.videoHeight)<1200?' · 清晰度有限，请拉近到只拍一道题。':' · 正对纸面，让一道题占满画面。')+'等文字清晰后再拍，保留全部选项。';
  }

  async function region(canvas,x,y,w,h){
    // Use the original colour pixels before grayscale inversion or upscaling.
    if(!w || !h)return null;
    const local=document.createElement('canvas');
    try{
      let scale=Math.min(1,2560/Math.max(w,h),Math.sqrt(4900000/(w*h)));
      for(let i=0;i<3;i++){
        local.width=Math.max(1,Math.round(w*scale));local.height=Math.max(1,Math.round(h*scale));
        const ctx=local.getContext('2d',{alpha:false});ctx.imageSmoothingQuality='high';
        ctx.drawImage(canvas,x,y,w,h,0,0,local.width,local.height);
        const image=await new Promise(resolve=>local.toBlob(resolve,'image/png'));
        if(image && image.size<=6291456)return image;
        scale*=.7;
      }
    }catch{/* Existing system scan is still available. */}
    finally{local.width=local.height=1}
    return null;
  }

  function needsPhoto(text){
    if(!text || size(text)<16)return true;
    const han=(text.match(/[\u3400-\u9fff]/g)||[]).length;
    if(han<4 && size(text)>75)return false;
    if(window.ExamScan?.route(text)==='mixed' && /[;{}]|threadIdx|blockIdx|__\w+__|<<<|>>>/.test(text))return false;
    return true;
  }

  function prefer(candidate,other){
    if(!candidate?.photo || !candidate.text)return false;
    other=other||'';
    if(!other.trim())return true;
    if(/(?:__\w+__|threadIdx|blockIdx|<<<|>>>|\b(?:int|void|float|double)\s+\w+|[;{}]\s*$)/m.test(other))return false;
    const text=candidate.text, a=count(text), b=count(other);
    if(a<b && b>=2)return false;
    if(size(text)<.76*size(other))return false;
    return size(text)>1.28*size(other) || (a>b && a>=2) ||
      (!candidate.partial && candidate.confidence>=.925 && a>=2 && size(text)>=size(other));
  }

  function groups(text){
    const lines=text.split('\n'), starts=[];
    for(let i=0;i<lines.length;i++){
      const line=lines[i].trim();
      if(!heading.test(line)||line.length<7||/[;{}]$/.test(line))continue;
      if(!/[？?：:]$|包括|下列|以下|选择|哪[一项个些]|正确|错误|【.*选】/.test(line))continue;
      starts.push(i);
    }
    if(starts.length<2||starts.length>8||starts[0]!==0)return [];
    const parts=starts.map((start,i)=>lines.slice(start,starts[i+1]).join('\n').trim());
    return parts.every(s=>s.includes('\n'))?parts:[];
  }

  function review(value){
    const read=last?.text===value ? last : null;
    last=null;
    const parts=groups(value);
    const area=by('camText'), controls=by('camPick');
    if(controls){
      controls.replaceChildren();controls.hidden=!parts.length;
      if(parts.length){
        controls.append('只保留');
        let chosen=value;
        [...parts,value].forEach((part,i)=>{
          const b=document.createElement('button');
          b.type='button';b.className='discrete';
          b.textContent=i===parts.length?'全部':'第 '+(part.match(/^\s*(?:第\s*)?(\d+)/)?.[1]||i+1)+' 题';
          b.title=part.slice(0,65);
          b.onclick=()=>{
            if(area.value!==chosen&&!confirm('切换题目会替换刚才修改的文字，继续吗？'))return;
            chosen=part;area.value=part;area.dispatchEvent(new Event('input',{bubbles:true}));
            area.focus();area.setSelectionRange(0,0);area.scrollTop=0;
            by('camStatus').textContent=part===value?'包含多道题，请只保留要答的一道。':'已保留所选题目。请核对题干、数字和每个选项，再确认答题。';
          };
          controls.append(b);
        });
      }
    }
    const notes=[];
    if(parts.length)notes.push('拍到了多道题，请先选择一道。');
    if(value.trim() && (size(value)<24 && value.split('\n').length<3 ||
        (!count(value) && /包括|下列|以下|正确的是|错误的是|选项/.test(value)))){
      notes.push('可能漏字或缺选项。请让一道题占满画面，正对纸面重拍或框选。');
    }
    if(read?.partial)notes.push('部分行可能缺失。');
    if(read?.weak?.length)notes.push(read.weak.length>6?'多行不够清晰。建议拉近重拍，请逐行核对选项标号、数字和符号。':
      '重点核对第 '+read.weak.join('、')+' 行的字母、数字和符号。');
    if(!window.readPrintedExam && notes.length)notes.push('未启用印刷识别，请在联网时补装 OCR 组件。');
    if(read?.photo && !notes.length)notes.push('已按照片重新定位文字行，请核对全部选项再答题。');
    return notes.join('');
  }
  function reset(){
    last=null;
    const controls=by('camPick');
    if(controls){controls.replaceChildren();controls.hidden=true}
  }
  window.photoAssist={focus,guide,region,needsPhoto,prefer,review,groups,remember:data=>{last=data},reset};
})();
