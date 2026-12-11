/* 렛츠로 홈 — 오늘의 법률 이슈 · 상황 탐색 · 오늘의 판례 · 이번 주 */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, $$, esc, ic, tip, fmtN, dotDate, relTime, json, safeUrl } = L;

  const S = { topics: [], manifest: null, linked: { news: { items: [] } }, content: {}, statutes: null, lawCache: new Map(), topic: null, topicData: new Map() };

  /* ---------------------------------------------------------------- 조문 모달 */
  const normLaw = s => String(s || '').replace(/[\sㆍ·.]/g, '').replace(/시행령$/, '');
  const LAW_ALIAS = {
    '전세사기피해자법': '전세사기피해자 지원 및 주거안정에 관한 특별법',
    '특정경제범죄법': '특정경제범죄 가중처벌 등에 관한 법률',
    '정보통신망법': '정보통신망 이용촉진 및 정보보호 등에 관한 법률',
    '통신사기피해환급법': '전기통신사기 피해 방지 및 피해자산 환급에 관한 특별법',
    '금융소비자보호법': '금융소비자 보호에 관한 법률',
  };
  /* 상황 → 계산기 연결. 계산기가 있는 상황만 연결한다(없는 상황에는 링크를 달지 않는다).
     amount는 만원 단위 기본 이득액. 상황 카드 본문에 있는 숫자(전세사기 피해자 인정 보증금
     기준 5억)에서만 가져오고, 그런 숫자가 없는 상황은 비워 둔다(사용자가 직접 입력).
     cta는 상황 카드 본문 하단 바로가기 문구, amountNote는 기본 금액의 근거를 (i) 뒤에 두는 문구.
     계산기 링크에는 상황 id(?topic=)도 함께 넘겨, 계산기 결과 아래 '실제 판례 보기'가
     이 상황의 판례 목록으로 가게 한다. */
  const TOPIC_TOOLS = {
    'jeonse-fraud': { tool: 'sentencing', crime: 'fraud_general', amount: 50000, label: '사기 양형기준 계산기', cta: '전세사기 피해액으로 양형 계산하기', amountNote: '5억 원은 전세사기 피해자 인정 보증금 기준입니다. 계산기에서 실제 피해액으로 바꿀 수 있습니다.' },
    'contract-fraud': { tool: 'sentencing', crime: 'fraud_general', label: '사기 양형기준 계산기', cta: '계약사기 피해액으로 양형 계산하기' },
    'phishing': { tool: 'sentencing', crime: 'fraud_general', label: '사기 양형기준 계산기', cta: '보이스피싱 피해액으로 양형 계산하기' },
    'deposit': { tool: 'contract', label: '계약서 점검', cta: '보증금 계약서 문구 점검하기' },
    'commercial-lease': { tool: 'contract', label: '계약서 점검', cta: '상가임대차 계약서 문구 점검하기' },
    'dismissal': { tool: 'contract', label: '계약서 점검', cta: '부당해고 관련 문구 점검하기' },
    'wages': { tool: 'contract', label: '계약서 점검', cta: '임금체불 관련 문구 점검하기' },
    'traffic': { tool: 'traffic', label: '과실비율 계산기', cta: '교통사고 과실비율 계산하기' },
  };
  function toolHref(m, topicId) {
    const q = new URLSearchParams();
    if (topicId) q.set('topic', topicId);
    if (m.crime) q.set('crime', m.crime);
    if (m.amount) q.set('amount', String(m.amount));
    const qs = q.toString();
    return `tools.html${qs ? '?' + qs : ''}#${m.tool}`;
  }
  function toolLink(t) {
    const m = TOPIC_TOOLS[t.id] || (t.tool ? { tool: t.tool, label: t.tool === 'traffic' ? '과실비율 계산기' : '계산기 열기' } : null);
    if (!m) return '';
    return `<div><h4 class="h4">직접 따져 보기</h4><a class="btn pri" href="${esc(toolHref(m, t.id))}">${ic('calc', 'sm')}${esc(m.label)}</a></div>`;
  }
  /* 상황 카드 본문 하단 바로가기. 사이드바 '직접 따져 보기'와 같은 곳으로 가되, 문구는
     상황 맞춤이고 양형 계산기는 범죄 유형·기본 이득액을 함께 넘긴다. 계산기가 없는
     상황을 포함해 모든 상황 카드에는 '관련 판례만 보기'를 함께 둔다(판례 목록의
     ?topic= 필터로 연결 — 본문 판례 섹션 머리말의 '전체 N건 보기'와 같은 곳). */
  function toolCta(t) {
    const m = TOPIC_TOOLS[t.id] || (t.tool ? { tool: t.tool, cta: t.tool === 'traffic' ? '과실비율 계산하기' : '계산기 열기' } : null);
    const cases = `<a class="btn line" href="${esc(`cases.html?topic=${t.id}`)}">${ic('gavel', 'sm')}관련 판례만 보기</a>`;
    if (!m || !m.cta) return `<div class="tool-cta">${cases}</div>`;
    return `<div class="tool-cta"><a class="btn pri" href="${esc(toolHref(m, t.id))}">${ic('calc', 'sm')}${esc(m.cta)}</a>${m.amountNote ? tip(m.amountNote, 'tip-d', '기본 금액 안내') : ''}${cases}</div>`;
  }
  async function lawFile(lawName) {
    const name = LAW_ALIAS[lawName] || lawName;
    if (!S.statutes) S.statutes = await json('data/archive/statutes.json');
    const target = normLaw(name);
    let hit = S.statutes.find(([, n]) => normLaw(n) === target)
      || S.statutes.find(([, n]) => normLaw(n).includes(target) || target.includes(normLaw(n)));
    if (!hit) return null;
    if (!S.lawCache.has(hit[0])) S.lawCache.set(hit[0], await json(`data/archive/law/${hit[0]}.json`));
    return S.lawCache.get(hit[0]);
  }
  async function openStatute(lawName, artLabel) {
    try {
      const law = await lawFile(lawName);
      if (!law) {
        L.openModal(`<div class="mb-in"><div class="mk"><span>근거 조문</span></div><h3 id="mTitle">${esc(lawName)} ${esc(artLabel || '')}</h3>
          <p class="mbody">이 법령은 렛츠로가 현행 조문을 받아 둔 59개 생활법령에 아직 없어요. 원문에서 확인하거나, 관련 법령·판례에서 이어서 찾아보세요.</p>
          <ol class="msteps">
            <li><b>원문으로 가기</b> — <a href="https://www.law.go.kr/LSW/lsSc.do?query=${encodeURIComponent(lawName)}" target="_blank" rel="noopener">국가법령정보센터에서 ‘${esc(lawName)}’ 찾기</a></li>
            <li><b>관련 법령 보기</b> — <a href="statutes.html">렛츠로가 가진 59개 법령 목록</a>에서 비슷한 법령을 찾습니다</li>
            <li><b>판례·의안에서 찾기</b> — <a href="cases.html?q=${encodeURIComponent(lawName)}">판례·결정·해석에서 ‘${esc(lawName)}’ 찾기</a></li>
          </ol></div>`);
        return;
      }
      const key = String(artLabel || '').replace(/\s/g, '');
      const arts = law.articles.filter(a => a[0].replace(/\s/g, '') === key);
      const list = arts.length ? arts : law.articles.filter(a => a[1] && key && a[1].includes(key.replace(/^제|조.*$/g, '')));
      L.openModal(`<div class="mb-in">
        <div class="mk"><span>근거 조문</span><span style="color:var(--mute);font-weight:500">${esc(law.name)}${law.enforced ? ` · 시행 ${esc(dotDate(law.enforced))}` : ''}</span></div>
        <h3 id="mTitle">${esc(law.name)} ${esc(artLabel || '')}</h3>
        ${list.length ? list.map(a => `<div class="issue-block"><h4>${esc(a[0])} ${esc(a[1])}</h4><p style="white-space:pre-line;font-size:14px;line-height:1.85;color:var(--ink-2)">${esc(a[2])}</p></div>`).join('')
          : `<p class="mbody">이 조문을 찾지 못했습니다. 법령 원문에서 확인하세요.</p>`}
        <div class="mact"><a class="btn pri" href="https://www.law.go.kr/법령/${encodeURIComponent(law.name)}${artLabel ? '/' + encodeURIComponent(artLabel) : ''}" target="_blank" rel="noopener">국가법령정보센터 원문 ${ic('ext', 'sm')}</a><a class="btn line" href="statutes.html?law=${encodeURIComponent(law.id)}">법령 전체 보기</a></div>
        <p class="mfoot">${tip('출처: 법제처 국가법령정보센터 현행 조문 · 시행일 ' + dotDate(law.enforced), 'tip-d', '조문 출처')}</p></div>`);
    } catch (e) {
      console.error(e);
      L.openModal(`<div class="mb-in"><div class="mk"><span>근거 조문</span></div><h3 id="mTitle">${esc(lawName)} ${esc(artLabel || '')}</h3>
        <p class="mbody" role="alert">조문을 불러오지 못했습니다. 연결을 확인한 뒤 다시 시도해 주세요.</p>
        <div class="mact"><button class="btn pri" type="button" data-retry-statute data-law="${esc(lawName)}" data-art="${esc(artLabel || '')}">다시 시도</button><a class="btn line" href="https://www.law.go.kr/LSW/lsSc.do?query=${encodeURIComponent(lawName)}" target="_blank" rel="noopener">국가법령정보센터 ${ic('ext', 'sm')}</a></div></div>`);
    }
  }
  window.openStatute = openStatute;

  /* ---------------------------------------------------------------- 히어로 */
  let heroI = 0, heroTimer = null, heroItems = [], heroPaused = L.reduced;
  const HERO_MS = 7000;
  function renderHero() {
    const news = (S.linked.news.items || []).filter(n => n.image);
    heroItems = news.slice(0, 5);
    if (!heroItems.length) {
      $('#heroText').innerHTML = `<div class="k"><span class="tag"><i class="live"></i>렛츠로</span></div><h1>판례로 미리 보는 내 상황</h1>`;
      $('#heroBgs').innerHTML = `<div class="bg on"><div class="ph">${ic('scale')}</div></div>`;
      const m = document.querySelector('.hero .meta'); if (m) m.hidden = true;
      return;
    }
    $('#heroBgs').innerHTML = heroItems.map((n, i) => `<div class="bg${i ? '' : ' on'}"><img src="${esc(safeUrl(n.image))}" alt="" ${i ? 'loading="lazy"' : 'fetchpriority="high"'} referrerpolicy="no-referrer" onerror="this.parentNode.innerHTML='<div class=&quot;ph&quot;></div>'"></div>`).join('');
    $('#heroRail').innerHTML = heroItems.map((n, i) => `<button type="button" role="tab" aria-current="${i === 0}" data-i="${i}" style="--dur:${HERO_MS}ms">
      <div class="im"><img src="${esc(safeUrl(n.image))}" alt="" loading="lazy" referrerpolicy="no-referrer"></div><div class="bar"><i></i></div>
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
    const cname = n.concepts && S.concepts ? (n.concepts[0] && S.concepts.find(c => c.id === n.concepts[0])) : null;
    $('#heroText').innerHTML = `
      <div class="k"><span class="tag"><i class="live"></i>오늘의 법률 이슈</span><span>${esc(n.time ? relTime(n.time) : dotDate(n.date))}</span></div>
      <h1>${esc(n.title)}</h1>
      ${n.summary ? `<p class="sum">${esc(n.summary)}</p>` : ''}
      ${cname ? `<div class="issues"><em>법률 쟁점</em><button type="button" data-topic="${esc(cname.topic || '')}">${esc(cname.name)}</button></div>` : ''}
      <div class="cta"><a class="btn wht" href="cases.html">판례·결정 찾아보기 ${ic('arrow', 'sm')}</a>${n.url ? `<a class="btn ghost" href="${esc(safeUrl(n.url))}" target="_blank" rel="noopener">기사 원문 ${ic('ext', 'sm')}</a>` : ''}</div>`;
    $('#heroCredit').innerHTML = tip(`사진·기사 출처: ${n.press || '언론사'} · 뉴스보드가 ${relTime(S.linked.generated_at)}에 모은 기사`, 'tip-d', '기사 출처와 수집 시각');
    if (user) { heroPaused = false; syncHeroToggle(); }
    schedHero();
  }

  /* ---------------------------------------------------------------- 검색 독 */
  function renderDock() {
    $('#quick').insertAdjacentHTML('beforeend', S.topics.slice(0, 9).map(t => `<button type="button" data-topic="${esc(t.id)}">${esc(t.name)}</button>`).join(''));
    const form = $('#searchForm');
    const input = $('#q');
    form.addEventListener('submit', e => { e.preventDefault(); L.openSearch(input.value); });
    input.addEventListener('focus', () => { if (input.value.trim().length > 1) L.openSearch(input.value); });
  }

  /* ---------------------------------------------------------------- 상황 타일 */
  const topicCount = id => (S.manifest?.topics || []).find(t => t.id === id)?.counts || {};
  function renderTiles() {
    if (!S.topics.length) {
      $('#tiles').innerHTML = '<p class="empty" role="alert">상황 목록을 불러오지 못했습니다. 연결을 확인한 뒤 다시 시도해 주세요.<br><button type="button" class="btn-retry" data-retry-boot>다시 시도</button></p>';
      return;
    }
    $('#tiles').innerHTML = S.topics.map(t => {
      const c = topicCount(t.id);
      const leg = (c.prec || 0) + (c.detc || 0) + (c.expc || 0) + (c.decc || 0);
      return `<button class="tile" type="button" data-topic="${esc(t.id)}" aria-pressed="false">
        <span class="ico">${ic(t.icon, 'lg')}</span><b>${esc(t.name)}</b><span class="q">${esc(t.q)}</span>
        <span class="cnt"><span class="ci">자료 <b class="num">${fmtN(leg)}</b></span><span class="ci">의안 <b class="num">${fmtN(c.bill || 0)}</b></span></span></button>`;
    }).join('');
  }

  async function openTopic(id, scroll = true) {
    if (!id) return;
    const t = S.topics.find(x => x.id === id);
    if (!t) return;
    S.topic = t;
    $$('#tiles .tile').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.topic === id)));
    history.replaceState(null, '', '#topic=' + id);
    $('#explorer').innerHTML = `<p class="empty">‘${esc(t.name)}’ 자료를 불러오는 중…</p>`;
    let data;
    try { data = await json(`data/archive/t/${id}.json`); } catch { $('#explorer').innerHTML = '<p class="empty">자료를 불러오지 못했습니다.</p>'; return; }
    S.topicData.set(id, data);
    const c = data.counts;
    const maxC = Math.max(1, c.prec, c.detc, c.expc, c.decc, c.bill);
    const bar = (l, v) => `<div class="mb"><span>${l}</span><span class="tr"><i style="width:${(v / maxC) * 100}%"></i></span><span class="v">${fmtN(v)}</span></div>`;
    const items = (k, n) => (data.items[k] || []).slice(0, n).map(r => L.toItem(k, r));
    const precs = items('prec', 6);
    const others = [...items('detc', 3), ...items('expc', 3), ...items('decc', 3)].sort((a, b) => (a.date < b.date ? 1 : -1)).slice(0, 4);
    const bills = items('bill', 3);
    $('#explorer').innerHTML = `
      <div>
        <div class="ex-head"><span class="ico">${ic(t.icon, 'xl')}</span><div><h3>${esc(t.name)}</h3><p class="q">${esc(t.q)}</p></div></div>
        <div class="facts">${t.facts.map(f => `<div class="fact"><div class="n">${esc(f.n)}</div><div class="l">${esc(f.label)}</div><div class="s">${esc(f.sub || '')}</div>
          <button type="button" class="b" data-law="${esc(f.basis.split(/\s*제/)[0])}" data-art="제${(f.basis.split('제')[1] || '')}">${esc(f.basis)} ${ic('arrow', 'sm')}</button></div>`).join('')}</div>
        <h4 class="h4">이렇게 대응하세요</h4>
        <div class="steps">${t.steps.map((s, i) => `<div class="step"><div class="dot"><b>${i + 1}</b></div><div><h5>${esc(s.t)}</h5><p>${esc(s.d)}</p></div></div>`).join('')}</div>
        <h4 class="h4">근거 조문 <small>조문을 누르면 본문이 열립니다</small></h4>
        <div class="rows">${t.statutes.map(s => `<button class="row" type="button" data-law="${esc(s.law)}" data-art="${esc(s.art)}"><span class="ri">${ic('scroll')}</span><span class="rm"><span class="rt">${esc(s.law)} ${esc(s.art)}</span><span class="rs">${esc(s.title)}</span></span><span class="rx">${ic('arrow', 'sm')}</span></button>`).join('')}</div>
        <h4 class="h4">이 상황의 판례 <small>제목·요지에 ‘${esc(t.keywords.slice(0, 3).join('·'))}’가 있는 자료</small>
          <a href="cases.html?topic=${esc(t.id)}">전체 ${fmtN(c.prec)}건 보기 ${ic('arrow', 'sm')}</a></h4>
        <div class="plist">${precs.map(L.rowHTML).join('') || `<p class="empty">맞는 판례를 찾지 못했습니다. 전체 목록에서 이어서 찾아보세요.</p>`}</div>
        ${others.length ? `<h4 class="h4">헌재 결정·법령해석·행정심판</h4><div class="plist">${others.map(L.rowHTML).join('')}</div>` : ''}
        ${bills.length ? `<h4 class="h4">국회에서 논의 중인 법안</h4><div class="plist">${bills.map(L.rowHTML).join('')}</div>` : ''}
        ${toolCta(t)}
      </div>
      <aside class="side">
        <div><h4 class="h4">렛츠로에 모인 자료</h4><div class="mini-bars">${bar('판례', c.prec)}${bar('헌재 결정', c.detc)}${bar('법령해석', c.expc)}${bar('행정심판', c.decc)}${bar('국회 의안', c.bill)}</div>
          <p class="src-line">${ic('info')}제목·요지에 이 상황의 단어가 2개 이상 겹치거나 같은 법률 분야인 자료를 셉니다(넓게 잡으면 ${fmtN((data.loose_counts?.prec || 0) + (data.loose_counts?.detc || 0) + (data.loose_counts?.expc || 0) + (data.loose_counts?.decc || 0))}건) · ${L.brand('법제처 국가법령정보센터', { size: 'chip' })}·${L.brand('열린국회정보', { size: 'chip' })}</p></div>
        <div><h4 class="h4">도움받을 곳</h4>${t.agencies.map(a => `<div class="agency"><div><b>${esc(a.name)}</b>${a.url ? `<a class="web" href="${esc(safeUrl(a.url))}" target="_blank" rel="noopener">${esc(a.url.replace(/^https?:\/\//, '').replace(/\/$/, ''))} ${ic('ext', 'sm')}</a>` : ''}</div>${a.tel ? `<a class="tel" href="tel:${esc(a.tel.replace(/-/g, ''))}">${ic('phone', 'sm')}${esc(a.tel)}</a>` : ''}</div>`).join('')}</div>
        ${toolLink(t)}
        ${t.related.length ? `<div><h4 class="h4">함께 보는 상황</h4><div class="rel-topics">${t.related.map(r => S.topics.find(x => x.id === r)).filter(Boolean).map(r => `<button type="button" data-topic="${esc(r.id)}">${ic(r.icon, 'sm')}${esc(r.name)}</button>`).join('')}</div></div>` : ''}
      </aside>`;
    if (scroll) $('#explorer').scrollIntoView({ behavior: L.reduced ? 'auto' : 'smooth', block: 'start' });
  }

  /* ---------------------------------------------------------------- 오늘의 판례 */
  function renderLesson(show) {
    const lessons = S.content.lessons || [];
    const box = $('#lessonBox');
    if (!lessons.length) {
      const p = (S.linked.news.items || [])[0];
      box.innerHTML = p ? `<p class="empty">오늘의 판례 자료를 준비 중입니다. <a href="cases.html">판례·결정 전체 보기</a></p>` : '<p class="empty">판례 데이터를 불러오지 못했습니다.</p>';
      return;
    }
    const day = new Date();
    const idx = Math.floor((day - new Date(day.getFullYear(), 0, 0)) / 864e5) % lessons.length;
    const l = show || lessons[idx];
    const week = [];
    for (let k = 0; k < 7; k += 1) { const d = new Date(); d.setDate(d.getDate() - k); week.push({ d, l: lessons[(idx - k + lessons.length * 2) % lessons.length] }); }
    S.lessonWeek = week;
    box.innerHTML = `<div class="lesson">
      <div class="card">
        <div class="court"><span class="ico">${ic('gavel', 'lg')}</span><div><b>${esc(l.court || '대법원')} · ${esc(l.topic_name || '오늘의 판례')}</b><span>${esc(l.case_no || '')} · 선고 ${esc(dotDate(l.decided || l.date))}</span></div></div>
        <h3>${esc((l.case_name || l.title || '').replace(/\[.*$/, ''))}</h3>
        <p class="holding">${esc((l.issues && l.issues[0]) || l.issue || l.holding || '')}</p>
        <div class="mact" style="display:flex;gap:8px;margin-top:20px;flex-wrap:wrap">
          <a class="btn pri" href="${esc(safeUrl(l.url || '#'))}" target="_blank" rel="noopener">판결 원문 ${ic('ext', 'sm')}</a>
          ${l.topic ? `<button class="btn line" type="button" data-topic="${esc(l.topic)}">${esc(l.topic_name || '상황')} 보기</button>` : ''}
        </div>
      </div>
      <div>
        <h4 class="h4" style="margin-top:0">이번 주 판례 <small>날짜를 누르면 그날의 판례</small></h4>
        <div class="week">${week.map((w, k) => `<button type="button" data-lesson-day="${k}" aria-current="${w.l === l}"><b>${w.d.getDate()}</b>${['일', '월', '화', '수', '목', '금', '토'][w.d.getDay()]}<span>${esc(w.l.topic_name || '')}</span></button>`).join('')}</div>
        <p class="src-line">${ic('info')}상황 탐색 12개 주제에 대법원 판례를 하루 한 건씩 배정합니다 · 법제처 판결요지</p>
      </div></div>`;
  }

  /* ---------------------------------------------------------------- 이번 주 */
  function renderBrief() {
    const c = S.manifest;
    if (!c) return;
    const t = c.totals;
    const billsWeek = (S.content.week?.bills || 0);
    $('#briefBox').innerHTML = `<div class="home-brief">
      <div><span class="k">보유 자료</span><div class="n num">${fmtN(c.sum_lawgo)}</div><span class="s">판례·헌재·해석·행정심판</span></div>
      <div><span class="k">법령 조문</span><div class="n num">${fmtN(t.articles)}</div><span class="s">${fmtN(t.statutes)}개 법령 현행 조문</span></div>
      <div><span class="k">국회 의안</span><div class="n num">${fmtN(t.bill)}</div><span class="s">22대 국회 생활법안</span></div>
      <div><span class="k">상황별 안내</span><div class="n num">${fmtN((S.topics || []).length)}</div><span class="s">법조문·판례·대응 순서</span></div>
    </div>`;
  }

  /* ---------------------------------------------------------------- 숫자 띠 + 메뉴 */
  function renderStats() {
    const c = S.manifest; if (!c) return;
    const t = c.totals;
    $('#statsTop').innerHTML = [
      ['scale', '전체 자료', c.sum_lawgo, '판례·헌재·해석·행정심판'],
      ['gavel', '판례', t.prec, '법원 판결'],
      ['landmark', '헌법재판소 결정', t.detc, '헌법재판소'],
      ['scroll', '법령해석', t.expc, '법제처 회답'],
      ['bill', '행정심판', t.decc, '재결례'],
    ].map(([i, l, n, s]) => `<div><div class="k">${l}</div><div class="n">${fmtN(n)}<small>건</small></div><div class="s">${esc(s)}</div></div>`).join('');
    const tcount = k => (c.topics || []).reduce((a, x) => a + (x.counts[k] || 0), 0);
    $('#menuCards').innerHTML = [
      ['cases.html', 'gavel', '판례·결정·해석', c.sum_lawgo],
      ['statutes.html', 'scroll', '국회 의안·법령', t.articles],
      ['people.html', 'users', '인물·법조인맥', (S.linked.people.items || []).length],
      ['disputes.html', 'shield', '보험·생활분쟁', (S.linked.insu.scenarios || []).length],
      ['tools.html', 'calc', '계산기', 3],
    ].map(([href, icon, title, n]) => `<a href="${href}"><span class="ico">${ic(icon, 'lg')}</span><b>${title}</b><span class="n">자료 <b class="num">${fmtN(n)}</b></span></a>`).join('');
  }

  function renderNewsStrip() {
    const items = (S.linked.news.items || []).slice(0, 4);
    if (!items.length) { $('#newsStripSection').hidden = true; return; }
    $('#newsStrip').innerHTML = items.map(n => `<a class="row" href="${esc(safeUrl(n.url))}" target="_blank" rel="noopener">
      <span class="ri">${ic('news')}</span><span class="rm"><span class="rt">${esc(n.title)}</span>
      <span class="rs"><span class="tp">${esc(n.press || '')}</span><span class="num">${esc(dotDate(n.date))}</span></span></span><span class="rx">${ic('ext', 'sm')}</span></a>`).join('');
    $('#newsNotice').textContent = `뉴스보드가 모은 기사 ${fmtN(S.linked.news.pool_size)}건 중 법률 쟁점이 있는 ${fmtN((S.linked.news.items || []).length)}건 · 갱신 ${relTime(S.linked.generated_at)}`;
  }

  /* ---------------------------------------------------------------- 시작 */
  async function boot() {
    L.mountChrome('home');
    document.addEventListener('click', e => {
      const ld = e.target.closest('[data-lesson-day]');
      if (ld) { const w = S.lessonWeek && S.lessonWeek[+ld.dataset.lessonDay]; if (w) renderLesson(w.l); return; }
      const tl = e.target.closest('[data-topic]');
      if (tl) { const id = tl.dataset.topic; if (id) openTopic(id); return; }
      const lw = e.target.closest('[data-law]');
      if (lw) { openStatute(lw.dataset.law, lw.dataset.art || ''); return; }
      const rs = e.target.closest('[data-retry-statute]');
      if (rs) { L.closeModal(); openStatute(rs.dataset.law, rs.dataset.art || ''); return; }
      if (e.target.closest('[data-retry-boot]')) { location.reload(); return; }
    });
    const [topics, manifest, linked, content, concepts] = await Promise.all([
      json('data/topics.json').catch(() => null),
      json('data/archive/manifest.json').catch(() => null),
      json('data/linked_feeds.json').catch(() => null),
      json('data/content.json').catch(() => null),
      json('data/legal_concepts.json').catch(() => null),
      L.loadBrands(),   // 언론사 심볼 표(LDS §18) — 없으면 모노그램으로 그린다
    ]);
    S.topics = topics?.topics || [];
    S.manifest = manifest;
    L.showFreshness(S.manifest);
    S.linked = linked || S.linked;
    S.content = content || {};
    S.concepts = concepts?.concepts || [];
    for (const f of [renderHero, renderDock, renderTiles, renderBrief, renderStats, renderLesson, renderNewsStrip]) {
      try { f(); } catch (e) { console.error(f.name, e); }
    }
    renderFooter();
    if (location.hash.startsWith('#topic=')) openTopic(location.hash.slice(7), false);
    else if (S.topics[0]) openTopic(S.topics[0].id, false);
    L.boot();
  }
  function renderFooter() {
    const el = $('#ftStamp');
    if (el) el.innerHTML = L.tip(`소스: 법제처 국가법령정보센터·열린국회정보 OPEN API · 법원·헌재 공개 판례 · 매일 증분 수집 · 데이터 갱신 ${S.manifest ? dotDate((S.manifest.generated_at || '').slice(0, 10)) : '—'}`, 'tip-d', '자료 출처와 갱신일');
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
