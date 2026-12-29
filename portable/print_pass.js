// Try the local printed-choice component only. An unavailable or uncertain
// pass leaves the system recognizer and the dedicated code mode untouched.
window.readPrintedExam = async (blob, signal, page = false, photo = false) => {
  try {
    const r = await fetch('/api/ocr/print', {
      method:'POST', mode:'same-origin', redirect:'error', cache:'no-store',
      headers:{'Content-Type':'image/png', 'X-Exam-Print':page?'page':photo?'photo':'question'},
      body:blob, signal
    });
    const data = r.ok ? await r.json() : null;
    if (!data?.ok || !data.text?.trim()) return null;
    const notes = data.weak?.length ? ['请对照图片核对第 '+data.weak.slice(0,6).join('、')+' 行。'] : [];
    if(data.photo)notes.unshift('已重新检测照片中的文字行，请核对选项标记和数字。');
    return {...data,original:data.text,notes,label:data.photo?'拍照增强识别':'本机印刷题识别'};
  } catch(e) {
    if (signal?.aborted) throw e;
    return null;
  }
};
