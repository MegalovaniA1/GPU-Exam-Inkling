/* Loaded only on the paper page. PDF.js and its worker are bundled locally. */
(() => {
  'use strict';
  const MAX_FILE = 32 * 1024 * 1024, MAX_PAGES = 80;
  const MAX_PNG = 6 * 1024 * 1024, MAX_PIXELS = 5300000, MAX_EDGE = 3000;
  const MAX_TEXT = 1500000;
  const vendor = new URL('/paper_vendor/', location.origin).href;

  function check(signal) {
    if (signal?.aborted) throw new DOMException('已取消导入。', 'AbortError');
  }

  // The local OCR handler expects a PNG (<= 6 MiB, 3200 px, 6.6 MP). Downscale
  // large or noisy camera images before sending any bytes to the loopback URL.
  function fit(w, h, preferred) {
    if (![w,h].every(n => Number.isFinite(n) && n > 0)) throw Error('图像尺寸异常。');
    return Math.min(preferred, MAX_EDGE / Math.max(w, h), Math.sqrt(MAX_PIXELS / (w*h)));
  }
  function sheet(w, h) {
    const c = document.createElement('canvas');
    c.width = Math.max(1, Math.floor(w));
    c.height = Math.max(1, Math.floor(h));
    const ctx = c.getContext('2d', {alpha:false});
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.imageSmoothingQuality = 'high';
    return c;
  }
  async function ocr(c, signal) {
    try {
      for (let attempt = 0; attempt < 5; attempt++) {
        check(signal);
        const png = await new Promise(ok => c.toBlob(ok, 'image/png'));
        check(signal);
        if (!png) throw Error('无法转换为 PNG，请裁剪后重试。');
        if (png.size > MAX_PNG) {
          const scaled = sheet(c.width * .8, c.height * .8);
          scaled.getContext('2d').drawImage(c, 0, 0, scaled.width, scaled.height);
          c.width = 0;
          c = scaled;
          continue;
        }
        const printed=await window.readPrintedExam?.(png,signal,true);
        check(signal);
        if (printed) return printed.text.trim();
        const response = await fetch('/api/ocr/text', {
          method:'POST', mode:'same-origin', redirect:'error', cache:'no-store',
          headers:{'Content-Type':'image/png'}, body:png, signal
        });
        const data = await response.json().catch(() => null);
        check(signal);
        if (!response.ok || !data?.ok || !data.text?.trim()) {
          throw Error(data?.error || '本机 OCR 未返回文字，请检查 OCR 组件或改为粘贴文本。');
        }
        return data.text.trim();
      }
      throw Error('PNG 超过 6 MiB，请裁剪后重新识别。');
    } finally { c.width = 0; }
  }

  // Read dimensions before decoding. Do not allow SVG/HTML masquerading as files.
  function dimensions(bytes) {
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const ascii = (p,n) => String.fromCharCode(...bytes.subarray(p,p+n));
    if (bytes.length < 32) return null;
    if (view.getUint32(0) === 0x89504e47 && view.getUint32(4) === 0x0d0a1a0a &&
        ascii(12,4) === 'IHDR') return [view.getUint32(16),view.getUint32(20),'image/png'];
    if (ascii(0,4) === 'RIFF' && ascii(8,4) === 'WEBP') {
      if (ascii(12,4) === 'VP8X') {
        if (bytes[20] & 2) throw Error('请导入静态图片，动态 WebP 请先导出单帧。');
        return [(view.getUint32(24,true)&0xffffff)+1, (view.getUint32(27,true)&0xffffff)+1,'image/webp'];
      }
      if (ascii(12,4) === 'VP8L') {
        const wh = view.getUint32(21,true);
        return [(wh&0x3fff)+1, ((wh>>>14)&0x3fff)+1,'image/webp'];
      }
      if (ascii(12,4) === 'VP8 ') return [view.getUint16(26,true)&0x3fff,view.getUint16(28,true)&0x3fff,'image/webp'];
    }
    if (view.getUint16(0) === 0xffd8) {
      let p = 2;
      while (p+9 < bytes.length && bytes[p] === 0xff) {
        while (bytes[p] === 0xff) p++;
        const code = bytes[p++];
        if (code === 0xda || code === 0xd9 || p+7 > bytes.length) break;
        if (code >= 0xc0 && code <= 0xcf && ![0xc4,0xc8,0xcc].includes(code))
          return [view.getUint16(p+5), view.getUint16(p+3), 'image/jpeg'];
        const n = view.getUint16(p);
        if (n < 2) break;
        p += n;
      }
    }
    return null;
  }

  async function imageText(file, signal) {
    const dim = dimensions(new Uint8Array(await file.slice(0,1024*1024).arrayBuffer()));
    check(signal);
    if (!dim) throw Error('图片格式异常。请使用 PNG、JPG 或 WebP。');
    if (!dim[0] || !dim[1] || dim[0]*dim[1] > 40000000 || Math.max(dim[0],dim[1]) > 16000)
      throw Error('图片像素过多或尺寸异常，请裁剪或缩小后重试。');
    const image = new Image();
    const url = URL.createObjectURL(file.slice(0, file.size, dim[2]));
    try {
      image.src = url;
      await image.decode().catch(() => {throw Error('图片读取失败，请换用 PNG 或 JPG。');});
      check(signal);
      const w = image.naturalWidth, h = image.naturalHeight;
      const scale = fit(w, h, 1.5);
      const c = sheet(w*scale, h*scale);
      c.getContext('2d').drawImage(image,0,0,c.width,c.height);
      return await ocr(c,signal);
    } finally { URL.revokeObjectURL(url); }
  }

  // Use baseline and horizontal advance, not one newline per PDF text item.
  // An item may be a whole line, an operator or a single CJK glyph.
  function rowsOf(content, viewport, pdf) {
    const fragments = [];
    let count = 0;
    for (const item of content.items) {
      if (!item.str?.trim()) continue;
      count += item.str.length;
      if (count > MAX_TEXT || fragments.length >= 80000) throw Error('本页文字过多，请按页拆分试卷。');
      const t = pdf.Util.transform(viewport.transform, item.transform);
      const h = Math.max(1,Math.hypot(t[2],t[3]));
      if (![t[4],t[5],h,item.width].every(Number.isFinite)) continue;
      fragments.push({x:t[4],y:t[5],h,width:item.width,s:item.str});
    }
    fragments.sort((a,b) => a.y-b.y || a.x-b.x);
    const lines = [];
    for (const f of fragments) {
      let line = lines.at(-1);
      if (!line || Math.abs(line.y-f.y) > .35*Math.max(line.h,f.h)) {
        line = {y:f.y,h:f.h,parts:[]};
        lines.push(line);
      }
      line.parts.push(f);
    }
    let wide = 0;
    const text = lines.map(line => {
      let x, row = '';
      for (const f of line.parts.sort((a,b) => a.x-b.x)) {
        if (x != null) {
          const gap = f.x-x;
          if (gap > viewport.width * .15) wide++;
          if (gap > .17*f.h && !/\s$/.test(row) && !/^\s/.test(f.s)) {
            row += ' '.repeat(Math.min(12,Math.max(1,Math.round(gap/(.55*f.h)))));
          }
        }
        row += f.s;
        x = f.x+f.width;
      }
      return row.trimEnd();
    }).join('\n').trim();
    return {text, columns:wide >= 2};
  }

  async function scanPage(page, viewport, signal) {
    const zoom = fit(viewport.width, viewport.height, 3.5);
    const target = page.getViewport({scale:zoom});
    const canvas = sheet(target.width,target.height);
    const rendering = page.render({canvasContext:canvas.getContext('2d'), viewport:target,
      background:'#fff', annotationMode:0});
    const stop = () => rendering.cancel();
    signal?.addEventListener('abort',stop,{once:true});
    try {
      await rendering.promise;
      check(signal);
      return await ocr(canvas,signal);
    } finally {
      signal?.removeEventListener('abort',stop);
      canvas.width = 0;
    }
  }

  async function extractPDF(file,progress,signal) {
    progress('正在加载本地 PDF 解析器…');
    const pdf = await import(vendor+'pdf.min.mjs').catch(() => {
      throw Error('无法加载离线 PDF 组件，请使用新版浏览器并检查安装目录。');
    });
    check(signal);
    pdf.GlobalWorkerOptions.workerSrc = vendor+'pdf.worker.min.mjs';
    const bytes = new Uint8Array(await file.arrayBuffer());
    check(signal);
    const job = pdf.getDocument({
      data:bytes,cMapUrl:vendor,cMapPacked:true,standardFontDataUrl:vendor,
      wasmUrl:vendor,iccUrl:vendor,useWorkerFetch:true,enableXfa:false,
      maxImageSize:40000000,canvasMaxAreaInBytes:32000000,disableAutoFetch:true,
      verbosity:pdf.VerbosityLevel.ERRORS
    });
    let stopping;
    function stop() { stopping ??= job.destroy().catch(() => {}); }
    signal?.addEventListener('abort',stop,{once:true});
    try {
      let doc;
      try { doc = await job.promise; }
      catch (error) {
        check(signal);
        if (error.name === 'PasswordException') throw Error('PDF 需要密码，请导入已解密的副本。');
        throw Error('无法解析 PDF，请检查文件完整性和本地 PDF 组件。');
      }
      if (doc.numPages > MAX_PAGES) throw Error('PDF 超过 80 页，请先拆成较小的试卷。');
      const pages=[], scanned=[], columns=[], pictures=[], skipped=[];
      let total = 0;
      for (let n=1;n<=doc.numPages;n++) {
        check(signal);
        const status = '第 '+n+' / '+doc.numPages+' 页';
        progress('提取 PDF 文字 · '+status);
        const page = await doc.getPage(n);
        try {
          const viewport = page.getViewport({scale:1});
          const content = await page.getTextContent();
          const lines = rowsOf(content,viewport,pdf);
          let text = lines.text;
          if (lines.columns) columns.push(n);
          // Some scans have a real page number or header above the scanned page.
          let largeImage = false;
          if (text) {
            const ops = await page.getOperatorList({annotationMode:0});
            check(signal);
            let hasFigures = false;
            for (let j=0;j<ops.fnArray.length;j++) {
              const op = ops.fnArray[j];
              if (op === pdf.OPS.paintImageXObject || op === pdf.OPS.paintInlineImageXObject) {
                hasFigures = true;
                const args=ops.argsArray[j];
                const area = op === pdf.OPS.paintImageXObject ? args[1]*args[2] : args[0].width*args[0].height;
                if (area>180000) largeImage=true;
              }
            }
            if (hasFigures) pictures.push(n);
          }
          const bad = (text.match(/[\u0000\ufffd\ue000-\uf8ff]/g)||[]).length;
          const short = text.replace(/\s/g,'').length <= 60;
          if (!text || (short && largeImage) || bad>Math.max(1,text.length*.03)) {
            progress('本机 OCR · '+status);
            try {
              const read = await scanPage(page,viewport,signal);
              if (!text || bad || read.length>text.length) {text=read;scanned.push(n);}
            } catch (e) {
              check(signal);
              skipped.push(n);
              if (doc.numPages===1 && !text) throw e;
            }
          }
          check(signal);
          total+=text.length;
          if (total>MAX_TEXT) throw Error('PDF 文字过多，请分卷导入。');
          pages.push(text);
        } finally { page.cleanup(); }
      }
      const text=pages.join('\n\n').trim();
      if (!text) throw Error('没有提取到题面。请检查 PDF 清晰度和系统中文 OCR，或粘贴纯文本。');
      const warnings=['请核对页眉页脚、跨页题目、公式、图表和代码缩进。'];
      const list = ns => ns.slice(0,10).join('、')+(ns.length>10?' 等 '+ns.length+' 页':' 页');
      if (skipped.length) warnings.unshift('第 '+list(skipped)+' OCR 失败或为空，内容可能缺失，请按原卷补全。');
      if (scanned.length) warnings.push('第 '+list(scanned)+' 使用本机 OCR，请核对字母、数字、运算符与括号。');
      if (columns.length) warnings.push('第 '+list(columns)+' 可能有多栏排版，请核对阅读顺序。');
      if (pictures.length) warnings.push('第 '+list(pictures)+' 含图片，图中内容可能未转为文字。');
      return {text,warnings};
    } finally {
      signal?.removeEventListener('abort',stop);
      stop();
      await stopping;
    }
  }
  window.readPaperPages = async function(file, progress = () => {}, signal) {
    check(signal);
    if (!file?.size || file.size > MAX_FILE) throw Error('请选择非空且不超过 32 MiB 的 PDF 或图片。');
    try {
      if (/\.pdf$/i.test(file.name) || file.type === 'application/pdf') return await extractPDF(file,progress,signal);
      progress('正在用本机 OCR 识别图片…');
      const text = await imageText(file,signal);
      check(signal);
      return {text,warnings:['图片使用本机 OCR，请核对题号、选项、数字、代码运算符和数组下标。']};
    } catch (e) {
      check(signal);
      if (e?.message && /[\u3400-\u9fff]/.test(e.message)) throw e;
      throw Error('导入未完成，请检查文件、浏览器和本机 OCR 服务。');
    }
  };
})();
