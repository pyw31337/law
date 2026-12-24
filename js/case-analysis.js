/* 렛츠로 — 판례 심층 분석 (형량 탐색 · 심급 추적 · 다차원 분류 · 세계 범죄 사례)
   데이터는 scripts/build_case_analysis.py 가 만든 정적 JSON 만 읽는다(서버 없음). */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, sampleGuard, dotDate, json } = L;
  const A = {
    meta: null, facets: null, trends: null, global: null,
    view: 'list', grade: 'all', crime: 'all', region: 'all', decade: 'all', place: 'all', target: 'all', detail: 'all', q: '',
    rows: [], loadedCrime: '', chains: null, chainCrime: 'all', chainLoaded: '', trendCrime: '성폭력',
    trendMetric: 'median',
    shown: 30, glShown: 24, detailCache: new Map(), news: null,
  };

  const CRIME_SLUG = {
    '살인': 'murder', '성폭력': 'sex', '상해·폭행': 'assault', '절도·강도': 'theft',
    '사기·횡령·배임': 'fraud', '마약': 'drug', '교통사고': 'traffic', '뇌물·공직': 'corrupt',
    '조세·경제': 'econ', '사이버·명예': 'cyber', '공안·국가': 'security', '과실치사상': 'negligence', '기타': 'etc',
  };
  const GRADE_ORDER = ['20년 이상', '15년 이상', '10년 이상', '5년 이상', '3년 이상', '3년 미만'];
  const INST = { 1: '1심', 2: '2심', 3: '3심' };

  const fmtYears = y => {
    if (!y) return '';
    if (y >= 99) return '무기';
    const n = Math.floor(y);
    const m = Math.round((y - n) * 12);
    return n && m ? `${n}년 ${m}개월` : n ? `${n}년` : `${m}개월`;
  };
  const gradeClass = g => `g-${(GRADE_ORDER.indexOf(g) + 1) || 0}`;
  /* 원문 죄명 나열을 사람이 읽는 제목으로 정리 — 규칙은 law-common 의 것 하나만 쓴다 */
  const cleanTitle = raw => (L.cleanCaseTitle ? L.cleanCaseTitle(raw) : [String(raw || '')]);
  const shortTitle = raw => (L.shortCaseTitle ? L.shortCaseTitle(raw) : String(raw || ''));

  const crimeCls = c => `c-${CRIME_SLUG[c] || 'etc'}`;

  /* 표본 안내 — 전체 판례 중 구조화·형량 확인한 건수만 기준임을 매번 밝힌다.
     meta.json 값을 쓰되, 파일을 못 받으면 건수를 지어내지 않고 안내를 비운다. */
  function sampleNoteHTML() {
    const m = A.meta || {};
    /* meta를 못 받으면 옛 건수를 지어내지 않는다 — 안내 자체를 비운다. */
    if (!m.total_precedents || !m.analysed || !m.with_sentence) return '';
    const total = m.total_precedents;
    const analysed = m.analysed;
    const withSentence = m.with_sentence;
    return `<p class="src-line">${tip(`전체 ${fmtN(total)}건 중 판결문 전문을 받아 구조화한 ${fmtN(analysed)}건, 그중 형량을 확인한 ${fmtN(withSentence)}건 기준의 표본입니다. 판결문에 형량이 없는 사건은 빠집니다.`, 'tip-d', '표본 기준')}</p>`;
  }
  /* 판례 상세 다음 행동 — 범죄에 맞는 계산기가 있을 때만 연결하고, 132는 항상 둔다. */
  const CRIME_TOOL = { '사기·횡령·배임': ['tools.html?crime=fraud_general#sentencing', '사기 양형기준 계산기'], '교통사고': ['tools.html#traffic', '과실비율 계산기'] };
  /* 죄명 분류 → 상황 안내(data/topics.json). 음주운전은 교통사고 분류 안에서 제목·법조문으로 가린다 */
  const CRIME_TOPIC = { '사기·횡령·배임': ['contract-fraud', '계약사기'], '교통사고': ['traffic', '교통사고'], '성폭력': ['sex-crime', '성범죄·불법촬영'], '상해·폭행': ['assault', '폭행·상해'], '사이버·명예': ['defamation', '명예훼손·악플'], '조세·경제': null };
  function topicOf(crime, title, statutes) {
    const text = `${title} ${(statutes || []).map(s => s.law).join(' ')}`;
    if (/음주/.test(title)) return ['drunk-driving', '음주운전'];
    if (/학교\s*폭력|가해\s*학생/.test(text)) return ['school-violence', '학교폭력'];
    if (/스토킹/.test(text)) return ['stalking', '스토킹'];
    if (/가정폭력/.test(text)) return ['domestic-violence', '가정폭력'];
    if (/이혼|재산분할/.test(title)) return ['divorce', '이혼·재산분할'];
    if (/양육비|친권/.test(title)) return ['child-support', '양육비·양육권'];
    if (/임금|퇴직금/.test(title)) return ['wages', '임금체불·퇴직금'];
    if (/해고/.test(title)) return ['dismissal', '부당해고'];
    if (/요양|유족급여|장해급여|휴업급여/.test(title)) return ['industrial-accident', '산업재해'];
    if (/보증금/.test(title)) return ['deposit', '보증금 반환'];
    if (/대여금/.test(title)) return ['loan', '빌려준 돈'];
    if (/상속|유류분/.test(title) && !/세/.test(title)) return ['inheritance', '상속·유류분'];
    if (/세.*(부과|경정|거부)/.test(title)) return ['tax-appeal', '세금 불복'];
    if (/영업정지|과징금|허가취소/.test(title)) return ['admin-disposition', '영업정지·행정처분'];
    return CRIME_TOPIC[crime] || null;
  }
  function nextActionsHTML(crime, topic) {
    const m = CRIME_TOOL[crime || ''];
    return `<div class="an-next"><span>다음 행동</span>${topic ? `<a href="topics.html?id=${topic[0]}">‘${esc(topic[1])}’ 대응 안내</a>` : ''}${m ? `<a href="${m[0]}">${esc(m[1])}</a>` : ''}<a href="tel:132">무료 법률상담 132</a><a href="https://www.klac.or.kr/" target="_blank" rel="noopener">대한법률구조공단</a></div>`;
  }

  /* ------------------------------------------------------------ 뷰 전환 */
  const VIEWS = [['list', '사건 찾기'], ['sentence', '형량'], ['chain', '1·2·3심'], ['facet', '통계'], ['global', '세계 사건']];
  const VIEW_PIC = { list: 'books', sentence: 'cctv', chain: 'steps', facet: 'night', global: 'city' };
  function drawTabs() {
    $('#anTabs').innerHTML = VIEWS.map(([k, label]) =>
      `<button role="tab" type="button" data-view="${k}" aria-selected="${A.view === k}">${label}</button>`).join('');
  }
  function setView(v, push = 100) {
    if (!VIEWS.some(([k]) => k === v)) v = 'list';
    A.view = v;
    drawTabs();
    ['list', 'sentence', 'chain', 'facet', 'global'].forEach(k => {
      const el = document.getElementById(`view${k[0].toUpperCase()}${k.slice(1)}`);
      if (el) el.hidden = k !== v;
    });
    const photo = $('#headPhoto');
    if (photo && photo.dataset.p !== v) { photo.dataset.p = v; photo.innerHTML = L.pic(VIEW_PIC[v], '(max-width:760px) 100vw, 50vw', true); }
    const stats = $('#caseStats'); if (stats) stats.classList.toggle('off', v !== 'facet');
    const head = $('#pageTitle'), desc = $('#pageDesc');
    if (head) {
      if (v === 'list') { head.textContent = '판결 찾기'; }
      if (v === 'sentence') { head.textContent = '형량으로 찾기'; }
      if (v === 'chain') { head.textContent = '1심부터 3심까지'; }
      if (v === 'facet') { head.textContent = '숫자로 보는 판결'; }
      if (v === 'global') { head.textContent = '세계의 범죄와 판결'; }
    }
    if (desc) {
      if (v === 'global') desc.innerHTML = tip('출처: 한국어·영어 위키백과 분류 + 위키데이터 · 요약은 위키백과 CC BY-SA 4.0, 이미지는 위키미디어 공용 파일만 사용', 'tip-d', '세계 사례 출처');
      else desc.textContent = {
        list: '법원 판결과 헌재 결정, 법령해석, 행정심판을 한곳에서 찾습니다.',
        sentence: '실제로 선고된 형량을 기준으로 사건을 찾습니다.',
        chain: '같은 사건의 형량이 재판을 거치며 어떻게 바뀌었는지 봅니다.',
        facet: '범죄, 장소, 대상, 지역과 연대에 따라 형량을 견줍니다.',
      }[v] || '';
      desc.hidden = !desc.innerHTML.trim();
    }
    if (push !== false && !(v === 'list' && !new URLSearchParams(location.search).get('view'))) {
      const qs = new URLSearchParams(location.search);
      if (v === 'list') qs.delete('view'); else qs.set('view', v);
      history.replaceState(null, '', `cases.html${qs.toString() ? `?${qs}` : ''}`);
    }
    if (v === 'sentence') loadSentenceView();
    if (v === 'chain') loadChainView();
    if (v === 'facet') loadFacetView();
    if (v === 'global') loadGlobalView();
  }

  async function ensureMeta() {
    if (A.meta) return;
    const [meta, facets, trends] = await Promise.all([
      json('data/analysis/meta.json').catch(() => null),
      json('data/analysis/facets.json').catch(() => null),
      json('data/analysis/trends.json').catch(() => null),
    ]);
    A.meta = meta; A.facets = facets; A.trends = trends;
  }

  /* ------------------------------------------------------------ 형량 탐색 */
  const DETAIL_CATS = [['all', '세부 전체'], ['성범죄', '성범죄'], ['상해', '상해'], ['폭행', '폭행'], ['치사', '치사'], ['계약', '계약'], ['사기', '사기'], ['절도', '절도'], ['교통', '교통']]; const DETAIL_KEYS = { '성범죄': ['성범죄', '성폭력', '강간', '추행'], '상해': ['상해'], '폭행': ['폭행'], '치사': ['치사', '사망'], '계약': ['계약', '임대차', '보증금', '매매'], '사기': ['사기'], '절도': ['절도'], '교통': ['교통', '음주운전'] }; 
  const pick = (key, label, options) => options.length ? `<select class="sel" data-filter="${key}" aria-label="${label}"><option value="all">${label} 전체</option>${options.map(o => `<option value="${esc(o)}"${A[key] === o ? ' selected' : ''}>${esc(o)}</option>`).join('')}</select>` : '';
  /* 형량 구간은 막대그래프 자체가 단추다. 막대를 누르면 그 구간만 남는다. */
  function gradeChart(f) {
    const g = f.grades || {}, max = Math.max(1, ...Object.values(g));
    return `<div class="gr" role="group" aria-label="형량 구간으로 좁히기">${[...GRADE_ORDER].reverse().map(k =>
      `<button type="button" data-grade="${esc(k)}" aria-pressed="${A.grade === k}"><b class="num">${fmtN(g[k] || 0)}</b><i style="--h:${((g[k] || 0) / max).toFixed(4)}"></i><span>${esc(k)}</span></button>`).join('')}</div>`;
  }
  function filterBar() {
    const f = A.facets || {};
    return `<div class="gr-box"><div class="gr-t"><h2>몇 년을<br>선고받았나</h2><p>막대를 누르면 그 형량의 사건만 보입니다.</p></div>${gradeChart(f)}</div>
      <div class="picks">
        ${pick('crime', '범죄', Object.keys(f.crime || {}))}
        ${pick('detail', '세부 범죄', DETAIL_CATS.slice(1).map(x => x[0]))}
        ${pick('region', '지역', Object.keys(f.region || {}).filter(r => r && r !== '미상'))}
        ${pick('decade', '연대', Object.keys(f.decade || {}).filter(d => d !== '연도 미상'))}
        ${pick('place', '장소', Object.keys(f.place || {}))}
        ${pick('target', '피해자', Object.keys(f.target || {}))}
        <input type="search" class="inp" id="anQ" placeholder="사건명·사건번호" value="${esc(A.q)}" aria-label="분석 목록 검색">
      </div>`;
  }

  async function loadSentenceView() {
    await ensureMeta();
    const box = $('#viewSentence');
    if (!box.dataset.shell) {
      box.innerHTML = `${sampleNoteHTML()}<div id="anFilters"></div>
        <div class="an-meta" id="anMeta"></div>
        <div class="an-list" id="anList"></div>
        <div class="pager" id="anPager"></div>
        <p class="src-line">${ic('info')}<span id="anSrc"></span></p>`;
      box.dataset.shell = '1';
      box.addEventListener('click', onSentenceClick);
      box.addEventListener('change', onFilterChange);
      box.addEventListener('input', e => {
        if (e.target.id === 'anQ') {
          clearTimeout(box._t);
          box._t = setTimeout(() => { A.q = e.target.value; A.shown = 30; drawRows(); }, 220);
        }
      });
    }
    $('#anFilters').innerHTML = filterBar();
    await ensureRows();
    drawRows();
  }

  async function ensureRows() {
    if (A.loadedCrime === A.crime && A.rows.length) return;
    const slug = A.crime === 'all' ? 'all' : (CRIME_SLUG[A.crime] || 'etc');
    const data = await json(`data/analysis/index/${slug}.json`).catch(() => null);
    A.rows = (data && data.rows) || [];
    A.loadedCrime = A.crime;
    A.total = (data && data.total) || A.rows.length;
  }

  const rowCrime = r => r[6];

  function filteredRows() {
    const q = A.q.trim().toLowerCase();
    // 무거운 형부터, 형이 같으면 최근 판결부터
    return A.rows.filter(r => {
      if (A.grade !== 'all' && r[8] !== A.grade) return false;
      if (A.region !== 'all' && r[11] !== A.region) return false;
      if (A.decade !== 'all' && !String(r[4]).startsWith(A.decade.slice(0, 3))) return false;
      if (A.place !== 'all' && !String(r[12]).split(',').includes(A.place)) return false;
      if (A.target !== 'all' && !String(r[13]).split(',').includes(A.target)) return false; if (A.detail !== 'all' && !(DETAIL_KEYS[A.detail] || [A.detail]).some(k => `${r[2]} ${r[6]} ${r[7]}`.includes(k))) return false;
      if (q && !(`${r[2]} ${r[1]} ${r[3]}`.toLowerCase().includes(q))) return false;
      return true;
    }).sort((a, b) => (b[9] || 0) - (a[9] || 0) || String(b[4]).localeCompare(String(a[4])));
  }

  const TAG = r => [r[6], r[10] ? '집행유예' : '', r[16] ? '상급심 있음' : ''].filter(Boolean).join(' · ');
  function drawRows(append = false) {
    const rows = filteredRows();
    const vis = rows.slice(append ? A.drawn : 0, A.shown);
    A.drawn = Math.min(A.shown, rows.length);
    const html = vis.map(r => {
      const [, caseNo, title, court, date, inst, , , grade, years] = r;
      const head = r[18] || shortTitle(title) || title;
      return `<button class="an-row" type="button" data-seq="${esc(r[0])}">
        <span class="an-score ${gradeClass(grade)}"><b>${years >= 99 ? '무기' : years ? esc(fmtYears(years)) : '–'}</b></span>
        <span class="an-main">
          <span class="an-hl">${esc(String(head).replace(/,\s*[123]심[^,]*$/, ''))}</span>
          <span class="an-s"><span>${INST[inst] || ''} ${esc(court)}</span><span class="num">${esc(caseNo)}</span><span class="num">${esc(dotDate(date))}</span></span>
          <span class="an-k">${esc(TAG(r))}</span>
        </span>
        <span class="an-x">${ic('arrow', 'sm')}</span>
      </button>`;
    }).join('');
    const box = $('#anList');
    if (append) box.insertAdjacentHTML('beforeend', html);
    else box.innerHTML = html || '<p class="empty">조건에 맞는 사건이 없습니다. 형량 구간이나 범죄를 바꿔 보세요.</p>';
    $('#anMeta').innerHTML = `<span><b class="num">${fmtN(rows.length)}</b>건</span>
      <span>${A.crime === 'all' ? `형량이 무거운 순서로 ${fmtN(A.rows.length)}건까지 담았습니다` : '무거운 형부터'}</span>`;
    $('#anPager').innerHTML = rows.length > A.shown
      ? `<button type="button" data-an-more>${fmtN(Math.min(30, rows.length - A.shown))}건 더 보기</button>` : '';
    if ($('#anSrc') && A.meta) {
      $('#anSrc').textContent = `법제처 판례 전문 ${fmtN(A.meta.analysed)}건 구조화 · 형량 확인 ${fmtN(A.meta.with_sentence)}건 · 심급 체인 ${fmtN(A.meta.chains)}개 · ${dotDate((A.meta.generated_at || '').slice(0, 10))} 기준`;
    }
  }

  function onFilterChange(e) {
    const key = e.target.dataset.filter;
    if (!key) return;
    A[key] = e.target.value;
    A.shown = 30;
    if (key === 'crime') { ensureRows().then(drawRows); }
    else drawRows();
  }

  function onSentenceClick(e) {
    const g = e.target.closest('[data-grade]');
    if (g) { A.grade = A.grade === g.dataset.grade ? 'all' : g.dataset.grade; A.shown = 30; $('#anFilters').innerHTML = filterBar(); drawRows(); return; }
    if (e.target.closest('[data-an-more]')) { A.shown += 30; drawRows(true); return; }
    const row = e.target.closest('[data-seq]');
    if (row) L.motionOpen(row, () => openCase(row.dataset.seq));
  }

  /* ------------------------------------------------------------ 심급 체인 */
  async function loadChainView() {
    await ensureMeta();
    const box = $('#viewChain');
    if (!box.dataset.shell) {
      const ap = (A.meta || {}).appeal, g = sampleGuard(ap?.total), pc = n => Math.round(n / ap.total * 100);
      box.innerHTML = `${g.show ? `<div class="ap"><h2>1심에서 실형을 받고<br>2심으로 갔더니</h2><ul><li><b>${pc(ap.down)}<small>%</small></b><span>줄었다</span></li><li><b>${pc(ap.same)}<small>%</small></b><span>그대로였다</span></li><li><b>${pc(ap.up)}<small>%</small></b><span>늘었다</span></li></ul><p>2심 결과까지 확인된 ${fmtN(ap.total)}건 기준입니다. 무죄나 집행유예로 바뀐 사건은 뺐고, 피고인이 여럿이면 가장 무거운 형으로 견줬습니다.${g.weak ? ` ${g.label}` : ''}</p></div>` : ''}
      <div class="picks"><h2>형량이 크게 바뀐 사건</h2>
        <select class="sel" data-chain-filter aria-label="범죄"><option value="all">범죄 전체</option>${Object.keys((A.facets || {}).crime || {}).map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('')}</select>
      </div>
      <div class="an-chains" id="chList"></div>
      <div class="pager" id="chPager"></div>
      <div class="an-meta" id="chMeta"></div>`;
      box.dataset.shell = '1';
      box.addEventListener('change', e => {
        if (e.target.dataset.chainFilter !== undefined) { A.chainCrime = e.target.value; A.chainLoaded = ''; drawChains(); }
      });
      box.addEventListener('click', e => {
        if (e.target.closest('[data-ch-more]')) { A.chShown += 20; drawChains(); return; }
        const r = e.target.closest('[data-seq]');
        if (r) L.motionOpen(r, () => openCase(r.dataset.seq));
      });
    }
    drawChains();
  }

  async function drawChains() {
    const slug = A.chainCrime === 'all' ? 'top' : (CRIME_SLUG[A.chainCrime] || 'etc');
    if (A.chainLoaded !== slug) {
      $('#chList').innerHTML = L.skel(4);
      const d = await json(`data/analysis/chains/${slug}.json`).catch(() => null);
      A.chains = (d && d.chains) || [];
      A.chainLoaded = slug; A.chShown = 20;
      A.chainTotal = (d && d.total) || A.chains.length;
    }
    const rows = A.chains;
    $('#chMeta').innerHTML = `<span>${A.chainCrime === 'all' ? `이어진 사건 ${fmtN(A.chainTotal)}개 가운데 형량 변화가 큰 ${fmtN(rows.length)}개` : `사건 ${fmtN(rows.length)}개`}</span><span>${tip('원심판결의 사건번호로 1심·2심·3심을 이었습니다. 형량은 각 심급 주문의 가장 무거운 선고형이라, 피고인이 여럿인 사건은 심급마다 다른 사람의 형일 수 있습니다.', 'tip-d', '심급을 이은 기준')}</span>`;
    const yr = n => n.years >= 99 ? '무기' : n.years ? fmtYears(n.years) : '';
    $('#chList').innerHTML = rows.slice(0, A.chShown).map(c => {
      const head = String(c.hl || `${c.region ? c.region + ' ' : ''}${c.crime} 사건`).replace(/,\s*[123]심.*$/, '');
      return `<article class="cc">
        <div class="cc-h"><h3>${esc(head)}</h3>${c.delta ? `<b class="cc-d${c.delta > 0 ? ' up' : ''}">${c.delta > 0 ? '+' : '−'}${esc(fmtYears(Math.abs(c.delta)))}</b>` : ''}</div>
        <p class="cc-k">${esc(c.crime)} · ${esc(c.case_no)}</p>
        <ol class="cc-r">${c.nodes.map(n => {
          const y = yr(n), d = y && n.instance === 1 ? '' : (n.disposition || []).slice(0, 2).join('·');
          return `<li><button type="button" data-seq="${esc(n.seq)}"><i></i><b${y ? '' : ' class="t"'}>${esc(y || d || '형량 없음')}</b><span>${INST[n.instance] || ''} ${esc((n.court || '').replace('지방법원', '지법').replace('고등법원', '고법'))}</span>${n.suspended ? '<span>집행유예</span>' : y && d ? `<span>${esc(d)}</span>` : ''}</button></li>`;
        }).join('')}</ol>
      </article>`;
    }).join('') || '<p class="empty">심급이 이어진 사건이 아직 없습니다.</p>';
    $('#chPager').innerHTML = rows.length > A.chShown ? `<button type="button" data-ch-more>${fmtN(Math.min(20, rows.length - A.chShown))}개 더 보기</button>` : '';
  }

  /* ------------------------------------------------------------ 분류·추이 */
  async function loadFacetView() {
    await ensureMeta();
    const box = $('#viewFacet');
    if (!A.facets) { box.innerHTML = '<p class="empty">분석 자료를 불러오지 못했습니다.</p>'; return; }
    const f = A.facets;
    const denOf = (obj) => Object.values(obj || {}).reduce((a, b) => a + (Number(b) || 0), 0);
    /* 비중(%)도 통계값 — 분모가 10 미만이면 숨기고, 10~29면 소표본 참고치로 약화한다. */
    const shareOf = (v, obj) => { const den = denOf(obj); const g = sampleGuard(den); return g.show ? `전체의 ${(100 * v / Math.max(1, den)).toFixed(1)}%${g.weak ? ' (소표본 참고치)' : ''}` : '비중 표본 부족'; };
    const bars = (obj, total, cls = '') => {
      const max = Math.max(1, ...Object.values(obj));
      return Object.entries(obj).sort((a, b) => b[1] - a[1]).slice(0, 12).map(([k, v]) =>
        `<li tabindex="0" data-label="${esc(k)}" data-val="${fmtN(v)}" data-den="${fmtN(denOf(obj))}" data-share="${shareOf(v, obj)}"><span class="fb-k">${esc(k)}</span><span class="fb-bar ${cls}"><i style="width:${(v / max) * 100}%"></i></span><b class="num">${fmtN(v)}</b></li>`).join('');
    };
    const den = o => `<span class="an-den">${fmtN(denOf(o))}건 기준</span>`;
    const short = f.grades['3년 미만'] || 0, all = denOf(f.grades);
    const PLACE = { '직장·사무실': 'desk', '병원·의료': 'clinic', '주거지·가정': 'room', '숙박·모텔': 'bed', '공원·야외': 'park', '도로·교차로': 'signal', '학교·스쿨존': 'hall', '술집·유흥': 'wine', '대중교통·역': 'train' };
    const dec = Object.entries(f.decade).filter(([k]) => k !== '연도 미상').sort((x, y) => x[0].localeCompare(y[0])), dmax = Math.max(1, ...dec.map(x => x[1]));
    box.innerHTML = `
      ${sampleGuard(all).show ? `<div class="big1"><b>${Math.round(100 * short / all)}<small>%</small></b><p>형량이 확인된 ${fmtN(all)}건 가운데<br>3년 미만이 선고된 비율입니다.</p></div>` : ''}
      <div class="an-trend">
        <div class="an-trend-h"><h2>형량은 무거워졌을까</h2>
          <div class="an-trend-ctl">
            <select class="sel" data-trend aria-label="범죄 선택">${Object.keys((A.trends || {}).trends || {}).map(c => `<option value="${esc(c)}"${A.trendCrime === c ? ' selected' : ''}>${esc(c)}</option>`).join('')}</select>
            <span class="tk-tab" role="group" aria-label="지표 선택">${[['median', '가운데 형량'], ['over10', '10년 이상'], ['suspended', '집행유예']].map(([v, l]) => `<button type="button" data-metric-badge="${v}" aria-pressed="${A.trendMetric === v}">${l}</button>`).join('')}</span>
          </div>
        </div>
        <div id="trendChart"></div>
        <details class="an-note"><summary>세는 기준</summary><p>1심(없으면 가장 낮은 심급) 주문의 최고 선고형을 사건 1건으로 세었습니다. 가운데 형량은 무기징역과 집행유예를 뺀 실형만으로 계산한 중앙값이고, 그 건수를 n으로 적습니다. 주문에 형량이 없는 사건은 빠집니다. 10건 미만이면 값을 보이지 않고, 10~29건이면 *를 붙여 흐리게 표시합니다.</p></details>
      </div>
      <h2 class="st-h">어디서 벌어졌나 ${den(f.place)}</h2>
      <ul class="pl">${Object.entries(f.place).sort((x, y) => y[1] - x[1]).map(([k, v]) => `<li><button type="button" data-goto-place="${esc(k)}">${L.pic(PLACE[k] || 'city', '(max-width:760px) 46vw, 240px')}<span class="cap"><b>${esc(k)}</b><span class="num">${fmtN(v)}건</span></span></button></li>`).join('')}</ul>
      <div class="an-cards">
        <div><h2 class="st-h">어떤 범죄였나 ${den(f.crime)}</h2><ul class="fb">${bars(f.crime)}</ul></div>
        <div><h2 class="st-h">어느 지역이었나 ${den(f.region)}</h2><ul class="fb">${bars(f.region)}</ul></div>
        <div><h2 class="st-h">누가 피해를 입었나 ${den(f.target)}</h2><ul class="fb">${bars(f.target)}</ul></div>
        <div><h2 class="st-h">교통사고는 왜 났나 ${den(f.traffic || {})}</h2><ul class="fb">${bars(f.traffic || {})}</ul></div>
      </div>
      <h2 class="st-h">언제 판결났나 ${den(f.decade)}</h2>
      <div class="gr flat">${dec.map(([k, v]) => `<div><b class="num">${fmtN(v)}</b><i style="--h:${(v / dmax).toFixed(4)}"></i><span>${esc(k)}</span></div>`).join('')}</div>`;
    drawTrend(A.trendCrime);
    box.addEventListener('change', e => {
      if (e.target.dataset.trend !== undefined) { A.trendCrime = e.target.value; drawTrend(A.trendCrime); }
      if (e.target.dataset.metric !== undefined) { A.trendMetric = e.target.value; drawTrend(A.trendCrime); }
    });
    box.addEventListener('click', e => {
      const mb = e.target.closest('[data-metric-badge]'); if (mb) { A.trendMetric = mb.dataset.metricBadge; box.querySelectorAll('[data-metric-badge]').forEach(x => x.setAttribute('aria-pressed', String(x === mb))); drawTrend(A.trendCrime); return; } const g = e.target.closest('[data-goto-place]');
      if (g) { A.place = g.dataset.gotoPlace; setView('sentence'); scrollTo({ top: 0 }); }
    });
  }


  /* 추세 차트 툴팁: 최근접 지점 찾기 + 크로스헤어 + 호버 점 (meat 패턴).
     포인터 이동·터치 탭·키보드 포커스에서 연대·지표값·n= 을 보여준다. */
  function bindTrendTip(host, svg, tip, keys, values, t, x, y, W, H, label, unit) {
    const showIdx = (i) => {
      if (i < 0 || i >= keys.length) return;
      const k = keys[i], v = values[i], n = t[k].n, g = sampleGuard(n);
      tip.innerHTML = g.show
        ? `<b>${esc(k)}</b><span>${label} ${v}${unit} · ${g.label}</span>`
        : `<b>${esc(k)}</b><span>${g.label} — 값 표시 안 함</span>`;
      tip.hidden = false;
      const r = svg.getBoundingClientRect(), hr = host.getBoundingClientRect();
      const px = (r.left - hr.left) + x(i) * (r.width / W);
      const py = g.show ? (r.top - hr.top) + y(v) * (r.height / H) : r.height - 18;
      tip.style.left = px + 'px'; tip.style.top = py + 'px';
      tip.classList.toggle('is-left', px < 90);
      tip.classList.toggle('is-right', px > hr.width - 90);
      tip.classList.toggle('is-below', py < 56);
      const cross = svg.querySelector('.trend-cross');
      if (cross) { cross.setAttribute('x1', x(i)); cross.setAttribute('x2', x(i)); cross.classList.add('on'); }
      const hd = svg.querySelector('.trend-hover-dot');
      if (hd) { if (g.show) { hd.setAttribute('cx', x(i)); hd.setAttribute('cy', y(v)); hd.classList.add('on'); } else hd.classList.remove('on'); }
      svg.querySelectorAll('.dot').forEach((d, j) => d.classList.toggle('on', j === i));
    };
    const hideTip = () => {
      tip.hidden = true;
      svg.querySelector('.trend-cross')?.classList.remove('on');
      svg.querySelector('.trend-hover-dot')?.classList.remove('on');
      svg.querySelectorAll('.dot').forEach(d => d.classList.remove('on'));
    };
    const idxFromEvent = (e) => {
      const r = svg.getBoundingClientRect();
      const sx = (e.clientX - r.left) / r.width * W;
      let best = 0, bd = Infinity;
      keys.forEach((_, i) => { const d = Math.abs(x(i) - sx); if (d < bd) { bd = d; best = i; } });
      return best;
    };
    svg.addEventListener('pointermove', (e) => showIdx(idxFromEvent(e)));
    svg.addEventListener('pointerdown', (e) => showIdx(idxFromEvent(e)));
    svg.addEventListener('pointerleave', hideTip);
    svg.addEventListener('focusin', (e) => { const d = e.target.closest('.dot'); if (d) showIdx(+d.dataset.i); });
    svg.addEventListener('focusout', hideTip);
    if (!host._trendTipBound) {
      host._trendTipBound = true;
      const clearAll = () => {
        const curTip = host.querySelector('.trend-tip');
        if (curTip) curTip.hidden = true;
        const curSvg = host.querySelector('.trend-svg');
        if (curSvg) {
          curSvg.querySelector('.trend-cross')?.classList.remove('on');
          curSvg.querySelector('.trend-hover-dot')?.classList.remove('on');
          curSvg.querySelectorAll('.dot').forEach(d => d.classList.remove('on'));
        }
      };
      document.addEventListener('pointerdown', (e) => { if (!host.contains(e.target)) clearAll(); });
      document.addEventListener('keydown', (e) => { if (e.key === 'Escape') clearAll(); });
    }
  }

  /* 분포 막대(.fb li) 툴팁: 호버/포커스/터치 탭에서 항목·건수·비중을 보여준다.
     relatedTarget 검사로 막대 안에서 움직일 때 깜빡이지 않게 한다. */
  let fbTipEl = null, fbTipRow = null;
  function fbTipShow(row) {
    if (!fbTipEl) {
      fbTipEl = document.createElement('div');
      fbTipEl.className = 'fb-tip'; fbTipEl.setAttribute('role', 'status'); fbTipEl.hidden = true;
      document.body.appendChild(fbTipEl);
    }
    if (fbTipRow === row && !fbTipEl.hidden) return;
    fbTipEl.innerHTML = `<strong>${esc(row.dataset.label || '')}</strong><span>${esc(row.dataset.val || '')}건 / 분모 ${esc(row.dataset.den || '?')}건 · ${esc(row.dataset.share || '')}</span>`;
    fbTipEl.hidden = false;
    const r = row.getBoundingClientRect();
    const w = fbTipEl.offsetWidth, h = fbTipEl.offsetHeight;
    let left = r.left + r.width / 2, top = r.top - 8;
    fbTipEl.classList.remove('is-left', 'is-right', 'is-below');
    if (top - h < 8) { fbTipEl.classList.add('is-below'); top = r.bottom + 8; }
    if (left - w / 2 < 8) { fbTipEl.classList.add('is-left'); left = 8; }
    else if (left + w / 2 > innerWidth - 8) { fbTipEl.classList.add('is-right'); left = innerWidth - 8; }
    fbTipEl.style.left = left + 'px'; fbTipEl.style.top = top + 'px';
    row.classList.add('is-active'); fbTipRow = row;
  }
  function fbTipHide() {
    if (!fbTipRow) return;
    fbTipRow.classList.remove('is-active'); fbTipRow = null;
    if (fbTipEl) fbTipEl.hidden = true;
  }
  document.addEventListener('pointerover', (e) => {
    const li = e.target.closest?.('.fb li[data-label]');
    if (li) fbTipShow(li);
  });
  document.addEventListener('pointerout', (e) => {
    const li = e.target.closest?.('.fb li[data-label]');
    if (li && !li.contains(e.relatedTarget)) fbTipHide();
  });
  document.addEventListener('pointerdown', (e) => {
    const li = e.target.closest?.('.fb li[data-label]');
    if (li) fbTipShow(li);
    else if (fbTipRow && !fbTipRow.contains(e.target)) fbTipHide();
  });
  document.addEventListener('focusin', (e) => {
    const li = e.target.closest?.('.fb li[data-label]');
    if (li) fbTipShow(li);
  });
  document.addEventListener('focusout', (e) => {
    if (fbTipRow && !fbTipRow.contains(e.relatedTarget)) fbTipHide();
  });

  function drawTrend(crime) {
    const t = ((A.trends || {}).trends || {})[crime] || {};
    const keys = Object.keys(t).sort();
    const host = $('#trendChart');
    if (!host) return;
    if (!keys.length) { host.innerHTML = '<p class="empty">이 범죄는 연대별로 비교할 만큼 형량이 모이지 않았습니다.</p>'; return; }
    const pick = (v) => A.trendMetric === 'over10' ? (v.over10_rate || 0)
      : A.trendMetric === 'suspended' ? (v.suspended_rate || 0) : (v.median || 0);
    const unit = A.trendMetric === 'median' ? '년' : '%';
    const values = keys.map(k => pick(t[k]));
    const guards = keys.map(k => sampleGuard(A.trendMetric === 'median' ? (t[k].finite_n ?? t[k].n) : t[k].n));
    const shownVals = values.filter((_, i) => guards[i].show);
    /* 축척도 표시 가능한 값만으로 잡는다 — 숨긴 값이 차트 모양으로 새지 않게. */
    const max = A.trendMetric === 'median'
      ? Math.max(1, ...shownVals.map(v => Math.min(40, v)))
      : Math.max(10, Math.ceil(Math.max(0, ...shownVals) / 10) * 10);
    const W = Math.max(280, Math.floor(host.clientWidth || 720)), H = 330, P = 44;
    const x = i => P + (i * (W - P * 2)) / Math.max(1, keys.length - 1);
    const y = v => H - P - ((A.trendMetric === 'median' ? Math.min(40, v) : v) / max) * (H - P * 2);
    /* n<10 구간은 선을 끊는다 — 점 위치로도 값을 드러내지 않는다. */
    const segs = []; let runPts = [];
    keys.forEach((k, i) => { if (guards[i].show) runPts.push(`${x(i)},${y(values[i])}`); else { if (runPts.length > 1) segs.push(runPts); runPts = []; } });
    if (runPts.length > 1) segs.push(runPts);
    const label = A.trendMetric === 'median' ? '중앙값' : A.trendMetric === 'over10' ? '10년 이상 비율' : '집행유예 비율';
    host.innerHTML = `<svg viewBox="0 0 ${W} ${H}" class="trend-svg" role="img" aria-label="${esc(crime)} 연대별 ${label}">
      ${[0, .5, 1].map(f => `<line x1="${P}" x2="${W - P}" y1="${y(max * f)}" y2="${y(max * f)}" class="grid"/><text x="${P - 6}" y="${y(max * f) + 4}" class="ax" text-anchor="end">${Math.round(max * f)}${unit}</text>`).join('')}
      ${segs.map(s => `<polyline points="${s.join(' ')}" class="line" pathLength="1"/>`).join('')}<line class="trend-cross" x1="0" y1="${P}" x2="0" y2="${H - P}"/><circle class="trend-hover-dot" r="6" cx="0" cy="0"/>
      ${keys.map((k, i) => { const g = guards[i];
        const axis = `<text x="${x(i)}" y="${H - 18}" class="ax" text-anchor="middle">${esc(k.replace('년대', ''))}</text><text x="${x(i)}" y="${H - 2}" class="ax n" text-anchor="middle">n=${fmtN(g.n)}</text>`;
        if (!g.show) return `<text x="${x(i)}" y="${H - 52}" class="val hidden-sample" text-anchor="middle">표본 부족</text>${axis}`;
        const weak = g.weak ? ' weak-sample' : '';
        return `<circle cx="${x(i)}" cy="${y(values[i])}" r="4.5" class="dot${weak}" tabindex="0" data-i="${i}" style="--i:${i}"><title>${esc(k)} · ${label} ${values[i]}${unit} · ${g.label}</title></circle><circle cx="${x(i)}" cy="${y(values[i])}" r="12" class="dot-hit" data-i="${i}"/>`
          + (keys.length > 6 && i % 2 ? '' : `<text x="${x(i)}" y="${y(values[i]) - 11}" class="val${weak}" text-anchor="middle">${values[i]}${unit}${g.weak ? '*' : ''}</text>`)
          + axis; }).join('')}
    </svg><div class="trend-tip" hidden></div>`;
    bindTrendTip(host, host.querySelector('.trend-svg'), host.querySelector('.trend-tip'), keys, values, t, x, y, W, H, label, unit);
  }

  /* ------------------------------------------------------------ 세계 범죄 */
  async function loadGlobalView() {
    const box = $('#viewGlobal');
    if (A.global) { drawGlobal(); return; }
    box.innerHTML = L.skel(4);
    A.global = await json('data/analysis/global_crimes.json').catch(() => null);
    drawGlobal();
  }
  function drawGlobal() {
    const box = $('#viewGlobal');
    const d = A.global;
    if (!d || !d.items) { box.innerHTML = '<p class="empty">자료를 불러오지 못했습니다.</p>'; return; }
    const items = d.items.slice().sort((a, b) => String(b.year || '').localeCompare(String(a.year || '')));
    box.innerHTML = `<div class="gl">${items.slice(0, A.glShown).map(it => `<a href="${esc(it.wikipedia)}" target="_blank" rel="noopener">
        <b class="num">${esc(it.year || '–')}</b>
        <span class="gl-m"><span class="gl-t">${esc(it.ko_label || it.title)}</span>${it.country ? `<span class="gl-c">${esc(it.country)}</span>` : ''}<span class="gl-s">${esc(it.summary)}</span></span>
        ${it.image ? `<img src="${esc(it.image.replace('/60px-', '/330px-'))}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">` : ''}
      </a>`).join('')}</div>
      <div class="pager">${items.length > A.glShown ? `<button type="button" data-gl-more>${fmtN(Math.min(24, items.length - A.glShown))}건 더 보기</button>` : ''}</div>`;
    L.rollNumbers(box);
  }

  /* ------------------------------------------------------------ 사건 상세 */
  async function openCase(seq) {
    const block = String(Math.floor(Number(seq) / 1000));
    let detail = A.detailCache.get(block);
    if (!detail) {
      L.openModal(`<div class="mb-in">${L.skel(3)}</div>`);
      detail = await json(`data/analysis/detail/${block}.json`).catch(() => ({}));
      A.detailCache.set(block, detail);
    }
    const d = detail && detail[seq];
    if (!d) { L.openModal(`<div class="mb-in"><h3 id="mTitle">상세 분석이 없습니다</h3><p class="mbody">이 사건은 아직 판결문 전문을 받아 구조화하지 못했습니다. 국가법령정보센터 원문에서 확인하세요.</p><div class="mact"><a class="btn pri" href="https://www.law.go.kr/LSW/precInfoP.do?precSeq=${esc(seq)}" target="_blank" rel="noopener">공식 원문 ${ic('ext', 'sm')}</a></div>${nextActionsHTML('')}</div>`); return; }
    const title = d.title || '사건';
    const court = d.court || '';
    const caseNo = d.case_no || '';
    const date = d.date || '';
    const inst = d.instance || 0;
    const years = d.years || 0;
    const susp = d.suspended || 0;
    const crime = d.crime || '';
    const places = d.places || [];
    const targets = d.targets || [];
    const region = d.region || '';
    const grade = d.grade || '';
    const s = d.statutes || [];
    const persons = d.persons || {};
    const civil = d.kind === 'civil';   // 민사·행정·가사: 처벌·검사·형량 항목을 보이지 않는다
    const roleNames = (arr, role) => (arr && arr.length) ? `<li><span>${role}</span><b>${arr.map(esc).join(' · ')}</b></li>` : '';
    const news = d.news || [];
    const newsQ = `${caseNo} 판결`;
    const searchUrl = (base) => base + encodeURIComponent(newsQ);
    L.openModal(`<div class="mb-in an-modal">
      <div class="mk"><span>${crime || '판례 분석'}</span><span>${INST[inst] || ''}</span>${region ? `<span>${esc(region)}</span>` : ''}</div>
      <h3 id="mTitle">${esc(d.hl || shortTitle(title) || title)}</h3>
      ${d.sm ? `<p class="an-sm">${esc(d.sm)}</p>` : ''}
      <p class="an-raw">${civil ? '사건명' : '원문 죄명'} · ${esc(shortTitle(title) || title)}</p>
      <div class="mm">${court ? `<span>${esc(court)}</span>` : ''}${caseNo ? `<span class="num">${esc(caseNo)}</span>` : ''}${date ? `<span class="num">${esc(dotDate(date))}</span>` : ''}</div>

      ${civil ? `<div class="cf-big"><b>${esc(d.result || '결과는 주문에서 확인')}</b></div>` : `<div class="cf-big"><b>${years >= 99 ? '무기징역' : years ? fmtYears(years) : '주문에 형량 없음'}</b><span>${susp ? '집행유예' : years ? '실형' : ''}</span></div>`}
      ${d.order ? `<p class="an-order">${esc(d.order)}</p>` : ''}
      ${(d.appeal && d.appeal.case_no) ? `<p class="an-appeal">원심 ${esc(d.appeal.court || '')} ${esc(dotDate(d.appeal.date || ''))} <span class="num">${esc(d.appeal.case_no)}</span></p>` : ''}

      ${places.length || targets.length ? `<div class="an-tags big">${places.map(p => `<span class="an-tag">${esc(p)}</span>`).join('')}${targets.map(t => `<span class="an-tag target">${esc(t)}</span>`).join('')}</div>` : ''}

      ${(d.instance_sentences || []).length ? `<div class="an-block"><h4>판결문에 나온 다른 심급의 형량</h4><ul class="an-sents">${d.instance_sentences.map(x => `<li><span>${INST[x.instance] || ''}</span><b>${x.life ? '무기' : fmtYears(x.years)}</b><em>판결문 본문에 나온 언급</em></li>`).join('')}</ul></div>` : ''}

      ${s.length ? `<div class="an-block"><h4>이 사건에 적용된 법조문</h4><div class="an-laws">${s.map(x => x.law_id ? `<a href="statutes.html?law=${encodeURIComponent(x.law_id)}&art=${x.article}${x.sub ? `-${x.sub}` : ''}" target="_blank" rel="noopener">${esc(x.law)} 제${x.article}조${x.sub ? `의${x.sub}` : ''}</a>` : `<span>${esc(x.law)} 제${x.article}조${x.sub ? `의${x.sub}` : ''}</span>`).join('')}</div>${s.some(x => x.past) ? `<p class="an-note">${ic('info')} 링크는 현행 조문입니다. 판결 당시 조문과 다를 수 있습니다.</p>` : ''}</div>` : ''}

      ${(persons.judges || []).length || (persons.prosecutors || []).length || (persons.counsel || []).length ? `<div class="an-block"><h4>이 사건을 맡은 사람들</h4><ul class="an-people">${roleNames(persons.judges, '재판부')}${roleNames(persons.prosecutors, '검사')}${roleNames(persons.counsel, '변호인')}</ul></div>` : ''}

      <div class="an-block"><h4>뉴스 보도</h4>
        ${news.length ? `<ul class="an-news">${news.map(n => `<li><a href="${esc(n.u)}" target="_blank" rel="noopener"><b>${esc(n.t)}</b><span>${esc(n.s || '')} ${esc(n.d || '')}</span></a></li>`).join('')}</ul>`
          : `<p class="an-note">${ic('info')} 이 사건번호로 걸린 보도를 아직 찾지 못했습니다. 아래에서 직접 찾아볼 수 있습니다.</p>`}
        <div class="an-search"><a href="${esc(searchUrl('https://news.google.com/search?q='))}" target="_blank" rel="noopener">구글 뉴스에서 찾기</a><a href="${esc(searchUrl('https://search.naver.com/search.naver?where=news&query='))}" target="_blank" rel="noopener">네이버 뉴스에서 찾기</a></div>
      </div>

      <div class="mact"><a class="btn pri" href="https://www.law.go.kr/LSW/precInfoP.do?precSeq=${esc(seq)}" target="_blank" rel="noopener">판결문 원문 ${ic('ext', 'sm')}</a>
      <button class="btn line" type="button" data-copy="#item=prec:${esc(seq)}">${ic('link', 'sm')}링크 복사</button></div>
      ${nextActionsHTML(crime, topicOf(crime, `${title} ${d.hl || ''}`, s))}
      <p class="mfoot">${ic('info')}법률 자문이 아닙니다 ${tip('주문·인물·법조문은 판결문 전문에서 자동 추출했습니다', 'tip-d', '분석 방법')}</p>
    </div>`);
  }

  /* ------------------------------------------------------------ 시작 */
  function boot() {
    const params = new URLSearchParams(location.search);
    drawTabs();
    document.addEventListener('click', e => {
      if (e.target.closest('[data-gl-more]')) { A.glShown += 24; drawGlobal(); return; }
      const b = e.target.closest('[data-view]');
      if (b && b.closest('#anTabs')) setView(b.dataset.view);
    });
    const v = params.get('view');
    if (v && v !== 'list') setView(v);
    else setView('list', false);
    const c = params.get('case');
    if (c) setTimeout(() => openCase(c), 400);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
