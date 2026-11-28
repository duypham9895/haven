'use strict';
(() => {
  const paths = {
    grid:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    people:'<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2M16 5a3 3 0 0 1 0 6m1 3a5 5 0 0 1 4 5"/>',
    book:'<path d="M5 4h13a1 1 0 0 1 1 1v15H6a3 3 0 0 1-3-3V7a3 3 0 0 1 2-3Zm-2 13a3 3 0 0 1 3-3h13M8 5v8"/>',
    film:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 5v14m10-14v14M3 9h4m10 0h4M3 15h4m10 0h4"/>',
    heart:'<path d="M20.8 5.8a5.4 5.4 0 0 0-7.7 0L12 7l-1.1-1.2a5.4 5.4 0 0 0-7.7 7.6L12 22l8.8-8.6a5.4 5.4 0 0 0 0-7.6Z"/>',
    wallet:'<path d="M20 7V5a2 2 0 0 0-2-2L5 6a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h15V8H5m15 4h-5v5h5"/><circle cx="17" cy="14.5" r=".5"/>',
    pin:'<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2.3"/>',
    data:'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v13c0 4 16 4 16 0V5M4 11c0 4 16 4 16 0"/>',
    plus:'<path d="M12 5v14M5 12h14"/>', arrow:'<path d="M4 12h15m-6-6 6 6-6 6"/>',
    chevron:'<path d="m7 10 5 5 5-5"/>',right:'<path d="m9 6 6 6-6 6"/>',
    calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18"/>',
    chart:'<path d="M4 3v17h17M8 15v-4m5 4V7m5 8v-6"/>',
    layers:'<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 10 9 5 9-5m-18 5 9 5 9-5"/>',
    clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
    search:'<circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/>',
    check:'<path d="m4 12 5 5L20 6"/>', close:'<path d="m6 6 12 12M18 6 6 18"/>',
    external:'<path d="M13 4h7v7m-1-6-9 9m0-8H5v14h14v-5"/>',
    filter:'<path d="M3 5h18l-7 8v6l-4 2v-8Z"/>',back:'<path d="M20 12H4m6-6-6 6 6 6"/>',
    info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v.1"/>',
    receipt:'<path d="M5 3h14v18l-3-2-4 2-4-2-3 2V3Zm3 5h8m-8 4h8"/>'
  };
  const aliases={users:'people',user:'people',home:'grid',family:'people',map:'pin',location:'pin','map-pin':'pin',folder:'book','arrow-right':'arrow','arrow-left':'back','chevron-right':'right','chevron-down':'chevron','external-link':'external',x:'close',list:'book'};
  const main=document.querySelector('#main');
  let toastTimer, lastRoute='', lastCaseVisit=null, pendingFocus=false, sourceRequest=null;
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const icon=(name,size=18)=>'<svg aria-hidden="true" width="'+Number(size)+'" height="'+Number(size)+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'+(paths[name]||paths[aliases[name]]||paths.book)+'</svg>';
  const number=new Intl.NumberFormat('vi-VN');
  const money=n=>number.format(n||0)+' ₫';
  const day=v=>{const d=String(v||'').slice(0,10).split('-');return d.length===3?d.reverse().join('/'):'Chưa rõ';};
  const toast=message=>{const n=document.querySelector('#toast');n.textContent=message;n.classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>n.classList.remove('show'),4200);};
  const route=()=>location.hash.slice(1)||'overview';
  function go(path, state = null) {
    if (route() !== path) history.pushState(state, '', '#'+path);
    render();
  }
  function openCase(id) {
    go('case/'+encodeURIComponent(id), {origin:route(), offset:window.scrollY, caseId:id});
  }
  function backFromCase() {
    if (['cases','ledger'].includes(history.state?.origin)) history.back();
    else go('cases');
  }
  function focusKey(element) {
    if (!main.contains(element) || element === main) return '';
    const key = [...element.attributes].find(a => a.name.startsWith('data-') || a.name === 'name');
    if (key) return element.localName + '[' + key.name + (key.value ? '=' + CSS.escape(key.value) : '') + ']';
    if (element.matches('[type="submit"]')) return '[type="submit"]';
    return '';
  }
  function render(){
    const current=route(), detail=current.startsWith('case/');
    const previousFocus = document.activeElement;
    const wasInMain = main.contains(previousFocus);
    const key = focusKey(previousFocus);
    const previousVisit = lastCaseVisit;
    const tab=detail||current==='cases'?'cases':current==='ledger'?'ledger':'overview';
    const tabs=[['overview','grid','Tổng quan'],['cases','people','Hoàn cảnh'],['ledger','book','Sổ của tôi']];
    document.querySelector('#nav').innerHTML=tabs.map(([id,i,label])=>'<a href="#'+id+'" '+(id===tab?'aria-current="page"':'')+'>'+icon(i,16)+label+'</a>').join('');
    const local=UI.mode==='local';
    document.querySelector('#mode-open').disabled=false;
    document.querySelector('#mode-open').innerHTML=icon('data',15)+(local?'Danh mục trên máy':'Dữ liệu mẫu')+icon('chevron',14);
    document.querySelector('#foot-mode').textContent=local?'Danh mục trên máy · Sổ thử trong trình duyệt':'Bản thử nghiệm · Dữ liệu giả lập';
    const id=detail?current.slice(5):'';
    let caseId; try{caseId=decodeURIComponent(id);}catch{caseId='';}
    main.innerHTML=detail?Cases.detail(caseId):tab==='cases'?Cases.render():tab==='ledger'?Ledger.render():Overview.render();
    if(detail||tab==='cases')Cases.bind(main);
    Ledger.bind(main);
    if(tab==='overview')Overview.bind(main);
    document.title=(main.querySelector('h1')?.textContent||'Sổ đồng hành')+' · Mái ấm gia đình Việt';
    if(current!==lastRoute){
      const restore = lastRoute.startsWith('case/') && current === previousVisit?.origin;
      if(pendingFocus)main.focus({preventScroll:true});
      window.scrollTo(0,restore ? previousVisit.offset : 0);
      if (restore) {
        const attr = current === 'ledger' ? 'data-id' : 'data-cc-open';
        main.querySelector('button['+attr+'="'+CSS.escape(previousVisit.caseId)+'"]')?.focus({preventScroll:true});
      }
    } else if (wasInMain) {
      let next = null;
      if (key && !key.endsWith('=]')) next = main.querySelector(key);
      (next || main).focus({preventScroll:true});
    }
    lastCaseVisit = detail ? history.state : null;
    lastRoute=current; pendingFocus=true;
  }
  window.UI={esc,icon,money,day,toast,go,openCase,backFromCase,render,cases:[],mode:null,asOf:null};
  function apply(data){
    UI.cases=data.cases;UI.mode=data.mode;UI.asOf=data.asOf;
    Cases.reset(); Ledger.init(UI.mode); render();
  }
  const source=document.querySelector('#source-dialog'), status=document.querySelector('#source-status');
  document.querySelector('#mode-open').addEventListener('click',()=>{status.textContent='';source.showModal();});
  document.querySelector('#source-close').addEventListener('click',()=>source.close());
  function setSourceUrl(mode) {
    const url = new URL(location.href);
    if (mode === 'local') url.searchParams.set('data', 'local');
    else url.searchParams.delete('data');
    url.hash = 'overview';
    history.pushState(null, '', url);
  }
  function isLocalServer() {
    return location.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(location.hostname);
  }
  async function loadLocal(signal = AbortSignal.timeout(8000)) {
    const response = await fetch('/catalog.json', {cache:'no-store', signal});
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (data.mode !== 'local' || !Array.isArray(data.cases) || !data.cases.length) throw new Error();
    return data;
  }
  source.addEventListener('close', () => { sourceRequest?.abort(); sourceRequest = null; });
  source.addEventListener('click', async event => {
    const choice = event.target.closest('[data-mode]');
    if (!choice || sourceRequest) return;
    const mode = choice.dataset.mode;
    if (mode === UI.mode) { source.close(); return; }
    if (mode === 'local' && !isLocalServer()) {
      status.textContent = 'Để mở danh mục thật, chạy máy chủ cục bộ theo hướng dẫn của prototype.';
      return;
    }
    const request = new AbortController();
    sourceRequest = request;
    const timer = setTimeout(() => request.abort(), 8000);
    status.textContent = 'Đang đọc danh mục trên máy…';
    try {
      const data = mode === 'local' ? await loadLocal(request.signal) : window.MAIAM_DEMO;
      if (!source.open || sourceRequest !== request) return;
      setSourceUrl(mode);
      apply(data);
      source.close();
      toast(mode === 'local' ? 'Đã mở danh mục trên máy.' : 'Đã mở dữ liệu mẫu.');
    } catch {
      status.textContent = 'Chưa đọc được danh mục. Kiểm tra máy chủ cục bộ và bản đồng bộ rồi thử lại.';
    } finally { clearTimeout(timer); if (sourceRequest === request) sourceRequest = null; }
  });
  async function start() {
    const requested = new URLSearchParams(location.search).get('data');
    if (requested === 'local' && isLocalServer()) {
      document.getElementById('mode-open').disabled = true;
      main.innerHTML = '<p role="status">Đang đọc danh mục trên máy…</p>';
      try { apply(await loadLocal()); }
      catch {
        document.getElementById('mode-open').disabled = false;
        document.getElementById('mode-open').textContent = 'Chọn nguồn dữ liệu';
        main.innerHTML = '<section class="panel dialog-pad"><h1>Chưa đọc được danh mục</h1><p>Kiểm tra máy chủ cục bộ và bản đồng bộ trên máy.</p><button id="retry-local" class="btn">Thử lại</button> <button id="use-demo" class="btn">Mở dữ liệu mẫu</button></section>';
        document.getElementById('retry-local').onclick = start;
        document.getElementById('use-demo').onclick = () => { setSourceUrl('demo'); apply(window.MAIAM_DEMO); go('overview'); };
        return;
      }
    } else apply(window.MAIAM_DEMO);
  }
  window.addEventListener('popstate', () => {
    const mode = new URLSearchParams(location.search).get('data') === 'local' && isLocalServer() ? 'local' : 'demo';
    if (UI.mode && UI.mode !== mode) location.reload();
  });
  window.addEventListener('hashchange', () => { if (UI.cases.length) render(); });
  start();
})();
