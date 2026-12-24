/* 렛츠로 홈 — 사진 카드 메뉴 · 절차 노선 · 상황 · 기한 · 오늘의 판결 · 항소 통계 · 새 법 */
(() => {
  'use strict';
  /* 예전 주소(index.html#topic=…)로 들어오면 그 상황의 안내 화면으로 보낸다 */
  const old = /^#topic=([\w-]+)/.exec(location.hash);
  if (old) { location.replace(`topics.html?id=${old[1]}`); return; }

  const L = window.LAW, G = window.LawGuide;
  const { $, esc, fmtN, json, dotDate } = L;
  const S = { map: new Map(), guide: null, manifest: null, content: {} };

  const MOSAIC = [['deposit', 'x2'], ['traffic', ''], ['phishing', ''], ['divorce', 'y2'], ['industrial-accident', ''], ['commercial-lease', ''], ['drunk-driving', ''], ['wages', 'x2'], ['noise', '']];
  const MORE = ['school-violence', 'loan', 'refund', 'criminal-procedure', 'medical', 'defect', 'admin-disposition', 'debt-relief'];
  const count = t => `${esc(t.name)}${t.legal ? ` ${fmtN(t.legal)}건` : ''}`;

  function renderSearch() {
    const form = $('#searchForm'), input = $('#q');
    form.addEventListener('submit', e => {
      e.preventDefault();
      if (!input.value.trim()) { if (window.LDSMotion) window.LDSMotion.shake(input); input.focus(); return; }
      L.openSearch(input.value);
    });
  }
  function renderTracks() { G.mountTracks($('#tracks'), S.guide); }
  function renderMosaic() {
    $('#mosaic').innerHTML = MOSAIC.map(([id, c]) => [S.map.get(id), c]).filter(([t]) => t).map(([t, c]) => `<li class="${c}"><a href="${G.topicUrl(t.id)}">${G.photo(t.photo, c === 'x2' ? '(max-width:760px) 92vw, 600px' : '(max-width:760px) 46vw, 300px')}<span class="cap"><b>${esc(t.say)}</b><span>${count(t)}</span></span></a></li>`).join('');
  }
  function renderMore() {
    $('#moreTopics').innerHTML = MORE.map(id => S.map.get(id)).filter(Boolean).map(t => `<li><a href="${G.topicUrl(t.id)}">${G.photo(t.photo, '(max-width:760px) 46vw, 300px')}<h3>${esc(t.say)}</h3><span>${count(t)}</span></a></li>`).join('');
  }
  function renderDeadlines() {
    $('#deadlines').innerHTML = S.guide.deadlines.filter(d => d.home).map(d => G.deadlineRow(d, d.id === 'dismissal-relief')).join('');
  }
  function renderAll31() {
    $('#allTopics').innerHTML = S.guide.cats.map(c => `<li><h3>${esc(c.name)}</h3>${c.topics.map(id => S.map.get(id)).filter(Boolean).map(t => `<a href="${G.topicUrl(t.id)}">${esc(t.name)}</a>`).join('')}</li>`).join('');
  }

  /* 오늘의 판결 — content.json 이 날짜별로 배정한 판결을 그대로 쓴다. 오늘 것이 없으면 배정된 것 중 가장 최근 것. */
  const seoulDay = (off = 0) => new Date(Date.now() + 9 * 36e5 - off * 864e5).toISOString().slice(0, 10);
  function renderLesson() {
    const by = new Map((S.content.lessons || []).map(l => [l.date, l]));
    const days = Array.from({ length: 7 }, (_, i) => seoulDay(6 - i)).filter(d => by.has(d));
    if (!days.length) { $('#today').hidden = true; return; }
    const show = d => {
      const l = by.get(d);
      const seq = String(l.id || '').replace(/^prec:/, '');
      const point = String((l.issues || [])[0] || l.case_name || '').split(' / ')[0].replace(/\((적극|소극|한정 ?적극|한정 ?소극|원칙적 ?적극|원칙적 ?소극)\)\s*$/, '').trim();
      $('#todayText').innerHTML = `<p class="ey2">${d === seoulDay() ? '오늘의 판결' : `${+d.slice(5, 7)}월 ${+d.slice(8)}일의 판결`} · ${esc(l.topic_name || '')}</p>
        <h2><a href="cases.html?t=prec&id=${encodeURIComponent(seq)}&y=${encodeURIComponent((l.decided || '').slice(0, 4))}">${esc(point)}</a></h2>
        <p>${esc(l.court || '')} ${esc(l.case_no || '')} · ${esc(dotDate(l.decided))} 선고</p>`;
      $('#todayWeek').innerHTML = days.map(x => `<button type="button" data-day="${x}" aria-pressed="${x === d}" aria-label="${+x.slice(5, 7)}월 ${+x.slice(8)}일의 판결"><span>${'일월화수목금토'[new Date(`${x}T00:00:00Z`).getUTCDay()]}</span>${+x.slice(8)}</button>`).join('');
    };
    $('#todayWeek').addEventListener('click', e => {
      const b = e.target.closest('[data-day]'); if (!b) return;
      show(b.dataset.day);
      $(`[data-day="${b.dataset.day}"]`).focus({ preventScroll: true });
    });
    show(days[days.length - 1]);
  }

  /* 1심 실형 사건이 2심에서 어떻게 됐는지(scripts/build_case_analysis.py appeal_stats) */
  async function renderAppeal() {
    const a = (await json('data/analysis/meta.json').catch(() => null))?.appeal;
    const g = L.sampleGuard(a?.total);   // 표본 10건 미만은 숨기고 30건 미만은 참고치로 밝힌다
    if (!g.show) { $('#appeal').hidden = true; return; }
    const pct = n => Math.round(n / a.total * 100);
    $('#appealNums').innerHTML = [['줄었다', a.down], ['그대로였다', a.same], ['늘었다', a.up]].map(([l, n]) => `<li><b>${pct(n)}<small>%</small></b><span>${l}</span></li>`).join('');
    $('#appealNote').textContent = `1심에서 실형을 받고 2심 결과까지 확인된 ${fmtN(a.total)}건 기준입니다. 무죄나 집행유예로 바뀐 사건은 뺐습니다.${g.weak ? ` ${g.label}` : ''}`;
  }
  function renderFields() {
    const m = S.manifest; if (!m) { $('#fields').hidden = true; return; }
    const rows = Object.entries(m.categories || {}).sort((a, b) => b[1] - a[1]);
    const max = rows[0][1];
    $('#fieldTotal').textContent = fmtN(m.sum_lawgo);
    $('#fieldBars').innerHTML = rows.map(([k, n]) => `<li><a href="cases.html?cat=${encodeURIComponent(k)}"><span>${esc(k)}</span><i style="width:${Math.max(.6, n / max * 100)}%"></i><b>${fmtN(n)}</b></a></li>`).join('');
  }
  function renderContacts() {
    $('#contacts').innerHTML = S.guide.contacts.map(c => `<li><a href="tel:${esc(c.tel)}"><b>${esc(c.tel)}</b><span>${esc(c.name)}</span><small>${esc(c.for)}</small></a></li>`).join('');
  }

  async function boot() {
    L.mountChrome('home');
    renderSearch();
    ['#tracks', '#mosaic', '#deadlines', '#moreTopics'].forEach(s => { $(s).innerHTML = s === '#tracks' ? L.skel(3) : `<li>${L.skel(3)}</li>`; });
    const [guide, topics, manifest, content] = await Promise.all([
      G.load().catch(() => null), json('data/topics.json').catch(() => null),
      json('data/archive/manifest.json').catch(() => null), json('data/content.json').catch(() => null),
    ]);
    S.manifest = manifest; S.content = content || {}; S.guide = guide;
    L.showFreshness(manifest);
    if (guide && topics) {
      S.map = G.topicMap(guide, topics.topics, manifest);
      for (const f of [renderTracks, renderMosaic, renderMore, renderDeadlines, renderAll31, renderContacts]) { try { f(); } catch (e) { console.error(f.name, e); } }
    } else {
      $('#tracks').innerHTML = '<p class="empty" role="alert">안내 자료를 불러오지 못했습니다. 연결을 확인하고 새로고침해 주세요.</p>';
      ['#deadlines', '#moreTopics', '#mosaic'].forEach(s => { $(s).closest('section').hidden = true; });
    }
    for (const f of [renderLesson, renderFields, renderAppeal]) { try { const r = f(); if (r && r.catch) r.catch(e => console.error(f.name, e)); } catch (e) { console.error(f.name, e); } }
    const el = $('#ftStamp');
    if (el && manifest) el.innerHTML = L.tip(`소스: 법제처 국가법령정보센터·열린국회정보 OPEN API · 법원·헌재 공개 판례 · 데이터 갱신 ${dotDate((manifest.generated_at || '').slice(0, 10))}`, 'tip-d', '자료 출처와 갱신일');
    L.boot();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
