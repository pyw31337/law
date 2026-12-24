/* 렛츠로 상황 — 31가지 상황 목록(topics.html)과 한 상황의 안내(topics.html?id=) */
(() => {
  'use strict';
  const L = window.LAW, G = window.LawGuide;
  const { $, esc, ic, tip, fmtN, json, safeUrl } = L;
  const S = { map: new Map() };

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
  function renderList(g) {
    const q = new URLSearchParams(location.search).get('cat');
    let cat = g.cats.some(c => c.id === q) ? q : '';
    const draw = () => {
      $('#catChips').innerHTML = [{ id: '', name: `전체 ${S.map.size}` }, ...g.cats].map(c => `<button type="button" class="chip" data-cat="${c.id}" aria-pressed="${c.id === cat}">${esc(c.name)}</button>`).join('');
      $('#topicList').innerHTML = g.cats.filter(c => !cat || c.id === cat).map(c => `<section class="tg" id="${c.id}"><h2>${esc(c.name)}</h2><ul class="st">${
        c.topics.map(id => S.map.get(id)).filter(Boolean).map(t => `<li><a href="${G.topicUrl(t.id)}">${G.photo(t.photo, '(max-width:760px) 46vw, 300px')}<h3>${esc(t.say)}</h3><span>${esc(t.name)}${t.legal ? ` ${fmtN(t.legal)}건` : ''}</span></a></li>`).join('')}</ul></section>`).join('');
    };
    $('#catChips').addEventListener('click', e => {
      const b = e.target.closest('[data-cat]'); if (!b) return;
      cat = b.dataset.cat;
      history.replaceState(null, '', cat ? `topics.html?cat=${cat}` : 'topics.html');
      draw();
      $(`[data-cat="${cat}"]`).focus({ preventScroll: true });
    });
    draw();
  }

  async function renderTopic(id) {
    const t = S.map.get(id);
    document.title = `${t.name} · 렛츠로`;
    $('#pageTitle').textContent = t.say;
    $('#pageDesc').textContent = t.q;
    $('#headPhoto').innerHTML = G.photo(t.photo, '(max-width:760px) 100vw, 50vw', true);
    $('#subNav').innerHTML = `<a href="topics.html">상황 전체</a><span aria-current="page">${esc(t.name)}</span>`;
    $('#catChips').hidden = true;
    $('#topicList').hidden = true;
    const box = $('#topicBody'); box.hidden = false;
    box.innerHTML = L.skel(4);
    let data;
    try { data = await json(`data/archive/t/${id}.json`); }
    catch { box.innerHTML = '<p class="empty" role="alert">자료를 불러오지 못했습니다. 연결을 확인하고 다시 열어 주세요.</p>'; return; }
    const c = data.counts;
    const maxC = Math.max(1, c.prec, c.detc, c.expc, c.decc, c.bill);
    const bar = (l, v) => `<div class="mb"><span>${l}</span><span class="tr"><i style="width:${(v / maxC) * 100}%"></i></span><span class="v">${fmtN(v)}</span></div>`;
    const items = (k, n) => (data.items[k] || []).slice(0, n).map(r => L.toItem(k, r));
    const precs = items('prec', 6);
    const others = [...items('detc', 3), ...items('expc', 3), ...items('decc', 3)].sort((a, b) => (a.date < b.date ? 1 : -1)).slice(0, 4);
    const bills = items('bill', 3);
    $('#topicBody').innerHTML = `
      <div>
        <div class="facts">${t.facts.map(f => `<div class="fact"><div class="n">${esc(f.n)}</div><div class="l">${esc(f.label)}</div><div class="s">${esc(f.sub || '')}</div>
          ${G.basisHTML(f.basis)}</div>`).join('')}</div>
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
        ${t.related.length ? `<div><h4 class="h4">함께 보는 상황</h4><div class="rel-topics">${t.related.map(r => S.map.get(r)).filter(Boolean).map(r => `<a href="${G.topicUrl(r.id)}">${esc(r.name)}</a>`).join('')}</div></div>` : ''}
      </aside>`;
  }

  async function boot() {
    L.mountChrome('topics');
    $('#topicList').innerHTML = L.skel(4);
    const id = new URLSearchParams(location.search).get('id');
    try {
      const [g, topics, manifest] = await Promise.all([G.load(), json('data/topics.json'), json('data/archive/manifest.json').catch(() => null)]);
      S.map = G.topicMap(g, topics.topics, manifest);
      if (id && S.map.has(id)) await renderTopic(id); else renderList(g);
    } catch (e) {
      console.error(e);
      $('#topicList').innerHTML = '<p class="empty" role="alert">상황 목록을 불러오지 못했습니다. 연결을 확인하고 새로고침해 주세요.</p>';
    }
    L.boot();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
