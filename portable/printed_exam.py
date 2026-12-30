"""Optional printed-choice pass. Retain the system OCR path for other inputs."""
from __future__ import annotations
import atexit
import json
import os
from pathlib import Path
import re
import statistics
import struct
import subprocess
import sys
import threading

HERE = Path(__file__).resolve().parent
LIMIT = 6 * 1024 * 1024
OPTION = re.compile(r'^([A-HＡ-Ｈ])(?:[.．](?![a-zA-Z_]\w*(?:\s*[=;(+*/%-]|\s*$))|[:：](?![:：])|[、)）])\s*')
WRAPPED = re.compile(r'^[（(【\[]\s*([A-HＡ-Ｈ])\s*[）)】\]](?!\s*[.;=+\-*/<>[(])\s*')
TAG = re.compile(r'(?:单项?选|多项?选|不定项)(?:择)?题?')
FOOT = re.compile(r'(?:第\s*\d+\s*页(?:\s*[/，,]\s*共\s*\d+\s*页)?|(?:[A-Za-z]{1,10}\s*(?:[/·•-]\s*[A-Za-z]{1,6})?\s*[·•-]\s*)?\d+\s*/\s*\d+)')
CODE = re.compile(r'^(?:[{}#]|//|(?:int|unsigned|double|float|dim3|auto|char|long|if|for|else|return|while|const|bool|void|__\w+)\b)|(?:[;；{}]\s*(?://.*)?$|<<<|>>>)')
NUMBERED = re.compile(r'^\s*(?:第\s*)?(?:[A-Za-z]{1,3})?\s*\d{1,4}\s*(?:[.．、:：)）·]|题|[【（(]|(?:单|多)选|不定项)')

def eligible(rows):
    if not rows or len(rows)>125:
        return False
    texts=[s for s,*_ in rows if s]
    if len(texts)<2 or len(texts)<.85*len(rows):
        return False
    if statistics.mean(row[1] for row in rows)<.84:
        return False
    opts={m[1] for s in texts if (m:=OPTION.match(s))}
    tagged=any(TAG.search(s[:18]) for s in texts)
    return tagged or len(opts)>=2 or (len(opts)>0 and any(NUMBERED.match(s) for s in texts))

def _suggestions(rows):
    hints=[]
    for number,row in enumerate(rows,1):
        if len(row)<7 or CODE.search(row[0]):
            continue
        for original,proposal in row[6][:3]:
            if original and original!=proposal and row[0].count(original)==1:
                hints.append([number,original,proposal])
    return hints[:8]

def format_rows(rows, page):
    """Preserve line order and glyphs, including deliberately invalid choices."""
    if not eligible(rows):
        return None
    rows=list(rows)
    height=statistics.median(row[5]-row[3] for row in rows)
    if page and len(rows)>2 and FOOT.fullmatch(rows[-1][0]) and rows[-1][3]-rows[-2][5]>height*1.8:
        rows.pop()
    lefts=[x for s,_,x,*_ in rows if CODE.search(s) and not OPTION.match(s)]
    left=min(lefts) if lefts else 0
    text=[]
    weak=[]
    for row in rows:
        line,confidence,x,top,end,bottom=row[:6]
        if not line:
            continue
        option=OPTION.match(line)
        if option:
            line=line[:option.end()].rstrip()+' '+line[option.end():]
        elif CODE.search(line):
            indent=round((x-left)/max(6,height*.58))
            line=' '*min(32,max(0,indent))+line
        if confidence<.85:
            weak.append(len(text)+1)
        text.append(line)
    if not text or sum(map(len,text))>45000:
        return None
    return dict(ok=True,text='\n'.join(text),weak=sorted(set(weak)),lang='印刷题 · CPU',
                scripts=[] if page else _suggestions([r for r in rows if r[0]]))

def format_photo(result, *, mixed=False):
    """Offer uncertain lines for review without inventing missing text or option labels."""
    if not isinstance(result,dict):
        return None
    lines=result.get('rows',[])
    if not 2<=len(lines)<=55:
        return None
    rows=[r for r in lines if r[0] and r[1]>=.38]
    if len(rows)<2 or len(rows)<len(lines)*.65:
        return None
    text='\n'.join(r[0] for r in rows)
    if not 8<=len(text)<=12000 or len(re.findall(r'[\u3400-\u9fff]',text))<4:
        return None
    # Keep the automatic choice gate intact. A manual comparison can retain
    # Chinese and code from the same line detector, in their original order.
    if not mixed and any(CODE.search(r[0]) or re.search(r'\b(?:threadIdx|blockIdx|__global__|__shared__)\b',r[0]) for r in rows):
        return None
    confidence=statistics.mean(r[1] for r in rows)
    if confidence<.68:
        return None
    if mixed:
        # Option punctuation is ambiguous in code (A.x, (a), [i]).
        # Never apply the choice formatter or fill in missing punctuation.
        hints=[]
        if re.search(r'__\w+__|threadIdx|blockIdx|blockDim',text):
            for i,(line,*_) in enumerate(rows,1):
                qualifier=re.match(r'\s*(__global__|__device__|__host__|__shared__|__constant__)(void|int|float|double|unsigned|char|bool)\b',line)
                if qualifier:
                    hints.append([i,qualifier[0].strip(),' '.join(qualifier.groups())])
                assignment=re.fullmatch(r'\s*(?:\w+[ \t]+)?[A-Za-z_]\w*\s*=\s*[-+]?\d+(?:\.\d+)?([:：])\s*',line)
                if assignment:
                    hints.append([i,assignment[1],';'])
        return dict(ok=True, mixedPhoto=True, text=text,
                    weak=[i+1 for i,r in enumerate(rows) if r[1]<.92],
                    corrections=hints[:4],
                    partial=len(rows)!=len(lines), confidence=round(confidence,3))
    parts=[]
    for line,*_ in rows:
        m=OPTION.match(line) or WRAPPED.match(line)
        parts.append(line[:m.end()].rstrip()+' '+line[m.end():] if m else line)
    weak=[i+1 for i,r in enumerate(rows) if r[1]<.92]
    return dict(ok=True,photo=True,text='\n'.join(parts),weak=weak,scripts=_suggestions(rows),
                confidence=round(confidence,3),partial=len(rows)!=len(lines),
                detected=bool(result.get('detected')),rectified=bool(result.get('rectified')),
                lang='拍照文字 · CPU')


class Reader:
    def __init__(self, directory):
        self.directory=directory
        self.lock=threading.Lock()
        self.child=None
        self.timer=None
        self.generation=0
        atexit.register(self.close)

    def close(self, generation=None):
        with self.lock:
            if generation is None or self.generation==generation:
                self._end()

    def _end(self):
        if self.timer:
            self.timer.cancel()
            self.timer=None
        child,self.child=self.child,None
        if child:
            try:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=3)
            except (OSError,subprocess.TimeoutExpired):
                pass
            child.stdin.close()
            child.stdout.close()

    def read(self, data, page=False, photo=False, code_photo=False, mixed_photo=False):
        if not (24<=len(data)<=LIMIT and data[:8]==b'\x89PNG\r\n\x1a\n' and data[12:16]==b'IHDR'):
            return None
        w,h=struct.unpack('>II',data[16:24])
        if min(w,h)<35 or max(w,h)>3200 or w*h>6200000:
            return None
        if not self.lock.acquire(timeout=1):
            return None
        try:
            if self.timer:
                self.timer.cancel()
            self.generation+=1
            if self.child is None or self.child.poll() is not None:
                self._end()
                env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
                self.child=subprocess.Popen([sys.executable,'-IBS','-X','utf8',str(HERE/'print_reader.py'),str(self.directory)],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                    env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            proc=self.child
            guard=threading.Timer(18,proc.kill)
            guard.daemon=True
            guard.start()
            try:
                prefix=b'C' if code_photo else b'P' if photo or mixed_photo else b''
                proc.stdin.write(prefix+str(len(data)).encode('ascii')+b'\n'+data)
                proc.stdin.flush()
                lines=json.loads(proc.stdout.readline(512*1024))
            finally:
                guard.cancel()
            self.timer=threading.Timer(45,self.close,args=(self.generation,))
            self.timer.daemon=True
            self.timer.start()
            if code_photo:
                return lines if isinstance(lines,dict) and lines.get('codePhoto') else None
            if mixed_photo:
                return format_photo(lines, mixed=True)
            return format_photo(lines) if photo else format_rows(lines,page)
        except (OSError, ValueError, IndexError, TypeError, subprocess.SubprocessError):
            self._end()
            return None
        finally:
            self.lock.release()
