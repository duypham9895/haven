/* The two prototype modes keep independent browser-local ledgers. */
(() => {
  'use strict';

  const prefix = 'maiam.prototype.ledger.v1.';
  const ui = () => window.UI;
  const esc = value => ui().esc(String(value ?? ''));
  const money = value => ui().money(value);
  const day = value => ui().day(value);
  const fold = value => String(value).normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase().trim();
  const blankFilters = () => ({ from: '', to: '', caseId: '' });
  const today = () => new Intl.DateTimeFormat('sv-SE', {timeZone: 'Asia/Ho_Chi_Minh', year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  let mode, rows = [], filters = blankFilters(), storageError = '', bound = false;
  let caseIndex = new Map();

  function validDate(text) {
    if (typeof text !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
    const date = new Date(text + 'T12:00:00Z');
    return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === text;
  }

  function exampleRows() {
    const entries = [
      [0, '2026-10-04', 200000], [0, '2026-10-18', 300000], [1, '2026-10-22', 150000],
      [6, '2026-09-13', 250000], [2, '2026-08-16', 100000], [1, '2026-11-06', 250000],
      [9, '2026-11-15', 200000], [5, '2026-11-21', 300000],
    ];
    return entries.flatMap(([index, date, amount], n) => {
      const person = ui().cases[index];
      return person ? [{ id: 'demo-gift-' + (n + 1), caseId: person.id, caseName: person.name,
        date, amount, note: '', voided: false, createdAt: date + 'T03:00:00.000Z' }] : [];
    });
  }

  function readStore() {
    let raw;
    try { raw = localStorage.getItem(prefix + mode); }
    catch { throw new Error('Trình duyệt đang chặn bộ nhớ của sổ. Hãy mở prototype bằng đường dẫn localhost trong cửa sổ riêng của bạn.'); }
    if (raw === null) return mode === 'demo' ? exampleRows() : [];
    let data;
    try { data = JSON.parse(raw); } catch { /* The validation below also handles invalid JSON. */ }
    const ids = new Set();
    const valid = Array.isArray(data) && data.every(item => {
      if (!item || typeof item.id !== 'string' || !item.id || ids.has(item.id) ||
          typeof item.caseId !== 'string' || !item.caseId || typeof item.caseName !== 'string' ||
          !validDate(item.date) || !Number.isSafeInteger(item.amount) || item.amount <= 0 ||
          typeof item.voided !== 'boolean' || typeof item.note !== 'string' ||
          typeof item.createdAt !== 'string' || !Number.isFinite(Date.parse(item.createdAt))) return false;
      ids.add(item.id);
      return true;
    });
    if (!valid) throw new Error('Dữ liệu sổ trong trình duyệt không đọc được. Đang tạm khóa ghi để giữ bản đã lưu. Kiểm tra bộ nhớ trình duyệt rồi tải lại trang.');
    return data;
  }

  function load() {
    try { rows = readStore(); storageError = ''; }
    catch (error) { rows = []; storageError = error.message; }
  }

  function init(nextMode) {
    mode = nextMode === 'demo' ? 'demo' : 'local';
    caseIndex = new Map(ui().cases.map(person => [person.id, person]));
    filters = blankFilters();
    load();
  }

  const all = () => rows.map(item => ({ ...item }));
  const active = () => all().filter(item => !item.voided);
  const personLabel = person => person.name + ' · Tập ' + (person.episode ?? 'chưa rõ') + ' · ' + person.id;
  const personName = row => caseIndex.get(row.caseId)?.name || row.caseName;
  const sorted = list => [...list].sort((a, b) => b.date.localeCompare(a.date) || b.createdAt.localeCompare(a.createdAt));

  async function changeStore(update, originalMode) {
    if (originalMode !== mode) throw new Error('Chế độ dữ liệu đã đổi. Hãy mở lại biểu mẫu.');
    const key = prefix + mode;
    if (!navigator.locks) throw new Error('Hãy mở prototype qua localhost bằng trình duyệt hỗ trợ Web Locks để lưu khoản góp an toàn giữa các tab.');
    return navigator.locks.request(key, () => {
      if (originalMode !== mode) throw new Error('Chế độ dữ liệu đã đổi. Hãy mở lại biểu mẫu.');
      const current = readStore();
      const updated = update(current);
      if (updated !== current) {
        try { localStorage.setItem(key, JSON.stringify(updated)); }
        catch { throw new Error('Trình duyệt chưa lưu được thay đổi. Kiểm tra dung lượng hoặc quyền lưu trữ rồi thử lại.'); }
      }
      rows = updated;
      storageError = '';
    });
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
      const meta = showPerson ? esc(day(row.date)) + ' · ' + esc(row.caseId) : 'Khoản đã ghi';
      const note = row.note ? '<p class="lg-note">' + esc(row.note) + '</p>' : '';
      const status = row.voided ? '<span class="lg-voided">Đã hủy</span>' :
        '<button type="button" class="lg-text" data-lg-action="void" data-id="' + esc(row.id) + '" aria-label="Hủy khoản ' +
          esc(money(row.amount) + ' ngày ' + day(row.date)) + '">Hủy</button>';
      return '<li class="lg-transaction' + (row.voided ? ' is-void' : '') + '"><div><strong>' + name +
        '</strong><small>' + meta + '</small>' + note + '</div><div class="lg-trailing"><strong>' +
        esc(money(row.amount)) + '</strong>' + status + '</div></li>';
    }).join('') + '</ul>';
  }

  function history(caseId) {
    if (storageError) return '<p role="alert" class="lg-warning">' + esc(storageError) + '</p>';
    return transactionList(rows.filter(row => row.caseId === caseId), false);
  }

  function byCase(list) {
    const groups = new Map();
    for (const row of list) {
      const summary = groups.get(row.caseId) || {caseId: row.caseId, name: personName(row), total: 0, count: 0, latest: row.date};
      summary.total += row.amount;
      summary.count++;
      if (row.date > summary.latest) summary.latest = row.date;
      groups.set(row.caseId, summary);
    }
    return [...groups.values()].sort((a, b) => b.total - a.total || a.name.localeCompare(b.name, 'vi') || a.caseId.localeCompare(b.caseId));
  }

  function barChart(list) {
    const months = new Map();
    for (const row of list) {
      const month = row.date.slice(0, 7);
      months.set(month, (months.get(month) || 0) + row.amount);
    }
    if (!months.size) return '<p class="lg-empty">Biểu đồ sẽ xuất hiện khi có khoản góp trong kỳ.</p>';
    const maximum = Math.max(...months.values());
    return '<div class="lg-bars">' + [...months.keys()].sort().map(month => {
      const label = month.slice(5) + '/' + month.slice(0, 4);
      const total = months.get(month);
      return '<div class="lg-bar"><span>' + esc(label) + '</span><span class="lg-track" aria-hidden="true"><i style="width:' +
        (100 * total / maximum).toFixed(2) + '%"></i></span><strong>' + esc(money(total)) + '</strong></div>';
    }).join('') + '</div>';
  }

  function render() {
    if (storageError) return '<section class="lg-view"><h1>Sổ của tôi</h1><p class="lg-warning" role="alert">' + esc(storageError) + '</p></section>';
    const list = rows.filter(matching), live = list.filter(row => !row.voided), recipients = byCase(live);
    const anyFilter = Boolean(filters.from || filters.to || filters.caseId);
    const choices = byCase(rows).map(row => {
      const person = caseIndex.get(row.caseId);
      return '<option value="' + esc(row.caseId) + '"' + (row.caseId === filters.caseId ? ' selected' : '') +
        '>' + esc(person ? personLabel(person) : row.name + ' · ' + row.caseId) + '</option>';
    }).join('');
    const grouped = recipients.length ? '<div class="lg-people">' + recipients.map(item => {
      const person = caseIndex.get(item.caseId);
      const label = person ? '<button class="lg-person-link" data-lg-action="case" data-id="' + esc(item.caseId) + '">' +
        esc(item.name) + '</button>' : '<strong>' + esc(item.name) + '</strong>';
      return '<div class="lg-person"><div>' + label + '<small>' + esc(item.caseId) + ' · ' + item.count +
        ' lượt · Gần nhất ' + esc(day(item.latest)) + '</small></div><strong>' + esc(money(item.total)) + '</strong></div>';
    }).join('') + '</div>' : '<p class="lg-empty">' + (anyFilter ? 'Không có khoản góp còn hiệu lực trong bộ lọc này.' :
      'Ghi khoản đầu tiên để xem số tiền theo từng hồ sơ.') + '</p>';
    return '<section class="lg-view">' +
      '<div class="lg-title"><div><h1>Sổ của tôi</h1><p>Tra cứu số tiền và từng lần hỗ trợ đã ghi.</p></div>' +
      '<button class="btn btn-primary" data-lg-action="create" type="button">+ Ghi khoản đã góp</button></div>' +
      '<form class="lg-filters panel" data-lg-filters><label>Từ ngày<input type="date" name="from" value="' + esc(filters.from) +
      '"></label><label>Đến ngày<input type="date" name="to" value="' + esc(filters.to) + '"></label>' +
      '<label>Người nhận<select name="caseId"><option value="">Tất cả hồ sơ</option>' + choices +
      '</select></label><button type="submit" class="btn btn-quiet">Lọc sổ</button>' +
      (anyFilter ? '<button type="button" class="lg-text" data-lg-action="reset">Xóa lọc</button>' : '') + '</form>' +
      '<div class="lg-stats panel">' + metric('Tổng đã ghi', money(live.reduce((sum, r) => sum + r.amount, 0))) +
      metric('Lượt góp', live.length) + metric('Hồ sơ đã góp', recipients.length) + '</div>' +
      '<div class="lg-grid"><section class="lg-box panel"><h2>Người nhận</h2>' + grouped + '</section>' +
      '<section class="lg-box panel"><h2>Số tiền theo tháng</h2>' + barChart(live) + '</section></div>' +
      '<section class="lg-box panel"><h2>Lịch sử giao dịch</h2>' + transactionList(list, true) + '</section></section>';
  }

  function dialog() {
    return document.getElementById('gift-dialog');
  }

  function showDialog(html) {
    const el = dialog();
    if (!el) throw new Error('Thiếu hộp thoại ghi khoản.');
    el.classList.add('lg-dialog');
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
      '<button type="button" aria-label="Đóng biểu mẫu" class="lg-close" data-lg-action="close">×</button></div>';
  }

  function finish(message) {
    dialog().close();
    ui().render();
    document.getElementById('main').focus({preventScroll:true});
    ui().toast(message);
  }

  function openForm(caseId) {
    if (storageError) { ui().toast(storageError); return; }
    if (!ui().cases.length) { ui().toast('Cần có ít nhất một hồ sơ để ghi khoản góp.'); return; }
    const originalMode = mode, requestId = crypto.randomUUID();
    const maxDate = today();
    const el = showDialog('<form class="lg-form">' + formHeader('Ghi khoản đã góp') +
      '<p class="lg-modal-note">Giao dịch thử được lưu trong trình duyệt này.</p>' +
      '<label>Tìm hồ sơ<input name="search" type="search" placeholder="Tên, mã hồ sơ hoặc tập"></label>' +
      '<label>Người nhận<select name="caseId" required></select></label>' +
      '<div class="lg-form-pair"><label>Số tiền (₫)<input name="amount" type="number" inputmode="numeric" min="1" step="1" max="9007199254740991" required placeholder="200000"></label>' +
      '<label>Ngày thực góp<input name="date" type="date" value="' + esc(maxDate) + '" max="' + esc(maxDate) + '" required></label></div>' +
      '<label>Ghi chú (tùy chọn)<textarea name="note" rows="2" maxlength="300" placeholder="Nội dung cần nhớ"></textarea></label>' +
      '<p class="lg-warning" role="alert" data-lg-error hidden></p>' +
      '<label class="lg-duplicate" hidden><input name="duplicate" type="checkbox">Đây là một khoản góp riêng, dù trùng ngày và số tiền.</label>' +
      '<footer><button type="button" class="btn btn-quiet" data-lg-action="close">Quay lại</button>' +
      '<button type="submit" class="btn btn-primary">Lưu khoản góp</button></footer></form>');
    const form = el.querySelector('form');
    const { search, amount, date, note, duplicate } = form.elements;
    const choice = form.elements.caseId;
    const duplicateLabel = duplicate.closest('label');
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
    if (caseId) amount.focus(); else search.focus();
    search.addEventListener('input', () => options(choice.value));
    let pending = false, duplicateFor = '';
    form.addEventListener('input', event => {
      if (event.target !== duplicate) { duplicate.checked = false; duplicateLabel.hidden = true; duplicateFor = ''; errorIn(form, ''); }
    });
    form.onsubmit = async event => {
      event.preventDefault();
      if (pending) return;
      const person = caseIndex.get(choice.value);
      const value = Number(amount.value);
      const actualDate = date.value, memo = note.value.trim();
      if (!person || !Number.isSafeInteger(value) || value <= 0 || !validDate(actualDate) || actualDate > today()) {
        errorIn(form, 'Vui lòng kiểm tra người nhận, số tiền VND nguyên dương và ngày thực góp.'); return;
      }
      const fingerprint = JSON.stringify([person.id, value, actualDate]);
      const submit = form.querySelector('[type=submit]');
      pending = true; submit.disabled = true;
      try {
        await changeStore(current => {
          const previous = current.find(row => row.id === requestId);
          if (previous) {
            if (previous.caseId === person.id && previous.date === actualDate && previous.amount === value && previous.note === memo) return current;
            throw new Error('Yêu cầu đã được ghi với nội dung khác. Hãy mở lại biểu mẫu.');
          }
          const exists = current.some(row => !row.voided && row.caseId === person.id && row.amount === value && row.date === actualDate);
          if (exists && (!duplicate.checked || duplicateFor !== fingerprint)) {
            duplicateLabel.hidden = false;
            duplicateFor = fingerprint;
            throw new Error('Đã có một khoản cùng người nhận, ngày và số tiền. Hãy kiểm tra trước khi ghi thêm.');
          }
          if (!Number.isSafeInteger(current.reduce((sum, row) => sum + (row.voided ? 0 : row.amount), value))) {
            throw new Error('Tổng tiền vượt giới hạn tính chính xác của bản thử.');
          }
          return [...current, {id: requestId, caseId: person.id, caseName: person.name, date: actualDate, amount: value,
            note: memo, createdAt: new Date().toISOString(), voided: false}];
        }, originalMode);
        finish('Đã lưu khoản góp thử ' + money(value) + '.');
      } catch (error) { errorIn(form, error.message); }
      finally { pending = false; submit.disabled = false; }
    };
  }

  function openVoid(id) {
    const row = rows.find(item => item.id === id && !item.voided);
    if (!row) return;
    const originalMode = mode;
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
        await changeStore(current => {
          const target = current.find(item => item.id === id);
          if (!target || target.voided) return current;
          return current.map(item => item.id === id ? {...item, voided: true, voidedAt: new Date().toISOString()} : item);
        }, originalMode);
        finish('Đã hủy bản ghi và cập nhật tổng tiền.');
      } catch (error) { errorIn(form, error.message); }
      finally { submit.disabled = false; }
    };
  }

  function bind() {
    if (bound) return;
    bound = true;
    document.addEventListener('click', event => {
      const button = event.target.closest?.('[data-lg-action]');
      if (!button) return;
      switch (button.dataset.lgAction) {
        case 'create': openForm(); break;
        case 'void': openVoid(button.dataset.id); break;
        case 'close': dialog().close(); break;
        case 'case': ui().openCase(button.dataset.id); break;
        case 'reset': filters = blankFilters(); ui().render(); break;
      }
    });
    document.addEventListener('submit', event => {
      const form = event.target;
      if (!form.matches('[data-lg-filters]')) return;
      event.preventDefault();
      const { from, to, caseId } = form.elements;
      if (from.value && to.value && to.value < from.value) {
        ui().toast('Ngày kết thúc phải từ ngày bắt đầu trở đi.'); to.focus(); return;
      }
      filters = {from: from.value, to: to.value, caseId: caseId.value};
      ui().render();
    });
    window.addEventListener('storage', event => {
      if (event.key !== null && event.key !== prefix + mode) return;
      load(); ui().render();
    });
  }

  window.Ledger = {init, active, all, render, history, openForm, bind, problem: () => storageError};
})();
