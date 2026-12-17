/* 렛츠로 — 역대 법안·특별법 원장 (bills.html)
   데이터: data/laws_ledger_summary.json · data/laws/alerts_light.json ·
           data/laws/core.json(부동산·특별법·최근 2년) · data/laws/p<대수>.json · data/laws/detail.json */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, dotDate, json } = L;

  const STATUS_LABEL = ['계류', '가결·공포 대기', '공포·시행', '종료(폐기·철회)'];
  const S = {
    summary: null, core: null, recent: null, age: null, detail: null, detailPromise: null,
    scope: 'recent', q: '', ageF: 'all', gov: 'all', ministry: 'all', reCat: 'all', status: 'all',
    shown: 60, rows: [], loading: false,
  };

  const rowName = r => r[1] || '';
  const rowStatus = r => STATUS_LABEL[r[10]] || '계류';

  function chipHTML(r) {
    const [no, name, propose, proc, procDt, promDt, gov, ministry, reCat, special, code, promLaw, eff] = r;
    const status = STATUS_LABEL[code] || '계류';
    const tags = [
      reCat ? `<span class="tag-c">${esc(reCat)}</span>` : '',
      special ? '<span class="tag-c">특별법</span>' : '',
      status === '공포·시행' ? '<span class="tag-c ok">공포·시행</span>' : '',
      status === '가결·공포 대기' ? '<span class="tag-c warn">가결</span>' : '',
      status === '종료(폐기·철회)' ? '<span class="tag-c off">종료</span>' : '',
    ].filter(Boolean).join('');
    const when = promDt ? `공포 ${dotDate(promDt)}` : (procDt ? `${proc || '처리'} ${dotDate(procDt)}` : `발의 ${dotDate(propose)}`);
    return `<button class="row lrow" type="button" role="listitem" data-no="${esc(no)}">
      <span class="lrow-top"><b>${esc(name)}</b><span class="lrow-no num">${esc(no)}</span></span>
      <span class="lrow-meta"><span>${esc(gov || '정부 미상')}</span><span>${esc(ministry || '소관부처 미상')}</span><span>${esc(when)}</span>${eff ? `<span>시행 ${dotDate(eff)}</span>` : ''}</span>
      <span class="lrow-tags">${tags}</span>
    </button>`;
  }

  function draw() {
    const rows = S.rows;
    const shown = rows.slice(0, S.shown);
    $('#ledgerList').innerHTML = shown.length ? shown.map(chipHTML).join('')
      : '<p class="empty">조건에 맞는 법안이 없습니다. 검색어나 필터를 바꿔 보세요.</p>';
    const src = S.ageF !== 'all' ? `제${S.ageF}대 전체` : (S.scope === 'all' ? '부동산·특별법·최근 2년' : '');
    $('#ledgerMeta').innerHTML = `<span><b class="num" style="color:var(--ink)">${fmtN(rows.length)}</b>건 중 <b class="num" style="color:var(--ink)">${fmtN(shown.length)}</b>건 표시${src ? ` · ${esc(src)}` : ''}</span><span>${tip('출처: 열린국회정보 의안 통합검색·의안 통합정보, 국가법령정보센터 공개 법령 화면', 'tip-d', '원장 출처')}</span>`;
    $('#ledgerPager').innerHTML = rows.length > S.shown
      ? `<button type="button" data-more>${fmtN(Math.min(60, rows.length - S.shown))}건 더 보기</button>` : '';
  }

  function apply() {
    let rows = S.ageF !== 'all' ? (S.age || [])
      : (S.scope === 'recent' ? (S.recent || []) : (S.core || []));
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
    S.rows = rows; S.shown = 60; draw();
  }

  async function ensureCore() {
    if (S.core) return;
    S.loading = true;
    $('#ledgerMeta').innerHTML = '<span>전체 원장(부동산·특별법·최근 2년)을 불러오는 중…</span>';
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
    return `<li class="${cls || ''}"><span class="tl-dot"></span><span class="tl-k">${esc(label)}</span><span class="tl-v num">${date ? esc(dotDate(date)) : '—'}</span></li>`;
  }

  function detailBody(d, fallback) {
    const name = d ? d.name : (fallback ? fallback[1] : '법안');
    const status = d ? d.status : (fallback ? rowStatus(fallback) : '');
    const billNo = d ? d.no : (fallback ? fallback[0] : '');
    const link = d && d.link ? d.link : '';
    const gov = d ? d.government : (fallback ? fallback[6] : '');
    const ministry = d ? d.ministry : (fallback ? fallback[7] : '');
    const effective = d ? d.effective_dt : (fallback && fallback[12]);
    const promLaw = d ? d.prom_law : (fallback && fallback[11]);
    const reCat = d ? d.re_category : (fallback && fallback[8]);
    const special = d ? d.is_special_law : (fallback && fallback[9] === 1);

    const timeline = `<ol class="tl">
      ${stepHTML('발의', d && d.propose_dt)}
      ${stepHTML('위원회 회부', d && d.committee_dt)}
      ${stepHTML('위원회 처리', d && d.committee_proc_dt, d && d.proc_result ? '' : 'muted')}
      ${stepHTML(d && d.proc_result ? `본회의 ${d.proc_result}` : '본회의 처리', d && d.proc_dt)}
      ${stepHTML('공포', d && d.prom_dt)}
      ${stepHTML('시행', effective, effective ? 'on' : 'muted')}
    </ol>`;

    const own = !!(d && d.effective_dt);
    const summaryBlock = d && d.summary ? `
      <section class="mb-sec">
        <h4>쉬운 요약 — 무엇이 바뀌나</h4>
        <p class="mb-sum">${esc(d.summary)}</p>
        <p class="mb-src">${tip(own
          ? '국가법령정보센터 제정·개정이유에서 확인한 문장입니다. 이 법안이 공포된 법률(법률 제' + (d.prom_no || '') + '호)과 같은 판본입니다.'
          : '이 법안이 다루는 법령의 현행 판본' + (d.statute_prom_no ? '(법률 제' + d.statute_prom_no + '호' + (d.statute_effective_dt ? ', ' + d.statute_effective_dt + ' 시행' : '') + ')' : '') + '의 제정·개정이유입니다. 이 법안의 발의 시점과 다를 수 있습니다.',
          'tip-d', '요약 출처')} <a href="https://www.law.go.kr/법령/${encodeURIComponent(promLaw || name)}" target="_blank" rel="noopener">국가법령정보센터 원문 ${ic('ext', 'sm')}</a></p>
      </section>` : `
      <section class="mb-sec">
        <h4>쉬운 요약 — 무엇이 바뀌나</h4>
        <p class="mb-sum muted">이 법안의 제안이유 원문은 아직 수집하지 않았습니다. 아래 타임라인과 원문 링크로 확인하세요.</p>
      </section>`;

    const penaltyBlock = d && d.penalty && d.penalty.length ? `
      <section class="mb-sec">
        <h4>처벌 조항 <span class="mb-n">${fmtN(d.penalty.length)}개 조문</span></h4>
        <ul class="pen">${d.penalty.map(p => `<li><b>${esc(p['조문'] || p['조'] || '')}</b><span>${esc(p['요지'] || '')}</span></li>`).join('')}</ul>
        <p class="mb-src">로컬 법령 조문 DB에서 징역·벌금·과태료 조항만 추린 것입니다.</p>
      </section>` : '';

    const graceBlock = d && d.grace && d.grace.length ? `
      <section class="mb-sec">
        <h4>계도·경과조치 (부칙)</h4>
        <ul class="grace">${d.grace.map(g => `<li>${esc(g)}</li>`).join('')}</ul>
      </section>` : '';

    const caseBlock = d && d.cases && d.cases.length ? `
      <section class="mb-sec">
        <h4>연결 판례 <span class="mb-n">${fmtN(d.case_count || d.cases.length)}건 중 ${d.cases.length}건</span></h4>
        <ul class="cases">${d.cases.map(c => `<li><a href="${esc(c.url)}" target="_blank" rel="noopener"><b>${esc(c.title || c.case_no)}</b><span>${esc(c.court || '')} ${esc(c.decided || '')} · ${esc(c.case_no)}</span></a></li>`).join('')}</ul>
      </section>` : '';

    const people = `<dl class="kv">
      <div><dt>정부</dt><dd>${esc(gov || '확인 불가')}</dd></div>
      <div><dt>소관부처</dt><dd>${esc(ministry || '확인 불가')}</dd></div>
      <div><dt>당시 장관</dt><dd>${d && d.minister ? esc(d.minister) : `<span class="muted">확인 불가</span>${d && d.minister_note ? ` <small>${esc(d.minister_note)}</small>` : ''}`}</dd></div>
      <div><dt>발의</dt><dd>${esc(d ? (d.proposer || '') : '')}${d && d.proposer_kind ? ` <small>${esc(d.proposer_kind)}</small>` : ''}</dd></div>
      <div><dt>처리</dt><dd>${esc((d && d.proc_result) || '계류')}${d && d.proc_dt ? ` · ${esc(d.proc_dt)}` : ''}</dd></div>
      ${d && d.prom_dt ? `<div><dt>공포</dt><dd>${esc(d.prom_dt)}${d.prom_no ? ` (법률 제${esc(d.prom_no)}호)` : ''}</dd></div>` : ''}
      ${promLaw && promLaw !== name ? `<div><dt>공포 법령</dt><dd>${esc(promLaw)}</dd></div>` : ''}
    </dl>`;

    return `<div class="mb-in">
      <div class="mm"><span class="tag-c">${esc(status || '법안')}</span>${reCat ? `<span class="tag-c">${esc(reCat)}</span>` : ''}${special ? '<span class="tag-c">특별법</span>' : ''}<span class="num">의안 ${esc(billNo)}</span></div>
      <h2 id="mTitle">${esc(name)}</h2>
      ${people}
      ${timeline}
      ${summaryBlock}
      ${graceBlock}
      ${penaltyBlock}
      ${caseBlock}
      <div class="mb-actions">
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

  async function openBill(no) {
    const fallback = (S.core || S.recent || []).find(r => String(r[0]) === String(no));
    L.openModal(`<div class="mb-in"><div class="mm"><span class="tag-c">불러오는 중</span></div><h2 id="mTitle">${esc(fallback ? fallback[1] : '법안')}</h2><p class="mb-sum muted">상세를 불러오고 있습니다…</p></div>`, `#no=${encodeURIComponent(no)}`);
    let d = null;
    try { d = (await ensureDetail(no))[no] || null; } catch (e) { d = null; }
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
    $('#fAge').innerHTML = `<option value="all">전체 대수</option>` +
      ages.map(a => `<option value="${a}">제${a}대</option>`).join('');
    const govs = (S.summary.governments || []).filter(g => g.g).map(g => g.g);
    $('#fGov').innerHTML = `<option value="all">전체 정부</option>` +
      govs.map(g => `<option value="${esc(g)}">${esc(g)}</option>`).join('');
    const mins = (S.summary.ministries || []).slice(0, 24).map(m => m.m).filter(Boolean);
    $('#fMinistry').innerHTML = `<option value="all">전체 부처</option>` +
      mins.map(m => `<option value="${esc(m)}">${esc(m)}</option>`).join('');
    const cats = (S.summary.real_estate_categories || []).map(c => c.c).filter(Boolean);
    $('#fReCat').innerHTML = `<option value="all">부동산 전체</option>` +
      cats.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
    $('#fStatus').innerHTML = `<option value="all">상태 전체</option>` +
      STATUS_LABEL.map((s, i) => `<option value="${i}">${s}</option>`).join('');
  }

  function drawStats() {
    const s = S.summary;
    $('#ledgerStats').innerHTML = `
      <div><div class="k">역대 법안</div><div class="n">${fmtN(s.bills_total)}<small>건</small></div></div>
      <div><div class="k">특별법</div><div class="n">${fmtN((s.ages || []).reduce((a, x) => a + (x.special || 0), 0))}<small>건</small></div></div>
      <div><div class="k">부동산</div><div class="n">${fmtN((s.ages || []).reduce((a, x) => a + (x.re || 0), 0))}<small>건</small></div></div>
      <div><div class="k">공포</div><div class="n">${fmtN((s.ages || []).reduce((a, x) => a + (x.promulgated || 0), 0))}<small>건</small></div></div>
      <div><div class="k">법령 요약</div><div class="n">${fmtN(s.digest_laws || 0)}<small>개 법령</small></div></div>`;
    $('#ledgerStats').hidden = false;
    $('#pageCounts').innerHTML = `<span><b class="num">${fmtN(s.bills_total)}</b>건 법안</span>
      <span><b class="num">${fmtN((s.ages || []).length)}</b>개 대수</span>
      <span>최근 120일 <b class="num">${fmtN(s.recent_alerts)}</b>건</span>`;
  }

  async function drawHighlights() {
    let data;
    try { data = await json('data/laws/highlights.json'); } catch (e) { $('#highlights').hidden = true; return; }
    const items = (data.bills || []).slice(0, 6);
    if (!items.length) { $('#highlights').hidden = true; return; }
    $('#highlights').innerHTML = `<div class="hl-head"><h2>최근 공포된 부동산·특별법</h2><span class="muted">공포일 최신순</span></div>
      <div class="hl-grid">${items.map(d => `
        <button class="hl-card" type="button" data-no="${esc(d.no)}">
          <span class="hl-k">${esc(d.re_category || (d.is_special_law ? '특별법' : '법안'))}</span>
          <b>${esc(d.prom_law || d.name)}</b>
          <span class="hl-m">${esc(d.prom_dt)} 공포${d.effective_dt ? ` · ${esc(d.effective_dt)} 시행` : ''}</span>
          ${d.summary ? `<span class="hl-s">${esc(d.summary.slice(0, 90))}</span>` : ''}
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
    await drawHighlights();
    await loadList();
    const qs = new URLSearchParams(location.search);
    if (qs.get('no')) openBill(qs.get('no'));

    document.addEventListener('click', async e => {
      const chip = e.target.closest('[data-scope]');
      if (chip) {
        S.scope = chip.dataset.scope;
        document.querySelectorAll('[data-scope]').forEach(b => b.setAttribute('aria-pressed', String(b === chip)));
        S.ageF = 'all'; $('#fAge').value = 'all';
        await loadList(); return;
      }
      const row = e.target.closest('[data-no]');
      if (row && !e.target.closest('a')) { openBill(row.dataset.no); return; }
      if (e.target.closest('[data-more]')) { S.shown += 60; draw(); return; }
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
        $('#ledgerMeta').innerHTML = `<span>제${S.ageF}대 원장을 불러오는 중…</span>`;
        await ensureAge(S.ageF);
      } else if (!S.core) {
        await ensureCore();
      }
      apply();
    });
    $('#fGov').addEventListener('change', async e => { S.gov = e.target.value; if (!S.core) await ensureCore(); apply(); });
    $('#fMinistry').addEventListener('change', async e => { S.ministry = e.target.value; if (!S.core) await ensureCore(); apply(); });
    $('#fReCat').addEventListener('change', async e => { S.reCat = e.target.value; if (!S.core) await ensureCore(); apply(); });
    $('#fStatus').addEventListener('change', async e => { S.status = e.target.value; if (!S.core) await ensureCore(); apply(); });
  }

  async function loadList() {
    if (S.ageF !== 'all') await ensureAge(S.ageF);
    else if (S.scope === 'recent') await ensureRecent();
    else await ensureCore();
    apply();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
