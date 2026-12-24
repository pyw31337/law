/* 렛츠로 — 계산기 (양형기준 · 과실비율 · 계약서 점검) */
(() => {
  'use strict';
  const L = window.LAW;
  const { $, $$, esc, ic, tip, fmtN, json, safeUrl, reduced } = L;

  const S = { sentencing: { crimes: [] }, traffic: { scenarios: [] }, rules: { rules: [] }, topicId: '' };

  function showTool(id) {
    $$('[data-tool]').forEach(b => b.setAttribute('aria-selected', String(b.dataset.tool === id)));
    $$('.tool').forEach(t => t.classList.toggle('on', t.id === 'tool-' + id));
    if (id === 'traffic') renderTrafficFrame(+$('#simSlider').value);
    if (id) history.replaceState(null, '', location.pathname + location.search + '#' + id);
  }

  /* ---------------------------------------------------------------- 양형기준 */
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
  /* 만원 기준 100억 원. 이보다 큰 입력은 원 단위 금액을 그대로 친 경우(예: 50,000,000)와
     겹치기 시작한다. 경고만 띄우고 값을 바꾸지는 않는다 — 진짜 큰 만원 금액일 수도 있다. */
  const AMOUNT_WARN_AT = 1000000;
  function updSent() {
    const c = crime(); if (!c) return;
    const raw = $('#crimeAmount').value.trim();
    const hasAmount = raw !== '';
    /* 입력 전에는 결과를 보여 주지 않는다 — 미리 채워진 기본값으로 나온 권고 형량을 사실로 읽히는 것을 막는다.
       결과 아래 다음 행동(#sentNext: 실제 판례 보기 + 무료 상담 132)도 결과와 함께 보였다가 숨긴다. */
    ['sentenceText', 'zoneText', 'rangeTable', 'sentNext'].forEach(id => { const el = document.getElementById(id); if (el) el.style.display = hasAmount ? '' : 'none'; });
    $('#sentEmpty').hidden = hasAmount;
    if (!hasAmount) {
      $('#amountHuman').textContent = '';
      const warn0 = $('#amountWarn'); if (warn0) { warn0.hidden = true; warn0.textContent = ''; }
      $('#sentenceType').textContent = `${c.amount_label}을 적으면 권고 형량이 나옵니다`;
      return;
    }
    const mw = Math.max(0, parseFloat(raw) || 0);
    $('#amountHuman').textContent = `= ${fmtWon(mw)}`;
    const warn = $('#amountWarn');
    if (warn) {
      if (mw >= AMOUNT_WARN_AT) {
        if (warn.hidden && window.LDSMotion) window.LDSMotion.shake($('#crimeAmount').closest('.field') || $('#crimeAmount'));
        warn.hidden = false;
        warn.textContent = `입력한 금액이 ${fmtWon(mw)}입니다. 만 원 단위로 입력한 값이 맞는지 확인해 주세요. 원 단위 금액을 그대로 입력했다면 10,000으로 나눈 값을 입력하세요.`;
      } else { warn.hidden = true; warn.textContent = ''; }
    }
    const won = mw * 1e4;
    const t = c.types.find(x => x.max === null || won < x.max) || c.types[c.types.length - 1];
    /* '이 형량에 해당하는 실제 판례 보기' — 상황 카드에서 넘어온 경우(?topic=)에는
       그 상황의 판례 목록(cases.html?topic=…)으로, 직접 들어온 경우에는 형량 순
       목록(cases.html?view=sentence)으로 간다. cases.html에는 범죄유형·금액 구간으로
       거는 URL 필터가 없어서 이 둘보다 가까운 연결이 없다. */
    const casesLink = $('#sentenceCases');
    if (casesLink) casesLink.href = S.topicId ? `cases.html?topic=${encodeURIComponent(S.topicId)}` : 'cases.html?view=sentence';
    const mit = $$('.fac-mit:checked').length, agg = $$('.fac-agg:checked').length;
    const zone = mit > agg ? 'reduced' : agg > mit ? 'aggravated' : 'base';
    const zn = { reduced: '감경영역', base: '기본영역', aggravated: '가중영역' }[zone];
    $('#sentenceType').textContent = `제${t.type}유형 ${t.label} · ${zn}`;
    $('#sentenceText').textContent = `징역 ${fmtRange(t[zone], zone === 'aggravated' ? t.aggravated_note : null)}`;
    $('#zoneText').textContent = `낮추는 사정 ${mit}개, 높이는 사정 ${agg}개를 반영했습니다. 집행유예 여부는 따로 정해집니다.`;
/* 세 영역을 같은 눈금 위의 막대로 견준다. 상한이 없거나 무기징역까지면 끝까지 그린다. */
    const zs = ['reduced', 'base', 'aggravated'], top = Math.max(...zs.map(z => t[z][1] ?? t[z][0] * 1.4));
    $('#rangeTable').innerHTML = zs.map(z => { const [lo, hi] = t[z]; return `<div class="${z === zone ? 'on' : ''}"><span>${{ reduced: '감경', base: '기본', aggravated: '가중' }[z]}</span><i><u style="left:${100 * lo / top}%;width:${100 * ((hi ?? top) - lo) / top}%"></u></i><b>${esc(fmtRange(t[z], z === 'aggravated' ? t.aggravated_note : null))}</b></div>`; }).join('');
    $('#sentenceSource').innerHTML = tip(`출처: 대법원 양형위원회 ${c.name} 양형기준 · 시행 ${c.effective_date} · 확인 ${S.sentencing.verified_at}`, 'tip-d', '양형기준 출처');
  }

  /* ---------------------------------------------------------------- 과실비율 */
  let curT = null, animT = null;
  const TPIC = [[/좌회전/, 'signal'], [/우회전|횡단보도/, 'walk'], [/차선|칼치기/, 'lanes'], [/개문|문 열/, 'cardoor'], [/추돌/, 'hwy'], [/신호위반/, 'cross'], [/중앙선/, 'night'], [/주차/, 'wheel']];
  function initTraffic() {
    const sc = S.traffic.scenarios || [];
    $('#trafficPresets').innerHTML = sc.map(s => `<li><button type="button" data-preset="${esc(s.id)}" aria-pressed="false">${L.pic((TPIC.find(p => p[0].test(s.title)) || [0, 'hwy'])[1], '(max-width:760px) 45vw, 290px')}<span class="cap"><b>${esc(s.title.split(' vs ')[0].replace(/\([^)]*\)/g, '').replace(/ (차량|충돌|사고)$/, ''))}</b><span class="num">${Object.values(s.base_fault || {}).slice(0, 2).join(' : ')}</span></span></button></li>`).join('');
    $('#trafficPresets').addEventListener('click', e => { const b = e.target.closest('[data-preset]'); if (b) loadPreset(b.dataset.preset); });
    $('#factorGroup').addEventListener('change', recalc);
    $('#trafficFind').addEventListener('click', findTraffic);
    $('#trafficInput').addEventListener('keydown', e => { if (e.key === 'Enter') findTraffic(); });
    $('#trafficPlay').addEventListener('click', playT);
    bindFaultTip();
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
    /* 참고 판례의 사건번호는 원문 대조를 마치지 않아 화면에 내놓지 않는다. 요약만 보여 주고 원문 확인으로 안내한다. */
    const ps = c.precedent?.summary || (typeof c.precedent === 'string' ? c.precedent : '');
    $('#txtPrecedent').innerHTML = ps
      ? `<span style="color:var(--mute)">${esc(ps)}</span><br><a href="https://www.law.go.kr/LSW/precSc.do" target="_blank" rel="noopener" style="color:var(--blue-d);text-decoration:underline">사건번호·원문은 국가법령정보센터에서 확인</a>`
      : '등록된 참고 판례 없음';
    const inj = c.insurance_guide?.bodily_injury_strategy || c.insurance_action || '대인배상과 치료비에 과실상계가 적용됩니다.';
    const prop = c.insurance_guide?.property_damage || c.insurance_guide?.settlement_formula || '대물배상과 자기차량손해로 처리합니다.';
    $('#txtInsuranceGuide').innerHTML = `대인·치료비 ${esc(inj)}<br>대물·자차 ${esc(prop)}`;
    $('#badge12Gross').hidden = !c.twelve_gross_negligence;
    $('#factorGroup').innerHTML = (c.modification_factors || []).map((f, i) => `<label class="chk"><input type="checkbox" data-mf="${i}"><span>${esc(f.factor)} <b class="num">${f.fault_delta_a ? `A +${f.fault_delta_a}%` : `B +${f.fault_delta_b}%`}</b></span></label>`).join('');
    recalc(); renderTrafficFrame(100);
  }

  /* 과실 막대 호버 설명: 막대에 올리거나 탭·포커스하면 A·B 과실 비율과 수정 요소 안내를 보여준다.
     툴팁 CSS는 이 파일에서 함께 넣어 tools 페이지가 어떤 CSS를 쓰든 동작하게 한다. */
  let faultTipEl = null;
  function faultTipShow() {
    if (!faultTipEl) {
      faultTipEl = document.createElement('div');
      faultTipEl.className = 'fault-tip'; faultTipEl.setAttribute('role', 'status'); faultTipEl.hidden = true;
      document.body.appendChild(faultTipEl);
      const st = document.createElement('style');
      st.textContent = '.fault-tip{position:fixed;z-index:60;left:0;top:0;max-width:min(280px,calc(100vw - 16px));padding:8px 11px;background:#17191c;color:#fff;border-radius:8px;box-shadow:0 8px 20px rgba(0,0,0,.25);font-size:12px;line-height:1.5;pointer-events:none;transform:translate(-50%,calc(-100% - 8px));animation:fault-tip-in .16s ease-out both}.fault-tip b{font-weight:700}.fault-tip span{display:block;color:#d5d7da}@keyframes fault-tip-in{from{opacity:0}to{opacity:1}}@media (prefers-reduced-motion:reduce){.fault-tip{animation:none}}';
      document.head.appendChild(st);
    }
    const bar = $('.fault .bar'); if (!bar) return;
    const a = $('#txtFaultA')?.textContent || '-', b = $('#txtFaultB')?.textContent || '-';
    const la = $('#lblA')?.textContent || '차량 A', lb = $('#lblB')?.textContent || '차량 B';
    faultTipEl.innerHTML = `<b>${esc(la)} 과실 ${esc(a)} · ${esc(lb)} 과실 ${esc(b)}</b><span>수정 요소를 체크하면 비율이 바뀝니다</span>`;
    faultTipEl.hidden = false;
    const r = bar.getBoundingClientRect();
    const w = faultTipEl.offsetWidth, h = faultTipEl.offsetHeight;
    let left = r.left + r.width / 2, top = r.top - 8;
    if (top - h < 8) top = r.bottom + 8;
    if (left - w / 2 < 8) left = 8;
    else if (left + w / 2 > innerWidth - 8) left = innerWidth - 8;
    faultTipEl.style.left = left + 'px'; faultTipEl.style.top = top + 'px';
  }
  function faultTipHide() { if (faultTipEl) faultTipEl.hidden = true; }
  function bindFaultTip() {
    const bar = $('.fault .bar'); if (!bar || bar._faultTipBound) return;
    bar._faultTipBound = true;
    bar.setAttribute('tabindex', '0');
    bar.setAttribute('role', 'img');
    bar.addEventListener('pointerenter', faultTipShow);
    bar.addEventListener('pointerleave', faultTipHide);
    bar.addEventListener('focus', faultTipShow);
    bar.addEventListener('blur', faultTipHide);
    bar.addEventListener('pointerdown', (e) => { if (e.pointerType === 'touch') faultTipShow(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') faultTipHide(); });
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
    const fbar = $('.fault .bar');
    if (fbar) fbar.setAttribute('aria-label', `과실 비율: ${$('#lblA')?.textContent || '차량 A'} ${a}%, ${$('#lblB')?.textContent || '차량 B'} ${100 - a}%`);
  }
  function findTraffic() {
    const inp = $('#trafficInput'), btn = $('#trafficFind');
    const text = inp.value.trim();
    const m = window.LDSMotion;
    const field = inp.closest('.field') || inp;
    if (!text) { $('#trafficMatchHint').textContent = '사고 상황을 짧게 적어 주세요'; if (m) m.shake(field); inp.focus(); return; }
    const s = (S.traffic.scenarios || []).map(x => ({ x, n: (x.keywords || []).filter(k => text.includes(k)).length })).sort((a, b) => b.n - a.n);
    if (!s.length || !s[0].n) { $('#trafficMatchHint').textContent = '맞는 유형을 찾지 못했습니다. 대표 유형에서 직접 골라 보세요'; if (m) m.shake(field); return; }
    $('#trafficMatchHint').textContent = `키워드 ${s[0].n}개 일치 · ${s[0].x.title}`;
    loadPreset(s[0].x.id); playT();
    if (m && btn) m.setButtonDone(btn, { resetAfter: 1600 });
  }
  function renderTrafficFrame(p) {
    const cv = $('#trafficCanvas'); if (!cv || !curT) return;
    const x = cv.getContext('2d'), w = cv.width, h = cv.height;
    x.clearRect(0, 0, w, h);
    x.fillStyle = '#ffffff'; x.fillRect(0, 0, w, h);
    x.fillStyle = '#e3e4e6'; x.fillRect(190, 0, 180, h); x.fillRect(0, 90, w, 140);
    x.strokeStyle = '#9a9da3'; x.lineWidth = 2; x.setLineDash([12, 10]);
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
    car(A, pa, '#17191c', '#17191c'); car(B, pb, '#6c7077', '#3c4046');
    if (p >= 90) {
      const ix = (sim.impact_point?.x ?? (pa[0] + pb[0]) / 2 - ox) + ox, iy = (sim.impact_point?.y ?? (pa[1] + pb[1]) / 2 - oy) + oy;
      x.beginPath(); x.arc(ix, iy, 22, 0, Math.PI * 2); x.fillStyle = 'rgba(255,77,18,.22)'; x.fill();
      x.beginPath(); x.arc(ix, iy, 8, 0, Math.PI * 2); x.fillStyle = '#ff4d12'; x.fill();
      x.fillStyle = '#cf3a06'; x.font = '700 13px Pretendard, sans-serif'; x.fillText('충돌 지점', ix + 26, iy + 6);
    }
    $('#simSlider').value = p; $('#txtSimProgress').textContent = `${p}%`;
  }
  function playT() {
    clearInterval(animT);
    if (reduced) { renderTrafficFrame(100); return; }
    let c = 0; animT = setInterval(() => { c = Math.min(100, c + 3); renderTrafficFrame(c); if (c >= 100) clearInterval(animT); }, 30);
  }

  /* ---------------------------------------------------------------- 계약서 */
  const SAMPLES = {
    freelance: `제7조 (손해배상 및 위약벌)\n수급인의 귀책사유로 인하여 계약 일정이 1일이라도 지연될 경우, 수급인은 도급인에게 계약금액의 2배를 위약벌로서 즉시 배상하여야 하며, 이에 대하여 어떠한 이의도 제기하지 못한다.\n\n제12조 (지식재산권의 귀속)\n본 계약에 따라 개발된 모든 결과물, 기획안, 소스코드 및 관련 모든 지식재산권은 도급인인 갑에게 확정적으로 영구 귀속되며, 수급인은 일체의 저작인격권을 포기한다. 2차적 저작물 작성권 역시 도급인에게 전적으로 귀속된다.\n\n제15조 (계약의 즉시 해제)\n도급인은 업무의 성과물이 불만족스럽다고 자체 판단할 경우, 사전 최고 없이 언제든지 본 계약을 즉시 해제할 수 있다.`,
    jeonse: `제5조 (임대인의 권리)\n임차인은 전입신고 및 확정일자를 잔금일에 부여받기로 하며, 임대인은 잔금 지급 당일 목적물에 추가 근저당을 설정할 수 있다.\n\n제8조 (원상복구 의무)\n임차인은 통상적인 생활 마모를 포함한 도배, 장판, 못자국 등 일체에 대하여 퇴거 시 신품 수준으로 전액 원상복구하거나 그에 상응하는 수리비를 보증금에서 일괄 공제한다.`,
    employment: `제4조 (포괄임금 및 연장근로)\n월 급여 250만원에는 주휴수당, 연장근로수당(월 50시간), 야간 및 휴일근로수당이 일체 포함된 것으로 간주하며, 근로자는 일체의 추가 수당을 청구하지 아니한다.\n\n제9조 (퇴직금 포기)\n근로자는 1년 이상 근무 후 퇴사 시에도 퇴직금을 지급받지 않기로 합의하며, 이를 위반하여 노동청에 진정 시 위약금 500만원을 배상한다.`,
  };
  function initContract() {
    const rc = $('#ruleCount'), rn = (S.rules.rules || []).length;
    if (rc) { if (window.LDSMotion) { rc.textContent = '0'; window.LDSMotion.rollNumber(rc, rn); } else rc.textContent = rn; }
    $$('[data-sample]').forEach(b => b.addEventListener('click', () => { $('#contractInput').value = SAMPLES[b.dataset.sample] || ''; $$('[data-sample]').forEach(x => x.setAttribute('aria-pressed', String(x === b))); scanContract(); }));
    $('#contractScan').addEventListener('click', () => {
      const btn = $('#contractScan'), m = window.LDSMotion;
      if (!m) { scanContract(); return; }
      m.setButtonLoading(btn, true);
      setTimeout(() => {
        let ok = false;
        try { ok = scanContract(); } finally {
          m.setButtonLoading(btn, false);
          if (ok) m.setButtonDone(btn, { resetAfter: 1600 });
        }
      }, 140);
    });
  }
  function scanContract() {
    const inp = $('#contractInput'), text = inp.value.trim();
    const area = $('#contractResultArea');
    if (!text) { area.innerHTML = '<p class="empty">계약서 문장을 먼저 붙여 넣어 주세요.</p>'; if (window.LDSMotion) window.LDSMotion.shake(inp.closest('.field') || inp); inp.focus(); return false; }
    const rules = S.rules.rules || [];
    const sents = text.split(/\n+|(?<=[.다])\s+/).filter(Boolean);
    const hits = [];
    rules.forEach(r => { const ps = r.patterns.map(p => new RegExp(p)); const s = sents.find(x => ps.some(p => p.test(x))); if (s) hits.push({ r, q: s.trim() }); });
    if (!hits.length) { area.innerHTML = `<div class="res-head">해당 문구 없음<small>규칙 ${rules.length}개 기준</small></div><p class="empty">규칙에 없는 위험 조항이 있을 수 있습니다. 중요한 계약은 전문가 검토를 받으세요.</p>`; return true; }
    const SV = { high: '높음', medium: '중간', low: '낮음' };
    area.innerHTML = `<div class="res-head"><b>${hits.length}</b>곳을 다시 보세요<small>점검 규칙 ${rules.length}개 기준</small></div>` +
      hits.map(({ r, q }) => `<div class="clause"><div class="top"><b>${esc(r.name)}</b><span class="sev ${esc(r.severity)}"><i></i>위험도 ${SV[r.severity] || '낮음'}</span></div>
        <blockquote>${esc(q)}</blockquote><p class="r"><b>문제</b>${esc(r.risk)}</p><p class="r"><b>근거</b>${esc(r.basis)}</p><p class="fix"><b>이렇게 고치자고 해 보세요</b>${esc(r.redline)}</p></div>`).join('') +
      `<p class="note">${ic('info')}${esc(S.rules.notice || '')}</p>`;
    return true;
  }

  async function boot() {
    L.mountChrome('tools');
    const [sent, traffic, rules] = await Promise.all([
      json('data/sentencing_guidelines.json').catch(() => null),
      json('data/traffic_accident_cases_db.json').catch(() => null),
      json('data/contract_clause_rules.json').catch(() => null),
    ]);
    S.sentencing = sent || S.sentencing;
    S.traffic = traffic || S.traffic;
    S.rules = rules || S.rules;
    document.addEventListener('click', e => {
      const b = e.target.closest('[data-tool]');
      if (b) showTool(b.dataset.tool);
    });
    initSentencing(); initTraffic(); initContract();
    /* 상황·판례에서 넘어온 범죄 유형을 미리 고른다 (?crime=fraud_general). */
    const cq = new URLSearchParams(location.search).get('crime');
    if (cq && [...$('#crimeSelect').options].some(o => o.value === cq)) { $('#crimeSelect').value = cq; onCrime(); }
    /* 상황 카드에서 넘어온 이득액(만원)을 미리 채운다 (?amount=50000).
       숫자만 허용하고, 없거나 0 이하면 비워 둔다. 사용자가 상황 카드에서 골라 온
       기본값이라, 채워진 뒤에는 결과가 바로 보인다(직접 입력 즉시 계산과 같은 경로). */
    const aq = new URLSearchParams(location.search).get('amount');
    const aqv = aq === null ? NaN : Math.floor(Number(aq));
    if (Number.isFinite(aqv) && aqv > 0) { $('#crimeAmount').value = String(aqv); updSent(); }
    /* 상황 카드에서 넘어온 상황 id (?topic=jeonse-fraud). 결과 아래 '실제 판례 보기'
       링크를 이 상황의 판례 목록으로 연결한다. 목록 화면이 모르는 id 는 빈 목록이 되므로 글자 형식만 확인한다. */
    const tq = new URLSearchParams(location.search).get('topic');
    if (/^[a-z-]{3,30}$/.test(tq || '')) { S.topicId = tq; updSent(); }
    const h = location.hash.slice(1);
    if (['sentencing', 'traffic', 'contract'].includes(h)) showTool(h);
    L.boot();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
