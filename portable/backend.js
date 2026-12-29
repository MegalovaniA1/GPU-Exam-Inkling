// Display the backend actually selected by this process; a failed driver may change it.
window.addEventListener('load',()=>{
  const mount=()=>{
    const release=document.getElementById('ram-release');
    if(!release?.closest('.easySettings')||document.getElementById('portable-backend'))return;
    const badge=document.createElement('span');
    badge.id='portable-backend';
    badge.setAttribute('role','status');
    badge.style.cssText='font-weight:600;color:#10645e;white-space:nowrap';
    release.before(badge);
    async function refresh(){
      try{
        const res=await fetch('/api/home',{cache:'no-store'});
        if(!res.ok)throw Error();
        const info=await res.json();
        const label=({cuda:'CUDA',cpu:'CPU',metal:'Metal'})[info.backend];
        badge.textContent=label?'后端 '+label:'';
        badge.title=info.backend_notice||(info.running?'模型已加载':'已选推理后端，模型按需加载');
      }catch{badge.textContent='后端待确认'}
    }
    const submit=document.getElementById('askBtn');
    for(const b of [submit,release]){
      if(b)new MutationObserver(()=>{if(!b.disabled)refresh()}).observe(b,{attributes:true,attributeFilter:['disabled']});
    }
    window.addEventListener('focus',refresh);
    refresh();
  };
  setTimeout(mount,30);
},{once:true});
