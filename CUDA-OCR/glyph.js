// Character-cell OCR for screenshots of monospaced source. The browser draws
// local font samples into an offscreen canvas; no model, file or network I/O.
(() => {
'use strict';
const fonts=['Consolas','Cascadia Mono','Cascadia Code','Courier New','Lucida Console',
             'JetBrains Mono','Fira Code','Source Code Pro','DejaVu Sans Mono','Menlo','SimSun','monospace'];
const TAU=Math.PI*2, fail=()=>({text:'',accept:false,confidence:0,font:'',warnings:[],uncertain:[]});
const clamp=(x,lo,hi)=>Math.max(lo,Math.min(hi,x));
function pixels(c){
 const w=c.width,h=c.height, ctx=c.getContext('2d',{willReadFrequently:true});
 const data=ctx.getImageData(0,0,w,h).data, hist=new Uint32Array(256),a=new Uint8Array(w*h);
 for(let i=0;i<a.length;i++)hist[a[i]=data[i*4]]++;
 const quant=q=>{let n=q*w*h;for(let k=0;k<256;k++)if((n-=hist[k])<=0)return k;return 255};
 const hi=quant(.79),lo=quant(.008);
 if(hi-lo<22)return null;
 const gain=255/(hi-lo),lim=Math.max(6,(hi-lo)*.08);
 for(let i=0;i<a.length;i++){let t=hi-a[i];a[i]=t<lim?0:Math.min(255,t*gain)}
 return {a,w,h};
}
// The spacing of inter-character gaps leaves a strong frequency in vertical
// projections. Search the spectrum with at least eight samples per peak.
function grid(im){
 const {a,w,h}=im,row=new Float32Array(h),col=new Float32Array(w);
 let x0=w,x1=0;
 for(let y=0,k=0;y<h;y++) for(let x=0;x<w;x++,k++){
  const v=a[k]; if(!v)continue;
  row[y]+=v;col[x]+=Math.min(255,v*2.8);
  if(v>85){if(x<x0)x0=x;if(x>x1)x1=x}
 }
 let left=0;while(left<h&&row[left]<90)left++;
 let right=h-1;while(right>left&&row[right]<90)right--;
 const length=x1-x0+1;
 if(length<40||right-left<5)return null;
 let weight=0;
 for(let x=x0;x<=x1;x++)weight+=col[x];
 function probe(f){
  const ac=Math.cos(TAU*f),as=Math.sin(TAU*f);
  let x=1,y=0,re=0,im=0;
  for(let j=x0;j<=x1;j++){
   re+=x*col[j];im+=y*col[j];const t=ac*x-as*y;y=x*as+y*ac;x=t;
  }
  let strength=Math.hypot(re,im)/weight;
  return {d:1/f,f,strength,edge:x0+.5+(Math.atan2(im,re)/TAU-.5)/f};
 }
 let best=null;
 const from=1/Math.min(54,length/6.8),step=1/(8*length);
 for(let f=from;f<=1/5.6;f+=step){
  const v=probe(f);if(!best||v.strength>best.strength)best=v;
 }
 if(!best)return null;
 const freq=best.f;
 for(let k=-8;k<=8;k++){let v=probe(freq+k*step/8);if(v.strength>best.strength)best=v}
 return {...best,row,col,x0,x1,left,right};
}
function cellRows(g){
 const {d,row,left,right}=g;
 const spans=[];let start=left,last=left;
 for(let y=left+1;y<=right;y++){
  if(row[y]<90)continue;
  if(y-last>Math.max(2,d*.45)){spans.push([start,last+1]);start=y}
  last=y;
 }
 spans.push([start,last+1]);
 // Very small isolated runs can be underscores or the dots on i and j.
 for(let i=0;i<spans.length;i++){
  const [l,r]=spans[i];
  if(r-l>d*.38)continue;
  let above=i?l-spans[i-1][1]:Infinity,below=spans[i+1]?spans[i+1][0]-r:Infinity;
  if(Math.min(above,below)>d*.85)continue;
  if(above<=below)spans[i-1][1]=r;
  else spans[i+1][0]=l;
  spans.splice(i--,1);
 }
 if(!spans.length||spans.length>120||spans.some(([l,r])=>r-l>d*2.75))return null;
 return spans;
}
const TW=12,TH=22,N=TW*TH;
function feature(im,l,t,r,b,d){
 const {a,w,h}=im;
 l=Math.max(l,0);r=Math.min(r,w);
 let x0=r,x1=l,y0=b,y1=t,peak=0;
 for(let y=t;y<b;y++)for(let x=l;x<r;x++)peak=Math.max(peak,a[y*w+x]);
 if(peak<54)return null;
 const threshold=Math.max(38,peak*.24);
 for(let y=t;y<b;y++)for(let x=l;x<r;x++){
  let v=a[y*w+x];if(v<threshold)continue;
  if(x<x0)x0=x;if(x>x1)x1=x;
  if(y<y0)y0=y;if(y>y1)y1=y;
 }
 const mx=(x0+x1)/2,my=(y0+y1)/2;
 const k=TW/d,v=new Float32Array(N);
 let mass=0;
 for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){
  const ink=a[y*w+x]/255;if(ink<.04)continue;
  const fx=clamp((x-mx)*k+(TW-1)/2,0,TW-1.001),
        fy=clamp((y-my)*k+(TH-1)/2,0,TH-1.001);
  let ix=fx|0,iy=fy|0,dx=fx-ix,dy=fy-iy,p=iy*TW+ix;
  v[p]+=ink*(1-dx)*(1-dy);v[p+1]+=ink*dx*(1-dy);
  v[p+TW]+=ink*(1-dx)*dy;v[p+TW+1]+=ink*dx*dy;
  mass+=ink;
 }
 if(mass<.024*d*d)return null;
 let norm=0;
 const z=new Float32Array(N);
 for(let j=0;j<N;j++){
  const t=v[j]*4+(j%TW?v[j-1]:0)+((j+1)%TW?v[j+1]:0)+(v[j-TW]||0)+(v[j+TW]||0);
  z[j]=t;norm+=t*t;
 }
 norm=Math.sqrt(norm);
 for(let j=0;j<N;j++)z[j]/=norm;
 return {l,t,r,b,z,x:(mx-(l+r-1)/2)/d,y:my/d,w:(x1-x0+1)/d,h:(y1-y0+1)/d};
}
function bank(d){
 const c=document.createElement('canvas'),ctx=c.getContext('2d',{willReadFrequently:true});
 const list=[];
 for(let name of fonts){
  const family=name==='monospace'?name:JSON.stringify(name)+',Arial';
  ctx.font='64px '+family;
  const advance=ctx.measureText('0').width;
  if(Math.abs(ctx.measureText('W').width-ctx.measureText('i').width)>.2)continue;
  let size=d*64/advance;if(Math.abs(size-Math.round(size))<.18)size=Math.round(size);
  const sizes=(name==='SimSun'||name==='monospace')?[size, size-1]:[size];
  for(const size of sizes)for(const bold of [false,true]){
   const step=Math.ceil(d*1.5)+2,pad=Math.ceil(d*1.8),base=Math.round(d*1.65);
   c.width=step*95;c.height=pad*2;ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height);
   ctx.fillStyle='black';ctx.font=(bold?'bold ':'')+size+'px '+family;ctx.textBaseline='alphabetic';
   for(let j=0;j<94;j++)ctx.fillText(String.fromCharCode(j+33),step*j+2,base);
   const im=pixels(c);if(!im)continue;
   let chars=[];
   for(let j=0;j<94;j++){
    const l=step*j+2, item=feature(im,l,0,l+Math.round(d),im.h,d);
    if(item){item.y-=base/d;item.ch=String.fromCharCode(j+33);chars.push(item)}
   }
   if(chars.length>=86)list.push({name:name+(bold?' Bold':''),chars,size,family,bold,advance:ctx.measureText("0").width});
  }
 }
 return list;
}
function match(item,chars,baseline){
 const z=item.z;
 let top=-10,runner=-10,pick=null,other=null;
 for(let i=0;i<chars.length;i++){
  const ch=chars[i],v=ch.z,dy=baseline===undefined?0:ch.y+baseline-item.y;
  if(Math.abs(dy)>.5||Math.abs(item.h-ch.h)>.55)continue;
  let score=0;
  for(let j=0;j<N;j++)score+=v[j]*z[j];
  score-=.2*Math.abs(item.w-ch.w)+.2*Math.abs(item.h-ch.h)+.08*Math.abs(item.x-ch.x)+.6*Math.abs(dy);
  if(score>top){runner=top;other=pick;top=score;pick=ch}
  else if(score>runner){runner=score;other=ch}
 }
 return {top,pick,margin:top-runner,other};
}
// Pixel refinement at four horizontal subpixel origins. A separate pair
// bank handles programming fonts that render operators as ligatures.
function rawBank(d,font,pairs=false,s=1){
 const reps=pairs?['!=','==','<=','>=','||','&&','>>','<<','--','++','->','+=','-=','*=', '/=','::','=>','&=','|=','^=']:
   Array.from({length:94},(_,i)=>String.fromCharCode(i+33));
 const cols=pairs?2:1;
 const c=document.createElement('canvas'),g=c.getContext('2d',{willReadFrequently:true});
 const step=Math.ceil(d*(cols+.8))+4,base=Math.ceil(d*1.7),h=base+Math.ceil(d*.7);
 c.width=step*reps.length*s;c.height=h*4*s;
 g.scale(s,s);
 g.fillStyle='white';g.fillRect(0,0,c.width,c.height);g.fillStyle='black';
 g.font=(font.bold?'bold ':'')+font.size+'px '+(pairs&&font.name.startsWith('Cascadia')?'"Cascadia Code", monospace':font.family);
 if(pairs)g.textRendering='optimizeLegibility';
 for(let i=0;i<4;i++)for(let j=0;j<reps.length;j++)g.fillText(reps[j],j*step+2+i/4,i*h+base);
 let image=c;
 if(s>1){
  image=document.createElement('canvas');
  image.width=c.width/s;image.height=c.height/s;
  const smooth=image.getContext('2d',{willReadFrequently:true});
  smooth.imageSmoothingQuality='high';
  smooth.drawImage(c,0,0,image.width,image.height);
 }
 const {a,w}=pixels(image);
 const chars=[];
 for(let i=0;i<4;i++)for(let j=0;j<reps.length;j++){
   let xx=[],yy=[],dark=[],top=Infinity,bottom=-Infinity,norm=0;
   for(let y=0;y<h;y++)for(let x=-1;x<cols*d+2;x++){
     let value=a[(i*h+y)*w+j*step+2+x];if(value<18)continue;
     xx.push(x);yy.push(y-base);dark.push(value);norm+=value*value;
     top=Math.min(top,y-base);bottom=Math.max(bottom,y-base);
   }
   if(norm)chars.push({ch:reps[j],xx:Int16Array.from(xx),yy:Int16Array.from(yy),
     dark:Uint8Array.from(dark),top,bottom,norm,offset:i/4});
 }
 return chars;
}
function rawMatch(item,bank,im,grid,base){
 const {l,t,b,r}=item,{w,a}=im,{d,edge}=grid;
 const pos=edge+item.j*d;
 let best=-1,pick=null,runner=-1,other;

 const weights=new Float32Array(r-l);
 for(let i=0;i<weights.length;i++)weights[i]=Math.min(i+.35,weights.length-i-.65,1);
 let real=0,y0=Infinity,y1=-Infinity;
 for(let y=t;y<b;y++)for(let x=l;x<r;x++){
  let v=a[y*w+x]*weights[x-l];real+=v*v;
  if(v>95){y0=Math.min(y0,y-base);y1=Math.max(y1,y-base)}
 }
 if(!real)return null;
 for(let k=0;k<bank.length;k++){
  const g=bank[k],{xx,yy,dark}=g;
  if(Math.abs(g.top-y0)>Math.max(4,d*.45)||Math.abs(g.bottom-y1)>Math.max(4,d*.45))continue;
  const anchor=Math.round(pos-g.offset);
  let score=-1;
  for(let i=anchor-1;i<=anchor+1;i++){
   const shift=Math.abs(i+g.offset-pos);
   if(shift>1.26)continue;
   let dot=0,norm=0;
   for(let p=0;p<dark.length;p++){
    let x=i+xx[p],y=base+yy[p];
    if(x<l||x>=r)continue;
    let v=dark[p],f=weights[x-l];
    norm+=v*v*f*f;
    if(y>=t&&y<b)dot+=v*a[y*w+x]*f*f;
   }
   if(!norm)continue;
   let v=dot/Math.sqrt(real*norm)-shift*.025;
   if(v>score)score=v;
  }
  if(score>best){
   if(g.ch!==pick?.ch){runner=best;other=pick}
   best=score;pick=g;
  }else if(score>runner&&g.ch!==pick?.ch){runner=score;other=g}
 }
 return {top:best,pick,margin:best-runner,other};
}
async function decode(im,g,spans){
 const {d,edge,x0,x1}=g,from=Math.floor((x0-edge)/d)-1,to=Math.ceil((x1-edge)/d)+1;
 if((to-from)*spans.length>18000)return fail();
 let lines=[],sample=[];
 for(const [t,b] of spans){
  const letters=[];
  for(let j=from;j<=to;j++){
   const item=feature(im,Math.round(edge+d*j),t,Math.round(edge+d*(j+1)),b,d);
   if(item){item.j=j;letters.push(item);sample.push(item)}
  }
  if(letters.length)lines.push(letters);
 }
 if(sample.length<5||sample.length>5000)return fail();
 const fonts=bank(d);
 let best,highest=-Infinity;
 for(const font of fonts){
  let s=0;
  for(let i=0;i<sample.length;i+=Math.max(1,Math.ceil(sample.length/30))){
   s+=match(sample[i],font.chars).top;
  }
  if(s>highest){highest=s;best=font}
 }
 if(!best)return fail();
 const first=Math.min(...lines.map(l=>l[0].j));
 const precision=rawBank(d,best);
 const blur=(d<18&&!/SimSun|monospace/.test(best.name))?rawBank(d,{...best,bold:false},false,2):null;
 const ligatures=/Cascadia|Fira Code|JetBrains/.test(best.name)?rawBank(d,best,true):null;
 let out=[],quality=0,bad=0,uncertain=[],warnings=[];
 const start=performance.now();
 let next=start+100;
 const starts=lines.map(row=>row[0].t);
 const gaps=starts.slice(1).map((y,i)=>y-starts[i]).sort((a,b)=>a-b);
 const pitch=gaps.length>1?gaps[Math.floor((gaps.length-1)/2)]:d*2.6;
 let last=null;
 for(const letters of lines){
  const now=performance.now();
  if(now-start>4500)return fail();
  if(now>next){await new Promise(ok=>setTimeout(ok,0));next=now+100}
  const y=letters[0].t;
  if(last!==null&&pitch>=d*1.45&&y-last>1.78*pitch){
    const count=clamp(Math.round((y-last)/pitch)-1,1,5);
    for(let i=0;i<count;i++)out.push('');
  }
  last=y;
  const ys=[];
  for(const item of letters){
   const m=match(item,best.chars);
   if(m.pick&&item.h>.57)ys.push(item.y-m.pick.y);
  }
  ys.sort((a,b)=>a-b);
  const baseline=ys.length?ys[ys.length>>1]:undefined;
  let line='',j=first;
  for(let pos=0;pos<letters.length;pos++){
   const item=letters[pos];
   let m=match(item,best.chars,baseline);
   if(baseline!==undefined){
    const precise=rawMatch(item,precision,im,g,Math.round(baseline*d));
    if(precise&&precise.top>.60&&precise.top+.08>m.top)m=precise;
    if(blur&&m.top<.94){
      const alt=rawMatch(item,blur,im,g,Math.round(baseline*d));
      if(alt&&alt.top>m.top+.012)m=alt;
    }
   }
   if(ligatures&&letters[pos+1]?.j===item.j+1&&baseline!==undefined&&
      (m.top<.90||/[!<=>\-+|&*^/:]/.test(m.pick?.ch))){
     const trial=rawMatch({...item,r:letters[pos+1].r},ligatures,im,g,Math.round(baseline*d));
     if(trial&&trial.top>.93&&trial.top>m.top+.025){
      m=trial;pos++;quality+=m.top;
     }
   }
   const ch=m.pick?.ch||'?';
   line+=' '.repeat(item.j-j)+ch;j=item.j+ch.length;
   quality+=Math.max(0,m.top);
   if(m.top<.7)bad++;
   if(m.top<.77||m.margin<.015){
    uncertain.push({line:out.length+1,column:item.j-first+1,ch,alt:m.other?.ch||''});
   }
  }
  out.push(line);
 }
 const confidence=quality/sample.length;
 if(uncertain.some(u=>u.ch==='1'&&u.alt==='l'||u.ch==='l'&&u.alt==='1'))
   warnings.push('部分数字 1 与小写 l 字形难分，请核对原图。');
 if(uncertain.length){
   const ids=[...new Set(uncertain.map(p=>p.line))];
   warnings.push('第 '+ids.slice(0,8).join('、')+(ids.length>8?' 等':'')+' 行有难以区分的字符，请核对。');
 }
 if(confidence<.94)warnings.push('字形匹配度较低，建议放大原代码后重新截图。');
 return {text:out.join('\n'),confidence,font:best.name,warnings,uncertain,
         accept:confidence>.825&&bad/sample.length<.12};
}
window.cudaGlyph=async function(canvas){
 if(Math.max(canvas.width,canvas.height)>4608||canvas.width*canvas.height>10000000||canvas.width<40||canvas.height<6)return fail();
 const im=pixels(canvas);if(!im)return fail();
 const g=grid(im);if(!g)return fail();
 const spans=cellRows(g);if(!spans)return fail();
 return decode(im,g,spans);
};
})();
