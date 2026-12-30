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
    window.cameraUI?.scripts(read?.scripts,value);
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
    const codeNote=window.codePhotoReview?.review(value);
    if(codeNote)notes.push(codeNote);
    if(/(?:\bPC\s*[=＝:：]\s*[A-Z]\b|上述(?:程序|代码|核函数)|以下(?:代码|程序)|given (?:the )?(?:code|kernel) below)/i.test(value)
       && !/(?:\b(?:if|while|for)\s*\(|__global__|[{}]|(?:\w[\w.]*\s*=\s*[^;\n]+;))/.test(value)){
      notes.push('题目可能引用了共用代码。请核对函数体、分支标号和初始值是否齐全。');
    }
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
    window.codePhotoReview?.reset();
    const controls=by('camPick');
    if(controls){controls.replaceChildren();controls.hidden=true}
  }
  window.photoAssist={focus,guide,region,needsPhoto,prefer,review,groups,remember:data=>{
    last=data;window.cameraUI?.scanScripts(data.scripts,data.text);
  },reset};
})();

(() => {
  'use strict';
  // Estimate local focus from narrow and wide gradient energy. A blank page,
  // sensor grain and a single high-contrast page edge are poor focus targets.
  function analyze(video,probe){
    const W=video.videoWidth,H=video.videoHeight;
    if(!(W&&H))return null;
    const scale=Math.min(1,800/Math.max(W,H));
    const w=Math.floor(W*.84*scale),h=Math.floor(H*.84*scale);
    if(w<48||h<48)return null;
    if(probe.width!==w || probe.height!==h){probe.width=w;probe.height=h}
    const c=probe.getContext('2d',{alpha:false,willReadFrequently:true});
    c.imageSmoothingQuality='high';
    c.drawImage(video,.08*W,.08*H,.84*W,.84*H,0,0,w,h);
    const data=c.getImageData(0,0,w,h).data, n=w*h;
    const p=new Uint8Array(n),hist=new Uint32Array(256),grain=new Uint32Array(256);
    for(let i=0,j=0;i<n;i++,j+=4){
      p[i]=(data[j]*77+data[j+1]*150+data[j+2]*29)>>8;
      hist[p[i]]++;
    }
    const percentile=(a,target)=>{let i=0;while(i<255&&(target-=a[i])>0)i++;return i};
    const light=percentile(hist,.80*n),contrast=light-percentile(hist,.015*n);
    let num=0;
    for(let i=w+1;i<n-w-1;i+=5){
      grain[Math.abs(p[i]-((p[i-1]+p[i+1]+p[i-w]+p[i+w])>>2))]++;
      num++;
    }
    const noise=percentile(grain,num*.55);
    let fx=0,fy=0,bx=0,by=0,horiz=0,vert=0,edges=0;
    const gate=Math.max(17,4*noise,contrast*.18);
    for(let y=4;y<h-4;y+=2)for(let x=4;x<w-4;x+=2){
      const i=y*w+x;
      const a=Math.abs(p[i]-p[i+1]),b=Math.abs(p[i]-p[i+w]);
      const A=Math.abs(p[i-1]-p[i+2]),B=Math.abs(p[i-w]-p[i+2*w]);
      if(Math.max(a,b,A,B)<gate)continue;
      if(a>gate)horiz++;if(b>gate)vert++;
      fx+=a*a;fy+=b*b;bx+=A*A;by+=B*B;edges++;
    }
    const focus=Math.min(fx/Math.max(1,bx),fy/Math.max(1,by));
    const signal=Math.sqrt((fx+fy)/Math.max(1,edges));
    const area=4*edges/n,minor=Math.min(horiz,vert)*4/n;
    // Grid means for motion detection, retaining only the preceding grid.
    const map=new Uint8Array((w>>3)*(h>>3));
    for(let y=0,k=0;y<=h-8;y+=8)for(let x=0;x<=w-8;x+=8){
      let s=0;
      for(let v=0;v<8;v+=2)for(let u=0;u<8;u+=2)s+=p[(y+v)*w+x+u];
      map[k++]=s>>4;
    }
    const cap=v=>Math.min(1,v);
    const confidence=cap(area/.03)*cap(contrast/(7*noise+15))*cap(light/110)*
      cap(signal/Math.max(1,5*noise))**2;
    const score=confidence*(.5*cap(focus/.45)+.5*cap(signal/100))*(.65+.35*cap(minor/.008));
    return {light,contrast,noise,focus,area,signal,minor,map,score};
  }
  function moved(a,b){
    if(!b || a.map.length!==b.map.length)return true;
    const threshold=Math.max(9,a.contrast*.1,a.noise*1.25);
    let changed=0;
    for(let i=0;i<a.map.length;i++)if(Math.abs(a.map[i]-b.map[i])>threshold)changed++;
    return changed>a.map.length*.025;
  }

  let timer=0,preview=null;
  function stop(){
    clearInterval(timer);timer=0;
    if(preview){preview.width=preview.height=1;preview=null}
    const hint=document.getElementById('camQuality');
    if(hint){hint.textContent='';delete hint.dataset.state}
  }

  function start(video){
    stop();
    const probe=preview=document.createElement('canvas');
    const hint=document.getElementById('camQuality');
    let last=null,count=0;
    function tick(){
      let a=null;
      try{if(!document.hidden && video.readyState>=2)a=analyze(video,probe)}catch{}
      let state='hold',msg='保持稳定，正在检查画面。';
      if(!a){state='unavailable';msg='请查看预览，手动拍照。'}
      else if(a.light<88){state='dark';msg='画面偏暗，请补光。'}
      else if(a.contrast<Math.max(20,5.5*a.noise)||a.area<.012){
        state='empty';msg='文字太少或不够明显，请将题目对准画面中央。';
      }else if(last && moved(a,last)){state='motion';msg='画面在移动，请稳住试卷。'}
      else if(a.focus<.183||a.signal<Math.max(16,4.4*a.noise)||a.minor<.0018){
        state='blur';msg='文字可能偏糊，请调整试卷距离。';
      }else if(++count>=6){state='ready';msg='画面清晰，可以拍照。'}
      if(state!=='hold' && state!=='ready')count=0;
      last=a;
      if(hint && hint.dataset.state!==state){hint.dataset.state=state;hint.textContent=msg}
      if(count===6)video.dispatchEvent(new CustomEvent('papersteady'));
    }
    timer=setInterval(tick,200);
    tick();
  }

  // Rank a short burst with a small probe. Keep one original-colour frame;
  // never synthesize strokes or stack text from different instants.
  async function best(video,active){
    const probe=document.createElement('canvas'),out=document.createElement('canvas');
    const start=performance.now();
    let peak=-1,keep=false;
    try{
      for(let i=0;i<8 && performance.now()-start<850;i++){
        if(!active())return null;
        const a=analyze(video,probe);
        if(a && a.score>peak){
          const w=video.videoWidth,h=video.videoHeight;
          const scale=Math.min(1,2560/Math.max(w,h),Math.sqrt(4900000/(w*h)));
          const W=Math.floor(w*scale),H=Math.floor(h*scale);
          if(out.width!==W||out.height!==H){out.width=W;out.height=H}
          const ctx=out.getContext('2d',{alpha:false});
          ctx.imageSmoothingQuality='high';
          ctx.drawImage(video,0,0,W,H);
          peak=a.score;
        }
        if(i<7)await new Promise(done=>setTimeout(done,90));
      }
      keep=peak>=0 && active();
      return keep?out:null;
    }catch{return null}
    finally{
      probe.width=probe.height=1;
      if(!keep)out.width=out.height=1;
    }
  }
  window.frameGuide={start,stop,best};
})();
