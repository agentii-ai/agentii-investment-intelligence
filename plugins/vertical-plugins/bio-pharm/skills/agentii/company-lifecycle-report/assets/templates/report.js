(function () {
  const DATA = JSON.parse(document.getElementById('report-data').textContent);
  const report = DATA.report;
  const pending = DATA.pending || [];
  const META = DATA.meta || {};
  const VIEW = DATA.view || {};
  const GROUPS = (VIEW.groups || []).map(function (g) { return g.key; });
  const GROUP_COLORS = {};
  (VIEW.groups || []).forEach(function (g) { GROUP_COLORS[g.key] = g.color; });
  const state = { obs: report.as_of, view: 'announcement', groups: new Set(GROUPS), q: '' };
  const EV_INDEX = {};
  report.events.forEach(function (e) { EV_INDEX[e.id] = e; });

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function eff(e) { return e.actual || e.announcement || ''; }
  function disclosedBy(e) {
    if (e.announcement) return e.announcement <= state.obs;
    return !!e.actual && e.actual <= state.obs;
  }
  function visible(e) {
    if (!state.groups.has(e.group)) return false;
    if (state.view === 'announcement') return !!e.announcement && e.announcement <= state.obs;
    return disclosedBy(e) && (!!e.actual || !!e.announcement);
  }
  function matchSearch(e) {
    if (!state.q) return true;
    const hay = [e.id, e.group, e.code, e.label, e.stage, e.project, e.note, e.source,
                 e.actual, e.announcement, e.phase].join(' ').toLowerCase();
    return hay.indexOf(state.q) >= 0;
  }
  function sortKey(e) {
    if (state.view === 'announcement') return [e.announcement || '9999', e.actual || '', e.id];
    return [e.actual || '9999', e.announcement || '', e.id];
  }
  function sortedVisible() {
    const rows = report.events.filter(function (e) { return visible(e) && matchSearch(e); });
    rows.sort(function (a, b) {
      const ka = sortKey(a), kb = sortKey(b);
      for (let i = 0; i < ka.length; i++) { if (ka[i] < kb[i]) return -1; if (ka[i] > kb[i]) return 1; }
      return 0;
    });
    return rows;
  }

  function renderHeader() {
    const w = report.window || {};
    const boundary = document.getElementById('header-boundary');
    if (boundary) {
      boundary.innerHTML = 'window: ipo <b>' + esc(w.ipo) + '</b> · lastTrade <b>' + esc(w.lastTrade) +
        '</b> · close <b>' + esc(w.close) + '</b> · delist <b>' + esc(w.delist) + '</b>' +
        (w.delistBasis ? ' (' + esc(w.delistBasis) + ')' : '');
    }
  }

  function eventViewLinks(e) {
    const vl = (VIEW.viewLinks && VIEW.viewLinks.eventViews) || {};
    const links = vl[e.id] || [];
    if (!links.length) return '<span class="muted">—</span>';
    return links.map(function (l) {
      return '<a class="vlink" href="' + esc(l.url) + '" target="_blank" rel="noopener noreferrer" title="' +
        esc(l.label + (l.basis_label ? ' · ' + l.basis_label : '')) + '">' + esc(l.citation_id) + ' p.' +
        esc(l.page) + ' ↗</a>';
    }).join(' ');
  }

  function renderTable() {
    const rows = sortedVisible();
    const tbody = document.getElementById('detail-body');
    tbody.innerHTML = rows.map(function (e) {
      const evi = e.evidence || {};
      const grp = e.group || '';
      return '<tr>' +
        '<td>' + esc(e.id) + '</td>' +
        '<td><span class="grp-badge ' + esc(grp) + '">' + esc(grp) + '</span></td>' +
        '<td><b>' + esc(e.code) + '</b></td>' +
        '<td>' + esc(e.label) + '</td>' +
        '<td>' + esc(e.stage) + '</td>' +
        '<td>' + esc(e.project) + '</td>' +
        '<td>' + esc(e.actual || e.actualText) + '</td>' +
        '<td>' + esc(e.announcement) + '</td>' +
        '<td>' + esc(e.target) + '</td>' +
        '<td class="num">' + (e.netM == null ? '' : esc(e.netM)) + '</td>' +
        '<td class="num">' + (e.cashM == null ? '' : esc(e.cashM)) + '</td>' +
        '<td>' + esc(e.note) + '<div class="evidence">' + esc(evi.source_kind || '') + ' ' +
        esc(evi.field || '') + ' ' + esc(evi.locator || '') + '</div></td>' +
        '<td>' + esc(e.source) + '</td>' +
        '<td class="vcell">' + eventViewLinks(e) + '</td>' +
      '</tr>';
    }).join('');
    document.getElementById('visible-count').textContent = rows.length + ' events shown';
  }

  function updateTimeline() {
    const dots = document.querySelectorAll('.ev-dot');
    const counts = { A: 0, Q: 0, B: 0, C: 0, D: 0 };
    dots.forEach(function (dot) {
      const e = EV_INDEX[dot.getAttribute('data-id')];
      const show = !!(e && visible(e));
      dot.style.display = show ? '' : 'none';
      if (show) counts[e.group] = (counts[e.group] || 0) + 1;
    });
    GROUPS.forEach(function (g) {
      const el = document.getElementById('lane-count-' + g);
      if (el) el.textContent = counts[g];
    });
    const anns = document.querySelectorAll('.ev-ann');
    anns.forEach(function (a) {
      const e = EV_INDEX[a.getAttribute('data-id')];
      a.style.display = (e && visible(e)) ? '' : 'none';
    });
    const total = document.getElementById('track-total');
    if (total) total.textContent = Object.keys(counts).reduce(function (a, k) { return a + counts[k]; }, 0);
  }

  function renderDensity() {
    const el = document.getElementById('density-chart');
    if (!el) return;
    const years = (VIEW.density && VIEW.density.years) ? VIEW.density.years.slice() : [];
    if (!years.length) {
      const y0 = parseInt((META.start || report.as_of).slice(0, 4), 10);
      const y1 = parseInt((META.end || report.as_of).slice(0, 4), 10);
      for (let y = y0; y <= y1; y++) years.push(String(y));
    }
    const table = {};
    years.forEach(function (y) { table[y] = { A: 0, Q: 0, B: 0, C: 0, D: 0 }; });
    const vis = report.events.filter(visible);
    vis.forEach(function (e) {
      const y = String(e.announcement || e.actual || '').slice(0, 4);
      if (table[y] && table[y][e.group] != null) table[y][e.group] += 1;
    });
    let max = 1;
    years.forEach(function (y) {
      const t = GROUPS.reduce(function (a, g) { return a + table[y][g]; }, 0);
      if (t > max) max = t;
    });
    const H = 108;
    el.innerHTML = years.map(function (y) {
      const total = GROUPS.reduce(function (a, g) { return a + table[y][g]; }, 0);
      const segs = GROUPS.map(function (g) {
        const n = table[y][g];
        if (!n) return '';
        const h = Math.max(2, Math.round(n / max * H));
        return '<span class="dseg" style="height:' + h + 'px;background:' + GROUP_COLORS[g] +
          '" title="' + esc(y + ' · ' + g + ' · ' + n) + '"></span>';
      }).join('');
      return '<div class="dcol"><div class="dstack">' + segs +
        '<div class="dtot">' + (total || '') + '</div></div><div class="dlab">' + esc(y) + '</div></div>';
    }).join('');
  }

  function renderPending() {
    const tbody = document.getElementById('pending-body');
    tbody.innerHTML = pending.map(function (p) {
      return '<tr><td>' + esc(p.type) + '</td><td>' + esc(p.event_id) + '</td><td>' +
        esc(p.field) + '</td><td>' + esc(p.detail) + '</td></tr>';
    }).join('') || '<tr><td colspan="4" class="muted">none</td></tr>';
  }

  function download(name, text, type) {
    const blob = new Blob([text], { type: type || 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 0);
  }
  function csvCell(v) {
    const s = String(v == null ? '' : v);
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function dayMs(s) { return new Date(String(s).slice(0, 10) + 'T00:00:00Z').getTime(); }
  function daysBetween(a, b) { return Math.round((dayMs(b) - dayMs(a)) / 86400000); }
  function addDays(base, n) {
    const d = new Date(dayMs(base) + n * 86400000);
    return d.toISOString().slice(0, 10);
  }
  function obsMin() { return (report.window && report.window.ipo) || report.as_of; }
  function obsMax() {
    const w = report.window || {};
    return w.delist || w.close || report.as_of;
  }
  function syncSlider() {
    const slider = document.getElementById('obs-slider');
    if (!slider) return;
    const min = obsMin(), max = obsMax();
    const total = Math.max(0, daysBetween(min, max));
    slider.min = 0; slider.max = total;
    let cur = daysBetween(min, state.obs);
    if (cur < 0) cur = 0;
    if (cur > total) cur = total;
    slider.value = cur;
  }
  function setObs(dateStr) {
    state.obs = dateStr || report.as_of;
    const obs = document.getElementById('obs-date');
    if (obs) obs.value = state.obs;
    syncSlider();
    renderAll();
  }

  function bind() {
    const obs = document.getElementById('obs-date');
    obs.min = obsMin();
    obs.max = obsMax();
    obs.value = state.obs;
    obs.addEventListener('change', function () { setObs(obs.value || report.as_of); });
    const slider = document.getElementById('obs-slider');
    if (slider) {
      slider.addEventListener('input', function () {
        setObs(addDays(obsMin(), parseInt(slider.value, 10) || 0));
      });
    }
    const prev = document.getElementById('obs-prev');
    if (prev) prev.addEventListener('click', function () {
      const cur = daysBetween(obsMin(), state.obs);
      setObs(addDays(obsMin(), Math.max(0, cur - 1)));
    });
    const next = document.getElementById('obs-next');
    if (next) next.addEventListener('click', function () {
      const cur = daysBetween(obsMin(), state.obs);
      const max = daysBetween(obsMin(), obsMax());
      setObs(addDays(obsMin(), Math.min(max, cur + 1)));
    });
    const reset = document.getElementById('obs-reset');
    if (reset) reset.addEventListener('click', function () { setObs(report.as_of); });
    document.querySelectorAll('#view-toggle button').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.view = btn.dataset.view;
        document.querySelectorAll('#view-toggle button').forEach(function (b) {
          b.classList.toggle('active', b === btn);
        });
        renderAll();
      });
    });
    document.querySelectorAll('.grp').forEach(function (box) {
      box.addEventListener('change', function () {
        if (box.checked) state.groups.add(box.value); else state.groups.delete(box.value);
        renderAll();
      });
    });
    const search = document.getElementById('event-search');
    if (search) search.addEventListener('input', function () {
      state.q = (search.value || '').trim().toLowerCase();
      renderAll();
    });
    document.getElementById('download-json').addEventListener('click', function () {
      download(report.ticker + '-report.json', JSON.stringify(report, null, 2));
    });
    document.getElementById('download-csv').addEventListener('click', function () {
      const rows = sortedVisible();
      const cols = ['id', 'group', 'code', 'label', 'stage', 'project', 'actual', 'announcement',
                    'target', 'netM', 'cashM', 'note', 'source'];
      const lines = [cols.join(',')].concat(rows.map(function (e) {
        return cols.map(function (c) { return csvCell(e[c]); }).join(',');
      }));
      download(report.ticker + '-events-filtered.csv', lines.join('\n') + '\n', 'text/csv');
    });
    syncSlider();
  }

  function focusEvent(id) {
    const sid = String(id || '').toLowerCase();
    if (!sid) return;
    state.q = sid;
    const search = document.getElementById('event-search');
    if (search) search.value = sid;
    renderAll();
    const table = document.getElementById('detail-table');
    if (table && table.scrollIntoView) table.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function isLinkedEl(el) {
    return !!((el.getAttribute && el.getAttribute('href')) || el.href);
  }

  function wireTimelineClicks() {
    document.querySelectorAll('.ev-dot').forEach(function (dot) {
      dot.addEventListener('click', function () {
        if (isLinkedEl(dot)) return;  // let the anchor open agentii.ai view in a new tab
        focusEvent(dot.getAttribute('data-id'));
      });
    });
    document.querySelectorAll('.ev-ann').forEach(function (ann) {
      ann.addEventListener('click', function () {
        if (isLinkedEl(ann)) return;
        focusEvent(ann.getAttribute('data-id'));
      });
    });
  }

  function renderAll() { renderTable(); updateTimeline(); renderDensity(); }

  renderHeader();
  renderPending();
  bind();
  wireTimelineClicks();
  renderAll();
})();
