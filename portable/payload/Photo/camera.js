// Camera access is granted only by the browser. The stream never leaves the page.
(()=>{
'use strict';
function mount(){
 const $=id=>document.getElementById(id);
 const dialog=$('cameraDialog'),trigger=$('showScan'),q=$('q'),form=$('find');
 if(!trigger||!q||!$('nextQuestion')||!dialog?.showModal||!$('scanFile')||$('cameraOpen'))return;
 const button=document.createElement('button');
 button.type='button';button.className=trigger.className;button.id='cameraOpen';
 button.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M4 6.5h3L9 4h6l2 2.5h3a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8.5a2 2 0 0 1 2-2Z"/><circle cx="12" cy="13" r="4"/></svg>拍照识题';
 button.title='使用摄像头拍一道题，本地识别。校对后再答题。';
 button.setAttribute('aria-haspopup','dialog');trigger.after(button);
 const video=$('camVideo'),frame=$('camFrame'),text=$('camText'),device=$('camDevice');
 const shutter=$('camShutter'),answer=$('camAnswer'),fill=$('camFill'),retry=$('camRetry');
 let gen=0,stream=null,selected='',turns=0,observer=null,timer=0,ours=false,phase='',savedEngine='',savedKind='';
 const active=t=>dialog.open&&gen===t;
 const stop=s=>s?.getTracks().forEach(track=>track.stop());
 function release(){
  const current=stream;stream=null;
  video.onloadedmetadata=video.oncanplay=null;
  video.pause();video.srcObject=null;stop(current);
 }
 function message(s,warn=false){
  $('camStatus').textContent=s;$('camStatus').toggleAttribute('data-warn',warn);
 }
 function view(mode){
  phase=mode;
  const review=mode==='review', live=mode==='live', failed=mode==='failed';
  dialog.classList.toggle('reviewing',review);
  video.hidden=!live;frame.hidden=mode!=='reading'&&!review;
  $('camReview').hidden=!review;answer.hidden=fill.hidden=!review;
  shutter.hidden=!live;shutter.disabled=!live;
  device.hidden=!live||device.options.length<2;
  retry.hidden=!review&&!failed;retry.textContent=review?'重拍':'重试';
  $('camRotate').hidden=!live;
  $('camFile').hidden=!failed;
  $('camAdjust').hidden=!review||!ours||$('scanPreview').hidden;
  $('camHeading').textContent=review?'检查识别结果':mode==='reading'?'正在识别':'拍照识题';
  $('camFoot').textContent=review?
   (q.value.trim()||$('code').value.trim()?'确认或填入会替换上题和旧代码。取消可保留原题。':'点击照片可放大核对。只有“确认并答题”会发送文字。'):
   '仅本机处理，不开麦克风。拍摄后关闭摄像头，确认前不会发题。';
 }
 function unwatch(){observer?.disconnect();observer=null;clearTimeout(timer);timer=0}
 function discardScan(){
  if(!ours)return;
  ours=false;$('scanClear').click();
  $('scanKind').value=savedKind;
  if($('scanEngine'))$('scanEngine').value=savedEngine;
 }
 function clean(keep=false){
  ++gen;unwatch();release();
  if(!keep)discardScan();
  else ours=false;
  text.value='';$('camChecks').replaceChildren();frame.width=frame.height=1;frame.classList.remove('enlarged');
  phase='';dialog.close();device.replaceChildren();selected='';
 }
 function fail(e){
  release();view('failed');
  const reason={
   NotAllowedError:'摄像头访问被拒绝。请允许此页面使用摄像头，并检查 Windows 的相机隐私设置。',
   NotFoundError:'未发现可用摄像头。请连接设备或选择已有图片。',
   NotReadableError:'无法读取摄像头。请关闭占用它的相机、会议等程序后重试。',
   OverconstrainedError:'该摄像头暂不支持当前设置，请重试或选择已有图片。',
   SecurityError:'浏览器禁止此页面使用摄像头。请从本机答题入口打开。',
   Unsupported:'当前页面无法调用摄像头。请从本机答题入口打开，或选择已有图片。',
   Ended:'摄像头已断开，请重试。'
  };
  selected='';message(reason[e?.name]||'无法打开摄像头，请检查设备和权限，或选择已有图片。',true);
 }
 async function start(){
  const t=++gen;
  unwatch();discardScan();release();
  text.value='';frame.width=frame.height=1;frame.classList.remove('enlarged');
  turns=0;video.style.transform='';device.replaceChildren();view('starting');
  message('正在请求摄像头。若浏览器询问权限，请允许此页面使用摄像头。');
  const md=navigator.mediaDevices;
  if(!window.isSecureContext||!md?.getUserMedia){fail({name:'Unsupported'});return}
  try{
   const settings={width:{ideal:1920},height:{ideal:1080}};
   if(selected)settings.deviceId={exact:selected};
   const current=await md.getUserMedia({video:settings,audio:false});
   if(!active(t)){stop(current);return}
   stream=current;
   const track=stream.getVideoTracks()[0];
   if(!track)throw {name:'NotFoundError'};
   track.onended=()=>{if(active(t)&&stream===current)fail({name:'Ended'})};
   video.muted=true;video.srcObject=stream;
   await video.play();
   if(!active(t)||stream!==current)return;
   view('live');message('请让一道题填满画面，保留全部选项。拍清后可核对并修改文字。');
   try{
    const devices=(await md.enumerateDevices()).filter(d=>d.kind==='videoinput'&&d.deviceId);
    if(!active(t)||stream!==current||phase!=='live')return;
    selected=track.getSettings?.().deviceId||selected;
    devices.forEach((d,i)=>device.add(new Option(d.label||'摄像头 '+(i+1),d.deviceId,false,d.deviceId===selected)));
    device.hidden=devices.length<2;
   }catch{/* The current video is usable without a device list. */}
  }catch(e){if(active(t))fail(e)}
 }
 function flagLines(){
  const box=$('camChecks'),value=text.value;
  box.replaceChildren();box.hidden=true;
  if(!value||value.length>q.maxLength)return;
  let offset=0,count=0;
  const options=(value.match(/^[ \t]*[A-H][.、:：)）]/gm)||[]).length;
  for(const [n,line] of value.split('\n').entries()){
   const at=offset;offset+=line.length+1;
   const why=[];
   if(/\b(?:int|float|double|short|long|char|half|bool|size_t|unsigned)\s+\d\w*\s*(?:[=;,\[]|$)/.test(line))why.push('变量名');
   if([...line.matchAll(/\b(?:threadIdx|blockIdx|blockDim|gridDim)\s*\.\s*(\w+)/g)].some(m=>!/^[xyz]$/.test(m[1])))why.push('线程坐标');
   if(options>=2&&/^\s*[A-H][a-zA-Z]{1,2}[.、:：)）]\s/.test(line))why.push('选项标记');
   if((line.match(/\[/g)||[]).length!==(line.match(/\]/g)||[]).length)why.push('方括号');
   if(!why.length)continue;
   if(!count)box.append('请核对');
   const jump=document.createElement('button');jump.type='button';
   jump.textContent='第 '+(n+1)+' 行 '+why.join('、');
   jump.onclick=()=>{
    text.focus();text.setSelectionRange(at,at+line.length);
    text.scrollTop=Math.max(0,(n-2)*parseFloat(getComputedStyle(text).lineHeight));
   };
   box.append(jump);box.hidden=false;
   if(++count>=4)break;
  }
 }
 function checkText(){
  const len=text.value.length;
  $('camCount').textContent=len+' / '+q.maxLength+' 字'+(len>q.maxLength?'，请删减后提交':'');
  fill.disabled=!text.value.trim()||len>q.maxLength;
  answer.disabled=fill.disabled||$('askBtn').disabled;
 }
 function review(value,reason){
  unwatch();
  text.value=value;view('review');checkText();flagLines();
  message(reason||'请对照照片检查数字、括号、下标、运算符和全部选项。文字可直接修改。',!!reason);
  text.focus();text.setSelectionRange(0,0);text.scrollTop=0;
 }
 function recognise(blob,t){
  if(!active(t))return;
  if(!blob||blob.size>24000000){review('','照片过大，请重拍或手动输入。');return}
  try{
   const files=new DataTransfer();
   files.items.add(new File([blob],blob.type==='image/png'?'camera.png':'camera.jpg',{type:blob.type}));
   const input=$('scanFile');
   input.files=files.files;
   savedKind=$('scanKind').value;savedEngine=$('scanEngine')?.value||'auto';
   $('scanKind').value='auto';
   if($('scanEngine'))$('scanEngine').value='auto';
   ours=true;
   // Use the same picker, Windows OCR and mixed CUDA pass as an uploaded image.
   // The only "ready" signal is the completion of THIS scan, never a paste.
   observer=new MutationObserver(()=>{
    if(!active(t)||phase!=='reading'||$('scanAgain').disabled)return;
    if(!$('scanEdit').hidden){review($('scanText').value);return}
    const status=$('scanStatus').textContent;
    if(status&&!/正在|请稍候/.test(status))review('',status);
   });
   for(const id of ['scanAgain','scanEdit','scanStatus'])
    observer.observe($(id),{attributes:true,childList:true,characterData:true,subtree:true});
   input.dispatchEvent(new Event('change',{bubbles:true}));
   timer=setTimeout(()=>{if(active(t)&&phase==='reading'){
    unwatch();discardScan();review('','本机识别超时，可重拍或手动录入。');
   }},75000);
  }catch{discardScan();review('','当前浏览器未能导入照片，请重拍或选择图片。')}
 }
 function take(){
  if(phase!=='live'||!stream)return;
  const w=video.videoWidth,h=video.videoHeight;
  if(!w||!h){message('正在准备画面，请稍后拍照。',true);return}
  try{
   const scale=Math.min(1,4000/Math.max(w,h));
   const u=Math.round(w*scale),v=Math.round(h*scale);
   frame.width=turns%2?v:u;frame.height=turns%2?u:v;
   const ctx=frame.getContext('2d',{alpha:false});
   ctx.translate(frame.width/2,frame.height/2);
   ctx.rotate(turns*Math.PI/2);
   ctx.drawImage(video,-u/2,-v/2,u,v);
   ctx.resetTransform();
   release();view('reading');
   message('摄像头已关闭。正在本地识别题干、代码和选项…');
   const t=gen;
   // Preserve thin strokes and punctuation without another JPEG generation.
   frame.toBlob(blob=>{
    if(!active(t))return;
    if(blob&&blob.size<=24000000)recognise(blob,t);
    else frame.toBlob(smaller=>recognise(smaller,t),'image/jpeg',0.98);
   },'image/png');
  }catch{fail()}
 }
 function commit(send){
  if(phase!=='review'||!dialog.open||fill.disabled||$('askBtn').disabled)return;
  const value=text.value;
  if(!value.trim()||value.length>q.maxLength)return;
  clean();
  $('nextQuestion').click();
  q.value=value;q.dispatchEvent(new Event('input',{bubbles:true}));q.focus();
  if(send&&q.value===value&&!$('code').value&&!$('codeMode').checked)$('askBtn').click();
 }
 button.addEventListener('click',()=>{
  if(dialog.open||$('askBtn').disabled)return;
  if(!$('scanPane').hidden&&(!$('scanPreview').hidden||$('scanAgain').disabled)){
   if(!confirm('拍照会替换截图识别区的图片和文字。已填入的题干与代码会保留到确认时。继续拍照吗？'))return;
   $('scanClear').click();
  }
  dialog.showModal();start();
 });
 dialog.addEventListener('cancel',e=>{e.preventDefault();clean()});
 document.addEventListener('paste',e=>{
  if(dialog.open&&e.clipboardData?.files?.length){
   e.preventDefault();e.stopImmediatePropagation();
   message('请先取消拍照，再回题干框粘贴图片。',true);
  }
 },true);
 dialog.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();e.stopPropagation()}
 });
 form.addEventListener('submit',e=>{if(dialog.open){e.preventDefault();e.stopImmediatePropagation()}},true);
 $('camCancel').onclick=()=>clean();
 $('camFile').onclick=()=>{clean();trigger.click();$('pickScan').click()};
 $('camAdjust').onclick=()=>{
  if(text.value!==$('scanText').value&&!confirm('转到框选会放弃本次文字修改。继续吗？'))return;
  clean(true);$('scanPane').scrollIntoView({block:'nearest'});
 };
 $('camRotate').onclick=()=>{
  if(phase!=='live')return;
  turns=(turns+1)%4;
  const shrink=turns%2?Math.min(video.clientWidth/video.clientHeight,video.clientHeight/video.clientWidth):1;
  video.style.transform='rotate('+turns*90+'deg) scale('+shrink+')';
 };
 frame.onclick=()=>frame.classList.toggle('enlarged');
 retry.onclick=()=>{if(phase==='review'||phase==='failed')start()};
 device.onchange=()=>{selected=device.value;start()};
 shutter.onclick=take;fill.onclick=()=>commit(false);answer.onclick=()=>commit(true);
 text.oninput=()=>{checkText();flagLines()};
 window.addEventListener('pagehide',()=>{if(dialog.open)clean()});
 document.addEventListener('visibilitychange',()=>{
  if(document.hidden&&dialog.open&&(phase==='live'||phase==='starting'))clean()
 });
 const sync=()=>{button.disabled=$('askBtn').disabled;if(phase==='review')checkText()};
 new MutationObserver(sync).observe($('askBtn'),{attributes:true,attributeFilter:['disabled']});sync();
}
window.addEventListener('DOMContentLoaded',()=>setTimeout(mount,0),{once:true});
})();
