/* 렛츠로 — 판례·결정·해석 전체 목록 */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, dotDate, json } = L;

  const TABS = [['prec', '판례'], ['detc', '헌재 결정'], ['expc', '법령해석'], ['decc', '행정심판'], ['comm', '위원회 결정'], ['spec', '조세·해양심판'], ['rule', '행정규칙'], ['ordin', '자치법규'], ['form', '별표·서식'], ['bill', '국회 의안']];
  // 배포 때 합치는 유형은 실제로 실린 것만 보인다
  const tabs = () => TABS.filter(([k]) => !L.EXTRA.includes(k) || S.manifest?.totals?.[k]);
  const PAGE = 40;
  const S = {
    manifest: null, topics: [], type: 'prec', year: 'latest', cat: new URLSearchParams(location.search).get('cat') || 'all', q: '',
    rows: [], shown: PAGE, source: '', topic: null, years: {}, search: null, loading: false, searchToken: 0, found: null,
  };
  const params = new URLSearchParams(location.search);

  function headCounts() {
    const m = S.manifest; if (!m) return;
    const t = m.totals;
    $('#pageCounts').innerHTML = [
      ...tabs().map(([k, label]) => [label, t[k]]),
    ].map(([k, n]) => `<span><b class="num" data-roll="${n}">0</b>${k}</span>`).join('');
    L.rollNumbers($('#pageCounts'));
  }

  let typeTabsBound = false;
  function renderTabs() {
    const el = $('#typeTabs');
    el.innerHTML = tabs().map(([k, label]) =>
      `<button role="tab" type="button" data-type="${k}" aria-selected="${k === S.type}"${S.manifest?.totals?.[k] != null ? ` data-mob-cnt="${S.manifest.totals[k]}"` : ''}>${label}</button>`).join('');
    if (typeTabsBound) return;
    typeTabsBound = true;
    el.addEventListener('click', e => {
      const b = e.target.closest('[data-type]'); if (!b) return;
      /* 상황별 목록(?topic=)에서 유형 탭을 누르면 상황 필터를 풀고 그 유형 목록으로 간다.
         예전에는 S.topic이 남아 있어 탭의 선택 표시만 바뀌고 목록은 그대로였다. */
      if (S.topic) { S.topic = null; $('#pageTitle').textContent = '판결 찾기'; const d = $('#pageDesc'); if (d) d.textContent = '법원 판결과 헌재 결정, 법령해석, 행정심판을 한곳에서 찾습니다.'; }
      S.type = b.dataset.type; S.cat = 'all'; S.shown = PAGE; S.q = ''; $('#listQ').value = '';
      history.replaceState(null, '', `cases.html?t=${S.type}${S.year !== 'latest' ? `&y=${S.year}` : ''}`);
      renderTabs(); renderYears(); loadAll();
    });
  }

  /* 연도별 건수 — manifest.years(유형별 연도 건수)에서만 가져온다. 상황별 목록·의안은 연도 선택이 없어 비운다. */
  function yearCount(y) {
    if (S.topic || S.type === 'bill') return null;
    const maps = S.manifest?.years || {};
    if (S.type && S.type !== 'all') { const n = maps[S.type]?.[y]; return n == null ? null : n; }
    let sum = 0, hit = false;
    Object.values(maps).forEach(m => { if (m && m[y] != null) { sum += m[y]; hit = true; } });
    return hit ? sum : null;
  }
  const cntAttr = y => { const n = yearCount(y); return n == null ? '' : ` data-cnt="${n}"`; };

  function renderYears() {
    /* 상황별 목록(?topic=)은 전 연도를 아우르는 묶음이라 연도 선택이 없다.
       예전에는 연도를 고르면 loadType()이 빈 유형('')으로 읽어 목록이 통째로 사라졌다. */
    if (S.topic) {
      $('#yearSel').innerHTML = `<option value="latest">전체 연도</option>`;
      $('#yearSel').disabled = true;
      syncYearTrigger();
      return;
    }
    const years = new Set();
    const t = S.type === 'all' ? null : S.type;
    Object.entries(S.manifest?.years || {}).forEach(([kind, map]) => {
      if (t && kind !== t) return;
      Object.keys(map).forEach(y => { if (/^\d{4}$/.test(y)) years.add(y); });
    });
    const list = [...years].sort().reverse();
    if (S.type === 'bill') {
      $('#yearSel').innerHTML = `<option value="latest">최근 발의</option>`;
      $('#yearSel').disabled = true;
      syncYearTrigger();
      return;
    }
    $('#yearSel').disabled = false;
    // 검색은 전체 연도에서 찾는다. 검색어가 있는 동안 '전체 연도'를 맨 위에 두고, 연도를 고르면 그 연도로 좁힌다
    const all = S.source === 'search';
    $('#yearSel').innerHTML = (S.q ? `<option value="all"${all ? ' selected' : ''}>전체 연도</option>` : '') + list.map(y => `<option value="${y}"${String(S.year) === y ? ' selected' : ''}${cntAttr(y)}>${y === '0000' ? '연도 미상' : `${y}년`}</option>`).join('');
    if (!list.includes(String(S.year)) && S.year !== 'latest') S.year = list[0] || 'latest';
    $('#yearSel').value = all ? 'all' : String(S.year === 'latest' ? (list[0] || 'latest') : S.year);
    syncYearTrigger();
  }

  /* 목록 상단 우측 연도 선택 — 모바일(≤767px)에서는 누르면 백드롭 바텀시트(연도 + 건수)가 열린다.
     데스크톱은 기본 <select>(아래 방향 화살표)를 그대로 쓴다. */
  const mobMQ = window.matchMedia('(max-width: 767px)');
  let yearTrigger = null, yearBd = null, yearLastFocus = null;
  const CHEV = '<svg class="mob-ft-chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';

  function ensureYearTrigger() {
    const sel = $('#yearSel');
    if (!sel) return null;
    if (yearTrigger && yearTrigger.isConnected) return yearTrigger;
    yearTrigger = document.createElement('button');
    yearTrigger.type = 'button';
    yearTrigger.className = 'mob-filter-trigger list-year-trigger';
    yearTrigger.id = 'yearTrigger';
    yearTrigger.setAttribute('aria-haspopup', 'dialog');
    yearTrigger.setAttribute('aria-expanded', 'false');
    yearTrigger.addEventListener('click', openYearSheet);
    sel.insertAdjacentElement('afterend', yearTrigger);
    return yearTrigger;
  }

  function syncYearTrigger() {
    const sel = $('#yearSel');
    const btn = ensureYearTrigger();
    if (!sel || !btn) return;
    const o = sel.options[sel.selectedIndex];
    const label = o ? o.textContent.trim() : '연도';
    btn.innerHTML = `<span class="mob-ft-val">${esc(label)}</span>${CHEV}`;
    btn.setAttribute('aria-label', `연도: ${label}`);
    btn.disabled = sel.disabled || !sel.options.length;
    const mob = mobMQ.matches;
    btn.hidden = !mob;
    sel.classList.toggle('mob-year-native-hidden', mob);
  }

  function closeYearSheet() {
    if (!yearBd || !yearBd.classList.contains('open')) return;
    yearBd.classList.remove('open');
    yearBd.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('mob-sheet-open');
    yearTrigger?.setAttribute('aria-expanded', 'false');
    (yearLastFocus || yearTrigger)?.focus?.();
  }

  function ensureYearSheet() {
    if (yearBd && yearBd.isConnected) return yearBd;
    yearBd = document.createElement('div');
    yearBd.className = 'mob-sheet-bd';
    yearBd.id = 'yearSheetBd';
    yearBd.setAttribute('aria-hidden', 'true');
    yearBd.innerHTML = `<div class="mob-sheet" role="dialog" aria-modal="true" aria-labelledby="yearSheetTitle">
      <div class="mob-sheet-handle" aria-hidden="true"></div>
      <div class="mob-sheet-hd">
        <span class="mob-sheet-title" id="yearSheetTitle">연도 선택</span>
        <button type="button" class="mob-sheet-close" aria-label="닫기">&times;</button>
      </div>
      <div class="mob-sheet-body" id="yearSheetBody" role="listbox" aria-label="연도"></div>
    </div>`;
    yearBd.addEventListener('click', e => { if (e.target === yearBd || e.target.closest('.mob-sheet-close')) closeYearSheet(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') closeYearSheet(); });
    document.body.appendChild(yearBd);
    return yearBd;
  }

  function openYearSheet() {
    const sel = $('#yearSel');
    if (!sel || sel.disabled) return;
    const bd = ensureYearSheet();
    const body = bd.querySelector('#yearSheetBody');
    body.innerHTML = [...sel.options].filter(o => !o.hidden).map(o => {
      const on = o.index === sel.selectedIndex;
      const n = o.dataset.cnt;
      return `<button type="button" class="mob-sheet-opt${on ? ' is-selected' : ''}" role="option" aria-selected="${on}" data-year="${esc(o.value)}"><span>${esc(o.textContent.trim())}</span>${n != null && n !== '' ? `<span class="mob-opt-cnt">${fmtN(Number(n))}건</span>` : ''}</button>`;
    }).join('');
    body.onclick = e => {
      const b = e.target.closest('[data-year]'); if (!b) return;
      const v = b.dataset.year;
      closeYearSheet();
      if (sel.value !== v) { sel.value = v; sel.dispatchEvent(new Event('change', { bubbles: true })); }
      syncYearTrigger();
    };
    yearLastFocus = document.activeElement;
    yearTrigger.setAttribute('aria-expanded', 'true');
    bd.setAttribute('aria-hidden', 'false');
    document.body.classList.add('mob-sheet-open');
    requestAnimationFrame(() => bd.classList.add('open'));
    const cur = body.querySelector('.is-selected');
    if (cur) setTimeout(() => cur.scrollIntoView({ block: 'nearest' }), 30);
  }
  mobMQ.addEventListener?.('change', () => { closeYearSheet(); syncYearTrigger(); });

  const paged = () => S.source === 'search' || S.source === 'index';   // 색인에서 한 쪽씩 받아 오는 목록
  function renderCats() {
    const counts = {};
    S.rows.forEach(r => { const c = r.cat || ''; if (c) counts[c] = (counts[c] || 0) + 1; });
    const top = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 8);
    if (!top.length || paged()) { $('#catChips').innerHTML = ''; return; }
    $('#catChips').innerHTML = [`<button class="chip" type="button" data-cat="all" aria-pressed="${S.cat === 'all'}" data-mob-cnt="${S.rows.length}">분야 전체</button>`]
      .concat(top.map(([c, n]) => `<button class="chip" type="button" data-cat="${esc(c)}" aria-pressed="${S.cat === c}">${esc(c)} <span class="num" style="opacity:.6">${n}</span></button>`)).join('');
  }

  function filtered() {
    let rows = S.rows;
    if (paged()) return S.rows;      // 색인이 이미 골라 순서를 매긴 결과
    if (S.type && S.source !== 'topic' && S.type !== 'bill') rows = rows.filter(r => r.t === S.type);
    if (S.cat !== 'all') rows = rows.filter(r => r.cat === S.cat);
    if (S.q) {
      const words = S.q.toLowerCase().split(/\s+/).filter(Boolean);
      rows = rows.filter(r => { const hay = `${r.title} ${r.no} ${r.org} ${r.snip}`.toLowerCase(); return words.every(w => hay.includes(w)); });
    }
    return rows;
  }

  function drawList(append = false) {
    const rows = filtered();
    const total = paged() && S.found && rows.length ? S.found.r.counts[S.found.kind] : rows.length;
    const visible = rows.slice(0, S.shown);
    const box = $('#list');
    const html = visible.map(L.rowHTML).join('');
    if (append) box.insertAdjacentHTML('beforeend', html);
    else if (!html && S.searching) box.innerHTML = `${L.skel(4)}<p class="empty" role="status">‘${esc(S.q)}’을(를) 전체 색인에서 찾는 중입니다…</p>`;
    else if (!html && S.searchError) box.innerHTML = `<p class="empty" role="alert">검색 색인을 불러오지 못했습니다. 연결을 확인한 뒤 다시 시도해 주세요.<br><button type="button" class="btn-retry" data-retry-search>다시 시도</button></p>`;
    else if (!html && S.q) box.innerHTML = `<p class="empty">‘${esc(S.q)}’에 맞는 판례·결정이 없습니다. 단어를 줄이거나 다른 표현으로 찾아보세요(예: 전세금 → 보증금).<br><button type="button" class="btn-retry" data-clear-search>검색어 지우기</button></p>`;
    else box.innerHTML = html || `<p class="empty">조건에 맞는 자료가 없습니다. 검색어를 줄이거나 유형·연도를 바꿔 보세요.</p>`;
    const demo = S.topic ? `‘${esc(S.topic.name)}’ 상황에서 ` : '';
    /* 오른쪽 끝은 연도 셀렉트박스 자리 — 검색·상황별 목록처럼 연도만으로 설명되지 않는 안내만 건수 옆에 작게 남긴다. */
    const metaNote = () => {
      const n = S.seenNote || '';
      if (!n || (!S.topic && S.source !== 'search' && S.source !== 'local')) return '';
      return ` <span class="list-meta-note">${n}</span>`;
    };
    // 찾는 동안에는 '0건 중 0건'을 보이지 않는다 — 결과가 없는 것처럼 읽힌다.
    if (!S.searching && !rows.length && S.q) { $('#listMeta').innerHTML = `<span>${S.source === 'search' ? '전체 색인에서도' : '이 목록에서'} 찾지 못했습니다</span>`; $('#pager').innerHTML = ''; return; }
    if (S.searching && !rows.length) { $('#listMeta').innerHTML = `<span>${S.seenNote || '찾는 중…'}</span>`; $('#pager').innerHTML = ''; return; }
    $('#listMeta').innerHTML = `<span>${demo}${S.source === 'search' ? '전체 색인에서 ' : ''}<b class="num" style="color:var(--ink)">${fmtN(total)}</b>건 중 <b class="num" style="color:var(--ink)">${fmtN(Math.min(S.shown, rows.length))}</b>건 표시</span>
      ${metaNote()}</span>`;
    $('#pager').innerHTML = total > Math.min(S.shown, rows.length)
      ? `<button type="button" data-more>${fmtN(Math.min(PAGE, total - Math.min(S.shown, rows.length)))}건 더 보기</button>`
      : '';
  }

  async function loadType() {
    const type = S.type;
    S.source = type;
    if (type === 'bill') {
      const b = await json('data/archive/bills.json').catch(() => null);
      S.rows = (b || []).map(r => L.toItem('bill', r));
      S.seenNote = '22대 국회 의안 ' + tip('출처: 열린국회정보', 'tip-d', '의안 출처');
      renderCats(); drawList(); return;
    }
    const years = Object.keys(S.manifest?.years?.[type] || {}).filter(y => /^\d{4}$/.test(y)).sort().reverse();
    const year = S.year === 'latest' ? (years[0] || '0000') : String(S.year);
    if (L.EXTRA.includes(type)) {
      const list = await L.yearList(type, year);
      const rows = await list.page(0, PAGE);
      if (S.type !== type) return;
      S.found = { r: { counts: { [type]: list.total }, page: (k, from, n) => list.page(from, n) }, kind: type };
      S.source = 'index'; S.rows = rows; S.shown = PAGE;
      S.seenNote = `${year === '0000' ? '연도 미상' : `${year}년`} ${L.TYPE[type]}`;
      renderCats(); drawList(); return;
    }
    const recs = await json(`data/archive/type/${type}/${year}.json`).catch(() => []);
    // 사건 헤드라인(자동 요약) — 연도별로 같은 이름의 파일을 읽는다(없으면 원문 죄명 그대로)
    const heads = type === 'prec' ? await json(`data/analysis/head/${year}.json`).catch(() => null) : null;
    const hm = (heads && heads.items) || {};
    S.rows = recs.map(r => {
      const it = L.toItem(type, r);
      const h = hm[String(it.seq)];
      if (h && h.length) { it.hl = h[0]; it.hn = h[1] ? 1 : 0; }
      return it;
    });
    S.seenNote = `${year === '0000' ? '연도 미상' : `${year}년`} ${L.TYPE[type]} 전체`;
    renderCats(); drawList();
  }

  async function loadAll() {
    if (S.loading) return;
    S.loading = true;
    $('#list').innerHTML = L.skel(5);
    $('#listMeta').innerHTML = '<span role="status">자료를 불러오는 중…</span>';
    try {
      if (S.topic) {
        const data = await json(`data/archive/t/${S.topic.id}.json`);
        // 파일은 이미 '상황 단어가 많이 겹치는 순 → 최신순'으로 정렬돼 있다. 순서를 그대로 쓴다.
        const rows = [];
        Object.entries(data.items || {}).forEach(([t, arr]) => (arr || []).forEach(r => rows.push(L.toItem(t, r))));
        S.rows = rows;
        S.source = 'topic';
        const c = data.counts || {};
        S.seenNote = `관련 ${fmtN(data.total)}건(판례 ${fmtN(c.prec || 0)} · 헌재 ${fmtN(c.detc || 0)} · 해석 ${fmtN(c.expc || 0)} · 행정심판 ${fmtN(c.decc || 0)} · 의안 ${fmtN(c.bill || 0)}) · 유형별 최근 ${fmtN(data.cap)}건 표시`;
        renderCats(); drawList();
      } else {
        await loadType();
      }
    } catch (e) {
      console.error(e);
      $('#list').innerHTML = '<p class="empty" role="alert">자료를 불러오지 못했습니다. 연결을 확인한 뒤 다시 시도해 주세요.<br><button type="button" class="btn-retry" data-retry-load>다시 시도</button></p>';
    } finally { S.loading = false; }
  }

  async function runSearch(q) {
    S.q = q.trim();
    S.shown = PAGE;
    S.searching = false; S.searchError = false;
    if (!S.q) { S.searchToken++; S.source = S.topic ? 'topic' : S.type; S.seenNote = ''; renderYears(); loadAll(); return; }
    const token = ++S.searchToken;
    // 상황별 목록·의안은 이미 다 받아 둔 목록 안에서 먼저 찾는다
    if (S.topic || S.type === 'bill') {
      S.source = 'local'; S.seenNote = '지금 목록에서 찾기';
      renderCats(); drawList();
      if (filtered().length || S.type === 'bill') return;
    }
    S.source = 'search'; S.rows = []; S.cat = 'all'; S.seenNote = '전체 연도에서 찾는 중…';
    S.searching = true;
    renderYears(); renderCats(); drawList();
    try {
      const r = await L.searchAll(S.q, { type: S.type, cancelled: () => token !== S.searchToken });
      if (token !== S.searchToken) return;
      const kind = S.type || Object.keys(r.counts).find(k => r.counts[k]) || 'prec';
      const rows = await r.page(kind, 0, PAGE);
      if (token !== S.searchToken) return;
      const others = Object.entries(r.counts).filter(([k, n]) => k !== kind && n)
        .map(([k, n]) => `<a href="cases.html?t=${k}&q=${encodeURIComponent(S.q)}">${esc(L.TYPE[k])} ${fmtN(n)}건</a>`).join(' · ');
      S.found = { r, kind }; S.searching = false; S.rows = rows;
      S.seenNote = [r.relaxed ? '일부 단어만 맞는 자료' : '전체 연도', others].filter(Boolean).join(' · ');
    } catch (e) {
      if (token !== S.searchToken) return;
      console.error(e);
      S.searching = false; S.searchError = true; S.rows = []; S.seenNote = '';
    }
    drawList();
  }
  async function moreFound() {
    const { r, kind } = S.found, token = S.searchToken;
    const next = await r.page(kind, S.rows.length, PAGE).catch(() => []);
    if (token !== S.searchToken) return;
    S.rows = S.rows.concat(next); S.shown = S.rows.length;
    drawList();
  }

  async function openDeepLink() {
    const t = params.get('t'), id = params.get('id'), y = params.get('y');
    if (!t || !id) return;
    if (y) {
      const recs = await json(`data/archive/type/${t}/${y}.json`).catch(() => []);
      const hit = recs.find(r => r[0] === id);
      if (hit) { L.openItem(L.toItem(t, hit)); return; }
    }
    L.openItem({ t, seq: id, title: '자료 보기', url: L.itemUrl(t, id) });
  }

  async function boot() {
    L.mountChrome('cases');
    L.bindPull($('#list'));   // §32-7 당기면 늘어나기
    document.addEventListener('click', e => {
      if (e.target.closest('[data-more]')) { if (paged()) { moreFound(); return; } S.shown += PAGE; drawList(true); }
      if (e.target.closest('[data-retry-load]')) { loadAll(); return; }
      const c = e.target.closest('[data-cat]');
      if (c) { S.cat = c.dataset.cat; S.shown = PAGE; renderCats(); drawList(); }
      if (e.target.closest('[data-retry-search]')) runSearch(S.q);
      if (e.target.closest('[data-clear-search]')) { const i = $('#listQ'); if (i) { i.value = ''; i.focus(); } runSearch(''); }
    });
    let timer = 0;
    $('#listQ').addEventListener('input', e => {
      clearTimeout(timer);
      const v = e.target.value;
      timer = setTimeout(() => runSearch(v), 220);
    });
    const submitSearch = () => { clearTimeout(timer); runSearch($('#listQ').value); };
    $('#listQBtn')?.addEventListener('click', submitSearch);
    $('#listQ').addEventListener('keydown', e => {
      if (e.key !== 'Enter' || e.isComposing) return;
      e.preventDefault(); submitSearch();
    });
    $('#yearSel').addEventListener('change', e => {
      if (S.topic) return;
      if (e.target.value === 'all') { runSearch(S.q); return; }
      S.searchToken++; S.searching = false; S.searchError = false;      // 아직 도는 전체 검색이 고른 연도를 덮지 않게
      // 색인으로 한 쪽씩 받는 유형은 연도 안에서 검색어로 거를 수 없으므로 검색을 끝내고 그 연도 목록을 보여 준다
      if (S.q && L.EXTRA.includes(S.type)) { S.q = ''; $('#listQ').value = ''; }
      S.source = S.type; S.year = e.target.value; renderYears(); S.shown = PAGE; history.replaceState(null, '', `cases.html?t=${S.type}&y=${S.year}`); loadType();
    });

    const [manifest, topics] = await Promise.all([
      json('data/archive/manifest.json').catch(() => null),
      json('data/topics.json').catch(() => null),
    ]);
    S.manifest = manifest;
    S.topics = topics?.topics || [];
    L.showFreshness(S.manifest);
    headCounts();

    const topicId = params.get('topic');
    if (topicId) {
      S.topic = S.topics.find(t => t.id === topicId) || { id: topicId, name: topicId };
      $('#pageTitle').textContent = `${S.topic.name} 판결`;
      const desc = $('#pageDesc');
      if (desc && S.topic.steps) {
        desc.innerHTML = `${esc(S.topic.steps.map(s => s.t).join(' → '))} <a href="topics.html?id=${encodeURIComponent(S.topic.id)}" style="color:var(--blue-d);font-weight:600;white-space:nowrap">대응 순서·근거 조문 보기</a>`;
        desc.hidden = false;
      }
      S.type = '';
    } else {
      S.type = tabs().some(([k]) => k === params.get('t')) ? params.get('t') : 'prec';
      S.year = params.get('y') || 'latest';
    }
    renderTabs(); renderYears();
    await loadAll();
    const q0 = (params.get('q') || '').trim();
    if (q0) {
      const qi = $('#listQ');
      if (qi) { qi.value = q0; }
      await runSearch(q0);
    }
    await openDeepLink();
    L.boot();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
