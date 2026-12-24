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
      return `<button class="pp" type="button" data-person="${esc(p.id)}">${face(p)}
        <b>${esc(p.name)}</b><span class="role">${esc(roleKo(p.role))}</span>
        <span class="hl">${esc(n ? n.title : '')}</span></button>`;
    }).join('');
  }
  /* 영어 직함이 섞여 있으면 한국어 직함을 먼저 쓴다 */
  const roleKo = r => { const a = String(r || '').split(/[,，]/).map(x => x.trim()).filter(Boolean); return a.find(x => /[가-힣]/.test(x)) || a[0] || ''; };
  const face = p => `<span class="pf">${p.photo ? `<img src="${esc(safeUrl(String(p.photo).replace('width=320', 'width=640')))}" alt="${esc(p.name)}" loading="lazy" referrerpolicy="no-referrer" data-alt="${esc(safeUrl(p.photo))}" onerror="if(this.dataset.alt){this.src=this.dataset.alt;this.dataset.alt=''}else this.replaceWith(document.createTextNode('${esc(Array.from(p.name)[0])}'))">` : esc(Array.from(p.name)[0])}</span>`;

  function openPerson(id) {
    const p = (S.linked.people.items || []).find(x => x.id === id); if (!p) return;
    const ns = (p.news || []).map(newsById).filter(Boolean);
    const cs = (p.concepts || []).map(conceptById).filter(Boolean);
    L.openModal(`<div class="mb-in">
      <div class="pm">${face(p)}<div><h3 id="mTitle">${esc(p.name)}</h3><p>${esc(roleKo(p.role))}</p></div></div>
      <div class="issue-block"><h4>관련 기사 ${ns.length}건</h4><div class="rows" style="margin-top:10px">${ns.map(n => `<a class="row" href="${esc(safeUrl(n.url))}" target="_blank" rel="noopener"><span class="rm"><span class="rt">${esc(n.title)}</span><span class="rs"><span class="ri">${ic('news')}</span><span class="tp">${esc(n.press || '')}</span><span class="num">${esc(dotDate(n.date))}</span></span></span><span class="rx">${ic('ext', 'sm')}</span></a>`).join('')}</div></div>
      ${cs.length ? `<div class="issue-block"><h4>기사에 나온 법률 용어</h4>${cs.map(c => `<p><b>${esc(c.name)}</b><br>${esc(c.plain)}</p>`).join('')}</div>` : ''}
      <div class="mact"><a class="btn pri" href="${esc(safeUrl(p.profile_url))}" target="_blank" rel="noopener">렛츠피플 프로필 ${ic('ext', 'sm')}</a></div>
      <p class="mfoot">${ic('info')}수사·재판 중인 사안은 판결 확정 전까지 무죄로 추정됩니다 ${tip('인물 정보 출처: 렛츠피플(위키데이터)', 'tip-d', '인물 정보 출처')}</p></div>`, '#person=' + p.id);
  }

  function drawJudges(append = false) {
    const q = S.q.toLowerCase();
    const rows = S.judges.filter(j => !q || `${j[0]} ${j[1]} ${court(j[1])}`.toLowerCase().includes(q));
    const shown = rows.slice(0, S.shown);
    const html = shown.slice(append ? S.drawn : 0).map(j => `<button type="button" data-judge="${esc(j[0])}|${esc(j[1])}"><b>${esc(j[0])}</b><span>${esc(court(j[1]))}</span><span class="num">보도 ${fmtN(j[2])}건</span></button>`).join('');
    S.drawn = shown.length;
    if (append) $('#judgeList').insertAdjacentHTML('beforeend', html);
    else $('#judgeList').innerHTML = html || '<p class="empty">맞는 재판장이 없습니다.</p>';
    $('#judgeMeta').innerHTML = `<span><b class="num">${fmtN(rows.length)}</b>명</span><span>${tip('같은 이름과 같은 법원이 함께 나온 기사만 한 사람으로 묶었습니다. 승소율이나 순위는 만들지 않습니다.', 'tip-d', '묶은 기준')}</span>`;
    $('#judgePager').innerHTML = rows.length > S.shown ? `<button type="button" data-more>${fmtN(Math.min(40, rows.length - S.shown))}명 더 보기</button>` : '';
    $('#judgeCount').textContent = `보도에 나온 재판장 ${fmtN(S.judges.length)}명`;
    drawCourts();
  }
  /* '서울중앙지법'과 '서울중앙지방법원'은 같은 법원이다 */
  const court = c => String(c || '').replace(/지방법원/g, '지법').replace(/고등법원/g, '고법').trim();
  function drawCourts() {
    const n = {};
    S.judges.forEach(j => { const c = court(j[1]).split(' ')[0]; if (c) n[c] = (n[c] || 0) + 1; });
    const top = Object.entries(n).sort((a, b) => b[1] - a[1]).slice(0, 12);
    $('#courtBars').innerHTML = `<h3 class="st-h">법원별 재판장</h3><ul class="bars tb">${top.map(([c, v]) => `<li><button type="button" data-court="${esc(c)}" aria-pressed="${S.q === c}"><span>${esc(c)}</span><i style="width:${100 * v / top[0][1]}%"></i><b>${fmtN(v)}</b></button></li>`).join('')}</ul>`;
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
    return '<a class="row" href="' + esc(safeUrl(url)) + '" target="_blank" rel="noopener"><span class="rm"><span class="rt">' + esc(title || (pressName + ' 보도 원문 보기')) + '</span><span class="rs"><span class="ri">' + ic('news') + '</span><span class="tp">' + esc(pressName) + '</span>' + (shownDate ? '<span class="num">' + esc(dotDate(shownDate)) + '</span>' : '<span>날짜 미확인</span>') + '</span></span><span class="rx">' + ic('ext', 'sm') + '</span></a>';
  }

  function openJudge(key) {
    const [name, court] = key.split('|');
    const j = S.judges.find(x => x[0] === name && x[1] === court);
    if (!j) return;
    L.openModal(`<div class="mb-in">
      <div class="mk"><span>재판장</span></div>
      <h3 id="mTitle">${esc(name)}</h3>
      <div class="mm"><span>${esc(court)}</span><span>보도 ${fmtN(j[2])}건</span></div>
      <div class="issue-block"><h4>이름이 나온 보도</h4>
        <div class="rows" style="margin-top:10px">${(j[3] || []).map(judgeArticleHTML).join('')}</div>
      </div>
      <p class="mfoot">${ic('info')}보도에 실린 이름과 법원만으로 묶었습니다. 이름이 같은 다른 사람일 수 있습니다.</p></div>`, '#judge=' + encodeURIComponent(key));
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
    // 같은 이름·같은 법원(표기만 다른 것 포함)은 한 사람으로 합치고, 겹친 기사는 한 번만 센다
    const by = new Map();
    (judges || []).forEach(j => {
      const k = `${j[0]}|${court(j[1])}`, was = by.get(k), url = a => (Array.isArray(a) ? a[0] : (a && a.url) || a);
      if (!was) { by.set(k, [j[0], court(j[1]), j[2], (j[3] || []).slice()]); return; }
      const seen = new Set(was[3].map(url)), more = (j[3] || []).filter(a => !seen.has(url(a)));
      was[3].push(...more); was[2] = Math.max(was[2] + j[2] - ((j[3] || []).length - more.length), was[3].length);
    });
    S.judges = [...by.values()];
    $('#pageCounts').innerHTML = `<span><b class="num" data-roll="${(S.linked.people.items || []).length}">0</b>명 뉴스 인물</span><span><b class="num" data-roll="${S.judges.length}">0</b>명 재판장 색인</span><span>${tip('기준: 공개 보도·공식 프로필', 'tip-d', '인물 기준')}</span>`;
    L.rollNumbers($('#pageCounts'));
    drawPeople(); drawJudges();
    let t = 0;
    $('#judgeQ').addEventListener('input', e => { clearTimeout(t); t = setTimeout(() => { S.q = e.target.value; S.shown = 40; drawJudges(); }, 180); });
    document.addEventListener('click', e => {
      const c = e.target.closest('[data-court]');
      if (c) { S.q = S.q === c.dataset.court ? '' : c.dataset.court; $('#judgeQ').value = S.q; S.shown = 40; drawJudges(); return; }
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
