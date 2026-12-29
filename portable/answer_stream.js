// One click, one request. An unusual Content-Type never triggers a second answer.
async function askInk(request,signal){
 const headers={'Content-Type':'application/json','Accept':'application/x-ndjson, application/json',
                'X-Inkling-Page':'__INK_PAGE_KEY__'};
 const go=$('askBtn'), stop=$('stopBtn');
 let cancel;
 if(globalThis.crypto?.getRandomValues){
  const bytes=globalThis.crypto.getRandomValues(new Uint8Array(16));
  headers['X-Inkling-Attempt']=Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
 }
 function interrupt(){
  restore();
  if(headers['X-Inkling-Attempt']){
   // Separate from the aborted fetch. A delayed stop can target only this attempt.
   fetch('/api/ask/stop',{method:'POST',headers,mode:'same-origin',redirect:'error',
    cache:'no-store',keepalive:true,referrer:location.origin+'/',referrerPolicy:'same-origin'}).catch(()=>{});
  }
 }
 function restore(){
  if(cancel?.isConnected){cancel.remove();go.hidden=false}
 }
 if(go?.parentNode && stop){
  stop.textContent='停止本题';
  cancel=document.createElement('button');
  cancel.id='stopCurrentAnswer';cancel.type='button';cancel.className='btn';
  cancel.textContent='停止本题';cancel.title='立即中断当前推理或复核，保留题目和代码';
  cancel.style.cssText='color:#963e21;border-color:#dbab9b;background:#fff6f1;min-height:43px;padding:9px 17px;border-radius:9px';
  cancel.onclick=()=>stop.click();
  go.after(cancel);go.hidden=true;
 }
 signal.addEventListener('abort',interrupt,{once:true});
 try{
  return await readInkResponse(request,signal,headers);
 }finally{
  signal.removeEventListener('abort',interrupt);
  restore();
 }
}
async function readInkResponse(request,signal,headers){
 const stream=typeof ReadableStream==='function' && typeof TextDecoder==='function'
              && typeof ReadableStream.prototype.getReader==='function';
 const response=await fetch('/api/ask',{
  method:'POST',cache:'no-store',signal,mode:'same-origin',redirect:'error',
  referrer:location.origin+'/',referrerPolicy:'same-origin',
  headers,
  body:JSON.stringify({...request,stream})
 }).catch(e=>{
  if(signal.aborted)throw e;
  throw Error('无法连接本机答题服务。请检查启动窗口和本页端口，题目已保留。');
 });
 signal.throwIfAborted();
 const status=response.status;
 const mime=(response.headers.get('content-type')||'').split(';')[0].trim().toLowerCase();
 const context='HTTP '+status+'，'+(mime||'无响应类型');
 const problem=msg=>Error(msg+'（'+context+'）。题目已保留，未自动重发。');
 if(!response.ok){
  let data=null;
  if(mime==='application/json')data=await response.json().catch(()=>null);
  signal.throwIfAborted();
  if(typeof data?.error==='string'&&data.error.trim())throw Error(data.error);
  if(status===403)throw problem('本机拒绝了答题请求，请从启动窗口的地址新开页面');
  if(status===404||status===405)throw problem('当前端口没有答题接口，请核对启动地址');
  if(status===413)throw problem('题目与代码过长，请缩短后再提交');
  throw problem('答题服务返回异常，请查看本机启动窗口');
 }
 const valid=x=>x?.ink && typeof x.answer==='string' && x.answer.trim();
 const answer=document.createTextNode('');
 $('answerBody').replaceChildren(answer);
 let received=false;
 function record(event){
  if(valid(event))return event;
  if(event?.type==='error'||typeof event?.error==='string')throw Error(event.text||event.error||'生成失败，请检查本机服务。');
  if(event?.type==='done'){
   if(!valid(event.data))throw problem('回答已结束，但没有收到正文');
   return event.data;
  }
  if(event?.type==='status'&&typeof event.text==='string')$('inkStatus').textContent=event.text;
  if(event?.type==='delta'&&typeof event.text==='string'&&event.text){
   if(!answer.length)$('inkStatus').textContent='正在生成…';
   answer.appendData(event.text);
  }
 }
 function line(text){
  if(!text.trim())return;
  received=true;
  let event;
  try{event=JSON.parse(text)}catch{throw problem('收到的内容不是完整答题数据，请核对服务端口')}
  return record(event);
 }
 function incomplete(){
  return problem(received?'回答传输中断，未收到完成标记':'答题服务返回空内容');
 }
 // Some local clients buffer the stream or report it as plain text or JSON.
 // Decode only this response and require a valid final result.
 if(!stream||!response.body?.getReader||!['application/x-ndjson','application/ndjson'].includes(mime)){
  const body=await response.text();
  signal.throwIfAborted();
  if(!body.trim())throw incomplete();
  if(body.trimStart().startsWith('<'))throw problem('收到了网页而非答题结果，请核对本机地址');
  let parsed;
  try{parsed=JSON.parse(body)}catch{}
  if(parsed!==undefined){
   received=true;
   const result=record(parsed);
   if(result)return result;
  }else{
   for(const text of body.split('\n')){
    const result=line(text);
    if(result)return result;
   }
  }
  throw incomplete();
 }
 const reader=response.body.getReader(),decoder=new TextDecoder('utf-8',{fatal:true});
 let pending='';
 try{
  while(true){
   let chunk;
   try{chunk=await reader.read()}catch{signal.throwIfAborted();throw incomplete()}
   signal.throwIfAborted();
   const lines=(pending+decoder.decode(chunk.value,{stream:!chunk.done})).split('\n');
   pending=chunk.done?'':lines.pop();
   for(const text of lines){
    const result=line(text);
    if(result)return result;
   }
   if(chunk.done)throw incomplete();
  }
 }finally{
  reader.cancel().catch(()=>{});
  reader.releaseLock();
 }
}
