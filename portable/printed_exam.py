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

def format_rows(rows, page):
    """Preserve line order and glyphs, including deliberately invalid choices."""
    if not eligible(rows):
        return None
    rows=list(rows)
    height=statistics.median(bottom-top for _,_,_,top,_,bottom in rows)
    if page and len(rows)>2 and FOOT.fullmatch(rows[-1][0]) and rows[-1][3]-rows[-2][5]>height*1.8:
        rows.pop()
    lefts=[x for s,_,x,*_ in rows if CODE.search(s) and not OPTION.match(s)]
    left=min(lefts) if lefts else 0
    text=[]
    weak=[]
    for line,confidence,x,top,end,bottom in rows:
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
    return dict(ok=True,text='\n'.join(text),weak=sorted(set(weak)),lang='印刷题 · CPU')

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

    def read(self, data, page=False):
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
                proc.stdin.write(str(len(data)).encode('ascii')+b'\n'+data)
                proc.stdin.flush()
                lines=json.loads(proc.stdout.readline(512*1024))
            finally:
                guard.cancel()
            self.timer=threading.Timer(45,self.close,args=(self.generation,))
            self.timer.daemon=True
            self.timer.start()
            return format_rows(lines,page)
        except (OSError, ValueError, IndexError, TypeError, subprocess.SubprocessError):
            self._end()
            return None
        finally:
            self.lock.release()
