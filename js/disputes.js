/* 렛츠로 — 보험·생활분쟁 (분쟁 사례 + 지급 비교공시 + 관련 판례) */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, dotDate, json, safeUrl } = L;

  const S = { insu: { scenarios: [], precedents: [] }, klia: null, cat: '전체', all: false };

  const group = c => (c || '기타').split('·')[0].replace(/진단비$/, ' 진단비').trim();
  const PIC = [[/치아/, 'clinic'], [/표적|항암/, 'dna'], [/암/, 'cells'], [/뇌/, 'docw'], [/심장/, 'ward'], [/수술/, 'nurse'], [/간병|치매/, 'care'], [/자동차|운전/, 'cardoor'], [/배상/, 'apt2'], [/실손/, 'umb']];
  const picOf = c => (PIC.find(p => p[0].test(c)) || [0, 'umb'])[1];

  function drawCats() {
    const gs = {};
    (S.insu.scenarios || []).forEach(s => { const g = group(s.category); gs[g] = (gs[g] || 0) + 1; });
    const list = Object.entries(gs).sort((a, b) => b[1] - a[1]);
    $('#catTabs').innerHTML = list.map(([g, n]) =>
      `<li><button type="button" data-cat="${esc(g)}" aria-pressed="${g === S.cat}">${L.pic(picOf(g), '160px')}<span class="cap"><b>${esc(g)}</b><span>${n}건</span></span></button></li>`).join('');
  }

  function drawScn() {
    const all = (S.insu.scenarios || []).filter(s => S.cat === '전체' || group(s.category) === S.cat);
    const sc = S.all || S.cat !== '전체' ? all : all.slice(0, 6);
    $('#scnList').innerHTML = sc.map(s => `<button type="button" data-scn="${esc(s.id)}">
      <span class="k">${esc(s.category)}</span><b>${esc(s.issue)}</b><span class="p">${esc(s.denial)}</span>
      <span class="f">준비할 서류 ${(s.docs || []).length}가지${(s.cases || []).length ? ` · 대법원 판결 ${s.cases.length}건` : ''}</span></button>`).join('')
      + (all.length > sc.length ? `<div class="pager"><button type="button" data-more>사례 ${all.length - sc.length}건 더 보기</button></div>` : '');
  }

  function openScn(id) {
    const s = (S.insu.scenarios || []).find(x => x.id === id); if (!s) return;
    L.openModal(`<div class="mb-in">
      <div class="m-p">${L.pic(picOf(s.category), '(max-width:760px) 100vw, 720px')}</div>
      <div class="mk"><span>${esc(s.category)}</span></div>
      <h3 id="mTitle">${esc(s.issue)}</h3>
      ${s.years ? `<div class="mm"><span>가입 시기 ${esc(s.years)}</span></div>` : ''}
      ${(s.docs || []).length ? `<div class="issue-block"><h4>이 서류를 준비하세요</h4><ol class="docs">${s.docs.map(d => `<li>${esc(d)}</li>`).join('')}</ol></div>` : ''}
      <div class="issue-block"><h4>보험사가 거절한 이유</h4><p>${esc(s.denial)}</p></div>
      ${s.clause ? `<div class="issue-block"><h4>약관에는</h4><p>${esc(s.clause)}</p></div>` : ''}
      ${(s.cases || []).length ? `<div class="issue-block"><h4>관련 대법원 판결</h4><div class="law">${s.cases.map(c => `<a href="${esc(safeUrl(c.url))}" target="_blank" rel="noopener"><span class="num">${esc(c.no)}</span> 원문 ${ic('ext', 'sm')}</a>`).join('')}</div></div>` : ''}
      <div class="mact"><a class="btn pri" href="https://pyw31337.github.io/insu/" target="_blank" rel="noopener">렛츠인슈 청구 가이드 ${ic('ext', 'sm')}</a><a class="btn line" href="cases.html?topic=insurance">보험금 분쟁 판례 보기</a></div>
      <p class="mfoot">${tip('출처: 렛츠인슈 보험금 심사 매트릭스 · 판례 결론은 원문으로 확인하세요', 'tip-d', '분쟁 사례 출처')}</p></div>`, '#scn=' + s.id);
  }

  function drawKlia() {
    const k = S.klia;
    if (!k || !(k.rows || []).length) { $('#kliaTable').innerHTML = '<p class="empty">비교공시 자료를 불러오지 못했습니다.</p>'; return; }
    const rows = k.rows.filter(r => r.insurer !== '합계').slice().sort((a, b) => (b.no_pay_rate || 0) - (a.no_pay_rate || 0));
    const total = k.rows.find(r => r.insurer === '합계');
    $('#kliaAsOf').innerHTML = tip(`${k.as_of || ''} · ${k.basis || ''}. ${k.caveat || ''}`, 'tip-d', '공시 기준');
    const max = Math.max(...rows.map(r => r.no_pay_rate || 0), .01);
    const per = v => v == null ? '–' : `${v}%`;
    $('#kliaTable').innerHTML = `${total ? `<div class="kl-n"><b>${total.no_pay_rate}<small>%</small></b><p>청구한 보험금 가운데 지급하지 않은 비율, ${rows.length}개사 합계</p>
        <b>${total.fast_pay_days}<small>일</small></b><p>신속지급 대상이 보험금을 받기까지 걸린 평균 기간</p></div>` : ''}
      <ol class="kl-b">${rows.map(r => `<li${total && r.no_pay_rate > total.no_pay_rate ? ' class="hi"' : ''}><span>${esc(r.insurer)}</span><i style="width:${100 * (r.no_pay_rate || 0) / max}%"></i><b class="num">${per(r.no_pay_rate)}</b><small class="num">신속지급 ${per(r.fast_pay_ratio)}</small></li>`).join('')}</ol>`;
    $('#kliaNote').innerHTML = `진한 막대는 합계보다 높은 회사입니다. 청구가 적은 회사는 몇 건 차이로도 크게 달라집니다. <a href="${esc(safeUrl(k.source_url))}" target="_blank" rel="noopener">${esc(k.source || '')} 원문 ${ic('ext', 'sm')}</a>`;
  }

  function drawPrec() {
    const rows = (S.insu.precedents || []).slice(0, 10);
    $('#insuPrec').innerHTML = rows.map(p => `<a class="row rw" href="${esc(safeUrl(p.official_url))}" target="_blank" rel="noopener">
      ${L.bigDate(p.judgment_date)}<span class="rm"><span class="rt">${esc(p.case_name)}</span>
      <span class="rs"><span class="tp">${esc(p.court)}</span><span class="num">${esc(p.case_number)}</span></span></span>
      <span class="rx">${ic('ext', 'sm')}</span></a>`).join('') || '<p class="empty">연결된 판례가 없습니다.</p>';
  }

  async function boot() {
    L.mountChrome('disputes');
    L.bindPull($('#scnList'));   // §32-7
    ['#scnList', '#kliaTable', '#insuPrec'].forEach(sel => { const el = $(sel); if (el && !el.children.length && !el.textContent.trim()) el.innerHTML = L.skel(3); });
    const [linked, klia] = await Promise.all([
      json('data/linked_feeds.json').catch(() => null),
      json('data/klia_payout_disclosure.json').catch(() => null),
    ]);
    S.insu = linked?.insu || S.insu;
    S.klia = klia;
    const cited = (S.insu.scenarios || []).filter(s => (s.cases || []).length).length;
    $('#pageCounts').innerHTML = `<span><b class="num" data-roll="${(S.insu.scenarios || []).length}">0</b>건 분쟁 사례</span><span><b class="num" data-roll="${cited}">0</b>건 판례 인용</span><span><b class="num" data-roll="${(S.klia?.rows || []).filter(r => r.insurer !== '합계').length}">0</b>개사 지급 공시</span><span><b class="num" data-roll="${(S.insu.precedents || []).length}">0</b>건 보험 관련 판례</span>`;
    L.rollNumbers($('#pageCounts'));
    drawCats(); drawScn(); drawKlia(); drawPrec();
    document.addEventListener('click', e => {
      const c = e.target.closest('[data-cat]');
      if (c) { S.cat = S.cat === c.dataset.cat ? '전체' : c.dataset.cat; S.all = false; drawCats(); drawScn(); return; }
      const s = e.target.closest('[data-scn]');
      if (s) { L.motionOpen(s, () => openScn(s.dataset.scn)); return; }
      if (e.target.closest('[data-more]')) { S.all = true; drawScn(); }
    });
    L.boot();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
