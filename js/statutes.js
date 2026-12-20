/* 렛츠로 — 국회 의안·법령 (조문 전문 뷰어 + 의안 목록) */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, dotDate, json } = L;

  const S = {
    manifest: null, statutes: [], law: null, lawId: '', laws: {}, artShown: 80, artQ: '',
    bills: [], billQ: '', billDomain: 'all', billResult: 'all', billShown: 40,
  };

  /* ------------------------------------------------------------ 법령 */
  function drawLawList() {
    if (S.statutesFailed) {
      $('#lawList').innerHTML = '<p class="empty" role="alert">법령 목록을 불러오지 못했습니다. 연결을 확인한 뒤 다시 시도해 주세요.<br><button type="button" class="btn-retry" data-retry-boot>다시 시도</button></p>';
      return;
    }
    const q = $('#lawQ').value.trim().toLowerCase();
    const rows = S.statutes.filter(s => !q || s[1].toLowerCase().includes(q));
    if (rows.length) {
      $('#lawList').innerHTML = rows.map(([id, name, n]) =>
        `<button role="option" type="button" data-law="${esc(id)}" aria-current="${id === S.lawId}"><b>${esc(name)}</b><span>${fmtN(n)}조</span></button>`).join('');
      return;
    }
    $('#lawList').innerHTML = q
      ? `<p class="empty">‘${esc(q)}’에 맞는 법령이 렛츠로가 받아 둔 59개 생활법령에는 없어요.</p>
        <ol class="msteps">
          <li><b>원문으로 가기</b> — <a href="https://www.law.go.kr/LSW/lsSc.do?query=${encodeURIComponent(q)}" target="_blank" rel="noopener">국가법령정보센터에서 ‘${esc(q)}’ 찾기</a></li>
          <li><b>관련 법령 보기</b> — 검색어를 지우고 59개 법령 목록에서 비슷한 법령을 찾습니다</li>
          <li><b>판례·의안에서 찾기</b> — <a href="cases.html?q=${encodeURIComponent(q)}">판례·결정·해석에서 ‘${esc(q)}’ 찾기</a></li>
        </ol>`
      : '<p class="empty">맞는 법령이 없습니다.</p>';
  }

  function artHTML(a, q) {
    let text = esc(a[2]);
    if (q) {
      const rx = new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi');
      text = text.replace(rx, '<mark>$1</mark>');
    }
    const no = String(a[0] || '').replace(/[^0-9]/g, '');
    return `<div class="art${no && no === String(S.artFocus) ? ' focus' : ''}"${no ? ` id="art-${no}"` : ''}><h4><span>${esc(a[0])}</span>${esc(a[1])}</h4><p>${text}</p><a class="art-cases" href="cases.html?q=${encodeURIComponent(((S.law && S.law.name) || '') + ' ' + a[0] + ' ' + (a[1] || ''))}">이 법조문 판례·사건사고 모아보기 →</a></div>`;
  }

  function drawLaw() {
    const law = S.law;
    if (!law) { $('#lawBody').innerHTML = '<p class="empty">법령을 고르세요.</p>'; return; }
    const q = S.artQ.trim();
    const arts = q ? law.articles.filter(a => (a[1] || '').includes(q) || (a[2] || '').includes(q)) : law.articles;
    const shown = arts.slice(0, S.artShown);
    $('#lawBody').innerHTML = `
      <h2>${esc(law.name)}</h2>
      <div class="lm"><span>${esc(law.type || '법률')}</span>${law.ministry ? `<span>소관 ${esc(law.ministry)}</span>` : ''}<span>시행 ${esc(law.enforced ? dotDate(law.enforced) : '')}</span><span class="num">조문 ${fmtN(law.count)}개</span></div>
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
    const [manifest, statutes, bills] = await Promise.all([
      json('data/archive/manifest.json').catch(() => null),
      json('data/archive/statutes.json').catch(() => null),
      json('data/archive/bills.json').catch(() => []),
    ]);
    S.manifest = manifest; S.statutes = statutes || []; S.statutesFailed = !statutes; S.bills = bills || [];
    L.showFreshness(S.manifest);
    if (S.manifest) {
      const t = S.manifest.totals;
      $('#pageCounts').innerHTML = `<span><b class="num" data-roll="${t.statutes}">0</b>개 법령</span><span><b class="num" data-roll="${t.articles}">0</b>개 조문</span><span><b class="num" data-roll="${t.bill}">0</b>건 의안</span>`;
      L.rollNumbers($('#pageCounts'));
    }
    drawLawList();
    setupBillFilters();
    drawBills();

    document.addEventListener('click', e => {
      const lb = e.target.closest('[data-law]');
      if (lb) { L.motionOpen(lb, () => selectLaw(lb.dataset.law), '#lawBody'); return; }
      if (e.target.closest('[data-retry-law]')) { selectLaw(S.lawId, false); return; }
      if (e.target.closest('[data-retry-boot]')) { location.reload(); return; }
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
    $('#lawQ').addEventListener('input', drawLawList);
    let bt = 0;
    $('#billQ').addEventListener('input', e => { clearTimeout(bt); bt = setTimeout(() => { S.billQ = e.target.value; S.billShown = 40; drawBills(); }, 200); });
    $('#billDomain').addEventListener('change', e => { S.billDomain = e.target.value; S.billShown = 40; drawBills(); });
    $('#billResult').addEventListener('change', e => { S.billResult = e.target.value; S.billShown = 40; drawBills(); });

    const qs = new URLSearchParams(location.search);
    const wanted = qs.get('law');
    S.artFocus = (qs.get('art') || '').replace(/[^0-9]/g, '');
    await selectLaw(wanted || S.statutes[0]?.[0], false);
    L.boot();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
