/* 렛츠로 — 국회 법령 조문 (전문 뷰어) */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, dotDate, json, hasText } = L;

  const S = {
    manifest: null, statutes: [], law: null, lawId: '', laws: {}, artShown: 20, lawShown: 14, lawKind: '', artQ: '', cites: null, lawCat: '',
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
          <li><b>판결에서 찾기</b> — <a href="cases.html?q=${encodeURIComponent(q)}">판결 찾기에서 ‘${esc(q)}’ 찾기</a></li>
        </ol>`
      : '<p class="empty">맞는 법령이 없습니다.</p>';
  }

  /* 조문 표기 '제6조의3' → '6-3'. 숫자만 남기면 제63조와 섞인다. */
  const FEATURED = [['주택임대차보호법', 'keys'], ['근로기준법', 'workers'], ['민법', 'paper'], ['형법', 'cctv'], ['도로교통법', 'signal'], ['형사소송법', 'door'], ['민사소송법', 'steps'], ['대한민국헌법', 'pillar']];
  function drawTiles() {
    $('#lawTiles').innerHTML = FEATURED.map(([name, p]) => [S.statutes.find(s => s[1] === name), p]).filter(([s]) => s).map(([s, p]) => `<li><button type="button" data-law="${esc(s[0])}" aria-pressed="${s[0] === S.lawId}">${L.pic(p, '(max-width:760px) 150px, 160px')}<span class="cap"><b>${esc(s[1])}</b><span class="num">${citedCases(s[0]) ? `판결 ${fmtN(citedCases(s[0]))}건` : `${fmtN(s[2])}조`}</span></span></button></li>`).join('');
  }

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
    text = text.replace(/^\s*제\d+조(?:의\d+)?\s*(?:\([^)]*\))?\s*/, '');   // 번호와 제목은 위에 크게 적었다
    return `<article class="ar${no && no === String(S.artFocus) ? ' focus' : ''}"${no ? ` id="art-${no}"` : ''}><h3><b>${esc(a[0])}</b><span>${esc(a[1])}</span></h3><div><p>${text}</p>
      <div class="ar-l">${cited ? `<a href="cases.html?q=${encodeURIComponent(((S.law && S.law.name) || '') + ' ' + a[0])}">이 조문이 쓰인 판결 <b class="num">${fmtN(cited)}</b>건</a>` : ''}${topicsOf(a[0]).map(t => `<a href="topics.html?id=${esc(t.id)}">${esc(t.name)} 안내</a>`).join('')}</div></div></article>`;
  }

  function drawLaw() {
    const law = S.law;
    if (!law) { $('#lawBody').innerHTML = '<p class="empty">법령을 고르세요.</p>'; return; }
    const q = S.artQ.trim();
    const arts = q ? law.articles.filter(a => (a[1] || '').includes(q) || (a[2] || '').includes(q)) : law.articles;
    const shown = arts.slice(0, S.artShown);
    const am = (S.cites && S.cites.laws[law.id] || {}).a || {};
    const top = q ? [] : Object.entries(am).map(([k, n]) => [law.articles.find(a => artKey(a[0]) === k), k, n]).filter(x => x[0] && x[2] > 4).sort((x, y) => y[2] - x[2]).slice(0, 5);
    $('#lawBody').innerHTML = `
      <div class="law-h"><h2>${esc(law.name)}</h2><p>${esc(law.type || '법률')}${hasText(law.ministry) ? ` · ${esc(law.ministry)}` : ''} · ${esc(law.enforced ? dotDate(law.enforced) : '')} 시행 · ${fmtN(law.count)}조 ${S.cites && citedCases(law.id) ? tip(`인용 건수는 렛츠로가 전문을 분석한 판례 ${fmtN(S.cites.cases)}건에서 센 값입니다. 옛 판결은 당시 조문이 지금과 다를 수 있습니다.`, 'tip-d', '인용 건수 안내') : ''}</p>${(law.upcoming || []).length ? `<p class="up">${esc(dotDate(law.upcoming[0]))}에 바뀐 내용이 시행됩니다</p>` : ''}
        <a class="btn line" href="https://www.law.go.kr/법령/${encodeURIComponent(law.name)}" target="_blank" rel="noopener">공식 원문 ${ic('ext', 'sm')}</a></div>
      ${top.length > 2 ? `<h3 class="st-h">판결에 가장 많이 쓰인 조문</h3><ul class="bars tb">${top.map(([a, k, n]) => `<li><button type="button" data-goto-art="${esc(k)}"><span><b>${esc(a[0])}</b> ${esc(a[1])}</span><i style="width:${100 * n / top[0][2]}%"></i><b>${fmtN(n)}</b></button></li>`).join('')}</ul>` : ''}
      <input type="search" class="inp" id="artQ" placeholder="이 법에서 낱말 찾기" value="${esc(S.artQ)}" aria-label="조문 검색">
      ${q ? `<p class="law-c">‘${esc(q)}’ 찾은 조문 ${fmtN(arts.length)}개</p>` : ''}
      <div class="ars">${shown.map(a => artHTML(a, q)).join('') || '<p class="empty">맞는 조문이 없습니다.</p>'}</div>
      ${arts.length > shown.length ? `<div class="pager"><button type="button" data-more-arts>${fmtN(Math.min(20, arts.length - shown.length))}개 조문 더 보기</button></div>` : ''}`;
    const input = $('#artQ');
    if (input) {
      let t = 0;
      input.addEventListener('input', e => { clearTimeout(t); t = setTimeout(() => { S.artQ = e.target.value; S.artShown = 20; drawLaw(); const el = $('#artQ'); if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); } }, 260); });
    }
  }

  async function selectLaw(id, push = true) {
    if (!id) return;
    S.lawId = id; S.artShown = 20; S.artQ = '';
    drawLawList(); drawTiles();
    $('#lawBody').innerHTML = L.skel(3);
    try {
      if (!S.laws[id]) S.laws[id] = await json(`data/archive/law/${id}.json`);
      S.law = S.laws[id];
      if (S.artFocus) {   // 뒤쪽 조문(형법 제347조 등)도 그 자리까지 펼친 뒤 이동한다
        const at = S.law.articles.findIndex(a => artKey(a[0]) === S.artFocus);
        if (at >= S.artShown) S.artShown = at + 20;
      }
      drawLaw();
      // 마이페이지 '최근 본 법령'에 남긴다(이 브라우저에만)
      L.recordRecentLaw({ id: S.law.id, name: S.law.name, count: S.law.count || (S.law.articles || []).length });
      if (S.artFocus) {
        const el = document.getElementById(`art-${S.artFocus}`);
        if (el) { el.scrollIntoView({ block: 'center' }); }
      }
      if (push) history.replaceState(null, '', `statutes.html?law=${encodeURIComponent(id)}${S.artFocus ? `&art=${S.artFocus}` : ''}`);
    } catch {
      $('#lawBody').innerHTML = '<p class="empty" role="alert">조문을 불러오지 못했습니다. 연결을 확인한 뒤 다시 시도해 주세요.<br><button type="button" class="btn-retry" data-retry-law>다시 시도</button></p>';
    }
  }

  /* ------------------------------------------------------------ 시작 */
  async function boot() {
    L.mountChrome('statutes');
    L.bindPull($('#lawBody'));
    if ($('#lawList') && !$('#lawList').children.length) $('#lawList').innerHTML = L.skel(5);
    const [manifest, statutes, cites, topics] = await Promise.all([
      json('data/archive/manifest.json').catch(() => null),
      json('data/archive/statutes.json').catch(() => null),
      json('data/analysis/law_cites.json').catch(() => null),
      json('data/topics.json').catch(() => null),
    ]);
    S.topics = (topics && topics.topics) || [];
    S.manifest = manifest; S.statutes = statutes || []; S.statutesFailed = !statutes; S.cites = cites && cites.laws ? cites : null;
    L.showFreshness(S.manifest);
    if (S.manifest) {
      const t = S.manifest.totals;
      $('#pageCounts').innerHTML = `<span><b class="num" data-roll="${S.statutes.length || t.statutes}">0</b>개 법령</span><span><b class="num" data-roll="${S.statutes.reduce((n, s) => n + (s[2] || 0), 0) || t.articles}">0</b>개 조문</span>`;
      L.rollNumbers($('#pageCounts'));
    }
    const cats = [...new Set(S.statutes.map(s => s[6]).filter(Boolean))].sort();
    $('#lawCat').innerHTML = `<option value="">전체 분야</option>${cats.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('')}`;
    $('#lawCat').hidden = !cats.length;
    drawLawList();

    document.addEventListener('click', e => {
      const lb = e.target.closest('[data-law]');
      if (lb) { S.artFocus = ''; L.motionOpen(lb, () => selectLaw(lb.dataset.law), '#lawBody'); return; }
      if (e.target.closest('[data-retry-law]')) { selectLaw(S.lawId, false); return; }
      if (e.target.closest('[data-retry-boot]')) { location.reload(); return; }
      if (e.target.closest('[data-more-laws]')) { S.lawShown += 40; drawLawList(); return; }
      if (e.target.closest('[data-more-arts]')) { S.artShown += 20; drawLaw(); return; }
      const ga = e.target.closest('[data-goto-art]');
      if (ga) { S.artFocus = ga.dataset.gotoArt; selectLaw(S.lawId); }
    });
    $('#lawQ').addEventListener('input', () => { S.lawShown = 14; drawLawList(); });
    $('#lawKind').addEventListener('change', e => { S.lawKind = e.target.value; S.lawShown = 14; drawLawList(); });
    $('#lawCat').addEventListener('change', e => { S.lawCat = e.target.value; S.lawShown = 14; drawLawList(); });
    const qs = new URLSearchParams(location.search);
    const wanted = qs.get('law');
    S.artFocus = (/^\d+(-\d+)?$/.exec(qs.get('art') || '') || [''])[0];
    await selectLaw(wanted || S.statutes.find(x => x[1] === FEATURED[0][0])?.[0] || $('#lawList [data-law]')?.dataset.law, false);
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
