/* 렛츠로 — 역대 법안·특별법 원장 (bills.html)
   데이터: data/laws_ledger_summary.json · data/laws/alerts_light.json ·
           data/laws/core.json(부동산·특별법·최근 2년) · data/laws/p<대수>.json · data/laws/detail.json */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, dotDate, json, hasText } = L;

  /* 개정이유 머리말(◇ 개정이유 …)을 걷고, 중간에 끊긴 글에는 말줄임을 붙인다 */
  const plainSum = t => { const x = String(t || '').replace(/^\[[^\]]*\]\s*/, '').replace(/^◇\s*[^가-힣]*(제정|개정)이유( 및 주요내용)?\s*/, '').trim(); return !x || /[.다]$/.test(x) ? x : `${x}…`; };
  const STATUS_LABEL = ['계류', '가결·공포 대기', '공포·시행', '종료(폐기·철회)'];
  const S = {
    summary: null, core: null, recent: null, age: null, detail: null, detailPromise: null,
    scope: 'recent', q: '', ageF: 'all', gov: 'all', ministry: 'all', reCat: 'all', status: 'all',
    shown: 30, rows: [], loading: false,
  };

  const rowName = r => r[1] || '';
  const rowStatus = r => STATUS_LABEL[r[10]] || '계류';

  /* 법안이 지나는 네 정거장. 지난 곳까지 선을 채우고, 끝난 법안은 멈춘 곳에 표시한다. */
  function routeHTML(r) {
    const [, , propose, proc, procDt, promDt, , , , , code, , eff] = r;
    const today = new Date().toISOString().slice(0, 10);
    const at = promDt ? (eff && eff <= today ? 3 : 2) : procDt && code !== 3 ? 1 : 0;
    const dead = code === 3;
    const names = ['발의', dead ? (proc || '종료') : '본회의', '공포', '시행'];
    const text = dead ? `${proc || '종료'}${procDt ? ` ${dotDate(procDt)}` : ''}` : ['심사 중', '본회의 통과', eff && eff > today ? `${dotDate(eff)} 시행 예정` : '공포됨', '시행 중'][at];
    return `<span class="br${dead ? ' dead' : ''}" aria-hidden="true">${names.map((n, i) => `<i class="${dead ? (i < 2 ? 'on' : '') : i <= at ? 'on' : ''}${i === (dead ? 1 : at) ? ' at' : ''}"></i>`).join('')}</span><span class="br-t">${esc(text)}</span>`;
  }
  function chipHTML(r) {
    const [no, name, propose, , procDt, promDt, gov, ministry, reCat, special] = r;
    /* '소관부처 확인 불가' 같은 안내성 결측 문구는 배지로 내보내지 않는다 — 부처를 모르면 정부 표시로 대신한다. */
    const org = hasText(ministry) ? ministry : (hasText(gov) ? gov : '');
    return `<button class="row rw lrow" type="button" role="listitem" data-no="${esc(no)}">
      ${L.bigDate(promDt || procDt || propose)}
      <span class="rm"><span class="rt">${esc(name)}</span>
        <span class="rs">${[reCat, special ? '특별법' : '', org].filter(Boolean).map(x => `<span>${esc(x)}</span>`).join('')}<span class="num">${esc(no)}</span></span></span>
      <span class="br-w">${routeHTML(r)}</span>
    </button>`;
  }

  function draw() {
    const rows = S.rows;
    const shown = rows.slice(0, S.shown);
    $('#ledgerList').innerHTML = shown.length ? shown.map(chipHTML).join('')
      : '<p class="empty">조건에 맞는 법안이 없습니다. 검색어나 필터를 바꿔 보세요.</p>';
    const src = S.ageF !== 'all' ? `제${S.ageF}대 국회` : (/^(recent|promulgated)$/.test(S.scope) ? '최근 1년 남짓' : S.scope === 'all' ? '부동산·특별법과 최근 2년 법안' : '제10대 국회부터');
    $('#ledgerMeta').innerHTML = `<span><b class="num">${fmtN(rows.length)}</b>건${src ? ` · ${esc(src)}` : ''}</span><span>${tip('출처: 열린국회정보 의안 통합검색·의안 통합정보, 국가법령정보센터 공개 법령 화면', 'tip-d', '원장 출처')}</span>`;
    $('#ledgerPager').innerHTML = rows.length > S.shown
      ? `<button type="button" data-more>${fmtN(Math.min(30, rows.length - S.shown))}건 더 보기</button>` : '';
  }

  /* 분류 단추의 건수 — 받은 원장에서 센다(없으면 표시하지 않음). */
  function syncScopeCounts() {
    const core = S.core, recent = S.recent;
    const counts = {
      recent: recent ? recent.length : null,
      re: core ? core.filter(r => r[8]).length : null,
      special: core ? core.filter(r => r[9]).length : null,
      promulgated: recent ? recent.filter(r => r[10] === 2).length : null,
      all: core ? core.length : null,
    };
    document.querySelectorAll('#scopeTabs [data-scope]').forEach(b => {
      const n = counts[b.dataset.scope];
      if (n != null) b.querySelector('b').textContent = fmtN(n);
    });
  }
  let scopeCountsLoading = false;
  async function ensureScopeCounts() {
    if (scopeCountsLoading || (S.core && S.recent)) { syncScopeCounts(); return; }
    scopeCountsLoading = true;
    try { await Promise.all([
      S.core ? null : json('data/laws/core.json').then(d => { if (!S.core) S.core = d.rows || []; }).catch(() => {}),
      S.recent ? null : json('data/laws/recent.json').then(d => { if (!S.recent) S.recent = d.rows || []; }).catch(() => {}),
    ]); } catch (e) { /* 건수는 선택 사항 */ }
    scopeCountsLoading = false;
    syncScopeCounts();
  }

  function apply() {
    ensureScopeCounts();
    let rows = S.ageF !== 'all' ? (S.age || [])
      : (/^(recent|promulgated)$/.test(S.scope) ? (S.recent || []) : (S.core || []));
    if (S.scope === 're') rows = rows.filter(r => r[8]);
    else if (S.scope === 'special') rows = rows.filter(r => r[9]);
    else if (S.scope === 'promulgated') rows = rows.filter(r => r[10] === 2);
    if (S.gov !== 'all') rows = rows.filter(r => r[6] === S.gov);
    if (S.ministry !== 'all') rows = rows.filter(r => r[7] === S.ministry);
    if (S.reCat !== 'all') rows = rows.filter(r => r[8] === S.reCat);
    if (S.status !== 'all') rows = rows.filter(r => String(r[10]) === S.status);
    if (S.q) {
      const words = S.q.toLowerCase().split(/\s+/).filter(Boolean);
      rows = rows.filter(r => {
        const hay = `${r[1]} ${r[11] || ''}`.toLowerCase();
        return words.every(w => hay.includes(w));
      });
    }
    S.rows = rows; S.shown = 30; draw();
  }

  async function ensureCore() {
    if (S.core) return;
    S.loading = true;
    $('#ledgerMeta').innerHTML = '<span>법안을 불러오는 중…</span>';
    S.core = (await json('data/laws/core.json')).rows || [];
    S.loading = false;
  }

  async function ensureRecent() {
    if (S.recent) return;
    S.recent = (await json('data/laws/recent.json')).rows || [];
  }

  async function ensureAge(age) {
    if (S.age && S.ageAge === age) return;
    S.age = (await json(`data/laws/p${age}.json`)).rows || [];
    S.ageAge = age;
  }

  async function ensureDetail(no) {
    const digit = String(no).slice(-1);
    S.detailShards = S.detailShards || {};
    if (S.detailShards[digit]) return S.detailShards[digit];
    const data = await json(`data/laws/detail/${digit}.json`);
    S.detailShards[digit] = data.bills || {};
    return S.detailShards[digit];
  }

  /* --------------------------------------------------------- 상세 모달 */
  function stepHTML(label, date, cls) {
    return `<li class="${cls || ''}"><b>${esc(label)}</b><span class="num">${date ? esc(dotDate(date)) : '–'}</span></li>`;
  }

  const numField = (d, keys) => { for (const k of keys) { const v = d && d[k]; if (v !== '' && v != null && Number.isFinite(Number(v))) return Number(v); } return null; }; function voteInfo(d) { const yes = numField(d, ['vote_yes', 'yes', '찬성', 'agree']); const no = numField(d, ['vote_no', 'no_vote', '반대', 'disagree']); const abs = numField(d, ['vote_abstain', 'abstain', '기권']); const total = numField(d, ['vote_total', 'votes_total', '재석', 'total_votes']); if (yes == null && no == null && abs == null) return null; const cast = (yes || 0) + (no || 0) + (abs || 0); const denom = total || cast; return { yes: yes || 0, no: no || 0, abs: abs || 0, cast, total: denom, rate: denom ? ((yes || 0) / denom * 100) : null }; } function daysBetween(a, b) { const x = Date.parse(a); const y = Date.parse(b); return Number.isFinite(x) && Number.isFinite(y) ? Math.round((y - x) / 86400000) : null; } function detailBody(d, fallback) {
    const name = d ? d.name : (fallback ? fallback[1] : '법안');
    const status = d ? d.status : (fallback ? rowStatus(fallback) : '');
    const billNo = d ? d.no : (fallback ? fallback[0] : '');
    const link = d && d.link ? d.link : '';
    const govRaw = d ? d.government : (fallback ? fallback[6] : '');
    const ministryRaw = d ? d.ministry : (fallback ? fallback[7] : '');
    const gov = hasText(govRaw) ? govRaw : '';
    const ministry = hasText(ministryRaw) ? ministryRaw : '';
    const effective = d ? d.effective_dt : (fallback && fallback[12]);
    const promLaw = d ? d.prom_law : (fallback && fallback[11]);
    const reCat = d ? d.re_category : (fallback && fallback[8]);
    const special = d ? d.is_special_law : (fallback && fallback[9] === 1);

    const dead = /폐기|철회|부결/.test((d && d.proc_result) || '');
    const step = (label, date) => stepHTML(label, date, date ? 'on' : 'muted');
    const timeline = `<ol class="bt" data-lds-swipe-lock>
      ${step('발의', d && d.propose_dt)}
      ${d && (d.committee_dt || d.committee_proc_dt) ? step('위원회', d.committee_proc_dt || d.committee_dt) : ''}
      ${step((d && d.proc_result) || '본회의', d && d.proc_dt)}
      ${dead ? '' : step('공포', d && d.prom_dt) + step('시행', effective)}
    </ol>`;

    const own = !!(d && d.effective_dt);
    const summaryBlock = d && d.summary ? `
      <section class="mb-sec">
        <h4>무엇이 바뀌나</h4>
        <p class="mb-sum">${esc(plainSum(d.summary))}</p>
        <p class="mb-src">${tip(own
          ? '국가법령정보센터 제정·개정이유에서 확인한 문장입니다. 이 법안이 공포된 법률(법률 제' + (d.prom_no || '') + '호)과 같은 판본입니다.'
          : '이 법안이 다루는 법령의 현행 판본' + (d.statute_prom_no ? '(법률 제' + d.statute_prom_no + '호' + (d.statute_effective_dt ? ', ' + d.statute_effective_dt + ' 시행' : '') + ')' : '') + '의 제정·개정이유입니다. 이 법안의 발의 시점과 다를 수 있습니다.',
          'tip-d', '요약 출처')} <a href="https://www.law.go.kr/법령/${encodeURIComponent(promLaw || name)}" target="_blank" rel="noopener">국가법령정보센터 원문 ${ic('ext', 'sm')}</a></p>
      </section>` : `
      <section class="mb-sec">
        <h4>무엇이 바뀌나</h4>
        <p class="mb-sum">${esc([gov, ministry, status].filter(hasText).join(' · '))}${[gov, ministry, status].some(hasText) ? ' · ' : ''}제안 이유는 아직 모으지 못했습니다. 의안 원문에서 확인해 주세요.</p>
      </section>`;

    const penaltyBlock = d && d.penalty && d.penalty.length ? `
      <section class="mb-sec">
        <h4>어기면 받는 처벌 <span class="mb-n">${fmtN(d.penalty.length)}개 조문</span></h4>
        <ul class="pen">${d.penalty.map(p => `<li><b>${esc(p['조문'] || p['조'] || '')}</b><span>${esc(p['요지'] || '')}</span></li>`).join('')}</ul>
        <p class="mb-src">징역·벌금·과태료가 나오는 조문만 추렸습니다.</p>
      </section>` : '';

    const graceGap = d ? daysBetween(d.prom_dt, effective) : null; const graceBlock = ` <section class="mb-sec"> <h4>언제부터 적용되나</h4> ${effective ? `<p class="mb-sum">${esc(effective)} 시행${graceGap != null && graceGap >= 0 ? ` — 공포 후 ${fmtN(graceGap)}일 뒤입니다.` : ''}</p>` : `<p class="mb-sum muted">${d && d.prom_dt ? '공포됐지만 시행일은 아직 확인하지 못했습니다. 부칙 원문으로 확인하세요.' : '아직 시행 단계가 아닙니다.'}</p>`} ${d && d.grace && d.grace.length ? `<ul class="grace">${d.grace.map(g => `<li>${esc(g)}</li>`).join('')}</ul>` : ''} </section>`;  

    const caseBlock = d && d.cases && d.cases.length ? `
      <section class="mb-sec">
        <h4>이 법이 쓰인 판결 <span class="mb-n">${fmtN(d.case_count || d.cases.length)}건 중 ${d.cases.length}건</span></h4>
        <ul class="cases">${d.cases.map(c => `<li><a href="${esc(c.url)}" target="_blank" rel="noopener"><b>${esc(c.title || c.case_no)}</b><span>${esc(c.court || '')} ${esc(c.decided || '')} · ${esc(c.case_no)}</span></a></li>`).join('')}</ul>
      </section>` : '';

    const vote = voteInfo(d); const voteText = vote ? `찬성 ${fmtN(vote.yes)} · 반대 ${fmtN(vote.no)} · 기권 ${fmtN(vote.abs)}${vote.rate != null ? ` · 가결율 ${vote.rate.toFixed(1)}% (재석 ${fmtN(vote.total)}명 기준)` : ''}` : (d && /가결|부결/.test(d.proc_result || '') ? '찬성·반대·기권 수 미수집 — 의안 원문에서 확인' : '본회의 표결 전이거나 해당 없음'); 
    const kv = [
      ['발의한 곳', d && d.proposer && `${d.proposer}${d.proposer_kind && d.proposer_kind !== d.proposer ? ` (${d.proposer_kind})` : ''}`],
      ['맡은 위원회', d && d.committee], ['표결', /가결|부결/.test((d && d.proc_result) || '') ? voteText : ''],
      ['소관부처', ministry], ['당시 장관', d && d.minister], ['정부', gov],
      ['공포된 법', promLaw && `${promLaw}${d && d.prom_no ? ` (법률 제${d.prom_no}호)` : ''}`], ['의안번호', billNo],
    ].filter(x => hasText(x[1]));
    const people = `<section class="mb-sec"><h4>법안 정보</h4><dl class="kv">${kv.map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl></section>`;

    return `<div class="mb-in">
      <div class="mm"><span class="tag-c">${esc(status || '법안')}</span>${reCat ? `<span class="tag-c">${esc(reCat)}</span>` : ''}${special ? '<span class="tag-c">특별법</span>' : ''}</div>
      <h2 id="mTitle">${esc(name)}</h2>
      ${timeline}
      ${vote && vote.total ? `<section class="mb-sec"><h4>본회의 표결</h4><div class="vote-bar" aria-hidden="true"><i class="yes" style="width:${(vote.yes / vote.total * 100).toFixed(1)}%"></i><i class="no" style="width:${(vote.no / vote.total * 100).toFixed(1)}%"></i><i class="abs" style="width:${(vote.abs / vote.total * 100).toFixed(1)}%"></i></div><p class="mb-src">${esc(voteText)}</p></section>` : ''}
      ${summaryBlock}
      ${graceBlock}
      ${penaltyBlock}
      ${caseBlock}
      ${people}
      <div class="mb-actions">
        ${L.likeBtn('bill:' + billNo, { title: name, subtitle: status || '국회 의안', url: location.origin + location.pathname + `#no=${encodeURIComponent(billNo)}` })}
        ${link ? `<a class="btn line sm" href="${esc(link)}" target="_blank" rel="noopener">의안 원문 ${ic('ext', 'sm')}</a>` : ''}
        <a class="btn line sm" href="https://www.law.go.kr/LSW/lsSc.do?query=${encodeURIComponent(promLaw || name)}" target="_blank" rel="noopener">국가법령정보 ${ic('ext', 'sm')}</a>
      </div>
    </div>`;
  }

  function fromCompact(r) {
    if (!r) return null;
    return { no: r[0], name: r[1], propose_dt: r[2], proc_result: r[3], proc_dt: r[4], prom_dt: r[5],
      government: r[6], ministry: r[7], re_category: r[8], is_special_law: r[9] === 1,
      status: STATUS_LABEL[r[10]] || '계류', prom_law: r[11], effective_dt: r[12],
      statute_status: '', summary: '', grace: [], penalty: [], cases: [], case_count: '',
      minister: '', minister_note: '장관 재임기록 범위 밖 — 확인 불가', proposer: '', proposer_kind: '' };
  }

  function findRow(no) {
    for (const rows of [S.rows, S.age, S.core, S.recent]) {
      const row = (rows || []).find(r => String(r[0]) === String(no));
      if (row) return row;
    }
    return null;
  }

  async function openBill(no) {
    let fallback = findRow(no);
    L.openModal(`<div class="mb-in"><div class="mm"><span class="tag-c">불러오는 중</span></div><h2 id="mTitle">${esc(fallback ? fallback[1] : '법안')}</h2>${L.skel(3)}</div>`, `#no=${encodeURIComponent(no)}`);
    let d = null;
    try { d = (await ensureDetail(no))[no] || null; } catch (e) { d = null; }
    if (!d && !fallback) {
      const age = Number(String(no).slice(0, 2));
      if ((S.summary.ages || []).some(a => Number(a.age) === age)) {
        try {
          const rows = (await json('data/laws/p' + age + '.json')).rows || [];
          fallback = rows.find(r => String(r[0]) === String(no)) || null;
        } catch (e) { fallback = null; }
      }
    }
    if (!d) d = fromCompact(fallback);
    if (!d && !fallback) {
      L.openModal('<div class="mb-in"><h2 id="mTitle">법안을 찾지 못했습니다</h2><p class="mb-sum muted">목록에서 다시 골라 주세요.</p></div>', '#');
      return;
    }
    let html;
    try {
      html = detailBody(d, fallback);
    } catch (err) {
      html = `<div class="mb-in"><h2 id="mTitle">${esc((d && d.name) || '법안')}</h2><p class="mb-sum muted">상세를 그리는 중 문제가 있었습니다: ${esc(String(err && err.message || err))}</p></div>`;
    }
    L.openModal(html, `#no=${encodeURIComponent(no)}`);
    document.removeEventListener('keydown', escClose);
    document.addEventListener('keydown', escClose);
  }

  function escClose(e) { if (e.key === 'Escape') { L.closeModal(); document.removeEventListener('keydown', escClose); } }

  /* --------------------------------------------------------- 필터 UI */
  function fillSelects() {
    const ages = (S.summary.ages || []).map(a => a.age).sort((a, b) => b - a);
    $('#fAge').innerHTML = `<option value="all">국회 전체</option>` +
      ages.map(a => `<option value="${a}">제${a}대</option>`).join('');
    const govs = (S.summary.governments || []).filter(g => g.g).map(g => g.g);
    $('#fGov').innerHTML = `<option value="all">정부 전체</option>` +
      govs.map(g => `<option value="${esc(g)}">${esc(g)}</option>`).join('');
    const mins = (S.summary.ministries || []).map(m => m.m).filter(hasText).slice(0, 24);
    $('#fMinistry').innerHTML = `<option value="all">부처 전체</option>` +
      mins.map(m => `<option value="${esc(m)}">${esc(m)}</option>`).join('');
    const cats = (S.summary.real_estate_categories || []).map(c => c.c).filter(Boolean);
    $('#fReCat').innerHTML = `<option value="all">부동산 분야 전체</option>` +
      cats.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
    $('#fStatus').innerHTML = `<option value="all">상태 전체</option>` +
      STATUS_LABEL.map((s, i) => `<option value="${i}">${s}</option>`).join('');
  }

  /* 법안의 일생 — 나온 법안 가운데 몇 건이 법이 됐나, 국회마다 어떻게 달라졌나 */
  function drawStats() {
    const s = S.summary, ages = (s.ages || []).slice().sort((a, b) => a.age - b.age);
    const n = ages.reduce((a, x) => a + x.n, 0), p = ages.reduce((a, x) => a + (x.promulgated || 0), 0);
    const max = Math.max(1, ...ages.map(a => a.n));
    $('#ledgerStats').innerHTML = `
      <div class="life-t"><h2>나온 법안 100건 가운데<br>법이 되는 것은</h2><b class="life-n">${n ? Math.round(100 * p / n) : 0}<small>건</small></b>
        <p>제${ages[0]?.age}대부터 제${ages[ages.length - 1]?.age}대 국회까지 렛츠로가 모은 법안 ${fmtN(n)}건 가운데 ${fmtN(p)}건이 공포됐습니다. 지금 국회의 법안은 아직 심사 중일 수 있습니다.</p></div>
      <div class="life-c"><div class="gr two" role="group" aria-label="국회 대수별 법안 수">${ages.map(a => `<button type="button" data-age="${a.age}" aria-pressed="${String(S.ageF) === String(a.age)}" aria-label="제${a.age}대 국회 법안 ${fmtN(a.n)}건, 공포 ${fmtN(a.promulgated)}건"><b class="num">${a.n >= 1000 ? `${(a.n / 10000).toFixed(1)}만` : fmtN(a.n)}</b><i style="--h:${(a.n / max).toFixed(4)}"><u style="height:${100 * a.promulgated / Math.max(1, a.n)}%"></u></i><span>${a.age}대</span></button>`).join('')}</div>
        <p class="lg"><i></i>나온 법안<i class="o"></i>법이 된 법안</p></div>`;
    $('#ledgerStats').hidden = false;
  }

  const RE_PIC = { '주택·주거': 'apt2', '건축·시설': 'tower', '기타 부동산': 'mount', '토지·허가': 'mount', '재건축·정비': 'apt', '임대차·전세사기': 'keys', '세제': 'calc', '청약·분양': 'apt', '대출·금융': 'deal' };
  const NAME_PIC = [[/교육|학교|유아|아동/, 'hall'], [/노동|근로|산업/, 'workers'], [/특별검사|수사|검찰/, 'steps'], [/에너지|자원|전력/, 'night'], [/균형|지방|지역/, 'city'], [/금융|은행|기업/, 'meeting'], [/교통|도로|철도/, 'signal'], [/의료|보건|복지|돌봄/, 'care']];
  async function drawHighlights() {
    let data;
    const box = $('#highlights');
    try { data = await json('data/laws/highlights.json'); } catch (e) { box.hidden = true; return; }
    const items = (data.bills || []).slice(0, 6);
    if (!items.length) { box.hidden = true; return; }
    const used = new Set(), spare = ['pillar', 'books', 'pages', 'arc', 'tower', 'steps'];
    const pic = d => { const n = d.prom_law || d.name; let p = RE_PIC[d.re_category] || (NAME_PIC.find(x => x[0].test(n)) || [])[1]; if (!p || used.has(p)) p = spare.find(x => !used.has(x)); used.add(p); return p; };
    const short = d => plainSum(d.summary);
    box.innerHTML = `<h2 class="st-h big">최근 공포된 부동산·특별법</h2><div class="hl3">${items.map(d => `
        <button type="button" data-no="${esc(d.no)}">${L.pic(pic(d), '(max-width:760px) 92vw, 390px')}
          <b>${esc(d.prom_law || d.name)}</b>
          <span class="k">${esc(dotDate(d.prom_dt))} 공포${d.effective_dt ? ` · ${esc(dotDate(d.effective_dt))} 시행` : ''}</span>
          ${short(d) ? `<span class="p">${esc(short(d))}</span>` : ''}
        </button>`).join('')}</div>`;
  }

  /* --------------------------------------------------------- URL 상태 */
  function readURL() {
    const qs = new URLSearchParams(location.search);
    if (qs.get('scope')) S.scope = qs.get('scope');
    if (qs.get('q')) S.q = qs.get('q');
    if (qs.get('age')) S.ageF = qs.get('age');
    if (qs.get('cat')) S.reCat = qs.get('cat');
    if (qs.get('gov')) S.gov = qs.get('gov');
    document.querySelectorAll('[data-scope]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.scope === S.scope)));
    if (S.q) $('#ledgerQ').value = S.q;
  }

  async function boot() {
    L.mountChrome('bills');
    L.bindPull($('#ledgerList'));   // §32-7 당기면 늘어나기
    try {
      S.summary = await json('data/laws_ledger_summary.json');
    } catch (e) {
      $('#ledgerMeta').innerHTML = '<span role="alert">원장 요약을 불러오지 못했습니다. 연결을 확인한 뒤 새로고침해 주세요.</span>';
      return;
    }
    L.showFreshness(S.summary);
    drawStats();
    fillSelects();
    readURL();
    if (S.ageF !== 'all') { $('#fAge').value = S.ageF; drawStats(); }
    await drawHighlights();
    await loadList();
    const qs = new URLSearchParams(location.search);
    if (qs.get('no')) openBill(qs.get('no'));

    document.addEventListener('click', async e => {
      const ag = e.target.closest('[data-age]');
      if (ag) {
        S.ageF = String(S.ageF) === ag.dataset.age ? 'all' : ag.dataset.age; $('#fAge').value = S.ageF; drawStats();
        $('#ledgerH').scrollIntoView({ behavior: L.reduced ? 'auto' : 'smooth' });
        await loadList(); return;
      }
      const chip = e.target.closest('[data-scope]');
      if (chip) {
        S.scope = chip.dataset.scope;
        document.querySelectorAll('[data-scope]').forEach(b => b.setAttribute('aria-pressed', String(b === chip)));
        S.ageF = 'all'; $('#fAge').value = 'all'; drawStats();
        await loadList(); return;
      }
      const row = e.target.closest('[data-no]');
      if (row && !e.target.closest('a')) { L.motionOpen(row, () => openBill(row.dataset.no)); return; }
      if (e.target.closest('[data-more]')) { S.shown += 30; draw(); return; }
      if (e.target.closest('[data-close]')) { L.closeModal(); return; }
    });
    if ($('#modal')) $('#modal').addEventListener('click', e => { if (e.target.id === 'modal') L.closeModal(); });

    let t;
    $('#ledgerQ').addEventListener('input', e => {
      clearTimeout(t);
      t = setTimeout(() => { S.q = e.target.value.trim(); loadList(); }, 220);
    });
    $('#fAge').addEventListener('change', async e => {
      S.ageF = e.target.value;
      if (S.ageF !== 'all') {
        $('#ledgerMeta').innerHTML = `<span>제${S.ageF}대 국회 법안을 불러오는 중…</span>`;
        await ensureAge(S.ageF);
      } else if (!S.core) {
        await ensureCore();
      }
      drawStats(); apply();
    });
    $('#fGov').addEventListener('change', async e => { S.gov = e.target.value; if (!S.core) await ensureCore(); apply(); });
    $('#fMinistry').addEventListener('change', async e => { S.ministry = e.target.value; if (!S.core) await ensureCore(); apply(); });
    $('#fReCat').addEventListener('change', async e => { S.reCat = e.target.value; if (!S.core) await ensureCore(); apply(); });
    $('#fStatus').addEventListener('change', async e => { S.status = e.target.value; if (!S.core) await ensureCore(); apply(); });
  }

  async function loadList() {
    const box = $('#ledgerList');
    if (box && !(S.rows || []).length) box.innerHTML = L.skel(5);
    if (S.ageF !== 'all') await ensureAge(S.ageF);
    else if (/^(recent|promulgated)$/.test(S.scope)) await ensureRecent();
    else await ensureCore();
    apply();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();

  /* 검색 버튼·엔터: 입력창의 input 이벤트를 다시 보내 기존 검색 흐름을 그대로 실행한다 */
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-search-for]'); if (!b) return;
    const i = document.getElementById(b.dataset.searchFor); if (!i) return;
    i.dispatchEvent(new Event('input', { bubbles: true }));
  });
  document.addEventListener('keydown', e => {
    const i = e.target; if (e.key !== 'Enter' || e.isComposing || !(i instanceof HTMLInputElement) || i.type !== 'search') return;
    if (!i.parentElement?.querySelector('[data-search-for]')) return;
    e.preventDefault();
    i.dispatchEvent(new Event('input', { bubbles: true }));
  });
})();
