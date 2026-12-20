/* 렛츠로 — 보험·생활분쟁 (분쟁 사례 + 지급 비교공시 + 관련 판례) */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, dotDate, json, safeUrl } = L;

  const S = { insu: { scenarios: [], precedents: [] }, klia: null, cat: '전체', all: false };

  const group = c => (c || '기타').split('·')[0].replace(/진단비$/, ' 진단비').trim();

  function drawCats() {
    const gs = {};
    (S.insu.scenarios || []).forEach(s => { const g = group(s.category); gs[g] = (gs[g] || 0) + 1; });
    const list = Object.entries(gs).sort((a, b) => b[1] - a[1]);
    $('#catTabs').innerHTML = [['전체', (S.insu.scenarios || []).length], ...list].map(([g, n]) =>
      `<button role="tab" type="button" data-cat="${esc(g)}" aria-selected="${g === S.cat}">${esc(g)} <span class="num" style="opacity:.55">${n}</span></button>`).join('');
  }

  function drawScn() {
    const all = (S.insu.scenarios || []).filter(s => S.cat === '전체' || group(s.category) === S.cat);
    const sc = S.all ? all : all.slice(0, 8);
    $('#scnList').innerHTML = sc.map(s => `<div class="scn">
      <button type="button" data-scn="${esc(s.id)}" style="text-align:left"><span class="c">${esc(s.category)}</span><b>${esc(s.issue)}</b><p>${esc(s.denial)}</p></button>
      <div class="cases">${(s.cases || []).length ? s.cases.map(c => `<a class="case-no" href="${esc(safeUrl(c.url))}" target="_blank" rel="noopener">대법원 <span class="num">${esc(c.no)}</span></a>`).join('') : '<span class="case-no none">인용 판례 없음</span>'}</div>
    </div>`).join('') + (all.length > sc.length ? `<div class="pager"><button type="button" data-more>사례 ${all.length - sc.length}건 더 보기</button></div>` : '');
  }

  function openScn(id) {
    const s = (S.insu.scenarios || []).find(x => x.id === id); if (!s) return;
    L.openModal(`<div class="mb-in">
      <div class="mk"><span>보험·생활분쟁</span><span style="color:var(--mute);font-weight:500">${esc(s.category)}</span></div>
      <h3 id="mTitle">${esc(s.issue)}</h3>
      ${s.years ? `<div class="mm"><span>${esc(s.years)}</span></div>` : ''}
      <div class="issue-block"><h4>${ic('shield')}보험사 부지급 논리</h4><p>${esc(s.denial)}</p></div>
      ${s.clause ? `<div class="issue-block"><h4>${ic('file')}관련 약관</h4><p>${esc(s.clause)}</p></div>` : ''}
      ${(s.docs || []).length ? `<div class="issue-block"><h4>${ic('scroll')}준비할 서류</h4>${s.docs.map(d => `<p>· ${esc(d)}</p>`).join('')}</div>` : ''}
      ${(s.cases || []).length ? `<div class="issue-block"><h4>${ic('gavel')}인용된 대법원 판례</h4><div class="law">${s.cases.map(c => `<a href="${esc(safeUrl(c.url))}" target="_blank" rel="noopener">대법원 <span class="num">${esc(c.no)}</span> · 국가법령정보센터에서 확인 ${ic('ext', 'sm')}</a>`).join('')}</div></div>` : ''}
      <div class="mact"><a class="btn pri" href="https://pyw31337.github.io/insu/" target="_blank" rel="noopener">렛츠인슈 청구 가이드 ${ic('ext', 'sm')}</a><a class="btn line" href="cases.html?topic=insurance">보험금 분쟁 판례 보기</a></div>
      <p class="mfoot">${tip('출처: 렛츠인슈 보험금 심사 매트릭스 · 판례 결론은 원문으로 확인하세요', 'tip-d', '분쟁 사례 출처')}</p></div>`, '#scn=' + s.id);
  }

  function drawKlia() {
    const k = S.klia;
    if (!k || !(k.rows || []).length) { $('#kliaTable').innerHTML = '<p class="empty">비교공시 자료를 불러오지 못했습니다.</p>'; return; }
    const rows = k.rows.filter(r => r.insurer !== '합계').slice().sort((a, b) => (b.no_pay_rate || 0) - (a.no_pay_rate || 0));
    const total = k.rows.find(r => r.insurer === '합계');
    $('#kliaAsOf').innerHTML = `${rows.length}개사 ${tip(`기준: ${k.as_of || ''} · ${k.basis || ''}`, 'tip-d', '비교공시 기준')}`;
    $('#kliaTable').innerHTML = `<table><thead><tr><th>보험사</th><th>부지급률</th><th>청구 후 해지율</th><th>신속지급 비율</th><th>평균 지급기간</th></tr></thead><tbody>
      ${rows.map(r => `<tr><td>${esc(r.insurer)}</td><td class="num">${r.no_pay_rate ?? '-'}%</td><td class="num">${r.cancel_after_claim ?? '-'}%</td><td class="num">${r.fast_pay_ratio ?? '-'}%</td><td class="num">${r.fast_pay_days ?? '-'}일</td></tr>`).join('')}
      ${total ? `<tr style="font-weight:700"><td>${esc(total.insurer)}</td><td class="num">${total.no_pay_rate}%</td><td class="num">${total.cancel_after_claim}%</td><td class="num">${total.fast_pay_ratio}%</td><td class="num">${total.fast_pay_days}일</td></tr>` : ''}
    </tbody></table>`;
    $('#kliaNote').innerHTML = `${esc(k.metric_note || '')} · <a href="${esc(safeUrl(k.source_url))}" target="_blank" rel="noopener">${esc(k.source || '')} 원문 ${ic('ext', 'sm')}</a>`;
  }

  function drawPrec() {
    const rows = (S.insu.precedents || []).slice(0, 20);
    $('#insuPrec').innerHTML = rows.map(p => `<a class="row" href="${esc(safeUrl(p.official_url))}" target="_blank" rel="noopener">
      <span class="ri">${ic('gavel')}</span><span class="rm"><span class="rt">${esc(p.case_name)}</span>
      <span class="rs"><span class="tp">${esc(p.court)}</span><span class="num">${esc(p.case_number)}</span><span class="num">${esc(dotDate(p.judgment_date))}</span></span></span>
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
      if (c) { S.cat = c.dataset.cat; S.all = false; drawCats(); drawScn(); return; }
      const s = e.target.closest('[data-scn]');
      if (s) { L.motionOpen(s, () => openScn(s.dataset.scn)); return; }
      if (e.target.closest('[data-more]')) { S.all = true; drawScn(); }
    });
    L.boot();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
