/* 렛츠로 홈 — 오늘의 법률 이슈 · 상황 탐색 · 오늘의 판례 · 이번 주 */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, $$, esc, ic, tip, fmtN, sampleGuard, dotDate, relTime, json, safeUrl } = L;

  const S = { topics: [], manifest: null, linked: { news: { items: [] } }, content: {}, statutes: null, lawCache: new Map(), topic: null, topicData: new Map() };

  /* ---------------------------------------------------------------- 조문 모달 */
  const normLaw = s => String(s || '').replace(/[\sㆍ·.]/g, '').replace(/시행령$/, '');
  const LAW_ALIAS = {
    '전세사기피해자법': '전세사기피해자 지원 및 주거안정에 관한 특별법',
    '특정경제범죄법': '특정경제범죄 가중처벌 등에 관한 법률',
    '정보통신망법': '정보통신망 이용촉진 및 정보보호 등에 관한 법률',
    '통신사기피해환급법': '전기통신금융사기 피해 방지 및 피해자산 환급에 관한 특별법',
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
    'refund': { tool: 'contract', label: '계약서 점검', cta: '위약금·해지 조항 점검하기' },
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
          <p class="mbody">이 법령은 렛츠로가 현행 조문을 받아 둔 ${fmtN(S.statutes.length)}개 법령에 아직 없어요. 원문에서 확인하거나, 관련 법령·판례에서 이어서 찾아보세요.</p>
          <ol class="msteps">
            <li><b>원문으로 가기</b> — <a href="https://www.law.go.kr/LSW/lsSc.do?query=${encodeURIComponent(lawName)}" target="_blank" rel="noopener">국가법령정보센터에서 ‘${esc(lawName)}’ 찾기</a></li>
            <li><b>관련 법령 보기</b> — <a href="statutes.html">렛츠로가 가진 ${fmtN(S.statutes.length)}개 법령 목록</a>에서 비슷한 법령을 찾습니다</li>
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
  /* 기사 제목 끝에 붙는 지면·섹션 표기(예: “…자랑스럽다”[세상&])는 화면에서 뺀다. 앞쪽 [속보]·[단독]은 의미가 있어 둔다. */
  const cleanTitle = t => String(t || '').replace(/\s*\[[^\]]{1,12}\]\s*$/, '').trim() || String(t || '');
  let heroI = 0, heroTimer = null, heroItems = [], heroPaused = L.reduced;
  const HERO_MS = 7000;
  /* 히어로는 화면 전체 폭으로 늘려 쓰므로, 폭이 모자란 기사 사진은 깨져 보인다.
     후보 사진을 미리 불러 실제 가로 픽셀을 재고, 충분히 큰 것만 앞쪽에 쓴다(브라우저가 캐시하므로 추가 전송 없음). */
  const HERO_MIN_W = 1000, HERO_OK_W = 700;
  function probeWidth(src) {
    return new Promise(res => {
      const im = new Image(); const t = setTimeout(() => res(0), 4500);
      im.referrerPolicy = 'no-referrer';
      im.onload = () => { clearTimeout(t); res(im.naturalWidth || 0); };
      im.onerror = () => { clearTimeout(t); res(0); };
      im.src = src;
    });
  }
  async function pickHeroItems(news) {
    const cand = news.slice(0, 8);
    const w = await Promise.all(cand.map(n => probeWidth(safeUrl(n.image))));
    const by = min => cand.filter((n, i) => w[i] >= min);
    let pick = by(HERO_MIN_W);
    if (pick.length < 3) pick = by(HERO_OK_W);
    if (pick.length < 3) return news.slice(0, 5);   // 큰 사진이 거의 없으면 예전처럼 앞에서부터
    return pick.slice(0, 5);
  }
  async function renderHero() {
    const news = (S.linked.news.items || []).filter(n => n.image);
    heroItems = news.length ? await pickHeroItems(news) : [];
    if (!heroItems.length) {
      $('#heroText').innerHTML = `<div class="k"><span class="tag"><i class="live"></i>렛츠로</span></div><h1>판례로 미리 보는 내 상황</h1>`;
      $('#heroBgs').innerHTML = `<div class="bg on"><div class="ph">${ic('scale')}</div></div>`;
      const m = document.querySelector('.hero .meta'); if (m) m.hidden = true;
      return;
    }
    $('#heroBgs').innerHTML = heroItems.map((n, i) => `<div class="bg${i ? '' : ' on'}"><img src="${esc(safeUrl(n.image))}" alt="" ${i ? 'loading="lazy"' : 'fetchpriority="high"'} referrerpolicy="no-referrer" data-lds-blur onerror="this.parentNode.innerHTML='<div class=&quot;ph&quot;></div>'"></div>`).join('');
    $('#heroRail').innerHTML = heroItems.map((n, i) => `<button type="button" role="tab" aria-current="${i === 0}" data-i="${i}" style="--dur:${HERO_MS}ms">
      <div class="im"><img src="${esc(safeUrl(n.image))}" alt="" loading="lazy" referrerpolicy="no-referrer" data-lds-blur></div><div class="bar"><i></i></div>
      <span class="t">${esc(cleanTitle(n.title))}</span><small>${esc(n.press || '')}</small></button>`).join('');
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
      <h1>${esc(cleanTitle(n.title))}</h1>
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
    form.addEventListener('submit', e => {
      e.preventDefault();
      if (!input.value.trim()) { if (window.LDSMotion) window.LDSMotion.shake(input); input.focus(); return; }
      L.openSearch(input.value);
    });
    input.addEventListener('focus', () => { if (input.value.trim().length > 1) L.openSearch(input.value); });
  }

  /* ---------------------------------------------------------------- 상황 타일 */
  const topicCount = id => (S.manifest?.topics || []).find(t => t.id === id)?.counts || {};
  /* 첫 화면에는 자주 겪는 상황만 두고, 나머지는 묶음 단추로 찾는다 */
  const tileList = () => (S.group === '전체' ? S.topics : S.group ? S.topics.filter(t => t.group === S.group) : S.topics.slice(0, S.featured));
  function renderTiles() {
    if (!S.topics.length) {
      $('#tiles').innerHTML = '<p class="empty" role="alert">상황 목록을 불러오지 못했습니다. 연결을 확인한 뒤 다시 시도해 주세요.<br><button type="button" class="btn-retry" data-retry-boot>다시 시도</button></p>';
      return;
    }
    const groups = [...new Set(S.topics.map(t => t.group).filter(Boolean))];
    const groupCount = g => (g === '전체' ? S.topics.length : g ? S.topics.filter(t => t.group === g).length : Math.min(S.topics.length, S.featured ?? S.topics.length));
    $('#tileGroups').innerHTML = [['', '먼저 볼 상황'], ...groups.map(g => [g, g]), ['전체', `전체 ${S.topics.length}`]]
      .map(([g, label]) => `<button type="button" class="chip" data-tile-group="${esc(g)}" aria-pressed="${S.group === g}" data-mob-cnt="${groupCount(g)}">${esc(label)}</button>`).join('');
    $('#tiles').innerHTML = tileList().map(t => {
      const c = topicCount(t.id);
      const leg = (c.prec || 0) + (c.detc || 0) + (c.expc || 0) + (c.decc || 0);
      return `<button class="tile" type="button" data-topic="${esc(t.id)}" aria-pressed="${!!S.topic && S.topic.id === t.id}">
        <span class="ico">${ic(t.icon, 'lg')}</span><b>${esc(t.name)}</b><span class="q">${esc(t.q)}</span>
        <span class="cnt"><span class="ci">자료 <b class="num">${fmtN(leg)}</b></span><span class="ci">의안 <b class="num">${fmtN(c.bill || 0)}</b></span></span></button>`;
    }).join('');
  }

  /* '특정경제범죄법 제3조'처럼 이름에 '제'가 든 법령도 조문 앞에서만 끊는다. 조문이 아닌 근거는 단추로 만들지 않는다 */
  function basisHTML(basis) {
    const m = /^(.+?)\s*(제\d+조(?:의\d+)?)$/.exec(basis || '');
    return m ? `<button type="button" class="b" data-law="${esc(m[1])}" data-art="${esc(m[2])}">${esc(basis)} ${ic('arrow', 'sm')}</button>` : `<span class="s">${esc(basis || '')}</span>`;
  }
  async function openTopic(id, scroll = true) {
    if (!id) return;
    const t = S.topics.find(x => x.id === id);
    if (!t) return;
    S.topic = t;
    if (!tileList().includes(t)) { S.group = t.group || '전체'; renderTiles(); }
    $$('#tiles .tile').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.topic === id)));
    history.replaceState(null, '', '#topic=' + id);
    $('#explorer').innerHTML = L.skel(4);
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
          ${basisHTML(f.basis)}</div>`).join('')}</div>
        <h4 class="h4">이렇게 대응하세요</h4>
        <div class="steps">${t.steps.map((s, i) => `<div class="step"><div class="dot"><b>${i + 1}</b></div><div><h5>${esc(s.t)}</h5><p>${esc(s.d)}</p></div></div>`).join('')}</div>
        <h4 class="h4">근거 조문 <small>조문을 누르면 본문이 열립니다</small></h4>
        <div class="rows">${t.statutes.map(s => `<button class="row" type="button" data-law="${esc(s.law)}" data-art="${esc(s.art)}"><span class="rm"><span class="rt">${esc(s.law)} ${esc(s.art)}</span><span class="rs"><span class="ri">${ic('scroll')}</span>${esc(s.title)}</span></span><span class="rx">${ic('arrow', 'sm')}</span></button>`).join('')}</div>
        <h4 class="h4">이 상황의 판례 <small>제목·요지에 ‘${esc(t.keywords.slice(0, 3).join('·'))}’가 있는 자료</small>
          <a href="cases.html?topic=${esc(t.id)}">전체 ${fmtN(c.prec)}건 보기 ${ic('arrow', 'sm')}</a></h4>
        <div class="plist">${precs.map(L.rowHTML).join('') || `<p class="empty">맞는 판례를 찾지 못했습니다. 전체 목록에서 이어서 찾아보세요.</p>`}</div>
        ${others.length ? `<h4 class="h4">헌재 결정·법령해석·행정심판</h4><div class="plist">${others.map(L.rowHTML).join('')}</div>` : ''}
        ${bills.length ? `<h4 class="h4">국회에서 논의 중인 법안</h4><div class="plist">${bills.map(L.rowHTML).join('')}</div>` : ''}
        ${toolCta(t)}
      </div>
      <aside class="side">
        <div><h4 class="h4">[${esc(t.name)}] 관련 데이터</h4><div class="mini-bars">${bar('판례', c.prec)}${bar('헌재 결정', c.detc)}${bar('법령해석', c.expc)}${bar('행정심판', c.decc)}${bar('국회 의안', c.bill)}</div>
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
        <div class="week">${week.map((w, k) => `<button type="button" data-lesson-day="${k}" aria-current="${w.l === l}"><b>${w.d.getDate()}<small>${['일', '월', '화', '수', '목', '금', '토'][w.d.getDay()]}</small></b><span>${esc(w.l.topic_name || '')}</span></button>`).join('')}</div>
        <p class="src-line">${ic('info')}상황 탐색 ${S.topics.length}개 주제에 대법원 판례를 하루 한 건씩 배정합니다 · 법제처 판결요지</p>
      </div></div>`;
  }

  /* ---------------------------------------------------------------- 이번 주 */
  function renderBrief() {
    const c = S.manifest;
    if (!c) return;
    const t = c.totals;
    const billsWeek = (S.content.week?.bills || 0);
    $('#briefBox').innerHTML = `<div class="home-brief">
      <div><span class="k">보유 자료</span><div class="n num"><span data-roll="${c.sum_lawgo}">0</span></div><span class="s">판례·헌재·해석·행정심판</span></div>
      <div><span class="k">법령 조문</span><div class="n num"><span data-roll="${t.articles}">0</span></div><span class="s">${fmtN(t.statutes)}개 법령 현행 조문</span></div>
      <div><span class="k">국회 의안</span><div class="n num"><span data-roll="${t.bill}">0</span></div><span class="s">22대 국회 생활법안</span></div>
      <div><span class="k">상황별 안내</span><div class="n num"><span data-roll="${(S.topics || []).length}">0</span></div><span class="s">법조문·판례·대응 순서</span></div>
    </div>`;
    L.rollNumbers($('#briefBox'));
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
    ].map(([i, l, n, s]) => `<div><div class="k">${l}</div><div class="n"><span data-roll="${n}">0</span><small>건</small></div><div class="s">${esc(s)}</div></div>`).join('');
    L.rollNumbers($('#statsTop'));
    const tcount = k => (c.topics || []).reduce((a, x) => a + (x.counts[k] || 0), 0);
    $('#menuCards').innerHTML = [
      ['cases.html', 'gavel', '판례·결정·해석', c.sum_lawgo],
      ['statutes.html', 'scroll', '국회 의안·법령', t.articles],
      ['people.html', 'users', '인물·법조인맥', (S.linked.people.items || []).length],
      ['disputes.html', 'shield', '보험·생활분쟁', (S.linked.insu.scenarios || []).length],
      ['tools.html', 'calc', '계산기', 3],
    ].map(([href, icon, title, n]) => `<a href="${href}"><span class="ico">${ic(icon, 'lg')}</span><b>${title}</b><span class="n">자료 <b class="num" data-roll="${n}">0</b></span></a>`).join('');
    L.rollNumbers($('#menuCards'));
  }

  /* ---------------------------------------------------------------- 판례 심층 분석(홈)
   만들어 놓고 어느 화면도 안 읽던 분석 파일(featured·facets·trends)과
   content.json의 briefing·sentencing_news를 홈에 실데이터로 보여 준다.
   불러오지 못하면 index.html의 메뉴 카드가 그대로 남는다. 기준일·표본
   주의는 건수 줄 끝 (i) 뒤에 둔다(가짜 최신성 금지). */
const fmtYears = n => {
  if (!n) return '';
  if (n.life) return '무기징역';
  const y = Number(n.years || 0);
  if (!y) return '';
  const base = y >= 1 ? `${Number.isInteger(y) ? y : y.toFixed(1)}년` : `${Math.round(y * 12)}개월`;
  return n.suspended ? `${base} 집행유예` : base;
};
const fmtMonths = m => {
  const y = Math.floor(m / 12), r = m % 12;
  return y ? (r ? `${y}년 ${r}개월` : `${y}년`) : `${r}개월`;
};
const topOf = obj => Object.entries(obj || {}).sort((a, b) => b[1] - a[1])[0] || null;
async function renderAnalysis() {
  const [meta, featured, facets, trends] = await Promise.all([
    json('data/analysis/meta.json').catch(() => null),
    json('data/analysis/featured.json').catch(() => null),
    json('data/analysis/facets.json').catch(() => null),
    json('data/analysis/trends.json').catch(() => null),
  ]);
  const cards = (featured?.big_changes || []).slice(0, 3);
  if (cards.length) {
    $('#analysisCards').innerHTML = cards.map(c => {
      const nodes = (c.nodes || []).filter(n => n.life || Number(n.years) > 0);
      const hl = (c.nodes || []).map(n => n.hl).find(Boolean) || String(c.title || '').slice(0, 60);
      const seq = (c.nodes || []).length ? c.nodes[c.nodes.length - 1].seq : '';
      return `<a href="cases.html?view=chain${seq ? `&case=${esc(seq)}` : ''}">
        <span>${esc(c.crime || '')}${c.region ? ` · ${esc(c.region)}` : ''}${c.start_year ? ` · ${esc(c.start_year)}년 시작` : ''}</span>
        <b>${esc(hl)}</b>
        <span class="n">${nodes.map(n => `${n.instance}심 <b>${esc(fmtYears(n))}</b>`).join(' → ')} · ${esc(c.case_no || '')}</span></a>`;
    }).join('');
  }
  const cells = [];
  if (facets?.grades && meta) {
    const over10 = Object.entries(facets.grades)
      .filter(([k]) => parseInt(k, 10) >= 10).reduce((a, [, v]) => a + v, 0);
    if (over10) cells.push(['형량 10년 이상', `${fmtN(over10)}<small>건</small>`, `형량 확인 ${fmtN(meta.with_sentence)}건 중`]);
  }
  const topCrime = topOf(facets?.crime);
  if (topCrime && meta) cells.push([`최다 범죄 ${topCrime[0]}`, `${fmtN(topCrime[1])}<small>건</small>`, `구조화 ${fmtN(meta.analysed)}건 중`]);
  const topPlace = topOf(facets?.place);
  if (topPlace) cells.push([`최다 장소 ${topPlace[0]}`, `${fmtN(topPlace[1])}<small>건</small>`, `장소 분류 ${fmtN(Object.values(facets.place).reduce((a, b) => a + (Number(b) || 0), 0))}건 중`]);
  const trend = topCrime && trends?.trends?.[topCrime[0]];
  if (trend) {
    /* 정직 표기 가드: n<10 연대는 빼고, 10~29가 끼면 소표본 참고치로 약화한다. */
    const decades = Object.entries(trend).filter(([, v]) => sampleGuard(v.n).show);
    const first = decades[0], last = decades[decades.length - 1];
    if (first && last && first[0] !== last[0]) {
      const weak = sampleGuard(first[1].n).weak || sampleGuard(last[1].n).weak;
      cells.push([`${topCrime[0]} 형량 중앙값`,
        `${Math.round(first[1].median * 12)}개월 → ${Math.round(last[1].median * 12)}개월${weak ? '*' : ''}`,
        `${first[0]} → ${last[0]} · 표본 n=${fmtN(first[1].n)}→n=${fmtN(last[1].n)}${weak ? ' · 소표본 참고치' : ''}`,
        weak ? 'sample-weak' : '']);
    }
  }
  if (cells.length) {
    const box = $('#analysisInsights');
    box.innerHTML = cells.map(([k, n, sub, cls]) =>
      `<div class="${cls || ''}"><span class="k">${esc(k)}</span><div class="n num">${n}</div><span class="s">${esc(sub)}</span></div>`).join('');
    box.hidden = false;
  }
  const rows = [];
  const brief = S.content.briefing;
  if (brief?.bills?.count) {
    const [from, to] = brief.range || [];
    const md = d => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(d || ''); return m ? `${+m[2]}월 ${+m[3]}일` : ''; };
    const domains = (brief.bills.by_domain || []).slice(0, 2).map(([d, n]) => `${d} ${fmtN(n)}건`).join(' · ');
    /* 의안 총수는 manifest.totals.bill 단일 기준 — briefing의 total_tracked와 섞지 않는다. */
    const billTotal = S.manifest?.totals?.bill;
    rows.push(`<a class="row" href="statutes.html">
      <span class="rm"><span class="rt">${esc(md(from))}–${esc(md(to))} 국회 생활법안 ${fmtN(brief.bills.count)}건</span>
      <span class="rs"><span class="ri">${ic('bill')}</span><span class="tp">${esc(domains)}</span><span>${billTotal ? `추적 중인 의안 ${fmtN(billTotal)}건 중` : '추적 중인 의안 중'}</span></span></span><span class="rx">${ic('arrow', 'sm')}</span></a>`);
  }
  const sn = S.content.sentencing_news;
  const snTop = (sn?.rows || []).slice().sort((a, b) => (b.corroborated || 0) - (a.corroborated || 0))[0];
  if (snTop && snTop.median_months) {
    const snGuard = sampleGuard(snTop.corroborated);
    const [m1, m2] = sn.months || [];
    const ym = m => { const x = /^(\d{4})-(\d{2})$/.exec(m || ''); return x ? `${x[1]}년 ${+x[2]}월` : ''; };
    rows.push(`<a class="row${snGuard.weak ? ' sample-weak' : ''}" href="cases.html?view=sentence">
      <span class="rm"><span class="rt">언론 보도 판결 — ${esc(snTop.charge)} 형량 중앙값 ${snGuard.show ? esc(fmtMonths(snTop.median_months)) + (snGuard.weak ? '*' : '') : '표본 부족'}</span>
      <span class="rs"><span class="ri">${ic('news')}</span><span class="tp">${esc(ym(m1))}–${esc(ym(m2))} 보도</span><span>서로 다른 언론사 2곳 이상 교차확인 n=${fmtN(snTop.corroborated)}건 기준${snGuard.weak ? ' · 소표본 참고치' : ''}</span></span></span><span class="rx">${ic('arrow', 'sm')}</span></a>`);
  }
  if (rows.length) {
    const box = $('#analysisBrief');
    box.innerHTML = rows.join('');
    box.hidden = false;
  }
  if (meta) {
    $('#analysisNote').innerHTML =
      `판결문 전문 ${fmtN(meta.analysed)}건 구조화 · 형량 확인 ${fmtN(meta.with_sentence)}건 · 심급 체인 ${fmtN(meta.chains)}개 · 법조문 연결 ${fmtN(meta.with_statutes)}건` +
      tip(`출처: ${meta.source || '법제처 국가법령정보센터'} · ${dotDate(String(meta.generated_at || '').slice(0, 10))} 기준 · ${meta.note || ''}`, 'tip-d', '분석 기준');
  }
}

function renderNewsStrip() {
    const items = (S.linked.news.items || []).slice(0, 4);
    if (!items.length) { $('#newsStripSection').hidden = true; return; }
    $('#newsStrip').innerHTML = items.map(n => `<a class="row" href="${esc(safeUrl(n.url))}" target="_blank" rel="noopener">
      <span class="rm"><span class="rt">${esc(cleanTitle(n.title))}</span>
      <span class="rs"><span class="ri">${ic('news')}</span><span class="tp">${esc(n.press || '')}</span><span class="num">${esc(dotDate(n.date))}</span></span></span><span class="rx">${ic('ext', 'sm')}</span></a>`).join('');
    $('#newsNotice').textContent = `뉴스보드가 모은 기사 ${fmtN(S.linked.news.pool_size)}건 중 법률 쟁점이 있는 ${fmtN((S.linked.news.items || []).length)}건 · 갱신 ${relTime(S.linked.generated_at)}`;
  }

  /* ---------------------------------------------------------------- 시작 */
  async function boot() {
    L.mountChrome('home');
    document.addEventListener('click', e => {
      const ld = e.target.closest('[data-lesson-day]');
      if (ld) { const w = S.lessonWeek && S.lessonWeek[+ld.dataset.lessonDay]; if (w) renderLesson(w.l); return; }
      const tg = e.target.closest('[data-tile-group]');
      if (tg) { S.group = tg.dataset.tileGroup; renderTiles(); return; }
      const tl = e.target.closest('[data-topic]');
      if (tl) { const id = tl.dataset.topic; if (id) openTopic(id); return; }
      const lw = e.target.closest('[data-law]');
      if (lw) { L.motionOpen(lw, () => openStatute(lw.dataset.law, lw.dataset.art || '')); return; }
      const rs = e.target.closest('[data-retry-statute]');
      if (rs) { L.closeModal(); openStatute(rs.dataset.law, rs.dataset.art || ''); return; }
      if (e.target.closest('[data-retry-boot]')) { location.reload(); return; }
    });
    // 초기 빈 영역에 뼈대를 채운다(§32-6) — 데이터가 오면 각 렌더 함수가 교체한다.
    ['#tiles', '#lessonBox', '#briefBox', '#statsTop', '#newsStrip'].forEach(sel => {
      const el = $(sel); if (el && !el.children.length && !el.textContent.trim()) el.innerHTML = L.skel(3);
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
    S.featured = topics?.featured || 12;
    S.group = '';
    window.addEventListener('hashchange', () => { if (location.hash.startsWith('#topic=')) { L.closeSearch(); openTopic(location.hash.slice(7)); } });
    S.manifest = manifest;
    L.showFreshness(S.manifest);
    S.linked = linked || S.linked;
    S.content = content || {};
    S.concepts = concepts?.concepts || [];
    for (const f of [renderHero, renderDock, renderTiles, renderBrief, renderStats, renderLesson, renderNewsStrip, renderAnalysis]) {
      try { const r = f(); if (r && r.catch) r.catch(e => console.error(f.name, e)); } catch (e) { console.error(f.name, e); }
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
