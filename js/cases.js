/* 렛츠로 — 판례·결정·해석 전체 목록 */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, dotDate, json } = L;

  const TABS = [['prec', '판례'], ['detc', '헌재 결정'], ['expc', '법령해석'], ['decc', '행정심판'], ['bill', '국회 의안']];
  const PAGE = 40;
  const S = {
    manifest: null, topics: [], type: 'prec', year: 'latest', cat: new URLSearchParams(location.search).get('cat') || 'all', q: '',
    rows: [], shown: PAGE, source: '', topic: null, years: {}, search: null, loading: false, searchToken: 0,
  };
  const params = new URLSearchParams(location.search);

  function headCounts() {
    const m = S.manifest; if (!m) return;
    const t = m.totals;
    $('#pageCounts').innerHTML = [
      ['판례', t.prec], ['헌재 결정', t.detc], ['법령해석', t.expc], ['행정심판', t.decc], ['국회 의안', t.bill],
    ].map(([k, n]) => `<span><b class="num" data-roll="${n}">0</b>${k}</span>`).join('');
    L.rollNumbers($('#pageCounts'));
  }

  function renderTabs() {
    $('#typeTabs').innerHTML = TABS.map(([k, label]) =>
      `<button role="tab" type="button" data-type="${k}" aria-selected="${k === S.type}">${label}</button>`).join('');
    $('#typeTabs').addEventListener('click', e => {
      const b = e.target.closest('[data-type]'); if (!b) return;
      /* 상황별 목록(?topic=)에서 유형 탭을 누르면 상황 필터를 풀고 그 유형 목록으로 간다.
         예전에는 S.topic이 남아 있어 탭의 선택 표시만 바뀌고 목록은 그대로였다. */
      if (S.topic) { S.topic = null; $('#pageTitle').textContent = '판례·결정·해석'; }
      S.type = b.dataset.type; S.cat = 'all'; S.shown = PAGE; S.q = ''; $('#listQ').value = '';
      history.replaceState(null, '', `cases.html?t=${S.type}${S.year !== 'latest' ? `&y=${S.year}` : ''}`);
      renderTabs(); renderYears(); loadAll();
    });
  }

  function renderYears() {
    /* 상황별 목록(?topic=)은 전 연도를 아우르는 묶음이라 연도 선택이 없다.
       예전에는 연도를 고르면 loadType()이 빈 유형('')으로 읽어 목록이 통째로 사라졌다. */
    if (S.topic) {
      $('#yearSel').innerHTML = `<option value="latest">전체 연도</option>`;
      $('#yearSel').disabled = true;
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
      return;
    }
    $('#yearSel').disabled = false;
    $('#yearSel').innerHTML = list.map(y => `<option value="${y}"${String(S.year) === y ? ' selected' : ''}>${y === '0000' ? '연도 미상' : `${y}년`}</option>`).join('');
    if (!list.includes(String(S.year)) && S.year !== 'latest') S.year = list[0] || 'latest';
    $('#yearSel').value = String(S.year === 'latest' ? (list[0] || 'latest') : S.year);
  }

  function renderCats() {
    const counts = {};
    S.rows.forEach(r => { const c = r.cat || ''; if (c) counts[c] = (counts[c] || 0) + 1; });
    const top = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 8);
    if (!top.length) { $('#catChips').innerHTML = ''; return; }
    $('#catChips').innerHTML = [`<button class="chip" type="button" data-cat="all" aria-pressed="${S.cat === 'all'}">분야 전체</button>`]
      .concat(top.map(([c, n]) => `<button class="chip" type="button" data-cat="${esc(c)}" aria-pressed="${S.cat === c}">${esc(c)} <span class="num" style="opacity:.6">${n}</span></button>`)).join('');
  }

  function filtered() {
    let rows = S.rows;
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
    const visible = rows.slice(0, S.shown);
    const box = $('#list');
    const html = visible.map(L.rowHTML).join('');
    if (append) box.insertAdjacentHTML('beforeend', html);
    else if (!html && S.searching) box.innerHTML = `${L.skel(4)}<p class="empty" role="status">‘${esc(S.q)}’을(를) 전체 색인에서 찾는 중입니다…</p>`;
    else if (!html && S.searchError) box.innerHTML = `<p class="empty" role="alert">검색 색인을 불러오지 못했습니다. 연결을 확인한 뒤 다시 시도해 주세요.<br><button type="button" class="btn-retry" data-retry-search>다시 시도</button></p>`;
    else if (!html && S.q) box.innerHTML = `<p class="empty">‘${esc(S.q)}’에 맞는 판례·결정이 없습니다. 단어를 줄이거나 다른 표현으로 찾아보세요(예: 전세금 → 보증금).<br><button type="button" class="btn-retry" data-clear-search>검색어 지우기</button></p>`;
    else box.innerHTML = html || `<p class="empty">조건에 맞는 자료가 없습니다. 검색어를 줄이거나 유형·연도를 바꿔 보세요.</p>`;
    const demo = S.topic ? `‘${esc(S.topic.name)}’ 상황에서 ` : '';
    // 찾는 동안에는 '0건 중 0건'을 보이지 않는다 — 결과가 없는 것처럼 읽힌다.
    if (!S.searching && !rows.length && S.q) { $('#listMeta').innerHTML = `<span>${S.source === 'search' ? '전체 색인에서도' : '이 목록에서'} 찾지 못했습니다</span>`; $('#pager').innerHTML = ''; return; }
    if (S.searching && !rows.length) { $('#listMeta').innerHTML = `<span>${S.seenNote || '찾는 중…'}</span>`; $('#pager').innerHTML = ''; return; }
    $('#listMeta').innerHTML = `<span>${demo}${S.source === 'search' ? '전체 색인에서 ' : ''}<b class="num" style="color:var(--ink)">${fmtN(rows.length)}</b>건 중 <b class="num" style="color:var(--ink)">${fmtN(Math.min(S.shown, rows.length))}</b>건 표시</span>
      <span>${S.seenNote || ''}</span>`;
    $('#pager').innerHTML = rows.length > S.shown
      ? `<button type="button" data-more>${fmtN(Math.min(PAGE, rows.length - S.shown))}건 더 보기</button>`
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
    if (!S.q) { S.source = S.topic ? 'topic' : S.type; S.seenNote = ''; loadAll(); return; }
    // 1) 지금 보고 있는 목록 안에서 먼저 찾는다 — 네트워크 없이 바로 걸러진다(입력창 이름 그대로 '이 목록에서 찾기').
    S.source = 'local';
    S.seenNote = '지금 목록에서 찾기 · 다른 연도는 상단 검색';
    renderCats(); drawList();
    if (filtered().length) return;
    // 2) 이 목록에 없을 때만 전체 색인(유형·연도 묶음)을 최신 연도부터 읽는다.
    const token = ++S.searchToken;
    S.source = 'search';
    S.seenNote = '목록에 없어 전체 색인에서 찾는 중…';
    S.searching = true; S.searchError = false;
    drawList();
    let hits;
    try {
      hits = await L.searchAll(S.q, { type: S.type, limit: 600, onProgress: (n, shard) => {
        if (token !== S.searchToken) return;
        S.seenNote = `전체 색인 ${shard ? `${shard.y === '0000' ? '연도 미상' : shard.y + '년'}까지 ` : ''}살펴보는 중${n ? ` · ${fmtN(n)}건 찾음` : '…'}`;
        drawList();
      } });
    } catch (e) {
      if (token !== S.searchToken) return;
      S.searching = false; S.searchError = true; S.rows = []; S.seenNote = '';
      drawList(); return;
    }
    if (token !== S.searchToken) return;
    S.searching = false;
    S.rows = hits.map(h => ({ t: h.t, seq: h.seq, title: h.title, date: h.date, no: '', org: '', cat: '', snip: '' }));
    S.seenNote = hits.length >= 600 ? '전체 색인 — 앞 600건 표시' : '전체 색인 검색';
    renderCats(); drawList();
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
      if (e.target.closest('[data-more]')) { S.shown += PAGE; drawList(true); }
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
    $('#yearSel').addEventListener('change', e => {
      if (S.topic) return;
      S.year = e.target.value; S.shown = PAGE; history.replaceState(null, '', `cases.html?t=${S.type}&y=${S.year}`); loadType();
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
      $('#pageTitle').textContent = `${S.topic.name} — 판례·결정·해석`;
      S.type = '';
    } else {
      S.type = TABS.some(([k]) => k === params.get('t')) ? params.get('t') : 'prec';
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
