(() => {
  function showLink() {
    const nav = document.querySelector('.easyNav');
    if (!nav || document.getElementById('paperOpen')) return;
    const link = document.createElement('a');
    link.id = 'paperOpen';
    link.href = '/paper?import=1';
    link.textContent = '上传电子卷';
    link.target = '_blank';
    link.rel = 'noopener';
    link.title = '在新标签页上传整卷或打开已保存的试卷，保留当前单题';
    link.style.cssText = 'display:inline-flex;white-space:nowrap;align-items:center;color:#b2f5df;border:1px solid #6bb4ac88;padding:5px 10px;border-radius:8px;font-size:15px;font-weight:600;text-decoration:none';
    nav.style.flexWrap = 'wrap';
    nav.prepend(link);
  }
  // The existing navigation is mounted by an earlier window listener.
  window.addEventListener('DOMContentLoaded', showLink, {once:true});
  if (document.querySelector('.easyNav')) showLink();
})();
