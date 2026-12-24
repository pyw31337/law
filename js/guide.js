/* 렛츠로 — 상황·절차·기한 화면이 함께 쓰는 조각 (data/guide.json · 사진 · 조문 창) */
window.LawGuide = (() => {
  'use strict';
  const L = window.LAW;
  const { $, esc, ic, tip, fmtN, dotDate, json } = L;
  const S = { statutes: null, lawCache: new Map() };

  /* ---------------------------------------------------------------- 조문 창 */
  const normLaw = s => String(s || '').replace(/[\sㆍ·.]/g, '').replace(/시행령$/, '');
  const LAW_ALIAS = {
    '전세사기피해자법': '전세사기피해자 지원 및 주거안정에 관한 특별법',
    '특정경제범죄법': '특정경제범죄 가중처벌 등에 관한 법률',
    '정보통신망법': '정보통신망 이용촉진 및 정보보호 등에 관한 법률',
    '통신사기피해환급법': '전기통신금융사기 피해 방지 및 피해자산 환급에 관한 특별법',
    '금융소비자보호법': '금융소비자 보호에 관한 법률',
  };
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

  /* '특정경제범죄법 제3조'처럼 이름에 '제'가 든 법령도 조문 앞에서만 끊는다. 조문이 아닌 근거는 단추로 만들지 않는다 */
  function basisHTML(basis) {
    const m = /^(.+?)\s*(제\d+조(?:의\d+)?)$/.exec(basis || '');
    return m ? `<button type="button" class="b" data-law="${esc(m[1])}" data-art="${esc(m[2])}">${esc(basis)} ${ic('arrow', 'sm')}</button>` : `<span class="s">${esc(basis || '')}</span>`;
  }

  /* ---------------------------------------------------------------- 사진 */
  /* 큰 사진(960~1920px)과 작은 사진(520px)을 화면 폭에 맞춰 고른다. 장식용이라 대체 글은 비운다. */
  function photo(name, sizes = '33vw', eager) {
    return `<img class="pic" src="img/ph/${name}.webp" srcset="img/ph/s/${name}.webp 520w, img/ph/${name}.webp ${/^(apt2?|mount)$/.test(name) ? 1920 : 960}w" sizes="${sizes}" alt="" decoding="async"${eager ? ' fetchpriority="high"' : ' loading="lazy"'}>`;
  }

  /* ---------------------------------------------------------------- 절차 노선 */
  const load = () => json('data/guide.json');
  const topicUrl = id => `topics.html?id=${encodeURIComponent(id)}`;
  function mountTracks(host, g, startId) {
    let t = g.tracks.find(x => x.id === startId) || g.tracks[0];
    let k = t.now;
    const draw = () => {
      const s = t.steps[k];
      host.innerHTML = `
        <div class="tk-tab" role="group" aria-label="절차 종류">${g.tracks.map(x => `<button type="button" data-track="${x.id}" aria-pressed="${x === t}">${esc(x.name)}</button>`).join('')}</div>
        <ol class="tk">${t.steps.map((x, i) => `<li><button type="button" data-step="${i}" aria-pressed="${i === k}">${photo(x.photo, '(max-width:760px) 110px, 230px')}<i class="tk-d"></i><span class="tk-t"><b>${esc(x.name)}</b><span>${esc(x.short)}</span></span></button></li>`).join('')}</ol>
        <div class="tk-now" aria-live="polite"><div><b>${esc(t.title)} · ${esc(s.name)}</b><p>${esc(s.desc)}</p></div>
          <div class="tk-act">${s.law ? `<button type="button" class="btn line" data-law="${esc(s.law)}" data-art="${esc(s.art)}">${esc(s.law)} ${esc(s.art)}</button>` : ''}${s.deadline ? `<a class="btn line" href="guide.html?d=${esc(s.deadline)}#calc">마감일 계산</a>` : ''}<a class="btn line" href="${topicUrl(t.topic)}">자세한 안내</a></div></div>`;
    };
    host.addEventListener('click', e => {
      const a = e.target.closest('[data-track]'), b = e.target.closest('[data-step]');
      if (!a && !b) return;
      if (a) { t = g.tracks.find(x => x.id === a.dataset.track); k = t.now; } else k = +b.dataset.step;
      draw();
      const again = host.querySelector(a ? `[data-track="${t.id}"]` : `[data-step="${k}"]`);
      if (again) again.focus({ preventScroll: true });
    });
    draw();
  }

  /* ---------------------------------------------------------------- 기한 */
  const UNIT = { d: '일', m: '개월', y: '년' };
  const span = d => (d.unit === 'd' && d.n === 14 && d.expect === '2주' ? '2주' : `${d.n}${UNIT[d.unit]}`);
  function deadlineRow(d, hot) {
    return `<li${hot ? ' class="hot"' : ''}><a href="guide.html?d=${esc(d.id)}#calc">${photo(d.photo, '110px')}<span class="dl-n"><b>${esc(d.name)}</b><span>${esc(d.since)}부터</span></span><strong>${span(d)}</strong></a></li>`;
  }
  /* 첫날은 세지 않고(민법 157조·형사소송법 66조), 달·해로 정한 기간은 같은 날짜에 끝나며 그 날이 없으면 그 달 말일이다(민법 160조).
     마지막 날이 토·일이면 다음 평일로 넘긴다(민법 161조). 설·추석 같은 공휴일은 넣지 않아 화면에서 따로 알린다. */
  function dueDate(iso, n, unit) {
    const [y, m, d] = iso.split('-').map(Number);
    let r;
    if (unit === 'd') r = new Date(Date.UTC(y, m - 1, d + n));
    else {
      const mm = m - 1 + (unit === 'y' ? n * 12 : n);
      const last = new Date(Date.UTC(y, mm + 1, 0)).getUTCDate();
      r = new Date(Date.UTC(y, mm, Math.min(d, last)));
    }
    const raw = new Date(r);
    while (r.getUTCDay() === 0 || r.getUTCDay() === 6) r.setUTCDate(r.getUTCDate() + 1);
    return { due: r, raw, moved: +raw !== +r };
  }

  document.addEventListener('click', e => {
    const lw = e.target.closest('[data-law]');
    if (lw) { L.motionOpen(lw, () => openStatute(lw.dataset.law, lw.dataset.art || '')); return; }
    const rs = e.target.closest('[data-retry-statute]');
    if (rs) { L.closeModal(); openStatute(rs.dataset.law, rs.dataset.art || ''); }
  });

  /* 상황 이름·질문·사진·건수를 한 줄로 */
  function topicMap(g, topics, manifest) {
    const say = new Map(g.topics.map(t => [t.id, t]));
    const cnt = new Map((manifest?.topics || []).map(t => [t.id, t.counts]));
    return new Map(topics.map(t => {
      const c = cnt.get(t.id) || {};
      return [t.id, { ...t, say: say.get(t.id)?.say || t.name, photo: say.get(t.id)?.photo || 'paper', legal: (c.prec || 0) + (c.detc || 0) + (c.expc || 0) + (c.decc || 0) }];
    }));
  }
  return { load, photo, mountTracks, deadlineRow, dueDate, span, topicUrl, topicMap, openStatute, basisHTML };
})();
