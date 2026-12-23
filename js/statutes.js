/* 렛츠로 — 국회 의안·법령 (조문 전문 뷰어 + 의안 목록) */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, dotDate, json } = L;

  const S = {
    manifest: null, statutes: [], law: null, lawId: '', laws: {}, artShown: 80, lawShown: 60, lawKind: '', artQ: '', cites: null, lawCat: '',
    bills: [], billQ: '', billDomain: 'all', billResult: 'all', billShown: 40,
  };

  /* ------------------------------------------------------------ 법령 */
  function drawLawList() {
    if (S.statutesFailed) {
      $('#lawList').innerHTML = '<p class="empty" role="alert">법령 목록을 불러오지 못했습니다. 연결을 확인한 뒤 다시 시도해 주세요.<br><button type="button" class="btn-retry" data-retry-boot>다시 시도</button></p>';
      return;
    }
    const q = $('#lawQ').value.trim().toLowerCase();
    const plain = s => s.toLowerCase().replace(/[\sㆍ·]/g, '');
    const pq = plain(q);
    const KIND = { 헌법: 0, 법률: 1, 대통령령: 2 };
    const kind = s => KIND[s[5]] ?? 3;
    const rows = S.statutes.filter(s => (!q || plain(s[1]).includes(pq)) && (!S.lawKind || (S.lawKind === '3' ? kind(s) === 3 : String(kind(s)) === S.lawKind)) && (!S.lawCat || s[6] === S.lawCat))
      .sort((a, b) => (q ? (plain(b[1]) === pq) - (plain(a[1]) === pq) : 0) || citedCases(b[0]) - citedCases(a[0]) || kind(a) - kind(b));
    if (rows.length) {
      $('#lawList').innerHTML = rows.slice(0, S.lawShown).map(([id, name, n]) =>
        `<button role="option" type="button" data-law="${esc(id)}" aria-current="${id === S.lawId}"><b>${esc(name)}</b><span>${citedCases(id) ? `판례 ${fmtN(citedCases(id))} · ` : ''}${fmtN(n)}조</span></button>`).join('')
        + (rows.length > S.lawShown ? `<button type="button" class="more" data-more-laws>${fmtN(rows.length)}개 중 ${fmtN(S.lawShown)}개 표시 · 더 보기</button>` : '');
      return;
    }
    $('#lawList').innerHTML = q
      ? `<p class="empty">‘${esc(q)}’에 맞는 법령이 ${S.lawCat ? `‘${esc(S.lawCat)}’ 분야에` : `렛츠로가 받아 둔 ${fmtN(S.statutes.length)}개 법령에`}는 없어요.</p>
        <ol class="msteps">
          <li><b>원문으로 가기</b> — <a href="https://www.law.go.kr/LSW/lsSc.do?query=${encodeURIComponent(q)}" target="_blank" rel="noopener">국가법령정보센터에서 ‘${esc(q)}’ 찾기</a></li>
          <li><b>관련 법령 보기</b> — 검색어를 지우고 ${fmtN(S.statutes.length)}개 법령 목록에서 비슷한 법령을 찾습니다</li>
          <li><b>판례·의안에서 찾기</b> — <a href="cases.html?q=${encodeURIComponent(q)}">판례·결정·해석에서 ‘${esc(q)}’ 찾기</a></li>
        </ol>`
      : '<p class="empty">맞는 법령이 없습니다.</p>';
  }

  /* 조문 표기 '제6조의3' → '6-3'. 숫자만 남기면 제63조와 섞인다. */
  const artKey = label => { const m = /제\s*(\d+)조(?:의\s*(\d+))?/.exec(label || ''); return m ? m[1] + (m[2] ? `-${m[2]}` : '') : ''; };
  const citedCases = id => (S.cites && S.cites.laws[id] && S.cites.laws[id].n) || 0;
  const citedArt = no => (S.cites && S.law && S.cites.laws[S.law.id] && S.cites.laws[S.law.id].a[no]) || 0;

  /* 이 조문을 근거로 쓰는 상황 안내 */
  const topicsOf = label => (S.topics || []).filter(t => (t.statutes || []).some(x => x.art === label && S.law && x.law === S.law.name));

  function artHTML(a, q) {
    let text = esc(a[2]);
    if (q) {
      const rx = new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi');
      text = text.replace(rx, '<mark>$1</mark>');
    }
    const no = artKey(a[0]), cited = citedArt(no);
    return `<div class="art${no && no === String(S.artFocus) ? ' focus' : ''}"${no ? ` id="art-${no}"` : ''}><h4><span>${esc(a[0])}</span>${esc(a[1])}</h4><p>${text}</p><a class="art-cases" href="cases.html?q=${encodeURIComponent(((S.law && S.law.name) || '') + ' ' + a[0] + ' ' + (a[1] || ''))}">${cited ? `이 조문을 인용한 판례 ${fmtN(cited)}건 · ` : ''}판례·사건사고 모아보기 →</a>${topicsOf(a[0]).map(t => `<a class="art-cases" href="index.html#topic=${esc(t.id)}">‘${esc(t.name)}’ 상황 안내 →</a>`).join('')}</div>`;
  }

  function drawLaw() {
    const law = S.law;
    if (!law) { $('#lawBody').innerHTML = '<p class="empty">법령을 고르세요.</p>'; return; }
    const q = S.artQ.trim();
    const arts = q ? law.articles.filter(a => (a[1] || '').includes(q) || (a[2] || '').includes(q)) : law.articles;
    const shown = arts.slice(0, S.artShown);
    $('#lawBody').innerHTML = `
      <h2>${esc(law.name)}</h2>
      <div class="lm"><span>${esc(law.type || '법률')}</span>${law.ministry ? `<span>소관 ${esc(law.ministry)}</span>` : ''}<span>시행 ${esc(law.enforced ? dotDate(law.enforced) : '')}</span><span class="num">조문 ${fmtN(law.count)}개</span>${(law.upcoming || []).length ? `<span>개정 시행 예정 ${esc(dotDate(law.upcoming[0]))}</span>` : ''}${S.cites && citedCases(law.id) ? tip(`인용 건수는 렛츠로가 전문을 분석한 판례 ${fmtN(S.cites.cases)}건에서 센 값입니다. 옛 판결은 당시 조문이 지금과 다를 수 있습니다.`, 'tip-d', '인용 건수 안내') : ''}</div>
      <div class="filters" style="position:static;margin-top:16px;border-bottom:1px solid var(--line)">
        <div class="grow"><input type="search" id="artQ" placeholder="이 법령의 조문에서 찾기 — 보증금, 해고" value="${esc(S.artQ)}" aria-label="조문 검색"></div>
        <a class="btn line sm" href="https://www.law.go.kr/법령/${encodeURIComponent(law.name)}" target="_blank" rel="noopener">원문 ${ic('ext', 'sm')}</a>
      </div>
      <div class="list-meta"><span><b class="num" style="color:var(--ink)">${fmtN(arts.length)}</b>개 조문 중 <b class="num" style="color:var(--ink)">${fmtN(shown.length)}</b>개 표시</span><span>${q ? `‘${esc(q)}’ 검색` : '현행 조문 순서'}</span></div>
      <div class="arts">${shown.map(a => artHTML(a, q)).join('') || '<p class="empty">맞는 조문이 없습니다.</p>'}</div>
      ${arts.length > shown.length ? `<div class="pager"><button type="button" data-more-arts>${fmtN(Math.min(80, arts.length - shown.length))}개 조문 더 보기</button></div>` : ''}`;
    const input = $('#artQ');
    if (input) {
      let t = 0;
      input.addEventListener('input', e => { clearTimeout(t); t = setTimeout(() => { S.artQ = e.target.value; S.artShown = 80; drawLaw(); const el = $('#artQ'); if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); } }, 260); });
    }
  }

  async function selectLaw(id, push = true) {
    if (!id) return;
    S.lawId = id; S.artShown = 80; S.artQ = '';
    drawLawList();
    $('#lawBody').innerHTML = L.skel(3);
    try {
      if (!S.laws[id]) S.laws[id] = await json(`data/archive/law/${id}.json`);
      S.law = S.laws[id];
      if (S.artFocus) {   // 뒤쪽 조문(형법 제347조 등)도 그 자리까지 펼친 뒤 이동한다
        const at = S.law.articles.findIndex(a => artKey(a[0]) === S.artFocus);
        if (at >= S.artShown) S.artShown = at + 20;
      }
      drawLaw();
      if (S.artFocus) {
        const el = document.getElementById(`art-${S.artFocus}`);
        if (el) { el.scrollIntoView({ block: 'center' }); }
      }
      if (push) history.replaceState(null, '', `statutes.html?law=${encodeURIComponent(id)}${S.artFocus ? `&art=${S.artFocus}` : ''}`);
    } catch {
      $('#lawBody').innerHTML = '<p class="empty" role="alert">조문을 불러오지 못했습니다. 연결을 확인한 뒤 다시 시도해 주세요.<br><button type="button" class="btn-retry" data-retry-law>다시 시도</button></p>';
    }
  }

  /* ------------------------------------------------------------ 의안 */
  function setupBillFilters() {
    const domains = [...new Set(S.bills.map(b => b[5]).filter(Boolean))].sort();
    const results = [...new Set(S.bills.map(b => b[6]).filter(Boolean))].sort((a, b) => b.localeCompare(a));
    $('#billDomain').innerHTML = `<option value="all">분야 전체</option>` + domains.map(d => `<option value="${esc(d)}">${esc(d)}</option>`).join('');
    $('#billResult').innerHTML = `<option value="all">처리 결과 전체</option>` + results.map(d => `<option value="${esc(d)}">${esc(d)}</option>`).join('');
  }

  function drawBills(append = false) {
    let rows = S.bills;
    if (S.billDomain !== 'all') rows = rows.filter(b => b[5] === S.billDomain);
    if (S.billResult !== 'all') rows = rows.filter(b => b[6] === S.billResult);
    if (S.billQ) {
      const words = S.billQ.toLowerCase().split(/\s+/).filter(Boolean);
      rows = rows.filter(b => { const hay = `${b[1]} ${b[2]} ${b[4]}`.toLowerCase(); return words.every(w => hay.includes(w)); });
    }
    const shown = rows.slice(0, S.billShown);
    const html = shown.map(r => L.rowHTML(L.toItem('bill', r))).join('');
    if (append) $('#billList').insertAdjacentHTML('beforeend', html);
    else $('#billList').innerHTML = html || '<p class="empty">조건에 맞는 의안이 없습니다.</p>';
    /* 의안 총수는 manifest.totals.bill 단일 기준 — 목록 길이와 섞어 쓰지 않는다. */
    const billTotal = S.manifest?.totals?.bill;
    $('#billMeta').innerHTML = `<span><b class="num" style="color:var(--ink)">${fmtN(rows.length)}</b>건 중 <b class="num" style="color:var(--ink)">${fmtN(Math.min(S.billShown, rows.length))}</b>건 표시${billTotal ? ` · 전체 의안 ${fmtN(billTotal)}건` : ''}</span><span>22대 국회 ${tip('출처: 열린국회정보', 'tip-d', '의안 출처')}</span>`;
    $('#billPager').innerHTML = rows.length > S.billShown ? `<button type="button" data-more-bills>${fmtN(Math.min(40, rows.length - S.billShown))}건 더 보기</button>` : '';
  }

  /* ------------------------------------------------------------ 시작 */
  async function boot() {
    L.mountChrome('statutes');
    L.bindPull($('#lawBody')); L.bindPull($('#billList'));
    if ($('#lawList') && !$('#lawList').children.length) $('#lawList').innerHTML = L.skel(5);
    if ($('#billList')) $('#billList').innerHTML = L.skel(4);
    const [manifest, statutes, bills, cites, topics] = await Promise.all([
      json('data/archive/manifest.json').catch(() => null),
      json('data/archive/statutes.json').catch(() => null),
      json('data/archive/bills.json').catch(() => []),
      json('data/analysis/law_cites.json').catch(() => null),
      json('data/topics.json').catch(() => null),
    ]);
    S.topics = (topics && topics.topics) || [];
    S.manifest = manifest; S.statutes = statutes || []; S.statutesFailed = !statutes; S.bills = bills || []; S.cites = cites && cites.laws ? cites : null;
    L.showFreshness(S.manifest);
    if (S.manifest) {
      const t = S.manifest.totals;
      $('#pageCounts').innerHTML = `<span><b class="num" data-roll="${S.statutes.length || t.statutes}">0</b>개 법령</span><span><b class="num" data-roll="${S.statutes.reduce((n, s) => n + (s[2] || 0), 0) || t.articles}">0</b>개 조문</span><span><b class="num" data-roll="${t.bill}">0</b>건 의안</span>`;
      L.rollNumbers($('#pageCounts'));
    }
    const cats = [...new Set(S.statutes.map(s => s[6]).filter(Boolean))].sort();
    $('#lawCat').innerHTML = `<option value="">전체 분야</option>${cats.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('')}`;
    $('#lawCat').hidden = !cats.length;
    drawLawList();
    setupBillFilters();
    drawBills();

    document.addEventListener('click', e => {
      const lb = e.target.closest('[data-law]');
      if (lb) { S.artFocus = ''; L.motionOpen(lb, () => selectLaw(lb.dataset.law), '#lawBody'); return; }
      if (e.target.closest('[data-retry-law]')) { selectLaw(S.lawId, false); return; }
      if (e.target.closest('[data-retry-boot]')) { location.reload(); return; }
      if (e.target.closest('[data-more-laws]')) { S.lawShown += 60; drawLawList(); return; }
      if (e.target.closest('[data-more-arts]')) { S.artShown += 80; drawLaw(); return; }
      if (e.target.closest('[data-more-bills]')) { S.billShown += 40; drawBills(true); return; }
      const v = e.target.closest('[data-view]');
      if (v) {
        const view = v.dataset.view;
        document.querySelectorAll('[data-view]').forEach(b => b.setAttribute('aria-selected', String(b.dataset.view === view)));
        $('#view-law').hidden = view !== 'law';
        $('#view-bill').hidden = view !== 'bill';
      }
    });
    $('#lawQ').addEventListener('input', () => { S.lawShown = 60; drawLawList(); });
    $('#lawKind').addEventListener('change', e => { S.lawKind = e.target.value; S.lawShown = 60; drawLawList(); });
    $('#lawCat').addEventListener('change', e => { S.lawCat = e.target.value; S.lawShown = 60; drawLawList(); });
    let bt = 0;
    $('#billQ').addEventListener('input', e => { clearTimeout(bt); bt = setTimeout(() => { S.billQ = e.target.value; S.billShown = 40; drawBills(); }, 200); });
    $('#billDomain').addEventListener('change', e => { S.billDomain = e.target.value; S.billShown = 40; drawBills(); });
    $('#billResult').addEventListener('change', e => { S.billResult = e.target.value; S.billShown = 40; drawBills(); });

    const qs = new URLSearchParams(location.search);
    const wanted = qs.get('law');
    S.artFocus = (/^\d+(-\d+)?$/.exec(qs.get('art') || '') || [''])[0];
    await selectLaw(wanted || $('#lawList [data-law]')?.dataset.law, false);
    L.boot();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();

  /* 검색 버튼·엔터: 입력창의 input 이벤트를 다시 보내 기존 검색 흐름을 그대로 실행한다 */
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-search-for]'); if (!b) return;
    const i = document.getElementById(b.dataset.searchFor); if (!i) return;
    i.dispatchEvent(new Event('input', { bubbles: true }));
  });
  document.addEventListener('keydown', e => {
    const i = e.target; if (e.key !== 'Enter' || e.isComposing || !(i instanceof HTMLInputElement) || i.type !== 'search') return;
    if (!i.parentElement?.querySelector('[data-search-for]')) return;
    e.preventDefault();
    i.dispatchEvent(new Event('input', { bubbles: true }));
  });
})();
