"""An optional, local second reading for photographed Latin text and source code.

Use the same detector/recognizer as the print worker. No access to question
banks, solved papers, the answering model, or a compiler.
"""
import re
import time
import statistics

_CODE = re.compile(r'\b(?:void|int|double|float|for|return|unsigned|size_t|threadIdx|blockDim|blockIdx|gridDim|cuda[A-Z]\w+)\b|__\w+|[;{}\[\]]')
_TOKEN = re.compile(r'\d+(?:\.\d+)?|[+\-*/%=<>()[\]{};,&|!^~]')
_HAN = re.compile(r'[\u3400-\u9fff]')


def _brace(worker, patch):
    """Check an isolated narrow stroke using its own image, never brace balance."""
    cv,np=worker.cv,worker.np
    h,w=patch.shape
    if h<11 or w<4 or not .15<w/h<.68:
        return None
    threshold,m=cv.threshold(patch,0,1,cv.THRESH_OTSU+cv.THRESH_BINARY_INV)
    y,x=np.nonzero(m)
    if len(y)<8:
        return None
    # Both ends of a brace bend to the opposite side from its middle cusp.
    def center(a,b):
        col=x[(y>=a*h)&(y<b*h)]
        return float(col.mean()) if len(col) else w/2
    ends=(center(0,.16),center(.84,1))
    mid=center(.4,.60)
    sign=1 if sum(ends)>2*mid else -1
    if not all((end-mid)*sign>=.22*w for end in ends):
        return None
    glyph='{' if sign>0 else '}'
    pad=max(2,round(h*.27))
    view=cv.copyMakeBorder(patch,pad,pad,pad,pad,cv.BORDER_REPLICATE)
    # Pad with paper, not stretched ink from the edge of the bounding box.
    bg=float(np.percentile(patch,92))
    view[:pad]=view[-pad:]=view[:,:pad]=view[:,-pad:]=bg
    if sign<0:
        view=cv.flip(view,1)
    for factor in (1.36,1.):
        s,c=worker.infer(cv.resize(view,None,fx=factor,fy=1))
        if s=='{' and c>=.60:
            return glyph,min(c,.89)
    return None


def _gaps(worker, gray, rows, start):
    """The detector can omit a short line consisting of a single brace."""
    cv,np=worker.cv,worker.np
    if len(rows)<2 or not any(_CODE.search(r[0]) for r in rows):
        return []
    h,w=gray.shape
    height=statistics.median(r[4] for r in rows)
    if not 3<=height<=65:
        return []
    inset=max(0,int(min(r[2] for r in rows)-2*height))
    right=min(w,inset+int(.38*w))
    extra=[]
    spots=[(-height,height)]+[(r[3],r[4]) for r in rows]+[(h+height,height)]
    for (y,a),(z,b) in zip(spots,spots[1:]):
        if len(extra)>=12 or time.monotonic()-start>7:
            break
        if z-y<3.7*height or z-y>11*height:
            continue
        top=max(0,round(y+1.18*a));bottom=min(h,round(z-1.18*b))
        if bottom-top<height or right-inset<4:
            continue
        roi=gray[top:bottom,inset:right]
        size=max(3,round(height*1.3))
        ink=cv.morphologyEx(roi,cv.MORPH_BLACKHAT,cv.getStructuringElement(cv.MORPH_RECT,(size,size)))
        thresh,m=cv.threshold(ink,0,1,cv.THRESH_BINARY+cv.THRESH_OTSU)
        if thresh<6:
            continue
        n,_,stats,_=cv.connectedComponentsWithStats(m,8)
        if n>35:
            continue
        large=[v for v in stats[1:] if v[3]>.75*height and v[4]>=.65*height]
        if len(large)!=1:
            continue
        x,t,u,v,_=map(int,large[0])
        if v>2.7*height or .7*u>=v:
            continue
        ans=_brace(worker,roi[t:t+v,x:x+u])
        if ans:
            extra.append((*ans,x+inset,top+t+v/2,height,True))
    return extra


def _row(worker,gray,box,start):
    cv,np=worker.cv,worker.np
    x,y,w,h,angle=box
    roi=worker.line_pixels(gray,box)
    if roi is None:
        return None
    s,c=worker.infer(roi)
    readings=[(s,c)]
    # Contrast drift and a tight baseline can suppress punctuation. Sample
    # the same row again, with wider margins and one local lighting estimate.
    if (c<.925 or _CODE.search(s)) and time.monotonic()-start<7:
        wide=worker.line_pixels(gray,(x,y,w+1.45*h,h*1.12,angle))
        if wide is not None:
            f=wide.astype(np.float32)
            delta=f-cv.GaussianBlur(f,(0,0),max(2.,h*.75))
            high=np.clip(208+delta*151/max(6,-np.percentile(delta,6)),0,255).astype(np.uint8)
            readings.append(worker.infer(cv.resize(high,None,fx=1.17,fy=1)))
            if max(q for t,q in readings)<.84 and time.monotonic()-start<7:
                readings.append(worker.infer(cv.resize(roi,None,fx=1.25,fy=1)))
    longest=max(len(''.join(t.split())) for t,q in readings)
    def rank(pair):
        t,q=pair
        return q-.6*max(0,.90-len(''.join(t.split()))/max(1,longest))
    text,conf=max(readings,key=rank)
    disagreement=any(q>=.60 and _TOKEN.findall(t)!=_TOKEN.findall(text) for t,q in readings)
    if disagreement and s and c>=.77 and c>=conf-.035:
        text,conf=s,c
    # Do not output a confident-looking substitute for illegible glyphs.
    if not text or conf<.55 or len(_HAN.findall(text))>=3:
        return None
    left=x-w/2
    return text,conf,left,y-left*np.tan(np.deg2rad(angle)),h,disagreement


def read(worker,data):
    cv,np=worker.cv,worker.np
    start=time.monotonic()
    im=cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_COLOR)
    if im is None or im.shape[0]*im.shape[1]>4900000:
        return None
    doc,rect=worker.document(im)
    gray=cv.cvtColor(doc,cv.COLOR_BGR2GRAY)
    # A dim white sheet still has dark ink. Estimate polarity from the tails
    # around the median, not from absolute brightness or the dark surround.
    lo,mid,hi=np.percentile(gray,[2,50,98])
    if mid<95 and hi-mid>max(32,(mid-lo)*1.5):
        doc=255-doc
        gray=255-gray
    boxes=worker.locate(doc)
    if len(boxes)<2:
        boxes=worker.local_rows(gray)
    boxes=[box for box in boxes if box[2]>=max(9,box[3]*1.3)]
    if not 1<=len(boxes)<=55:
        return None
    rows=[];rejected=[]
    for box in boxes:
        if time.monotonic()-start>10:
            return None
        row=_row(worker,gray,box,start)
        if row:
            rows.append(row)
        else:
            x,y,w,_,angle=box
            rejected.append(y-(x-w/2)*np.tan(np.deg2rad(angle)))
    if not rows:
        return None
    rows.sort(key=lambda r:r[3])
    missing=len(boxes)-len(rows)
    rows+=_gaps(worker,gray,rows,start)
    rows.sort(key=lambda r:r[3])
    left=min(r[2] for r in rows)
    scale=statistics.median(r[4] for r in rows)
    # A blank margin or a paragraph break alone is not a missing code block.
    # Only suggest a boundary when *several* unreadable lines were detected.
    gaps=[]
    for i,(a,b) in enumerate(zip(rows,rows[1:]),1):
        if b[3]-a[3]<5*scale:
            continue
        hits=sum(a[3]+scale<y<b[3]-scale for y in rejected)
        if hits>=2:
            gaps.append(i)
    gap=gaps[0] if len(gaps)==1 else 0
    text=[];weak=[]
    for line,score,x,y,hh,uncertain in rows:
        if _CODE.search(line):
            line=' '*max(0,min(24,round((x-left)/max(4,scale))))+line
        text.append(line)
        if uncertain or score<.9:
            weak.append(len(text))
    content='\n'.join(text)
    if not 6<=len(content)<=12000 or len(re.findall('[a-zA-Z]',content))<4:
        return None
    return dict(ok=True,codePhoto=True,text=content,weak=weak,missing=missing,gapAfter=gap,
                rectified=bool(rect),confidence=round(statistics.mean(r[1] for r in rows),3))
