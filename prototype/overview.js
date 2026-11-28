/* Overview charts are generated from the active catalog and use the catalog filters. */
(() => {
  'use strict';
  let ranking = 'province';
  const UNKNOWN = '__unknown';
  const fmt = n => new Intl.NumberFormat('vi-VN').format(n);
  const esc = v => UI.esc(v);
  const icon = (name, size) => UI.icon(name, size);
  function counts(rows, key) {
    const result = new Map();
    for (const row of rows) {
      const value = key === 'year' ? row.date?.slice(0, 4) : row[key];
      result.set(value || UNKNOWN, (result.get(value || UNKNOWN) || 0) + 1);
    }
    return result;
  }
  function filterButton(key, value) {
    return 'data-filter-key="' + key + '" data-filter-value="' + esc(value) + '"';
  }
  function stat(symbol, tone, label, value, suffix, action, title) {
    return `<button class="ov-stat panel ${tone}" ${action} title="${esc(title)}">
      <span class="stat-head"><span class="stat-symbol">${icon(symbol,18)}</span><span>${label}</span></span>
      <span class="stat-foot"><strong>${value}</strong><span class="stat-unit">${suffix}</span></span>
    </button>`;
  }
  function yearsChart(rows) {
    const data = counts(rows, 'year');
    const years = [...data.keys()].filter(x => x !== UNKNOWN).sort();
    const max = Math.max(1, ...years.map(x => data.get(x)));
    const step = Math.max(1, Math.ceil(max / 4 / 10) * 10);
    const cap = step * 4;
    const labels = [4,3,2,1,0].map(i => '<span>' + fmt(step*i) + '</span>').join('');
    const bars = years.map((year, i) => `<button class="year-col ${i===years.length-1?'year-last':''}"
      ${filterButton('year',year)} aria-label="Năm ${year}, ${data.get(year)} hồ sơ">
      <span class="year-fill" style="height:${100*data.get(year)/cap}%"><b>${fmt(data.get(year))}</b></span><span class="year-label">${year}</span></button>`).join('');
    return `<section class="panel ov-chart"><div class="chart-head"><div><span class="overline">Theo thời gian</span><h2>Hồ sơ theo năm đăng</h2></div>
      <span class="legend"><i></i> Số hồ sơ</span></div>
      <div class="plot" role="group" aria-label="Chọn năm để mở danh sách"><div class="ticks">${labels}</div>
      <div class="plot-inner"><div class="gridlines" aria-hidden="true">${'<i></i>'.repeat(5)}</div><div class="year-bars">${bars||'Chưa có ngày đăng'}</div></div></div>
      <button class="chart-note" ${filterButton('year',UNKNOWN)}>${icon('calendar',15)} Chưa rõ ngày đăng <b>${fmt(data.get(UNKNOWN)||0)} hồ sơ</b> ${icon('right',15)}</button></section>`;
  }
  function rankedChart(rows) {
    const data = counts(rows, ranking);
    const entries = [...data].filter(([k]) => k !== UNKNOWN).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0],'vi')).slice(0,4);
    const max=entries[0]?.[1]||1;
    const list=entries.map(([name,n])=>`<button class="rank" ${filterButton(ranking,name)} aria-label="${esc(name)}, ${n} hồ sơ">
      <span>${esc(name)}</span><b>${fmt(n)}</b><i><em style="width:${100*n/max}%"></em></i></button>`).join('');
    const label=ranking==='province'?'tỉnh':'nhóm';
    return `<section class="panel ov-chart ov-ranking"><div class="chart-head"><div><span class="overline">4 ${label} nhiều hồ sơ nhất</span><h2>Phân bố hồ sơ</h2></div>
      <div class="switch" role="group" aria-label="Phân bố theo"><button data-rank="province" aria-pressed="${ranking==='province'}">Tỉnh</button><button data-rank="group" aria-pressed="${ranking==='group'}">Nhóm</button></div></div>
      <div class="rank-list">${list||'Chưa có dữ liệu'}</div>
      <button class="chart-note" ${filterButton(ranking,UNKNOWN)}>${icon(ranking==='province'?'pin':'layers',15)} Chưa rõ ${label} <b>${fmt(data.get(UNKNOWN)||0)} hồ sơ</b> ${icon('right',15)}</button></section>`;
  }
  function render() {
    const rows=UI.cases.filter(r=>r.status==='active');
    const gifts=Ledger.active();
    const amount=gifts.reduce((s,r)=>s+r.amount,0);
    const supported=new Set(gifts.map(r=>r.caseId)).size;
    const asOf = new Date(UI.asOf);
    const stamp = Number.isFinite(asOf.getTime()) ? new Intl.DateTimeFormat('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}).format(asOf) : 'Chưa rõ';
    const old = UI.mode==='local' && Date.now()-asOf.getTime()>3*86400000;
    return `<section class="overview"><div class="ov-cover">
       <div class="cover-art" aria-hidden="true"></div><div class="cover-copy"><span class="overline">Mái ấm gia đình Việt</span>
       <h1>Sổ đồng hành</h1><p>Tra cứu hoàn cảnh và nhìn lại những khoản bạn đã góp.</p>
       <div class="cover-actions"><button class="btn btn-primary" data-lg-action="create">${icon('plus',17)} Ghi khoản đã góp</button>
       <a class="cover-link" href="#cases">Tra hồ sơ ${icon('arrow',16)}</a></div></div></div>
       <div class="ov-section-head"><h2>Tổng quan</h2><span>${icon('clock',15)} ${UI.mode==='demo'?'Bản mẫu':'Đồng bộ'} · ${esc(stamp)}</span></div>
       ${old?'<p class="stale">Danh mục đã hơn 3 ngày chưa cập nhật. Bạn vẫn có thể tra sổ.</p>':''}
       ${Ledger.problem()?'<p class="stale" role="alert">'+esc(Ledger.problem())+'</p>':''}<div class="ov-stats">
       ${stat('people','pine','Hoàn cảnh',fmt(rows.length),'hồ sơ','data-open-list','Mở danh mục hoạt động')}
       ${stat('film','ochre','Tập phát sóng',fmt(new Set(rows.map(r=>r.episode).filter(v=>v!=null)).size),'tập','data-open-episodes','Mở bộ lọc theo tập')}
       ${stat('wallet','clay','Tổng đã ghi',Ledger.problem()?'—':fmt(amount),'₫','data-open-ledger','Xem các khoản trong sổ thử')}
       ${stat('heart','leaf','Hồ sơ đã góp',Ledger.problem()?'—':fmt(supported),'hồ sơ','data-open-given','Xem các hồ sơ đã ghi khoản góp')}
       </div><div class="ov-charts">${yearsChart(rows)}${rankedChart(rows)}</div>
       <div class="ov-resume panel"><span class="resume-icon">${icon('book',23)}</span><div><h2>Sổ của tôi</h2><p>${Ledger.problem()?'Chưa đọc được sổ thử.':fmt(gifts.length)+' lượt góp đã ghi trong sổ thử.'}</p></div><a class="btn btn-quiet" href="#ledger">Mở sổ ${icon('arrow',16)}</a></div></section>`;
  }
  function bind(root) {
    root.querySelectorAll('[data-filter-key]').forEach(button => button.onclick=()=>{
      Cases.setFilters({[button.dataset.filterKey]:button.dataset.filterValue});UI.go('cases');
    });
    root.querySelectorAll('[data-rank]').forEach(button => button.onclick=()=>{
      ranking=button.dataset.rank;UI.render();document.querySelector('[data-rank="'+ranking+'"]')?.focus({preventScroll:true});
    });
    root.querySelector('[data-open-list]').onclick=()=>{Cases.reset();UI.go('cases');};
    root.querySelector('[data-open-episodes]').onclick=()=>{Cases.reset();UI.go('cases');requestAnimationFrame(()=>{
      const field=document.querySelector('[data-cc-filter="episode"]');
      if(field){field.closest('details').open=true;field.focus();}
    });};
    root.querySelector('[data-open-ledger]').onclick=()=>UI.go('ledger');
    root.querySelector('[data-open-given]').onclick=()=>{Cases.setFilters({given:'yes',status:'all'});UI.go('cases');};
  }
  window.Overview={render,bind};
})();
