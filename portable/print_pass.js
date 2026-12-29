// Try the local printed-choice component only. An unavailable or uncertain
// pass leaves the system recognizer and the dedicated code mode untouched.
window.readPrintedExam = async (blob, signal, page = false) => {
  try {
    const r = await fetch('/api/ocr/print', {
      method:'POST', mode:'same-origin', redirect:'error', cache:'no-store',
      headers:{'Content-Type':'image/png', 'X-Exam-Print':page?'page':'question'},
      body:blob, signal
    });
    const data = r.ok ? await r.json() : null;
    if (!data?.ok || !data.text?.trim()) return null;
    const notes = data.weak?.length ? ['请对照图片核对第 '+data.weak.slice(0,6).join('、')+' 行。'] : [];
    return {...data,original:data.text,notes,label:'本机印刷题识别'};
  } catch(e) {
    if (signal?.aborted) throw e;
    return null;
  }
};
