/* Catalog and case detail views. The case ID is the ledger join key. */
(() => {
  'use strict';
  const UNKNOWN = '__unknown';
  const PAGE_SIZE = 12;
  const emptyFilters = {
    q: '', year: '', province: '', group: '', episode: '', given: '',
    review: false, status: 'active'
  };
  let filters = { ...emptyFilters };
  let page = 1;
  let advanced = false;
  const collator = new Intl.Collator('vi', { numeric: true, sensitivity: 'base' });

  const esc = value => UI.esc(String(value ?? ''));
  const text = value => String(value ?? '').trim();
  const fold = value => text(value).normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[đĐ]/g, 'd').toLowerCase();
  const sourceYear = record => text(record.date).slice(0, 4);
  const episodeLabel = record => record.episode == null ? 'Chưa rõ tập' : 'Tập ' + record.episode;
  const dateLabel = iso => iso ? UI.day(iso) : 'Chưa rõ ngày';
  const isActive = record => record.status === 'active';
  const yearOrder = (a, b) => collator.compare(b, a);
  const viNumber = number => number.toLocaleString('vi-VN');

  function reset() {
    filters = { ...emptyFilters };
    page = 1;
    advanced = false;
  }

  function setFilters(next = {}) {
    reset();
    for (const key of Object.keys(emptyFilters)) {
      if (!(key in next)) continue;
      filters[key] = key === 'review' ? (next[key] === true || next[key] === 'true') : text(next[key]);
    }
    if (!['active', 'vanished', 'all'].includes(filters.status)) filters.status = 'active';
    advanced = Boolean(filters.year || filters.episode || filters.review || filters.status !== 'active');
  }

  function giftStats() {
    const stats = new Map();
    for (const entry of Ledger.active()) {
      const current = stats.get(entry.caseId) || { count: 0, amount: 0, latest: '' };
      current.count += 1;
      current.amount += entry.amount;
      if (entry.date > current.latest) current.latest = entry.date;
      stats.set(entry.caseId, current);
    }
    return stats;
  }

  function options(key, getValue, compare = collator.compare) {
    const choices = [...new Set(UI.cases.map(getValue).map(text).filter(Boolean))].sort(compare);
    choices.push(UNKNOWN);
    return choices.map(value => {
      const title = value === UNKNOWN ? 'Chưa rõ' : key === 'episode' ? 'Tập ' + value : value;
      return '<option value="' + esc(value) + '"' + (filters[key] === value ? ' selected' : '') + '>' + esc(title) + '</option>';
    }).join('');
  }

  function select(key, title, entries, all = 'Tất cả') {
    return `<label class="cc-field"><span>${title}</span>
      <select data-cc-filter="${key}">${all ? '<option value="">' + all + '</option>' : ''}${entries}</select></label>`;
  }

  function fixed(key, values) {
    return Object.entries(values).map(([value, label]) =>
      '<option value="' + value + '"' + (filters[key] === value ? ' selected' : '') + '>' + label + '</option>').join('');
  }

  function filterRows(stats) {
    const query = fold(filters.q);
    return UI.cases.filter(record => {
      if (filters.status !== 'all' && record.status !== filters.status) return false;
      if (filters.review && !record.review) return false;
      const gotGift = stats.has(record.id);
      if ((filters.given === 'yes' && !gotGift) || (filters.given === 'no' && gotGift)) return false;
      const dims = { province: record.province, group: record.group, year: sourceYear(record), episode: record.episode };
      for (const [key, value] of Object.entries(dims)) {
        if (filters[key] && (text(value) || UNKNOWN) !== filters[key]) return false;
      }
      return !query || [record.name, record.id].some(v => fold(v).includes(query));
    }).sort((a, b) => text(b.date).localeCompare(text(a.date)) || collator.compare(a.name, b.name) || collator.compare(a.id, b.id));
  }

  function hasFilters() {
    return Object.entries(emptyFilters).some(([key, value]) => filters[key] !== value);
  }

  function resultMarkup() {
    const stats = giftStats();
    if (Ledger.problem() && filters.given) return '<div class="cc-empty" role="alert">Chưa đọc được sổ để lọc theo khoản góp. <button data-cc-reset class="cc-link">Xóa bộ lọc</button></div>';
    const rows = filterRows(stats);
    const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
    page = Math.max(1, Math.min(page, pages));
    const offset = (page - 1) * PAGE_SIZE;
    const resetBtn = hasFilters() ? '<button class="cc-link" type="button" data-cc-reset>Xóa bộ lọc</button>' : '';
    const heading = `<div class="cc-result-title"><strong role="status">${viNumber(rows.length)} hồ sơ</strong>${resetBtn}</div>`;
    if (!rows.length) {
      return heading + '<div class="cc-empty"><strong>Chưa tìm thấy hồ sơ</strong><p>Thử đổi từ khóa hoặc nới bộ lọc.</p></div>';
    }
    const body = rows.slice(offset, offset + PAGE_SIZE).map(record => {
      const gift = stats.get(record.id);
      const name = esc(record.name);
      const code = esc(record.id);
      return `<tr><th scope="row"><button type="button" class="cc-person" data-cc-open="${code}">${name}</button>
        <small>${esc(episodeLabel(record))} · Mã ${code}</small></th>
        <td class="cc-location"><span>${esc(record.province || 'Chưa rõ tỉnh')}</span><small>${esc(record.group || 'Chưa rõ nhóm')}</small></td>
        <td class="cc-date">${esc(dateLabel(record.date))}${record.review ? '<small class="cc-caution">Cần đối chiếu</small>' : ''}${isActive(record) ? '' : '<small>Đã lưu trữ</small>'}</td>
        <td class="cc-amount">${Ledger.problem() ? '<span>Sổ chưa đọc được</span>' : gift ? '<strong>' + esc(UI.money(gift.amount)) + '</strong><small>' + gift.count + ' lượt</small>' : '<span>Chưa ghi nhận</span>'}</td>
      </tr>`;
    }).join('');
    return `${heading}<table class="cc-table" aria-label="Danh sách hoàn cảnh"><thead><tr>
      <th scope="col">Hoàn cảnh</th><th scope="col" class="cc-location">Địa phương / nhóm</th>
      <th scope="col" class="cc-date">Ngày nguồn</th><th scope="col" class="cc-amount">Đã góp</th>
      </tr></thead><tbody>${body}</tbody></table>
      <nav class="cc-pages" aria-label="Phân trang hồ sơ"><span>${offset + 1}–${Math.min(offset + PAGE_SIZE, rows.length)} / ${rows.length} hồ sơ</span>
      <div><button type="button" data-cc-page="-1" ${page <= 1 ? 'disabled' : ''}>Trước</button>
      <b>Trang ${page} / ${pages}</b><button type="button" data-cc-page="1" ${page >= pages ? 'disabled' : ''}>Sau</button></div></nav>`;
  }

  function render() {
    return `<section class="cc-view" data-cc-screen><header class="cc-head"><h1>Hoàn cảnh</h1></header>
      <div class="panel cc-filters"><label class="cc-search"><span>Tìm hồ sơ</span>
        <input type="search" data-cc-query value="${esc(filters.q)}" placeholder="Nhập tên hoặc mã hồ sơ" autocomplete="off"></label>
        <div class="cc-filter-row">
          ${select('province', 'Tỉnh / thành', options('province', r => r.province))}
          ${select('group', 'Nhóm hoàn cảnh', options('group', r => r.group))}
          ${select('given', 'Khoản góp', fixed('given', {yes:'Đã ghi nhận', no:'Chưa ghi nhận'}))}
        </div>
        <details class="cc-more"${advanced ? ' open' : ''}><summary>Thêm bộ lọc</summary>
          <div class="cc-filter-row cc-additional">
            ${select('episode', 'Tập', options('episode', r => r.episode))}
            ${select('year', 'Năm đăng', options('year', sourceYear, yearOrder))}
            ${select('status', 'Trạng thái hồ sơ', fixed('status', {active:'Đang hoạt động',vanished:'Đã lưu trữ',all:'Tất cả hồ sơ'}), '')}
            <label class="cc-check"><input type="checkbox" data-cc-filter="review" ${filters.review ? 'checked' : ''}> Cần đối chiếu</label>
          </div></details></div>
      <div class="panel cc-results" data-cc-results>${resultMarkup()}</div></section>`;
  }

  function verifiedLabel(instant) {
    if (!instant || Number.isNaN(Date.parse(instant))) return 'Chưa rõ';
    return new Intl.DateTimeFormat('vi-VN', {dateStyle:'short', timeZone:'Asia/Ho_Chi_Minh'}).format(new Date(instant));
  }

  function officialUrl(record) {
    if (UI.mode === 'demo' || !record.url) return '';
    try {
      const u = new URL(record.url);
      return u.protocol === 'https:' && ['maiamgiadinhviet.vn','www.maiamgiadinhviet.vn'].includes(u.hostname) &&
        !u.username && !u.password && !u.port && /^\/(?:hoan-canh|hoancanh)\/[^/]+\/?$/.test(u.pathname) ? u.href : '';
    } catch { return ''; }
  }

  function detail(id) {
    const record = UI.cases.find(c => c.id === id);
    const backLabel = window.history.state?.origin === 'ledger' ? 'Sổ của tôi' : 'Danh sách hoàn cảnh';
    const back = '<button type="button" class="cc-back" data-cc-back><span aria-hidden="true">←</span> ' + backLabel + '</button>';
    if (!record) return '<section class="cc-view" data-cc-screen>' + back + '<h1>Chưa tìm thấy hồ sơ</h1></section>';
    const gift = giftStats().get(id);
    const link = officialUrl(record);
    const facts = [
      ['Tỉnh / thành', record.province || 'Chưa rõ'],
      ['Nhóm hoàn cảnh', record.group || 'Chưa rõ'],
      ['Ngày nguồn', dateLabel(record.date)],
      ['Kiểm tra nguồn gần nhất', verifiedLabel(record.verified)],
      ['Trạng thái hồ sơ', isActive(record) ? 'Đang hoạt động' : 'Đã lưu trữ'],
      ['Đối chiếu nguồn', record.review ? 'Cần đối chiếu bài gốc' : 'Chưa có cờ cần đối chiếu']
    ].map(([k,v]) => '<div><dt>' + esc(k) + '</dt><dd>' + esc(v) + '</dd></div>').join('');
    return `<section class="cc-view" data-cc-screen>${back}
      <header class="cc-detail-head"><div><p class="cc-record-number">${esc(episodeLabel(record))} · Mã ${esc(id)}</p>
        <h1>${esc(record.name)}</h1></div><button type="button" class="btn btn-primary" data-cc-gift="${esc(id)}">Ghi khoản đã góp</button></header>
      <div class="cc-detail-metrics">
        <div><span>Tổng đã ghi nhận</span><strong>${Ledger.problem()?'—':esc(UI.money(gift?.amount || 0))}</strong></div>
        <div><span>Số lượt góp</span><strong>${Ledger.problem()?'—':(gift?.count || 0)}</strong></div>
        <div><span>Lần góp gần nhất</span><strong>${Ledger.problem()?'—':(gift?.latest ? esc(dateLabel(gift.latest)) : 'Chưa ghi nhận')}</strong></div>
      </div>
      <section class="panel cc-info"><div class="cc-section-title"><h2>Thông tin hồ sơ</h2>
        ${link ? '<a class="cc-link" href="' + esc(link) + '" target="_blank" rel="noopener noreferrer">Mở bài gốc ↗</a>' : ''}</div>
        <dl>${facts}</dl><p class="cc-provenance">${UI.mode === 'demo' ? 'Hồ sơ minh họa trong bản mẫu.' : 'Tỉnh và nhóm hoàn cảnh được suy luận từ nội dung bài viết.'}</p>
      </section>
      <section class="panel cc-gifts"><h2>Lịch sử quyên góp</h2>${Ledger.history(id)}</section></section>`;
  }

  function bind(root = document) {
    const screen = root.matches?.('[data-cc-screen]') ? root : root.querySelector('[data-cc-screen]');
    if (!screen || screen.dataset.bound) return;
    screen.dataset.bound = '1';
    const results = screen.querySelector('[data-cc-results]');
    const refreshResults = () => { if (results) results.innerHTML = resultMarkup(); };
    screen.querySelector('[data-cc-query]')?.addEventListener('input', event => {
      filters.q = event.target.value;
      page = 1;
      refreshResults();
    });
    screen.querySelector('.cc-more')?.addEventListener('toggle', event => { advanced = event.target.open; });
    screen.addEventListener('change', event => {
      const key = event.target.dataset.ccFilter;
      if (!key) return;
      filters[key] = key === 'review' ? event.target.checked : event.target.value;
      page = 1;
      refreshResults();
    });
    screen.addEventListener('click', event => {
      const button = event.target.closest('button');
      if (!button || !screen.contains(button)) return;
      if (button.hasAttribute('data-cc-reset')) { reset(); UI.render(); }
      else if (button.hasAttribute('data-cc-open')) UI.openCase(button.dataset.ccOpen);
      else if (button.hasAttribute('data-cc-back')) UI.backFromCase();
      else if (button.hasAttribute('data-cc-gift')) Ledger.openForm(button.dataset.ccGift);
      else if (button.hasAttribute('data-cc-page')) {
        const direction = button.dataset.ccPage;
        page += Number(direction);
        refreshResults();
        const enabled = results.querySelector(`[data-cc-page="${direction}"]:not(:disabled)`) || results.querySelector('[data-cc-page]:not(:disabled)');
        enabled?.focus({ preventScroll: true });
        results.scrollIntoView({ block: 'start', behavior: 'instant' });
      }
    });
  }

  window.Cases = { render, detail, bind, setFilters, reset };
})();
