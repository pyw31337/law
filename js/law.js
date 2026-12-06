/* 렛츠로 v4 앱 — 상황 탐색 · 오늘의 판례 · 뉴스 속 법 · 인물과 법 · 보험과 판례 · 계산기 */
(() => {
  'use strict';

  const S = {
    index: { items: [], by_category: {} },
    lawgo: {},
    bills: [],
    topics: [],
    topicNotice: '',
    concepts: [],
    linked: { news: { items: [] }, people: { items: [] }, insu: { scenarios: [], precedents: [] } },
    sentencing: { crimes: [] },
    rules: { rules: [] },
    traffic: { scenarios: [] },
    topic: null,
    lessonPicks: [],
    lessonDay: 0,
  };
  const TYPE = { prec: '판례', detc: '헌재 결정', expc: '법령해석', bill: '국회 의안', guide: '편집 요약' };
  const TYPE_IC = { prec: 'gavel', detc: 'landmark', expc: 'scroll', bill: 'bill', guide: 'book' };
  const BLUES = ['#1e3a8a', '#1d4ed8', '#2563eb', '#3b82f6', '#60a5fa', '#93c5fd', '#bfdbfe', '#dbeafe', '#eff6ff'];
  const LAW_ALIAS = {
    '전세사기피해자법': '전세사기피해자 지원 및 주거안정에 관한 특별법',
    '특정경제범죄법': '특정경제범죄 가중처벌 등에 관한 법률',
    '정보통신망법': '정보통신망 이용촉진 및 정보보호 등에 관한 법률',
    '통신사기피해환급법': '전기통신금융사기 피해 방지 및 피해자산 환급에 관한 특별법',
    '전기통신금융사기 피해 방지 및 피해금 환급에 관한 특별법': '전기통신금융사기 피해 방지 및 피해자산 환급에 관한 특별법',
    '금융소비자보호법': '금융소비자 보호에 관한 법률',
  };
  const CASE_CODE = {
    '다': '민사 상고심', '도': '형사 상고심', '두': '행정 상고심', '므': '가사 상고심', '후': '특허 상고심',
    '마': '민사 재항고', '모': '형사 재항고', '스': '가사 특별항고', '나': '민사 항소심', '노': '형사 항소심',
    '누': '행정 항소심', '르': '가사 항소심', '허': '특허 2심', '가합': '민사 1심 합의부', '가단': '민사 1심 단독',
    '가소': '민사 소액사건', '고합': '형사 1심 합의부', '고단': '형사 1심 단독', '구합': '행정 1심 합의부',
    '구단': '행정 1심 단독', '드합': '가사 1심 합의부', '드단': '가사 1심 단독', '헌바': '헌법소원(법률 심사)',
    '헌마': '헌법소원(권리구제)', '헌가': '위헌법률심판', '헌나': '탄핵심판', '헌라': '권한쟁의심판',
  };

  /* ---------------------------------------------------------------- utils */
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const safeUrl = u => (/^https?:\/\//i.test(u || '') ? u : '#');
  const ic = (name, cls = '') => `<svg class="ic ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fmtN = n => Number(n || 0).toLocaleString('ko-KR');
  async function getJSON(p) {
    try { const r = await fetch(p, { cache: 'no-cache' }); return r.ok ? r.json() : null; } catch { return null; }
  }
  function lawUrl(law, art) {
    const name = (LAW_ALIAS[law] || law).replace(/\s+/g, '');
    return `https://www.law.go.kr/법령/${encodeURIComponent(name)}${art ? '/' + encodeURIComponent(art) : ''}`;
  }
  function basisUrl(basis) {
    const m = /^(.*?)\s*(제\d+조(?:의\d+)?)$/.exec(basis || '');
    if (m) return lawUrl(m[1].trim(), m[2]);
    if (/법|규칙|시행령/.test(basis || '')) return `https://www.law.go.kr/LSW/lsSc.do?query=${encodeURIComponent((basis || '').replace(/\s*시행령$/, ''))}`;
    return '';
  }
  /* 교차검증 배지: cross_validation.json lookup 기반 (원문 대조 결과를 그대로 보여준다) */
  const lawKey = law => (LAW_ALIAS[law] || law).replace(/\s+/g, '');
  function vStatute(law, art) {
    const v = S.cv?.lookup?.statutes?.[`${lawKey(law)}|${art}`];
    if (!v) return '';
    if (v.s === 'ok') return `<span class="vb ok" title="법령 원문과 조문·제목 일치${v.e ? ` · 시행 ${esc(dotDate(v.e))}` : ''}"><i></i>원문 대조</span>`;
    if (v.s === 'n/a') return '';
    return `<span class="vb warn" title="법령 원문과 대조 중 불일치가 나와 확인 중입니다"><i></i>확인 중</span>`;
  }
  function vFact(tid, i) {
    const v = S.cv?.lookup?.facts?.[`${tid}|${i}`];
    if (v === 'ok') return `<span class="vb ok" title="이 숫자가 근거 조문 본문에 그대로 나오는지 대조했습니다"><i></i>조문 대조</span>`;
    if (v && v !== 'n/a') return `<span class="vb warn" title="근거 조문 본문에서 이 숫자를 찾지 못해 확인 중입니다"><i></i>확인 중</span>`;
    return '';
  }
  const precSearch = q => `https://www.law.go.kr/LSW/precSc.do?query=${encodeURIComponent(q)}`;
  function relTime(iso) {
    if (!iso) return '';
    const d = new Date(iso); if (isNaN(d)) return iso;
    const m = Math.round((Date.now() - d) / 60000);
    if (m < 60) return `${Math.max(1, m)}분 전`;
    if (m < 1440) return `${Math.round(m / 60)}시간 전`;
    return `${Math.round(m / 1440)}일 전`;
  }
  function dotDate(s) {
    if (!s) return '';
    const m = /(\d{4})[-.](\d{2})[-.](\d{2})/.exec(s);
    return m ? `${m[1]}.${m[2]}.${m[3]}` : s;
  }
  window.lawImgFail = el => {
    const ph = document.createElement('span');
    ph.className = 'ph-img';
    ph.innerHTML = ic(el.dataset.ic || 'scale');
    el.replaceWith(ph);
  };
  const img = (src, alt, icName = 'news', eager = false) => src
    ? `<img src="${esc(safeUrl(src))}" alt="${esc(alt || '')}" loading="${eager ? 'eager' : 'lazy'}" decoding="async" referrerpolicy="no-referrer" data-ic="${icName}" onerror="lawImgFail(this)">`
    : `<span class="ph-img">${ic(icName)}</span>`;
  const conceptById = id => S.concepts.find(c => c.id === id);
  const newsById = id => S.linked.news.items.find(n => n.id === id);
  const itemById = id => S.index.items.find(i => i.id === id);
  const personById = id => S.linked.people.items.find(p => p.id === id);
  const topicById = id => S.topics.find(t => t.id === id);

  function matchItems(kws, types = ['prec', 'detc', 'expc'], limit = 6) {
    const out = [];
    for (const it of S.index.items) {
      if (!types.includes(it.t)) continue;
      const hay = `${it.title} ${it.snip || ''}`;
      let n = 0; for (const k of kws) if (hay.includes(k)) n += it.title.includes(k) ? 3 : 1;
      if (n) out.push([n, it.date || '', it]);
    }
    out.sort((a, b) => b[0] - a[0] || (b[1] > a[1] ? 1 : -1));
    return out.slice(0, limit).map(x => x[2]);
  }
  function conceptHits(text) {
    return S.concepts.filter(c => {
      try { return new RegExp(c.match).test(text) && (!c.need || new RegExp(c.need).test(text)); } catch { return false; }
    });
  }
  function itemRow(it) {
    return `<button class="row" type="button" data-item="${esc(it.id)}">
      <span class="ri">${ic(TYPE_IC[it.t] || 'scroll')}</span>
      <span class="rm"><span class="rt">${esc(it.title)}</span>
        <span class="rs"><span class="tp">${esc(TYPE[it.t] || '')}</span><span>${esc(it.org || '')}</span><span class="num">${esc(it.no || '')}</span><span class="num">${esc(dotDate(it.date))}</span></span></span>
      <span class="rx">${ic('arrow', 'sm')}</span></button>`;
  }

  /* ---------------------------------------------------------------- load */
  async function load() {
    const [idx, lawgo, bills, topics, concepts, linked, sent, rules, traffic, content, cv] = await Promise.all([
      getJSON('data/search_index.json'), getJSON('data/korean_lawgo_live.json'), getJSON('data/korean_bills_live.json'),
      getJSON('data/topics.json'), getJSON('data/legal_concepts.json'), getJSON('data/linked_feeds.json'),
      getJSON('data/sentencing_guidelines.json'), getJSON('data/contract_clause_rules.json'), getJSON('data/traffic_accident_cases_db.json'),
      getJSON('data/content.json'), getJSON('data/cross_validation.json'),
    ]);
    S.content = content || {};
    S.cv = cv || { checks: [], lookup: {} };
    S.index = idx || S.index;
    S.lawgo = lawgo || {};
    S.bills = bills?.bills || [];
    S.topics = topics?.topics || [];
    S.topicNotice = topics?.notice || '';
    S.concepts = concepts?.concepts || [];
    S.linked = linked || S.linked;
    S.sentencing = sent || S.sentencing;
    S.rules = rules || S.rules;
    S.traffic = traffic || S.traffic;

    const steps = [renderHero, renderQuick, renderTiles, renderLesson, renderNews, renderBrief, renderPeople, renderInsu, renderStats, renderLedger, initTools, renderFooter];
    for (const f of steps) { try { f(); } catch (e) { console.error(f.name, e); } }
    selectTopic(S.topics[0]?.id, false);
    applyHash();
  }

  /* ---------------------------------------------------------------- header */
  function initHeader() {
    const hd = $('#hd');
    const hero = $('#top');
    const onScroll = () => hd.classList.toggle('solid', scrollY > hero.offsetHeight - 80);
    addEventListener('scroll', onScroll, { passive: true }); onScroll();
    $('#hdSearch').addEventListener('click', () => { $('#q').focus({ preventScroll: true }); $('#q').scrollIntoView({ block: 'center', behavior: reduced ? 'auto' : 'smooth' }); });
    const links = $$('.nav a');
    const io = new IntersectionObserver(es => {
      es.forEach(e => { if (e.isIntersecting) links.forEach(a => a.classList.toggle('on', a.getAttribute('href') === '#' + e.target.id)); });
    }, { rootMargin: '-45% 0px -50% 0px' });
    ['explore', 'lesson', 'news', 'people', 'insu', 'tools'].forEach(id => { const el = document.getElementById(id); if (el) io.observe(el); });
  }

  /* ---------------------------------------------------------------- hero */
  let heroI = 0, heroTimer = null, heroItems = [], heroPaused = reduced;
  const HERO_MS = 7000;
  function renderHero() {
    const news = S.linked.news.items || [];
    const seenEnt = new Set();
    heroItems = news.filter(n => n.image).filter(n => {
      const keys = [...(n.entities || []), n.title.replace(/[^가-힣A-Za-z0-9]/g, '').slice(0, 8)];
      if (keys.some(k => seenEnt.has(k))) return false;
      keys.forEach(k => seenEnt.add(k)); return true;
    }).slice(0, 5);
    if (heroItems.length < 3) heroItems = heroItems.concat(news.filter(n => !n.image).slice(0, 5 - heroItems.length));
    if (!heroItems.length) {
      $('#heroText').innerHTML = `<div class="k"><span class="tag"><i class="live"></i>렛츠로</span></div><h1>판례로 미리 보는 내 상황</h1><p class="sum">전세사기·보증금·상가임대차·계약사기처럼 상황을 고르면 법조문과 판례, 대응 순서를 한 번에 보여 드립니다.</p>`;
      $('#heroBgs').innerHTML = `<div class="bg on"><div class="ph">${ic('scale')}</div></div>`;
      $('.hero .meta').hidden = true;
      return;
    }
    $('#heroBgs').innerHTML = heroItems.map((n, i) => `<div class="bg${i ? '' : ' on'}">${n.image ? `<img src="${esc(safeUrl(n.image))}" alt="" ${i ? 'loading="lazy"' : 'fetchpriority="high"'} referrerpolicy="no-referrer" onerror="this.parentNode.innerHTML='<div class=&quot;ph&quot;><svg class=&quot;ic&quot;><use href=&quot;#i-scale&quot;/></svg></div>'">` : `<div class="ph">${ic('scale')}</div>`}</div>`).join('');
    $('#heroRail').innerHTML = heroItems.map((n, i) => `<button type="button" role="tab" aria-current="${i === 0}" data-i="${i}" style="--dur:${HERO_MS}ms">
      <div class="im">${img(n.image, '', 'news')}</div><div class="bar"><i></i></div>
      <span class="t">${esc(n.title)}</span><small>${esc(n.press || '')}</small></button>`).join('');
    $('#heroTotal').textContent = String(heroItems.length).padStart(2, '0');
    $('#heroRail').addEventListener('click', e => { const b = e.target.closest('button[data-i]'); if (b) showHero(+b.dataset.i, true); });
    $('#heroToggle').addEventListener('click', () => { heroPaused = !heroPaused; syncHeroToggle(); heroPaused ? clearTimeout(heroTimer) : schedHero(); });
    syncHeroToggle();
    showHero(0);
  }
  function syncHeroToggle() {
    $('#top').classList.toggle('paused', heroPaused);
    $('#heroToggle').innerHTML = ic(heroPaused ? 'play' : 'pause');
    $('#heroToggle').setAttribute('aria-label', heroPaused ? '자동 넘김 시작' : '자동 넘김 멈춤');
  }
  function schedHero() { clearTimeout(heroTimer); if (!heroPaused && heroItems.length > 1) heroTimer = setTimeout(() => showHero((heroI + 1) % heroItems.length), HERO_MS); }
  function showHero(i, user) {
    heroI = i;
    const n = heroItems[i];
    $$('#heroBgs .bg').forEach((b, k) => b.classList.toggle('on', k === i));
    $$('#heroRail button').forEach((b, k) => { b.setAttribute('aria-current', String(k === i)); const bar = b.querySelector('.bar i'); if (bar) { bar.style.animation = 'none'; void bar.offsetWidth; bar.style.animation = ''; } });
    $('#heroIdx').textContent = String(i + 1).padStart(2, '0');
    const cs = (n.concepts || []).map(conceptById).filter(Boolean);
    $('#heroText').innerHTML = `
      <div class="k"><span class="tag"><i class="live"></i>오늘의 법률 이슈</span><span>${esc(n.press || '')}</span><span>${esc(n.time ? relTime(n.time) : dotDate(n.date))}</span></div>
      <h1>${esc(n.title)}</h1>
      ${n.summary ? `<p class="sum">${esc(n.summary)}</p>` : ''}
      ${cs.length ? `<div class="issues"><em>법률 쟁점</em>${cs.map(c => `<button type="button" data-news="${esc(n.id)}" data-concept="${esc(c.id)}">${esc(c.name)}</button>`).join('')}</div>` : ''}
      <div class="cta"><button class="btn wht" type="button" data-news="${esc(n.id)}">법적 쟁점 읽기 ${ic('arrow', 'sm')}</button>${n.url ? `<a class="btn ghost" href="${esc(safeUrl(n.url))}" target="_blank" rel="noopener">기사 원문 ${ic('ext', 'sm')}</a>` : ''}</div>`;
    $('#heroCredit').innerHTML = `사진·기사 ${esc(n.press || '')} · 뉴스보드 수집 ${esc(relTime(S.linked.news.updated_at))}`;
    if (user) { heroPaused = false; syncHeroToggle(); }
    schedHero();
  }

  /* ---------------------------------------------------------------- search */
  function renderQuick() {
    $('#quick').insertAdjacentHTML('beforeend', S.topics.slice(0, 9).map(t => `<button type="button" data-topic="${esc(t.id)}">${esc(t.name)}</button>`).join(''));
    $('#searchForm').addEventListener('submit', e => { e.preventDefault(); runSearch($('#q').value); });
  }
  function runSearch(raw) {
    const q = (raw || '').trim();
    const box = $('#results');
    if (!q) { box.classList.remove('on'); box.innerHTML = ''; history.replaceState(null, '', location.pathname); return; }
    history.replaceState(null, '', '#q=' + encodeURIComponent(q));
    const words = q.split(/\s+/).filter(Boolean);
    const has = s => words.every(w => (s || '').includes(w));
    const topics = S.topics.filter(t => has(`${t.name} ${t.q} ${t.keywords.join(' ')}`) || t.keywords.some(k => q.includes(k)));
    const concepts = S.concepts.filter(c => has(`${c.name} ${c.plain}`) || q.includes(c.name));
    const items = S.index.items.filter(i => has(`${i.title} ${i.no || ''} ${i.snip || ''} ${i.cat || ''}`));
    const news = (S.linked.news.items || []).filter(n => has(`${n.title} ${n.summary}`));
    const total = topics.length + concepts.length + items.length + news.length;
    box.classList.add('on');
    if (!total) {
      box.innerHTML = `<div class="rh"><span>‘${esc(q)}’ 결과가 없습니다</span><button class="btn line sm" type="button" data-clear>지우기</button></div>
        <p class="empty">다른 단어로 찾거나 <a href="${esc(precSearch(q))}" target="_blank" rel="noopener" style="color:var(--blue-d);text-decoration:underline">국가법령정보센터 판례 검색</a>에서 이어서 찾아보세요.</p>`;
      return;
    }
    box.innerHTML = `<div class="rh"><span>‘${esc(q)}’ <b class="num">${fmtN(total)}</b>건</span><button class="btn line sm" type="button" data-clear>지우기</button></div>
      ${topics.length ? `<div class="rel-topics" style="margin:6px 0 14px">${topics.map(t => `<button type="button" data-topic="${esc(t.id)}">${ic(t.icon, 'sm')}${esc(t.name)} 상황 보기</button>`).join('')}</div>` : ''}
      ${concepts.length ? `<div class="tags" style="margin-bottom:12px">${concepts.slice(0, 8).map(c => `<button class="tag-c" type="button" data-concept-only="${esc(c.id)}">${esc(c.name)}</button>`).join('')}</div>` : ''}
      <div class="rgrid"><div class="rows">${items.slice(0, 8).map(itemRow).join('') || '<p class="empty">판례·의안 결과 없음</p>'}</div>
      <div class="rows">${news.slice(0, 6).map(n => `<button class="row" type="button" data-news="${esc(n.id)}"><span class="ri">${ic('news')}</span><span class="rm"><span class="rt">${esc(n.title)}</span><span class="rs"><span class="tp">뉴스</span><span>${esc(n.press)}</span><span>${esc(dotDate(n.date))}</span></span></span><span class="rx">${ic('arrow', 'sm')}</span></button>`).join('') || (items.length > 8 ? items.slice(8, 14).map(itemRow).join('') : '')}</div></div>`;
  }

  /* ---------------------------------------------------------------- topics */
  function topicCounts(t) {
    const c = { prec: 0, detc: 0, expc: 0, bill: 0 };
    for (const it of S.index.items) {
      if (!(it.t in c)) continue;
      const hay = `${it.title} ${it.snip || ''}`;
      if (t.keywords.some(k => hay.includes(k))) c[it.t]++;
    }
    c.news = (S.linked.news.items || []).filter(n => (n.topics || []).includes(t.id) || t.keywords.slice(0, 3).some(k => n.title.includes(k))).length;
    return c;
  }
  function renderTiles() {
    $('#tiles').innerHTML = S.topics.map(t => {
      const c = topicCounts(t); t._c = c;
      return `<button class="tile" type="button" data-topic="${esc(t.id)}" aria-pressed="false">
        <span class="ico">${ic(t.icon, 'lg')}</span><b>${esc(t.name)}</b><span class="q">${esc(t.q)}</span>
        <span class="cnt">판례·해석 <b class="num">${c.prec + c.detc + c.expc}</b> · 법안 <b class="num">${c.bill}</b></span></button>`;
    }).join('');
    $('#topicNotice').textContent = S.topicNotice;
    $('#exStamp').textContent = S.cv?.generated_at ? `법령 원문 대조 ${dotDate(S.cv.generated_at)}` : '';
  }
  function precCard(p) {
    return `<a class="pcard" href="${esc(safeUrl(p.url))}" target="_blank" rel="noopener">
      <span class="pm"><span class="num">${esc(p.case_no)}</span><span>${esc(p.court)} · ${esc(dotDate(p.date))}</span>${p.new ? '<span class="vb new"><i></i>새 판례</span>' : ''}</span>
      <b>${esc(p.case_name.replace(/\[.*$/, ''))}</b>
      <span class="pi"><em>쟁점</em>${esc(p.issue)}</span>
      ${p.match?.articles?.length ? `<span class="pa">${p.match.articles.map(a => `<span>${esc(a)}</span>`).join('')}</span>` : ''}
    </a>`;
  }
  function selectTopic(id, scroll = true) {
    const t = topicById(id); if (!t) return;
    S.topic = t;
    $$('#tiles .tile').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.topic === id)));
    const c = t._c || topicCounts(t);
    const tp = S.content.topic_precedents?.[t.id] || {};
    const shown = new Set((tp.items || []).map(p => p.case_no));
    const precs = matchItems(t.keywords, ['prec', 'detc', 'expc'], 8).filter(p => !shown.has((p.no || '').replace(/\s/g, ''))).slice(0, 4);
    const seenB = new Set();
    const bills = matchItems(t.keywords, ['bill'], 12).filter(b => !seenB.has(b.title) && seenB.add(b.title)).slice(0, 3);
    const news = (S.linked.news.items || []).filter(n => (n.topics || []).includes(t.id) || t.keywords.slice(0, 3).some(k => n.title.includes(k))).slice(0, 4);
    const maxC = Math.max(1, c.prec, c.detc, c.expc, c.bill, c.news);
    const bar = (l, v) => `<div class="mb"><span>${l}</span><span class="tr"><i style="width:${(v / maxC) * 100}%"></i></span><span class="v">${v}</span></div>`;
    $('#explorer').innerHTML = `
      <div>
        <div class="ex-head"><span class="ico">${ic(t.icon, 'xl')}</span><div><h3>${esc(t.name)}</h3><p class="q">${esc(t.q)}</p></div></div>
        <div class="facts">${t.facts.map((f, fi) => { const u = basisUrl(f.basis); return `<div class="fact"><div class="n">${esc(f.n)}</div><div class="l">${esc(f.label)} ${vFact(t.id, fi)}</div><div class="s">${esc(f.sub || '')}</div>${u ? `<a class="b" href="${esc(u)}" target="_blank" rel="noopener">${esc(f.basis)} ${ic('ext', 'sm')}</a>` : `<span class="b" style="color:var(--mute)">${esc(f.basis)}</span>`}</div>`; }).join('')}</div>
        <h4 class="h4">이렇게 대응하세요</h4>
        <div class="steps">${t.steps.map((s, i) => `<div class="step"><div class="dot"><b>${i + 1}</b></div><div><h5>${esc(s.t)}</h5><p>${esc(s.d)}</p></div></div>`).join('')}</div>
        <h4 class="h4">근거 조문 <small>국가법령정보센터 현행 조문으로 연결</small></h4>
        <div class="rows">${t.statutes.map(s => `<a class="row" href="${esc(lawUrl(s.law, s.art))}" target="_blank" rel="noopener"><span class="ri">${ic('scroll')}</span><span class="rm"><span class="rt">${esc(s.law)} ${esc(s.art)} ${vStatute(s.law, s.art)}</span><span class="rs">${esc(s.title)}</span></span><span class="rx">${ic('ext', 'sm')}</span></a>`).join('')}</div>
        ${tp.items?.length ? `<h4 class="h4">이 상황의 대법원 판례 <small>근거 조문이 겹치는 판례 ${fmtN(tp.count_matched)}건 중 ${tp.items.length}건</small></h4>
        <div class="pcards">${tp.items.slice(0, tp.items.length >= 6 ? 6 : tp.items.length >= 4 ? 4 : tp.items.length).map(precCard).join('')}</div>
        <p class="src-line">${ic('info')}${tp.items.some(p => p.court !== '대법원') ? '대법원 판례가 적어 근거 조문이 같은 하급심 판례로 보강했습니다 · ' : ''}판례의 참조조문이 위 근거 조문과 같은지, 사건명·판시사항에 이 상황의 핵심어가 있는지로 골랐습니다 · 법제처 판례 원문 ${fmtN(S.content.sources?.precedent_archive?.supreme_with_summary)}건</p>` : ''}
        <h4 class="h4">최근 수집된 판례·결정 <a href="${esc(precSearch(t.keywords[0]))}" target="_blank" rel="noopener">판례 더 찾기 ${ic('ext', 'sm')}</a></h4>
        <div class="rows">${precs.map(itemRow).join('') || `<p class="empty">최근 수집분에서 맞는 판례를 찾지 못했습니다. ‘판례 더 찾기’로 국가법령정보센터 전체를 검색하세요.</p>`}</div>
        ${bills.length ? `<h4 class="h4">국회에서 논의 중인 법안</h4><div class="rows">${bills.map(itemRow).join('')}</div>` : ''}
      </div>
      <aside class="side">
        <div><h4 class="h4">렛츠로에 모인 자료</h4><div class="mini-bars">${bar('판례', c.prec)}${bar('헌재 결정', c.detc)}${bar('법령해석', c.expc)}${bar('국회 의안', c.bill)}${bar('뉴스', c.news)}</div></div>
        <div><h4 class="h4">도움받을 곳</h4>${t.agencies.map(a => `<div class="agency"><div><b>${esc(a.name)}</b>${a.url ? `<a class="web" href="${esc(safeUrl(a.url))}" target="_blank" rel="noopener">${esc(a.url.replace(/^https?:\/\//, '').replace(/\/$/, ''))} ${ic('ext', 'sm')}</a>` : ''}</div>${a.tel ? `<a class="tel" href="tel:${esc(a.tel.replace(/-/g, ''))}">${ic('phone', 'sm')}${esc(a.tel)}</a>` : ''}</div>`).join('')}</div>
        ${news.length ? `<div><h4 class="h4">관련 뉴스</h4><div class="thumbs">${news.map(n => `<button class="thumb" type="button" data-news="${esc(n.id)}"><span class="im">${img(n.image, '', 'news')}</span><span><b>${esc(n.title)}</b><span>${esc(n.press)} · ${esc(dotDate(n.date))}</span></span></button>`).join('')}</div></div>` : ''}
        ${t.tool ? `<div><h4 class="h4">직접 따져 보기</h4><button class="btn pri" type="button" data-goto-tool="${esc(t.tool)}">${ic('calc', 'sm')}과실비율 계산기</button></div>` : ''}
        ${t.related.length ? `<div><h4 class="h4">함께 보는 상황</h4><div class="rel-topics">${t.related.map(topicById).filter(Boolean).map(r => `<button type="button" data-topic="${esc(r.id)}">${ic(r.icon, 'sm')}${esc(r.name)}</button>`).join('')}</div></div>` : ''}
      </aside>`;
    if (scroll) {
      history.replaceState(null, '', '#topic=' + id);
      $('#explorer').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
    }
  }

  /* ---------------------------------------------------------------- 오늘의 판례 */
  function dayOfYear(d) { return Math.floor((d - new Date(d.getFullYear(), 0, 0)) / 864e5); }
  function decodeCase(no) {
    const m = /^(\d{2,4})([가-힣]+)(\d+)$/.exec((no || '').replace(/\s/g, ''));
    if (!m) return null;
    return { year: m[1], code: m[2], serial: m[3], meaning: CASE_CODE[m[2]] || '사건 종류 부호' };
  }
  function renderLesson() {
    S.lessons = S.content.lessons || [];
    if (S.lessons.length) { S.lessonDay = 0; drawLesson2(); return; }
    const precs = (S.lawgo.precedents_recent || []).filter(p => p.holding && p.holding.length > 120);
    const sc = precs.filter(p => p.court === '대법원');
    S.lessonPicks = (sc.length >= 7 ? sc : precs).slice().sort((a, b) => (a.case_number > b.case_number ? 1 : -1));
    if (!S.lessonPicks.length) { $('#lessonBox').innerHTML = '<p class="empty">판례 데이터를 불러오지 못했습니다.</p>'; return; }
    S.lessonDay = 0;
    drawLesson();
  }
  function lessonPick(offset) {
    const today = new Date();
    const n = S.lessonPicks.length;
    return S.lessonPicks[(((dayOfYear(today) - offset) % n) + n) % n];
  }
  function drawLesson() {
    const p = lessonPick(S.lessonDay);
    const d = new Date(); d.setDate(d.getDate() - S.lessonDay);
    const label = d.toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', weekday: 'long' });
    const terms = conceptHits(`${p.case_name} ${p.holding}`).slice(0, 4);
    const dc = decodeCase(p.case_number);
    const item = itemById(p.id);
    const week = [];
    for (let k = 6; k >= 0; k--) { const dd = new Date(); dd.setDate(dd.getDate() - k); week.push({ k, dd, p: lessonPick(k) }); }
    $('#lessonBox').innerHTML = `
      <div class="card">
        <div class="court"><span class="ico">${ic('landmark', 'lg')}</span><div><b>${esc(p.court)} · ${esc(p.case_type || '')}</b><span class="num">${esc(label)} · 선고 ${esc(p.judgment_date)}</span></div></div>
        <h3>${esc(p.case_name)}</h3>
        <p class="holding">${esc(p.holding)}</p>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:18px">
          ${item ? `<button class="btn pri sm" type="button" data-item="${esc(item.id)}">판결 요지 전체 ${ic('arrow', 'sm')}</button>` : ''}
          <a class="btn line sm" href="${esc(safeUrl(p.official_url))}" target="_blank" rel="noopener">판결문 원문 ${ic('ext', 'sm')}</a>
        </div>
        ${terms.length ? `<div class="terms">${terms.map(c => `<div class="term"><b>${esc(c.name)}</b><p>${esc(c.plain)}${c.statutes?.[0] ? `<a href="${esc(lawUrl(c.statutes[0].law, c.statutes[0].art))}" target="_blank" rel="noopener">${esc(c.statutes[0].law)} ${esc(c.statutes[0].art)}</a>` : ''}</p></div>`).join('')}</div>` : ''}
      </div>
      <div>
        <h4 class="h4" style="margin-top:0">사건번호 읽는 법</h4>
        ${dc ? `<div class="decoder"><div class="no"><span>${esc(dc.year)}</span><span>${esc(dc.code)}</span><span>${esc(dc.serial)}</span></div>
          <div class="lg"><div><b>${esc(dc.year)}년</b>사건이 접수된 해</div><div><b>${esc(dc.meaning)}</b>‘${esc(dc.code)}’ 사건 종류 부호</div><div><b>${esc(dc.serial)}번</b>그해 접수 순번</div></div></div>` : ''}
        <div class="codes"><div><b>다</b>민사 상고심</div><div><b>도</b>형사 상고심</div><div><b>두</b>행정 상고심</div><div><b>므</b>가사 상고심</div><div><b>가합</b>민사 1심</div><div><b>고합</b>형사 1심</div><div><b>나</b>민사 항소심</div><div><b>헌바</b>헌법소원</div></div>
        <h4 class="h4">이번 주 판례 <small>날짜를 누르면 그날의 판례</small></h4>
        <div class="week">${week.map(w => `<button type="button" data-lesson="${w.k}" aria-current="${w.k === S.lessonDay}"><b>${w.dd.getDate()}</b>${['일', '월', '화', '수', '목', '금', '토'][w.dd.getDay()]}<span>${esc(w.p.case_name)}</span></button>`).join('')}</div>
        <p class="src-line">${ic('info')}법제처 국가법령정보센터 판례를 날짜별로 하나씩 고릅니다 · 최근 동기화 ${esc(dotDate(S.lawgo.updated_at))}</p>
      </div>`;
  }

  const ymd = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  function lessonFor(offset) {
    const d = new Date(); d.setDate(d.getDate() - offset);
    const key = ymd(d);
    const L = S.lessons;
    return L.find(l => l.date === key) || L[(((dayOfYear(d)) % L.length) + L.length) % L.length];
  }
  function drawLesson2() {
    const p = lessonFor(S.lessonDay);
    const d = new Date(); d.setDate(d.getDate() - S.lessonDay);
    const label = d.toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', weekday: 'long' });
    const terms = conceptHits(`${p.case_name} ${p.issues.join(' ')} ${p.holdings.join(' ')}`).slice(0, 3);
    const dc = decodeCase(p.case_no);
    const t = topicById(p.topic);
    const week = [];
    for (let k = 6; k >= 0; k--) { const dd = new Date(); dd.setDate(dd.getDate() - k); week.push({ k, dd, p: lessonFor(k) }); }
    $('#lessonBox').innerHTML = `
      <div class="card">
        <div class="court"><span class="ico">${ic('landmark', 'lg')}</span><div><b>${esc(p.court)} · ${esc(p.type || '')} · ${esc(p.case_no)}</b><span class="num">${esc(label)} · 선고 ${esc(dotDate(p.decided))}</span></div></div>
        <h3>${esc(p.case_name.replace(/\[.*$/, ''))}</h3>
        ${/\[(.+)\]$/.test(p.case_name) ? `<p class="lsub">${esc(/\[(.+)\]$/.exec(p.case_name)[1])}</p>` : ''}
        <ol class="qa">
          <li><span class="qk">쟁점</span><div>${p.issues.map(x => `<p>${esc(x)}</p>`).join('')}</div></li>
          <li><span class="qk a">판단</span><div>${p.holdings.slice(0, 2).map(x => `<p>${esc(x)}</p>`).join('')}</div></li>
        </ol>
        ${p.refs.length ? `<div class="lrefs"><span>참조조문</span>${p.refs.map(r => `<a href="${esc(lawUrl(r.law, r.art))}" target="_blank" rel="noopener">${esc(r.law)} ${esc(r.art)}</a>${vStatute(r.law, r.art)}`).join('')}</div>` : ''}
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:20px">
          <a class="btn pri sm" href="${esc(safeUrl(p.url))}" target="_blank" rel="noopener">판결문 원문 ${ic('ext', 'sm')}</a>
          ${t ? `<button class="btn line sm" type="button" data-topic="${esc(t.id)}">${ic(t.icon, 'sm')}${esc(t.name)} 상황 보기</button>` : ''}
        </div>
        ${terms.length ? `<div class="terms">${terms.map(c => `<div class="term"><b>${esc(c.name)}</b><p>${esc(c.plain)}${c.statutes?.[0] ? `<a href="${esc(lawUrl(c.statutes[0].law, c.statutes[0].art))}" target="_blank" rel="noopener">${esc(c.statutes[0].law)} ${esc(c.statutes[0].art)}</a>` : ''}</p></div>`).join('')}</div>` : ''}
      </div>
      <div>
        <h4 class="h4" style="margin-top:0">사건번호 읽는 법</h4>
        ${dc ? `<div class="decoder"><div class="no"><span>${esc(dc.year)}</span><span>${esc(dc.code)}</span><span>${esc(dc.serial)}</span></div>
          <div class="lg"><div><b>${esc(dc.year)}년</b>사건이 접수된 해</div><div><b>${esc(dc.meaning)}</b>‘${esc(dc.code)}’ 사건 종류 부호</div><div><b>${esc(dc.serial)}번</b>그해 접수 순번</div></div></div>` : ''}
        <div class="codes"><div><b>다</b>민사 상고심</div><div><b>도</b>형사 상고심</div><div><b>두</b>행정 상고심</div><div><b>므</b>가사 상고심</div><div><b>가합</b>민사 1심</div><div><b>고합</b>형사 1심</div><div><b>나</b>민사 항소심</div><div><b>헌바</b>헌법소원</div></div>
        <h4 class="h4">이번 주 판례 <small>날짜를 누르면 그날의 판례</small></h4>
        <div class="week">${week.map(w => `<button type="button" data-lesson="${w.k}" aria-current="${w.k === S.lessonDay}"><b>${w.dd.getDate()}</b>${['일', '월', '화', '수', '목', '금', '토'][w.dd.getDay()]}<span>${esc(w.p.topic_name)}</span></button>`).join('')}</div>
        ${p.ref_cases?.length ? `<h4 class="h4">함께 읽을 판례</h4><div class="rel-topics">${p.ref_cases.map(c => `<a href="${esc(precSearch(c))}" target="_blank" rel="noopener">${ic('gavel', 'sm')}${esc(c)}</a>`).join('')}</div>` : ''}
        <p class="src-line">${ic('info')}상황 탐색 12개 주제의 대법원 판례를 하루 한 건씩 배정합니다 · 법제처 판례 원문 판시사항·판결요지</p>
      </div>`;
  }

  /* ---------------------------------------------------------------- 이번 주 브리핑 */
  function svgStack(rows) {
    const w = 880, rowH = 36, label = 190, bw = w - label - 80;
    const cols = { prison: BLUES[1], suspended: BLUES[4], fine: BLUES[6], acquitted: '#cbd5e1' };
    return `<svg viewBox="0 0 ${w} ${rows.length * rowH + 4}" role="img" aria-label="${esc(rows.map(r => `${r.charge} 실형 ${r.prison} 집행유예 ${r.suspended} 벌금 ${r.fine} 무죄 ${r.acquitted}`).join(', '))}">
      ${rows.map((r, i) => { const y = i * rowH; const tot = Math.max(1, r.prison + r.suspended + r.fine + r.acquitted); let x = label; return `
        <text x="0" y="${y + rowH / 2 + 5}" font-size="14" fill="#334155">${esc(r.charge)}<tspan fill="#94a3b8" font-size="12"> ${r.corroborated}건</tspan></text>
        ${['prison', 'suspended', 'fine', 'acquitted'].map(k => { const ww = (r[k] / tot) * bw; const el = ww > 0 ? `<rect x="${x}" y="${y + 10}" width="${Math.max(0, ww - 1)}" height="${rowH - 20}" fill="${cols[k]}"/>` : ''; x += ww; return el; }).join('')}
        <text x="${label + bw + 10}" y="${y + rowH / 2 + 5}" font-size="13" font-weight="700" fill="#0f172a">${r.median_months ? `${r.median_months >= 12 ? Math.round(r.median_months / 12 * 10) / 10 + '년' : r.median_months + '개월'}` : '-'}</text>`; }).join('')}
    </svg>
    <div class="legend row">${[['실형', 'prison'], ['집행유예', 'suspended'], ['벌금', 'fine'], ['무죄', 'acquitted']].map(([l, k]) => `<div><i style="background:${cols[k]}"></i>${l}</div>`).join('')}<div class="lg-note">오른쪽 숫자 = 실형 선고의 중앙값</div></div>`;
  }
  function renderBrief() {
    const B = S.content.briefing, SN = S.content.sentencing_news;
    if (!B) { $('#brief').hidden = true; return; }
    const days = B.bills.by_day.map(([d, n]) => [`${+d.slice(8)}일`, n]);
    $('#briefRange').textContent = `${dotDate(B.range[0])} – ${dotDate(B.range[1])}`;
    $('#briefBox').innerHTML = `
      <div class="brief-top">
        <div><span class="k">새로 발의된 법안</span><b class="num">${fmtN(B.bills.count)}</b><span>건 · 7일</span></div>
        <div><span class="k">새 법령해석</span><b class="num">${fmtN(B.interpretations.length)}</b><span>건 · 최근 회신</span></div>
        <div><span class="k">헌재 결정</span><b class="num">${fmtN(B.constitutional.length)}</b><span>건 · 최근 선고</span></div>
        <div><span class="k">교차 확인된 보도 판결</span><b class="num">${fmtN(SN?.total_corroborated)}</b><span>건 · ${esc((SN?.months || []).map(m => +m.slice(5) + '월').join('·'))}</span></div>
      </div>
      <div class="charts">
        <div class="chart"><h4>하루별 발의 법안</h4><p class="cs">열린국회정보 · 최근 7일</p>${svgColumns(days, { h: 180 })}</div>
        <div class="chart"><h4>분야별 발의 법안</h4><p class="cs">렛츠로 8개 법률 분야 분류</p>${svgHBars(B.bills.by_domain.slice(0, 6), { w: 480, label: 130 })}</div>
      </div>
      <div class="charts">
        <div><h4 class="h4" style="margin-top:0">이번 주 발의 법안</h4><div class="rows">${B.bills.top.map(b => `<a class="row" href="${esc(safeUrl(b.url))}" target="_blank" rel="noopener"><span class="ri">${ic('landmark')}</span><span class="rm"><span class="rt">${esc(b.name)}</span><span class="rs"><span class="tp">${esc(b.domain || '')}</span><span>${esc(b.proposer || '')}</span><span class="num">${esc(dotDate(b.date))}</span></span></span><span class="rx">${ic('ext', 'sm')}</span></a>`).join('')}</div></div>
        <div><h4 class="h4" style="margin-top:0">최근 법령해석·헌재 결정</h4><div class="rows">${[...B.constitutional.slice(0, 2).map(x => ({ t: x.name, a: '헌재 ' + (x.case_no || ''), d: x.date, u: x.url, i: 'landmark' })), ...B.interpretations.slice(0, 3).map(x => ({ t: x.title, a: x.requester || '법령해석', d: x.date, u: x.url, i: 'scroll' }))].map(x => `<a class="row" href="${esc(safeUrl(x.u))}" target="_blank" rel="noopener"><span class="ri">${ic(x.i)}</span><span class="rm"><span class="rt">${esc(x.t)}</span><span class="rs"><span class="tp">${esc(x.a)}</span><span class="num">${esc(dotDate(x.d))}</span></span></span><span class="rx">${ic('ext', 'sm')}</span></a>`).join('')}</div></div>
      </div>
      ${SN?.rows?.length ? `<div class="chart stack" style="margin-top:48px"><h4>언론에 보도된 판결, 어떻게 끝났나</h4><p class="cs">${esc(SN.rule)} · 보도 ${fmtN(SN.total_reported)}건 중 ${fmtN(SN.total_corroborated)}건${SN.excluded_out_of_bounds ? ` · 외국 판결·오분류 ${fmtN(SN.excluded_out_of_bounds)}건 제외` : ''}</p>${svgStack(SN.rows.slice(0, 8))}</div>` : ''}
      <p class="src-line">${ic('info')}${S.content.sources?.precedent_archive?.new_this_week ? `이번 주 판례 원장에 새로 들어온 판례 ${fmtN(S.content.sources.precedent_archive.new_this_week)}건 · ` : ''}법안 열린국회정보 · 해석·결정 법제처 · 보도 판결 뉴스보드 수집 기사에서 형량을 읽은 값으로, 판결문과 다를 수 있습니다 · 생성 ${esc(relTime(S.content.generated_at))}</p>`;
  }

  /* ---------------------------------------------------------------- 교차검증 */
  const SVC_URL = { '렛츠로': '', '렛츠인슈': 'https://pyw31337.github.io/insu/', '렛츠피플': 'https://pyw31337.github.io/people/', '뉴스보드': 'https://pyw31337.github.io/news/' };
  function renderLedger() {
    const V = S.cv;
    if (!V?.checks?.length) { $('#verify').hidden = true; return; }
    const sm = V.summary || {};
    const svc = {};
    V.checks.forEach(c => c.services.forEach(s => { const o = svc[s] || (svc[s] = { p: 0, f: 0, u: 0 }); o.p += c.passed; o.f += c.flagged; o.u += c.unverified || 0; }));
    const pct = (a, b) => b ? Math.round((a / b) * 1000) / 10 : 0;
    $('#verifyStamp').textContent = `검증 ${relTime(V.generated_at)}`;
    $('#verifyBox').innerHTML = `
      <div class="v-top">
        <div><span class="k">대조한 기록</span><b class="num">${fmtN(sm.records)}</b><span>건 · ${fmtN(sm.checks)}개 검사</span></div>
        <div><span class="k">일치</span><b class="num">${fmtN(sm.passed)}</b><span>건</span></div>
        <div><span class="k">불일치</span><b class="num ${sm.flagged ? 'red' : ''}">${fmtN(sm.flagged)}</b><span>건</span></div>
        <div><span class="k">확인 불가</span><b class="num">${fmtN(sm.unverified)}</b><span>건 · 원천이 하나뿐이거나 근거 없음</span></div>
      </div>
      <div class="v-svc">${Object.entries(svc).map(([k, o]) => { const t = o.p + o.f + o.u; return `<div><b>${SVC_URL[k] ? `<a href="${SVC_URL[k]}" target="_blank" rel="noopener">${esc(k)} ${ic('ext', 'sm')}</a>` : esc(k)}</b>
        <div class="vbar" role="img" aria-label="${esc(k)} 일치 ${o.p} 불일치 ${o.f} 확인 불가 ${o.u}"><i class="p" style="width:${pct(o.p, t)}%"></i><i class="f" style="width:${pct(o.f, t)}%"></i><i class="u" style="width:${pct(o.u, t)}%"></i></div>
        <span class="num">일치 ${fmtN(o.p)} · 불일치 ${fmtN(o.f)} · 확인 불가 ${fmtN(o.u)}</span></div>`; }).join('')}</div>
      ${(V.history || []).length ? `<h4 class="h4">날짜별 검증 추이 <small>매일 같은 검사를 다시 돌린 결과</small></h4>
      <div class="v-hist"><table><thead><tr><th>날짜</th><th>대조 기록</th><th>일치</th><th>불일치</th><th>확인 불가</th><th>일치율</th></tr></thead><tbody>
      ${V.history.slice(-7).reverse().map(h => { const t = (h.passed || 0) + (h.flagged || 0) + (h.unverified || 0); return `<tr><td class="num">${esc(dotDate(h.date))}</td><td class="num">${fmtN(h.records)}</td><td class="num">${fmtN(h.passed)}</td><td class="num ${h.flagged ? 'red' : ''}">${fmtN(h.flagged)}</td><td class="num">${fmtN(h.unverified)}</td><td class="num"><span class="hbar"><i style="width:${t ? (h.passed / t) * 100 : 0}%"></i></span>${t ? Math.round((h.passed / t) * 1000) / 10 : 0}%</td></tr>`; }).join('')}
      </tbody></table></div>` : ''}
      <div class="v-list">${V.checks.map(c => { const bad = c.items.filter(i => i.status !== 'ok' && i.status !== 'n/a').slice(0, 4); return `<details class="vc">
        <summary><span class="st ${c.flagged ? 'f' : c.unverified ? 'u' : 'p'}"><i></i>${c.flagged ? '불일치' : c.unverified ? '확인 필요' : '일치'}</span><b>${esc(c.title)}</b><span class="svc">${c.services.map(esc).join(' · ')}</span><span class="num cnt">${fmtN(c.passed)}/${fmtN(c.total)}</span></summary>
        <p class="vm">${esc(c.method)}</p>
        ${bad.length ? `<ul class="vi">${bad.map(i => `<li><b>${esc(i.law ? `${i.law} ${i.art}` : i.case_no || i.label || i.scenario || i.title || i.charge || i.id || '')}</b> ${esc(i.note || i.value || i.status)}</li>`).join('')}</ul>` : ''}
      </details>`; }).join('')}</div>
      ${V.corrections?.length ? `<h4 class="h4">교차검증으로 바로잡은 내용</h4><div class="v-fix">${V.corrections.map(x => `<div><span class="num d">${esc(dotDate(x.date))}</span><div><b>${esc(x.where)} · ${esc(x.field)}</b><p><s>${esc(x.before)}</s> → <strong>${esc(x.after)}</strong></p><a href="${esc(safeUrl(x.url))}" target="_blank" rel="noopener">${esc(x.basis)} ${ic('ext', 'sm')}</a></div></div>`).join('')}</div>` : ''}
      <p class="src-line">${ic('info')}${Object.values(V.sources || {}).map(esc).join(' · ')} · 불일치는 자동으로 고치지 않고 원문 확인 후 수정합니다</p>`;
  }

  /* ---------------------------------------------------------------- 뉴스 속 법 */
  function newsTags(n, max = 3) {
    return (n.concepts || []).slice(0, max).map(conceptById).filter(Boolean).map(c => `<span class="tag-c">${esc(c.name)}</span>`).join('');
  }
  function renderNews() {
    const all = S.linked.news.items || [];
    if (!all.length) { $('#newsGrid').innerHTML = '<p class="empty">뉴스보드 데이터를 불러오지 못했습니다.</p>'; $('#newsStrip').hidden = true; return; }
    const withImg = all.filter(n => n.image);
    const feature = withImg[0] || all[0];
    const rest = all.filter(n => n !== feature);
    const list = rest.slice(0, 4);
    const strip = rest.slice(4).filter(n => n.image).slice(0, 4);
    $('#newsGrid').innerHTML = `
      <button class="feature" type="button" data-news="${esc(feature.id)}">
        <div class="im">${img(feature.image, feature.title, 'news')}</div>
        <div class="press">${esc(feature.press)} · ${esc(feature.time ? relTime(feature.time) : dotDate(feature.date))}</div>
        <h3>${esc(feature.title)}</h3><p>${esc(feature.summary)}</p><div class="tags">${newsTags(feature, 4)}</div>
      </button>
      <div class="nlist">${list.map(n => `<button class="nitem" type="button" data-news="${esc(n.id)}"><span class="im">${img(n.image, '', 'news')}</span><span><b>${esc(n.title)}</b><div class="press">${esc(n.press)} · ${esc(dotDate(n.date))}</div><div class="tags">${newsTags(n)}</div></span></button>`).join('')}</div>`;
    $('#newsStrip').innerHTML = strip.map(n => `<button class="ncard" type="button" data-news="${esc(n.id)}"><div class="im">${img(n.image, '', 'news')}</div><b>${esc(n.title)}</b><div class="press">${esc(n.press)} · ${esc(dotDate(n.date))}</div><div class="tags">${newsTags(n, 2)}</div></button>`).join('');
    if (!strip.length) $('#newsStrip').hidden = true;
    $('#newsNotice').innerHTML = `뉴스보드가 모은 기사 ${fmtN(S.linked.news.pool_size)}건 중 법률 쟁점이 있는 ${fmtN(all.length)}건 · 쟁점 용어는 기사 문장에서 자동으로 찾아 조문과 연결했습니다 · 갱신 ${esc(relTime(S.linked.generated_at))}`;
  }
  function openNews(id, focusConcept) {
    const n = newsById(id); if (!n) return;
    const cs = (n.concepts || []).map(conceptById).filter(Boolean);
    if (focusConcept) cs.sort((a, b) => (a.id === focusConcept ? -1 : b.id === focusConcept ? 1 : 0));
    const rel = (n.related || []).map(itemById).filter(Boolean);
    const ppl = (n.people || []).map(personById).filter(Boolean);
    openModal(`
      ${n.image ? `<div class="mimg">${img(n.image, n.title, 'news', true)}</div>` : ''}
      <div class="mb-in">
        <div class="mk"><span>뉴스 속 법</span><span style="color:var(--mute);font-weight:500">${esc(n.press)} · ${esc(dotDate(n.date))}</span></div>
        <h3 id="mTitle">${esc(n.title)}</h3>
        ${n.summary ? `<p class="mbody" style="margin-top:6px">${esc(n.summary)}</p>` : ''}
        ${cs.map(c => `<div class="issue-block"><h4>${ic('scale')}${esc(c.name)}</h4><p>${esc(c.plain)}</p><div class="law">${(c.statutes || []).map(s => `<a href="${esc(lawUrl(s.law, s.art))}" target="_blank" rel="noopener">${esc(s.law)} ${esc(s.art)} (${esc(s.title)}) ${ic('ext', 'sm')}</a>`).join('')}${c.topic && topicById(c.topic) ? `<a href="#topic=${esc(c.topic)}" data-close>${esc(topicById(c.topic).name)} 상황 보기 ${ic('arrow', 'sm')}</a>` : ''}</div></div>`).join('')}
        ${ppl.length ? `<div class="issue-block"><h4>${ic('users')}기사 속 인물</h4><div class="rel-topics" style="margin-top:10px">${ppl.map(p => `<a class="btn line sm" href="${esc(p.profile_url)}" target="_blank" rel="noopener">${esc(p.name)} · 렛츠피플 ${ic('ext', 'sm')}</a>`).join('')}</div></div>` : ''}
        ${rel.length ? `<div class="issue-block"><h4>${ic('gavel')}함께 볼 판례·결정</h4><div class="rows" style="margin-top:10px">${rel.map(itemRow).join('')}</div></div>` : ''}
        <div class="mact">${n.url ? `<a class="btn pri" href="${esc(safeUrl(n.url))}" target="_blank" rel="noopener">기사 원문 ${ic('ext', 'sm')}</a>` : ''}<a class="btn line" href="https://pyw31337.github.io/news/" target="_blank" rel="noopener">뉴스보드</a><button class="btn line" type="button" data-copy="#news=${esc(n.id)}">${ic('link', 'sm')}링크 복사</button></div>
        <p class="mfoot">${ic('info')}쟁점 해설은 조문 기준 일반 설명이며 이 사건의 결론이 아닙니다 · 기사 출처 ${esc(n.press)} · 뉴스보드</p>
      </div>`, '#news=' + n.id);
  }

  /* ---------------------------------------------------------------- 인물과 법 */
  function renderPeople() {
    const ppl = (S.linked.people.items || []).slice(0, 8);
    if (!ppl.length) { $('#people').hidden = true; return; }
    $('#peopleGrid').innerHTML = ppl.map(p => {
      const n = newsById(p.news[0]);
      return `<button class="person" type="button" data-person="${esc(p.id)}">
        <span class="ph">${p.photo ? `<img src="${esc(safeUrl(p.photo))}" alt="${esc(p.name)}" loading="lazy" referrerpolicy="no-referrer" onerror="this.replaceWith(document.createTextNode('${esc(Array.from(p.name)[0])}'))">` : esc(Array.from(p.name)[0])}</span>
        <span><b>${esc(p.name)}</b><span class="role">${esc((p.role || '').split(',')[0])}</span>
          <span class="hl">${esc(n ? n.title : '')}</span>
          <span class="tags">${(p.concepts || []).slice(0, 3).map(conceptById).filter(Boolean).map(c => `<span class="tag-c">${esc(c.name)}</span>`).join('')}</span></span></button>`;
    }).join('');
  }
  function openPerson(id) {
    const p = personById(id); if (!p) return;
    const ns = p.news.map(newsById).filter(Boolean);
    const cs = (p.concepts || []).map(conceptById).filter(Boolean);
    openModal(`<div class="mb-in">
      <div style="display:flex;gap:18px;align-items:center;margin-right:40px">
        <span class="person" style="padding:0;border:0;display:block;width:auto"><span class="ph" style="width:88px;height:88px">${p.photo ? `<img src="${esc(safeUrl(p.photo))}" alt="" referrerpolicy="no-referrer">` : esc(Array.from(p.name)[0])}</span></span>
        <div><div class="mk">인물과 법</div><h3 id="mTitle" style="margin:4px 0">${esc(p.name)}</h3><div class="mm"><span>${esc(p.role)}</span>${p.category ? `<span>${esc(p.category)}</span>` : ''}</div></div>
      </div>
      <div class="issue-block"><h4>${ic('news')}관련 기사 ${ns.length}건</h4><div class="rows" style="margin-top:10px">${ns.map(n => `<button class="row" type="button" data-news="${esc(n.id)}"><span class="ri">${ic('news')}</span><span class="rm"><span class="rt">${esc(n.title)}</span><span class="rs"><span>${esc(n.press)}</span><span>${esc(dotDate(n.date))}</span></span></span><span class="rx">${ic('arrow', 'sm')}</span></button>`).join('')}</div></div>
      ${cs.length ? `<div class="issue-block"><h4>${ic('scale')}기사 속 법률 쟁점</h4>${cs.map(c => `<p><b style="color:var(--blue-d)">${esc(c.name)}</b> ${esc(c.plain)}</p>`).join('')}</div>` : ''}
      <div class="mact"><a class="btn pri" href="${esc(p.profile_url)}" target="_blank" rel="noopener">렛츠피플 프로필 ${ic('ext', 'sm')}</a></div>
      <p class="mfoot">${ic('info')}수사·재판 중인 사안은 판결 확정 전까지 무죄로 추정됩니다 · 인물 정보 렛츠피플(위키데이터)</p></div>`, '#person=' + p.id);
  }

  /* ---------------------------------------------------------------- 보험과 판례 */
  let insuCat = '전체', insuAll = false;
  const insuGroup = c => (c || '기타').split('·')[0].replace(/진단비$/, ' 진단비').trim();
  function renderInsu() {
    const I = S.linked.insu || {};
    const sc = I.scenarios || [];
    if (!sc.length) { $('#insu').hidden = true; return; }
    const groups = {}; sc.forEach(s => { const g = insuGroup(s.category); groups[g] = (groups[g] || 0) + 1; });
    const gs = Object.entries(groups).sort((a, b) => b[1] - a[1]);
    const max = gs[0][1];
    const cited = sc.filter(s => s.cases.length).length;
    $('#insuBox').innerHTML = `
      <div>
        <div class="insu-lead"><div class="lead-n num">${sc.length}<small>건</small></div><p class="lead-l">렛츠인슈가 정리한 보험금 분쟁 사례 · 그중 <b>${cited}건</b>이 대법원 판례를 근거로 다툽니다</p></div>
        <div class="cat-bars">${gs.map(([g, v]) => `<div class="mb"><span>${esc(g)}</span><span class="tr"><i style="width:${(v / max) * 100}%"></i></span><span class="v">${v}</span></div>`).join('')}</div>
        <h4 class="h4">렛츠인슈와 연결된 보험 관련 판례 <small>${(I.precedents || []).length}건</small></h4>
        <div class="rows">${(I.precedents || []).filter(p => /보험|손해배상|자동차/.test(p.case_name)).slice(0, 5).map(p => `<a class="row" href="${esc(safeUrl(p.official_url))}" target="_blank" rel="noopener"><span class="ri">${ic('gavel')}</span><span class="rm"><span class="rt">${esc(p.case_name)}</span><span class="rs"><span class="tp">${esc(p.court)}</span><span class="num">${esc(p.case_number)}</span><span class="num">${esc(p.judgment_date)}</span></span></span><span class="rx">${ic('ext', 'sm')}</span></a>`).join('')}</div>
      </div>
      <div>
        <div class="seg" role="tablist">${['전체', ...gs.map(g => g[0])].map(g => `<button role="tab" type="button" data-insu-cat="${esc(g)}" aria-selected="${g === insuCat}">${esc(g)}</button>`).join('')}</div>
        <div id="insuList"></div>
        <p class="src-line">${ic('info')}${esc(I.notice || '')}</p>
      </div>`;
    drawInsuList();
  }
  function drawInsuList() {
    const all = (S.linked.insu.scenarios || []).filter(s => insuCat === '전체' || insuGroup(s.category) === insuCat);
    const sc = insuAll ? all : all.slice(0, 7);
    $('#insuList').innerHTML = sc.map(s => `<div class="scn"><button type="button" data-scn="${esc(s.id)}" style="text-align:left"><span class="c">${esc(s.category)}</span><b>${esc(s.issue)}</b><p>${esc(s.denial)}</p></button>
      <div class="cases">${s.cases.length ? s.cases.map(c => `<a class="case-no" href="${esc(c.url)}" target="_blank" rel="noopener">${ic('gavel', 'sm')}대법원 ${esc(c.no)}${vCase(c.no, true)}</a>`).join('') : `<span class="case-no none">인용 판례 없음</span>`}</div></div>`).join('') +
      (all.length > sc.length ? `<button class="btn line sm" type="button" data-insu-more style="margin-top:16px">사례 ${all.length - sc.length}건 더 보기</button>` : '');
  }
  function vCase(no, short) {
    const v = S.cv?.lookup?.insu_cases?.[String(no).replace(/\s/g, '')];
    if (!v) return '';
    if (v.s === 'ok') return short ? `<span class="vb ok" title="판례 원장에서 확인 · ${esc(v.name)}"><i></i></span>` : `<span class="vnote ok"><i></i>판례 원장 대조 일치 · ${esc(v.name)} ${esc(dotDate(v.date))}</span>`;
    if (v.s === 'not_in_archive') return short ? `<span class="vb warn" title="렛츠로 판례 원장(2017~)에서 이 사건번호를 찾지 못했습니다"><i></i></span>` : `<span class="vnote warn"><i></i>렛츠로 판례 원장(2017~)에서 이 사건번호를 찾지 못했습니다. 비공개 판결이거나 표기가 다를 수 있어 원문에서 확인하세요.</span>`;
    return short ? '' : `<span class="vnote"><i></i>판례 원장 수록 기간(2017~) 이전 판결</span>`;
  }
  function openScenario(id) {
    const s = (S.linked.insu.scenarios || []).find(x => x.id === id); if (!s) return;
    openModal(`<div class="mb-in">
      <div class="mk"><span>보험과 판례</span><span style="color:var(--mute);font-weight:500">${esc(s.category)}</span></div>
      <h3 id="mTitle">${esc(s.issue)}</h3><div class="mm"><span>${esc(s.years || '')}</span></div>
      <div class="issue-block"><h4>${ic('shield')}보험사 부지급 논리</h4><p>${esc(s.denial)}</p></div>
      ${s.clause ? `<div class="issue-block"><h4>${ic('file')}관련 약관</h4><p>${esc(s.clause)}</p></div>` : ''}
      ${s.docs?.length ? `<div class="issue-block"><h4>${ic('scroll')}준비할 서류</h4>${s.docs.map(d => `<p>· ${esc(d)}</p>`).join('')}</div>` : ''}
      ${s.cases.length ? `<div class="issue-block"><h4>${ic('gavel')}인용된 대법원 판례</h4><div class="law">${s.cases.map(c => `<a href="${esc(c.url)}" target="_blank" rel="noopener">대법원 ${esc(c.no)} 국가법령정보센터에서 확인 ${ic('ext', 'sm')}</a>${vCase(c.no)}`).join('')}</div></div>` : ''}
      <div class="issue-block"><h4>${ic('scale')}함께 알아 둘 조문</h4><div class="law"><a href="${esc(lawUrl('상법', '제662조'))}" target="_blank" rel="noopener">상법 제662조 (보험금청구권 소멸시효 3년) ${ic('ext', 'sm')}</a><a href="${esc(lawUrl('약관의 규제에 관한 법률', '제5조'))}" target="_blank" rel="noopener">약관법 제5조 (작성자 불리 해석) ${ic('ext', 'sm')}</a></div></div>
      <div class="mact"><a class="btn pri" href="https://pyw31337.github.io/insu/" target="_blank" rel="noopener">렛츠인슈에서 청구 가이드 보기 ${ic('ext', 'sm')}</a><a class="btn line" href="#topic=insurance" data-close>보험금 분쟁 상황 보기</a></div>
      <p class="mfoot">${ic('info')}렛츠인슈 보험금 심사 매트릭스 · 판례 결론은 원문으로 확인하세요</p></div>`, '#scn=' + s.id);
  }

  /* ---------------------------------------------------------------- 숫자로 보는 법 */
  function svgHBars(rows, { w = 640, rowH = 34, label = 120 } = {}) {
    const max = Math.max(1, ...rows.map(r => r[1]));
    const h = rows.length * rowH;
    const bw = w - label - 56;
    return `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(rows.map(r => `${r[0]} ${r[1]}`).join(', '))}">
      ${rows.map((r, i) => { const y = i * rowH; const ww = Math.max(2, (r[1] / max) * bw); return `
        <text x="0" y="${y + rowH / 2 + 5}" font-size="14" fill="#334155">${esc(r[0])}</text>
        <rect x="${label}" y="${y + 8}" width="${bw}" height="${rowH - 16}" fill="${BLUES[8]}" rx="2"/>
        <rect x="${label}" y="${y + 8}" width="${ww}" height="${rowH - 16}" fill="${i === 0 ? BLUES[1] : BLUES[3]}" rx="2"/>
        <text x="${label + ww + 8}" y="${y + rowH / 2 + 5}" font-size="13" font-weight="700" fill="#0f172a">${fmtN(r[1])}</text>`; }).join('')}
    </svg>`;
  }
  function svgColumns(rows, { w = 640, h = 220 } = {}) {
    const max = Math.max(1, ...rows.map(r => r[1]));
    const pad = 28, bw = (w - pad) / rows.length;
    return `<svg viewBox="0 0 ${w} ${h + 30}" role="img" aria-label="${esc(rows.map(r => `${r[0]} ${r[1]}건`).join(', '))}">
      ${[0, .5, 1].map(f => `<line x1="${pad}" x2="${w}" y1="${h - f * (h - 20)}" y2="${h - f * (h - 20)}" stroke="#e8edf3"/><text x="0" y="${h - f * (h - 20) + 4}" font-size="11" fill="#94a3b8">${Math.round(max * f)}</text>`).join('')}
      ${rows.map((r, i) => { const bh = (r[1] / max) * (h - 20); const x = pad + i * bw + bw * .2; const last = i === rows.length - 1; return `
        <rect x="${x}" y="${h - bh}" width="${bw * .6}" height="${bh}" fill="${last ? BLUES[1] : BLUES[4]}" rx="2"/>
        ${r[1] ? `<text x="${x + bw * .3}" y="${h - bh - 6}" font-size="12" text-anchor="middle" font-weight="700" fill="#0f172a">${r[1]}</text>` : ''}
        <text x="${x + bw * .3}" y="${h + 20}" font-size="12" text-anchor="middle" fill="#64748b">${esc(r[0])}</text>`; }).join('')}
    </svg>`;
  }
  function svgDonut(rows) {
    const total = rows.reduce((a, r) => a + r[1], 0) || 1;
    const R = 70, C = 2 * Math.PI * R; let acc = 0;
    const cols = [BLUES[2], BLUES[5], BLUES[7]];
    const arcs = rows.map((r, i) => { const len = (r[1] / total) * C; const s = `<circle cx="90" cy="90" r="${R}" fill="none" stroke="${cols[i % 3]}" stroke-width="26" stroke-dasharray="${len} ${C - len}" stroke-dashoffset="${-acc}" transform="rotate(-90 90 90)"/>`; acc += len; return s; }).join('');
    return `<svg viewBox="0 0 180 180" width="180" height="180" role="img" aria-label="${esc(rows.map(r => `${r[0]} ${r[1]}건`).join(', '))}">${arcs}
      <text x="90" y="86" text-anchor="middle" font-size="30" font-weight="700" fill="#0f172a">${fmtN(total)}</text><text x="90" y="108" text-anchor="middle" font-size="12" fill="#64748b">건</text></svg>
      <div class="legend">${rows.map((r, i) => `<div><i style="background:${cols[i % 3]}"></i>${esc(r[0])}<b>${fmtN(r[1])}</b></div>`).join('')}</div>`;
  }
  function renderStats() {
    const t = S.lawgo.archive_totals || {};
    $('#statsTop').innerHTML = [
      ['scale', '법제처 누적 자료', t.total, '판례·헌재·해석·행정심판'],
      ['gavel', '판례', t.court_precedent, '법원 판결'],
      ['landmark', '헌재 결정', t.constitutional, '헌법재판소'],
      ['scroll', '법령해석·행정심판', (t.interpretation || 0) + (t.administrative_appeal || 0), `해석 ${fmtN(t.interpretation)} · 행정심판 ${fmtN(t.administrative_appeal)}`],
    ].map(([i, l, n, s]) => `<div class="stat"><div class="l">${ic(i, 'sm')}${l}</div><div class="n">${fmtN(n)}<small>건</small></div><div class="s">${esc(s)}</div></div>`).join('');
    $('#statStamp').textContent = `동기화 ${dotDate(S.lawgo.archive_updated_at || S.lawgo.updated_at)}`;
    const cats = Object.entries(S.index.counts?.by_category || S.index.by_category || {}).sort((a, b) => b[1] - a[1]);
    $('#chartCat').innerHTML = cats.length ? svgHBars(cats) : '<p class="empty">데이터 없음</p>';
    const stages = {}; S.bills.forEach(b => { const k = b.proc_result || '기타'; stages[k] = (stages[k] || 0) + 1; });
    const st = Object.entries(stages).sort((a, b) => b[1] - a[1]);
    $('#chartBill').innerHTML = st.length ? svgDonut(st) : '<p class="empty">데이터 없음</p>';
    const months = {};
    (S.lawgo.precedents_recent || []).forEach(p => { const m = /(\d{4})\.(\d{2})/.exec(p.judgment_date || ''); if (m) months[`${m[1]}.${m[2]}`] = (months[`${m[1]}.${m[2]}`] || 0) + 1; });
    const ms = Object.entries(months).sort((a, b) => (a[0] > b[0] ? 1 : -1)).slice(-8).map(([k, v]) => [k.slice(2).replace('.', '/'), v]);
    $('#chartMonth').innerHTML = ms.length ? svgColumns(ms) : '<p class="empty">데이터 없음</p>';
    const req = {}; (S.lawgo.interpretations_recent || []).forEach(e => { const k = e.requester || '기타'; req[k] = (req[k] || 0) + 1; });
    const rq = Object.entries(req).sort((a, b) => b[1] - a[1]).slice(0, 6);
    $('#chartExpc').innerHTML = rq.length ? svgHBars(rq, { w: 480, label: 140 }) : '<p class="empty">데이터 없음</p>';
  }
  function renderFooter() {
    $('#ftStamp').textContent = `데이터 갱신 ${relTime(S.linked.generated_at) || dotDate(S.lawgo.updated_at)}`;
  }

  /* ---------------------------------------------------------------- item modal */
  function openItem(id) {
    const it = itemById(id); if (!it) return;
    let body = it.snip || '';
    let url = it.url;
    if (it.t === 'prec') { const p = (S.lawgo.precedents_recent || []).find(x => x.id === it.id); if (p) { body = p.holding || body; url = p.official_url || url; } }
    if (it.t === 'expc') { const e = (S.lawgo.interpretations_recent || []).find(x => x.id === it.id); if (e) body = `${e.summary || ''}`; }
    const terms = conceptHits(`${it.title} ${body}`).slice(0, 3);
    openModal(`<div class="mb-in">
      <div class="mk"><span>${esc(TYPE[it.t] || '')}</span>${it.cat ? `<span style="color:var(--mute);font-weight:500">${esc(it.cat)}</span>` : ''}</div>
      <h3 id="mTitle">${esc(it.title)}</h3>
      <div class="mm">${it.org ? `<span>${esc(it.org)}</span>` : ''}${it.no ? `<span class="num">${esc(it.no)}</span>` : ''}${it.date ? `<span class="num">${esc(dotDate(it.date))}</span>` : ''}</div>
      ${body ? `<p class="mbody">${esc(body)}</p>` : ''}
      ${terms.length ? `<div class="issue-block"><h4>${ic('book')}이 자료 속 법률 용어</h4>${terms.map(c => `<p><b style="color:var(--blue-d)">${esc(c.name)}</b> ${esc(c.plain)}</p>`).join('')}</div>` : ''}
      <div class="mact"><a class="btn pri" href="${esc(safeUrl(url))}" target="_blank" rel="noopener">공식 원문 ${ic('ext', 'sm')}</a><button class="btn line" type="button" data-copy="#item=${esc(it.id)}">${ic('link', 'sm')}링크 복사</button></div>
      <p class="mfoot">${ic('info')}${it.t === 'bill' ? '열린국회정보' : '법제처 국가법령정보센터'} 원문 요약 · 법률 자문이 아닙니다</p></div>`, '#item=' + it.id);
  }

  /* ---------------------------------------------------------------- modal */
  let lastFocus = null;
  function openModal(html, hash) {
    lastFocus = document.activeElement;
    $('#mcard').innerHTML = `<button class="mx" type="button" aria-label="닫기" data-close>${ic('x')}</button>${html}`;
    $('#modal').classList.add('on');
    document.body.style.overflow = 'hidden';
    $('#mcard').scrollTop = 0;
    $('#mcard .mx').focus();
    if (hash) history.replaceState(null, '', hash);
  }
  function closeModal() {
    if (!$('#modal').classList.contains('on')) return;
    $('#modal').classList.remove('on');
    document.body.style.overflow = '';
    if (/^#(item|news|person|scn)=/.test(location.hash)) history.replaceState(null, '', location.pathname + (S.topic ? '#topic=' + S.topic.id : ''));
    lastFocus?.focus?.();
  }

  /* ---------------------------------------------------------------- tools */
  function initTools() {
    $$('.tools-tabs button').forEach(b => b.addEventListener('click', () => showTool(b.dataset.tool)));
    initSentencing(); initTraffic(); initContract();
  }
  function showTool(id) {
    $$('.tools-tabs button').forEach(b => b.setAttribute('aria-selected', String(b.dataset.tool === id)));
    $$('.tool').forEach(t => t.classList.toggle('on', t.id === 'tool-' + id));
    if (id === 'traffic') renderTrafficFrame(+$('#simSlider').value);
  }
  // 양형기준
  const fmtMonths = m => { if (!m) return ''; const y = Math.floor(m / 12), mo = m % 12; return `${y ? y + '년' : ''}${mo ? ' ' + mo + '월' : ''}`.trim(); };
  const fmtRange = (r, note) => note || (r[0] === 0 ? `${fmtMonths(r[1])} 이하` : `${fmtMonths(r[0])} ~ ${r[1] === null ? '' : fmtMonths(r[1])}`);
  const fmtWon = mw => (mw * 1e4 >= 1e8 ? `${(mw / 1e4).toLocaleString('ko-KR', { maximumFractionDigits: 2 })}억 원` : `${fmtN(mw)}만 원`);
  const crime = () => (S.sentencing.crimes || []).find(c => c.id === $('#crimeSelect').value);
  function initSentencing() {
    $('#crimeSelect').innerHTML = (S.sentencing.crimes || []).map(c => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join('');
    $('#crimeSelect').addEventListener('change', onCrime);
    $('#crimeAmount').addEventListener('input', updSent);
    $('#tool-sentencing').addEventListener('change', e => { if (e.target.matches('.fac-mit,.fac-agg')) updSent(); });
    onCrime();
  }
  function onCrime() {
    const c = crime(); if (!c) return;
    $('#crimeLaw').textContent = c.law;
    $('#amountLabel').textContent = `${c.amount_label} (만원)`;
    const box = (list, cls) => list.map(f => `<label class="chk"><input type="checkbox" class="${cls}"><span>${esc(f)}</span></label>`).join('');
    $('#factorsMit').innerHTML = box(c.special_factors.mitigating, 'fac-mit');
    $('#factorsAgg').innerHTML = box(c.special_factors.aggravating, 'fac-agg');
    updSent();
  }
  function updSent() {
    const c = crime(); if (!c) return;
    const mw = Math.max(0, parseFloat($('#crimeAmount').value) || 0);
    $('#amountHuman').textContent = `= ${fmtWon(mw)}`;
    const won = mw * 1e4;
    const t = c.types.find(x => x.max === null || won < x.max) || c.types[c.types.length - 1];
    const mit = $$('.fac-mit:checked').length, agg = $$('.fac-agg:checked').length;
    const zone = mit > agg ? 'reduced' : agg > mit ? 'aggravated' : 'base';
    const zn = { reduced: '감경영역', base: '기본영역', aggravated: '가중영역' }[zone];
    $('#sentenceType').textContent = `제${t.type}유형 ${t.label} · ${zn}`;
    $('#sentenceText').textContent = `징역 ${fmtRange(t[zone], zone === 'aggravated' ? t.aggravated_note : null)}`;
    $('#suspendedText').textContent = `감경요소 ${mit}개 · 가중요소 ${agg}개 → ${mit === agg ? '같거나 없어 기본영역' : mit > agg ? '감경요소가 많아 감경영역' : '가중요소가 많아 가중영역'}`;
    $('#rangeTable').innerHTML = `<tr><th>감경</th><th>기본</th><th>가중</th></tr><tr>${['reduced', 'base', 'aggravated'].map(z => `<td class="${z === zone ? 'on' : ''}">${esc(fmtRange(t[z], z === 'aggravated' ? t.aggravated_note : null))}</td>`).join('')}</tr>`;
    $('#sentenceSource').innerHTML = `<a href="${esc(safeUrl(c.official_url))}" target="_blank" rel="noopener">대법원 양형위원회 ${esc(c.name)} 양형기준</a> · 시행 ${esc(c.effective_date)} · 확인 ${esc(S.sentencing.verified_at)}`;
  }
  // 과실비율
  let curT = null, animT = null;
  function initTraffic() {
    const sc = S.traffic.scenarios || [];
    $('#trafficPresets').innerHTML = sc.map(s => `<button type="button" data-preset="${esc(s.id)}" aria-pressed="false">${esc(s.title)}</button>`).join('');
    $('#trafficPresets').addEventListener('click', e => { const b = e.target.closest('[data-preset]'); if (b) loadPreset(b.dataset.preset); });
    $('#factorGroup').addEventListener('change', recalc);
    $('#trafficFind').addEventListener('click', findTraffic);
    $('#trafficInput').addEventListener('keydown', e => { if (e.key === 'Enter') findTraffic(); });
    $('#trafficPlay').addEventListener('click', playT);
    $('#simSlider').addEventListener('input', e => renderTrafficFrame(+e.target.value));
    if (sc.length) loadPreset(sc[0].id);
  }
  function loadPreset(id) {
    const c = (S.traffic.scenarios || []).find(s => s.id === id); if (!c) return;
    curT = c;
    $$('#trafficPresets button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.preset === id)));
    $('#faultTitle').textContent = c.title || '과실비율';
    const laws = Array.isArray(c.governing_laws) ? c.governing_laws.join(' · ') : (c.governing_laws || '도로교통법');
    $('#txtGoverningLaw').innerHTML = `${esc(laws)}${c.statutory_note ? `<br><span style="color:var(--mute)">${esc(c.statutory_note)}</span>` : ''}`;
    const pc = c.precedent?.case_number || '', ps = c.precedent?.summary || (typeof c.precedent === 'string' ? c.precedent : '');
    $('#txtPrecedent').innerHTML = pc ? `${esc(pc)} <span style="color:var(--amber);font-size:12px;font-weight:700">사건번호 확인 전</span><br><span style="color:var(--mute)">${esc(ps)}</span>` : esc(ps || '등록된 참고 판례 없음');
    const inj = c.insurance_guide?.bodily_injury_strategy || c.insurance_action || '대인배상과 치료비에 과실상계가 적용됩니다.';
    const prop = c.insurance_guide?.property_damage || c.insurance_guide?.settlement_formula || '대물배상과 자기차량손해로 처리합니다.';
    $('#txtInsuranceGuide').innerHTML = `대인·치료비 ${esc(inj)}<br>대물·자차 ${esc(prop)}`;
    $('#badge12Gross').hidden = !c.twelve_gross_negligence;
    $('#factorGroup').innerHTML = (c.modification_factors || []).map((f, i) => `<label class="chk"><input type="checkbox" data-mf="${i}"><span>${esc(f.factor)} <b class="num" style="color:var(--blue-d)">${f.fault_delta_a ? `A +${f.fault_delta_a}%` : `B +${f.fault_delta_b}%`}</b></span></label>`).join('');
    recalc(); renderTrafficFrame(100);
  }
  function recalc() {
    if (!curT) return;
    const v = Object.values(curT.base_fault || {});
    let a = typeof v[0] === 'number' ? v[0] : 50;
    (curT.modification_factors || []).forEach((f, i) => { if ($(`[data-mf="${i}"]`)?.checked) { if (f.fault_delta_a) a += f.fault_delta_a; if (f.fault_delta_b) a -= f.fault_delta_b; } });
    a = Math.max(0, Math.min(100, a));
    const sim = curT.simulation_3d || {};
    $('#txtFaultA').textContent = `${a}%`; $('#txtFaultB').textContent = `${100 - a}%`;
    $('#lblA').textContent = sim.car_a?.label || '차량 A'; $('#lblB').textContent = sim.car_b?.label || '차량 B';
    $('#barFaultA').style.width = a + '%';
  }
  function findTraffic() {
    const text = $('#trafficInput').value.trim();
    if (!text) { $('#trafficMatchHint').textContent = '사고 상황을 짧게 적어 주세요'; return; }
    const s = (S.traffic.scenarios || []).map(x => ({ x, n: (x.keywords || []).filter(k => text.includes(k)).length })).sort((a, b) => b.n - a.n);
    if (!s.length || !s[0].n) { $('#trafficMatchHint').textContent = '맞는 유형을 찾지 못했습니다. 대표 유형에서 직접 골라 보세요'; return; }
    $('#trafficMatchHint').textContent = `키워드 ${s[0].n}개 일치 · ${s[0].x.title}`;
    loadPreset(s[0].x.id); playT();
  }
  function renderTrafficFrame(p) {
    const cv = $('#trafficCanvas'); if (!cv || !curT) return;
    const x = cv.getContext('2d'), w = cv.width, h = cv.height;
    x.clearRect(0, 0, w, h);
    x.fillStyle = '#ffffff'; x.fillRect(0, 0, w, h);
    x.fillStyle = '#e2e8f0'; x.fillRect(190, 0, 180, h); x.fillRect(0, 90, w, 140);
    x.strokeStyle = '#f59e0b'; x.lineWidth = 2; x.setLineDash([12, 10]);
    x.beginPath(); x.moveTo(280, 0); x.lineTo(280, h); x.moveTo(0, 160); x.lineTo(w, 160); x.stroke(); x.setLineDash([]);
    x.fillStyle = '#ffffff'; for (let i = 200; i < 360; i += 18) { x.fillRect(i, 70, 10, 18); x.fillRect(i, 232, 10, 18); }
    const sim = curT.simulation_3d || {};
    const A = sim.car_a || { start_x: 80, start_y: 160, target_x: 240, target_y: 160, angle: 0, label: '차량 A' };
    const B = sim.car_b || { start_x: 280, start_y: 160, target_x: 280, target_y: 160, angle: 0, label: '차량 B' };
    const r = p / 100, ox = 30, oy = 10;
    const pos = c => [(c.start_x ?? 80) + ((c.target_x ?? 240) - (c.start_x ?? 80)) * r + ox, (c.start_y ?? 160) + ((c.target_y ?? 160) - (c.start_y ?? 160)) * r + oy];
    const car = (c, [cx, cy], fill, tc) => {
      x.save(); x.translate(cx, cy); x.rotate(((c.angle || 0) * Math.PI) / 180);
      x.fillStyle = fill; x.beginPath(); x.roundRect ? x.roundRect(-22, -12, 44, 24, 5) : x.rect(-22, -12, 44, 24); x.fill();
      x.fillStyle = 'rgba(255,255,255,.7)'; x.fillRect(6, -9, 8, 18); x.restore();
      x.fillStyle = tc; x.font = '600 13px Pretendard, sans-serif'; x.fillText(c.label || '', cx - 30, cy - 20);
    };
    const pa = pos(A), pb = pos(B);
    car(A, pa, '#2563eb', '#1d4ed8'); car(B, pb, '#475569', '#334155');
    if (p >= 90) {
      const ix = (sim.impact_point?.x ?? (pa[0] + pb[0]) / 2 - ox) + ox, iy = (sim.impact_point?.y ?? (pa[1] + pb[1]) / 2 - oy) + oy;
      x.beginPath(); x.arc(ix, iy, 22, 0, Math.PI * 2); x.fillStyle = 'rgba(220,38,38,.18)'; x.fill();
      x.beginPath(); x.arc(ix, iy, 8, 0, Math.PI * 2); x.fillStyle = '#dc2626'; x.fill();
      x.fillStyle = '#dc2626'; x.font = '700 13px Pretendard, sans-serif'; x.fillText('충돌 지점', ix + 14, iy - 12);
    }
    $('#simSlider').value = p; $('#txtSimProgress').textContent = `${p}%`;
  }
  function playT() {
    clearInterval(animT);
    if (reduced) { renderTrafficFrame(100); return; }
    let c = 0; animT = setInterval(() => { c = Math.min(100, c + 3); renderTrafficFrame(c); if (c >= 100) clearInterval(animT); }, 30);
  }
  // 계약서
  const SAMPLES = {
    freelance: `제7조 (손해배상 및 위약벌)\n수급인의 귀책사유로 인하여 계약 일정이 1일이라도 지연될 경우, 수급인은 도급인에게 계약금액의 2배를 위약벌로서 즉시 배상하여야 하며, 이에 대하여 어떠한 이의도 제기하지 못한다.\n\n제12조 (지식재산권의 귀속)\n본 계약에 따라 개발된 모든 결과물, 기획안, 소스코드 및 관련 모든 지식재산권은 도급인인 갑에게 확정적으로 영구 귀속되며, 수급인은 일체의 저작인격권을 포기한다. 2차적 저작물 작성권 역시 도급인에게 전적으로 귀속된다.\n\n제15조 (계약의 즉시 해제)\n도급인은 업무의 성과물이 불만족스럽다고 자체 판단할 경우, 사전 최고 없이 언제든지 본 계약을 즉시 해제할 수 있다.`,
    jeonse: `제5조 (임대인의 권리)\n임차인은 전입신고 및 확정일자를 잔금일에 부여받기로 하며, 임대인은 잔금 지급 당일 목적물에 추가 근저당을 설정할 수 있다.\n\n제8조 (원상복구 의무)\n임차인은 통상적인 생활 마모를 포함한 도배, 장판, 못자국 등 일체에 대하여 퇴거 시 신품 수준으로 전액 원상복구하거나 그에 상응하는 수리비를 보증금에서 일괄 공제한다.`,
    employment: `제4조 (포괄임금 및 연장근로)\n월 급여 250만원에는 주휴수당, 연장근로수당(월 50시간), 야간 및 휴일근로수당이 일체 포함된 것으로 간주하며, 근로자는 일체의 추가 수당을 청구하지 아니한다.\n\n제9조 (퇴직금 포기)\n근로자는 1년 이상 근무 후 퇴사 시에도 퇴직금을 지급받지 않기로 합의하며, 이를 위반하여 노동청에 진정 시 위약금 500만원을 배상한다.`,
  };
  function initContract() {
    $('#ruleCount').textContent = (S.rules.rules || []).length;
    $$('[data-sample]').forEach(b => b.addEventListener('click', () => { $('#contractInput').value = SAMPLES[b.dataset.sample] || ''; $$('[data-sample]').forEach(x => x.setAttribute('aria-pressed', String(x === b))); scanContract(); }));
    $('#contractScan').addEventListener('click', scanContract);
  }
  function scanContract() {
    const text = $('#contractInput').value.trim();
    const area = $('#contractResultArea');
    if (!text) { area.innerHTML = '<p class="empty">계약서 문장을 먼저 붙여 넣어 주세요.</p>'; return; }
    const rules = S.rules.rules || [];
    const sents = text.split(/\n+|(?<=[.다])\s+/).filter(Boolean);
    const hits = [];
    rules.forEach(r => { const ps = r.patterns.map(p => new RegExp(p)); const s = sents.find(x => ps.some(p => p.test(x))); if (s) hits.push({ r, q: s.trim() }); });
    if (!hits.length) { area.innerHTML = `<div class="res-head">해당 문구 없음<small>규칙 ${rules.length}개 기준</small></div><p class="empty">규칙에 없는 위험 조항이 있을 수 있습니다. 중요한 계약은 전문가 검토를 받으세요.</p>`; return; }
    const SV = { high: '높음', medium: '중간', low: '낮음' };
    area.innerHTML = `<div class="res-head">확인이 필요한 문구 <span class="num" style="color:var(--red)">${hits.length}건</span><small>규칙 ${rules.length}개 기준</small></div>` +
      hits.map(({ r, q }) => `<div class="clause"><div class="top"><b>${esc(r.name)}</b><span class="sev ${esc(r.severity)}"><i></i>위험도 ${SV[r.severity] || '낮음'}</span></div>
        <blockquote>${esc(q)}</blockquote><p class="r"><b>문제</b>${esc(r.risk)}</p><p class="r"><b>근거</b>${esc(r.basis)}</p><p class="fix"><b>수정 예시</b>${esc(r.redline)}</p></div>`).join('') +
      `<p class="note">${ic('info')}${esc(S.rules.notice || '')}</p>`;
  }

  /* ---------------------------------------------------------------- events & hash */
  document.addEventListener('click', e => {
    const t = e.target.closest('[data-topic],[data-item],[data-news],[data-person],[data-scn],[data-lesson],[data-insu-cat],[data-goto-tool],[data-copy],[data-insu-more],[data-clear],[data-concept-only],[data-close]');
    if (!t) { if (e.target === $('#modal')) closeModal(); return; }
    if (t.matches('[data-close]')) { closeModal(); if (t.getAttribute('href')?.startsWith('#topic=')) { e.preventDefault(); selectTopic(t.getAttribute('href').slice(7)); } return; }
    if (t.dataset.topic) { e.preventDefault(); closeModal(); selectTopic(t.dataset.topic); return; }
    if (t.dataset.item) { openItem(t.dataset.item); return; }
    if (t.dataset.news) { openNews(t.dataset.news, t.dataset.concept); return; }
    if (t.dataset.person) { openPerson(t.dataset.person); return; }
    if (t.dataset.scn) { openScenario(t.dataset.scn); return; }
    if (t.dataset.lesson !== undefined) { S.lessonDay = +t.dataset.lesson; (S.lessons?.length ? drawLesson2 : drawLesson)(); return; }
    if (t.matches('[data-insu-more]')) { insuAll = true; drawInsuList(); return; }
    if (t.dataset.insuCat) { insuAll = false; insuCat = t.dataset.insuCat; $$('[data-insu-cat]').forEach(b => b.setAttribute('aria-selected', String(b.dataset.insuCat === insuCat))); drawInsuList(); return; }
    if (t.dataset.gotoTool) { showTool(t.dataset.gotoTool); $('#tools').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' }); return; }
    if (t.dataset.copy) { const u = location.origin + location.pathname + t.dataset.copy; navigator.clipboard?.writeText(u).then(() => { t.innerHTML = `${ic('link', 'sm')}복사됨`; }); return; }
    if (t.matches('[data-clear]')) { $('#q').value = ''; runSearch(''); return; }
    if (t.dataset.conceptOnly) {
      const c = conceptById(t.dataset.conceptOnly); if (!c) return;
      const rel = matchItems(c.search || [c.name], ['prec', 'detc', 'expc'], 5);
      openModal(`<div class="mb-in"><div class="mk">법률 용어</div><h3 id="mTitle">${esc(c.name)}</h3><p class="mbody">${esc(c.plain)}</p>
        <div class="issue-block"><h4>${ic('scroll')}근거 조문</h4><div class="law">${(c.statutes || []).map(s => `<a href="${esc(lawUrl(s.law, s.art))}" target="_blank" rel="noopener">${esc(s.law)} ${esc(s.art)} (${esc(s.title)}) ${ic('ext', 'sm')}</a>`).join('')}</div></div>
        ${rel.length ? `<div class="issue-block"><h4>${ic('gavel')}관련 판례·결정</h4><div class="rows" style="margin-top:10px">${rel.map(itemRow).join('')}</div></div>` : ''}
        <p class="mfoot">${ic('info')}조문 기준 일반 설명입니다</p></div>`);
    }
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });
  function applyHash() {
    const h = decodeURIComponent(location.hash.slice(1));
    const [k, ...rest] = h.split('='); const v = rest.join('=');
    if (!v) return;
    if (k === 'topic') selectTopic(v);
    else if (k === 'item') openItem(v);
    else if (k === 'news') openNews(v);
    else if (k === 'person') openPerson(v);
    else if (k === 'scn') openScenario(v);
    else if (k === 'q') { $('#q').value = v; runSearch(v); $('#q').scrollIntoView({ block: 'center' }); }
  }

  initHeader();
  load();
  if ('serviceWorker' in navigator) addEventListener('load', () => navigator.serviceWorker.register('sw.js').catch(() => {}));
})();
