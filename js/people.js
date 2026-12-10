/* 렛츠로 — 인물·법조인맥 (뉴스 속 인물 + 보도에 나온 재판장) */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, dotDate, json, safeUrl } = L;

  const S = { linked: { people: { items: [] }, news: { items: [] } }, concepts: [], judges: [], q: '', shown: 40 };

  function conceptById(id) { return S.concepts.find(c => c.id === id); }
  function newsById(id) { return (S.linked.news.items || []).find(n => n.id === id); }

  function drawPeople() {
    const ppl = (S.linked.people.items || []).slice(0, 12);
    if (!ppl.length) { $('#peopleGrid').innerHTML = '<p class="empty">인물 자료를 불러오지 못했습니다.</p>'; return; }
    $('#peopleGrid').innerHTML = ppl.map(p => {
      const n = newsById((p.news || [])[0]);
      return `<button class="person" type="button" data-person="${esc(p.id)}">
        <span class="ph">${p.photo ? `<img src="${esc(safeUrl(p.photo))}" alt="${esc(p.name)}" loading="lazy" referrerpolicy="no-referrer" onerror="this.replaceWith(document.createTextNode('${esc(Array.from(p.name)[0])}'))">` : esc(Array.from(p.name)[0])}</span>
        <span><b>${esc(p.name)}</b><span class="role">${esc((p.role || '').split(',')[0])}</span>
          <span class="hl">${esc(n ? n.title : '')}</span>
          <span class="tags">${(p.concepts || []).slice(0, 3).map(conceptById).filter(Boolean).map(c => `<span class="tag-c">${esc(c.name)}</span>`).join('')}</span></span></button>`;
    }).join('');
  }

  function openPerson(id) {
    const p = (S.linked.people.items || []).find(x => x.id === id); if (!p) return;
    const ns = (p.news || []).map(newsById).filter(Boolean);
    const cs = (p.concepts || []).map(conceptById).filter(Boolean);
    L.openModal(`<div class="mb-in">
      <div style="display:flex;gap:18px;align-items:center;margin-right:40px">
        <span class="person" style="padding:0;border:0;display:block;width:auto"><span class="ph" style="width:88px;height:88px">${p.photo ? `<img src="${esc(safeUrl(p.photo))}" alt="" referrerpolicy="no-referrer">` : esc(Array.from(p.name)[0])}</span></span>
        <div><div class="mk">인물·법조인맥</div><h3 id="mTitle" style="margin:4px 0">${esc(p.name)}</h3><div class="mm"><span>${esc(p.role)}</span>${p.category ? `<span>${esc(p.category)}</span>` : ''}</div></div>
      </div>
      <div class="issue-block"><h4>${ic('news')}관련 기사 ${ns.length}건</h4><div class="rows" style="margin-top:10px">${ns.map(n => `<a class="row" href="${esc(safeUrl(n.url))}" target="_blank" rel="noopener"><span class="ri">${ic('news')}</span><span class="rm"><span class="rt">${esc(n.title)}</span><span class="rs"><span class="tp">${esc(n.press || '')}</span><span class="num">${esc(dotDate(n.date))}</span></span></span><span class="rx">${ic('ext', 'sm')}</span></a>`).join('')}</div></div>
      ${cs.length ? `<div class="issue-block"><h4>${ic('scale')}기사 속 법률 쟁점</h4>${cs.map(c => `<p><b style="color:var(--blue-d)">${esc(c.name)}</b> ${esc(c.plain)}</p>`).join('')}</div>` : ''}
      <div class="mact"><a class="btn pri" href="${esc(safeUrl(p.profile_url))}" target="_blank" rel="noopener">렛츠피플 프로필 ${ic('ext', 'sm')}</a></div>
      <p class="mfoot">${ic('info')}수사·재판 중인 사안은 판결 확정 전까지 무죄로 추정됩니다 ${tip('인물 정보 출처: 렛츠피플(위키데이터)', 'tip-d', '인물 정보 출처')}</p></div>`, '#person=' + p.id);
  }

  function drawJudges(append = false) {
    const q = S.q.toLowerCase();
    const rows = S.judges.filter(j => !q || `${j[0]} ${j[1]}`.toLowerCase().includes(q));
    const shown = rows.slice(0, S.shown);
    const html = shown.map(j => `<button class="row" type="button" data-judge="${esc(j[0])}|${esc(j[1])}">
      <span class="ri">${ic('gavel')}</span>
      <span class="rm"><span class="rt">${esc(j[0])} <span style="font-weight:500;color:var(--mute);font-size:13px">${esc(j[1])}</span></span>
        <span class="rs"><span class="tp">재판장</span><span>보도 ${fmtN(j[2])}건</span></span></span>
      <span class="rx">${ic('arrow', 'sm')}</span></button>`).join('');
    if (append) $('#judgeList').insertAdjacentHTML('beforeend', html);
    else $('#judgeList').innerHTML = html || '<p class="empty">맞는 법조인이 없습니다.</p>';
    $('#judgeMeta').innerHTML = `<span><b class="num" style="color:var(--ink)">${fmtN(rows.length)}</b>명 중 <b class="num" style="color:var(--ink)">${fmtN(Math.min(S.shown, rows.length))}</b>명 표시</span><span>${tip('이름·법원이 함께 일치하는 보도만 색인합니다', 'tip-d', '색인 기준')}</span>`;
    $('#judgePager').innerHTML = rows.length > S.shown ? `<button type="button" data-more>${fmtN(Math.min(40, rows.length - S.shown))}명 더 보기</button>` : '';
    $('#judgeCount').textContent = `법조인 ${fmtN(S.judges.length)}명 색인`;
  }

  function openJudge(key) {
    const [name, court] = key.split('|');
    const j = S.judges.find(x => x[0] === name && x[1] === court);
    if (!j) return;
    L.openModal(`<div class="mb-in">
      <div class="mk"><span>법조인맥</span><span style="color:var(--mute);font-weight:500">${esc(court)}</span></div>
      <h3 id="mTitle">${esc(name)}</h3>
      <div class="mm"><span>보도에 등장한 재판장</span><span class="num">기사 ${fmtN(j[2])}건</span></div>
      <div class="issue-block"><h4>${ic('news')}이 이름이 나온 보도</h4>
        <div class="rows" style="margin-top:10px">${(j[3] || []).map(u => `<a class="row" href="${esc(safeUrl(u))}" target="_blank" rel="noopener"><span class="ri">${ic('news')}</span><span class="rm"><span class="rt">${esc(u.replace(/^https?:\/\//, '').slice(0, 90))}</span><span class="rs"><span>보도 원문</span></span></span><span class="rx">${ic('ext', 'sm')}</span></a>`).join('')}</div>
      </div>
      <p class="mfoot">${ic('info')}보도에 실린 이름만으로 묶은 색인입니다. 승소율·평가·순위는 제공하지 않으며, 재판 결과는 판결문 원문으로 확인하세요.</p></div>`, '#judge=' + encodeURIComponent(key));
  }

  async function boot() {
    L.mountChrome('people');
    const [linked, concepts, judges] = await Promise.all([
      json('data/linked_feeds.json').catch(() => null),
      json('data/legal_concepts.json').catch(() => null),
      json('data/archive/judges.json').catch(() => []),
    ]);
    S.linked = linked || S.linked;
    S.concepts = concepts?.concepts || [];
    S.judges = judges || [];
    $('#pageCounts').innerHTML = `<span><b class="num">${fmtN((S.linked.people.items || []).length)}</b>명 뉴스 인물</span><span><b class="num">${fmtN(S.judges.length)}</b>명 재판장 색인</span><span>${tip('기준: 공개 보도·공식 프로필', 'tip-d', '인물 기준')}</span>`;
    drawPeople(); drawJudges();
    let t = 0;
    $('#judgeQ').addEventListener('input', e => { clearTimeout(t); t = setTimeout(() => { S.q = e.target.value; S.shown = 40; drawJudges(); }, 180); });
    document.addEventListener('click', e => {
      const p = e.target.closest('[data-person]');
      if (p) { openPerson(p.dataset.person); return; }
      const j = e.target.closest('[data-judge]');
      if (j) { openJudge(j.dataset.judge); return; }
      if (e.target.closest('[data-more]')) { S.shown += 40; drawJudges(true); }
    });
    L.boot();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
