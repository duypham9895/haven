/* Private personal donation ledger stored 100% locally in browser IndexedDB. */
(() => {
  'use strict';

  const DB_NAME = 'maiam_so_dong_hanh_private_v1';
  const DB_VERSION = 1;
  const STORE_NAME = 'donations';
  const CHANNEL_NAME = 'maiam_so_dong_hanh_private_v1';
  const MAX_IMPORT_BYTES = 5 * 1024 * 1024;
  const DONATION_ID_RE = /^[a-zA-Z0-9:_-]{4,64}$/;
  const CASE_ID_RE = /^[a-zA-Z0-9:_-]{1,64}$/;

  const ui = () => window.UI;
  const esc = value => ui().esc(String(value ?? ''));
  const money = value => ui().money(value);
  const day = value => ui().day(value);
  const fold = value => String(value).normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase().trim();
  const blankFilters = () => ({ from: '', to: '', caseId: '' });
  const today = () => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());

  let rows = [], filters = blankFilters(), loadError = '', bound = false, breakdownMode = 'month';
  let caseIndex = new Map();
  let dbPromise = null;
  let loadEpoch = 0;
  let channel = null;
  let supportsDisplayTransition;

  function canTransitionDisplay() {
    if (supportsDisplayTransition !== undefined) return supportsDisplayTransition;
    if (!window.CSS?.supports?.('transition-behavior', 'allow-discrete') || !document.body) {
      return false;
    }
    const probe = document.createElement('div');
    probe.style.cssText = 'transition: display 1s allow-discrete !important; display: block;';
    document.body.appendChild(probe);
    getComputedStyle(probe).display;
    probe.style.display = 'none';
    supportsDisplayTransition = getComputedStyle(probe).display === 'block';
    probe.remove();
    return supportsDisplayTransition;
  }

  function supportsTopLayerExit() {
    return Boolean(window.CSS?.supports?.('overlay', 'auto') && canTransitionDisplay());
  }

  async function closeDialog(el = dialog()) {
    if (!el || !el.open) return;
    if (!supportsTopLayerExit()) {
      el.setAttribute('data-closing', '');
      const animations = el.getAnimations ? el.getAnimations({ subtree: true }) : [];
      if (animations.length > 0) {
        await Promise.race([
          Promise.allSettled(animations.map(a => a.finished)),
          new Promise(resolve => setTimeout(resolve, 400)),
        ]);
      }
      if (!el.hasAttribute('data-closing')) return;
      el.removeAttribute('data-closing');
    }
    if (el.open) el.close();
  }

  function validDate(text) {
    if (typeof text !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
    const date = new Date(text + 'T12:00:00Z');
    return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === text;
  }

  function sanitizeRow(item) {
    if (!item || typeof item !== 'object' || Array.isArray(item)) return null;
    if (typeof item.id !== 'string' || !DONATION_ID_RE.test(item.id)) return null;
    if (typeof item.caseId !== 'string' || !CASE_ID_RE.test(item.caseId.trim())) return null;
    if (typeof item.caseName !== 'string' || !item.caseName.trim() || item.caseName.trim().length > 200) return null;
    if (!validDate(item.date)) return null;
    if (typeof item.amount !== 'number' || !Number.isSafeInteger(item.amount) || item.amount <= 0) return null;
    const note = typeof item.note === 'string' ? item.note.trim() : '';
    if (item.note !== undefined && item.note !== null && typeof item.note !== 'string') return null;
    if (note.length > 300) return null;
    if (typeof item.voided !== 'boolean') return null;
    if (typeof item.createdAt !== 'string' || !Number.isFinite(Date.parse(item.createdAt))) return null;
    let voidedAt = null;
    if (item.voided) {
      if (typeof item.voidedAt !== 'string' || !Number.isFinite(Date.parse(item.voidedAt))) return null;
      voidedAt = item.voidedAt;
    }
    return {
      id: item.id,
      caseId: item.caseId.trim(),
      caseName: item.caseName.trim(),
      date: item.date,
      amount: item.amount,
      note,
      voided: item.voided,
      createdAt: item.createdAt,
      voidedAt,
    };
  }

  function syncCasesIndex() {
    caseIndex = new Map((ui()?.cases || []).map(person => [person.id, person]));
  }

  function openDb() {
    if (dbPromise) return dbPromise;
    if (!window.indexedDB) {
      return Promise.reject(new Error('Trình duyệt hiện tại chưa hỗ trợ IndexedDB để lưu sổ cục bộ.'));
    }
    dbPromise = new Promise((resolve, reject) => {
      const req = window.indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME, { keyPath: 'id' });
        }
      };
      req.onsuccess = () => {
        const db = req.result;
        db.onversionchange = () => {
          db.close();
          dbPromise = null;
        };
        resolve(db);
      };
      req.onerror = () => {
        dbPromise = null;
        reject(new Error('Trình duyệt đang chặn bộ nhớ cục bộ. Bạn vẫn tra cứu được danh mục, nhưng chưa ghi được sổ riêng.'));
      };
      req.onblocked = () => {
        dbPromise = null;
        reject(new Error('Bộ nhớ sổ đang mở ở tab khác. Hãy tải lại trang.'));
      };
    });
    return dbPromise;
  }

  function idbReq(request) {
    return new Promise((resolve, reject) => {
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error || new Error('Lỗi đọc ghi bộ nhớ trình duyệt.'));
    });
  }

  async function init() {
    const epoch = ++loadEpoch;
    try {
      const db = await openDb();
      const tx = db.transaction(STORE_NAME, 'readonly');
      const allRows = await idbReq(tx.objectStore(STORE_NAME).getAll());
      if (epoch !== loadEpoch) return;
      const sanitized = [];
      for (const raw of allRows) {
        const clean = sanitizeRow(raw);
        if (clean) sanitized.push(clean);
      }
      rows = sanitized;
      loadError = '';
    } catch (error) {
      if (epoch !== loadEpoch) return;
      rows = [];
      loadError = error?.message || 'Chưa đọc được sổ cá nhân trong trình duyệt.';
    }
  }

  async function reload() {
    await init();
    if (ui()?.ready && !dialog()?.open) {
      ui().render();
    }
  }

  function broadcastSync() {
    try {
      channel?.postMessage({ type: 'sync', ts: Date.now() });
    } catch {
      /* Ignore closed channel failures. */
    }
  }

  async function runTransaction(executor) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      let txError = null;
      const tx = db.transaction(STORE_NAME, 'readwrite');
      const store = tx.objectStore(STORE_NAME);
      let resultValue;

      tx.oncomplete = () => {
        loadEpoch += 1;
        loadError = '';
        broadcastSync();
        resolve(resultValue);
      };
      tx.onabort = () => {
        reject(txError || tx.error || new Error('Không lưu được thay đổi vào bộ nhớ trình duyệt.'));
      };
      tx.onerror = () => {
        reject(txError || tx.error || new Error('Lỗi ghi bộ nhớ trình duyệt.'));
      };

      Promise.resolve(executor(store))
        .then(value => {
          resultValue = value;
        })
        .catch(err => {
          txError = err instanceof Error ? err : new Error(String(err));
          try {
            tx.abort();
          } catch {
            /* Transaction already finished or aborted. */
          }
        });
    });
  }

  const all = () => rows.map(item => ({ ...item }));
  const active = () => all().filter(item => !item.voided);
  const hasEntries = () => rows.length > 0;
  const personLabel = person => person.name + ' · Tập ' + (person.episode ?? 'chưa rõ') + ' · ' + person.id;
  const personName = row => caseIndex.get(row.caseId)?.name || row.caseName;
  const sorted = list => [...list].sort((a, b) => b.date.localeCompare(a.date) || b.createdAt.localeCompare(a.createdAt));

  function periodRange(kind) {
    const now = today();
    const y = Number(now.slice(0, 4));
    const m = Number(now.slice(5, 7));
    if (kind === 'month') return { from: now.slice(0, 7) + '-01', to: now };
    if (kind === 'quarter') {
      const qStartMonth = String(Math.floor((m - 1) / 3) * 3 + 1).padStart(2, '0');
      return { from: `${y}-${qStartMonth}-01`, to: now };
    }
    if (kind === 'year') return { from: `${y}-01-01`, to: now };
    return { from: '', to: '' };
  }

  function activePeriod() {
    if (!filters.from && !filters.to) return 'all';
    for (const kind of ['month', 'quarter', 'year']) {
      const r = periodRange(kind);
      if (filters.from === r.from && filters.to === r.to) return kind;
    }
    return 'custom';
  }

  function matching(row) {
    return (!filters.from || row.date >= filters.from) && (!filters.to || row.date <= filters.to) &&
      (!filters.caseId || row.caseId === filters.caseId);
  }

  function metric(label, value) {
    return '<div class="lg-stat"><span>' + esc(label) + '</span><strong>' + esc(value) + '</strong></div>';
  }

  function transactionList(list, showPerson) {
    if (!list.length) return '<p class="lg-empty">Chưa ghi nhận giao dịch.</p>';
    return '<ul class="lg-transactions">' + sorted(list).map(row => {
      const name = showPerson ? esc(personName(row)) : esc(day(row.date));
      const c = caseIndex.get(row.caseId);
      const extra = showPerson
        ? [day(row.date), row.caseId, c?.need || null].filter(Boolean).join(' · ')
        : 'Khoản đã ghi trên thiết bị này';
      const note = row.note ? '<p class="lg-note">' + esc(row.note) + '</p>' : '';
      const status = row.voided ? '<span class="lg-voided">Đã hủy</span>' :
        '<button type="button" class="lg-text" data-lg-action="void" data-id="' + esc(row.id) + '" aria-label="Hủy khoản ' +
          esc(money(row.amount) + ' ngày ' + day(row.date)) + '">Hủy</button>';
      return '<li class="lg-transaction' + (row.voided ? ' is-void' : '') + '"><div><strong>' + name +
        '</strong><small>' + esc(extra) + '</small>' + note + '</div><div class="lg-trailing"><strong>' +
        esc(money(row.amount)) + '</strong>' + status + '</div></li>';
    }).join('') + '</ul>';
  }

  function history(caseId) {
    if (loadError) return '<p role="alert" class="lg-warning">' + esc(loadError) + '</p>';
    return transactionList(rows.filter(row => row.caseId === caseId), false);
  }

  function byCase(list) {
    const groups = new Map();
    for (const row of list) {
      const summary = groups.get(row.caseId) || { caseId: row.caseId, name: personName(row), total: 0, count: 0, latest: row.date };
      summary.total += row.amount;
      summary.count++;
      if (row.date > summary.latest) summary.latest = row.date;
      groups.set(row.caseId, summary);
    }
    return [...groups.values()].sort((a, b) => b.total - a.total || a.name.localeCompare(b.name, 'vi') || a.caseId.localeCompare(b.caseId));
  }

  function barChart(list) {
    if (!list.length) return '<p class="lg-empty">Biểu đồ sẽ xuất hiện khi có khoản góp trong kỳ.</p>';
    const buckets = new Map();
    for (const row of list) {
      let key = '';
      if (breakdownMode === 'month') {
        key = row.date.slice(0, 7);
      } else if (breakdownMode === 'need') {
        key = caseIndex.get(row.caseId)?.need || 'Chưa rõ nhu cầu';
      } else {
        key = caseIndex.get(row.caseId)?.province || 'Chưa rõ tỉnh';
      }
      buckets.set(key, (buckets.get(key) || 0) + row.amount);
    }
    const entries = breakdownMode === 'month'
      ? [...buckets.entries()].sort((a, b) => a[0].localeCompare(b[0]))
      : [...buckets.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'vi')).slice(0, 8);
    const maximum = Math.max(...entries.map(([, v]) => v));
    return '<div class="lg-bars">' + entries.map(([rawKey, total]) => {
      const label = breakdownMode === 'month' ? rawKey.slice(5) + '/' + rawKey.slice(0, 4) : rawKey;
      return '<div class="lg-bar"><span title="' + esc(label) + '">' + esc(label) + '</span><span class="lg-track" aria-hidden="true"><i style="width:' +
        (100 * total / maximum).toFixed(2) + '%"></i></span><strong>' + esc(money(total)) + '</strong></div>';
    }).join('') + '</div>';
  }

  function render() {
    if (loadError) {
      return '<section class="lg-view"><h1>Sổ của tôi</h1><p class="lg-warning" role="alert">' + esc(loadError) +
        ' <button type="button" class="lg-text" data-lg-action="refresh">Thử lại</button></p></section>';
    }
    const list = rows.filter(matching), live = list.filter(row => !row.voided), recipients = byCase(live);
    const totalAmount = live.reduce((sum, r) => sum + r.amount, 0);
    const avgAmount = live.length ? Math.round(totalAmount / live.length) : 0;
    const anyFilter = Boolean(filters.from || filters.to || filters.caseId);
    const period = activePeriod();

    const choices = byCase(rows).map(row => {
      const person = caseIndex.get(row.caseId);
      return '<option value="' + esc(row.caseId) + '"' + (row.caseId === filters.caseId ? ' selected' : '') +
        '>' + esc(person ? personLabel(person) : row.name + ' · ' + row.caseId) + '</option>';
    }).join('');

    const grouped = recipients.length ? '<div class="lg-people">' + recipients.map(item => {
      const person = caseIndex.get(item.caseId);
      const label = person ? '<button type="button" class="lg-person-link" data-lg-action="case" data-id="' + esc(item.caseId) + '">' +
        esc(item.name) + '</button>' : '<strong>' + esc(item.name) + '</strong>';
      const meta = [item.caseId, item.count + ' lượt', 'Gần nhất ' + day(item.latest), person?.need || null].filter(Boolean).join(' · ');
      return '<div class="lg-person"><div>' + label + '<small>' + esc(meta) + '</small></div><strong>' + esc(money(item.total)) + '</strong></div>';
    }).join('') + '</div>' : '<p class="lg-empty">' + (anyFilter ? 'Không có khoản góp còn hiệu lực trong bộ lọc này.' :
      'Ghi khoản đầu tiên hoặc nhập tệp JSON đã sao lưu để xem tổng hợp trên thiết bị này.') + '</p>';

    const clearZone = rows.length
      ? '<div class="lg-danger-zone"><button type="button" class="lg-text" data-lg-action="clear-all">Xóa toàn bộ sổ trên thiết bị này</button></div>'
      : '';

    return '<section class="lg-view">' +
      '<div class="lg-title"><div><h1>Sổ của tôi</h1><p>Theo dõi các khoản hỗ trợ bạn tự ghi lại trên thiết bị này.</p></div>' +
      '<span class="lg-actions">' +
        '<button type="button" class="btn btn-quiet" data-lg-action="export">' + ui().icon('download', 15) + ' Xuất JSON</button>' +
        '<button type="button" class="btn btn-quiet" data-lg-action="import">' + ui().icon('upload', 15) + ' Nhập JSON</button>' +
        '<button class="btn btn-primary" data-lg-action="create" type="button">' + ui().icon('plus', 15) + ' Ghi khoản góp</button>' +
        '<input type="file" accept="application/json,.json" data-lg-import-file hidden>' +
      '</span></div>' +
      '<p class="lg-privacy-banner" role="note">' +
        '<strong>Chỉ lưu trên thiết bị này:</strong> mọi khoản ghi nằm riêng trong trình duyệt của bạn, không gửi lên máy chủ. Dùng <strong>Xuất JSON</strong> để sao lưu trước khi đổi máy hoặc xóa dữ liệu trình duyệt.' +
      '</p>' +
      '<div class="lg-stats panel">' +
        metric('Tổng đã ghi', money(totalAmount)) +
        metric('Lượt góp', live.length) +
        metric('Hồ sơ đã góp', recipients.length) +
        metric('Trung bình / lượt', money(avgAmount)) +
      '</div>' +
      '<form class="lg-filters panel" data-lg-filters>' +
        '<div class="lg-period-bar"><span class="lg-period-label">Khoảng thời gian</span>' +
        '<div class="switch" role="group" aria-label="Chọn nhanh khoảng thời gian">' +
          '<button type="button" data-lg-period="all" aria-pressed="' + (period === 'all') + '">Tất cả</button>' +
          '<button type="button" data-lg-period="month" aria-pressed="' + (period === 'month') + '">Tháng này</button>' +
          '<button type="button" data-lg-period="quarter" aria-pressed="' + (period === 'quarter') + '">Quý này</button>' +
          '<button type="button" data-lg-period="year" aria-pressed="' + (period === 'year') + '">Năm nay</button>' +
        '</div></div>' +
        '<div class="lg-filter-inputs">' +
          '<label>Từ ngày<input type="date" name="from" value="' + esc(filters.from) + '"></label>' +
          '<label>Đến ngày<input type="date" name="to" value="' + esc(filters.to) + '"></label>' +
          '<label>Người nhận<select name="caseId"><option value="">Tất cả hồ sơ</option>' + choices + '</select></label>' +
          '<div class="lg-filter-actions"><button type="submit" class="btn btn-quiet">Áp dụng</button>' +
          (anyFilter ? '<button type="button" class="lg-text" data-lg-action="reset">Xóa lọc</button>' : '') + '</div>' +
        '</div>' +
      '</form>' +
      '<div class="lg-grid">' +
        '<section class="lg-box panel"><h2>Người nhận</h2>' + grouped + '</section>' +
        '<section class="lg-box panel"><div class="lg-box-head"><h2>Phân bổ số tiền</h2>' +
          '<div class="switch" role="group" aria-label="Xem phân bổ theo">' +
            '<button type="button" data-lg-breakdown="month" aria-pressed="' + (breakdownMode === 'month') + '">Tháng</button>' +
            '<button type="button" data-lg-breakdown="need" aria-pressed="' + (breakdownMode === 'need') + '">Nhu cầu</button>' +
            '<button type="button" data-lg-breakdown="province" aria-pressed="' + (breakdownMode === 'province') + '">Tỉnh</button>' +
          '</div></div>' + barChart(live) + '</section>' +
      '</div>' +
      '<section class="lg-box panel"><h2>Lịch sử giao dịch</h2>' + transactionList(list, true) + clearZone + '</section></section>';
  }

  function dialog() {
    return document.getElementById('gift-dialog');
  }

  function showDialog(html) {
    const el = dialog();
    if (!el) throw new Error('Thiếu hộp thoại ghi khoản.');
    el.removeAttribute('data-closing');
    el.classList.add('lg-dialog');
    el.setAttribute('closedby', 'any');
    el.setAttribute('aria-labelledby', 'lg-dialog-title');
    el.innerHTML = html;
    if (!el.open) el.showModal();
    return el;
  }

  function errorIn(form, message) {
    const element = form.querySelector('[data-lg-error]');
    element.textContent = message;
    element.hidden = !message;
  }

  function formHeader(title) {
    return '<div class="lg-modal-head"><h2 id="lg-dialog-title">' + esc(title) + '</h2>' +
      '<button type="button" aria-label="Đóng biểu mẫu" class="lg-close" data-lg-action="close">' + ui().icon('close', 18) + '</button></div>';
  }

  async function finish(message) {
    await closeDialog();
    ui().render();
    document.getElementById('main').focus({ preventScroll: true });
    ui().toast(message);
  }

  function openForm(caseId) {
    if (loadError) { ui().toast(loadError); return; }
    if (!ui().cases.length) { ui().toast('Cần có ít nhất một hồ sơ để ghi khoản góp.'); return; }
    const requestId = crypto.randomUUID();
    const maxDate = today();
    const el = showDialog('<form class="lg-form">' + formHeader('Ghi khoản đã góp') +
      '<p class="lg-modal-note">Khoản góp chỉ lưu trên trình duyệt này, không gửi lên máy chủ.</p>' +
      '<label>Tìm hồ sơ<input name="search" type="search" placeholder="Tên, mã hồ sơ hoặc tập"></label>' +
      '<label>Người nhận<select name="caseId" required></select></label>' +
      '<div class="lg-form-pair"><label>Số tiền (₫)<input name="amount" type="number" inputmode="numeric" min="1" step="1" max="9007199254740991" required placeholder="200000"><span class="lg-amount-preview" data-lg-amount-preview></span></label>' +
      '<label>Ngày thực góp<input name="date" type="date" value="' + esc(maxDate) + '" max="' + esc(maxDate) + '" required></label></div>' +
      '<label>Ghi chú (không bắt buộc)<textarea name="note" rows="2" maxlength="300" placeholder="Ví dụ: chuyển qua Vietcombank, góp cùng nhóm bạn..."></textarea></label>' +
      '<p class="lg-warning" role="alert" data-lg-error hidden></p>' +
      '<label class="lg-duplicate" hidden><input name="duplicate" type="checkbox">Đây là một khoản góp riêng, dù trùng ngày và số tiền.</label>' +
      '<footer><button type="button" class="btn btn-quiet" data-lg-action="close">Đóng</button>' +
      '<button type="submit" class="btn btn-primary">Lưu khoản góp</button></footer></form>');
    const form = el.querySelector('form');
    const { search, amount, date, note, duplicate } = form.elements;
    const choice = form.elements.caseId;
    const duplicateLabel = duplicate.closest('label');
    const preview = form.querySelector('[data-lg-amount-preview]');

    function updatePreview() {
      const val = Number(amount.value);
      preview.textContent = Number.isSafeInteger(val) && val > 0 ? money(val) : '';
    }

    function options(selectedId) {
      const query = fold(search.value);
      const choices = ui().cases.filter(person => fold(personLabel(person)).includes(query));
      choice.replaceChildren(new Option(choices.length ? 'Chọn hồ sơ' : 'Không tìm được hồ sơ', ''), ...choices.map(person => {
        const option = new Option(personLabel(person), person.id);
        option.selected = person.id === selectedId;
        return option;
      }));
      if (selectedId && choices.some(person => person.id === selectedId)) choice.value = selectedId;
    }

    options(caseId);
    updatePreview();
    if (caseId) amount.focus(); else search.focus();
    search.addEventListener('input', () => options(choice.value));
    amount.addEventListener('input', updatePreview);

    let pending = false, duplicateFor = '';
    form.addEventListener('input', event => {
      if (event.target !== duplicate) {
        duplicate.checked = false;
        duplicateLabel.hidden = true;
        duplicateFor = '';
        errorIn(form, '');
      }
    });

    form.onsubmit = async event => {
      event.preventDefault();
      if (pending) return;
      const person = caseIndex.get(choice.value);
      const value = Number(amount.value);
      const actualDate = date.value, memo = note.value.trim();
      if (!person || !Number.isSafeInteger(value) || value <= 0 || !validDate(actualDate) || actualDate > today()) {
        errorIn(form, 'Vui lòng kiểm tra người nhận, số tiền VND nguyên dương và ngày thực góp.');
        return;
      }
      const fingerprint = JSON.stringify([person.id, value, actualDate]);
      const confirmDuplicate = duplicate.checked && duplicateFor === fingerprint;
      const submit = form.querySelector('[type=submit]');
      pending = true;
      submit.disabled = true;
      try {
        const nextRows = await runTransaction(async store => {
          const allStored = await idbReq(store.getAll());
          const existing = allStored.find(item => item.id === requestId);
          if (existing) {
            if (
              existing.caseId === person.id &&
              existing.date === actualDate &&
              existing.amount === value &&
              (existing.note || '') === memo
            ) {
              return allStored;
            }
            throw Object.assign(new Error('Yêu cầu đã được ghi với nội dung khác. Hãy mở lại biểu mẫu.'), {
              code: 'IDEMPOTENCY_CONFLICT',
            });
          }

          const hasDuplicate = allStored.some(
            item => !item.voided && item.caseId === person.id && item.amount === value && item.date === actualDate,
          );
          if (hasDuplicate && !confirmDuplicate) {
            throw Object.assign(
              new Error('Đã có một khoản cùng người nhận, ngày và số tiền. Hãy kiểm tra trước khi ghi thêm.'),
              { code: 'DUPLICATE_WARNING' },
            );
          }

          const currentTotal = allStored.reduce((sum, item) => sum + (item.voided ? 0 : item.amount), 0);
          if (!Number.isSafeInteger(currentTotal + value)) {
            throw new Error('Tổng tiền vượt giới hạn tính chính xác cho phép.');
          }

          const record = {
            id: requestId,
            caseId: person.id,
            caseName: person.name,
            date: actualDate,
            amount: value,
            note: memo,
            voided: false,
            createdAt: new Date().toISOString(),
            voidedAt: null,
          };
          await idbReq(store.put(record));
          return await idbReq(store.getAll());
        });

        rows = nextRows.map(sanitizeRow).filter(Boolean);
        await finish('Đã lưu khoản góp ' + money(value) + ' vào sổ trên thiết bị này.');
      } catch (error) {
        if (error?.code === 'DUPLICATE_WARNING') {
          duplicateLabel.hidden = false;
          duplicateFor = fingerprint;
          errorIn(form, error.message);
        } else if (error?.code === 'IDEMPOTENCY_CONFLICT') {
          duplicate.checked = false;
          duplicateLabel.hidden = true;
          duplicateFor = '';
          errorIn(form, error.message);
          await init();
        } else {
          errorIn(form, error?.message || 'Không lưu được khoản góp. Vui lòng thử lại.');
        }
      } finally {
        pending = false;
        submit.disabled = false;
      }
    };
  }

  function openVoid(id) {
    const row = rows.find(item => item.id === id && !item.voided);
    if (!row) return;
    const el = showDialog('<form class="lg-form">' + formHeader('Hủy bản ghi này?') +
      '<p class="lg-confirm-description"><strong>' + esc(money(row.amount)) + '</strong> · ' + esc(personName(row)) +
      '<br>' + esc(day(row.date)) + ' · ' + esc(row.caseId) + '</p><p class="lg-modal-note">Bản ghi đã hủy sẽ được giữ trong lịch sử và loại khỏi tổng tiền.</p>' +
      '<p role="alert" class="lg-warning" data-lg-error hidden></p><footer><button type="button" class="btn btn-quiet" data-lg-action="close">Giữ bản ghi</button>' +
      '<button type="submit" class="btn lg-destructive">Xác nhận hủy</button></footer></form>');
    const form = el.querySelector('form');
    form.querySelector('[data-lg-action="close"]:last-of-type')?.focus();
    form.onsubmit = async event => {
      event.preventDefault();
      const submit = form.querySelector('[type=submit]');
      if (submit.disabled) return;
      submit.disabled = true;
      try {
        const nextRows = await runTransaction(async store => {
          const target = await idbReq(store.get(id));
          if (!target) throw new Error('Không tìm thấy bản ghi quyên góp.');
          if (!target.voided) {
            await idbReq(store.put({
              ...target,
              voided: true,
              voidedAt: new Date().toISOString(),
            }));
          }
          return await idbReq(store.getAll());
        });
        rows = nextRows.map(sanitizeRow).filter(Boolean);
        await finish('Đã hủy bản ghi và cập nhật tổng tiền.');
      } catch (error) {
        errorIn(form, error?.message || 'Chưa hủy được bản ghi.');
      } finally {
        submit.disabled = false;
      }
    };
  }

  function exportJson() {
    if (loadError) { ui().toast(loadError); return; }
    const payload = {
      schema: 'maiam-local-ledger-v1',
      exportedAt: new Date().toISOString(),
      storage: 'browser-local-only',
      donations: sorted(all()),
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `so-dong-hanh-rieng-tu-${today()}.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    ui().toast('Đã tải tệp sao lưu JSON về thiết bị của bạn.');
  }

  function openImportPreview(importedRows) {
    const existingIds = new Set(rows.map(r => r.id));
    const newCount = importedRows.filter(r => !existingIds.has(r.id)).length;
    const dupCount = importedRows.length - newCount;

    const el = showDialog('<form class="lg-form">' + formHeader('Nhập sổ từ tệp JSON') +
      '<p class="lg-confirm-description">Đọc được <strong>' + importedRows.length + '</strong> giao dịch hợp lệ' +
      (rows.length ? ' (<strong>' + newCount + '</strong> mã mới, <strong>' + dupCount + '</strong> mã đã có trên máy này).' : '.') + '</p>' +
      '<div class="lg-import-options" role="radiogroup" aria-label="Chế độ nhập sổ">' +
        '<label class="lg-radio"><input type="radio" name="importMode" value="merge" checked><span><strong>Gộp thêm vào sổ hiện tại</strong><small>Giữ các khoản đang có trên trình duyệt và thêm hoặc cập nhật theo mã giao dịch.</small></span></label>' +
        '<label class="lg-radio"><input type="radio" name="importMode" value="replace"><span><strong>Thay thế toàn bộ sổ trên thiết bị này</strong><small>Xóa ' + rows.length + ' khoản hiện có và chỉ giữ ' + importedRows.length + ' khoản từ tệp JSON.</small></span></label>' +
      '</div>' +
      '<p role="alert" class="lg-warning" data-lg-error hidden></p>' +
      '<footer><button type="button" class="btn btn-quiet" data-lg-action="close">Hủy</button>' +
      '<button type="submit" class="btn btn-primary">Xác nhận nhập sổ</button></footer></form>');
    const form = el.querySelector('form');
    form.onsubmit = async event => {
      event.preventDefault();
      const mode = form.elements.importMode.value === 'replace' ? 'replace' : 'merge';
      const submit = form.querySelector('[type=submit]');
      if (submit.disabled) return;
      submit.disabled = true;
      try {
        const nextRows = await runTransaction(async store => {
          if (mode === 'replace') {
            await idbReq(store.clear());
          } else {
            const current = await idbReq(store.getAll());
            const merged = new Map(current.map(r => [r.id, r]));
            for (const row of importedRows) merged.set(row.id, row);
            const activeTotal = [...merged.values()].reduce((s, r) => s + (r.voided ? 0 : r.amount), 0);
            if (!Number.isSafeInteger(activeTotal)) {
              throw new Error('Tổng tiền sau khi gộp vượt giới hạn tính chính xác cho phép.');
            }
          }
          for (const row of importedRows) {
            await idbReq(store.put(row));
          }
          return await idbReq(store.getAll());
        });
        rows = nextRows.map(sanitizeRow).filter(Boolean);
        await finish('Đã nhập ' + importedRows.length + ' giao dịch vào sổ trên thiết bị này.');
      } catch (error) {
        errorIn(form, error?.message || 'Chưa nhập được tệp JSON.');
      } finally {
        submit.disabled = false;
      }
    };
  }

  async function handleImportFile(input) {
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    if (file.size > MAX_IMPORT_BYTES) {
      ui().toast('Tệp JSON vượt quá giới hạn 5 MB.');
      return;
    }
    let parsed;
    try {
      parsed = JSON.parse(await file.text());
    } catch {
      ui().toast('Tệp không đúng định dạng JSON hợp lệ.');
      return;
    }
    const rawList = Array.isArray(parsed) ? parsed : (parsed && typeof parsed === 'object' && Array.isArray(parsed.donations) ? parsed.donations : null);
    if (!rawList || !rawList.length) {
      ui().toast('Tệp JSON không chứa danh sách giao dịch hợp lệ.');
      return;
    }
    const seenIds = new Set();
    const cleanRows = [];
    let activeSum = 0;
    for (const item of rawList) {
      const clean = sanitizeRow(item);
      if (!clean || seenIds.has(clean.id)) {
        ui().toast('Tệp chứa bản ghi không hợp lệ hoặc trùng mã giao dịch. Không có thay đổi nào được ghi.');
        return;
      }
      if (!clean.voided) {
        if (!Number.isSafeInteger(activeSum + clean.amount)) {
          ui().toast('Tổng số tiền trong tệp vượt giới hạn tính chính xác.');
          return;
        }
        activeSum += clean.amount;
      }
      seenIds.add(clean.id);
      cleanRows.push(clean);
    }
    openImportPreview(cleanRows);
  }

  function openClearConfirm() {
    if (!rows.length) return;
    const el = showDialog('<form class="lg-form">' + formHeader('Xóa toàn bộ sổ trên thiết bị này?') +
      '<p class="lg-confirm-description">Thao tác này sẽ xóa vĩnh viễn <strong>' + rows.length + '</strong> giao dịch đang lưu trong trình duyệt này.</p>' +
      '<p class="lg-modal-note">Nếu chưa sao lưu, hãy quay lại và bấm Xuất JSON trước khi xóa.</p>' +
      '<p role="alert" class="lg-warning" data-lg-error hidden></p>' +
      '<footer><button type="button" class="btn btn-quiet" data-lg-action="close">Quay lại</button>' +
      '<button type="submit" class="btn lg-destructive">Xóa toàn bộ sổ</button></footer></form>');
    const form = el.querySelector('form');
    form.querySelector('[data-lg-action="close"]:last-of-type')?.focus();
    form.onsubmit = async event => {
      event.preventDefault();
      const submit = form.querySelector('[type=submit]');
      if (submit.disabled) return;
      submit.disabled = true;
      try {
        await runTransaction(async store => {
          await idbReq(store.clear());
        });
        rows = [];
        filters = blankFilters();
        await finish('Đã xóa toàn bộ sổ cá nhân khỏi trình duyệt này.');
      } catch (error) {
        errorIn(form, error?.message || 'Chưa xóa được dữ liệu sổ.');
      } finally {
        submit.disabled = false;
      }
    };
  }

  function bind() {
    if (bound) return;
    bound = true;
    if ('BroadcastChannel' in window) {
      channel = new BroadcastChannel(CHANNEL_NAME);
      channel.onmessage = () => reload();
    }
    const dlg = dialog();
    if (dlg) {
      dlg.addEventListener('cancel', event => {
        event.preventDefault();
        closeDialog(dlg);
      });
      if (!('closedBy' in HTMLDialogElement.prototype)) {
        dlg.addEventListener('click', event => {
          if (event.target !== dlg) return;
          const rect = dlg.getBoundingClientRect();
          const inside = rect.top <= event.clientY && event.clientY <= rect.top + rect.height &&
            rect.left <= event.clientX && event.clientX <= rect.left + rect.width;
          if (!inside) closeDialog(dlg);
        });
      }
    }

    document.addEventListener('change', event => {
      if (event.target.matches?.('[data-lg-import-file]')) {
        handleImportFile(event.target);
      }
    });

    document.addEventListener('click', event => {
      const periodBtn = event.target.closest?.('[data-lg-period]');
      if (periodBtn) {
        const range = periodRange(periodBtn.dataset.lgPeriod);
        filters = { ...filters, from: range.from, to: range.to };
        ui().render();
        return;
      }
      const bdBtn = event.target.closest?.('[data-lg-breakdown]');
      if (bdBtn) {
        breakdownMode = bdBtn.dataset.lgBreakdown;
        ui().render();
        document.querySelector('[data-lg-breakdown="' + breakdownMode + '"]')?.focus({ preventScroll: true });
        return;
      }
      const button = event.target.closest?.('[data-lg-action]');
      if (!button) return;
      switch (button.dataset.lgAction) {
        case 'create': openForm(); break;
        case 'void': openVoid(button.dataset.id); break;
        case 'close': closeDialog(); break;
        case 'case': ui().openCase(button.dataset.id); break;
        case 'reset': filters = blankFilters(); ui().render(); break;
        case 'refresh': reload(); break;
        case 'export': exportJson(); break;
        case 'import': document.querySelector('[data-lg-import-file]')?.click(); break;
        case 'clear-all': openClearConfirm(); break;
      }
    });

    document.addEventListener('submit', event => {
      const form = event.target;
      if (!form.matches('[data-lg-filters]')) return;
      event.preventDefault();
      const { from, to, caseId } = form.elements;
      if (from.value && to.value && to.value < from.value) {
        ui().toast('Ngày kết thúc phải từ ngày bắt đầu trở đi.');
        to.focus();
        return;
      }
      filters = { from: from.value, to: to.value, caseId: caseId.value };
      ui().render();
    });
  }

  window.Ledger = {
    init,
    reload,
    syncCasesIndex,
    active,
    all,
    hasEntries,
    render,
    history,
    openForm,
    bind,
    problem: () => loadError,
  };
})();
