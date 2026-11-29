/* Catalog and case detail views. Personal donation stats appear only when stored locally on this device. */
(() => {
  'use strict';
  const UNKNOWN = '__unknown';
  const RECENT_30 = '__recent30';
  const PAGE_SIZE = 12;
  const emptyFilters = {
    q: '',
    priority: '',
    need: '',
    parentStatus: '',
    given: '',
    province: '',
    group: '',
    episode: '',
    year: '',
    review: false,
    hasBankOnly: false,
    status: 'active',
    sort: 'date_desc',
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
  const showPersonal = () => !Ledger.problem() && Ledger.hasEntries();

  function recentCutoff(rows = UI.cases) {
    let latest = '';
    for (const row of rows) {
      if (row.status !== 'active') continue;
      const iso = text(row.date).slice(0, 10);
      if (/^\d{4}-\d{2}-\d{2}$/.test(iso) && iso > latest) latest = iso;
    }
    if (!latest && UI.asOf && !Number.isNaN(Date.parse(UI.asOf))) {
      latest = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date(UI.asOf));
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(latest)) return '';
    return new Date(Date.parse(latest + 'T00:00:00Z') - 29 * 86400000).toISOString().slice(0, 10);
  }

  const reviewReasonText = reason => {
    if (!reason) return '';
    const map = {
      no_account: 'Thiếu STK',
      trung_stk: 'Trùng STK',
      acct_unverified: 'STK chưa rõ',
      multi_acct_annot: 'Nhiều ghi chú STK',
      no_story: 'Thiếu nội dung',
    };
    return String(reason)
      .split(',')
      .map(part => map[part.trim()] || part.trim())
      .filter(Boolean)
      .join(' · ');
  };

  function reset() {
    filters = { ...emptyFilters };
    page = 1;
    advanced = false;
  }

  function setFilters(next = {}) {
    reset();
    for (const key of Object.keys(emptyFilters)) {
      if (!(key in next)) continue;
      if (key === 'review' || key === 'hasBankOnly') {
        filters[key] = next[key] === true || next[key] === 'true';
      } else {
        filters[key] = text(next[key]);
      }
    }
    if (!['active', 'vanished', 'all'].includes(filters.status)) filters.status = 'active';
    if (!['date_desc', 'priority_desc', 'unfunded_first', 'episode_desc'].includes(filters.sort)) filters.sort = 'date_desc';
    advanced = Boolean(
      filters.province || filters.group || filters.episode || filters.year ||
      filters.review || filters.hasBankOnly || filters.status !== 'active'
    );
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
    return `<label class="cc-field"><span>${esc(title)}</span>
      <select data-cc-filter="${key}">${all ? '<option value="">' + esc(all) + '</option>' : ''}${entries}</select></label>`;
  }

  function fixed(key, values) {
    return Object.entries(values).map(([value, label]) =>
      '<option value="' + esc(value) + '"' + (filters[key] === value ? ' selected' : '') + '>' + esc(label) + '</option>').join('');
  }

  function matchesPriority(record, value) {
    if (!value) return true;
    if (value === UNKNOWN) return record.priority == null;
    if (value === '1-3') return record.priority != null && record.priority <= 3;
    if (value === '1-2') return record.priority != null && record.priority <= 2;
    return String(record.priority ?? '') === value;
  }

  function filterRows(stats, includePersonal) {
    const query = fold(filters.q);
    const cutoff = filters.year === RECENT_30 ? recentCutoff(UI.cases) : '';
    const list = UI.cases.filter(record => {
      if (filters.status !== 'all' && record.status !== filters.status) return false;
      if (filters.review && !record.review) return false;
      if (filters.hasBankOnly && !record.hasBankInfo) return false;
      if (!matchesPriority(record, filters.priority)) return false;
      if (includePersonal) {
        const gotGift = stats.has(record.id);
        if ((filters.given === 'yes' && !gotGift) || (filters.given === 'no' && gotGift)) return false;
      }
      if (filters.year === RECENT_30) {
        const iso = text(record.date).slice(0, 10);
        if (!/^\d{4}-\d{2}-\d{2}$/.test(iso) || !cutoff || iso < cutoff) return false;
      } else if (filters.year && (sourceYear(record) || UNKNOWN) !== filters.year) {
        return false;
      }
      const dims = {
        need: record.need,
        parentStatus: record.parentStatus,
        province: record.province,
        group: record.group,
        episode: record.episode,
      };
      for (const [key, value] of Object.entries(dims)) {
        if (filters[key] && (text(value) || UNKNOWN) !== filters[key]) return false;
      }
      if (!query) return true;
      return [
        record.name, record.id, record.summary, record.illness,
        record.address, record.province, record.need, record.needDetail,
      ].some(v => fold(v).includes(query));
    });

    return list.sort((a, b) => {
      if (filters.sort === 'priority_desc') {
        const dp = (b.priority ?? -1) - (a.priority ?? -1);
        if (dp !== 0) return dp;
      } else if (includePersonal && filters.sort === 'unfunded_first') {
        const ga = stats.has(a.id) ? 1 : 0;
        const gb = stats.has(b.id) ? 1 : 0;
        if (ga !== gb) return ga - gb;
        const dp = (b.priority ?? -1) - (a.priority ?? -1);
        if (dp !== 0) return dp;
      } else if (filters.sort === 'episode_desc') {
        const de = (b.episode ?? -1) - (a.episode ?? -1);
        if (de !== 0) return de;
      }
      return text(b.date).localeCompare(text(a.date)) || collator.compare(a.name, b.name) || collator.compare(a.id, b.id);
    });
  }

  function hasFilters() {
    const personal = showPersonal();
    return Object.entries(emptyFilters).some(([key, value]) => {
      if (!personal && key === 'given') return false;
      if (!personal && key === 'sort' && filters.sort === 'unfunded_first') return false;
      return filters[key] !== value;
    });
  }

  function priorityTag(priority) {
    if (priority === 5) return '<span class="tag-urgent">Mức 5</span>';
    if (priority === 4) return '<span class="tag-warm">Mức 4</span>';
    if (priority != null) return '<span>Mức ' + esc(priority) + '</span>';
    return '<span>Chưa xếp mức</span>';
  }

  function resultMarkup() {
    const personal = showPersonal();
    const stats = giftStats();
    if (Ledger.problem() && filters.given) {
      return '<div class="cc-empty" role="alert">Chưa đọc được sổ trên trình duyệt để lọc theo khoản góp. <button data-cc-reset class="cc-link">Xóa bộ lọc</button></div>';
    }
    const rows = filterRows(stats, personal);
    const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
    page = Math.max(1, Math.min(page, pages));
    const offset = (page - 1) * PAGE_SIZE;
    const resetBtn = hasFilters() ? '<button class="cc-link" type="button" data-cc-reset>Xóa bộ lọc</button>' : '';
    const heading = `<div class="cc-result-title"><strong role="status">${viNumber(rows.length)} hồ sơ</strong>${resetBtn}</div>`;
    if (!rows.length) {
      return heading + '<div class="cc-empty"><strong>Không có hồ sơ phù hợp</strong><p>Thử đổi từ khóa hoặc xóa bớt bộ lọc.</p></div>';
    }

    const body = rows.slice(offset, offset + PAGE_SIZE).map(record => {
      const gift = stats.get(record.id);
      const name = esc(record.name);
      const code = esc(record.id);
      const ageSpan = record.age ? ' <span class="cc-age-inline">· ' + esc(record.age) + ' tuổi</span>' : '';
      const locText = [record.province || 'Chưa rõ tỉnh', record.parentStatus || null].filter(Boolean).join(' · ');
      const needText = [record.need || record.group || 'Chưa rõ nhu cầu', record.needDetail && record.needDetail !== record.need ? record.needDetail : null].filter(Boolean).join(' · ');
      const reasonTxt = record.review ? (reviewReasonText(record.reviewReason) || 'Cần đối chiếu') : '';
      const archiveTxt = isActive(record) ? '' : 'Đã lưu trữ';
      const amountCol = personal
        ? `<td class="cc-col-amount">${gift ? '<strong>' + esc(UI.money(gift.amount)) + '</strong><span class="cc-row-sub">' + gift.count + ' lượt</span>' : '<span>Chưa ghi</span>'}</td>`
        : '';

      return `<tr>
        <th scope="row">
          <button type="button" class="cc-person" data-cc-open="${code}">${name}</button>${ageSpan}
          <span class="cc-row-sub">${esc(episodeLabel(record))} · Mã ${code}</span>
          ${record.summary ? '<span class="cc-row-summary">' + esc(record.summary) + '</span>' : ''}
        </th>
        <td class="cc-col-context">
          <span>${esc(locText)}</span>
          <span class="cc-row-sub">${esc(needText)}</span>
        </td>
        <td class="cc-col-meta">
          ${priorityTag(record.priority)}
          <span class="cc-row-sub">${esc(dateLabel(record.date))}</span>
          ${reasonTxt ? '<span class="cc-row-sub cc-caution">' + esc(reasonTxt) + '</span>' : ''}
          ${archiveTxt ? '<span class="cc-row-sub">' + esc(archiveTxt) + '</span>' : ''}
        </td>
        ${amountCol}
      </tr>`;
    }).join('');

    return `${heading}
      <div class="cc-table-wrap" tabindex="0" role="region" aria-label="Danh sách hoàn cảnh">
        <table class="cc-table${personal ? '' : ' is-public'}">
          <thead><tr>
            <th scope="col">Hoàn cảnh &amp; tóm tắt</th>
            <th scope="col" class="cc-col-context">Địa phương &amp; nhu cầu</th>
            <th scope="col" class="cc-col-meta">Ưu tiên &amp; nguồn</th>
            ${personal ? '<th scope="col" class="cc-col-amount">Bạn đã ghi</th>' : ''}
          </tr></thead>
          <tbody>${body}</tbody>
        </table>
      </div>
      <nav class="cc-pages" aria-label="Phân trang hồ sơ">
        <span>${offset + 1}–${Math.min(offset + PAGE_SIZE, rows.length)} / ${viNumber(rows.length)} hồ sơ</span>
        <div>
          <button type="button" data-cc-page="-1" ${page <= 1 ? 'disabled' : ''}>Trước</button>
          <b>Trang ${page} / ${pages}</b>
          <button type="button" data-cc-page="1" ${page >= pages ? 'disabled' : ''}>Sau</button>
        </div>
      </nav>`;
  }

  function render() {
    const personal = showPersonal();
    if (!personal && filters.sort === 'unfunded_first') filters.sort = 'date_desc';
    const sortOptions = {
      date_desc: 'Mới nhất',
      priority_desc: 'Ưu tiên cao nhất',
      ...(personal ? { unfunded_first: 'Chưa góp trước' } : {}),
      episode_desc: 'Tập cao nhất',
    };

    return `<section class="cc-view" data-cc-screen>
      <header class="cc-head">
        <div>
          <h1>Hoàn cảnh</h1>
          <p class="cc-head-sub">Tìm theo tên, bệnh tật, địa phương hoặc lọc nhanh theo nhu cầu và mức độ gấp.</p>
        </div>
      </header>
      <div class="panel cc-filters">
        <div class="cc-top-row">
          <label class="cc-search">
            <span>Tìm hồ sơ</span>
            <span class="cc-search-wrap">
              ${UI.icon('search', 16)}
              <input type="search" data-cc-query value="${esc(filters.q)}" placeholder="Tên, mã, tóm tắt, bệnh tật, tỉnh..." autocomplete="off">
            </span>
          </label>
          ${select('sort', 'Sắp xếp', fixed('sort', sortOptions), '')}
        </div>
        <div class="cc-filter-row${personal ? '' : ' is-public'}">
          ${select('priority', 'Mức ưu tiên', fixed('priority', { '5': 'Mức 5 · Đặc biệt gấp', '4': 'Mức 4 · Cao', '1-3': 'Mức 1–3 · Trung bình', [UNKNOWN]: 'Chưa xếp mức' }))}
          ${select('need', 'Nhu cầu', options('need', r => r.need))}
          ${select('parentStatus', 'Tình trạng cha mẹ', options('parentStatus', r => r.parentStatus))}
          ${personal ? select('given', 'Khoản góp (trên máy này)', fixed('given', { yes: 'Đã ghi nhận', no: 'Chưa ghi nhận' })) : ''}
        </div>
        <details class="cc-more"${advanced ? ' open' : ''}>
          <summary>Lọc thêm theo tỉnh, tập và trạng thái ${UI.icon('chevron', 15)}</summary>
          <div class="cc-filter-row cc-additional">
            ${select('province', 'Tỉnh / thành', options('province', r => r.province))}
            ${select('group', 'Nhóm hoàn cảnh', options('group', r => r.group))}
            ${select('episode', 'Tập', options('episode', r => r.episode))}
            ${select('year', 'Thời gian đăng', `<option value="${RECENT_30}"${filters.year === RECENT_30 ? ' selected' : ''}>30 ngày gần nhất</option>` + options('year', sourceYear, yearOrder))}
            ${select('status', 'Trạng thái hồ sơ', fixed('status', { active: 'Đang kêu gọi', vanished: 'Đã lưu trữ', all: 'Tất cả hồ sơ' }), '')}
            <div class="cc-checks">
              <label class="cc-check"><input type="checkbox" data-cc-filter="hasBankOnly" ${filters.hasBankOnly ? 'checked' : ''}> Chỉ hiện hồ sơ có số tài khoản</label>
              <label class="cc-check"><input type="checkbox" data-cc-filter="review" ${filters.review ? 'checked' : ''}> Cần kiểm tra lại trên bài gốc</label>
            </div>
          </div>
        </details>
      </div>
      <div class="panel cc-results" data-cc-results>${resultMarkup()}</div>
    </section>`;
  }

  function verifiedLabel(instant) {
    if (!instant || Number.isNaN(Date.parse(instant))) return 'Chưa rõ';
    return new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date(instant));
  }

  function officialUrl(record) {
    if (!record.url) return '';
    try {
      const u = new URL(record.url);
      return u.protocol === 'https:' && ['maiamgiadinhviet.vn', 'www.maiamgiadinhviet.vn'].includes(u.hostname) &&
        !u.username && !u.password && !u.port && /^\/(?:hoan-canh|hoancanh)\/[^/]+\/?$/.test(u.pathname) ? u.href : '';
    } catch { return ''; }
  }

  function detailAlert(record) {
    const notes = [];
    if (!isActive(record)) {
      notes.push('Hồ sơ đã bị gỡ khỏi trang nguồn (Đã lưu trữ); không chuyển tiền vào bài viết cũ nếu chưa xác minh lại.');
    }
    if (!record.hasBankInfo) {
      notes.push('Bài gốc hiện chưa có thông tin số tài khoản.');
    }
    if (record.sharedCaseNote) {
      notes.push('Dùng chung STK với ' + record.sharedCaseNote + '. Đối chiếu kỹ trước khi chuyển để tránh góp trùng cùng hộ.');
    } else if (record.review && record.reviewReason && record.reviewReason !== 'no_account') {
      notes.push('Cần đối chiếu trực tiếp trên bài gốc (' + reviewReasonText(record.reviewReason) + ').');
    }
    if (!notes.length) return '';
    return `<p class="cc-alert" role="note">${esc(notes.join(' '))}</p>`;
  }

  function safeHeroImageUrl(raw) {
    if (!raw) return '';
    try {
      const u = new URL(raw);
      if (u.protocol !== 'https:' || u.hostname !== 'maiamgiadinhviet.vn' || u.username || u.password || u.port) return '';
      if (/TRUY-CAP-HOA-SEN-HOME|thumb-magdv/i.test(u.pathname)) return '';
      return u.toString();
    } catch { return ''; }
  }

  function safeEpisodeUrl(raw) {
    if (!raw) return '';
    try {
      const u = new URL(raw);
      return u.protocol === 'https:' && u.hostname === 'maiamgiadinhviet.vn' && !u.username && !u.password && !u.port ? u.toString() : '';
    } catch { return ''; }
  }

  function renderStoryPoint(pt) {
    const raw = String(pt || '').trim();
    const match = raw.match(/^([^:]{2,36}):\s*(.+)$/);
    if (match) {
      return '<li><strong>' + esc(match[1]) + ':</strong> ' + esc(match[2]) + '</li>';
    }
    return '<li>' + esc(raw) + '</li>';
  }

  function detail(id) {
    const record = UI.cases.find(c => c.id === id);
    const origin = window.history.state?.origin;
    const backLabel = origin === 'ledger' ? 'Sổ của tôi' : origin === 'overview' ? 'Tổng quan' : 'Danh sách hoàn cảnh';
    const back = '<button type="button" class="cc-back" data-cc-back>' + UI.icon('arrowLeft', 15) + ' ' + backLabel + '</button>';
    if (!record) return '<section class="cc-view" data-cc-screen>' + back + '<h1>Chưa tìm thấy hồ sơ</h1></section>';

    const detailData = UI.getCaseDetail(id);
    const gift = giftStats().get(id);
    const allCaseRows = Ledger.all().filter(r => r.caseId === id);
    const hasPersonalRows = allCaseRows.length > 0;
    const showMetrics = Boolean(gift?.count);
    const showGiftsSection = hasPersonalRows || Boolean(Ledger.problem());

    const link = officialUrl(record);
    const ytId = detailData?.youtubeId && /^[A-Za-z0-9_-]{11}$/.test(detailData.youtubeId) ? detailData.youtubeId : '';
    const ytUrl = ytId ? 'https://www.youtube.com/watch?v=' + encodeURIComponent(ytId) : '';
    const heroImg = safeHeroImageUrl(detailData?.imageUrl);
    const episodeLink = safeEpisodeUrl(detailData?.episodeUrl);
    const rawPoints = Array.isArray(detailData?.storyPoints) ? detailData.storyPoints.filter(p => typeof p === 'string' && p.trim()) : [];
    const summaryLower = String(record.summary || '').toLowerCase();
    const dedupedPoints = summaryLower
      ? rawPoints.filter(p => !summaryLower.includes(p.trim().slice(0, 50).toLowerCase()))
      : rawPoints;
    const storyPoints = dedupedPoints.length >= 2 ? dedupedPoints : rawPoints;

    const ageLabel = record.age ? record.age + ' tuổi' + (record.birthYear ? ' (sinh ' + record.birthYear + ')' : '') : (record.birthYear ? 'Sinh năm ' + record.birthYear : '');
    const areaBase = detailData?.coarsenedAddress || record.address || '';
    const areaParts = [];
    if (areaBase) areaParts.push(areaBase);
    if (record.province && !areaBase.toLowerCase().includes(record.province.toLowerCase())) areaParts.push(record.province);
    const locationStr = areaParts.join(', ') || 'Chưa rõ';
    const needStr = record.need ? (record.needDetail && record.needDetail !== record.need ? record.need + ' (' + record.needDetail + ')' : record.need) : (record.needDetail || 'Chưa rõ');
    const stkStr = record.hasBankInfo
      ? (record.accountCount > 1 ? 'Có ' + record.accountCount + ' tài khoản trên bài gốc' : 'Có STK trên bài gốc')
      : 'Chưa có STK trên bài gốc';
    const prioBase = record.priority != null ? 'Mức ' + record.priority + ' / 5' : 'Chưa xếp mức';
    const prioClass = record.priority === 5 ? ' class="tag-urgent"' : record.priority === 4 ? ' class="tag-warm"' : '';
    const prioHtml = '<span' + prioClass + '>' + esc(prioBase) + '</span>' +
      (detailData?.priorityReason ? '<span class="cc-prio-reason">' + esc(detailData.priorityReason) + '</span>' : '');

    const facts = [
      ['Mức độ ưu tiên', prioHtml, true, 'cc-fact-wide'],
      ['Tình trạng cha mẹ', record.parentStatus || 'Chưa rõ', false, ''],
      ['Nhu cầu cấp thiết', needStr, false, ''],
      ['Nhóm hoàn cảnh', record.group || 'Chưa rõ', false, ''],
      ['Địa phương', locationStr, false, ''],
      ['Người nhận hỗ trợ', detailData?.holderRelation || 'Chưa rõ', false, ''],
      ['Thông tin STK nguồn', stkStr + ' · Kiểm tra ' + verifiedLabel(record.verified), false, ''],
    ].map(([k, v, raw, cls]) => '<div' + (cls ? ' class="' + cls + '"' : '') + '><dt>' + esc(k) + '</dt><dd>' + (raw ? v : esc(v)) + '</dd></div>').join('');

    const metricsHtml = showMetrics
      ? `<div class="cc-detail-metrics">
          <div><span>Bạn đã ghi (máy này)</span><strong>${Ledger.problem() ? 'Chưa rõ' : esc(UI.money(gift?.amount || 0))}</strong></div>
          <div><span>Số lượt góp</span><strong>${Ledger.problem() ? 'Chưa rõ' : (gift?.count || 0)}</strong></div>
          <div><span>Lần góp gần nhất</span><strong>${Ledger.problem() ? 'Chưa rõ' : (gift?.latest ? esc(dateLabel(gift.latest)) : 'Chưa ghi nhận')}</strong></div>
        </div>`
      : '';

    const hasHeroBox = Boolean(record.summary || storyPoints.length || record.illness || heroImg);
    const pointsHtml = storyPoints.length
      ? '<ul class="cc-points">' + storyPoints.map(renderStoryPoint).join('') + '</ul>'
      : '';
    const figureHtml = heroImg
      ? `<figure class="cc-hero-figure">
          <img src="${esc(heroImg)}" alt="${esc('Ảnh hoàn cảnh ' + record.name)}" width="1200" height="800" fetchpriority="high" decoding="async" referrerpolicy="no-referrer">
          <figcaption>Ảnh từ bài gốc trên maiamgiadinhviet.vn</figcaption>
        </figure>`
      : '';

    const sameCases = Array.isArray(detailData?.sameEpisodeCases) ? detailData.sameEpisodeCases : [];
    const hasEpisodeBox = Boolean(detailData?.episodeCast || episodeLink || sameCases.length);
    const sameCasesHtml = sameCases.length
      ? `<div class="cc-related-wrap">
          <p class="cc-related-label">Cùng ${esc(episodeLabel(record))}</p>
          <ul class="cc-related-list">${sameCases.map(c => {
            const sub = [c.province, c.need].filter(Boolean).join(' · ');
            return `<li><button type="button" class="cc-related-btn" data-cc-open="${esc(c.id)}"><strong>${esc(c.name)}</strong>${sub ? '<span class="cc-related-sub">' + esc(sub) + '</span>' : ''}</button></li>`;
          }).join('')}</ul>
        </div>`
      : '';

    const giftsSectionHtml = showGiftsSection
      ? `<section class="panel cc-gifts">
          <h2>Các khoản bạn đã ghi (lưu riêng trên máy này)</h2>
          ${Ledger.problem() || hasPersonalRows ? Ledger.history(id) : ''}
        </section>`
      : '';

    return `<section class="cc-view" data-cc-screen data-cc-detail-id="${esc(id)}">
      ${back}
      <header class="cc-detail-head">
        <div class="cc-detail-identity">
          <h1>${esc(record.name)}</h1>
          <p class="cc-record-number">${esc(episodeLabel(record))} · Mã ${esc(id)} · Đăng ${esc(dateLabel(record.date))}${ageLabel ? ' · ' + esc(ageLabel) : ''}</p>
        </div>
        <div class="cc-detail-actions">
          ${link ? '<a class="btn btn-primary cc-act-primary" href="' + esc(link) + '" target="_blank" rel="noopener noreferrer">Mở bài gốc ' + UI.icon('arrowUpRight', 15) + '</a>' : ''}
          <button type="button" class="btn btn-tonal cc-act-ledger" data-cc-gift="${esc(id)}">${UI.icon('plus', 15)} Ghi sổ riêng</button>
          ${ytUrl ? '<a class="btn btn-ghost cc-act-video" href="' + esc(ytUrl) + '" target="_blank" rel="noopener noreferrer">' + UI.icon('playCircle', 16) + ' Xem phát sóng ' + UI.icon('arrowUpRight', 13) + '</a>' : ''}
        </div>
      </header>
      ${detailAlert(record)}
      ${hasHeroBox ? `<section class="panel cc-summary-box cc-story-hero ${heroImg ? 'has-media' : ''}">
        <div class="cc-story-copy">
          <h2>Tóm tắt hoàn cảnh</h2>
          ${record.summary ? '<p class="cc-summary-text">' + esc(record.summary) + '</p>' : ''}
          ${pointsHtml}
          ${record.illness ? '<p class="cc-illness-line"><strong>Tình trạng sức khỏe:</strong> ' + esc(record.illness) + '</p>' : ''}
        </div>
        ${figureHtml}
      </section>` : ''}
      ${metricsHtml}
      <section class="panel cc-info">
        <div class="cc-section-title">
          <h2>Thông tin hồ sơ</h2>
          ${link ? '<a class="cc-link" href="' + esc(link) + '" target="_blank" rel="noopener noreferrer">Đối chiếu STK trên bài gốc ' + UI.icon('arrowUpRight', 14) + '</a>' : ''}
        </div>
        <dl>${facts}</dl>
        <p class="cc-provenance">Nhãn nhu cầu, mức độ ưu tiên và tóm tắt được phân loại tự động từ bài viết gốc. Hệ thống không lưu số tài khoản ngân hàng; bạn hãy mở bài gốc để kiểm tra trước khi chuyển tiền.</p>
      </section>
      ${hasEpisodeBox ? `<section class="panel cc-episode-box">
        <div class="cc-section-title">
          <h2>Thông tin tập phát sóng</h2>
          ${episodeLink ? '<a class="cc-link" href="' + esc(episodeLink) + '" target="_blank" rel="noopener noreferrer">Xem tập trên maiamgiadinhviet.vn ' + UI.icon('arrowUpRight', 14) + '</a>' : ''}
        </div>
        ${detailData?.episodeCast ? '<p class="cc-episode-cast">' + esc(detailData.episodeCast) + '</p>' : ''}
        ${sameCasesHtml}
      </section>` : ''}
      ${giftsSectionHtml}
    </section>`;
  }

  function wireHeroImageFallback(screen) {
    const img = screen.querySelector('.cc-hero-figure img');
    if (!img || img.dataset.wired) return;
    img.dataset.wired = '1';
    const hideHero = () => {
      const fig = img.closest('.cc-hero-figure');
      const hero = img.closest('.cc-story-hero');
      fig?.remove();
      hero?.classList.remove('has-media');
    };
    if (img.complete && img.naturalWidth === 0) {
      hideHero();
      return;
    }
    img.addEventListener('error', hideHero, { once: true });
  }

  function bind(root = document) {
    const screen = root.matches?.('[data-cc-screen]') ? root : root.querySelector('[data-cc-screen]');
    if (!screen || screen.dataset.bound) return;
    screen.dataset.bound = '1';
    wireHeroImageFallback(screen);
    const detailId = screen.dataset.ccDetailId;
    if (detailId && !UI.getCaseDetail(detailId)) {
      UI.ensureCaseDetail(detailId).then(() => {
        const currentScreen = document.querySelector('[data-cc-screen][data-cc-detail-id]');
        if (!currentScreen || currentScreen.dataset.ccDetailId !== detailId) return;
        if (document.querySelector('dialog[open]')) return;
        UI.render();
      }).catch(() => {});
    }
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
      filters[key] = (key === 'review' || key === 'hasBankOnly') ? event.target.checked : event.target.value;
      page = 1;
      refreshResults();
    });
    screen.addEventListener('click', event => {
      const button = event.target.closest('button');
      if (button && screen.contains(button)) {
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
        return;
      }
      if (event.target.closest('a, input, select, summary')) return;
      const row = event.target.closest('.cc-table tbody tr');
      if (!row || !screen.contains(row) || window.getSelection()?.toString()) return;
      const openBtn = row.querySelector('[data-cc-open]');
      if (openBtn) UI.openCase(openBtn.dataset.ccOpen);
    });
  }

  window.Cases = { render, detail, bind, setFilters, reset, recentCutoff, RECENT_30 };
})();
