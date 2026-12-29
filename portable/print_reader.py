"""Optional CPU worker for printed exam questions. No model, prompt or course index access."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import sys

def load(directory):
    global np, cv, reader, symbols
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
        out.append([text,score,x,a,y,b])
    return out

if __name__=='__main__':
    load(Path(sys.argv[1]))
    while True:
        header=sys.stdin.buffer.readline(32)
        if not header:break
        length=int(header)
        if not 0<length<=6*1024*1024:break
        body=sys.stdin.buffer.read(length)
        try:
            result=recognise(body)
        except Exception:
            result=[]
        sys.stdout.buffer.write(json.dumps(result,ensure_ascii=True).encode('ascii')+b'\n')
        sys.stdout.buffer.flush()
