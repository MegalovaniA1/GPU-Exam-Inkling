// Local page OCR. Preserve the source, apply conservative repairs only to visibly damaged tokens.
(()=>{
'use strict';
const slim=s=>s.replace(/\s/g,'');
const han=s=>(s.match(/[\u3400-\u9fff]/gu)||[]).length;
const codeHint=s=>/threadIdx|blockIdx|blockDim|warpSize|cuda[A-Z]|__\w+__|ascendc|acl(?:rt|nn)|DataCopy|(?:Init|Alloc|EnQue|DeQue|Free)Tensor|[;{}[\]=<>]/i.test(s);
const option=s=>/^\s*(?:[（(][a-hA-H][)）]|[A-Ha-h][.、)]\s*)/.test(s);
const cnLine=s=>han(s)>=2 && han(s)>=slim(s).length*.09 && /[\u3400-\u9fff]{2}|[。？：，、]/.test(s);
function route(win){
 const lines=win.trim().split(/\n/).filter(s=>s.trim());
 const c=lines.filter(cnLine);
 if(!c.length)return 'en';
 if(han(win)<5&&han(win)<slim(win).length*.07)return 'en';
 if(lines.some(s=>!cnLine(s)&&(codeHint(s)||option(s)||/[a-zA-Z]{3,}/.test(s)))||
    /__\w+__|\w\s*[\[\]{}]|(?:\w+::)+\w+|(?:\b(?:float|int|void)\s+\w+)|<</i.test(win))return 'mixed';
 return 'zh';
}
// Prefer Windows Chinese rows and Latin OCR on the remaining rows. Never drop an
// unmatched row from either end just because one of the engines missed it.
function merge(text,win,notes){
 const w=win.split(/\n/).map(s=>s.trim()).filter(Boolean);
 const e=text.split(/\n/).map(s=>s.trimEnd()).filter(s=>s.trim());
 if(!w.length||!e.length)return win||text;
 const compact=s=>s.toLowerCase().replace(/[^\da-z]/g,'').replace(/[i1l]/g,'i').replaceAll('0','o');
 const sim=(a,b)=>{
  if(slim(a)===slim(b))return 3;
  a=compact(a).slice(0,140);b=compact(b).slice(0,140);
  if(!a||!b)return 0;
  if(a===b)return 3;
  const l=new Set(Array.from(a.slice(1),(_,i)=>a.slice(i,i+2)));
  const r=new Set(Array.from(b.slice(1),(_,i)=>b.slice(i,i+2)));
  let same=0;for(const v of l)if(r.has(v))same++;
  return 5*same/(l.size+r.size||1);
 };
 if(w.length>200||e.length>200||win.length>25000||text.length>25000){
   notes.push('中英混排内容较长，先保留系统识别。建议分题截图。');return win;
 }
 const dp=Array.from({length:w.length+1},()=>Array(e.length+1).fill(0));
 const step=dp.map(r=>r.slice());
 for(let i=0;i<=w.length;i++)for(let j=0;j<=e.length;j++){
  if(!i&&!j)continue;
  const cost=[
   i&&j?dp[i-1][j-1]+sim(w[i-1],e[j-1])+(cnLine(w[i-1])?0.4:0):-Infinity,
   i?dp[i-1][j]-.85:-Infinity,
   j?dp[i][j-1]-.85:-Infinity];
  const best=Math.max(...cost);dp[i][j]=best;step[i][j]=cost.indexOf(best);
 }
 let i=w.length,j=e.length,lines=[],gap=false;
 while(i||j){
  const t=step[i][j];
  if(t===0){
   const a=w[--i],b=e[--j];
   lines.push(cnLine(a)?a:b);
  }else if(t===1){
   const a=w[--i];gap=true;
   if(cnLine(a)||option(a)||codeHint(a))lines.push(a);
  }else{lines.push(e[--j]);gap=true}
 }
 notes.push('中文用系统 OCR，代码和英文用本地识别。'+(gap?'两次检测行数不同，请核对重复或缺行。':'请核对中英文交界处。'));
 return lines.reverse().join('\n');
}
// Project a small source patch on the x/y axes. An exclamation point has two
// disconnected components (the dot below the stem). The numeral 1 has no gap.
function strokes(g,box,margin=0){
 if(!box)return null;
 const x=Math.max(0,box[2]-margin),y=Math.max(0,box[3]-1),w=Math.min(box[4]+margin,g.canvas.width)-x,h=Math.min(box[5]+1,g.canvas.height)-y;
 if(w<2||h<6||w*h>50000)return null;
 const d=g.getImageData(x,y,w,h).data,cols=Array(w).fill(0),rows=Array(h).fill(0);
 let low=255,high=0;
 for(let i=0;i<d.length;i+=4){low=Math.min(low,d[i]);high=Math.max(high,d[i])}
 if(high-low<35)return null;
 const cut=low+(high-low)*.53;
 for(let k=0;k<w*h;k++)if(d[4*k]<cut){cols[k%w]++;rows[k/w|0]++}
 function groups(a,threshold){
  const r=[];let start=-1;
  for(let i=0;i<=a.length;i++){
   if(a[i]>=threshold){if(start<0)start=i}
   else if(start>=0){r.push([start,i]);start=-1}
  }return r
 }
 const parts=groups(cols,Math.max(1,Math.round(h*.045))).map(([a,b])=>{
  const widths=[],centers=[];
  for(let i=0;i<h;i++){
   let u=w,v=-1;
   for(let j=a;j<b;j++)if(d[4*(i*w+j)]<cut){u=Math.min(u,j);v=j}
   if(v>=0){widths.push(v-u+1);centers.push(((u+v)/2-a)/(b-a))}
  }
  const n=widths.length,k=Math.max(1,Math.ceil(.21*n)),mid=widths.slice(k,-k).sort((a,b)=>a-b);
  const side=(top)=>Math.max(...(top?widths.slice(0,k):widths.slice(-k)));
  const ratio=Math.min(side(true),side(false))/(mid[mid.length>>1]||1);
  const sym=centers.slice(k,-k).reduce((a,b)=>a+b,0)/Math.max(1,n-2*k);
  return {start:x+a,end:x+b,height:n,width:b-a,ratio,sym};
 });
 return {h,w,parts,bands:groups(rows,1)}
}
function repair(data,canvas){
 const lines=(data.blocks||[]).flatMap(b=>b.paragraphs).flatMap(p=>p.lines);
 const src=data.text.trimEnd(),g=canvas.getContext('2d',{willReadFrequently:true});
 const count=(s,ch)=>s.split(ch).length-1;
 if(!lines.length||src.length>30000)return {text:src,notes:[],changes:[]};
 const edits=[],notes=[],rows=src.split('\n');
 const ctx=new Set((src.match(/\b[A-Za-z_]\w*\b/g)||[]));
 const subs=new Set(Array.from(src.matchAll(/\b([A-Za-z_]\w*)\s*\[[^\]\n]+\]/g),m=>m[1]));
 const suspect=rows.filter(s=>option(s)).length>=2;
 const numeric=rows.filter(s=>/^\s*[(（][A-H][)）]\s*[\d\s+*%()/-]+\s*$/.test(s)).length>=2;
 const body=/(?:__\s*(?:global|device|shared|host)\s*__|thread\w{3}\s*\.\s*[xyz]|\b(?:if|for|while)\s*\(|\b(?:int|float|bool|void|double)\s*\w+\b\s*[=(;])/i.test(src);
 const hasCode=body||/\b(?:cuda\w+|DataCopy|AscendC|aclrt\w+)\b/.test(src);
 const output=[];let cursor=0,level=0,block=false;
 for(let k=0;k<rows.length;k++){
  const line=rows[k],v=line.trim();
  if(!v){output.push(line);continue}
  let ix=lines.findIndex((l,i)=>i>=cursor&&i<cursor+5&&slim(l.text)===slim(line));
  if(ix<0){output.push(line);continue}
  const row=lines[ix],chars=row.words.flatMap(w=>w.symbols.map(c=>[c.text,c.confidence,c.bbox.x0,c.bbox.y0,c.bbox.x1,c.bbox.y1]));
  cursor=ix+1;
  const mapped=slim(line)===chars.map(t=>t[0]).join('');
  const at=pos=>mapped?chars[slim(line.slice(0,pos)).length]:null;
  const before=output.findLast(x=>x.trim())?.trim()||'';
  const next=rows.slice(k+1,k+4).find(x=>x.trim())?.trim()||'';
  // Skip isolated horizontal seams, not minus signs in expressions.
  if(/^[_—–]{2,}$/.test(v)&&row.bbox.x1-row.bbox.x0>13*(row.bbox.y1-row.bbox.y0)){
   edits.push({line:k+1,from:v,to:'去除横线'});continue;
  }
  const wasBlock=block; if(line.includes('*/'))block=false;
  if(line.lastIndexOf('/*')>line.lastIndexOf('*/'))block=true;
  if(block||wasBlock||/^#|^\/\/|^\/\*/.test(v)||/["']/.test(line)){output.push(line);continue}
  const p=line.indexOf('//'),raw=p<0?line:line.slice(0,p),comment=p<0?'':line.slice(p);
  let s=raw;
  const bullet=option(s),isCode=hasCode&&!bullet&&(level>0||codeHint(s)||/^[\s_]*(?:global|shared|device)\b/.test(s));
  const patch=(a,b)=>{if(a!==b&&edits.length<30)edits.push({line:k+1,from:a,to:b});return b};
  if(suspect){
   s=s.replace(/^(\s*[(（])([€¢])(?=[）)])/,(x,a,b)=>a+patch(b,'C'));
   s=s.replace(/^(\s*)¢(?=\.\s*[A-Za-z])/,(x,a)=>a+patch('¢','c'));
   if(numeric)s=s.replace(/^(\s*\([A-H]\)\s*)[Oo](\s*)$/,(x,a,b)=>a+patch(x.trim().slice(-1),'0')+b);
  }
  if(option(s)&&/^(?:\(?[A-Ha-h][.)])\s*(?:cuda|acl)\w+\s*[{(]/.test(s.trim())&&
     count(s,'{')>0&&!s.includes('}')&&count(s,')')-count(s,'(')-(/^[a-hA-H]\)/.test(s.trim())?1:0)===count(s,'{')){
   s=s.replace(/((?:cuda|acl)\w+|sizeof)\{(?=\s*(?:\(|(?:unsigned\s+)?(?:int|float|double|char|void)\s*\)))/g,
     (part,name)=>name+patch('{','('));
  }
  if(isCode && raw.length<900){
   // A separated '1=' between an identifier and its operand is invalid here.
   // Require evidence from the actual pixels. Leave index1= and 1== untouched.
   s=s.replace(/([\w)\]])(\s+)([1Il|])(?=\s*=(?!=))/g,(a,b,pad,ch,pos)=>{
    const ink=strokes(g,at(pos+1+pad.length));
    if(!ink||ink.w>.51*ink.h)return a;
    // A projector can blur the dot into the stem. In a condition, require a
    // second, independently identified '1' as a local width reference.
    if(ink.bands.length!==2){
     const sample=chars.find(u=>u[0]==='1'&&u[4]-u[2]>ink.w*1.8&&Math.abs(u[5]-u[3]-ink.h)<.25*ink.h);
     const separated=at(pos+pad.length+1)?.[2]-at(pos)?.[4]>.18*ink.h;
     if(sample&&separated&&ink.w<.30*ink.h&&/\b(?:if|while)\s*\(/.test(raw)&&!/\b(?:int|float|double|bool)\b/.test(raw))
       return b+pad+patch(ch,'!');
     return a;
    }
    const [top,dot]=ink.bands;
    return top[1]-top[0]>.43*ink.h && dot[0]>.57*ink.h && dot[1]-dot[0]<.35*ink.h ? b+pad+patch(ch,'!'):a;
   });
   // If a double opening parenthesis was collapsed by OCR, the box must
   // contain two full-height disjoint strokes, mirroring the closing pair.
   if(count(raw,')')===count(raw,'(')+1&&/\)\s*(?:&&|\|\|)/.test(raw)){
    s=s.replace(/^(\s*(?:if|while)\s*)\((?!\s*\()/,(m,a)=>{
     const ink=strokes(g,at(a.length));
     return ink?.parts.length===2&&ink.parts.every(v=>v.height>.78*ink.h&&v.width<.42*ink.h)?a+patch('(','(('):m;
    });
   }
   const missing=new Set();
   let depth=0;
   for(let i=0;i<raw.length;i++){
    if(raw[i]==='[')depth++;
    if(raw[i]===']'){if(depth)depth--;else missing.add(i)}
   }
   if(missing.size){
    s=s.replace(/\b([a-zA-Z_]\w*?)([lfI1|])([a-zA-Z_]\w{0,8}|\d{1,5})\]/g,(m,name,ch,index,pos)=>{
     if(!missing.has(pos+m.length-1)||(!ctx.has(index)&&!/^\d+$/.test(index)))return m;
     const box=at(pos+name.length),ink=strokes(g,box,2);
     if(!ink?.parts.some(z=>z.height>ink.h*.77&&z.ratio>1.2&&z.sym<.50&&z.width<.48*ink.h))return m;
     return patch(m,name+'['+index+']');
    });
   }
   if(count(s,'[')===count(s,']')+1&&/;\s*$/.test(raw)){
    const idx=raw.lastIndexOf(';'),p=at(idx),prior=at(idx-1);
    const start=raw.slice(0,idx).match(/\b([a-zA-Z_]\w*)\[([^\[\];]+)$/);
    if(start&&p&&prior){
     const h=Math.max(p[5]-p[3],prior[5]-prior[3]);
     const ink=strokes(g,['',0,prior[2],Math.min(prior[3],p[3]),p[4],Math.max(p[5],prior[5])],2);
     const tail=ink?.parts.slice(-2)[0];
     if(tail&&tail.height>.78*h&&tail.width<.49*h&&tail.ratio>1.25&&tail.sym>.46){
      const last=start[2].match(/[A-Za-z_]\w*$/)?.[0];
      const bogus=last&&/[lI|]$/.test(last)&&ctx.has(last.slice(0,-1))&&prior[2]>=tail.start-.25*h;
      if(bogus)s=s.replace(/[lI|];(\s*)$/,(_,space)=>patch(last.slice(-1),']')+';'+space);
      else if(tail.start>=prior[4]-h*.12&&subs.has(start[1]))s=s.replace(/;(\s*)$/,(_,space)=>patch(';','];')+space);
     }
    }
   }
   if(/^\s*\(\s*$/.test(raw)&&/^(?:if|while|for)\s*\(.*\)\s*(?:\/\/.*)?$/.test(before)&&/^(?:if|while|for|return)\b/.test(next)){
    const i=strokes(g,at(raw.indexOf('(')));if(i?.parts[0]?.height>i?.h*.78)s=patch('(','{');
   }
   if(level>0&&/^\s*\)\s*(?:[J|])?\s*$/.test(raw)&&/^else\b/.test(next)&&/^}/.test(before))s=patch(raw.trim(),'}');
   if(!/\b(?:using|class|typedef|struct)\s+Int\b/.test(src)){
    s=s.replace(/^\s*Int(?=\s+\w+\s*=\s*(?:thread|block|grid)\w+\s*\.)/,m=>m.replace('Int',patch('Int','int')));
   }
   s=s.replace(/\b(?:blockD[ijIl1]\s+m|blockD[j1I]m)(?=\s*\.[xyz]\b)/g,m=>patch(m,'blockDim'));
   s=s.replace(/\b(?:thread|block)\|dx(?=\s*\.[xyz]\b)/g,m=>patch(m,m.replace('|','I')));

   s=s.replace(/\b([A-Z]\w*)\s+([A-Z_]\w*)\b/g,(m,a,b)=>{
    for(const c of [a+b,a+'_'+b])if(ctx.has(c)&&c.includes('_')&&/^\w+(?:_\w+)+$/.test(c))return patch(m,c);
    return m;
   });
   s=s.replace(/(^|\s)(_+\s*(?:global|device|shared|host|constant)\s*_*)(?=\s+(?:void|int|float|double|bool|unsigned|half)\b)/g,(m,a,b)=>{
    const name='__'+b.replace(/[_\s]/g,'')+'__';return a+patch(b,name);
   });
  }
  if(!bullet){level=Math.min(32,Math.max(0,level+count(s,'{')-count(s,'}')))}
  output.push(s+comment);
 }
 if(edits.length)notes.push('代码与选项校对　'+[...new Set(edits.map(x=>x.from+' → '+x.to))].slice(0,10).join('，')+'。请对照原图确认。');
 return {text:output.join('\n'),notes,changes:edits};
}
// A mixed screenshot can have a Chinese caption, a monospaced code block,
// then choices. Split only when text and physical line counts agree.
function bands(img,n){
 if(n<4||n>90||img.width*img.height>5000000)return null;
 const w=img.width,h=img.height,p=img.getContext('2d',{willReadFrequently:true}).getImageData(0,0,w,h).data;
 let r=[],last=-100;
 const gap=Math.max(2,Math.min(6,Math.round(h/n*.115)));
 for(let y=0;y<h;y++){
  let k=0;
  for(let x=0;x<w;x++)if(p[(y*w+x)*4]<148)k++;
  if(k<2||k>w*.96)continue;
  if(y-last>gap)r.push([y,y+1]);else r.at(-1)[1]=y+1;
  last=y;
 }
 return r.length===n?r:null;
}
function strip(img,rows,a,b,scale=1){
 const top=Math.max(0,rows[a][0]-4),bottom=Math.min(img.height,rows[b-1][1]+4);
 const c=document.createElement('canvas');c.width=Math.round(img.width*scale);c.height=Math.round((bottom-top)*scale)+16;
 const g=c.getContext('2d',{alpha:false});g.fillStyle='white';g.fillRect(0,0,c.width,c.height);
 g.imageSmoothingQuality='high';g.drawImage(img,0,top,img.width,bottom-top,0,8,c.width,c.height-16);
 return c;
}
function assignments(cn,en){
 // Keep a contiguous set of parameter assignments from the Latin pass. Require
 // the same number in both readings and at least two named assignments.
 const re=/\b[A-Za-z_]\w*(?:\s*\.\s*[xyz])?\s*=\s*[-+]?[\dIlO]+(?:\.\d+)?/g;
 const a=[...cn.matchAll(re)],b=[...en.matchAll(re)];
 if(a.length<2||a.length!==b.length||b.some(m=>!/\d$/.test(m[0])))return cn;
 for(let k=a.length-1;k>=0;k--){
  const name=m=>m[0].split('=')[0].toLowerCase().replace(/\s/g,'').replace(/[il1|]/g,'i').replace(/0/g,'o');
  if(name(a[k])!==name(b[k]))continue;
  cn=cn.slice(0,a[k].index)+b[k][0]+cn.slice(a[k].index+a[k][0].length);
 }
 return cn;
}
async function zones(img,text,win,notes,valid){
 const e=text.split(/\n/).map(s=>s.trimEnd()).filter(s=>s.trim());
 const rows=bands(img,e.length);
 if(!rows||!window.cudaGlyph)return null;
 const start=e.findIndex(s=>/^\s*(?:_*\s*(?:global|device|aicore|host|shared)\b_*|(?:int|bool|float|double|uint\w*|void|size_t|cuda\w+|aclrt\w+)\s+\w+|(?:cuda|aclrt)\w+\s*\()/.test(s.replace(/_+/g,' ')));
 const end=e.findIndex((s,i)=>i>start&&/^\s*(?:[（(][Aa][)）]|[Aa][.、)])/.test(s));
 if(start<1||start>6||end<start+3||end>e.length-2)return null;
 const core=await window.cudaGlyph(strip(img,rows,start,end));
 if(!valid()||!core?.accept||core.confidence<.92||!/[;{}]/.test(core.text)||/[\u3400-\u9fff]/.test(core.text))return null;
 const body=core.text.split('\n').filter(x=>x.trim());
 if(body.length!==end-start||!body.every((s,j)=>s.replace(/\s/g,'').length<Math.max(7,slim(e[start+j]).length*1.7)))return null;
 const top=strip(img,rows,0,start,Math.min(2.25,2900/img.width));
 if(top.height>3000||top.height*top.width>5300000)return null;
 const png=await new Promise(ok=>top.toBlob(ok,'image/png'));
 if(!valid()||!png||png.size>6200000)return null;
 const resp=await fetch('/api/ocr/text',{method:'POST',body:png,headers:{'Content-Type':'image/png'},cache:'no-store'});
 if(!resp.ok)return null;
 const q=await resp.json();if(!q.ok||!valid())return null;
 const intro=q.text.split('\n').filter(s=>s.trim());
 if(intro.length!==start||!han(q.text))return null;
 const options=e.slice(end);
 const alt=win.split('\n').map(s=>s.trim()).filter(option);
 const optId=s=>s.match(/^\s*[(（]?([A-Ha-h])/)?.[1].toUpperCase();
 for(let i=0;i<options.length;i++){
  const match=alt.find(t=>optId(t)===optId(options[i])&&cnLine(t));
  if(match)options[i]=match;
 }
 const tail=await window.cudaGlyph(strip(img,rows,end,e.length));
 if(tail?.text&&valid()){
  const lines=tail.text.split('\n').filter(s=>s.trim());
  if(lines.length===options.length)for(let i=0;i<lines.length;i++){
   if(!cnLine(options[i])&&option(lines[i])&&optId(lines[i])===optId(options[i])&&
      !tail.uncertain?.some(t=>t.line===i+1)&&
      (tail.confidence>.84||tail.accept))options[i]=lines[i];
  }
 }
 notes.push('已按图中行位置分开识别题干、等宽代码和选项。请复核中文、参数值和选项编号。');
 if(core.uncertain?.length)notes.push('代码区存在形近字符，请结合原图核对。');
 return {text:[...intro.map((s,i)=>han(s)?assignments(s,e[i]):e[i]),...body,...options].join('\n'),original:'分区题干\n'+q.text+'\n\n等宽识别\n'+core.text};
}

window.ExamScan={repair,route,merge,zones};
})();
