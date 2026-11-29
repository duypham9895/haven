'use strict';
(() => {
  const paths = {
    grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    people: '<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2M16 5a3 3 0 0 1 0 6m1 3a5 5 0 0 1 4 5"/>',
    book: '<path d="M5 4h13a1 1 0 0 1 1 1v15H6a3 3 0 0 1-3-3V7a3 3 0 0 1 2-3Zm-2 13a3 3 0 0 1 3-3h13M8 5v8"/>',
    film: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 5v14m10-14v14M3 9h4m10 0h4M3 15h4m10 0h4"/>',
    heart: '<path d="M20.8 5.8a5.4 5.4 0 0 0-7.7 0L12 7l-1.1-1.2a5.4 5.4 0 0 0-7.7 7.6L12 22l8.8-8.6a5.4 5.4 0 0 0 0-7.6Z"/>',
    wallet: '<path d="M20 7V5a2 2 0 0 0-2-2L5 6a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h15V8H5m15 4h-5v5h5"/><circle cx="17" cy="14.5" r=".5"/>',
    pin: '<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2.3"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
    chevron: '<path d="m7 10 5 5 5-5"/>',
    right: '<path d="m9 6 6 6-6 6"/>',
    calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18"/>',
    layers: '<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 10 9 5 9-5m-18 5 9 5 9-5"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
    alert: '<path d="M12 9v4m0 4h.01M10.3 3.9 1.8 18.2A2 2 0 0 0 3.5 21h17a2 2 0 0 0 1.7-2.8L13.7 3.9a2 2 0 0 0-3.4 0Z"/>',
    shield: '<path d="M12 3l7 4v5c0 5-3.5 8-7 9-3.5-1-7-4-7-9V7l7-4Z"/><path d="m9.5 12 1.8 1.8 3.4-3.6"/>',
    external: '<path d="M13 4h7v7m-1-6-9 9m0-8H5v14h14v-5"/>',
    video: '<circle cx="12" cy="12" r="9"/><path d="M10 8.8l5.2 3.2L10 15.2V8.8Z"/>',
    arrowLeft: '<path d="M19 12H5m6-6-6 6 6 6"/>',
    arrowUpRight: '<path d="M7 17 17 7M9 7h8v8"/>',
    playCircle: '<circle cx="12" cy="12" r="9"/><path d="M10 8.8l5.2 3.2L10 15.2V8.8Z"/>',
    close: '<path d="M18 6 6 18M6 6l12 12"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    download: '<path d="M12 4v11m0 0-4-4m4 4 4-4M5 19h14"/>',
    upload: '<path d="M12 15V4m0 0-4 4m4-4 4 4M5 19h14"/>'
  };
  const aliases = {
    users: 'people', user: 'people', home: 'grid', family: 'people',
    map: 'pin', location: 'pin', 'map-pin': 'pin', folder: 'book',
    'arrow-right': 'arrow', 'chevron-right': 'right', 'chevron-down': 'chevron',
    'external-link': 'external', list: 'book'
  };
  const main = document.querySelector('#main');
  let toastTimer, lastRoute = '', lastCaseVisit = null, pendingFocus = false, uiBound = false;
  const detailCache = new Map();
  const detailInflight = new Map();

  class ApiError extends Error {
    constructor(status, code, message) {
      super(message);
      this.name = 'ApiError';
      this.status = status;
      this.code = code;
    }
  }

  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const icon = (name, size = 18) => '<svg aria-hidden="true" width="' + Number(size) + '" height="' + Number(size) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + (paths[name] || paths[aliases[name]] || paths.book) + '</svg>';
  const number = new Intl.NumberFormat('vi-VN');
  const money = n => number.format(n || 0) + ' ₫';
  const day = v => {
    const d = String(v || '').slice(0, 10).split('-');
    return d.length === 3 ? d.reverse().join('/') : 'Chưa rõ';
  };
  const toast = message => {
    const n = document.querySelector('#toast');
    n.textContent = message;
    n.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => n.classList.remove('show'), 4200);
  };
  const route = () => location.hash.slice(1) || 'overview';

  async function apiFetch(path, options = {}) {
    const response = await fetch(path, {
      ...options,
      credentials: 'same-origin',
    });
    const contentType = response.headers.get('Content-Type') || '';
    const data = contentType.includes('application/json') ? await response.json().catch(() => null) : null;
    if (!response.ok) {
      throw new ApiError(
        response.status,
        data?.code || 'REQUEST_FAILED',
        data?.error || 'Không thể kết nối tới máy chủ. Vui lòng thử lại.',
      );
    }
    return data;
  }

  function go(path, state = null) {
    if (route() !== path) history.pushState(state, '', '#' + path);
    render();
  }

  function openCase(id) {
    go('case/' + encodeURIComponent(id), { origin: route(), offset: window.scrollY, caseId: id });
  }

  function backFromCase() {
    if (['overview', 'cases', 'ledger'].includes(history.state?.origin)) history.back();
    else go('cases');
  }

  function focusKey(element) {
    if (!main.contains(element) || element === main) return '';
    const key = [...element.attributes].find(a => a.name.startsWith('data-') || a.name === 'name');
    if (key) return element.localName + '[' + key.name + (key.value ? '=' + CSS.escape(key.value) : '') + ']';
    if (element.matches('[type="submit"]')) return '[type="submit"]';
    return '';
  }

  function openPrivacyDialog() {
    const el = document.getElementById('privacy-dialog');
    if (!el) return;
    el.classList.add('lg-dialog');
    el.setAttribute('closedby', 'any');
    el.setAttribute('aria-labelledby', 'privacy-dialog-title');
    el.innerHTML = `<div class="lg-form privacy-dialog-body">
      <div class="lg-modal-head">
        <h2 id="privacy-dialog-title">Minh bạch dữ liệu</h2>
        <button type="button" aria-label="Đóng hộp thoại" class="lg-close" data-ui-action="close-privacy">${icon('close', 18)}</button>
      </div>
      <div class="privacy-sections">
        <section>
          <h3>Nguồn dữ liệu, hình ảnh và phân loại tự động</h3>
          <p>Danh mục hoàn cảnh được tổng hợp hằng ngày từ <strong>maiamgiadinhviet.vn</strong>. Tóm tắt, nhu cầu, tình trạng gia đình và mức độ ưu tiên được chuẩn hóa tự động kết hợp AI để bạn lọc nhanh; ảnh trên trang chi tiết tải trực tiếp từ maiamgiadinhviet.vn và không gửi referrer.</p>
        </section>
        <section>
          <h3>Không lưu số tài khoản ngân hàng</h3>
          <p>Máy chủ không lưu số tài khoản hay tên chủ tài khoản ngân hàng. Bạn hãy luôn mở bài gốc trên <strong>maiamgiadinhviet.vn</strong> để đối chiếu thông tin nhận hỗ trợ trước khi chuyển khoản.</p>
        </section>
        <section>
          <h3>Sổ quyên góp chỉ nằm trên máy bạn</h3>
          <p>Mọi khoản bạn ghi trong mục <strong>Sổ của tôi</strong> chỉ lưu trong bộ nhớ trình duyệt (IndexedDB) trên thiết bị này, không gửi lên máy chủ. Không ai khác kể cả người vận hành trang biết bạn đã góp bao nhiêu, và bạn cũng không xem được sổ của người khác.</p>
          <p>Vì không đồng bộ qua máy chủ, dữ liệu không tự chuyển giữa điện thoại và máy tính. Hãy dùng <strong>Xuất JSON</strong> và <strong>Nhập JSON</strong> trong mục Sổ của tôi để sao lưu hoặc chuyển sang máy khác.</p>
        </section>
      </div>
      <footer>
        <button type="button" class="btn btn-primary" data-ui-action="close-privacy">Đã hiểu</button>
      </footer>
    </div>`;
    if (!el.open) el.showModal();
  }

  function closePrivacyDialog() {
    const el = document.getElementById('privacy-dialog');
    if (el?.open) el.close();
  }

  function bindGlobalUi() {
    if (uiBound) return;
    uiBound = true;
    const sentinel = document.querySelector('.mast-sentinel');
    const mast = document.querySelector('.mast');
    if (sentinel && mast && 'IntersectionObserver' in window) {
      new IntersectionObserver(
        ([entry]) => mast.classList.toggle('is-stuck', !entry.isIntersecting),
        { threshold: 0 },
      ).observe(sentinel);
    }
    const pDlg = document.getElementById('privacy-dialog');
    if (pDlg && !('closedBy' in HTMLDialogElement.prototype)) {
      pDlg.addEventListener('click', event => {
        if (event.target !== pDlg) return;
        const rect = pDlg.getBoundingClientRect();
        const inside = rect.top <= event.clientY && event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX && event.clientX <= rect.left + rect.width;
        if (!inside) closePrivacyDialog();
      });
    }
    document.addEventListener('click', event => {
      const actionEl = event.target.closest?.('[data-ui-action]');
      if (!actionEl) return;
      if (actionEl.dataset.uiAction === 'privacy') openPrivacyDialog();
      else if (actionEl.dataset.uiAction === 'close-privacy') closePrivacyDialog();
    });
  }

  function render() {
    const current = route(), detail = current.startsWith('case/');
    const previousFocus = document.activeElement;
    const wasInMain = main.contains(previousFocus);
    const key = focusKey(previousFocus);
    const previousVisit = lastCaseVisit;
    const tab = detail || current === 'cases' ? 'cases' : current === 'ledger' ? 'ledger' : 'overview';
    const tabs = [['overview', 'grid', 'Tổng quan'], ['cases', 'people', 'Hoàn cảnh'], ['ledger', 'book', 'Sổ của tôi']];
    document.querySelector('#nav').innerHTML = tabs.map(([id, i, label]) => '<a href="#' + id + '" ' + (id === tab ? 'aria-current="page"' : '') + '>' + icon(i, 16) + label + '</a>').join('');
    const id = detail ? current.slice(5) : '';
    let caseId;
    try { caseId = decodeURIComponent(id); } catch { caseId = ''; }
    main.innerHTML = detail ? Cases.detail(caseId) : tab === 'cases' ? Cases.render() : tab === 'ledger' ? Ledger.render() : Overview.render();
    if (detail || tab === 'cases') Cases.bind(main);
    Ledger.bind(main);
    if (tab === 'overview') Overview.bind(main);
    document.title = (main.querySelector('h1')?.textContent || 'Sổ đồng hành') + ' · Mái ấm gia đình Việt';
    if (current !== lastRoute) {
      document.querySelector('#toast')?.classList.remove('show');
      clearTimeout(toastTimer);
      const restore = lastRoute.startsWith('case/') && current === previousVisit?.origin;
      if (pendingFocus) main.focus({ preventScroll: true });
      window.scrollTo(0, restore ? previousVisit.offset : 0);
      if (restore) {
        const attr = current === 'ledger' ? 'data-id' : 'data-cc-open';
        main.querySelector('button[' + attr + '="' + CSS.escape(previousVisit.caseId) + '"]')?.focus({ preventScroll: true });
      }
    } else if (wasInMain) {
      let next = null;
      if (key && !key.endsWith('=]')) next = main.querySelector(key);
      (next || main).focus({ preventScroll: true });
    }
    lastCaseVisit = detail ? history.state : null;
    lastRoute = current;
    pendingFocus = true;
  }

  function getCaseDetail(id) {
    return detailCache.get(id) || null;
  }

  function ensureCaseDetail(id) {
    if (!id) return Promise.resolve(null);
    if (detailCache.has(id)) return Promise.resolve(detailCache.get(id));
    if (detailInflight.has(id)) return detailInflight.get(id);
    const req = apiFetch('/api/cases/' + encodeURIComponent(id))
      .then(data => {
        if (data && typeof data === 'object') detailCache.set(id, data);
        return data;
      })
      .finally(() => {
        detailInflight.delete(id);
      });
    detailInflight.set(id, req);
    return req;
  }

  window.UI = {
    esc,
    icon,
    money,
    day,
    toast,
    go,
    openCase,
    backFromCase,
    openPrivacyDialog,
    render,
    apiFetch,
    getCaseDetail,
    ensureCaseDetail,
    ApiError,
    cases: [],
    mode: 'public',
    asOf: null,
    ready: false,
  };

  async function start() {
    UI.ready = false;
    detailCache.clear();
    detailInflight.clear();
    bindGlobalUi();
    main.innerHTML = '<p role="status">Đang tải danh mục hoàn cảnh…</p>';
    const [catalogRes] = await Promise.allSettled([
      apiFetch('/api/catalog'),
      Ledger.init(),
    ]);

    if (catalogRes.status === 'rejected') {
      const err = catalogRes.reason;
      main.innerHTML = `<section class="panel" style="padding:24px"><h1>Chưa tải được danh mục</h1><p style="margin-top:8px">${esc(err?.message || 'Kiểm tra kết nối rồi thử lại.')}</p><div style="margin-top:16px"><button id="retry-load" class="btn btn-primary">Thử lại</button></div></section>`;
      document.getElementById('retry-load').onclick = () => start();
      return;
    }

    const catalog = catalogRes.value;
    UI.cases = Array.isArray(catalog?.cases) ? catalog.cases : [];
    UI.mode = 'public';
    UI.asOf = catalog?.asOf || null;
    Cases.reset();
    Ledger.syncCasesIndex();

    UI.ready = true;
    render();
  }

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && UI.ready && !document.getElementById('gift-dialog')?.open) {
      Ledger.reload?.();
    }
  });
  window.addEventListener('hashchange', () => { if (UI.ready) render(); });
  start();
})();
