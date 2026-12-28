/* 렛츠로 전용 마이페이지 — 내 기록(하트·최근 본·검색) · 알림 · 화면 설정 · 계정
   공용 lets-mypage.js 를 쓰지 않는다. 로그인은 렛츠 통합 로그인(LetsAuth)만 쓴다.
   · 이 브라우저 기록(최근 본 판례·법령, 최근 본 법령, 검색어)은 LAW.recent*(localStorage)
   · 계정 기록(하트한 판례·법령, 화면 방문)은 LetsAuth.myLikes / myViews (렛츠 계정) */
(() => {
  'use strict';
  const L = window.LAW;
  /* lets-auth.js 는 defer 로 실린다 — 이 파일이 실행될 때는 아직 없으므로 boot(DOMContentLoaded)에서 받는다 */
  let A = null;
  const { $, esc, ic, dotDate, relTime, fmtN } = L;

  const PROV = { google: '구글', naver: '네이버', kakao: '카카오' };
  const S = {
    me: undefined,        // /auth/me 응답 { user, settings, providers, provider_emails }
    likes: undefined,     // undefined = 불러오는 중, null = 실패, [] = 없음
    views: undefined,
    notif: undefined,
    showAll: {},
    loading: false,
    loaded: false,
  };
  let pendingRename = null;
  let paintTimer = 0;

  const isLogged = () => !!(A && A.token && A.user);

  /* ---------------------------------------------------------------- 작은 형식 */
  const tagOf = t => L.TYPE_SHORT[t] || L.TYPE[t] || '자료';
  const typeName = t => L.TYPE[t] || '자료';
  const rel = at => relTime(at == null ? '' : at);
  const memberSince = iso => { const d = dotDate(String(iso || '').slice(0, 10)); return d ? `${d} 가입` : ''; };
  function likeMeta(rec) {
    const t = String(rec.item || '').split(':')[0];
    const org = rec.subtitle || typeName(t);
    return [org, rel(rec.at)].filter(Boolean).join(' · ');
  }
  function recentMeta(r) {
    const parts = [];
    if (r.org) parts.push(r.org);
    if (r.date) parts.push(dotDate(r.date));
    return [...parts, rel(r.at)].filter(Boolean).join(' · ');
  }
  function openItemFromLike(rec) {
    const key = String(rec.item || '');
    const i = key.indexOf(':');
    if (i < 1) return;
    const t = key.slice(0, i), seq = key.slice(i + 1);
    L.openItem({ t, seq, title: rec.title || typeName(t), org: rec.subtitle || typeName(t), date: '' });
  }

  /* ---------------------------------------------------------------- 상태 맞추기 */
  function resetState() { S.me = undefined; S.likes = undefined; S.views = undefined; S.notif = undefined; S.showAll = {}; S.loaded = false; }

  function likesFromAuth() {
    const out = [];
    Object.keys((A && A.likes) || {}).forEach(k => {
      if (k.indexOf('law:') !== 0) return;
      out.push(Object.assign({ app: 'law', item: k.slice(4) }, A.likes[k]));
    });
    out.sort((a, b) => String(b.at || '').localeCompare(String(a.at || '')));
    return out;
  }

  function schedulePaint() {
    clearTimeout(paintTimer);
    paintTimer = setTimeout(() => {
      if (!isLogged()) { resetState(); paint(); return; }
      paint();
      if (!S.loaded && !S.loading) loadAll();
    }, 0);
  }

  async function loadAll() {
    if (!isLogged() || S.loading) return;
    S.loading = true;
    await Promise.all([
      A.myLikes({ app: 'law', limit: 200 }).then(x => { S.likes = Array.isArray(x) ? x : []; }).catch(() => { S.likes = null; }),
      A.myViews({ app: 'law', limit: 100 }).then(x => { S.views = Array.isArray(x) ? x : []; }).catch(() => { S.views = null; }),
      A.me().then(m => { S.me = m; }).catch(() => { S.me = null; }),
      A.notifyPrefs().then(n => { S.notif = n; }).catch(() => { S.notif = null; }),
    ]);
    S.loading = false;
    S.loaded = true;
    if (isLogged()) paint();
  }

  /* ---------------------------------------------------------------- 조각: 하위 메뉴 · 숫자 */
  function paintSub(logged) {
    const host = $('#meSub');
    if (!host) return;
    const links = logged
      ? [['#sec-saved', '관심 목록'], ['#sec-recent', '최근 본'], ['#sec-laws', '최근 본 법령'], ['#sec-search', '검색 기록'], ['#sec-notify', '알림·설정'], ['#sec-account', '계정']]
      : [['#sec-recent', '최근 본'], ['#sec-laws', '최근 본 법령'], ['#sec-search', '검색 기록'], ['#sec-display', '화면 설정']];
    host.innerHTML = links.map(([h, t]) => `<a href="${h}">${t}</a>`).join('');
  }

  function counts() {
    const items = L.recentItems(), laws = L.recentLaws(), hist = L.searchHistory();
    const likes = Array.isArray(S.likes) ? S.likes.length : null;
    return { likes, items: items.length, laws: laws.length, hist: hist.length };
  }

  function paintCounts(logged) {
    const el = $('#meCounts');
    if (!el) return;
    if (!logged) { el.hidden = true; el.innerHTML = ''; return; }
    const c = counts();
    el.hidden = false;
    el.innerHTML = `<span><b>${c.likes == null ? '—' : fmtN(c.likes)}</b>하트한 판례·법령</span>`
      + `<span><b>${fmtN(c.items)}</b>최근 본</span>`
      + `<span><b>${fmtN(c.hist)}</b>검색어</span>`;
  }

  /* ---------------------------------------------------------------- 조각: 목록 */
  function likeRows() {
    if (S.likes === undefined) return `<div class="me-load">${L.skel(2)}</div>`;
    if (S.likes === null) return `<p class="me-empty">관심 목록을 불러오지 못했습니다. 연결을 확인한 뒤 새로고침해 주세요.</p>`;
    if (!S.likes.length) {
      return `<div class="me-empty"><b>아직 하트한 판례·법령이 없습니다.</b><br>판례·결정·해석을 열고 하트를 누르면 여기에 모입니다.<br><a class="more2" href="cases.html">판결 찾기</a><a class="more2" href="statutes.html">법령 조문 보기</a></div>`;
    }
    const all = S.likes;
    const list = S.showAll.likes ? all : all.slice(0, 8);
    return `<ul class="me-list">${list.map(rec => {
      const t = String(rec.item || '').split(':')[0];
      const hb = (A && typeof A.likeButton === 'function')
        ? A.likeButton(rec.item, { title: rec.title || '', subtitle: rec.subtitle || '', url: rec.target_url || '' })
        : '';
      return `<li class="me-row">
        <span class="me-tag">${esc(tagOf(t))}</span>
        <button type="button" class="me-open" data-open-saved="${esc(rec.item || '')}"><b>${esc(rec.title || '제목 없음')}</b><span class="me-meta">${esc(likeMeta(rec))}</span></button>
        ${hb}
      </li>`;
    }).join('')}</ul>`
      + (all.length > 8 && !S.showAll.likes ? `<div class="pager"><button type="button" data-showmore="likes">${fmtN(all.length - 8)}건 더 보기</button></div>` : '');
  }

  function localRecentRows(logged) {
    const items = L.recentItems();
    if (!items.length) {
      return `<div class="me-empty"><b>아직 이 브라우저에서 열어 본 판례·법령이 없습니다.</b><br>${logged ? '판례를 열면 여기에 남아 다른 기기에서도 이어 볼 수 있습니다.' : '로그인하면 다른 기기에서 본 것까지 이어집니다.'}<br><a class="more2" href="cases.html">판례 찾아보기</a><a class="more2" href="statutes.html">법령 조문 보기</a></div>`;
    }
    const list = S.showAll.recent ? items : items.slice(0, 6);
    const rows = list.map(r => {
      const it = { t: r.t, seq: r.seq, title: r.title, org: r.org || '', date: r.date || '', no: r.no || '' };
      return `<li class="me-row">
        <span class="me-tag">${esc(tagOf(r.t))}</span>
        <button type="button" class="me-open" data-open-local='${esc(JSON.stringify(it))}'><b>${esc(r.title || '제목 없음')}</b><span class="me-meta">${esc(recentMeta(r))}</span></button>
      </li>`;
    }).join('');
    return `<ul class="me-list">${rows}</ul>`
      + (items.length > 6 && !S.showAll.recent ? `<div class="pager"><button type="button" data-showmore="recent">${fmtN(items.length - 6)}건 더 보기</button></div>` : '');
  }

  function serverViewRows() {
    if (S.views === undefined) return '';
    if (!S.views || !S.views.length) return '';
    const views = S.views.filter(v => v && v.target_url && !/\/me\.html/i.test(v.target_url));
    if (!views.length) return '';
    const list = S.showAll.views ? views : views.slice(0, 5);
    const titleOf = v => String(v.title || '화면').replace(/\s*[—–-]\s*렛츠로\s*$/, '').trim() || '화면';
    const rows = list.map(v => `<li class="me-row">
        <span class="me-tag">화면</span>
        <a class="me-open" href="${esc(v.target_url)}"><b>${esc(titleOf(v))}</b><span class="me-meta">${esc(rel(v.at))}</span></a>
        <span class="me-x" aria-hidden="true">${ic('arrow', 'sm')}</span>
      </li>`).join('');
    return `<h3 class="me-subh">다른 기기에서 본 화면</h3>
      <p class="me-desc" style="margin-bottom:10px">렛츠 계정에 남은 최근 방문 화면입니다.</p>
      <ul class="me-list">${rows}</ul>`
      + (views.length > 5 && !S.showAll.views ? `<div class="pager"><button type="button" data-showmore="views">${fmtN(views.length - 5)}건 더 보기</button></div>` : '');
  }

  function lawRows() {
    const laws = L.recentLaws();
    if (!laws.length) {
      return `<div class="me-empty"><b>아직 조문을 열어 본 법령이 없습니다.</b><br>법령 화면에서 법을 고르면 여기에 남습니다.<br><a class="more2" href="statutes.html">법령 조문 보기</a></div>`;
    }
    const list = S.showAll.laws ? laws : laws.slice(0, 6);
    const rows = list.map(x => `<li class="me-row">
        <span class="me-tag">법령</span>
        <a class="me-open" href="statutes.html?law=${encodeURIComponent(x.id)}"><b>${esc(x.name || '법령')}</b><span class="me-meta">${x.count ? `${fmtN(x.count)}조 · ` : ''}${esc(rel(x.at))}</span></a>
        <span class="me-x" aria-hidden="true">${ic('arrow', 'sm')}</span>
      </li>`).join('');
    return `<ul class="me-list">${rows}</ul>`
      + (laws.length > 6 && !S.showAll.laws ? `<div class="pager"><button type="button" data-showmore="laws">${fmtN(laws.length - 6)}건 더 보기</button></div>` : '');
  }

  function searchRows() {
    const hist = L.searchHistory();
    if (!hist.length) {
      return `<div class="me-empty"><b>아직 검색 기록이 없습니다.</b><br>홈이나 머리말 검색에서 찾아본 말이 여기에 남습니다.<br><a class="more2" href="index.html">홈에서 찾아보기</a></div>`;
    }
    const list = S.showAll.search ? hist : hist.slice(0, 8);
    const rows = list.map(x => `<li class="me-row">
        <span class="me-tag">검색</span>
        <a class="me-open" href="index.html?q=${encodeURIComponent(x.q)}"><b>‘${esc(x.q)}’</b><span class="me-meta">${esc(rel(x.at))} · 다시 찾기</span></a>
        <span class="me-x" aria-hidden="true">${ic('arrow', 'sm')}</span>
      </li>`).join('');
    return `<ul class="me-list">${rows}</ul>`
      + (hist.length > 8 && !S.showAll.search ? `<div class="pager"><button type="button" data-showmore="search">${fmtN(hist.length - 8)}건 더 보기</button></div>` : '');
  }

  /* ---------------------------------------------------------------- 조각: 프로필 · 간편 로그인 */
  function providersHTML() {
    if (S.me === undefined) return '<span class="me-prov off">확인 중…</span>';
    if (S.me === null) return '<span class="me-prov off">연결 상태를 확인하지 못했습니다</span>';
    const linked = Array.isArray(S.me.providers) ? S.me.providers : [];
    const canLink = Object.prototype.hasOwnProperty.call(S.me, 'provider_emails');
    const emails = S.me.provider_emails || {};
    return Object.keys(PROV).map(p => {
      if (linked.includes(p)) {
        return `<span class="me-prov on">${PROV[p]} 연결됨${emails[p] ? ` · ${esc(emails[p])}` : ''}</span>`;
      }
      if (!canLink) return `<span class="me-prov off">${PROV[p]} 미연결</span>`;
      return `<button type="button" class="me-prov" data-link="${p}">${PROV[p]} 연결하기</button>`;
    }).join('');
  }

  function profileHTML() {
    const u = (S.me && S.me.user) || (A && A.user) || {};
    const initial = String(u.name || u.email || '?').trim().slice(0, 1).toUpperCase();
    const since = memberSince(u.created_at);
    return `<section class="me-profile" aria-label="내 렛츠 계정">
      <div class="me-who">
        <span class="me-av" aria-hidden="true">${esc(initial)}</span>
        <div class="me-whotx">
          <p class="me-kicker">렛츠 통합 로그인</p>
          <h2 class="me-name" data-name>${esc(u.name || '이름 없음')}</h2>
          <p class="me-mail">${esc(u.email || '')}${since ? ` · ${esc(since)}` : ''}</p>
        </div>
        <button type="button" class="btn line sm" data-out>로그아웃</button>
      </div>
      <div class="me-links">
        <span class="me-lb">간편 로그인 연결</span>
        ${providersHTML()}
      </div>
    </section>`;
  }

  function statsHTML() {
    const c = counts();
    const cell = (href, n, label) => `<a class="me-stat" href="${href}"><b>${n == null ? '—' : fmtN(n)}</b><span>${label}</span></a>`;
    return `<div class="me-stats" aria-label="내 기록 한눈에">
      ${cell('#sec-saved', c.likes, '하트한 판례·법령')}
      ${cell('#sec-recent', c.items, '최근 본 판례·법령')}
      ${cell('#sec-laws', c.laws, '최근 본 법령')}
      ${cell('#sec-search', c.hist, '검색어')}
    </div>`;
  }

  function notifyHTML() {
    if (S.notif === undefined) return `<div class="me-load">${L.skel(2)}</div>`;
    if (S.notif === null) return '<p class="me-empty">알림 설정을 불러오지 못했습니다. 연결을 확인한 뒤 새로고침해 주세요.</p>';
    const p = (S.notif.apps && S.notif.apps.law) || S.notif.defaults || { inapp: true, email: false, push: false };
    const rows = [
      ['inapp', '앱 안 알림', '렛츠로 화면 안에서 새 소식을 알려 드립니다.'],
      ['email', '이메일', '렛츠 계정의 이메일로 받습니다.'],
      ['push', '기기 푸시', '브라우저 알림을 허용한 기기로 받습니다.'],
    ];
    return `<div class="me-set">${rows.map(([k, label, desc]) => `
      <div class="me-setrow">
        <div class="me-slb"><b>${label}</b><small>${desc}</small></div>
        <button type="button" class="me-sw" role="switch" aria-checked="${p[k] ? 'true' : 'false'}" aria-label="${label}" data-nk="${k}"></button>
      </div>`).join('')}</div>`;
  }

  function segHTML(key, label, opts) {
    const cur = (A && A.settings && A.settings[key]) || (key === 'theme' ? 'light' : 'md');
    return `<div class="me-seg" role="radiogroup" aria-label="${label}">${opts.map(([v, t]) =>
      `<button type="button" role="radio" data-seg="${key}" data-v="${v}" aria-checked="${cur === v}">${t}</button>`).join('')}</div>`;
  }

  function displayHTML() {
    return `<div class="me-set">
      <div class="me-setrow"><div class="me-slb"><b>다크 모드</b><small>기본은 밝은 흰 바탕입니다. 렛츠 시리즈 다른 서비스와 같은 설정을 씁니다.</small></div>
        ${segHTML('theme', '다크 모드', [['light', '밝게'], ['dark', '어둡게'], ['system', '시스템']])}</div>
      <div class="me-setrow"><div class="me-slb"><b>글자 크기</b><small>조문과 판결문을 읽기 편한 크기로 맞춥니다.</small></div>
        ${segHTML('font_scale', '글자 크기', [['sm', '작게'], ['md', '보통'], ['lg', '크게']])}</div>
    </div>`;
  }

  function accountHTML() {
    const u = (S.me && S.me.user) || (A && A.user) || {};
    return `<div class="me-set">
      <div class="me-arow">
        <span class="me-alb">이름</span><span class="me-avl" data-name>${esc(u.name || '—')}</span>
        <button type="button" class="btn line sm" data-rename>바꾸기</button>
      </div>
      <div class="me-arow">
        <span class="me-alb">이메일</span><span class="me-avl">${esc(u.email || '—')}</span>
      </div>
      <div class="me-arow">
        <span class="me-alb">계정 관리</span><span class="me-avl">비밀번호 변경·계정 삭제는 렛츠 계정 화면에서 합니다.</span>
        <button type="button" class="btn line sm" data-open-account>렛츠 계정 관리</button>
      </div>
      <div class="me-arow">
        <span class="me-alb">로그인 기기</span><span class="me-avl">이 기기에서 로그인되어 있습니다. 다른 기기의 로그인을 한 번에 끊을 수 있습니다.</span>
        <button type="button" class="btn line sm" data-revoke>다른 기기 로그아웃</button>
      </div>
      <div class="me-arow">
        <span class="me-alb">로그아웃</span><span class="me-avl">이 브라우저에서만 로그아웃합니다. 이 기기의 최근 본·검색 기록은 남습니다.</span>
        <button type="button" class="btn line sm" data-out>로그아웃</button>
      </div>
    </div>`;
  }

  /* ---------------------------------------------------------------- 화면 그리기: 로그인 상태 */
  function userHTML() {
    return `<div class="wrap me-wrap">
      ${profileHTML()}
      ${statsHTML()}

      <section class="me-sec" id="sec-saved" aria-labelledby="hSaved">
        <div class="me-h"><h2 id="hSaved">관심 목록<span class="me-n" data-n="likes">${Array.isArray(S.likes) ? fmtN(S.likes.length) : ''}</span></h2></div>
        <p class="me-desc">판례·헌재 결정·법령해석을 열고 하트를 누른 기록입니다. 렛츠 계정에 저장되어 다른 기기에서도 보입니다. 하트를 다시 누르면 빠집니다.</p>
        ${likeRows()}
      </section>

      <section class="me-sec" id="sec-recent" aria-labelledby="hRecent">
        <div class="me-h"><h2 id="hRecent">최근 본 판례·법령<span class="me-n">${fmtN(L.recentItems().length)}</span></h2>
          ${L.recentItems().length ? '<button type="button" class="me-link" data-clear="items">이 브라우저 기록 지우기</button>' : ''}</div>
        <p class="me-desc">이 브라우저에서 열어 본 판례·결정·해석입니다. 다시 누르면 그 자리에서 원문을 엽니다.</p>
        ${localRecentRows(true)}
        ${serverViewRows()}
      </section>

      <section class="me-sec" id="sec-laws" aria-labelledby="hLaws">
        <div class="me-h"><h2 id="hLaws">최근 본 법령<span class="me-n">${fmtN(L.recentLaws().length)}</span></h2>
          ${L.recentLaws().length ? '<button type="button" class="me-link" data-clear="laws">지우기</button>' : ''}</div>
        <p class="me-desc">법령 화면에서 조문을 열어 본 법입니다. 누르면 그 법의 조문으로 바로 갑니다.</p>
        ${lawRows()}
      </section>

      <section class="me-sec" id="sec-search" aria-labelledby="hSearch">
        <div class="me-h"><h2 id="hSearch">검색 기록<span class="me-n">${fmtN(L.searchHistory().length)}</span></h2>
          ${L.searchHistory().length ? '<button type="button" class="me-link" data-clear="search">지우기</button>' : ''}</div>
        <p class="me-desc">홈과 머리말 검색에서 찾아본 말입니다. 누르면 그 말로 다시 찾습니다.</p>
        ${searchRows()}
      </section>

      <section class="me-sec" id="sec-notify" aria-labelledby="hNotify">
        <div class="me-h"><h2 id="hNotify">알림 설정</h2></div>
        <p class="me-desc">렛츠로의 새 소식을 어떤 방법으로 받을지 정합니다. 렛츠 계정에 저장됩니다.</p>
        ${notifyHTML()}
      </section>

      <section class="me-sec" id="sec-display" aria-labelledby="hDisplay">
        <div class="me-h"><h2 id="hDisplay">화면 설정</h2></div>
        ${displayHTML()}
      </section>

      <section class="me-sec" id="sec-account" aria-labelledby="hAccount">
        <div class="me-h"><h2 id="hAccount">계정 관리</h2></div>
        <p class="me-desc">렛츠 통합 로그인 계정입니다. 렛츠인슈·렛츠에셋 등 렛츠 시리즈와 같은 계정을 씁니다.</p>
        ${accountHTML()}
      </section>
    </div>`;
  }

  /* ---------------------------------------------------------------- 화면 그리기: 비로그인 */
  function guestHTML() {
    return `
    <section class="band me-guest" aria-label="렛츠 통합 로그인 안내">
      <img class="pic" src="img/ph/desk.webp" srcset="img/ph/s/desk.webp 520w, img/ph/desk.webp 960w" sizes="100vw" alt="" decoding="async" loading="lazy">
      <div class="wrap">
        <p class="me-kicker">렛츠 통합 로그인</p>
        <h2>찾아본 판례와 하트한 판결,<br>다음에도 여기서 이어집니다</h2>
        <p class="me-lede">로그인하면 하트한 판례·법령과 최근 본 기록, 검색 기록이 렛츠 계정에 모여 다른 기기에서도 이어집니다. 렛츠인슈·렛츠에셋과 같은 계정입니다.</p>
        <div class="me-guest-act">
          <button type="button" class="btn pri me-big" data-lauth="login">렛츠 통합 로그인 · 회원가입</button>
          <a class="btn ghost me-big" href="cases.html">판결부터 찾아보기</a>
        </div>
      </div>
    </section>
    <div class="wrap me-wrap">
      <ul class="me-why" aria-label="로그인하면 생기는 일">
        <li><b>01</b><strong>하트한 판례·법령</strong><span>마음에 드는 판결·결정·해석에 하트를 누르면 렛츠 계정에 모입니다.</span></li>
        <li><b>02</b><strong>최근 본·검색 기록</strong><span>어제 찾던 판례와 검색어를 다른 기기에서도 이어서 봅니다.</span></li>
        <li><b>03</b><strong>하나의 렛츠 계정</strong><span>렛츠인슈·렛츠에셋 등 렛츠 시리즈와 같은 계정으로 로그인합니다.</span></li>
      </ul>

      <section class="me-sec" id="sec-recent" aria-labelledby="hRecent">
        <div class="me-h"><h2 id="hRecent">이 브라우저에서 본 판례·법령<span class="me-n">${fmtN(L.recentItems().length)}</span></h2>
          ${L.recentItems().length ? '<button type="button" class="me-link" data-clear="items">지우기</button>' : ''}</div>
        <p class="me-desc">로그인하지 않아도 이 브라우저에서 연 판례·결정·해석이 여기에 남습니다(이 기기에만 저장).</p>
        ${localRecentRows(false)}
      </section>

      <section class="me-sec" id="sec-laws" aria-labelledby="hLaws">
        <div class="me-h"><h2 id="hLaws">이 브라우저에서 본 법령<span class="me-n">${fmtN(L.recentLaws().length)}</span></h2>
          ${L.recentLaws().length ? '<button type="button" class="me-link" data-clear="laws">지우기</button>' : ''}</div>
        ${lawRows()}
      </section>

      <section class="me-sec" id="sec-search" aria-labelledby="hSearch">
        <div class="me-h"><h2 id="hSearch">검색 기록<span class="me-n">${fmtN(L.searchHistory().length)}</span></h2>
          ${L.searchHistory().length ? '<button type="button" class="me-link" data-clear="search">지우기</button>' : ''}</div>
        ${searchRows()}
      </section>

      <section class="me-sec" id="sec-display" aria-labelledby="hDisplay">
        <div class="me-h"><h2 id="hDisplay">화면 설정</h2></div>
        <p class="me-desc">이 기기에만 적용됩니다. 로그인하면 렛츠 시리즈 모든 서비스에 같은 설정이 적용됩니다.</p>
        ${displayHTML()}
      </section>
    </div>`;
  }

  function paint() {
    const logged = isLogged();
    const body = $('#meBody');
    if (!body) return;
    pendingRename = null;
    paintSub(logged);
    paintCounts(logged);
    body.innerHTML = logged ? userHTML() : guestHTML();
  }

  /* ---------------------------------------------------------------- 동작 */
  function toast(msg) { if (A && A.toast) A.toast(msg); }

  function startRename(btn) {
    const vl = document.querySelector('#meBody .me-arow [data-name]');
    if (!vl || !btn) return;
    const cur = ((S.me && S.me.user) || (A && A.user) || {}).name || '';
    const inp = document.createElement('input');
    inp.type = 'text'; inp.className = 'inp me-rename-in'; inp.maxLength = 30; inp.value = cur;
    inp.setAttribute('aria-label', '이름');
    vl.replaceWith(inp);
    btn.textContent = '저장'; btn.dataset.rename = 'save';
    inp.focus(); inp.select();
    let busy = false;
    pendingRename = async () => {
      if (busy) return;
      const name = inp.value.trim();
      if (!name) { toast('이름을 입력해 주세요'); inp.focus(); return; }
      if (name === cur) { paint(); return; }
      busy = true;
      try {
        const u = await A.updateProfile({ name });
        if (S.me && u) S.me = Object.assign({}, S.me, { user: u });
        toast('이름을 바꿨습니다'); paint();
      }
      catch (e) { busy = false; toast((e && e.message) || '저장하지 못했습니다'); }
    };
    inp.addEventListener('keydown', e => {
      if (e.key === 'Enter') { e.preventDefault(); pendingRename && pendingRename(); }
      if (e.key === 'Escape') paint();
    });
  }

  async function toggleNotify(btn) {
    const key = btn.dataset.nk;
    const box = btn.closest('.me-set');
    if (!key || !box) return;
    const next = btn.getAttribute('aria-checked') !== 'true';
    btn.setAttribute('aria-checked', String(next));
    const patch = {};
    box.querySelectorAll('[data-nk]').forEach(x => { patch[x.dataset.nk] = x.getAttribute('aria-checked') === 'true'; });
    btn.disabled = true;
    try {
      const n = await A.setNotifyPref('law', patch);
      if (n) S.notif = n;
      toast('알림 설정을 저장했습니다');
    } catch (e) {
      btn.setAttribute('aria-checked', String(!next));
      toast((e && e.message) || '저장하지 못했습니다');
    } finally { btn.disabled = false; }
  }

  async function revokeOthers() {
    if (A.confirm) {
      const ok = await A.confirm('이 기기를 빼고 다른 기기의 로그인을 모두 끝낼까요?', { title: '다른 기기 로그아웃', ok: '로그아웃', danger: true });
      if (!ok) return;
    }
    try { await A.revokeSessions({ all_others: true }); toast('다른 기기를 로그아웃했습니다'); }
    catch (e) { toast((e && e.message) || '하지 못했습니다'); }
  }

  function clearLocal(which) {
    L.clearLocalRecords(which);
    const label = which === 'items' ? '최근 본 기록' : which === 'laws' ? '최근 본 법령' : which === 'search' ? '검색 기록' : '이 브라우저 기록';
    toast(label + '을(를) 지웠습니다');
    paint();
  }

  async function onClick(e) {
    const t = e.target;

    const lk = t.closest('[data-link]');
    if (lk) {
      const p = lk.dataset.link;
      lk.disabled = true;
      try { await A.linkProvider(p); }
      catch (err) { lk.disabled = false; toast((err && err.message) || '연결하지 못했습니다'); }
      return;
    }

    const sw = t.closest('[data-nk]');
    if (sw) { toggleNotify(sw); return; }

    const sg = t.closest('[data-seg]');
    if (sg) {
      const key = sg.dataset.seg, v = sg.dataset.v;
      const seg = sg.closest('.me-seg');
      if (seg) seg.querySelectorAll('button').forEach(x => x.setAttribute('aria-checked', String(x === sg)));
      A.setSettings({ [key]: v });
      if (isLogged()) toast('설정을 저장했습니다');
      return;
    }

    const sm = t.closest('[data-showmore]');
    if (sm) { S.showAll[sm.dataset.showmore] = true; paint(); return; }

    const cl = t.closest('[data-clear]');
    if (cl) { clearLocal(cl.dataset.clear); return; }

    const sv = t.closest('[data-open-saved]');
    if (sv) {
      const key = sv.dataset.openSaved;
      const rec = (S.likes || []).find(x => x.item === key);
      if (rec) { openItemFromLike(rec); }
      return;
    }

    const lo = t.closest('[data-open-local]');
    if (lo) {
      try { const it = JSON.parse(lo.dataset.openLocal); L.openItem(it); paint(); } catch (err) { /* noop */ }
      return;
    }

    const out = t.closest('[data-out]');
    if (out) { await A.logout(); return; }

    const rn = t.closest('[data-rename]');
    if (rn) {
      if (rn.dataset.rename === 'save') { pendingRename && pendingRename(); return; }
      startRename(rn); return;
    }

    if (t.closest('[data-open-account]')) {
      if (A.openPanel) A.openPanel('account');
      return;
    }

    if (t.closest('[data-revoke]')) { revokeOthers(); return; }

    /* [data-lauth="login"] 버튼은 lets-auth 가 직접 처리한다 */
  }

  function bind() {
    const body = $('#meBody');
    if (body) body.addEventListener('click', onClick);
    document.addEventListener('lets:settings', e => {
      const s = (e && e.detail) || (A && A.settings) || {};
      document.querySelectorAll('#meBody .me-seg button[data-seg]').forEach(x => {
        x.setAttribute('aria-checked', String(s[x.dataset.seg] === x.dataset.v));
      });
    });
  }

  function whenAuthReady() {
    return new Promise(resolve => {
      if (!A) { resolve(null); return; }
      if (A.ready) { resolve(A.user); return; }
      let done = false;
      const fin = u => { if (done) return; done = true; resolve(u); };
      A.on('ready', fin);
      setTimeout(() => fin(A.user), 3000);
    });
  }

  function boot() {
    A = window.LetsAuth || null;
    L.mountChrome('me');
    bind();
    if (A) {
      A.on('ready', schedulePaint);
      A.on('auth', () => {
        if (!isLogged()) resetState();
        else if (S.loaded) { S.likes = likesFromAuth(); }
        schedulePaint();
      });
      document.addEventListener('lets:likes', () => {
        if (!isLogged()) return;
        S.likes = likesFromAuth();
        schedulePaint();
      });
      whenAuthReady().then(() => schedulePaint());
    } else {
      paint();
    }
    paint();
    L.boot();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
