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
        <span class="ph">${p.photo ? `<img src="${esc(safeUrl(p.photo))}" alt="${esc(p.name)}" loading="lazy" referrerpolicy="no-referrer" data-lds-blur onerror="this.replaceWith(document.createTextNode('${esc(Array.from(p.name)[0])}'))">` : esc(Array.from(p.name)[0])}</span>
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
        <span class="person" style="padding:0;border:0;display:block;width:auto"><span class="ph" style="width:88px;height:88px">${p.photo ? `<img src="${esc(safeUrl(p.photo))}" alt="" width="88" height="88" referrerpolicy="no-referrer" data-lds-blur>` : esc(Array.from(p.name)[0])}</span></span>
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

  const PRESS_BY_HOST = {
    'yna.co.kr': '연합뉴스', 'newsis.com': '뉴시스', 'news1.kr': '뉴스1', 'yonhapnewstv.co.kr': '연합뉴스TV',
    'n.naver.com': '네이버뉴스', 'v.daum.net': '다음뉴스', 'sbs.co.kr': 'SBS', 'kbs.co.kr': 'KBS',
    'imbc.com': 'MBC', 'jtbc.co.kr': 'JTBC', 'ytn.co.kr': 'YTN', 'mbn.co.kr': 'MBN', 'tvchosun.com': 'TV조선',
    'donga.com': '동아일보', 'chosun.com': '조선일보', 'joongang.co.kr': '중앙일보', 'hani.co.kr': '한겨레',
    'khan.co.kr': '경향신문', 'seoul.co.kr': '서울신문', 'hankookilbo.com': '한국일보', 'kmib.co.kr': '국민일보',
    'mk.co.kr': '매일경제', 'hankyung.com': '한국경제', 'mt.co.kr': '머니투데이', 'sedaily.com': '서울경제',
    'asiae.co.kr': '아시아경제', 'edaily.co.kr': '이데일리', 'fnnews.com': '파이낸셜뉴스', 'heraldcorp.com': '헤럴드경제',
    'lawtimes.co.kr': '법률신문', 'lawissue.co.kr': '로이슈', 'ohmynews.com': '오마이뉴스', 'pressian.com': '프레시안',
  };

  function judgeArticleHTML(a) {
    const [url, title, press, date] = Array.isArray(a) ? a : [(a && a.url) || a, a && a.title, a && a.press, a && a.date];
    let host = '';
    try { host = new URL(url).hostname.replace(/^(www|m|mobile|news|biz)\./, ''); } catch (e) { host = ''; }
    const pressName = press || PRESS_BY_HOST[host] || host || '언론사 미확인';
    const m = String(url).match(/(20\d{2})[/_-]?(0[1-9]|1[0-2])[/_-]?([0-3]\d)/);
    const shownDate = date || (m ? m[1] + '-' + m[2] + '-' + m[3] : '');
    return '<a class="row" href="' + esc(safeUrl(url)) + '" target="_blank" rel="noopener"><span class="ri">' + ic('news') + '</span><span class="rm"><span class="rt">' + esc(title || (pressName + ' 보도 원문 보기')) + '</span><span class="rs"><span class="tp">' + esc(pressName) + '</span>' + (shownDate ? '<span class="num">' + esc(dotDate(shownDate)) + '</span>' : '<span>날짜 미확인</span>') + '</span></span><span class="rx">' + ic('ext', 'sm') + '</span></a>';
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
        <div class="rows" style="margin-top:10px">${(j[3] || []).map(judgeArticleHTML).join('')}</div>
      </div>
      <p class="mfoot">${ic('info')}보도에 실린 이름만으로 묶은 색인입니다. 승소율·평가·순위는 제공하지 않으며, 재판 결과는 판결문 원문으로 확인하세요.</p></div>`, '#judge=' + encodeURIComponent(key));
  }

  async function boot() {
    L.mountChrome('people');
    L.bindPull($('#judgeList'));   // §32-7
    if ($('#peopleGrid') && !$('#peopleGrid').children.length) $('#peopleGrid').innerHTML = L.skel(3);
    if ($('#judgeList') && !$('#judgeList').children.length) $('#judgeList').innerHTML = L.skel(4);
    const [linked, concepts, judges] = await Promise.all([
      json('data/linked_feeds.json').catch(() => null),
      json('data/legal_concepts.json').catch(() => null),
      json('data/archive/judges.json').catch(() => []),
    ]);
    S.linked = linked || S.linked;
    S.concepts = concepts?.concepts || [];
    S.judges = judges || [];
    $('#pageCounts').innerHTML = `<span><b class="num" data-roll="${(S.linked.people.items || []).length}">0</b>명 뉴스 인물</span><span><b class="num" data-roll="${S.judges.length}">0</b>명 재판장 색인</span><span>${tip('기준: 공개 보도·공식 프로필', 'tip-d', '인물 기준')}</span>`;
    L.rollNumbers($('#pageCounts'));
    drawPeople(); drawJudges();
    let t = 0;
    $('#judgeQ').addEventListener('input', e => { clearTimeout(t); t = setTimeout(() => { S.q = e.target.value; S.shown = 40; drawJudges(); }, 180); });
    document.addEventListener('click', e => {
      const p = e.target.closest('[data-person]');
      if (p) { L.motionOpen(p, () => openPerson(p.dataset.person)); return; }
      const j = e.target.closest('[data-judge]');
      if (j) { L.motionOpen(j, () => openJudge(j.dataset.judge)); return; }
      if (e.target.closest('[data-more]')) { S.shown += 40; drawJudges(true); }
    });
    L.boot();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
