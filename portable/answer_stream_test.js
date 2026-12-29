// Standalone client tests. No browser, model, networking or third-party dependencies.
const assert=require('node:assert/strict');
const vm=require('node:vm');
const read=require('node:fs').readFileSync;
const source=read(require('node:path').join(__dirname,'answer_stream.js'),'utf8');
const result={answer:'试题 B',ink:{complete:true},error:'复核提示'};
const done=JSON.stringify({type:'done',data:result});
const delta=JSON.stringify({type:'delta',text:'部'});
const lines=delta+'\r\n'+done;
let count=0;
async function simulate(data,type,status=200,reader=true){
 const e={replaceChildren(){}},signal=new AbortController().signal;
 const context=vm.createContext({
  location:{origin:'http://127.0.0.1:18770'},$:()=>e,TextDecoder,
  ReadableStream:reader?ReadableStream:undefined,
  document:{createTextNode:()=>({appendData(){}})},
  fetch:async (path,options)=>{
   count++;
   assert.equal(path,'/api/ask');
   assert.equal(options.mode,'same-origin');
   assert.equal(options.referrerPolicy,'same-origin');
   assert.equal(options.referrer,'http://127.0.0.1:18770/');
   assert.equal(options.redirect,'error');
   assert.deepEqual(JSON.parse(options.body),{q:'X',stream:reader});
   return new Response(data,{status,headers:{'Content-Type':type}});
  }
 });
 const fn=vm.runInContext(source+'\naskInk',context);
 const start=count;
 try{return await fn({q:'X'},signal)}
 finally{assert.equal(count,start+1)}
}
(async()=>{
 const stream='application/x-ndjson';
 const bytes=new TextEncoder().encode(lines);
 const chopped=new ReadableStream({start(c){for(const b of bytes)c.enqueue(Uint8Array.of(b));c.close()}});
 for(const [body,mime,reader] of [
    [chopped,stream],[lines,'text/plain'],[lines,'APPLICATION/X-NDJSON; Charset=utf-8'],
    [lines,'application/json'],[JSON.stringify(result,null,2),'application/json',false],
    [JSON.stringify(result),'application/json'],[done,'application/ndjson']]){
   assert.deepEqual(JSON.parse(JSON.stringify(await simulate(body,mime,200,reader))),result);
 }
 for(const [body,type,code,msg] of [
  ['<html/>','text/html',403,/403/],['<html/>','text/html',200,/网页/],
  ['{"error":"校验错误"}','application/json',400,/校验错误/],
  [null,stream,204,/空内容/],['',stream,200,/空内容/],[delta,stream,200,/中断/],
  [delta,'text/plain',200,/中断/],['{"type":"error","text":"超出上限"}',stream,200,/超出上限/],
  ['{"type":"done","data":{}}',stream,200,/正文/],['{',stream,200,/完整/],
  [done,'text/plain',502,/502/]]){
  await assert.rejects(()=>simulate(body,type,code),msg);
 }
 console.log('client checks passed:',count,'scenarios, one request per click');
})().catch(e=>{console.error(e);process.exitCode=1});
