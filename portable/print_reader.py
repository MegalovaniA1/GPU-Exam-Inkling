"""Optional CPU worker for printed exam questions. No model, prompt or course index access."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import sys

def load(directory):
    global np, cv, reader, symbols, detector, options
    sys.path.insert(0, str(directory))
    import numpy as np
    import cv2 as cv
    import onnxruntime as ort
    cv.setNumThreads(1)
    ort.disable_telemetry_events()
    settings = ort.SessionOptions()
    settings.intra_op_num_threads = min(4, os.cpu_count() or 2)
    settings.inter_op_num_threads = 1
    settings.enable_cpu_mem_arena = False
    settings.enable_mem_pattern = False
    options=settings
    # The worker starts under -I -S, so only add the sibling directory
    # containing the verified component loader, never a downloaded package.
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import ocr_setup
    detector=directory/'det.onnx' if ocr_setup.detector_ready(directory) else None
    reader = ort.InferenceSession(str(directory / 'rec.onnx'), settings, providers=['CPUExecutionProvider'])
    symbols = [''] + reader.get_modelmeta().custom_metadata_map['character'].split('\n') + [' ']
    if len(symbols) != reader.get_outputs()[0].shape[-1]:
        raise ValueError('Unexpected recognition dictionary')

def rotate(a, angle, bg=255):
    h,w=a.shape
    mat=cv.getRotationMatrix2D((w/2,h/2),angle,1)
    return cv.warpAffine(a,mat,(w,h),borderValue=bg)

def binarize(gray):
    # One-column printed paper. Use the native path for large objects or noisy scenes.
    if gray.mean()<112:
        gray=255-gray
    threshold,_=cv.threshold(gray,0,255,cv.THRESH_OTSU)
    mask=cv.threshold(gray,min(190,threshold+14),1,cv.THRESH_BINARY_INV)[1]
    if not .0008<mask.mean()<.27:
        raise ValueError('Not a clear printed page')
    h,w=gray.shape
    sample=cv.resize(mask.astype(np.float32),(min(980,w),max(1,round(h*min(1,980/w)))),interpolation=cv.INTER_AREA)
    def score(deg):
        counts=(rotate(sample,deg,0) if deg else sample).sum(axis=1)
        return np.dot(counts,counts)
    coarse=max(range(-4,5),key=score)
    angle=max((coarse+i*.125 for i in range(-5,6)),key=score)
    if abs(angle)>.08 and score(angle)>score(0)*1.008:
        gray=rotate(gray,angle)
        mask=cv.threshold(gray,min(190,threshold+14),1,cv.THRESH_BINARY_INV)[1]
    return gray,mask

def find_lines(gray):
    gray,mask=binarize(gray)
    h,w=mask.shape
    counts=mask.sum(axis=1)
    ys=np.flatnonzero(counts>=max(2,round(w/1500)))
    spans=[]
    # Ignore thin, full-width dividers without discarding punctuation or braces.
    for group in np.split(ys, np.where(np.diff(ys)>max(3,min(6,h//390)))[0]+1):
        if len(group)<3:continue
        a,b=int(group[0]),int(group[-1]+1)
        if b-a<7 and counts[a:b].max()>w*.55:continue
        xs=np.flatnonzero(mask[a:b].any(axis=0))
        if len(xs)>2:spans.append((int(xs[0]),a,int(xs[-1]+1),b))
    if not 1<=len(spans)<=125:raise ValueError('Ambiguous text rows')
    median=float(np.median([b-a for x,a,y,b in spans]))
    if median<7 or median>h*.6:raise ValueError('Ambiguous text height')
    page=[]
    for i,(x,a,y,b) in enumerate(spans):
        if b-a>max(2.7*median,150):raise ValueError('Mixed figure')
        if b-a<median*.14 or y-x<2:continue
        pad=round(median*.15)
        top=max(0,a-pad,(spans[i-1][3]+a)//2 if i else 0)
        bot=min(h,b+pad,(spans[i+1][1]+b)//2 if i+1<len(spans) else h)
        page.append((x,a,y,b,gray[top:bot,max(0,x-pad):min(w,y+pad)]))
    if not page:raise ValueError('No printed rows')
    return page

def infer(crop):
    h,w=crop.shape
    rw=max(8,min(2048,round(w*48/h)))
    signal=cv.resize(crop,(rw,48)).astype(np.float32)/127.5-1.
    tensor=np.zeros((1,3,48,max(320,rw)),np.float32)
    tensor[0,:,:,:rw]=signal
    p=reader.run(None,{reader.get_inputs()[0].name:tensor})[0][0]
    tokens=p.argmax(axis=1)
    pos=np.flatnonzero((tokens!=0)&(tokens!=np.r_[-1,tokens[:-1]]))
    return ''.join(symbols[t] for t in tokens[pos]).strip(),round(float(p[pos,tokens[pos]].mean()),4) if len(pos) else 0.

def _scripts(crop,text):
    # Secondary annotations only. The original row is always kept intact.
    if not re.search(r'[A-Za-z0-9]\d',text) or len(text)>250:
        return []
    try:
        from raised_digits import script_hints
        return script_hints(crop,text,cv,np)
    except Exception:
        return []

def recognise(data):
    gray=cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_GRAYSCALE)
    if gray is None or gray.size>6200000:raise ValueError('Invalid image')
    lines=find_lines(gray)
    out=[]
    for x,a,y,b,crop in lines:
        text,score=infer(crop)
        if score<.91 or re.search(r'\b[O0][xX][\dA-FOo]{3,}',text):
            # Re-read uncertain lines with a different sampling grid. Do not
            # synthesize missing options or replace constants from a dictionary.
            alt,conf=infer(cv.resize(crop,None,fx=1.23,fy=1))
            if conf>score+.015 and len(alt)>=len(text)*.8 and alt:
                text,score=alt,conf
        out.append([text,score,x,a,y,b,_scripts(crop,text)])
    return out

# The ordinary digital-paper pass above is intentionally separate. Photos may
# have a dark surround, several text colours and different baselines per row.
def document(im):
    h,w=im.shape[:2]
    scale=min(1.,900/max(h,w))
    thumb=cv.resize(im,None,fx=scale,fy=scale,interpolation=cv.INTER_AREA)
    g=cv.cvtColor(thumb,cv.COLOR_BGR2GRAY)
    lo,hi=np.percentile(g,[4,96])
    if hi-lo<32:
        return im,False
    h0,w0=g.shape
    gray=cv.GaussianBlur(g,(7,7),0)
    for cutoff in (lo+.22*(hi-lo),lo+.44*(hi-lo)):
        mask=cv.threshold(gray,cutoff,255,cv.THRESH_BINARY)[1]
        size=max(3,round(min(h0,w0)*.012)|1)
        mask=cv.morphologyEx(mask,cv.MORPH_CLOSE,np.ones((size,size),np.uint8))
        boxes=cv.findContours(mask,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]
        if not boxes:
            continue
        c=max(boxes,key=cv.contourArea)
        if not .27< cv.contourArea(c)/g.size <.975:
            continue
        poly=cv.approxPolyDP(c,.017*cv.arcLength(c,True),True)
        if len(poly)!=4 or not cv.isContourConvex(poly):
            continue
        p=poly.reshape(4,2).astype(np.float32)/scale
        p=p[np.argsort(p[:,1])]
        tl,tr=sorted(p[:2],key=lambda a:a[0])
        bl,br=sorted(p[2:],key=lambda a:a[0])
        norm=np.linalg.norm
        sides=[norm(tr-tl),norm(br-bl),norm(bl-tl),norm(br-tr)]
        if min(sides)<45 or min(sides[:2])<.56*max(sides[:2]) or min(sides[2:])<.56*max(sides[2:]):
            continue
        u,v=round(max(sides[:2])),round(max(sides[2:]))
        if u*v>6200000 or u>3200 or v>3200:
            continue
        trans=cv.getPerspectiveTransform(np.float32([tl,tr,bl,br]),np.float32([[0,0],[u-1,0],[0,v-1],[u-1,v-1]]))
        return cv.warpPerspective(im,trans,(u,v),flags=cv.INTER_CUBIC),True
    return im,False


def locate(im):
    global detector
    if detector is None:
        return []
    if isinstance(detector, Path):
        import onnxruntime as ort
        detector=ort.InferenceSession(str(detector),sess_options=options,providers=['CPUExecutionProvider'])
    h,w=im.shape[:2]
    scale=min(2.0,960/max(h,w))
    u,v=[max(32,round(side*scale/32)*32) for side in (w,h)]
    a=cv.resize(im,(u,v),interpolation=cv.INTER_CUBIC if scale>1 else cv.INTER_AREA)
    a=cv.addWeighted(a,2.4,cv.GaussianBlur(a,(0,0),3.2),-1.4,0)
    tensor=(a.astype(np.float32)/127.5-1).transpose(2,0,1)[None]
    mask=detector.run(None,{detector.get_inputs()[0].name:tensor})[0][0,0]
    rows=[]
    for contour in cv.findContours((mask>.25).astype(np.uint8),cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
        if cv.contourArea(contour)<25:
            continue
        (x,y),(dx,dy),angle=cv.minAreaRect(contour)
        if dx<dy:
            dx,dy,angle=dy,dx,angle-90
        angle=(angle+90)%180-90
        if dy<2.5 or dx<7 or abs(angle)>28:
            continue
        # DB predicts a shrunken core. Expand before recognition, preserving
        # small option markers at the left and punctuation at the right.
        rows.append((x*w/u,y*h/v,dx*w/u,dy*h/v,angle))
    if not 1<=len(rows)<=145:
        return []
    # Merge fragments only if collinear and near each other. Do not reorder
    # separate choice columns by the height of the extracted text.
    groups=[]
    for x,y,dx,dy,angle in sorted(rows,key=lambda a:a[0]-a[2]/2):
        for i,(a,b,width,height,slope) in enumerate(groups):
            sl=slope if width>=dx else angle
            gap=x-a-(width+dx)/2
            if not (-dy<=gap<=4.5*max(dy,height) and
                    abs(y-b-(x-a)*np.tan(np.deg2rad(sl)))<.95*max(dy,height)):
                continue
            left=a-width/2
            right=max(a+width/2,x+dx/2)
            center=(left+right)/2
            top=(b+(center-a)*np.tan(np.deg2rad(sl))) if width>=dx else y+(center-x)*np.tan(np.deg2rad(sl))
            groups[i]=(center,top,right-left,max(height,dy),sl)
            break
        else:
            groups.append((x,y,dx,dy,angle))
    return sorted(groups,key=lambda a:a[1]-a[0]*np.tan(np.deg2rad(a[4])))


def local_rows(gray):
    # Offline fallback for computers that have only the older recognizer.
    h,w=gray.shape
    scale=min(3.,1200/max(w,h))
    a=cv.resize(gray,None,fx=scale,fy=scale,interpolation=cv.INTER_CUBIC)
    s=cv.GaussianBlur(a,(0,0),1.1)
    black=cv.morphologyEx(s,cv.MORPH_BLACKHAT,cv.getStructuringElement(cv.MORPH_ELLIPSE,(15,15)))
    mask=cv.threshold(black,0,1,cv.THRESH_BINARY+cv.THRESH_OTSU)[1]
    mask[:4]=mask[-4:]=0
    mask[:,:5]=mask[:,-5:]=0
    n,labels,stats,_=cv.connectedComponentsWithStats(mask,8)
    if n>18000:
        return []
    areas=stats[:,cv.CC_STAT_AREA]
    keep=(areas>=10)&(areas<mask.size*.025)&(stats[:,2]<mask.shape[1]*.88)
    keep[0]=False
    mask=keep[labels]
    counts=mask.sum(axis=1)
    ys=np.flatnonzero(counts>=max(5,mask.shape[1]*.009))
    rows=[]
    for band in np.split(ys,np.flatnonzero(np.diff(ys)>4)+1):
        if len(band)<6 or len(band)>min(160,mask.shape[0]*.42):
            continue
        a,b=int(band[0]),int(band[-1])+1
        xs=np.flatnonzero(mask[a:b].sum(axis=0)>2)
        if len(xs)<10:
            continue
        l,r=int(xs[0]),int(xs[-1])
        rows.append(((l+r)/2/scale,(a+b)/2/scale,(r-l)/scale,(b-a)/1.65/scale,0.))
    return rows


def line_pixels(gray,box):
    x,y,w,h,angle=box
    # Rectify each baseline on its own. Keep continuous greyscale strokes.
    width,height=round(w+2.5*h),round(2.32*h)
    if width<8 or height<6 or width>4000 or height>500:
        return None
    m=cv.getRotationMatrix2D((x,y),angle,1.)
    m[:,2]+=[width/2-x,height/2-y]
    return cv.warpAffine(gray,m,(width,height),flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)


def _restore_line(roi,h):
    """Try regularized deblurring only on a small uncertain photo row."""
    height,width=roi.shape
    if h<5 or h>38 or width<40 or roi.size>140000:
        return None
    # With very little light the whole-page polarity estimate can be wrong.
    # Estimate the paper brightness from the margins around this baseline.
    a=roi.astype(np.float32)
    margin=max(1,height//5)
    if a[margin:-margin].mean()>(a[:margin].mean()+a[-margin:].mean())/2:
        a=255-a
    dark=a.mean()<90
    # Wiener filter for a mild Gaussian defocus. DCT uses reflected edges.
    # Stronger regularization in poor light limits amplification of noise.
    sigma=min(2.5,max(.85,h*(.15 if dark else .18)))
    k=.055 if dark else .012
    u=2*cv.getOptimalDFTSize((width+1)//2)
    v=2*cv.getOptimalDFTSize((height+1)//2)
    a=cv.copyMakeBorder(a,0,v-height,0,u-width,cv.BORDER_REFLECT)
    fx=np.arange(u,dtype=np.float32)/u
    fy=np.arange(v,dtype=np.float32)/v
    kernel=np.exp((fx**2+fy[:,None]**2)*(-.5*(np.pi*sigma)**2))
    ink=cv.idct(cv.dct(a)*kernel/(kernel**2+k))[:height,:width]
    # Remove the local lighting gradient, without binarizing fine strokes.
    span=max(3,round(h))
    bg=cv.dilate(cv.GaussianBlur(ink,(3,3),.65),np.ones((2*span,span),np.uint8))
    detail=(bg-ink)/np.maximum(30,bg)
    contrast=float(np.percentile(detail,98))
    if contrast<.07:
        return None
    return np.clip(225-detail*(156/contrast),0,255).astype(np.uint8)


def _notation(text):
    # Keep decimal groups and signs. Compatibility normalization would
    # collapse superscript exponents into ordinary digits.
    return re.findall(r'\d+(?:[.．]\d+)?|[⁰¹²³⁴⁵⁶⁷⁸⁹₀-₉⁺⁻ᵀ√×÷≤≥≠≈+\-−*/%^=<>~!&|()[\]{}]',text)


def read_photo(data):
    import time
    started=time.monotonic()
    im=cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_COLOR)
    if im is None or im.shape[0]*im.shape[1]>6200000:
        return []
    im,rectified=document(im)
    gray=cv.cvtColor(im,cv.COLOR_BGR2GRAY)
    if np.median(gray)<90 and np.percentile(gray,95)<185:
        gray=255-gray
        im=255-im
    try:
        boxes=locate(im)
    except Exception:
        boxes=[]
    detected=bool(boxes)
    if len(boxes)<2:
        boxes=local_rows(gray)
        detected=False
    if not 2<=len(boxes)<=55:
        return []
    # Very faint option letters can fall outside the detected word group.
    # When most rows share a margin, re-read a wider crop including the
    # actual pixels there. Never infer a letter from the neighbouring rows.
    margin=float(np.median([x-w/2 for x,y,w,h,t in boxes]))
    aligned=sum(abs(x-w/2-margin)<1.5*h for x,y,w,h,t in boxes)>=.65*len(boxes)
    # Bound CPU time. A partial page is never returned as a complete scan.
    primary=[]
    for box in boxes:
        if time.monotonic()-started>13:
            return []
        roi=line_pixels(gray,box)
        if roi is None:
            continue
        text,conf=infer(roi)
        primary.append((box,roi,text,conf))
    # Preserve dedicated English/code handling. The extra pass is for Chinese
    # photographs, not a replacement for the existing code recognizer.
    if sum(len(re.findall(r'[\u3400-\u9fff]',t)) for _,_,t,_ in primary)<4:
        return []
    result=[]
    for box,roi,text,conf in primary:
        x,y,w,h,angle=box
        choices=[(text,conf)]
        marker=r'^[（(【\[]?[A-HＡ-Ｈ][)）.、\]】]'
        if conf<.953 and time.monotonic()-started<11:
            smooth=cv.GaussianBlur(roi,(0,0),max(.7,h*.19))
            sharp=cv.addWeighted(roi,2.4,smooth,-1.4,0)
            choices.append(infer(sharp))
            if conf<.91 or np.mean(roi)<118:
                bg=cv.dilate(smooth,np.ones((max(3,int(h)),max(3,int(1.6*h))),np.uint8))
                light=cv.divide(roi,bg,scale=230)
                choices.append(infer(cv.resize(light,None,fx=1.13,fy=1)))
        gap=x-w/2-margin
        extra=gap if aligned and 1.1*h<gap<5*h else 0
        if (extra or conf<.91 or (aligned and not re.match(marker,text) and
                (roi.mean()<140 or text.startswith('(')))) and time.monotonic()-started<10:
            for channel,scale in [(gray,.9),(gray,1.15),(im[:,:,1],1.2)]:
                wide=line_pixels(channel,(x-.5*extra,y,w+extra+.4*h,h*scale,angle))
                if wide is not None:
                    if scale==1.2:
                        wide=cv.addWeighted(wide,2.4,cv.GaussianBlur(wide,(0,0),max(.7,h*.22)),-1.4,0)
                    choices.append(infer(wide))
        limit=max(len(t.replace(' ','')) for t,_ in choices)
        def rank(item):
            line,score=item
            opt=re.match(marker,line)
            penalty=max(0,.85-len(line.replace(' ',''))/max(1,limit))
            return score+.075*bool(opt)-penalty*.34
        text,conf=max(choices,key=rank)
        # A second view of the same row may reveal softened strokes. Do not
        # silently change numbers, operators or an existing option marker.
        if conf<.94 and time.monotonic()-started<10:
            try:
                restored=_restore_line(roi,h)
            except cv.error:
                restored=None
            if restored is not None:
                s,c=infer(restored)
                changed=s.replace(' ','')!=text.replace(' ','')
                if changed and c>=conf-.04:
                    old_option=re.match(marker,text)
                    reliable=c>=conf+.04 and c>.68 and .85*limit<=len(s.replace(' ',''))<=limit*1.25
                    if (reliable and _notation(s)==_notation(text)
                            and (not old_option or s.startswith(old_option[0]))):
                        text,conf=s,c
                    conf=min(conf,.91)
        if len({v.replace(' ','') for v,c in choices if c>=conf-.04})>1:
            conf=min(conf,.91)
        hints=_scripts(roi,text)
        result.append([text,conf,round(x-w/2),round(y-h),round(x+w/2),round(y+h),hints])
    return dict(rows=result,rectified=rectified,detected=detected)


if __name__=='__main__':
    load(Path(sys.argv[1]))
    while True:
        header=sys.stdin.buffer.readline(32)
        if not header:break
        photo=header.startswith(b'P')
        code_photo=header.startswith(b'C')
        length=int(header[1:] if photo or code_photo else header)
        if not 0<length<=6*1024*1024:break
        body=sys.stdin.buffer.read(length)
        try:
            if code_photo:
                from code_photo import read
                result=read(sys.modules[__name__],body)
            else:
                result=read_photo(body) if photo else recognise(body)
        except Exception:
            result=[]
        sys.stdout.buffer.write(json.dumps(result,ensure_ascii=True).encode('ascii')+b'\n')
        sys.stdout.buffer.flush()
