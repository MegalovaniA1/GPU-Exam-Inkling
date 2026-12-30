(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const token = document.querySelector('meta[name="paper-key"]').content;
  const modes = document.querySelectorAll('.segment button');
  const labels = {pending:'未答', active:'作答中', done:'已答', review:'待复核', interrupted:'已中断', error:'作答失败'};
  const tips = {4096:'节省显存，适合普通选择题。',8192:'给长代码、共用题干留出更多空间，显存需求更高。',
    resident:'保留模型便于快速作答，每题仍独立处理。', lean:'空闲时释放资源，下一题可能需要重新加载。'};
  let paper, rev, index = 0, running = false, pausing = false, live = '', dirty = false;
  let attempt = '', stopping = false, pollTimer;
  let busy = false, controller, epoch = 0, changing = false, timer, disconnected = false;
  let library = [], saveTimer, saving, edits = 0, unreadable = 0;
  const pending = q => q.selected && q.status === 'pending';
  let editing=false, requestImport=new URLSearchParams(location.search).get('import')==='1';
  const current = () => paper?.items[index];
  const hintsFor = row => window.ChoiceGuard?.hints(row) ?? [...(row.warnings||[])];
  const review = row => row.flag || (!row.reviewed && hintsFor(row).length) || ['error','review','interrupted'].includes(row.status);
  const answered = row => ['done','review'].includes(row.status);
  function say(id, msg) {
    $(id).textContent = msg || '';
    $(id).hidden = !msg;
  }
  function note(msg) {
    clearTimeout(timer);
    say('note', msg);
    timer = setTimeout(() => say('note',''), 5400);
  }
  function problem(e) {
    say('error',e.message || '操作失败，请检查本机服务。');
    if ($('error').getBoundingClientRect().top < 0) $('error').scrollIntoView({block:'nearest'});
  }
  async function api(url, options={}) {
    const headers = {...options.headers};
    if (url.startsWith('/api/paper/')) headers['X-Paper-Key'] = token;
    let response;
    try {
      response = await fetch(url, {cache:'no-store',mode:'same-origin',redirect:'error',...options,headers});
    } catch(e) {
      if (e.name === 'AbortError') throw e;
      throw Error('本机连接中断。请确认服务仍在运行，恢复后查看进度再继续。');
    }
    if (response.status === 403) throw Error('本机服务可能已重启，请刷新页面以恢复已保存的进度。');
    const data = await response.json().catch(() => null);
    if (!response.ok || !data || data.error) throw Error(data?.error || '未收到完整回执，请刷新查看进度。');
    return data;
  }
  const post = (url, data) => api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  async function perform(fn) {
    if (busy) return;
    epoch++;
    busy = true;
    say('error','');
    lock();
    try { await flush(); await fn(); }
    catch(e) {
      if (e.name === 'AbortError') note('已取消，原试卷保留。');
      else problem(e);
    } finally { busy = false; lock(); }
  }
  function lock() {
    const hold = busy || running || !paper;
    for (const b of modes) b.disabled = hold;
    for (const id of ['file','whole','parse','back','change','save','clear','verify','rag','kind','reviewed','bulk','editToggle','sharedCode','retry']) $(id).disabled = hold;
    $('drop').setAttribute('aria-disabled',String(hold));
    for (const id of ['number','title','question']) $(id).readOnly = hold;
    $('cancel').hidden = !controller;
    $('flag').disabled = busy;
    $('library').disabled = hold || !library.length;
    $('damaged').disabled = busy;
    for (const box of $('numbers').querySelectorAll('input')) box.disabled = hold;
    $('pause').hidden = !running || stopping;
    $('pause').disabled = pausing || busy;
    $('pause').textContent = pausing ? '正在等待本题结束…' : '本题结束后暂停';
    $('stopQuestion').hidden = !running;
    $('stopQuestion').disabled = !attempt || busy || stopping;
    $('stopQuestion').textContent = stopping ? '正在停止…' : '停止本题';
    $('start').hidden = running || (!!paper?.items.length && paper.items.every(answered));
    if (!current()) return;
    const n = paper.items.length;
    $('start').disabled = hold || !paper.items.some(pending);
    $('retry').disabled = hold || !current().selected;
    $('retry').title = current().selected ? '仅提交当前题' : '请先在左侧勾选本题';
    $('prev').disabled = adjacent(-1) < 0;
    $('next').disabled = adjacent(1) < 0;
    $('remove').disabled = hold || n === 1;
    $('merge').disabled = hold || index === n-1;
    $('insert').disabled = $('split').disabled = hold || n >= 300;
  }
  async function machine() {
    const m = await api('/api/memory');
    const backend = (await api('/api/home')).backend;
    for (const b of modes) {
      b.setAttribute('aria-pressed', String(b.dataset.mode ? b.dataset.mode === m.mode : +b.dataset.ctx === m.ctx));
    }
    $('machine').textContent = (backend || '本机').toUpperCase();
  }
  for (const b of modes) {
    const {ctx,mode} = b.dataset;
    b.title = tips[ctx || mode];
    b.onclick = () => perform(async () => {
      if (b.getAttribute('aria-pressed') === 'true') return;
      const response = ctx ? await post('/api/context',{ctx:+ctx}) : await post('/api/memory/mode',{mode});
      await machine();
      if (response.busy || b.getAttribute('aria-pressed') !== 'true') throw Error('本机模型正在使用，请空闲后再切换。');
      note('本机运行设置已更新，已答题不受影响。');
    });
  }

  function matches(q,filter) {
    switch (filter) {
      case 'review':return review(q);
      case 'marked':return q.flag;
      case 'todo':return !answered(q);
      case 'selected':return q.selected;
      case 'unchecked':return !q.reviewed;
      default:return true;
    }
  }
  function adjacent(step) {
    const filter=$('filter').value;
    for(let i=index+step;i>=0 && i<paper.items.length;i+=step) {
      if(matches(paper.items[i],filter)) return i;
    }
    return -1;
  }
  function node(tag, text, className) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text != null) el.textContent = text;
    return el;
  }
  // q always contains the full submission. The line count is only a boundary for editing.
  function pieces(row) {
    const n=row.shared_lines;
    if (Number.isInteger(n) && n>0) {
      const lines=row.q.split('\n');
      const code=lines.slice(0,n).join('\n'), body=lines.slice(n).join('\n');
      if (code.trim() && body.trim()) return {code,body};
    }
    return {code:'',body:row.q};
  }
  function sharedGroup() {
    const {code,body}=pieces(current());
    let first=index,last=index;
    if (code) {
      while (first>0 && pieces(paper.items[first-1]).code===code) first--;
      while (last+1<paper.items.length && pieces(paper.items[last+1]).code===code) last++;
    }
    return {first,last,code,body};
  }
  function spanLabel(first,last) {
    const id=i=>paper.items[i].id || '未编号';
    return first===last ? id(first) : id(first)+' 至 '+id(last);
  }
  function cards() {
    const filter = $('filter').value;
    const grid = $('numbers'), fragment = document.createDocumentFragment();
    const oldScroll = grid.scrollTop;
    const focus = grid.contains(document.activeElement) && document.activeElement.dataset.index;
    paper.items.forEach((q,i) => {
      if (!matches(q,filter)) return;
      const wrap=node('div',null,'paperRow '+(q.status!=='active' && review(q)?'review':q.status)+(q.flag?' marked':''));
      wrap.setAttribute('aria-current',String(i===index));
      const pick = node('input'), b = node('button'), description = node('span',null,'rowText');
      pick.type='checkbox';
      pick.dataset.index=String(i);
      pick.setAttribute('aria-label','选择第 '+q.id+' 题');
      pick.checked=q.selected;
      pick.disabled=busy || running;
      pick.onchange = () => {
        q.selected=pick.checked;
        changed(true);
        if (filter === 'selected') cards();
      };
      const value = q.result?.answer;
      const short = value ? (/^[A-H]{1,8}$/.test(value) ? value : '✓') :
        q.status === 'active' ? '…' : q.status === 'pending' ? '–' : '?';
      const state=[q.kind,q.reviewed?'已核对':'未核对'];
      if(q.flag) state.push('已标记');
      if(!q.reviewed && hintsFor(q).length) state.push('请检查');
      if(q.status!=='pending') state.push(labels[q.status]);
      const summary = pieces(q).body.replace(/^请只输出所选大写字母，多个字母按字母序连写。\s*/,'').replace(/\s+/g,' ').trim();
      description.append(node('span',summary.slice(0,100) || '请补全题面','rowSummary'));
      b.setAttribute('aria-label',q.id+' '+state.join(' ')+(value?' '+short:'')+' '+summary.slice(0,100));
      b.title = q.id + ' · ' + state.join(' · ') + '\n' + summary.slice(0,180);
      b.append(node('span',q.id || '—','rowId'),description,node('b',short,'rowAnswer'));
      b.onclick = () => select(i);
      wrap.append(pick,b);
      fragment.append(wrap);
    });
    if (!fragment.childNodes.length) fragment.append(node('p','此筛选下暂无题目。','empty'));
    grid.replaceChildren(fragment);
    grid.scrollTop=oldScroll;
    if (focus) grid.querySelector('input[data-index="'+focus+'"]')?.focus({preventScroll:true});
  }
  function listPapers() {
    const picker=$('library');
    const opts=library.map(x=>{
      const same=library.filter(y=>y.title===x.title).length>1;
      const suffix=same ? ' · '+x.uid.slice(-5) : '';
      return new Option(x.title+suffix,x.uid);
    });
    if(!paper?.uid) opts.unshift(new Option('暂无试卷',''));
    picker.replaceChildren(...opts);
    picker.value=paper?.uid || '';
  }
  function progress() {
    const rows = paper.items;
    const count = rows.filter(answered).length, queue = rows.filter(pending).length;
    const active = rows.find(q=>q.status === 'active');
    $('stopQuestion').title = active ? '停止正在作答的第 '+active.id+' 题并暂停整卷，保留历史回答' : '等待题目开始';
    const seconds = rows.reduce((sum,q)=>sum+(q.result?.seconds || 0),0);
    $('selection').textContent='已选 '+rows.filter(q=>q.selected).length+' 题';
    $('progress').textContent = '已答 ' + count + ' / ' + rows.length;
    $('progress').title = '已核对 '+rows.filter(q=>q.reviewed).length+' 题，待复核 '+rows.filter(review).length+' 题';
    $('live').hidden=!running;
    $('live').textContent = running ? (active ? active.id + ' · ' : '') + (live || '准备作答…') : '';
    $('meter').hidden = !running;
    $('meter').max = rows.length;
    $('meter').value = count;
    $('copy').hidden = !count;
    $('copy').classList.toggle('primary',count===rows.length);
    $('start').textContent = queue ? (count ? '继续答题' : '开始答题')+'（'+queue+'）' :
      rows.some(q=>q.status==='pending') ? '请勾选未答题' : '请单独重答';
    const gap=dirty && rows.findIndex(q=>!q.q.trim() || !q.id.trim());
    $('saveHint').textContent = dirty ? (gap>=0 ? '请补全第 '+(gap+1)+' 项' : '尚未保存') : '已自动保存';
    $('saveHint').title = '保存在本机 · 各题累计用时 '+seconds.toFixed(1)+' 秒';
    const source=paper.warnings.find(w=>w.startsWith('压缩包仅使用了题面文件 '));
    $('title').title=source || '点击修改试卷名称';
    say('warning',[window.ChoiceGuard?.summary(rows),paper.message,...paper.warnings.filter(w=>w!==source),unreadable && '有试卷无法读取，原文件已保留。'].filter(Boolean).join('\n'));
    lock();
  }
  function showResult() {
    const q = current(), r = q.result;
    $('position').textContent = (q.id || '未编号') + (q.kind==='自动'?'':' · '+q.kind);
    const {first,last,code,body}=sharedGroup();
    $('sharedBlock').hidden=!code;
    if ($('sharedSource').textContent!==code) $('sharedBlock').open=false;
    $('sharedSummary').textContent=code ? '共用代码 · '+spanLabel(first,last)+' · '+q.shared_lines+' 行' : '';
    $('sharedSource').textContent=code;
    $('questionView').textContent=body || '请编辑题面，补充题干和选项。';
    $('answerBlock').hidden=!(r || q.history?.length || q.status==='active');
    $('answerDetails').hidden=!r;
    const hints = hintsFor(q);
    if (r?.warning) hints.push(r.warning);
    if (q.status === 'interrupted') hints.push('本题已中断。可先编辑题面，再点「重答本题」。');
    if (q.q.length > 11950) hints.push('题目过长，请精简后再提交。');
    if (!q.q.trim()) hints.push('请在下方补充题干和选项。');
    say('qwarn',hints.join('\n'));
    $('len').textContent = q.q.length + ' 字';
    $('retry').textContent = r || q.status === 'interrupted' ? '重答本题' : '只答本题';
    const meta = [labels[q.status]];
    if (r) {
      meta.push(r.seconds.toFixed(1)+' 秒');
      if (r.ctx) meta.push((r.ctx/1024)+'K');
      if (r.backend) meta.push(r.backend.toUpperCase());
      if (r.grounded) meta.push('已参考资料');
      if (r.tool) meta.push('验算工具 ' + r.tool);
    }
    $('answerMeta').textContent = meta.join(' · ');
    $('answer').textContent = r?.answer || r?.raw || (q.status==='active' ? live || '作答中…' : '暂无回答');
    $('answer').classList.toggle('pick',!!r?.answer && /^[A-H]{1,8}$/.test(r.answer));
    $('check').textContent = [r?.detail, r?.raw && r.answer && r.raw !== r.answer && '原始输出　'+r.raw,
      r?.original && r.original !== r.raw && '验算前　'+r.original].filter(Boolean).join('\n');
    const history=q.history || [];
    $('last').hidden = !history.length;
    $('last').querySelector('summary').textContent = '历史回答（'+history.length+'）';
    $('oldAnswer').textContent = history.map((x,i) => [
      '第 '+(i+1)+' 次 · '+x.kind+' · '+x.result.seconds+' 秒',
      x.q!==q.q && x.q, x.result.raw || x.result.warning].filter(Boolean).join('\n')).reverse().join('\n\n');
    $('original').hidden = !q.original_q || q.original_q===q.q;
    $('originalText').textContent = q.original_q || '';
  }
  function editMode(on) {
    editing=on;
    $('editToggle').setAttribute('aria-expanded',String(on));
    $('editToggle').textContent=on?'完成编辑':'编辑题面';
    $('editPanel').hidden=!on;
    $('questionView').hidden=on;
  }
  $('editToggle').onclick=()=>{
    if(editing) perform(async()=>editMode(false));
    else { editMode(true); $('question').focus(); }
  };
  const closeMore=()=>{ $('more').open=false; };
  document.addEventListener('click',e=>{if(!e.target.closest('#more')) closeMore();});
  document.addEventListener('keydown',e=>{if(e.key==='Escape' && $('more').open){closeMore();$('more').querySelector('summary').focus();}});
  function render() {
    const showImport = changing || !current();
    $('importer').hidden = !showImport;
    $('libraryBox').hidden = !library.length;
    $('settings').hidden = showImport;
    if(showImport || running) editMode(false);
    $('desk').hidden = showImport;
    $('back').hidden = !current();
    $('damaged').hidden = !paper?.damaged;
    if (paper?.damaged) say('error',paper.message);
    else if(unreadable && !current()) say('error','有试卷无法读取，请检查本机试卷目录，原件已保留。');
    listPapers();
    if (!showImport) {
      $('title').value = paper.title;
      $('verify').checked = paper.settings.auto_check;
      $('rag').checked = paper.settings.grounded;
      const q = current();
      $('number').value = q.id;
      $('kind').value = q.kind;
      $('flag').checked = !!q.flag;
      $('reviewed').checked = !!q.reviewed;
      if ($('question').value !== q.q) $('question').value = q.q;
      showResult();
      progress();
      cards();
    }
    lock();
  }
  function select(i) {
    if (!paper.items[i]) return;
    index = i;
    editMode(false);
    $('answerDetails').open=false;
    $('original').open=false;
    $('last').open = false;
    render();
    $('question').scrollTop = 0;
    const b = $('numbers').querySelector('[aria-current=true]');
    if (b) {
      const grid = $('numbers'), r = b.getBoundingClientRect(), g = grid.getBoundingClientRect();
      if (r.top < g.top || r.bottom > g.bottom) grid.scrollTop += r.top - g.top - 12;
    }
  }
  function accept(s) {
    const changed = !!s.paper || running !== s.running, finished = running && !s.running;
    rev = s.rev;
    running = s.running;
    pausing = s.pausing;
    attempt = s.attempt;
    stopping = s.stopping;
    live = s.live;
    if (s.paper) {
      if(requestImport) {
        requestImport=false;
        changing=!s.running && !!s.paper.items.length;
        if(s.running) note('正在答题，请先暂停再上传新卷。');
        if(!changing) history.replaceState(null,'','/paper');
      }
      if (paper?.uid !== s.paper.uid) {
        index=0;
        editMode(false);
        $('answerDetails').open=false;
        $('filter').value='all';
        $('last').open=$('original').open=false;
        $('numbers').scrollTop=0;
        $('question').scrollTop=0;
      }
      library=s.library;
      unreadable=s.unreadable;
      paper = s.paper;
      index = Math.min(index,Math.max(0,paper.items.length-1));
      dirty = false;
    }
    if (changed) render();
    else if (current()) { progress(); if (current().status === 'active') showResult(); }
    if (finished) machine().catch(problem);
  }
  async function poll() {
    const before = epoch;
    try {
      if (busy || dirty || changing || document.querySelector('dialog[open]')) return;
      const s = await api('/api/paper/state',{headers:rev ? {'X-Paper-Rev':rev} : {}});
      if (before !== epoch || busy || dirty || changing || document.querySelector('dialog[open]')) return;
      if (disconnected) { say('error',''); disconnected = false; }
      accept(s);
    } catch(e) {
      if (epoch === before) { disconnected = true; problem(e); }
    } finally {
      clearTimeout(pollTimer);
      pollTimer = setTimeout(poll,running ? 1000 : 4000);
    }
  }
  function payload() {
    return {title:paper.title,settings:paper.settings,warnings:paper.warnings,
      items:paper.items.map(({id,q,kind,flag,warnings,key,selected,reviewed,shared_lines})=>({id,q,kind,flag,warnings,key,selected,reviewed,shared_lines}))};
  }
  // Serialise saves, allowing further edits while a local checkpoint is being written.
  // In particular never replace newer checkboxes with a response from a previous click.
  async function saveEdits() {
    while(dirty) {
      const snapshot=edits, rows=paper.items.slice();
      const s=await post('/api/paper/command',{action:'save',rev,current:paper.uid,paper:payload()});
      rev=s.rev;
      library=s.library;
      paper.rev=rev;
      paper.updated=s.paper.updated;
      rows.forEach((q,i)=>{
        q.key=s.paper.items[i].key;
        q.original_q=s.paper.items[i].original_q;
      });
      if(snapshot!==edits) continue;
      // An edit invalidates an earlier review. A new, explicit review made
      // while editing is committed separately after the changed text.
      if(rows.some((q,i)=>q.reviewed!==s.paper.items[i].reviewed)) continue;
      dirty=false;
      paper.message=s.paper.message;
      rows.forEach((q,i)=>{
        const persisted=s.paper.items[i];
        for(const key of ['result','previous','history','status','shared_lines']) {
          if (key in persisted) q[key]=persisted[key];
          else delete q[key];
        }
      });
      listPapers();
      progress();
      showResult();
    }
  }
  async function flush() {
    clearTimeout(saveTimer);
    if(!saving && dirty) saving=saveEdits().finally(()=>{saving=null;});
    if(saving) await saving;
  }
  async function command(action, extra={}) {
    const data = {action,rev,current:paper.uid,...extra};
    if (['start','retry'].includes(action)) data.paper = payload();
    const s = await post('/api/paper/command', data);
    changing=false;
    if(location.search) history.replaceState(null,'','/paper');
    closeMore();
    accept(s);
    // The worker takes the queue lock after the start acknowledgement. Fetch
    // the active attempt immediately instead of waiting for the idle poll.
    if (running && (!attempt || stopping)) {
      clearTimeout(pollTimer);
      pollTimer = setTimeout(poll,100);
    }
  }

  function importFile(file) {
    if (!file || busy || running) return;
    perform(async () => {
      if (paper.damaged) throw Error('请备份并清空损坏的进度后再导入。');
      controller = new AbortController();
      lock();
      const signal = controller.signal;
      const report = msg => say('loading',msg);
      try {
        let name=file.name, body=file, notes=[];
        if (/\.(pdf|png|webp|jpe?g)$/i.test(name)) {
          const pages = await window.readPaperPages(file,report,signal);
          notes = pages.warnings;
          name='提取文字.txt';
          body=new Blob([pages.text]);
        }
        if (!body.size || body.size > 16 * 1024 * 1024) throw Error('请选择非空且不超过 16 MiB 的题面。');
        report('正在拆题，核对题号与选项…');
        const result = await api('/api/paper/import',{method:'POST',body,signal,
          headers:{'X-Paper-Name':encodeURIComponent(name),'Content-Type':'application/octet-stream'}});
        const seen=new Set();
        const items=result.items.map(q=>{
          let id=q.id.trim(), n=1;
          while(seen.has(id)) id=q.id.trim().slice(0,40)+'-'+(++n);
          seen.add(id);
          return {...q,id,selected:true,reviewed:false,flag:false};
        });
        const doc={title:file.name.replace(/\.[^.]+$/,'').trim().slice(0,160) || '电子试卷',
          settings:{auto_check:true,grounded:false},items,warnings:[...notes,...result.warnings]};
        await command('new',{paper:doc});
        $('whole').value='';
        $('pastePanel').open=false;
        note('已单独保存 '+items.length+' 题，请先核对拆题结果。');
      } finally {
        controller = null;
        report('');
      }
    });
  }
  $('file').onchange = e => { importFile(e.target.files[0]); e.target.value=''; };
  $('drop').onkeydown = e => {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('file').click(); }
  };
  for (const type of ['dragover','drop']) window.addEventListener(type,e=>e.preventDefault());
  $('drop').ondragover = () => $('drop').classList.add('hover');
  $('drop').ondragleave = () => $('drop').classList.remove('hover');
  $('drop').ondrop = e => {
    $('drop').ondragleave();
    const files = e.dataTransfer.files;
    if (files.length === 1) importFile(files[0]);
    else problem(Error('请一次选择一份试卷。'));
  };
  $('cancel').onclick = () => controller?.abort();
  $('parse').onclick = () => {
    const text = $('whole').value;
    if (!text.trim()) { $('whole').focus(); return problem(Error('请先粘贴试卷文字。')); }
    let extension = 'txt';
    if (/^\s*(?:\{\s*"|\[\s*[\{"])/.test(text)) {
      try { JSON.parse(text); extension = 'json'; } catch { extension = 'jsonl'; }
    }
    importFile(new File([text],'粘贴的试卷.'+extension));
  };
  function dialog(title, description, ok, onSubmit, input=false, rows=[]) {
    const d=node('dialog'), actions=node('div',null,'dialogActions');
    const cancel=node('button',input?'取消':'返回核对'), confirm=node('button',ok,'primary');
    d.setAttribute('aria-label',title);
    d.append(node('h2',title),node('p',description));
    if(rows.length) {
      const ids=rows.map(q=>q.id).join('、');
      const list=node('details');
      list.append(node('summary','本次作答题号（'+rows.length+'）'),node('p',ids));
      list.open=ids.length<=60;
      d.append(list);
    }
    const box=node('input'), hint=node('p',null,'warn');
    if(input) {
      box.type='text';
      box.id='rangeInput';
      box.placeholder='例如 1-15，21-30，F46';
      box.setAttribute('aria-label','题号范围');
      hint.hidden=true;
      d.append(box,hint);
      box.onkeydown=e=>{if(e.key==='Enter' && !e.isComposing) confirm.click();};
    }
    cancel.id='cancelDialog';
    confirm.id='confirmDialog';
    cancel.onclick=()=>d.close();
    confirm.onclick=()=>{
      try {onSubmit(box.value);d.close();}
      catch(e) {hint.hidden=false;hint.textContent=e.message;box.focus();}
    };
    d.onclose=()=>d.remove();
    actions.append(cancel,confirm);
    d.append(actions);
    document.body.append(d);
    d.showModal();
    (input?box:cancel).focus();
  }
  function confirmRun(single) {
    const rows=single?[current()]:paper.items.filter(pending);
    if(!rows.length || !rows.every(q=>q.selected)) return;
    const warnings=rows.filter(q=>!q.reviewed && hintsFor(q).length).length;
    const unreviewed=rows.filter(q=>!q.reviewed).length;
    const hidden=rows.filter(q=>!matches(q,$('filter').value)).length;
    const info=single ? '本次只提交第 '+current().id+' 题。' : '只答勾选的 '+rows.length+' 道未答题。';
    const excluded=hidden?'其中 '+hidden+' 题在当前筛选下不可见。':'';
    const warning=warnings?'有 '+warnings+' 题带拆题提示。':'';
    const reviewText=unreviewed?'确认后将本批题目标为已核对。':'';
    dialog('题干、代码和选项完整吗？',info+excluded+(window.ChoiceGuard?.summary(rows)||warning)+reviewText,
      '已核对，开始答题',()=>perform(()=>command(single?'retry':'start',{confirmed:true,index})),false,single?[]:rows);
  }
  $('library').onchange = e => {
    const uid=e.target.value;
    e.target.value=paper.uid;
    if(uid && uid!==paper.uid) perform(()=>command('open',{uid}));
  };
  $('change').onclick = () => perform(async()=>{ changing=true; history.replaceState(null,'','/paper?import=1');render(); });
  $('back').onclick = () => { changing=false;history.replaceState(null,'','/paper'); say('error',''); render(); };
  $('save').onclick = () => perform(async()=>{closeMore();note('进度已保存。');});
  $('start').onclick = () => confirmRun(false);
  $('pause').onclick = () => perform(()=>command('pause'));
  $('stopQuestion').onclick = () => {
    const target = attempt;
    if (target && !stopping) perform(()=>command('stop',{attempt:target}));
  };
  $('retry').onclick = () => confirmRun(true);
  $('clear').onclick = $('damaged').onclick = () => {
    if (!confirm(paper.damaged?'确认已另存损坏文件并清空指针？':'删除《'+paper.title+'》及其作答记录？其他试卷会保留。此操作无法撤销。')) return;
    dirty=false;
    clearTimeout(saveTimer);
    perform(async () => {
      await command('clear');
      $('whole').value='';
      if (!current()) {
        for (const id of ['question','title','number']) $(id).value='';
        for (const id of ['answer','check','oldAnswer','numbers','warning','qwarn','originalText','sharedSummary','sharedSource']) $(id).textContent='';
      }
      note('已删除本卷。');
    });
  };
  $('filter').onchange = () => {
    const filter=$('filter').value;
    const first=paper.items.findIndex(q=>matches(q,filter));
    if(first>=0 && !matches(current(),filter)) select(first);
    else { cards(); lock(); }
  };
  $('prev').onclick = () => select(adjacent(-1));
  $('next').onclick = () => select(adjacent(1));
  function changed(immediate=false) {
    epoch++;
    edits++;
    dirty=true;
    progress();
    clearTimeout(saveTimer);
    say('error','');
    // A newly inserted row or a field being replaced can be temporarily empty.
    // Don't pull the user's cursor away with a save error while they're typing.
    if (!paper.title.trim() || paper.items.some(q=>!q.q.trim() || !q.id.trim())) return;
    const autoSave=()=>flush().catch(e=>say('error',e.message || '自动保存失败，请保留页面并导出。'));
    if(immediate) autoSave();
    else saveTimer=setTimeout(autoSave,430);
  }
  function choose(fn) {
    paper.items.forEach((q,i)=>{q.selected=!!fn(q,i);});
    changed(true);
    cards();
  }
  $('bulk').title='按整卷设置勾选，包含筛选隐藏的题目';
  function range(raw) {
    const rows=paper.items;
    function locate(key) {
      const exact=rows.findIndex(q=>q.id.toUpperCase()===key.toUpperCase());
      if(exact>=0) return exact;
      const n=Number(key);
      if(/^\d+$/.test(key) && n>=1 && n<=rows.length) return n-1;
      throw Error('未找到题号 '+key+'，请检查范围。');
    }
    const parts=raw.normalize('NFKC').trim().replace(/\s*[-—–~至]\s*/g,'-').split(/[,，、;；\s]+/);
    const picked=new Set();
    for(const part of parts) {
      if (!part) continue;
      if (rows.some(q=>q.id===part)) {picked.add(locate(part));continue;}
      const [a,b,...other]=part.split('-');
      if(other.length) throw Error('请用起止题号表示每一段。');
      const start=locate(a),end=locate(b??a);
      if(start>end) throw Error('结束题号应位于开始题号之后。');
      for(let i=start;i<=end;i++) picked.add(i);
    }
    if(!picked.size) throw Error('请输入要勾选的题号。');
    choose((q,i)=>picked.has(i));
  }
  $('bulk').onchange=e=>{
    const key=e.target.value;
    e.target.value='';
    if(key==='range') dialog('按题号选择','替换整卷勾选。可用原题号，找不到数字题号时按卷面顺序选择。多个范围用逗号隔开。','应用范围',range,true);
    else if(key==='all') choose(()=>true);
    else if(key==='none') choose(()=>false);
    else if(key==='invert') choose(q=>!q.selected);
    else if(key) choose(q=>key==='todo'?q.status==='pending':matches(q,key));
  };
  function selectedPrefix() {
    const field=$('question'), {value,selectionStart:start,selectionEnd:end}=field;
    if (!editing || start===end) return '';
    // Preserve leading indentation even when the selection starts at the first token.
    const stop=value.slice(0,end).replace(/(?:\n[ \t]*)+$/,'').length;
    const prefix=value.slice(0,stop+value.slice(stop).match(/^[ \t]*/)[0].length);
    if (value.slice(0,start).trim() || !value.startsWith(prefix+'\n') || !value.slice(prefix.length).trim()) {
      throw Error('请从题面开头按整行选中共用部分，保留后面的小问。也可取消选区后直接粘贴。');
    }
    return prefix;
  }
  function openShared() {
    const {first,last,code}=sharedGroup(), selected=code ? '' : selectedPrefix();
    document.body.append($('sharedTemplate').content.cloneNode(true));
    const d=$('sharedDialog'), text=$('sharedText'), from=$('sharedFrom'), to=$('sharedTo');
    const apply=$('sharedApply'), remove=$('sharedRemove');
    const group=spanLabel(first,last);
    $('sharedHelp').textContent=code
      ? '当前适用 '+group+'。调整范围会把未包含的原组小题移出。'
      : selected ? '已取出选中的开头。请核对材料和适用题号。'
      : '粘贴共用材料，或先在「编辑题面」中从开头整行选中。每道小题会独立带上这段材料。';
    text.value=code || selected;
    paper.items.forEach((row,i)=>{
      from.add(new Option(row.id,i));
      to.add(new Option(row.id,i));
    });
    from.value=first;
    to.value=last;
    remove.hidden=!code;
    const inGroup=i=>i>=first && i<=last;
    // A line-level match with changed indentation is ambiguous. Warn rather than
    // rewriting code whose whitespace may be significant.
    const asLines=s=>'\n'+s.split('\n').map(line=>line.trim()).filter(Boolean).join('\n')+'\n';
    // Prepare one detached snapshot. Only an accepted save may replace the live rows.
    function plan(clear) {
      const a=Number(from.value), b=Number(to.value);
      if (a>b) throw Error('起始题号不能在结束题号之后。');
      if (clear && (!code || !inGroup(a) || !inGroup(b))) throw Error('只能移除当前组内的共用代码。');
      if (!clear && code && (a>last || b<first)) throw Error('新范围须包含本组至少一题。请到其他组单独添加。');
      const material=clear ? '' : text.value.replace(/^\n+|\n+$/g,'');
      if (!clear && !material.trim()) throw Error('请先填写共用材料。');
      const n=material.split('\n').length, draft=payload(), removed=[];
      const signatures=[...new Set([material,code,selected].filter(s=>s.trim()).map(asLines))];
      let changed=0, archived=0;
      draft.items.forEach((row,i)=>{
        const target=i>=a && i<=b;
        if (!target && (clear || !code || !inGroup(i))) return;
        const old=pieces(row);
        if (old.code && !inGroup(i) && old.code!==material) {
          throw Error('第 '+row.id+' 题有另一组共用代码，请缩小范围或先在该组核对。');
        }
        let body=old.body;
        if (clear || !target) {
          removed.push(row.id);
          delete row.shared_lines;
        } else {
          const prefix=i===index && selected ? selected : material;
          if (!old.code && body.startsWith(prefix+'\n')) body=body.slice(prefix.length+1);
          if (!body.trim()) throw Error('第 '+row.id+' 题缺少独立的小问。');
          const content=asLines(body);
          if (signatures.some(signature=>content.includes(signature))) {
            throw Error('第 '+row.id+' 题中已有相同材料，请先检查题面，避免重复。');
          }
          row.shared_lines=n;
          body=material+'\n'+body;
        }
        if (row.q!==body) {
          changed++;
          if (paper.items[i].result) archived++;
          row.q=body;
          row.reviewed=false;
        }
      });
      const lines=[];
      if (!clear) lines.push('应用到 '+spanLabel(a,b)+'，共 '+(b-a+1)+' 题，包含未勾选和筛选隐藏的题。');
      if (removed.length) lines.push('从 '+removed.join('、')+' 移除原共用代码，保留各题的小问和选项。');
      lines.push('题面变动 '+changed+' 题'+(archived?'，原回答转入历史 '+archived+' 题':'')+'。保存后不自动答题。');
      return {draft,summary:lines.join('\n')};
    }
    function preview() {
      say('sharedError','');
      remove.disabled=!code || Number(from.value)>Number(to.value) || !inGroup(Number(from.value)) || !inGroup(Number(to.value));
      try {
        say('sharedPreview',plan(false).summary);
        apply.disabled=false;
      } catch(e) {
        say('sharedPreview',e.message);
        apply.disabled=true;
      }
    }
    function submit(clear) {
      if (busy) return;
      perform(async()=>{
        const controls=d.querySelectorAll('button,textarea,select');
        try {
          const {draft,summary}=plan(clear);
          if (!confirm(summary+'\n确认保存吗？')) return;
          for (const el of controls) el.disabled=true;
          await command('save',{paper:draft});
          editMode(false);
          d.close();
          note('共用代码已保存。请核对小问后再答题。');
        } catch(e) {
          for (const el of controls) el.disabled=false;
          preview();
          say('sharedError',e.message);
        }
      });
    }
    text.oninput=from.onchange=to.onchange=preview;
    apply.onclick=()=>submit(false);
    remove.onclick=()=>submit(true);
    $('sharedCancel').onclick=()=>{ if (!busy) d.close(); };
    d.oncancel=e=>{ if (busy) e.preventDefault(); };
    d.onclose=()=>d.remove();
    preview();
    d.showModal();
  }
  $('sharedCode').onclick=()=>perform(openShared);
  function edit(row, changes) {
    if ('q' in changes && row.shared_lines) {
      const {code}=pieces(row);
      if (!code || !changes.q.startsWith(code+'\n') || !changes.q.slice(code.length+1).trim()) {
        delete row.shared_lines;
        note('本题已单独修改，其他题保留原代码。如需批量修改，请使用「共用代码」。');
      }
    }
    if (row.result) {
      note('题面已修改，原回答保留在历史中。');
      (row.history??=[]).push({q:row.q,kind:row.kind,result:row.result});
      row.previous=row.result;
      delete row.result;
    }
    Object.assign(row,changes);
    $('last').open = false;
    row.reviewed=$('reviewed').checked=false;
    row.status='pending';
    changed();
    showResult();
    cards();
  }
  $('title').oninput = e => { paper.title=e.target.value; changed(); };
  $('verify').onchange = e => { paper.settings.auto_check=e.target.checked; changed(true); };
  $('rag').onchange = e => { paper.settings.grounded=e.target.checked; changed(true); };
  $('number').oninput = e => { current().id=e.target.value; changed(); cards(); showResult(); };
  $('kind').onchange = e => edit(current(),{kind:e.target.value});
  $('question').oninput = e => edit(current(),{q:e.target.value});
  $('reviewed').onchange = e => { current().reviewed=e.target.checked; changed(true); cards(); };
  $('flag').onchange = e => {
    const q = current(), flag = e.target.checked;
    if (!running) { q.flag=flag; changed(true); cards(); }
    else perform(async () => {
      try { await command('mark',{key:q.key,flag}); }
      finally { $('flag').checked = !!current()?.flag; }
    });
  };
  function insert(text,shared_lines) {
    const ids = new Set(paper.items.map(q=>q.id));
    let n = index+2;
    while (ids.has(String(n))) n++;
    paper.items.splice(index+1,0,{id:String(n),kind:'自动',q:text,shared_lines,warnings:[],status:'pending',flag:false,reviewed:false,selected:current().selected});
    changed();
    $('filter').value='all';
    select(index+1);
    editMode(true);
    $('question').focus();
  }
  $('insert').onclick = () => insert('');
  $('split').onclick = () => {
    const pos = $('question').selectionStart, q = current().q;
    const left=q.slice(0,pos).trimEnd(), right=q.slice(pos).replace(/^\s*\n/,'');
    if (!left || !right.trim()) return problem(Error('请先在题面中把光标放在两道题之间。'));
    const {code}=pieces(current());
    if (code && !left.slice(code.length+1).trim()) return problem(Error('请在共用代码之后的两道小问之间拆分。'));
    say('error','');
    edit(current(),{q:left});
    const addCode=code && !right.startsWith(code+'\n');
    insert(addCode ? code+'\n'+right : right,current().shared_lines);
  };
  $('merge').onclick = () => {
    const next=paper.items[index+1], row=current();
    if (next && pieces(next).code && pieces(next).code!==pieces(row).code) return problem(Error('下一题使用不同的共用代码，请先核对两题的适用范围。'));
    if (!next || ((next.result || row.result) && !confirm('合并后需要重新核对，下一题的单独记录将移除，继续吗？'))) return;
    paper.items.splice(index+1,1);
    edit(row,{q:row.q+'\n'+pieces(next).body,flag:row.flag || next.flag,selected:row.selected||next.selected,warnings:[...row.warnings,...next.warnings]});
    select(index);
    editMode(true);
  };
  $('remove').onclick = () => {
    if (!confirm('删除第 '+current().id+' 题和它的回答？')) return;
    paper.items.splice(index,1);
    changed();
    select(Math.min(index,paper.items.length-1));
  };

  function download(ext,mime,text) {
    const url = URL.createObjectURL(new Blob([text],{type:mime}));
    const a = document.createElement('a');
    a.href = url;
    a.download = paper.title.replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_') + '-作答.'+ext;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  function cell(value) {
    let s = String(value??'');
    if (/^\s*[=+\-@＝＋－＠]|^[\t\r\n]/.test(s)) s = "'"+s;
    return '"' + s.replace(/"/g,'""') + '"';
  }
  $('csv').onclick = () => {
    const data = [['题号','题型','勾选作答','已核对','状态','回答','待复核','手动标记','耗时（秒）','上下文','后端','验算状态','原始输出','验算前','提示','题面']];
    for (const q of paper.items) {
      const r=q.result||{};
      data.push([q.id,q.kind,q.selected?'是':'否',q.reviewed?'是':'否',labels[q.status],r.answer,review(q)?'是':'否',q.flag?'是':'否',r.seconds,r.ctx,r.backend,
        r.check,r.raw,r.original,[...q.warnings,r.warning,r.detail].filter(Boolean).join('\n'),q.q]);
    }
    download('csv','text/csv;charset=utf-8','\ufeff'+data.map(line=>line.map(cell).join(',')).join('\r\n'));
  };
  $('json').onclick = () => download('json','application/json;charset=utf-8',JSON.stringify(paper,null,2));
  $('copy').onclick = async () => {
    const text = paper.items.map(q => q.id + '  ' + (q.result?.answer || '['+labels[q.status]+']') +
      (review(q) ? '  ※待复核' : '')).join('\n');
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const box = document.createElement('textarea');
      box.value = text;
      document.body.append(box);
      box.select();
      try {
        if (!document.execCommand('copy')) throw Error();
      } catch {
        return problem(Error('浏览器未允许复制，请使用导出按钮。'));
      } finally { box.remove(); }
    }
    note('已按原顺序复制全部题号与回答，未完成题已注明。');
  };
  window.addEventListener('beforeunload',e => {
    if (dirty) { flush().catch(()=>{});e.preventDefault(); e.returnValue=''; }
  });
  window.addEventListener('focus', () => { if (!busy && !running) machine().catch(problem); });
  lock();
  machine().catch(problem);
  poll();
})();
