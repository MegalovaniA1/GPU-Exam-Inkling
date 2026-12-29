// Read-only checks. Never rewrite the question or decide whether it may be submitted.
(() => {
  'use strict';
  const alphabet = 'ABCDEFGH';
  const label = /(?:^(?:[ \t]*[-*+][ \t]+)?|[ \t])(?:\*\*|__)?(?:\([ \t]*([A-Ha-h])[ \t]*\)|\[[ \t]*([A-Ha-h])[ \t]*\]|([A-Ha-h])[ \t]*[.、:·。)])(?:\*\*|__)?/g;
  const kindTag = /(?:^|[【〖〔[(])(?:单项?选(?:择)?|多项?选(?:择)?|不定项(?:选择)?|选择)题?(?:$|[】〗〕\]):])/m;
  const oldWarnings = new Set([
    '选项重复或不连续，可能包含多道题，请检查。',
    '选择题的选项可能缺失。',
    '选项内容可能为空。'
  ]);

  function markers(text, explicit) {
    const found = [];
    let fence = '', offset = 0;
    for (const line of text.split('\n')) {
      const start = offset;
      offset += line.length + 1;
      const boundary = line.trimStart().match(/^(~~~|```)/);
      if (boundary) {
        if (!fence) fence = boundary[1];
        else if (boundary[1] === fence) fence = '';
        continue;
      }
      if (fence || /^\s*(?:\/\/|\/\*|#(?:include|define)|if\s*\(|for\s*\(|while\s*\(|return\s)/.test(line)) continue;
      const matches = [...line.matchAll(label)];
      if (!matches.length) continue;
      const lead = line.slice(0, matches[0].index).trim();
      const inlineA = (explicit || /[\u3400-\u9fff。】]$/.test(lead)) && matches[0].slice(1).includes('A');
      // Keep inline answer lists, but not expressions such as "int n = a.x + b.y;".
      if (lead && !/[?？:]\s*$/.test(lead) &&
          ((!inlineA && matches.length<2) || /[=;{}()+\-*/]|^(?:int|float|const|auto|void)\b/.test(lead))) continue;
      let previous = null;
      for (const m of matches) {
        const letter = m[1] || m[2] || m[3];
        const end = m.index + m[0].length;
        const tail = line.slice(end);
        // Ignore object fields, bare operands in a call and scope resolution A::B.
        if (m[0].endsWith(':') && tail.startsWith(':')) continue;
        const gap = previous===null ? lead : line.slice(previous,m.index).trim();
        const operand = previous!==null && (!gap || /[+\-*/=!<>|&%[(]$/.test(gap));
        if (operand && m[0].endsWith(')')) continue;
        if (m[0].endsWith('.') && /^[a-z_]/i.test(tail) &&
            (operand || /^\w+\s*(?:[=;{}]|[+\-*/!&|^%]=)/.test(tail) ||
             (previous!==null && /^\s/.test(line.slice(previous)) && /^[xyzw]\b/i.test(tail)) ||
             (!explicit && (/[a-h]/.test(letter) || /^\w+\(.*\);/.test(tail))))) continue;
        if ((m[1] || m[2]) && (operand || /^\s*(?:[=;{}+*/]|->|&&|\|\|)/.test(tail))) continue;
        found.push({letter, start:start+m.index, end:start+end});
        previous = end;
      }
    }
    return found;
  }

  function structure(question, kind='自动') {
    if (!question || /^(问答|简答|论述|填空|编程|计算|判断)题?$/.test(kind)) return '';
    const text = String(question).normalize('NFKC').replace(/\r\n?/g,'\n');
    const heading = text.slice(0,180).replace(/[ \t]/g,'');
    const declared = heading.match(/(?:下列|以下|这|共(?:有)?)([2-8二三四五六七八])个(?:备选)?选项/);
    const explicit = declared || /^(?:单选|多选|不定项|选择)题?$/.test(kind) || kindTag.test(heading)
      || /(?:下列|以下|下面)(?:哪个|哪些|哪一项|哪几项|选项中)|(?:哪个|哪些)选项/.test(heading);
    const opts = markers(text,explicit);
    if (!opts.length) return explicit && text.trim() ? '未识别到选项，请对照原题补全。' : '';
    if (!explicit && opts.length === 1 && !/[?？]/.test(text.slice(0,opts[0].start))) return '';
    const labels = opts.map(x=>x.letter.toUpperCase());
    const unique = arr=>[...new Set(arr)];
    const repeated = unique(labels.filter((x,i)=>labels.indexOf(x)!==i));
    const lower = unique(opts.filter((x,i)=>x.letter!==labels[i]).map(x=>x.letter));
    const empty = unique(opts.flatMap((x,i)=>text.slice(x.end,opts[i+1]?.start).trim() ? [] : [labels[i]]));
    // Never assume four options. Check a trailing omission only for an explicit count.
    const count = declared ? Number(declared[1]) || '零一二三四五六七八'.indexOf(declared[1]) : 0;
    const last = Math.max(count-1,...labels.map(x=>alphabet.indexOf(x)));
    const missing = [...alphabet.slice(0,last+1)].filter(x=>!labels.includes(x));
    const issues = [];
    if (opts.length===1) issues.push('仅读到选项 '+labels[0]);
    if (missing.length) issues.push('缺少 '+missing.join('、'));
    if (repeated.length) issues.push(repeated.join('、')+' 重复');
    if (!repeated.length && labels.some((x,i)=>i>0 && x<labels[i-1])) issues.push('顺序异常');
    if (lower.length) issues.push('小写标记 '+lower.join('、'));
    if (empty.length) issues.push(empty.join('、')+' 内容为空');
    return issues.length ? '请核对选项，'+issues.join('，')+'。' : '';
  }

  function hint(question, kind='自动') {
    const issue=structure(question,kind);
    if (issue || !question || !/^(自动|单选|多选|不定项)$/u.test(kind)) return issue;
    // Some options deliberately contain invalid tokens. Let the reader decide.
    const token=String(question).match(/(?:\bOx[0-9a-fO]{3,}|\b0x[0-9a-f]*O[0-9a-fO]*|\b(?:block|thread)[l1]dx\.[xyz])\b/i);
    return token ? '请核对原图中的 '+token[0].slice(0,32)+'，可能含易混字符。' : '';
  }
  // Rows can be edited in place. Cache only the latest input, outside the saved document.
  const cache = new WeakMap();
  function rowHint(row) {
    const prev = cache.get(row);
    if (prev && prev.q===row.q && prev.kind===row.kind) return prev.value;
    const value = hint(row.q,row.kind);
    cache.set(row,{q:row.q,kind:row.kind,value});
    return value;
  }
  function hints(row) {
    const issue = rowHint(row);
    const messages = (row.warnings || []).filter(w=>!oldWarnings.has(w));
    if (issue) messages.push(issue);
    return messages;
  }
  function summary(rows) {
    const ids = rows.filter(row=>!row.reviewed && rowHint(row)).map(row=>row.id || '未编号');
    if (!ids.length) return '';
    const first = ids.slice(0,5).map(id=>String(id).slice(0,16)).join('、');
    return '请核对第 '+first+(ids.length>5?' 等 '+ids.length+' 题':' 题')+'的题面和选项。';
  }

  const api = {hint,hints,summary};
  if (typeof module!=='undefined' && module.exports) module.exports=api;
  if (typeof window==='undefined') return;
  window.ChoiceGuard=api;
  function attach(fieldId,panelId,hintId) {
    const field=document.getElementById(fieldId), panel=document.getElementById(panelId);
    if (!field || !panel || document.getElementById(hintId)) return;
    const note=document.createElement('div');
    note.id=hintId;
    note.hidden=true;
    note.setAttribute('role','status');
    note.setAttribute('aria-live','polite');
    note.style.cssText='color:#804009;background:#fff3dc;padding:6px 10px;font-size:15px;line-height:1.5;border-radius:6px';
    field.after(note);
    field.setAttribute('aria-describedby',((field.getAttribute('aria-describedby') || '')+' '+hintId).trim());
    function refresh() {
      const issue=panel.hidden?'':hint(field.value);
      if (note.textContent!==issue) note.textContent=issue;
      note.hidden=!issue;
    }
    field.addEventListener('input',refresh);
    new MutationObserver(refresh).observe(panel,{attributes:true,attributeFilter:['hidden']});
    refresh();
  }
  function mount() {
    attach('camText','camReview','camChoiceHint');
    attach('scanText','scanEdit','scanChoiceHint');
  }
  if (document.readyState==='loading') document.addEventListener('DOMContentLoaded',mount,{once:true});
  else mount();
})();
