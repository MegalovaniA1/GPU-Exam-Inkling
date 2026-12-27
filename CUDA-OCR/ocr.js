// All resources are served from this process on loopback. No OCR text is auto-submitted.
(()=>{
'use strict';
const base=new URL(document.currentScript.dataset.assets,location.origin).href;
const $=id=>document.getElementById(id);
const node=(tag,cls='',text='')=>{const e=document.createElement(tag);if(cls)e.className=cls;e.textContent=text;return e};
const kind=$('scanKind'),edit=$('scanText'),choice=node('select'),risk=node('div');
choice.id='scanEngine';choice.setAttribute('aria-label','代码识别方式');
for(const [value,label] of [['auto','自动选择引擎'],['english','本地英文 OCR'],['windows','Windows 原版']]){
 const op=node('option','',label);op.value=value;choice.add(op);
}
kind.after(choice);risk.id='scanRisk';risk.hidden=true;edit.after(risk);
const tools=node('div','scan-tools'),run=node('button','btn','离线自测'),ver=node('span');
run.id='scanTest';run.type='button';ver.id='scanVerify';ver.setAttribute('role','status');
tools.append(run,ver);$('scanPreview').before(tools);
const syncKind=()=>{
 const code=kind.value==='code';
 choice.hidden=kind.value==='text';
 $('toCode').classList.toggle('primary',code);
 $('toQ').classList.toggle('primary',!code);
};
kind.addEventListener('change',syncKind);syncKind();
choice.onchange=()=>document.dispatchEvent(new Event('cuda-scan-mode'));
$('showScan').addEventListener('click',()=>{
 if($('scanPreview').hidden){kind.value='auto';syncKind()}
});
new MutationObserver(syncKind).observe($('scanPreview'),{attributes:true,attributeFilter:['hidden']});
const label=()=>{const t=$('pickScan').parentElement.querySelector('.muted');if(t)t.textContent='整题直接粘到题干框，含代码和选项也可。单独代码粘到代码框。识别后可修改，选中文字仅填入选区。'};
label();
const names=[
 'threadIdx','blockIdx','blockDim','gridDim','warpSize','__syncthreads','__syncwarp',
 '__shfl_down_sync','__shfl_sync','__ballot_sync','__activemask','__shared__','__global__',
 '__device__','__host__','__constant__','__restrict__','__forceinline__','cudaMalloc',
 'cudaFree','cudaMemset','cudaMemcpy','cudaMemcpyAsync','cudaMemcpyHostToDevice',
 'cudaMemcpyDeviceToHost','cudaMemcpyDeviceToDevice','cudaDeviceSynchronize',
 'cudaGetLastError','cudaStreamSynchronize','atomicAdd','atomicMax','atomicMin','atomicCAS','float','double','long','bool','volatile','while','else'
];
const dim=new Set(names.slice(0,4));
const normalize=t=>t.replace(/[1Il|]/g,'l').replace(/0/g,'o').toLowerCase();
const dictionary=new Map(names.map(v=>[normalize(v),v]));
// Only near-identical reserved CUDA tokens in an appropriate syntactic position.
// Never infer a coordinate, index expression, literal, missing comparison, or operator.
function fix(text){
 const changes=new Set();
 let inComment=false;
 const lines=text.split('\n').map(line=>{
   const before=inComment;
   if(inComment&&line.includes('*/'))inComment=false;
   if(line.lastIndexOf('/*')>line.lastIndexOf('*/'))inComment=true;
   if(before||/["']|^\s*#/.test(line)||line.includes('/*'))return line;
   const head=line.split('//',1)[0];
   return line.replace(/[a-zA-Z_][a-zA-Z_0-9]*/g,(word,pos)=>{
    if(pos>=head.length)return word;
    const wanted=dictionary.get(normalize(word));
    if(!wanted||wanted===word||/[\w.]/.test(line[pos-1]||''))return word;
    const right=line.slice(pos+word.length);
    if(['float','double','long','bool','volatile','else'].includes(wanted)){
     if(!/[1I0]/.test(word)||!/^[\s*]+[a-zA-Z_{]/.test(right))return word;
    }
    else if(dim.has(wanted)){if(!/^\s*\.\s*[xyz]\b/.test(right))return word}
    else if(wanted.endsWith('__')){if(!/^\s+[\w_]/.test(right))return word}
    else if(wanted==='warpSize'||!/^\s*\(/.test(right))return word;
    changes.add(word+' → '+wanted);return wanted;
   });
 });
 return {text:lines.join('\n'),changes:[...changes]};
}
function focus(line,offset){
 edit.focus();edit.setSelectionRange(offset,offset);
 edit.scrollTop=Math.max(0,(line-2)*parseFloat(getComputedStyle(edit).lineHeight));
}
function annotate(original,notes,uncertain=[]){
 risk.replaceChildren();risk.hidden=false;
 const value=edit.value,lines=value.split('\n');
 const flags=[],stack=[],partners={')':'(',']':'[','}':'{'};
 const body=node('div','review-body');
 let offset=0,total=0,block=false;
 for(let n=0;n<lines.length;n++){
  const line=lines[n],where=offset;offset+=line.length+1;
  const s=line.replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\/\/.*$/g,'');
  for(let i=0;i<s.length;i++){
   if(block){if(s.slice(i,i+2)==='*/'){block=false;i++}continue}
   if(s.slice(i,i+2)==='/*'){block=true;i++;continue}
   if('([{'.includes(s[i]))stack.push([s[i],n+1]);
   if(')]}'.includes(s[i])&&stack.pop()?.[0]!==partners[s[i]])flags.push('第 '+(n+1)+' 行右括号');
  }
  if(/\b\w+\s+[Il1|]=(?!=)|\b\w+[|lI]dx\b|\b\w+\?[\w)]/.test(s))flags.push('第 '+(n+1)+' 行可疑字符');
  const hits=[...line.matchAll(/(?:\b(?:threadIdx|blockIdx|blockDim|gridDim)\s*\.\s*[xyz]\b)|(?:\b(?:thread|b[lI1][o0]ck|grid)\w*\s*\.\s*[xyz]\b)|(?:\b(?:0[xX][0-9a-fA-F]+|\d+(?:\.\d+)?)[fFuUlL]*\b)|(?:[＝；，。＜＞×（）［］【】])|(?:<<<|>>>|<<|>>|<=|>=|==|!=|&&|\|\||\+\+|--|[+\-*\x2f^%&|!<>=~\[\](){}?:])/g)];
  const doubt=new Set(uncertain.filter(x=>x.line===n+1).map(x=>x.column-1));
  if(!hits.length&&!doubt.size)continue;
  for(const index of doubt)if(!hits.some(x=>index>=x.index&&index<x.index+x[0].length)&&line[index])hits.push({0:line[index],index});
  hits.sort((a,b)=>a.index-b.index);
  total++;
  if(total>100)continue;
  const btn=node('button','review-line'),code=node('code');btn.type='button';btn.title='定位第 '+(n+1)+' 行';
  btn.append(node('span','',String(n+1)),code);btn.onclick=()=>focus(n,where);
  let p=0;
  for(const match of hits){
   const t=match[0],suspect=[...t].some((_,i)=>doubt.has(match.index+i))||/[＝；，。＜＞×（）［］【】]/.test(t)||(/^[a-z]/i.test(t)&&!dim.has(t.split('.')[0].trim()));
   code.append(line.slice(p,match.index),node('mark',suspect?'err':'',t));p=match.index+t.length;
  }
  code.append(line.slice(p));body.append(btn);
 }
 for(const [c,n] of stack.slice(0,5))flags.push('第 '+n+' 行 '+c);
 risk.append(node('div','review-title','对照截图 · 点击行号定位'));
 for(const msg of notes)risk.append(node('div','review-note',msg));
 if(flags.length)risk.append(node('div','review-note','请复核括号和易混字符　'+flags.slice(0,6).join('，')+'。片段不完整时请结合上下文核对。'));
 risk.append(node('div','review-note','标色处请核对数字、线程坐标、下标和运算符。请同时检查有没有整项漏识别。'));
 if(total)risk.append(body);
 if(total>100)risk.append(node('div','review-note','仅显示前 100 个待核对行，建议分段。'));
 const more=node('details');more.append(node('summary','','查看引擎原文'),node('pre','',original));risk.append(more);
}
let reviewData=null;
function clear(){reviewData=null;risk.hidden=true;risk.replaceChildren();syncKind()}
function review(result){
 reviewData={original:result.original,notes:result.notes||[],uncertain:result.uncertain||[]};
 annotate(reviewData.original,reviewData.notes,reviewData.uncertain);
}
edit.addEventListener('input',()=>{if(reviewData)annotate(reviewData.original,reviewData.notes)});
let pending=null;
async function english(src){
 if(pending)throw Error('英文识别仍在进行，请稍后重试。');
 const work=async()=>{
  const tess=window.Tesseract;
  let worker,timeout,ended=false;
  const job=async()=>{
   worker=await tess.createWorker('eng',1,{
    workerPath:base+'worker.min.js',corePath:base+'tesseract-core-lstm.wasm.js',
    langPath:base.slice(0,-1),workerBlobURL:false,cacheMethod:'none',gzip:true,
    errorHandler:()=>{}
   },{load_system_dawg:'0',load_freq_dawg:'0'});
   if(ended){await worker.terminate();throw Error('本机识别超时')}
   await worker.setParameters({tessedit_pageseg_mode:'6',preserve_interword_spaces:'1',user_defined_dpi:'300'});
   const {data}=await worker.recognize(src,{}, {blocks:true,text:true});
   const patched=window.ExamScan.repair(data,src);
   return {...patched,original:data.text.trimEnd(),confidence:data.confidence};
  };
  try{
   return await Promise.race([job(),new Promise((_,bad)=>{timeout=setTimeout(()=>bad(Error('英文识别超时')),30000)})]);
  }finally{ended=true;clearTimeout(timeout);if(worker)await worker.terminate()}
 };
 pending=work();
 try{return await pending}finally{pending=null}
}
function cropCanvas(image,[x,y,w,h]){
 if(w<3||h<3)throw Error('选区太小，请重新选择。');
 if(w*h>6600000)throw Error('选区太大，请框选一道题的代码。');
 const c=node('canvas');c.width=w;c.height=h;
 const g=c.getContext('2d',{alpha:false,willReadFrequently:true});
 g.drawImage(image,x,y,w,h,0,0,w,h);
 const pixels=g.getImageData(0,0,w,h),d=pixels.data;
 let sum=0;
 for(let i=0;i<d.length;i+=4){const z=(d[i]*3+d[i+1]*6+d[i+2])/10;sum+=z;d[i]=d[i+1]=d[i+2]=z}
 if(sum/(d.length/4)<114)for(let i=0;i<d.length;i+=4)d[i]=d[i+1]=d[i+2]=255-d[i];
 // Fractional browser crops occasionally include one solid border row or column.
 // Remove only edge pixels in near-solid rules that extend across the entire crop.
 if(w>60&&h>20){
  const strip=(start,step,n)=>{
   let dark=0;
   for(let i=0;i<n;i++)if(d[4*(start+step*i)]<135)dark++;
   if(dark/n>.96)for(let i=0;i<n;i++)d.fill(255,4*(start+step*i),4*(start+step*i)+3);
  };
  for(let a=0;a<2;a++){strip(a*w,1,w);strip((h-a-1)*w,1,w);strip(a,w,h);strip(w-1-a,w,h)}
 }
 g.putImageData(pixels,0,0);return c;
}
function englishImage(src){
 const c=node('canvas'),w=src.width,h=src.height;
 const scale=Math.min(2.5,2800/Math.max(w,h),Math.sqrt(5000000/(w*h)));
 c.width=Math.round(w*scale)+40;c.height=Math.round(h*scale)+40;
 const g=c.getContext('2d',{alpha:false});
 g.fillStyle='white';g.fillRect(0,0,c.width,c.height);
 g.imageSmoothingQuality='high';g.drawImage(src,20,20,c.width-40,c.height-40);
 return c;
}
async function read(canvas,box,valid,win=""){
 const img=cropCanvas(canvas,box);
 let result,engine,notes=[];
 const mixed=choice.value==='auto'&&window.ExamScan.route(win)==='mixed';
 if(choice.value==='auto'&&window.cudaGlyph&&!mixed){
  try{
   const data=await window.cudaGlyph(img);
   if(data?.accept&&data.text.trim()){
    result=data;engine='等宽代码 · '+data.font;
    notes=(data.warnings||[]).slice(0,5);
   }
  }catch(e){console.warn('等宽字形识别未完成，将尝试英文 OCR。',e.message)}
 }
 if(!valid())return;
 if(!result){
  try{
   const data=await english(englishImage(img));
   if(!data.text.trim())return null;
   result=data;engine='本地英文 OCR';notes.push(...data.notes);
   if(mixed){
    let split=null;
    try{split=await window.ExamScan.zones(img,result.text,win,notes,valid)}catch(e){console.warn('分区识别未完成，保留原流程。',e.message)}
    if(!valid())return;
    result.text=split?.text||window.ExamScan.merge(result.text,win,notes);
    if(split)result.original+='\n\n'+split.original;
    result.original='Windows OCR\n'+win+'\n\n英文 OCR\n'+result.original;
    engine='中英混排 · 本机识别';
   }
   if(!mixed)notes.push('请核对符号、下标和代码注释。识别有误可直接修改。');
  }catch(e){console.warn('本地英文识别不可用',e.message);return null}
 }
 const corrected=fix(result.text);
 if(corrected.changes.length)notes.push('已校正 CUDA 标识符　'+corrected.changes.join('，'));
 return {text:corrected.text,original:result.original||result.text,label:engine,notes,uncertain:result.uncertain};
}
async function test(){
 const c=node('canvas');c.width=700;c.height=150;
 const g=c.getContext('2d');g.fillStyle='white';g.fillRect(0,0,c.width,c.height);
 g.fillStyle='black';g.font='34px Consolas, monospace';
 g.fillText('int i = threadIdx.x;',18,48);
 g.fillText('out[i] = 2 * i + 1;',18,102);
 const data=await window.cudaGlyph(c);
 const mono=!!(data?.accept&&data.text.replace(/\s/g,'')==='inti=threadIdx.x;out[i]=2*i+1;');
 g.fillStyle='white';g.fillRect(0,0,c.width,c.height);g.fillStyle='black';g.font='40px Arial';g.fillText('CUDA 128',24,94);
 const en=await english(c);
 const englishOK=/CUDA\s*128/i.test(en.text);
 return {ok:mono&&englishOK,mono,english:englishOK};
}
run.onclick=async()=>{
 run.disabled=true;ver.textContent='正在检测等宽识别与英文 OCR…';ver.removeAttribute('data-bad');
 try{
  const t=await test();
  ver.textContent='等宽代码 '+(t.mono?'通过':'请检查')+' · 本地英文 '+(t.english?'通过':'请检查');
  if(!t.ok)ver.dataset.bad='1';
 }catch(e){ver.dataset.bad='1';ver.textContent='未通过，请核对增强文件和浏览器。'+e.message}
 finally{run.disabled=false}
};
window.CudaScan={clear,read,review,test};
})();
