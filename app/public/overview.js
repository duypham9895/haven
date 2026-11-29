/* Overview workspace for public catalog insights and local private ledger entry. */
(() => {
  'use strict';
  let ranking = 'need';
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

  function filterAttrs(next) {
    return 'data-ov-filter="' + esc(JSON.stringify(next)) + '"';
  }

  function filterButton(key, value) {
    return 'data-filter-key="' + esc(key) + '" data-filter-value="' + esc(value) + '"';
  }

  function stat(symbol, tone, label, value, suffix, actionAttrs, title) {
    return `<button type="button" class="ov-stat panel ${tone}" ${actionAttrs} title="${esc(title)}">
      <span class="stat-head"><span class="stat-symbol">${icon(symbol, 18)}</span><span>${esc(label)}</span></span>
      <span class="stat-foot"><strong>${value}</strong><span class="stat-unit">${esc(suffix)}</span></span>
    </button>`;
  }

  function yearsChart(rows) {
    const data = counts(rows, 'year');
    const years = [...data.keys()].filter(x => x !== UNKNOWN).sort();
    const max = Math.max(1, ...years.map(x => data.get(x)));
    const step = Math.max(1, Math.ceil(max / 4 / 10) * 10);
    const cap = step * 4;
    const labels = [4, 3, 2, 1, 0].map(i => '<span>' + fmt(step * i) + '</span>').join('');
    const bars = years.map((year, i) => `<button type="button" class="year-col ${i === years.length - 1 ? 'year-last' : ''}"
      ${filterButton('year', year)} aria-label="Năm ${esc(year)}, ${data.get(year)} hồ sơ">
      <span class="year-fill" style="height:${100 * data.get(year) / cap}%"><b>${fmt(data.get(year))}</b></span>
      <span class="year-label">${esc(year)}</span></button>`).join('');
    return `<section class="panel ov-chart">
      <div class="chart-head">
        <div><h2>Hồ sơ theo năm đăng</h2><p class="overline">Theo thời gian</p></div>
        <span class="legend"><i></i> Số hồ sơ</span>
      </div>
      <div class="plot" role="group" aria-label="Chọn năm để mở danh sách">
        <div class="ticks">${labels}</div>
        <div class="plot-inner">
          <div class="gridlines" aria-hidden="true">${'<i></i>'.repeat(5)}</div>
          <div class="year-bars">${bars || 'Chưa có ngày đăng'}</div>
        </div>
      </div>
      <button type="button" class="chart-note" ${filterButton('year', UNKNOWN)}>
        ${icon('calendar', 15)} Chưa rõ ngày đăng <b>${fmt(data.get(UNKNOWN) || 0)} hồ sơ</b> ${icon('right', 15)}
      </button>
    </section>`;
  }

  function rankedChart(rows) {
    const provinceCount = [...counts(rows, 'province').keys()].filter(k => k !== UNKNOWN).length;
    const meta = {
      need: { overline: 'Theo nhu cầu cấp thiết', noun: 'nhu cầu', icon: 'layers', limit: 0 },
      parentStatus: { overline: 'Theo tình trạng cha mẹ', noun: 'tình trạng', icon: 'people', limit: 0 },
      province: { overline: provinceCount > 6 ? fmt(provinceCount) + ' tỉnh · 6 nhiều nhất' : 'Theo tỉnh/thành', noun: 'tỉnh', icon: 'pin', limit: 6 },
      group: { overline: 'Theo nhóm hoàn cảnh', noun: 'nhóm', icon: 'layers', limit: 0 },
    }[ranking] || { overline: 'Theo danh mục hoạt động', noun: 'mục', icon: 'layers', limit: 0 };

    const data = counts(rows, ranking);
    let entries = [...data].filter(([k]) => k !== UNKNOWN).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'vi'));
    if (meta.limit > 0) entries = entries.slice(0, meta.limit);
    const max = entries[0]?.[1] || 1;
    const list = entries.map(([name, n]) => `<button type="button" class="rank" ${filterButton(ranking, name)} aria-label="${esc(name)}, ${n} hồ sơ">
      <span>${esc(name)}</span><b>${fmt(n)}</b><i><em style="width:${100 * n / max}%"></em></i></button>`).join('');

    return `<section class="panel ov-chart ov-ranking">
      <div class="chart-head">
        <div><h2>Phân bố hồ sơ</h2><p class="overline">${esc(meta.overline)}</p></div>
        <div class="switch" role="group" aria-label="Phân bố theo">
          <button type="button" data-rank="need" aria-pressed="${ranking === 'need'}">Nhu cầu</button>
          <button type="button" data-rank="parentStatus" aria-pressed="${ranking === 'parentStatus'}">Cha mẹ</button>
          <button type="button" data-rank="province" aria-pressed="${ranking === 'province'}">Tỉnh</button>
          <button type="button" data-rank="group" aria-pressed="${ranking === 'group'}">Nhóm</button>
        </div>
      </div>
      <div class="rank-list">${list || 'Chưa có dữ liệu'}</div>
      <button type="button" class="chart-note" ${filterButton(ranking, UNKNOWN)}>
        ${icon(meta.icon, 15)} Chưa rõ ${esc(meta.noun)} <b>${fmt(data.get(UNKNOWN) || 0)} hồ sơ</b> ${icon('right', 15)}
      </button>
    </section>`;
  }

  function recentCard(rows) {
    const newest = [...rows]
      .sort((a, b) => String(b.date || '').localeCompare(String(a.date || '')) || (b.episode || 0) - (a.episode || 0) || b.id.localeCompare(a.id))
      .slice(0, 5);
    const items = newest.map(r => {
      const meta = [
        r.episode != null ? 'Tập ' + r.episode : null,
        r.date ? UI.day(r.date) : null,
        r.province || null,
        r.need || null,
      ].filter(Boolean).join(' · ');
      const prioTag = r.priority === 5 ? '<span class="tag-urgent">Mức 5</span>' : r.priority === 4 ? '<span class="tag-warm">Mức 4</span>' : '';
      return `<button type="button" class="recent-item" data-cc-open="${esc(r.id)}">
        <span class="recent-top">
          <span class="recent-name">${esc(r.name)}${r.age ? ' (' + esc(r.age) + ' tuổi)' : ''}</span>
          <span class="recent-meta">${prioTag ? prioTag + ' · ' : ''}${esc(meta)}</span>
        </span>
        ${r.summary ? '<span class="recent-summary">' + esc(r.summary) + '</span>' : ''}
      </button>`;
    }).join('');
    return `<section class="panel ov-card-pad">
      <div class="chart-head">
        <div><h2>Hoàn cảnh mới lên sóng</h2><p class="overline">Mới cập nhật gần đây</p></div>
        <button type="button" class="text-link" data-open-list>Xem tất cả ${icon('arrow', 14)}</button>
      </div>
      <div class="recent-list">${items || '<p class="hint">Chưa có dữ liệu.</p>'}</div>
    </section>`;
  }

  function priorityCard(rows, reviewCount, noBankCount, dupBankCount) {
    const countsByPrio = new Map();
    for (const r of rows) {
      const k = r.priority == null ? UNKNOWN : String(r.priority);
      countsByPrio.set(k, (countsByPrio.get(k) || 0) + 1);
    }
    const total = Math.max(1, rows.length);
    const segments = [
      { key: '5', label: 'Mức 5 · Đặc biệt gấp', cls: 'prio-seg-5', dot: '#954933', count: countsByPrio.get('5') || 0 },
      { key: '4', label: 'Mức 4 · Ưu tiên cao', cls: 'prio-seg-4', dot: '#b88a3b', count: countsByPrio.get('4') || 0 },
      { key: '1-3', label: 'Mức 1–3 · Trung bình', cls: 'prio-seg-3', dot: '#578069', count: (countsByPrio.get('3') || 0) + (countsByPrio.get('2') || 0) + (countsByPrio.get('1') || 0) },
      { key: UNKNOWN, label: 'Chưa xếp mức', cls: 'prio-seg-0', dot: '#d4d8cc', count: countsByPrio.get(UNKNOWN) || 0 },
    ];
    const bar = segments
      .filter(s => s.count > 0)
      .map(s => `<span class="${s.cls}" style="width:${(100 * s.count / total).toFixed(2)}%" title="${esc(s.label)}: ${s.count}"></span>`)
      .join('');
    const list = segments.map(s => `<button type="button" class="prio-row" ${filterButton('priority', s.key)}>
      <span class="prio-label"><span class="prio-dot" style="background:${s.dot}"></span>${esc(s.label)}</span>
      <b>${fmt(s.count)} hồ sơ (${Math.round(100 * s.count / total)}%)</b>
    </button>`).join('');
    return `<section class="panel ov-chart">
      <div class="chart-head">
        <div><h2>Mức độ ưu tiên</h2><p class="overline">Phân bổ theo mức độ khẩn cấp</p></div>
      </div>
      <div class="prio-bar" aria-hidden="true">${bar}</div>
      <div class="prio-list">${list}</div>
      <button type="button" class="chart-note" ${filterAttrs({ review: true })}>
        ${icon('alert', 15)} <span>Cần kiểm tra trên bài gốc <b>${fmt(reviewCount)} hồ sơ</b> (${fmt(noBankCount)} thiếu STK · ${fmt(dupBankCount)} trùng)</span> ${icon('right', 15)}
      </button>
    </section>`;
  }

  function render() {
    const rows = UI.cases.filter(r => r.status === 'active');
    const gifts = Ledger.active();
    const amount = gifts.reduce((s, r) => s + r.amount, 0);
    const supportedIds = new Set(gifts.map(r => r.caseId));
    const activeSupported = rows.filter(r => supportedIds.has(r.id)).length;
    const coveragePct = rows.length ? ((100 * activeSupported) / rows.length).toFixed(1).replace('.', ',') : '0';

    const hasPersonal = !Ledger.problem() && gifts.length > 0;
    const recentCutoffIso = Cases.recentCutoff(rows);
    const recentRows = recentCutoffIso
      ? rows.filter(r => {
        const iso = String(r.date || '').slice(0, 10);
        return /^\d{4}-\d{2}-\d{2}$/.test(iso) && iso >= recentCutoffIso;
      })
      : [];
    const latestEpisode = rows.reduce((m, r) => (r.episode != null && r.episode > m ? r.episode : m), -1);

    const episodes = new Set(rows.map(r => r.episode).filter(v => v != null)).size;
    const p5All = rows.filter(r => r.priority === 5);
    const p5Unfunded = p5All.filter(r => !supportedIds.has(r.id));
    const reviewRows = rows.filter(r => r.review);
    const noBankCount = rows.filter(r => !r.hasBankInfo).length;
    const dupBankCount = reviewRows.filter(r => String(r.reviewReason || '').includes('trung_stk')).length;

    const asOf = UI.asOf ? new Date(UI.asOf) : null;
    const validAsOf = Boolean(asOf && Number.isFinite(asOf.getTime()));
    const stamp = validAsOf
      ? new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }).format(asOf)
      : 'Chưa rõ';
    const old = validAsOf && Date.now() - asOf.getTime() > 3 * 86400000;

    const resumeSummary = Ledger.problem()
      ? esc(Ledger.problem())
      : gifts.length
        ? 'Chỉ lưu trên trình duyệt này · ' + esc(UI.money(amount)) + ' qua ' + fmt(gifts.length) + ' lượt (' + fmt(activeSupported) + ' / ' + fmt(rows.length) + ' hồ sơ, ' + coveragePct + '%).'
        : 'Bạn chưa ghi khoản nào trên trình duyệt này. Dữ liệu chỉ lưu cục bộ ở máy bạn, không ai khác thấy được.';

    return `<section class="overview">
      <div class="ov-cover">
        <div class="cover-art" aria-hidden="true"></div>
        <div class="cover-copy">
          <h1>Sổ đồng hành</h1>
          <p>Tra cứu hoàn cảnh từ maiamgiadinhviet.vn theo nhu cầu và mức độ gấp. Sổ quyên góp chỉ lưu riêng trên máy bạn.</p>
          <div class="cover-actions">
            <a class="btn btn-primary" href="#cases">Xem danh sách hoàn cảnh ${icon('arrow', 16)}</a>
            <button type="button" class="cover-link" data-lg-action="create">${icon('plus', 16)} Ghi sổ riêng</button>
          </div>
        </div>
      </div>

      <div class="ov-section-head">
        <h2>Tổng quan</h2>
        <span>${icon('clock', 15)} Cập nhật ${esc(stamp)} · ${fmt(episodes)} tập</span>
      </div>

      <details class="notice-bar panel">
        <summary>
          <span class="notice-title">
            ${icon('shield', 16)}
            <span><strong>Minh bạch dữ liệu:</strong> Hồ sơ và ảnh lấy từ maiamgiadinhviet.vn, không lưu số tài khoản. Sổ quyên góp chỉ nằm trên máy bạn.</span>
          </span>
          ${icon('chevron', 16)}
        </summary>
        <div class="notice-body">
          <ul>
            <li><strong>Tổng hợp và ảnh từ nguồn chính thức:</strong> Tóm tắt, nhu cầu, tình trạng gia đình và mức độ ưu tiên được chuẩn hóa tự động từ bài viết gốc; ảnh trang chi tiết tải trực tiếp từ maiamgiadinhviet.vn.</li>
            <li><strong>Không lưu số tài khoản ngân hàng:</strong> Hệ thống không giữ STK hay tên chủ tài khoản. Bạn hãy mở bài gốc trên maiamgiadinhviet.vn để kiểm tra trước khi chuyển tiền.</li>
            <li><strong>Sổ quyên góp riêng tư trên trình duyệt:</strong> Mọi khoản bạn tự ghi chỉ lưu trong bộ nhớ trình duyệt (IndexedDB) trên máy này, không gửi lên máy chủ và không tự đồng bộ sang máy khác.</li>
          </ul>
          <p><button type="button" class="text-link" data-ui-action="privacy">Xem giải thích đầy đủ ${icon('right', 14)}</button></p>
        </div>
      </details>

      ${old ? '<p class="stale">Danh mục đã hơn 3 ngày chưa cập nhật. Bạn vẫn có thể tra sổ.</p>' : ''}
      ${Ledger.problem() ? '<p class="stale" role="alert">' + esc(Ledger.problem()) + '</p>' : ''}

      <div class="ov-stats">
        ${stat('people', 'pine', 'Hoàn cảnh', fmt(rows.length), 'hồ sơ đang kêu gọi', 'data-open-list', 'Mở danh sách hoàn cảnh đang kêu gọi')}
        ${stat('calendar', 'ochre', 'Mới lên sóng', fmt(recentRows.length), 'trong 30 ngày', filterAttrs({ year: Cases.RECENT_30 }), 'Xem hồ sơ đăng trong 30 ngày gần nhất' + (latestEpisode >= 0 ? ' (mới nhất Tập ' + latestEpisode + ')' : ''))}
        ${hasPersonal
          ? stat('alert', 'clay', 'Mức 5 chưa góp', fmt(p5Unfunded.length), '/ ' + fmt(p5All.length) + ' hồ sơ gấp', filterAttrs({ priority: '5', given: 'no', sort: 'unfunded_first' }), 'Xem hồ sơ ưu tiên mức 5 bạn chưa ghi khoản góp')
          : stat('alert', 'clay', 'Ưu tiên mức 5', fmt(p5All.length), 'hồ sơ đặc biệt gấp', filterAttrs({ priority: '5' }), 'Xem các hồ sơ mức 5 đặc biệt gấp')}
        ${hasPersonal
          ? (activeSupported > 0
            ? stat('heart', 'leaf', 'Bạn đã đồng hành', fmt(activeSupported), 'hồ sơ (' + coveragePct + '%)', filterAttrs({ given: 'yes' }), 'Đã ghi ' + UI.money(amount) + ' qua ' + fmt(gifts.length) + ' lượt trên máy này')
            : stat('heart', 'leaf', 'Bạn đã đồng hành', fmt(supportedIds.size), 'hồ sơ lưu trữ', filterAttrs({ given: 'yes', status: 'all' }), 'Đã ghi ' + UI.money(amount) + ' qua ' + fmt(gifts.length) + ' lượt trên máy này'))
          : stat('layers', 'leaf', 'Cần kiểm tra', fmt(reviewRows.length), 'thiếu hoặc trùng STK', filterAttrs({ review: true }), 'Xem hồ sơ cần đối chiếu trực tiếp trên bài gốc')}
      </div>

      <div class="ov-charts">
        ${yearsChart(rows)}
        ${rankedChart(rows)}
      </div>

      <div class="ov-charts ov-charts-secondary">
        ${recentCard(rows)}
        ${priorityCard(rows, reviewRows.length, noBankCount, dupBankCount)}
      </div>

      <div class="ov-resume panel">
        <span class="resume-icon">${icon('book', 23)}</span>
        <div>
          <h2>Sổ của tôi trên máy này</h2>
          <p>${resumeSummary}</p>
        </div>
        <a class="btn btn-quiet" href="#ledger">Mở sổ ${icon('arrow', 16)}</a>
      </div>
    </section>`;
  }

  function bind(root) {
    root.querySelectorAll('[data-filter-key]').forEach(button => {
      button.onclick = () => {
        Cases.setFilters({ [button.dataset.filterKey]: button.dataset.filterValue });
        UI.go('cases');
      };
    });
    root.querySelectorAll('[data-ov-filter]').forEach(button => {
      button.onclick = () => {
        try {
          Cases.setFilters(JSON.parse(button.dataset.ovFilter || '{}'));
        } catch {
          Cases.reset();
        }
        UI.go('cases');
      };
    });
    root.querySelectorAll('[data-rank]').forEach(button => {
      button.onclick = () => {
        ranking = button.dataset.rank;
        UI.render();
        document.querySelector('[data-rank="' + ranking + '"]')?.focus({ preventScroll: true });
      };
    });
    root.querySelectorAll('[data-open-list]').forEach(button => {
      button.onclick = () => { Cases.reset(); UI.go('cases'); };
    });
    root.querySelectorAll('[data-cc-open]').forEach(button => {
      button.onclick = () => UI.openCase(button.dataset.ccOpen);
    });
  }

  window.Overview = { render, bind };
})();
