/* 렛츠로 v5 공통 — 머리말·꼬리말·검색·모달·자료 접근 (모든 페이지가 같은 템플릿을 쓴다) */
window.LAW = (() => {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ESC[c]);
  const safeUrl = u => (/^https?:\/\//i.test(u || '') ? u : '#');
  const fmtN = n => Number(n || 0).toLocaleString('ko-KR');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------------------------------------------------------------- LDS v5.9 §32 마이크로인터랙션
     애니메이션 CSS/JS 는 서비스에 복제하지 않고 공용 SDK(window.LDSMotion)만 부른다. */
  const motion = () => window.LDSMotion || window.LdsMotion || null;
  /* 공용 SDK(lds-motion.js)는 lets-auth.js 가 뒤늦게 싣는다. 그 전에 부른 요청은 SDK 가 오면 이어서 실행한다. */
  const motionWaiters = [];
  let motionTimer = 0;
  function whenMotion(fn) {
    const m = motion();
    if (m) { fn(m); return; }
    motionWaiters.push(fn);
    if (motionTimer) return;
    let tries = 0;
    motionTimer = setInterval(() => {
      const mm = motion();
      if (mm || ++tries > 100) {
        clearInterval(motionTimer); motionTimer = 0;
        if (!mm) return;
        motionWaiters.splice(0).forEach(f => { try { f(mm); } catch (e) { /* noop */ } });
      }
    }, 60);
  }
  /* 32-2 그 자리에서 펼치기 — 누른 항목의 자리에서 상세 모달(#mcard)이 이어서 펼쳐진다. */
  function motionOpen(src, fn, target = '#mcard') {
    const m = motion();
    if (m && m.expandInPlace && src && src.getBoundingClientRect) {
      try { return m.expandInPlace(src, fn, { target }); } catch (e) { /* SDK 오류 시 바로 연다 */ }
    }
    return Promise.resolve().then(fn);
  }
  /* 32-5 숫자 굴리기 — data-roll="1234" 자리의 숫자를 0 에서 목표값으로 굴린다. */
  function rollNumbers(root = document) {
    whenMotion(m => {
      if (!m.rollNumber) return;
      root.querySelectorAll('[data-roll]').forEach(el => {
        if (el.dataset.rolled) return;
        el.dataset.rolled = '1';
        const to = el.getAttribute('data-roll');
        if (to == null || to === '') return;
        const raw = String(to).replace(/,/g, '');
        const n = Number(raw);
        el.textContent = '0';
        if (raw !== '' && isFinite(n)) m.rollNumber(el, n, { group: true });
        else m.rollNumber(el, to);
      });
    });
  }
  /* 32-7 당기면 늘어나기 — 목록 컨테이너 전체를 내용으로 바인딩한다. */
  function bindPull(el) {
    if (!el) return;
    whenMotion(m => {
      if (!m.bindPull || el.__ldsPullBound) return;
      el.classList.add('lds-pull__content');
      el.setAttribute('data-lds-pull', '64');
      m.bindPull(el, { threshold: 64, content: el });
    });
  }
  /* 32-6 뼈대 먼저 보이기 — 공용 .lds-skeleton 그룹 마크업 */
  const skel = (rows = 4) => `<div class="lds-skeleton-group" aria-busy="true" aria-label="불러오는 중">`
    + `<span class="lds-skeleton lds-skeleton--title" aria-hidden="true"></span>`
    + Array.from({ length: rows }, () => `<span class="lds-skeleton lds-skeleton--text" aria-hidden="true"></span>`).join('')
    + `</div>`;
  /* 32-1 하트 터뜨리기 — 통합 로그인 SDK 좋아요 버튼에 공용 하트 버스트 훅을 붙인다. */
  function likeBtn(key, opts = {}) {
    const A = window.LetsAuth;
    if (!A || typeof A.likeButton !== 'function' || !key) return '';
    return A.likeButton(key, opts).replace('<button ', '<button data-lds-heart="true" ');
  }
  /* 로그인 상태에서 좋아요를 새로 누를 때 공용 하트 버스트를 띄운다.
     lets-auth 의 좋아요 클릭 처리(캡처 단계)가 전파를 멈추므로 캡처 단계에서 먼저 터뜨린다. */
  document.addEventListener('click', e => {
    const hb = e.target && e.target.closest ? e.target.closest('[data-lds-heart]') : null;
    if (!hb || hb.getAttribute('aria-pressed') === 'true') return;
    if (window.LetsAuth && !window.LetsAuth.token) return;
    const m = motion();
    if (m && m.heartBurst) m.heartBurst(hb, { size: 60 });
  }, true);

  /* 분석 정직 표기 가드 — 통계값(중앙값·비율 등)은 표본이 받쳐 줄 때만 보여 준다.
     n<10: 값 표시 금지(표본 부족만 표기) · 10≤n<30: 소표본 참고치로 약화 표시
     · 모든 값에 분모(n=) 병기. 원건수 자체는 사실값이라 이 가드 대상이 아니다. */
  function sampleGuard(n) {
    const c = Math.max(0, Math.floor(Number(n) || 0));
    if (c < 10) return { n: c, level: 'hidden', show: false, weak: false, label: `표본 부족 · n=${fmtN(c)}` };
    if (c < 30) return { n: c, level: 'weak', show: true, weak: true, label: `소표본 참고치 · n=${fmtN(c)}` };
    return { n: c, level: 'ok', show: true, weak: false, label: `n=${fmtN(c)}` };
  }

  const TYPE = { prec: '판례', detc: '헌재 결정', expc: '법령해석', decc: '행정심판', comm: '위원회 결정', spec: '조세·해양심판', rule: '행정규칙', ordin: '자치법규', form: '별표·서식', bill: '국회 의안' };
  const TYPE_SHORT = { prec: '판례', detc: '헌재', expc: '해석', decc: '행정심판', comm: '위원회', spec: '특별심판', rule: '행정규칙', ordin: '자치법규', form: '서식', bill: '의안' };
  const TYPE_IC = { prec: 'gavel', detc: 'landmark', expc: 'scroll', decc: 'landmark', comm: 'landmark', spec: 'landmark', rule: 'scroll', ordin: 'scroll', form: 'scroll', bill: 'bill' };
  const TYPE_PATH = { prec: 'precInfoP.do?precSeq=', detc: 'detcInfoP.do?detcSeq=', expc: 'expcInfoP.do?expcSeq=', decc: 'deccInfoP.do?deccSeq=' };

  /* 위원회 결정 등은 seq 가 '<대상>-<일련번호>[-<원문 화면 번호>]' 다(scripts/publish_extra.py) */
  const EXTRA_PATH = {
    nlrc: 'nlrcInfoP.do?mode=6&nlrcSeq=', ftc: 'ftcInfoP.do?mode=6&ftcSeq=', ppc: 'ppcInfoP.do?mode=8&ppcSeq=', acr: 'acrInfoP.do?mode=7&acrSeq=', nhrck: 'nhrckInfoP.do?mode=3&nhrckSeq=',
    fsc: 'fscInfoP.do?mode=6&cmtClsCd=460105&decsnDocDatSeq=', sfc: 'fscInfoP.do?mode=6&cmtClsCd=460105&decsnDocDatSeq=', kcc: 'kccInfoP.do?mode=6&cmtClsCd=460104&decsnDocDatSeq=',
    oclt: 'ocltInfoP.do?mode=6&cmtClsCd=460106&decsnDocDatSeq=', eiac: 'eiacInfoP.do?mode=6&cmtClsCd=460107&decsnDocDatSeq=', iaciac: 'iaciacInfoP.do?mode=6&cmtClsCd=460108&decsnDocDatSeq=', ecc: 'eccInfoP.do?mode=6&cmtClsCd=460109&decsnDocDatSeq=',
    ttSpecialDecc: 'specialDeccInfoP.do?mode=3&trbClsCd=360101&specialDeccSeq=', kmstSpecialDecc: 'specialDeccInfoP.do?mode=3&trbClsCd=360103&specialDeccSeq=',
    admrul: 'admRulLsInfoP.do?chrClsCd=010202&urlMode=admRulLsInfoP&admRulSeq=',
    ordin: 'ordinInfoP.do?urlMode=ordinScJoRltInfoR&viewCls=ordinInfoP&chrClsCd=010202&gubun=ELIS&ordinSeq=',
    licbyl: 'flDownload.do?flSeq=', admbyl: 'flDownload.do?flSeq=', ordinbyl: 'flDownload.do?gubun=ELIS&flSeq=',
  };

  const EXTRA = ['comm', 'spec', 'rule', 'ordin', 'form'];   // 연도별 목록 파일 없이 검색 색인만 있는 유형
  const yearList = (kind, y) => engine.year({ kind, y });
  function itemUrl(t, seq) {
    if (t === 'bill' || /^https?:/.test(seq)) return safeUrl(seq);
    const x = /^([a-zA-Z]+)-(\d+)(?:-(\d+))?$/.exec(seq);
    if (x && EXTRA_PATH[x[1]]) return `https://www.law.go.kr/LSW/${EXTRA_PATH[x[1]]}${x[3] || x[2]}`;
    const p = TYPE_PATH[t];
    return p ? `https://www.law.go.kr/LSW/${p}${encodeURIComponent(seq)}` : '#';
  }
  function dotDate(s) {
    if (!s) return '';
    const m = /(\d{4})[-.](\d{2})[-.](\d{2})/.exec(s);
    if (m) return m[1] === '0001' ? '' : `${m[1]}.${m[2]}.${m[3]}`;   // 법제처가 0001.01.01 로 주는 미상 날짜
    const d8 = /^(\d{4})(\d{2})(\d{2})$/.exec(String(s));   // 법제처 API 는 20260102 형식도 준다
    return d8 ? `${d8[1]}.${d8[2]}.${d8[3]}` : s;
  }
  function relTime(iso) {
    if (!iso) return '';
    const d = new Date(iso); if (isNaN(d)) return iso;
    const m = Math.round((Date.now() - d) / 60000);
    if (m < 60) return `${Math.max(1, m)}분 전`;
    if (m < 1440) return `${Math.round(m / 60)}시간 전`;
    return `${Math.round(m / 1440)}일 전`;
  }
  /* 신선도 — manifest generated_at이 24시간을 넘었거나 수집 상태를 확인하지
     못하면 최소 (i) 한 줄만 보여 준다(본문은 툴팁 안). 신선하면 ''을 돌려준다. */
  function freshnessHTML(manifest) {
    const bad = () => '자료 동기화를 확인하지 못했습니다. 최신 자료가 아닐 수 있어요. 잠시 뒤 새로고침해 주세요.';
    if (!manifest || !manifest.generated_at) return bad();
    const t = new Date(manifest.generated_at).getTime();
    if (isNaN(t)) return bad();
    const days = Math.floor((Date.now() - t) / 86400000);
    if (days < 1) return '';
    return `자료가 ${days}일 전입니다. 마지막 동기화 ${dotDate(String(manifest.generated_at).slice(0, 10))} — 최신 판례·의안이 아직 반영되지 않았을 수 있어요.`;
  }
  function showFreshness(manifest) {
    const el = $('#freshBanner');
    if (!el) return;
    const html = freshnessHTML(manifest);
    if (!html) return;
    el.innerHTML = tip(html, 'tip-d', '자료 신선도');
    el.classList.add('is-mini');
    el.hidden = false;
  }
  /* ---------------------------------------------------------------- 이 브라우저 기록
     마이페이지(me.html)가 읽는 내 기록이다. 로그인하지 않아도 이 브라우저에서 연 판례·법령,
     조문 화면, 검색어를 localStorage 에만 남긴다(서버로 보내지 않는다). 로그인하면 하트·화면 방문은
     렛츠 통합 로그인(LetsAuth)이 따로 계정에 저장한다. */
  const RECENT_ITEMS_KEY = 'law.recent.items.v1';
  const RECENT_LAWS_KEY = 'law.recent.laws.v1';
  const SEARCH_KEY = 'law.recent.search.v1';
  const readList = k => { try { const v = JSON.parse(localStorage.getItem(k) || '[]'); return Array.isArray(v) ? v.filter(Boolean) : []; } catch { return []; } };
  const writeList = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* 저장할 수 없는 브라우저 */ } };
  function recentItems() { return readList(RECENT_ITEMS_KEY); }
  function recordRecentItem(it) {
    if (!it || !it.t || it.seq == null) return;
    const title = String(it.hl || listHeadline(it) || it.title || '').trim();
    if (!title || title === '자료 보기') return;   // 주소만으로 열린 미리보기(제목 없음)는 남기지 않는다
    const key = `${it.t}:${it.seq}`;
    const row = { t: it.t, seq: String(it.seq), title: title.slice(0, 200), org: String(it.org || '').slice(0, 80),
      date: String(it.date || ''), no: String(it.no || ''), at: Date.now() };
    writeList(RECENT_ITEMS_KEY, [row, ...readList(RECENT_ITEMS_KEY).filter(x => `${x.t}:${x.seq}` !== key)].slice(0, 40));
  }
  function recentLaws() { return readList(RECENT_LAWS_KEY); }
  function recordRecentLaw(law) {
    if (!law || !law.id) return;
    const row = { id: String(law.id), name: String(law.name || '').slice(0, 120), count: Number(law.count || 0), at: Date.now() };
    writeList(RECENT_LAWS_KEY, [row, ...readList(RECENT_LAWS_KEY).filter(x => x.id !== row.id)].slice(0, 20));
  }
  function searchHistory() { return readList(SEARCH_KEY); }
  function recordSearch(q) {
    const t = String(q || '').replace(/\s+/g, ' ').trim().slice(0, 80);
    if (t.length < 2) return;
    writeList(SEARCH_KEY, [{ q: t, at: Date.now() }, ...readList(SEARCH_KEY).filter(x => x.q !== t)].slice(0, 15));
  }
  function clearLocalRecords(which) {
    if (which === 'items' || which === 'all') writeList(RECENT_ITEMS_KEY, []);
    if (which === 'laws' || which === 'all') writeList(RECENT_LAWS_KEY, []);
    if (which === 'search' || which === 'all') writeList(SEARCH_KEY, []);
  }

  const cache = new Map();
  async function json(path) {
    if (cache.has(path)) return cache.get(path);
    const p = (async () => {
      const r = await fetch(path, { cache: 'no-cache' });
      if (!r.ok) throw new Error(`${path} ${r.status}`);
      return /\.gz$/.test(path) ? window.LawSearch.unpack(await r.arrayBuffer()) : r.json();
    })();
    cache.set(path, p);
    try { return await p; } catch (e) { cache.delete(path); throw e; }
  }

  /* ------------------------------------------------------------------ 아이콘 */
  const ICONS = {
    'wine': '<path d="M8 22h8M12 15v7M12 15a5 5 0 0 0 5-5c0-2-.5-4-2-8H9c-1.5 4-2 6-2 8a5 5 0 0 0 5 5zM7.5 9h9"/>',
    'heart-crack': '<path d="M19 14c1.5-1.5 3-3.2 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.8 0-3 .5-4.5 2-1.5-1.5-2.7-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4 3 5.5l7 7z"/><path d="m12 5-2 4 4 3-2 4"/>',
    'child': '<circle cx="12" cy="7" r="4"/><path d="M5 21c0-4 3-7 7-7s7 3 7 7M10.5 8.3a2 2 0 0 0 3 0"/>',
    'droplet': '<path d="M12 3c4 4.5 6 7.5 6 11a6 6 0 0 1-12 0c0-3.5 2-6.5 6-11z"/>',
    'stethoscope': '<path d="M5 3H4a1 1 0 0 0-1 1v5a5 5 0 0 0 10 0V4a1 1 0 0 0-1-1h-1M8 14v2a5 5 0 0 0 10 0v-2"/><circle cx="18" cy="12" r="2"/>',
    'lock': '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    'helmet': '<path d="M3 18h18M5 18v-3a7 7 0 0 1 14 0v3M10 13V5h4v8"/>',
    'camera': '<path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13.5" r="3.5"/>',
    'alert': '<path d="M12 3 2 20h20zM12 10v4M12 17v.01"/>',
    'undo': '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
    'school': '<path d="M3 21h18M5 21V10l7-5 7 5v11M12 5V2h4v2h-4M10 21v-5h4v5M8.5 12h.01M15.5 12h.01"/>',
    'eye': '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/>',
    'coins': '<circle cx="9" cy="9" r="6"/><path d="M18.1 10.4A6 6 0 1 1 10.3 18M9 7v4"/>',
    'lifebuoy': '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="m5.6 5.6 3.6 3.6M14.8 14.8l3.6 3.6M18.4 5.6l-3.6 3.6M9.2 14.8l-3.6 3.6"/>',
    scale: '<path d="M12 3v18M7 21h10M4 7h16M12 3l-1 4h2z"/><path d="M5 7 2 14a3 3 0 0 0 6 0zM19 7l-3 7a3 3 0 0 0 6 0z"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    phone: '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>',
    'phone-off': '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/><path d="m3 3 18 18"/>',
    pause: '<path d="M9 5v14M15 5v14"/>',
    play: '<path d="M7 4v16l13-8z"/>',
    compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
    book: '<path d="M2 4h6a4 4 0 0 1 4 4v13a3 3 0 0 0-3-3H2zM22 4h-6a4 4 0 0 0-4 4v13a3 3 0 0 1 3-3h7z"/>',
    news: '<path d="M4 22h14a2 2 0 0 0 2-2V4H8v16a2 2 0 0 1-4 0V9h4"/><path d="M12 8h4M12 12h4M12 16h4"/>',
    users: '<circle cx="9" cy="8" r="4"/><path d="M2 21a7 7 0 0 1 14 0M16 4a4 4 0 0 1 0 8M22 21a7 7 0 0 0-4-6.3"/>',
    shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/><path d="m9 12 2 2 4-4"/>',
    'shield-check': '<path d="M12 3l8 3v6c0 4.5-3.4 8.2-8 9-4.6-.8-8-4.5-8-9V6l8-3z"/><path d="M8.5 12.2l2.4 2.4 4.6-4.8"/>',
    calendar: '<rect x="3.5" y="5" width="17" height="15.5" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    chart: '<path d="M3 3v18h18"/><path d="M7 15v3M11 10v8M15 12v6M19 6v12"/>',
    calc: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 11h.01M12 11h.01M16 11h.01M8 15h.01M12 15h.01M16 15v3M8 18h.01M12 18h.01"/>',
    gavel: '<path d="m14 13-7.5 7.5a2.1 2.1 0 0 1-3-3L11 10M16 16l6-6M8 8l6-6M9 7l8 8M21 11l-8-8"/>',
    car: '<path d="M5 17H3v-5l2-5h14l2 5v5h-2M3 12h18M9.5 17h5"/><circle cx="7.5" cy="17" r="2"/><circle cx="16.5" cy="17" r="2"/>',
    file: '<path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
    'file-warning': '<path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4M12 10v4M12 17v.01"/>',
    'home-alert': '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9v11h14V9M12 11v4M12 17.5v.01"/>',
    key: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="m10.7 12.3 9.3-9.3M16 7l3 3M19 4l2 2"/>',
    store: '<path d="M4 4h16l1 5H3zM5 9v11h14V9M10 20v-6h4v6"/><path d="M3 9a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0"/>',
    briefcase: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 13h18"/>',
    wallet: '<path d="M19 7V5a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H5a2 2 0 0 1-2-2V6"/><path d="M17 14h.01"/>',
    volume: '<path d="M11 5 6 9H3v6h3l5 4zM15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/>',
    'message-alert': '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M12 7v4M12 14v.01"/>',
    landmark: '<path d="M3 21h18M4 10h16M12 3 3 8h18zM6 10v8M10 10v8M14 10v8M18 10v8"/>',
    ext: '<path d="M14 4h6v6M10 14 20 4M19 13v6a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h6"/>',
    arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8v.01"/>',
    x: '<path d="M18 6 6 18M6 6l12 12"/>',
    scroll: '<path d="M8 21h11a2 2 0 0 0 2-2v-2H10v2a2 2 0 0 1-4 0V5a2 2 0 0 0-2-2 2 2 0 0 0-2 2v3h4"/><path d="M19 17V5a2 2 0 0 0-2-2H4M10 8h6M10 12h6"/>',
    link: '<path d="M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/>',
    bill: '<path d="M4 21V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v16l-3-2-2 2-2-2-2 2-2-2z"/><path d="M8 8h8M8 12h8M8 16h4"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    filter: '<path d="M3 6h18M7 12h10M11 18h2"/>',
  };
  const ic = (name, cls = '') => `<svg class="ic ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const sprite = () => `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>${
    Object.entries(ICONS).map(([k, d]) => `<symbol id="i-${k}" viewBox="0 0 24 24">${d}</symbol>`).join('')
  }</defs></svg>`;

  /* ------------------------------------------------------------------ 머리말 */
  /* 메뉴는 사람이 찾는 순서로: 무슨 일인지 → 언제까지인지 → 판결 → 법령 → 계산 → 도움.
     가까운 화면은 한 메뉴 아래로 묶고, 묶음 안에서는 화면 머리의 작은 메뉴로 오간다. */
  const NAV = [
    ['topics', 'topics.html', '상황', '무슨 일이 생겼는지로 찾기'],
    ['guide', 'guide.html', '절차와 기한', '다음 순서와 마감일 계산'],
    ['cases', 'cases.html', '판결', '판례·결정·해석 찾기', [['cases', 'cases.html', '판결 찾기'], ['people', 'people.html', '재판장과 인물']]],
    ['statutes', 'statutes.html', '법령', '조문과 새로 바뀌는 법', [['statutes', 'statutes.html', '법령 조문'], ['bills', 'bills.html', '새 법과 법안']]],
    ['tools', 'tools.html', '계산기', '형량·과실비율·계약서'],
    ['help', 'help.html', '도움', '상담 전화와 보험 분쟁', [['help', 'help.html', '상담 전화'], ['disputes', 'disputes.html', '보험 분쟁']]],
  ];
  const inGroup = (n, page) => n[0] === page || (n[4] || []).some(x => x[0] === page);
  function headerHTML(page) {
    const links = NAV.map(n =>
      `<a href="${n[1]}"${inGroup(n, page) ? ' class="on"' : ''}${n[0] === page ? ' aria-current="page"' : ''}>${n[2]}</a>`).join('');
    const mob = NAV.map(n => `<div class="mg"><a class="mt" href="${n[1]}"${n[0] === page ? ' aria-current="page"' : ''}><b>${n[2]}</b><span>${n[3]}</span></a>${
      (n[4] || []).slice(1).map(x => `<a class="ms" href="${x[1]}"${x[0] === page ? ' aria-current="page"' : ''}>${x[2]}</a>`).join('')}</div>`).join('');
    return `
<header class="hd" id="hd">
  <div class="wrap">
    <a class="logo" href="index.html" aria-label="Let's Law 홈">Let's Law</a>
    <nav class="nav" aria-label="주요 메뉴">${links}</nav>
    <div class="act">
      <button type="button" id="hdSearch" aria-label="판례·법령 검색">${ic('search')}<span class="lbl">검색</span></button>
      <span class="auth-slot" id="hdAuth" data-lets-slot></span>
      <button type="button" class="nav-toggle" id="navToggle" aria-label="메뉴 열기" aria-expanded="false" aria-controls="mobileMenu">${ic('menu')}</button>
    </div>
  </div>
  <div class="mobile-menu" id="mobileMenu"><div class="wrap">${mob}</div></div>
</header>`;
  }
  /* 묶음 안 이동 — 화면 머리(#subNav)에 넣는다 */
  function subNavHTML(page) {
    const g = NAV.find(n => n[4] && inGroup(n, page));
    return g ? g[4].map(x => `<a href="${x[1]}"${x[0] === page ? ' aria-current="page"' : ''}>${x[2]}</a>`).join('') : '';
  }

  function footerHTML() {
    const col = NAV.flatMap(n => n[4] ? n[4].map(x => [x[1], x[2]]) : [[n[1], n[2]]]);
    return `
<footer class="ft">
  <div class="wrap">
    <div class="ft-a"><b>Let's Law</b><p>공개된 판결과 법령을 모아 보여 드립니다. 법률 상담을 대신하지 않으니, 급하면 무료 상담 <a href="tel:132">132</a>로 전화하세요.</p><div id="ftStamp"></div></div>
    <ul class="ft-m">${col.map(([h, l]) => `<li><a href="${h}">${l}</a></li>`).join('')}</ul>
    <ul class="ft-m"><li><a href="https://pyw31337.github.io/news/" target="_blank" rel="noopener">뉴스보드</a></li><li><a href="https://pyw31337.github.io/people/" target="_blank" rel="noopener">렛츠피플</a></li><li><a href="https://pyw31337.github.io/insu/" target="_blank" rel="noopener">렛츠인슈</a></li><li><a href="help.html#photos">사진 출처</a></li></ul>
  </div>
</footer>`;
  }

  function mountChrome(page) {
    document.body.insertAdjacentHTML('afterbegin', sprite());
    const host = $('#site-header');
    if (host) host.outerHTML = headerHTML(page);
    const fhost = $('#site-footer');
    if (fhost) fhost.outerHTML = footerHTML();
    const sub = $('#subNav');
    if (sub) sub.innerHTML = subNavHTML(page);
    const tgl = $('#navToggle'), menu = $('#mobileMenu');
    if (tgl && menu) {
      tgl.addEventListener('click', () => {
        const on = menu.classList.toggle('on');
        tgl.setAttribute('aria-expanded', String(on));
        tgl.setAttribute('aria-label', on ? '메뉴 닫기' : '메뉴 열기');
        tgl.innerHTML = ic(on ? 'x' : 'menu');
        document.body.classList.toggle('menu-on', on);
      });
    }
    const hdSearch = $('#hdSearch');
    if (hdSearch) hdSearch.addEventListener('click', () => openSearch());
    // 상단 고정 헤더: 홈은 맨 위 히어로에서 투명, 스크롤하면 배경이 생긴다. 나머지는 흰 바탕
    const hd = $('#hd');
    if (hd && page !== 'home') hd.classList.add('solid');
    if (hd && page === 'home') {
      const hero = $('#top');
      const onScroll = () => { hd.classList.toggle('solid', scrollY > 8); };
      addEventListener('scroll', onScroll, { passive: true }); onScroll();
    }
    return { page };
  }

  /* ------------------------------------------------------------------ 모달 */
  let lastFocus = null;
  function openModal(html, hash) {
    const m = $('#modal');
    if (!m) return;
    lastFocus = document.activeElement;
    $('#mcard').innerHTML = `<button class="mx" type="button" aria-label="닫기" data-close>${ic('x')}</button>${html}`;
    m.classList.add('on');
    document.body.style.overflow = 'hidden';
    $('#mcard').scrollTop = 0;
    const x = $('#mcard .mx'); if (x) x.focus();
    if (hash) history.replaceState(null, '', hash);
  }
  function closeModal() {
    const m = $('#modal');
    if (!m) return;
    m.classList.remove('on');
    document.body.style.overflow = '';
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  /* ------------------------------------------------------------------ 항목 상세 */
  /* 사건부호로 형사 사건인지 가린다(scripts/case_extract.py is_criminal 과 같은 규칙). 번호를 모르면 null */
  const CRIMINAL_CODES = new Set('도 노 고단 고합 고정 고약 감도 감노 감고 전도 전노 전고 보도 보노 모 로 오 초기 초재 노합 노형공 형상 형공 형항 치도 치노 치고 도형상'.split(' '));
  function isCriminalNo(no) {
    const m = /\d{2,4}\s*-?\s*([가-힣]+)\s*-?\s*\d/.exec(no || '');
    return m ? CRIMINAL_CODES.has(m[1]) || CRIMINAL_CODES.has(m[1].replace(/^(?:준재|재)/, '')) : null;
  }
  /* 아는 것만 보여 준다. 판결문 전문을 분석해 둔 사건이면 형량·법조문을 뒤이어 채운다(fillCase). */
  function caseFactsHTML(it) {
    if (it.t !== 'prec') return '';
    return `<div class="cf-more" id="caseMore" data-seq="${esc(it.seq)}"></div>`;
  }
  const YEARS = y => { if (y >= 99) return '무기징역'; const n = Math.floor(y), m = Math.round((y - n) * 12); return `${n ? `${n}년` : ''}${m ? ` ${m}개월` : ''}`.trim(); };
  /* 사건 상세 팝업 — data/analysis/detail 레코드의 필드를 빠짐없이 보여준다. 없는 값은 섹션째 숨기고, 모르는 새 필드는 기타 기록에 그대로 풀어 보여준다. */   const CASE_FIELD_LABELS = { id: '사건 ID', kind: '사건 종류', title: '사건명', court: '법원', case_no: '사건번호', date: '선고일', instance: '심급', crime: '분류', result: '결과', grade: '형량 구간', region: '지역', places: '장소', targets: '대상', hl: '헤드라인', hl_src: '헤드라인 출처', sm: '요약', facts: '사건 경위', order: '주문', appeal: '원심', instance_sentences: '심급별 형량', statutes: '적용 법조문', persons: '맡은 사람들', judges: '재판부', prosecutors: '검사', counsel: '변호인', news: '뉴스 보도', years: '선고형량(년)', suspended: '집행유예 여부', text_len: '판결문 길이(자)', facts_span: '경위 추출 구간', order_span: '주문 추출 구간', raw: '원문 표기', life: '무기형 여부', law: '법령', article: '조', sub: '의', law_id: '법령 ID', past: '판결 당시 조문 여부', gone: '현행 조문 없음 여부', quote: '추출 원문', start: '시작 위치', end: '끝 위치', missing_reason: '추출하지 못한 이유', t: '제목', u: '주소', d: '날짜', s: '언론사' };   const hasVal = v => v !== null && v !== undefined && v !== '' && !(Array.isArray(v) && !v.length) && !(typeof v === 'object' && !Array.isArray(v) && !Object.keys(v).length);   function caseValueHTML(v) { if (!hasVal(v)) return ''; if (Array.isArray(v)) return '<ul class="cf-list">' + v.filter(hasVal).map(x => '<li>' + caseValueHTML(x) + '</li>').join('') + '</ul>'; if (typeof v === 'object') return '<dl class="cf-dl">' + Object.entries(v).filter(([, x]) => hasVal(x)).map(([k, x]) => '<div><dt>' + esc(CASE_FIELD_LABELS[k] || k) + '</dt><dd>' + caseValueHTML(x) + '</dd></div>').join('') + '</dl>'; if (typeof v === 'boolean') return v ? '예' : '아니오'; return esc(v).split(String.fromCharCode(10)).join('<br>'); }
   const caseSection = (title, inner) => inner ? '<section class="an-block cf-sec"><h4>' + esc(title) + '</h4>' + inner + '</section>' : '';   function caseRows(rows) { const r = rows.filter(([, v]) => hasVal(v)); return r.length ? '<dl class="cf-dl">' + r.map(([k, v]) => '<div><dt>' + esc(k) + '</dt><dd>' + caseValueHTML(v) + '</dd></div>').join('') + '</dl>' : ''; }   /* 인물 링크 — 렛츠피플 정확 이름 검색 샤드에서 이름이 정확히 같고 역할(재판부/검사/변호인)에 맞는 후보가 정확히 1명일 때만 연결한다. 동명이인 후보가 여럿이거나 역할이 맞지 않으면 일반 텍스트로 둔다. */   const PEOPLE_BASE = 'https://pyw31337.github.io/people';   const PERSON_ROLE_RE = { judges: /판사|대법관|대법원장|헌법재판관|재판관|법원/, prosecutors: /검사|검찰/, counsel: /변호사|법무법인|법률사무소/ };   const peopleShardCache = new Map();   function peopleExactRows(name) { const q = String(name || '').normalize('NFKC').toLowerCase().replace(/\s+/g, ' ').trim(); const bucket = Array.from(q).reduce((n, c) => (n * 31 + c.codePointAt(0)) % 256, 0).toString(16).padStart(2, '0'); if (!peopleShardCache.has(bucket)) peopleShardCache.set(bucket, fetch(PEOPLE_BASE + '/data/search/exact/' + bucket + '.json').then(r => r.ok ? r.json() : {}).catch(() => ({}))); return peopleShardCache.get(bucket).then(t => (t && t[q]) || []); }   function courtTerms(court) { const c = String(court || '').trim(); if (!c) return []; const terms = new Set([c]); terms.add(c.replace(/지법$/, '지방법원')); terms.add(c.replace(/고법$/, '고등법원')); terms.add(c.replace(/가법$/, '가정법원')); terms.add(c.replace(/행법$/, '행정법원')); if (c === '대법') terms.add('대법원'); return [...terms].filter(Boolean); }   async function resolveCasePerson(name, role, court) { const rows = await peopleExactRows(name); const exact = rows.filter(r => Array.isArray(r) && r[1] === name && r[0]); const roleText = r => [r[2], r[4], r[10], r[14], ...(Array.isArray(r[13]) ? r[13] : [])].join(' '); const fit = exact.filter(r => PERSON_ROLE_RE[role] && PERSON_ROLE_RE[role].test(roleText(r))); let cands = fit; const terms = courtTerms(court); if (terms.length) { const courtFit = fit.filter(r => terms.some(t => [r[4], r[10], r[14]].join(' ').includes(t))); if (courtFit.length) cands = courtFit; } if (cands.length !== 1) return null; const r = cands[0]; return { id: r[0], evidence: [r[4], r[10]].filter(Boolean).join(' · ') }; }   async function linkCasePeople(root = document, court = '') { const els = [...root.querySelectorAll('[data-case-person]')]; await Promise.all(els.map(async el => { const name = el.dataset.casePerson; const hit = await resolveCasePerson(name, el.dataset.caseRole, el.dataset.caseCourt || court).catch(() => null); if (!hit || !el.isConnected) return; const a = document.createElement('a'); a.className = 'cf-person-link'; a.href = PEOPLE_BASE + '/person.html?id=' + encodeURIComponent(hit.id); a.target = '_blank'; a.rel = 'noopener'; a.textContent = name; if (hit.evidence) a.title = '렛츠피플 · ' + hit.evidence; el.replaceWith(a); })); }   function casePersonHTML(name, role, court) { return '<span data-case-person="' + esc(name) + '" data-case-role="' + esc(role) + '" data-case-court="' + esc(court || '') + '">' + esc(name) + '</span>'; }   function caseDetailHTML(d) { if (!d || typeof d !== 'object') return ''; const handled = new Set(['title', 'court', 'case_no', 'date', 'instance', 'kind', 'crime', 'result', 'grade', 'region', 'places', 'targets', 'hl', 'sm', 'facts', 'order', 'appeal', 'instance_sentences', 'statutes', 'persons', 'news']); const basic = caseRows([['사건명', d.title], ['법원', d.court], ['사건번호', d.case_no], ['선고일', d.date ? dotDate(d.date) : ''], ['심급', d.instance ? d.instance + '심' : ''], ['사건 종류', d.kind === 'criminal' ? '형사' : d.kind === 'civil' ? '민사·행정·가사' : d.kind], ['분류', d.crime], ['결과', d.result], ['형량 구간', d.grade], ['지역', d.region], ['장소', d.places], ['대상', d.targets], ['헤드라인', d.hl], ['요약', d.sm]]); const tl = []; (Array.isArray(d.instance_sentences) ? d.instance_sentences : []).forEach(x => { if (x && hasVal(x)) tl.push({ inst: x.instance || 0, label: x.instance ? x.instance + '심' : '심급 미상', body: [x.raw, x.life ? '무기징역' : x.years ? YEARS(x.years) : ''].filter(Boolean).join(' · ') }); }); if (hasVal(d.appeal)) tl.push({ inst: 0, label: '원심', body: [d.appeal.raw, [d.appeal.court, d.appeal.date ? dotDate(d.appeal.date) : '', d.appeal.case_no].filter(Boolean).join(' ')].filter(Boolean).join(' · ') }); if (d.instance || d.years || d.result) tl.push({ inst: d.instance || 0, label: d.instance ? d.instance + '심 (이 판결)' : '이 판결', body: [[d.court, d.date ? dotDate(d.date) : '', d.case_no].filter(Boolean).join(' '), d.kind !== 'civil' && d.years ? YEARS(d.years) + (d.suspended ? ' · 집행유예' : ' · 실형') : '', d.result].filter(Boolean).join(' · ') }); tl.sort((a, b) => (a.inst || 99) - (b.inst || 99)); const timeline = tl.length ? '<ul class="cf-timeline">' + tl.map(x => '<li><span>' + esc(x.label) + '</span><b>' + esc(x.body) + '</b></li>').join('') + '</ul>' : ''; const statutes = (Array.isArray(d.statutes) ? d.statutes : []).filter(hasVal); const laws = statutes.length ? '<div class="an-laws">' + statutes.map(x => { const label = esc(x.law || '') + (x.article ? ' 제' + esc(x.article) + '조' + (x.sub ? '의' + esc(x.sub) : '') : '') + (x.past ? ' (판결 당시 조문)' : '') + (x.gone ? ' (현행 조문 없음)' : ''); return x.law_id && x.article ? '<a href="statutes.html?law=' + encodeURIComponent(x.law_id) + '&art=' + encodeURIComponent(x.article) + (x.sub ? '-' + encodeURIComponent(x.sub) : '') + '" target="_blank" rel="noopener">' + label + '</a>' : '<span>' + label + '</span>'; }).join('') + '</div>' + (statutes.some(x => x.past) ? '<p class="an-note">링크는 현행 조문입니다. 판결 당시 조문과 다를 수 있습니다.</p>' : '') : ''; const persons = d.persons && typeof d.persons === 'object' ? d.persons : {}; const roleRow = (arr, role, label) => Array.isArray(arr) && arr.filter(hasVal).length ? '<li><span>' + label + '</span><b>' + arr.filter(hasVal).map(n => casePersonHTML(n, role, d.court)).join(' · ') + '</b></li>' : ''; const knownRoles = new Set(['judges', 'prosecutors', 'counsel']); const extraRoles = Object.entries(persons).filter(([k, v]) => !knownRoles.has(k) && hasVal(v)).map(([k, v]) => '<li><span>' + esc(CASE_FIELD_LABELS[k] || k) + '</span><b>' + caseValueHTML(v) + '</b></li>').join(''); const peopleRows = roleRow(persons.judges, 'judges', '재판부') + roleRow(persons.prosecutors, 'prosecutors', '검사') + roleRow(persons.counsel, 'counsel', '변호인') + extraRoles; const people = peopleRows ? '<ul class="an-people">' + peopleRows + '</ul>' : ''; const news = (Array.isArray(d.news) ? d.news : []).filter(hasVal); const newsHTML = news.length ? '<ul class="an-news">' + news.map(n => '<li>' + (n.u ? '<a href="' + esc(safeUrl(n.u)) + '" target="_blank" rel="noopener"><b>' + esc(n.t || n.u) + '</b><span>' + esc([n.s, n.d].filter(Boolean).join(' ')) + '</span></a>' : '<b>' + esc(n.t || '') + '</b><span>' + esc([n.s, n.d].filter(Boolean).join(' ')) + '</span>') + '</li>').join('') + '</ul>' : ''; const rest = Object.entries(d).filter(([k, v]) => !handled.has(k) && hasVal(v)); const restHTML = rest.length ? '<details class="cf-rest"><summary>기타 기록 ' + rest.length + '개 필드</summary>' + caseRows(rest.map(([k, v]) => [CASE_FIELD_LABELS[k] || k, v])) + '</details>' : ''; return caseSection('기본 정보', basic) + caseSection('사건 경위', d.facts ? '<p class="cf-text">' + esc(d.facts) + '</p>' : '') + caseSection('심급별 형량 변화', timeline) + caseSection('주문', d.order ? '<p class="cf-text an-order">' + esc(d.order) + '</p>' : '') + caseSection('적용 법조문', laws) + caseSection('맡은 사람들', people) + caseSection('뉴스 보도', newsHTML) + restHTML; }   async function fillCase(it) {
    if (it.t !== 'prec' || !/^\d+$/.test(String(it.seq))) return;
    const all = await json(`data/analysis/detail/${Math.floor(Number(it.seq) / 1000)}.json`).catch(() => null);
    const d = all && all[it.seq], box = $('#caseMore');
    if (!d || !box || box.dataset.seq !== String(it.seq)) return;
    const big = d.kind === 'civil' ? '' : d.years ? YEARS(d.years) : '';
    box.innerHTML = (big ? '<div class="cf-big"><b>' + esc(big) + '</b><span>' + (d.suspended ? '집행유예' : '실형') + (d.instance ? ' · ' + esc(d.instance) + '심' : '') + '</span></div>' : '') + caseDetailHTML(d) + '<a class="more2" href="cases.html?case=' + encodeURIComponent(it.seq) + '">판결 분석 자세히 보기</a>'; linkCasePeople(box, d.court);


  }
  function itemBody(it) {
    const url = it.url || itemUrl(it.t, it.seq);
    return `<div class="mb-in">
      ${it.cat ? `<div class="m-p sm">${pic(catPic(it.cat, Number(it.seq) || 0), '(max-width:760px) 100vw, 800px')}</div>` : ''}
      <div class="mk"><span>${esc(TYPE[it.t] || '')}</span>${it.cat ? `<span style="color:var(--mute);font-weight:500">${esc(it.cat)}</span>` : ''}</div>
      <h3 id="mTitle">${esc(it.hl || it.title)}</h3>
      ${it.hl ? `<p class="an-raw" style="margin:4px 0 0;font-size:12px;color:var(--faint)">${isCriminalNo(it.no) ? '원문 죄명' : '사건명'} · ${esc(shortCaseTitle(it.title) || it.title)}${it.hn ? ' · 당시 보도' : ' · 자동 요약'}</p>` : ''}
      <div class="mm">${it.org ? `<span>${esc(it.org)}</span>` : ''}${it.no ? `<span class="num">${esc(it.t === 'prec' ? caseNo(it.no) : it.no)}</span>` : ''}${it.date ? `<span class="num">${esc(dotDate(it.date))}</span>` : ''}</div>
      ${it.snip ? `<p class="mbody">${esc(it.snip)}</p>` : `<p class="mbody" style="color:var(--mute)">요지 전문은 국가법령정보센터 원문에서 확인하세요.</p>`}
      ${caseFactsHTML(it)}
      <div class="mact"><a class="btn pri" href="${esc(safeUrl(url))}" target="_blank" rel="noopener">${it.t === 'form' ? '공식 파일 받기' : '공식 원문'} ${ic('ext', 'sm')}</a><button class="btn line" type="button" data-copy="${esc(location.origin + location.pathname)}#item=${esc(it.t)}:${esc(it.seq)}">${ic('link', 'sm')}링크 복사</button>${likeBtn(`${it.t}:${it.seq}`, { title: it.hl || it.title || '', subtitle: it.org || TYPE[it.t] || '', url: location.origin + location.pathname + `#item=${it.t}:${it.seq}` })}</div>
      ${it.t !== 'bill' ? `<div class="mact" style="margin-top:12px"><a class="btn line" href="tel:132">${ic('phone', 'sm')}무료 법률상담 132</a><a class="btn line" href="https://www.klac.or.kr/" target="_blank" rel="noopener">대한법률구조공단 ${ic('ext', 'sm')}</a></div>` : ''}
      <p class="mfoot">${ic('info')}법률 자문이 아닙니다</p>
    </div>`;
  }
  function openItem(it, srcEl) { recordRecentItem(it); return motionOpen(srcEl, () => { openModal(itemBody(it), `#item=${it.t}:${it.seq}`); fillCase(it); }); }

  /* ------------------------------------------------------------------ 목록 렌더 */
  /* 원문 죄명 나열 → 사람이 읽는 제목 (분석 화면과 같은 규칙) */
  const LAW_WRAP = [
    [/특정경제범죄가중처벌등에관한법률위반\s*\(([^)]+)\)/g, '$1'],
    [/특정범죄가중처벌등에관한법률위반\s*\(([^)]+)\)/g, '$1'],
    [/폭력행위등처벌에관한법률위반\s*\(([^)]+)\)/g, '$1'],
    [/(?:성폭력범죄의|아동·청소년의성보호에관한)처벌등에관한법률위반\s*\(([^)]+)\)/g, '$1'],
    [/[가-힣·]*(?:처벌법|특례법)위반\s*\(([^)]+)\)/g, '$1'],
    [/[가-힣·]*법위반\s*\(([^)]+)\)/g, '$1'],
    [/\{[^}]*\}/g, ''],
    [/\([^)]*(?:인정된|일부)[^)]*\)/g, ''],
    [/피고인\s*\d*\s*(?:외\s*\d*)?\s*에\s*대하여\s*인정된\s*죄명/g, ''],
    [/배상명령신청/g, ''],
  ];
  function cleanCaseTitle(raw) {
    let t = String(raw || '').replace(/\[[^\]]*\]/g, ' ').replace(/ㆍ/g, '·');
    for (const [re, rep] of LAW_WRAP) t = t.replace(re, rep);
    t = t.replace(/\s+/g, ' ').replace(/^[·.,\s]+/, '').trim();
    return [...new Set(t.split(/[.,]/).map(x => x.replace(/\s+/g, ' ').trim()).filter(Boolean))];
  }
  function shortCaseTitle(raw) {
    const parts = cleanCaseTitle(raw);
    if (!parts.length) return '';
    return parts.length > 2 ? `${parts.slice(0, 2).join(' · ')} 외 ${parts.length - 2}` : parts.join(' · ');
  }

  function toItem(t, rec) {
    if (t === 'bill') {
      return { t, seq: rec[0], title: rec[1], no: rec[2] || '', date: rec[3] || '', org: rec[4] || '',
        cat: rec[5] || '', snip: rec[6] || '', url: rec[7] || '' };
    }
    return { t, seq: rec[0], title: rec[1], no: rec[2] || '', date: rec[3] || '', org: rec[4] || '',
      cat: rec[5] || '', snip: rec[6] || '' };
  }
  /* ------------------------------------------------------------------ 목록 헤드라인
     목록 제목이 원문 판시 문장 그대로 길어 CSS 두 줄 말줄임(…)으로 잘리던 것을,
     리포 안의 실제 자료(원장 사건명·대법원이 붙인 [ ] 요지·저장된 헤드라인)만 써서
     말줄임표 없이 끝나는 한 문장 헤드라인으로 다듬는다. 원문에 없는 사실은 더하지 않는다. */
  const HL_TYPES = new Set(['prec', 'detc', 'expc', 'decc']);
  const hlNorm = s => String(s || '').replace(/ㆍ/g, '·').replace(/\u00a0/g, ' ').replace(/\s+/g, ' ').trim();
  const hlEllipsis = s => /…|\.\.\./.test(String(s || ''));

  function hlSplitBracket(title) {
    const t = hlNorm(title);
    const m = t.match(/^(.*?)\s*\[([^\[\]]+)\]?\s*$/);
    if (m && m[2].length >= 10 && !/인정된\s*죄명|변경된\s*죄명/.test(m[2])) return [m[1].trim(), m[2].trim(), !!/\]\s*$/.test(t)];
    return [t, '', true];
  }

  function hlStripParens(s) {
    const keep = (m, inner) => {
      if (/개정|이하|법률 제\s*\d+호|대통령령 제\s*\d+호|삭제/.test(inner)) return '';
      // 긴 괄호는 덜어 내되, 예외·부정처럼 결론을 바꾸는 말이 들어 있으면 남긴다
      return inner.length > 24 && !/제외|한정|다만|단,|않|아니|없|못/.test(inner) ? '' : m;
    };
    let prev = null;
    while (prev !== s) { prev = s; s = s.replace(/\(([^()]*)\)/g, keep); }
    return s.replace(/\s+/g, ' ').trim();
  }

  function hlNumbered(s) {
    const m = s.match(/(?:^|\s|(?<=[여부임다]))\s*(?:2\.(?!\d)|②)\s*/);
    const listed = /^(?:1\.|①)\s*/.test(s) || /②/.test(s);
    if (m && m.index > 4 && listed) {
      let first = s.slice(0, m.index).trim().replace(/^[ .,]+|[ .,]+$/g, '').replace(/^(?:1\.|①|가\.)\s*/, '');
      if (first.length >= 8) return first.endsWith('등') ? first : `${first} 등`;
    }
    return s.replace(/^(?:1\.|①)\s*/, '');
  }

  // 법률 문장이라 뜻이 같은 표현만 바꾼다. '이 사건'·'이 건'은 앞뒤가 띄어진 말일 때만 뗀다
  // ('임차인이 건물을' → '임차인물을', '상관없이 사건 계약은' → '상관없계약은' 같은 훼손 방지).
  const HL_SUBS = [
    [/[(（]\s*심리불속행[^)）]{0,6}[)）]\s*/g, ''],
    [/(?<![가-힣A-Za-z0-9])이 ?(?:사건|건)\s+/g, ''],
    [/\s*원고의 주장을 기각함/g, ' 원고 주장 기각'],
    [/원고들?의 주장은/g, '원고 주장은'], [/원고들?의 주장이/g, '원고 주장이'],
    [/\s*봄이 (?:타당|상당)(?:함|하다)\.?\s*$/g, ' 봄'],
    [/「([^」]*)」/g, '$1'],
  ];
  function hlPolish(s) {
    for (const [a, b] of HL_SUBS) s = s.replace(a, b);
    return s.replace(/\s+/g, ' ').trim().replace(/^[ .,]+|[ .,]+$/g, '');
  }
  function hlTidyIssue(s) {
    // '사건'은 '…문제 된 사건' 꼴에서만 함께 뗀다. '…를 선고한 사건'에서 떼면 말이 끊긴다
    s = s.replace(/\s*(등\s*)?여부(?:가| 등이)?\s*문제\s*된(?:\s*(?:사건|사안))?$/, (m, etc) => (etc ? ' 등 여부' : ' 여부'));
    s = s.replace(/\s*[이가]\s*문제\s*된(?:\s*(?:사건|사안))?$/, '');
    return s.replace(/^[ .,·]+|[ .,·]+$/g, '');
  }

  function hlVerdictOf(hl) {
    const m = String(hl || '').match(/,\s*(\d심(?:\s+[^,]+)?)$/);
    return m ? [hl.slice(0, m.index).trim(), m[1].trim()] : [String(hl || '').trim(), ''];
  }

  function precHeadline(title, hl, hn) {
    const [name, note, closed] = hlSplitBracket(title);
    const [body, verdict] = hlVerdictOf(hl);
    if (hl && !hlEllipsis(hl) && hl.length <= 48) return hl;
    // 당시 보도 헤드라인은 가운데 '…'가 말줄임이 아니라 쉼표 구실 — 쉼표로 바꿔 살린다
    if (hl && hlEllipsis(hl) && (hn || /…\s*\S/.test(hl.replace(/,\s*\d심[^,]*$/, '')))) return hlNorm(hl.replace(/\s*(?:…|\.\.\.)\s*/g, ', ')).replace(/,\s*,/g, ',');
    let src = '';
    if (note) src = note;
    else if (hl) {
      const frag = body.replace(/…|\.\.\./g, '').trim().replace(/^[ ,]+|[ ,]+$/g, '');
      // 잘린 형사 헤드라인 조각('… 피고인')은 뜻이 이어지지 않으므로 원문 죄명을 쓴다
      if (/피고인$/.test(frag) || frag.length < 14 || !closed) src = name;
      else src = name.length > frag.length ? name : frag;
    } else src = name;
    if (!closed && note) src = note;   // 원장 제목이 잘려 괄호가 닫히지 않은 경우도 [ ] 안 요지가 가장 온전하다
    src = hlNumbered(hlNorm(src));
    const cut = hlStripParens(src);
    if (cut.length >= 14 || src.length <= 20) src = cut;   // '손해배상(의)(혈우병 …)'처럼 괄호가 내용의 전부면 남긴다
    let head = hlTidyIssue(hlPolish(src));
    head = head.replace(/…|\.\.\./g, '').trim().replace(/^[ .,]+|[ .,]+$/g, '');
    if (!head) head = hlPolish(name);
    head = head.replace(/(청구한|구한|구하는|제기한|다툰)$/, '$1 사건');
    if (verdict && !head.endsWith(verdict)) head = `${head}, ${verdict}`;
    return head;
  }

  function expcHeadline(title) {
    let s = hlNorm(title);
    const m = s.match(/^(.{1,30}?)\s*-\s*(.+)$/);
    if (m && !/여부|법/.test(m[1])) s = m[2];
    s = s.replace(/\s*\([^()]*관련\)\s*$/, '');
    // 원장 제목이 중간에서 끝나 괄호가 닫히지 않은 경우, 끝의 관련 법령 괄호만 덜어 낸다
    if ((s.match(/\(/g) || []).length > (s.match(/\)/g) || []).length) s = s.replace(/\s*\([^()]*$/, '');
    s = s.replace(/[「」]/g, '');
    return s.replace(/…|\.\.\./g, '').trim().replace(/^[ .,]+|[ .,]+$/g, '');
  }

  function listHeadline(it) {
    const t = it.t;
    if (!HL_TYPES.has(t)) return it.hl || it.title;
    let head;
    if (t === 'expc') head = it.hl && !hlEllipsis(it.hl) ? it.hl : expcHeadline(it.title);
    else if (t === 'detc' || t === 'decc') head = it.hl && !hlEllipsis(it.hl) ? it.hl : hlPolish(hlNorm(it.title));
    else head = precHeadline(it.title, it.hl, it.hn);
    if (!head || hlEllipsis(head)) head = hlNorm(it.title).replace(/…|\.\.\./g, '').trim();
    return head || it.title;
  }

  /* ------------------------------------------------------------------ 사진 */
  /* 큰 사진(960~1920px)과 작은 사진(520px)을 화면 폭에 맞춰 고른다. 장식용이라 대체 글은 비운다. */
  function pic(name, sizes = '33vw', eager) {
    return `<img class="pic" src="img/ph/${name}.webp" srcset="img/ph/s/${name}.webp 520w, img/ph/${name}.webp ${/^(apt2?|mount)$/.test(name) ? 1920 : 960}w" sizes="${sizes}" alt="" decoding="async"${eager ? ' fetchpriority="high"' : ' loading="lazy"'}>`;
  }
  /* 분야마다 사진을 셋씩 두고 순서대로 돌려 쓴다 */
  const CAT_PICS = {
    '민사·부동산': ['keys', 'apt2', 'paper'], '행정·조세': ['tax', 'shut', 'calc'], '헌법·선거': ['pillar', 'tower', 'steps'],
    '형사·반부패': ['cctv', 'door', 'lone'], '노동·산업안전': ['workers', 'meeting', 'desk'], '복지·보건': ['care', 'ward', 'docw'],
    '교통·손해배상': ['signal', 'cross', 'cardoor'], '가사·상속': ['ring', 'father', 'obook'], 'IT·지식재산': ['chip', 'type', 'keycap'],
  };
  const catPic = (cat, i = 0) => { const a = CAT_PICS[cat] || ['books', 'pages', 'note']; return a[i % a.length]; };

  /* 목록 한 줄 — 왼쪽에 날짜를 크게 세우고 오른쪽에 제목과 법원을 둔다 */
  function rowText(it) {
    const head = listHeadline(it);
    // 원문 사건명은 죄명·사건 종류처럼 짧은 이름일 때만 작은 줄로 보여 준다.
    // 원문 제목 자체가 긴 판시 문장이면 헤드라인과 같은 말을 되풀이하고, 한 줄 말줄임(…)으로 잘려 보인다.
    const rawTitle = head !== it.title ? shortCaseTitle(it.title) : '';
    const raw = rawTitle && !rawTitle.includes(head) && [...rawTitle].length <= 30 && !hlEllipsis(rawTitle) ? rawTitle : '';
    return { head, raw };
  }
  /* '대법원-2026-두-31883'처럼 법원 이름이 앞에 붙은 번호는 사건번호만 남긴다 */
  const caseNo = no => String(no || '').replace(/^.*?(\d{4})-?([가-힣]+)-?(\d+)$/, '$1$2$3');
  function bigDate(d) {
    const m = /^(\d{4})[-.]?(\d{2})?[-.]?(\d{2})?/.exec(d || '');
    if (!m || m[1] === '0000') return '<span class="rd"><b>–</b></span>';
    return m[2] ? `<span class="rd num"><b>${+m[2]}.${+(m[3] || 1)}</b><i>${m[1]}</i></span>` : `<span class="rd num"><b>${m[1]}</b></span>`;
  }
  function rowHTML(it) {
    const { head, raw } = rowText(it);
    return `<button class="row rw" type="button" data-item='${esc(JSON.stringify(it))}'>
      ${bigDate(it.date)}
      <span class="rm"><span class="rt">${esc(head)}</span>
        <span class="rs"><span class="tp">${esc(TYPE_SHORT[it.t] || '')}</span>${it.org ? `<span>${esc(it.org)}</span>` : ''}${it.no ? `<span class="num">${esc(it.t === 'prec' ? caseNo(it.no) : it.no)}</span>` : ''}${raw ? `<span>${esc(raw)}</span>` : ''}</span>
        ${it.snip ? `<span class="snip">${esc(it.snip)}</span>` : ''}</span>
      <span class="rx">${ic('arrow', 'sm')}</span></button>`;
  }
  /* 사진이 붙은 큰 항목 — 목록 맨 앞에 몇 건만 쓴다 */
  function leadHTML(it, i = 0) {
    const { head } = rowText(it);
    return `<button class="lc" type="button" data-item='${esc(JSON.stringify(it))}'>${pic(catPic(it.cat, i), '(max-width:760px) 92vw, 390px')}
      <span class="lc-d num">${esc(dotDate(it.date))} · ${esc(it.org || TYPE_SHORT[it.t] || '')}</span><b>${esc(head)}</b></button>`;
  }

  /* ------------------------------------------------------------------ 전체 검색 */
  // 색인은 유형·연도 묶음으로 나뉘어 있다 — 목차(search/index.json) + 묶음(search/<t>-<연도>.json).
  // 한 파일 수십 MB 를 통째로 파싱하지 않도록, 검색어가 들어오면 연도 묶음을 8개씩 읽는다.
  let searchMeta = null;
  async function loadSearchIndex() {
    if (searchMeta) return searchMeta;
    searchMeta = await json('data/archive/search/index.json');
    return searchMeta;
  }
  /* 예전 방식: 연도 묶음을 8개씩 읽는다. 배포용 검색 색인(lookup)이 없을 때만 쓴다. */
  async function scanShards(words, opts) {
    const meta = await loadSearchIndex();
    const out = [];
    const shards = (meta.shards || []).filter(x => !opts.type || x.t === opts.type);
    for (let i = 0; i < shards.length; i += 8) {
      if (opts.cancelled && opts.cancelled()) return out;
      const part = shards.slice(i, i + 8);
      const loaded = await Promise.all(part.map(x => json(`data/archive/search/${x.f}`).catch(() => [])));
      loaded.forEach((rows, k) => rows.forEach(([seq, title, date]) => {
        const hay = (title || '').toLowerCase();
        if (words.every(w => hay.includes(w))) out.push({ t: part[k].t, seq, title, date, no: '', org: '', cat: '', snip: '' });
      }));
      if (out.length >= 300) break;
    }
    return out;
  }
  const engine = window.LawSearch ? window.LawSearch.create(json) : null;
  /* 전체 검색 → {counts:{유형:건수}, total, relaxed, laws, topic, page(유형, 시작, 개수)}
     검색어 해석(일상어·조사·서술어)과 색인 조회는 js/law-search.js 가 한다. */
  async function searchAll(raw, opts = {}) {
    const q = (raw || '').trim();
    const kinds = window.LawSearch ? window.LawSearch.KINDS : ['prec', 'detc', 'expc', 'decc', 'bill'];
    let parsed = null;
    if (engine) {
      const dict = await json('data/search_terms.json').catch(() => ({}));
      parsed = window.LawSearch.parse(q, dict);
      try {
        const [r, laws] = await Promise.all([engine.find(parsed), engine.laws()]);
        return { counts: Object.fromEntries(kinds.map(k => [k, r.ids[k].length])), total: r.total, relaxed: r.relaxed,
          laws: window.LawSearch.findLaws(q, laws, parsed), topic: parsed.topic,
          page: (t, from, n) => engine.docs(r.ids[t].slice(from, from + n)) };
      } catch (e) { console.warn('검색 색인을 쓰지 못해 순차 검색으로 찾습니다', e); }
    }
    const words = parsed && parsed.words.length ? parsed.words.filter(w => !w.soft).map(w => w.any[0]) : q.toLowerCase().split(/\s+/).filter(Boolean);
    const rows = await scanShards(words, opts);
    const by = Object.fromEntries(kinds.map(k => [k, rows.filter(r => r.t === k)]));
    return { counts: Object.fromEntries(kinds.map(k => [k, by[k].length])), total: rows.length, relaxed: false,
      laws: [], topic: parsed ? parsed.topic : '', page: async (t, from, n) => by[t].slice(from, from + n) };
  }
  function searchShell() {
    let el = $('#searchOverlay');
    if (el) return el;
    document.body.insertAdjacentHTML('beforeend', `
      <div class="search-overlay lds-bd" id="searchOverlay" aria-hidden="true">
        <div class="search-panel" role="dialog" aria-modal="true" aria-label="판례·법령 검색">
          <div class="search-bar">${ic('search')}
            <input type="search" id="searchQ" placeholder="보증금을 못 받았어요, 형법 347조" aria-label="검색어">
            <kbd>ESC</kbd>
          </div>
          <div class="search-body" id="searchBody"></div>
          <div class="search-foot"><span id="searchNote">검색 색인을 불러오는 중…</span><a href="cases.html">전체 목록</a></div>
        </div>
      </div>`);
    el = $('#searchOverlay');
    el.addEventListener('click', e => { if (e.target === el || e.target.closest('[data-close-search]')) closeSearch(); });
    let typing = 0;   // 글자마다 찾지 않고 입력이 잠깐 멈추면 찾는다
    $('#searchQ').addEventListener('input', e => { clearTimeout(typing); const v = e.target.value; typing = setTimeout(() => runSearch(v), 220); });
    return el;
  }
  async function openSearch(preset) {
    const el = searchShell();
    el.classList.add('on'); el.setAttribute('aria-hidden', 'false');
    if (!el.dataset.loaded) $('#searchBody').innerHTML = skel(4);
    document.body.classList.add('no-scroll');
    const q = $('#searchQ');
    q.focus();
    if (preset) { q.value = preset; runSearch(preset); }
    try {
      const [meta] = await Promise.all([loadSearchIndex(), loadTopicIndex()]);
      el.dataset.loaded = '1';
      $('#searchNote').innerHTML = `전체 <b class="num" data-roll="${Number(meta.total || 0)}">0</b>건에서 찾습니다`;
      rollNumbers($('#searchNote'));
    } catch {
      $('#searchNote').textContent = '검색 색인을 불러오지 못했습니다';
    }
  }
  // 2단계: 검색어를 주소(?q=)에 남겨 결과를 공유하거나 새로고침해도 같은 검색을 다시 연다.
  // 판례 목록(cases.html)은 ?q=를 목록 검색에 이미 쓰므로 건드리지 않는다.
  function syncQueryParam(v) {
    if (document.getElementById('listQ')) return;
    try {
      const u = new URL(location.href);
      const t = (v || '').trim();
      if (t) u.searchParams.set('q', t); else u.searchParams.delete('q');
      if (u.href !== location.href) history.replaceState(history.state, '', u.pathname + u.search + u.hash);
    } catch { /* 주소 갱신 실패는 검색 동작에 영향을 주지 않는다 */ }
  }
  function closeSearch() {
    const el = $('#searchOverlay');
    if (!el) return;
    syncQueryParam('');
    el.classList.remove('on'); el.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('no-scroll');
  }
  let searchToken = 0;
  async function runSearch(raw) {
    const body = $('#searchBody');
    const token = ++searchToken;
    const q = (raw || '').trim();
    syncQueryParam(raw);
    if (!q) { body.innerHTML = '<p class="empty">겪고 있는 일이나 법령 이름을 입력하세요.</p>'; return; }
    body.innerHTML = `${skel(4)}<p class="empty" role="status">‘${esc(q)}’을(를) 찾는 중입니다…</p>`;
    let r, groups;
    try {
      r = await searchAll(q, { cancelled: () => token !== searchToken });
      const kinds = Object.keys(r.counts).filter(k => r.counts[k]);
      groups = await Promise.all(kinds.map(async k => [k, await r.page(k, 0, 8)]));
      await loadTopicIndex();
    } catch (e) {
      if (token !== searchToken) return;
      console.error(e);
      body.innerHTML = '<p class="empty" role="alert">검색 색인을 불러오지 못했습니다. 연결을 확인한 뒤 다시 시도해 주세요.<br><button type="button" class="btn-retry" id="searchRetry">다시 시도</button></p>';
      const b = $('#searchRetry'); if (b) b.addEventListener('click', () => runSearch(raw));
      return;
    }
    if (token !== searchToken) return;
    if (r.total > 0 || (r.laws || []).length) recordSearch(q);
    const lawCards = r.laws.map(x => `<a class="search-row" href="${esc(x.href)}"><span class="st"><b>${esc(x.law)}${x.art ? ` ${esc(x.art)}` : ''}</b>${x.title ? ` ${esc(x.title)}` : ''}</span><span class="sd">조문 보기</span></a>`).join('');
    const topicCard = topicHit(r.topic, q.toLowerCase());
    const more = `<a href="https://www.law.go.kr/LSW/precSc.do?query=${encodeURIComponent(q)}" target="_blank" rel="noopener" style="color:var(--blue-d);text-decoration:underline">국가법령정보센터에서 이어서 찾기</a>`;
    body.innerHTML = topicCard
      + (lawCards ? `<div class="search-group"><div class="search-gh">${ic('scroll')}법령</div>${lawCards}</div>` : '')
      + (r.total ? `<div class="search-count">${r.relaxed ? '모든 단어가 들어간 자료가 없어 <b>일부 단어만 맞는 자료</b>' : `‘${esc(q)}’ 자료`} <b class="num">${fmtN(r.total)}</b>건</div>`
        : `<p class="empty">${topicCard || lawCards ? '이 말이 들어간 판례·결정은 없습니다.' : `‘${esc(q)}’에 맞는 자료가 없습니다. 짧은 단어로 바꿔 보세요(예: 보증금, 해고, 이혼).`}<br>${more}</p>`)
      + groups.map(([t, rows]) => `<div class="search-group">
          <div class="search-gh">${ic(TYPE_IC[t] || 'scroll')}${esc(TYPE[t])} <span class="num">${fmtN(r.counts[t])}</span></div>
          ${rows.map(x => EXTRA.includes(t) ? `<button type="button" class="search-row" data-item='${esc(JSON.stringify(x))}'><span class="st">${esc(x.title)}${t === 'form' && x.snip ? ` <span class="sd">${esc(x.snip)}</span>` : ''}</span><span class="sd num">${esc(dotDate(x.date))}</span></button>` : `<a class="search-row" href="cases.html?t=${encodeURIComponent(t)}&id=${encodeURIComponent(x.seq)}&y=${encodeURIComponent((x.date || '0000').slice(0, 4))}">
            <span class="st">${esc(x.hl || x.title)}</span><span class="sd num">${esc(dotDate(x.date))}</span></a>`).join('')}
          ${r.counts[t] > rows.length ? `<a class="search-row" href="cases.html?t=${encodeURIComponent(t)}&q=${encodeURIComponent(q)}"><span class="st" style="color:var(--blue-d);font-weight:600">${esc(TYPE[t])} ${fmtN(r.counts[t])}건 모두 보기</span></a>` : ''}
        </div>`).join('');
  }

  /* 검색어가 상황(토픽)과 맞으면 상황 자료 카드를 먼저 보여 준다 */
  let topicIndex = null;
  function topicHit(id, q) {
    if (!topicIndex) return '';
    const hit = topicIndex.topics.find(t => t.id === id) || topicIndex.topics.find(t => {
      const words = [t.name, ...(t.keywords || [])];
      return words.some(w => w && (w.toLowerCase() === q || (q.length >= 2 && w.toLowerCase().includes(q))));
    });
    if (!hit) return '';
    const c = (topicIndex.counts || {})[hit.id] || {};
    const total = Object.values(c).reduce((a, b) => a + (b || 0), 0);
    return `<a class="search-topic" href="topics.html?id=${encodeURIComponent(hit.id)}">
      <span class="ic-wrap">${ic(hit.icon || 'compass')}</span>
      <span><b>‘${esc(hit.name)}’ 대응 순서·근거 조문 보기</b>
      <span>판례 ${fmtN(c.prec || 0)} · 헌재 ${fmtN(c.detc || 0)} · 법령해석 ${fmtN(c.expc || 0)} · 행정심판 ${fmtN(c.decc || 0)} · 의안 ${fmtN(c.bill || 0)}</span></span>
      ${ic('arrow', 'sm')}</a>${total ? `<a class="search-row" href="cases.html?topic=${encodeURIComponent(hit.id)}"><span class="st" style="color:var(--blue-d);font-weight:600">‘${esc(hit.name)}’ 상황 자료 ${fmtN(total)}건 목록</span></a>` : ''}`;
  }
  async function loadTopicIndex() {
    if (topicIndex) return;
    try {
      const [topics, manifest] = await Promise.all([json('data/topics.json'), json('data/archive/manifest.json')]);
      const counts = {};
      (manifest?.topics || []).forEach(t => { counts[t.id] = t.counts; });
      topicIndex = { topics: topics?.topics || [], counts };
    } catch { topicIndex = { topics: [], counts: {} }; }
  }

  /* ------------------------------------------------------------------ 문서 전역 동작 */
  document.addEventListener('click', e => {
    const c = e.target.closest('[data-copy]');
    if (c) {
      navigator.clipboard?.writeText(location.origin + location.pathname + c.dataset.copy).then(() => {
        const m = motion(); if (m && m.setButtonDone) m.setButtonDone(c, { resetAfter: 1600 });
        if (window.LetsAuth?.toast) window.LetsAuth.toast('링크를 복사했습니다'); else if (!m) c.textContent = '복사됨';
      });
      return;
    }
    if (e.target.closest('[data-close]')) { closeModal(); return; }
    if (e.target.closest('[data-close-search]')) { closeSearch(); return; }
    const it = e.target.closest('[data-item]');
    if (it) { try { const data = JSON.parse(it.dataset.item); if (it.closest('#searchOverlay')) { closeSearch(); openItem(data); return; } openItem(data, it); } catch { /* noop */ } }
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') { closeSearch(); closeModal(); }
  });
  // 이미 열려 있는 링크(#item=)로 들어오면 그 항목을 연다
  const hashItem = /^#item=([a-z]+):(.+)$/.exec(location.hash);
  let booted = false;
  const boot = () => {
    if (booted) { srcLinesToTips(); syncMobileFilterSheets(); return; }
    booted = true;
    srcLinesToTips();
    syncMobileFilterSheets();
    let srcTimer = 0;
    new MutationObserver(() => {
      clearTimeout(srcTimer);
      srcTimer = setTimeout(() => { srcLinesToTips(); syncMobileFilterSheets(); }, 100);
    }).observe(document.body, { childList: true, subtree: true, characterData: true });
    const sharedQ = new URLSearchParams(location.search).get('q');
    if (sharedQ && sharedQ.trim() && !document.getElementById('listQ')) { openSearch(sharedQ.trim()); return; }
    if (hashItem) {
      openItem({ t: hashItem[1], seq: decodeURIComponent(hashItem[2]), title: '자료 보기', url: itemUrl(hashItem[1], hashItem[2]) });
    }
  };


  /* .src-line — 화면 맨 아래 상시로 붙던 '출처·기준' 한 줄을 ⓘ 하나로 바꾼다.
     문장은 그대로 두되 보이지 않게 하고, 눌러야 열린다. 내용이 나중에 채워지는
     자리(뉴스·KLIA·동기화 안내)도 있으므로 DOM 변화를 보고 다시 적용한다. */
  function srcLinesToTips() {
    document.querySelectorAll('p.src-line').forEach((el) => {
      if (el.dataset.keep === '1' || el.querySelector('button.lds-i')) return;
      const text = (el.getAttribute('data-tip') || el.textContent || '').replace(/\s+/g, ' ').trim();
      if (!text) return;
      el.innerHTML = tip(text, 'tip-d', '출처와 기준');
      el.removeAttribute('data-tip');
    });
  inlineSoloTips();
  }
    /* (i) 하나만 한 줄을 차지하는 자리(src-line·신선도 배너·모달 꼬리 등)는
     같은 구역의 제목·버튼 줄 끝으로 옮겨 인라인으로 붙인다. */
  function inlineSoloTips() {
    document.querySelectorAll('button.lds-i').forEach((btn) => {
      const box = btn.parentElement;
      if (!box || (box.tagName !== 'P' && box.tagName !== 'DIV')) return;
      if ((box.textContent || '').trim()) return;
      if ([...box.children].some((c) => c !== btn)) return;
      const prev = box.previousElementSibling;
      let host = prev && prev.matches('h1,h2,h3,h4,.ey,.mact') && (prev.textContent || '').trim() ? prev : null;
      if (!host) {
        const scope = box.closest('section,article,aside,.card,.mb-in,.panel') || box.parentElement;
        const heads = scope ? [...scope.querySelectorAll('h1,h2,h3,h4,.ey')] : [];
        host = heads.filter((h) => (h.textContent || '').trim() && !h.closest('a,button')
          && (h.compareDocumentPosition(btn) & Node.DOCUMENT_POSITION_FOLLOWING)).pop() || null;
      }
      if (!host) {
        // 구역 안에 제목이 없으면 페이지 메인 제목(h1) 오른쪽에 인라인으로 붙인다(단독 줄바꿈 금지).
        host = document.querySelector('#pageTitle, main .page-head h1, main h1');
      }
      if (!host) {
        if (window.matchMedia && window.matchMedia('(max-width: 640px)').matches) return;
        host = document.querySelector('.hd .act');
      }
      if (box.id === 'ftStamp') host = document.querySelector('.ft-a > b');   // 자료 출처·갱신일은 바닥글 이름 옆에 둔다
      if (!host || host.contains(btn)) return;
      const dup = [...host.querySelectorAll('button.lds-i')].some((b) => b.dataset.tip === btn.dataset.tip
        && b.getAttribute('aria-label') === btn.getAttribute('aria-label'));
      if (!dup) host.append(' ', btn);
      if (box.id) { box.hidden = true; box.replaceChildren(); } else box.remove();
    });
  }

  /* ------------------------------------------------ 모바일 1줄 접힘 필터 + 백드롭 바텀시트 */
  const MOB_FILTER_TARGETS = [
    { sel: '#tileGroups', key: 'tileGroups', title: '상황 분야' },
  ];
  let mobSheetBd = null, mobSheetActiveTrigger = null;

  /* 백드롭 시트 오른쪽 건수 — 숫자만 천 단위 쉼표로 맞춘다(실제 데이터에서 온 값만 쓴다). */
  const mobFmtCnt = (v) => {
    const t = String(v ?? '').trim();
    if (!t) return '';
    const m = /^([\d,]+)\s*(건|명|개)?$/.exec(t);
    if (!m) return t;
    const n = Number(m[1].replace(/,/g, ''));
    return Number.isFinite(n) ? fmtN(n) + (m[2] || '') : t;
  };

  function mobBtnParts(btn) {
    const clone = btn.cloneNode(true);
    let cnt = '';
    const numEl = clone.querySelector('.num, b, small');
    if (numEl) {
      cnt = (numEl.textContent || '').trim();
      numEl.remove();
    }
    let label = (clone.textContent || '').replace(/\s+/g, ' ').trim();
    if (!cnt && btn.dataset && btn.dataset.mobCnt != null && btn.dataset.mobCnt !== '') cnt = btn.dataset.mobCnt;
    if (cnt) {
      // 데스크톱 칩이 '전체 31'처럼 건수를 라벨에 달고 있으면 시트에서는 오른쪽 숫자와 겹치지 않게 뗀다
      const m = /^(.+?\S)\s+[\d,]+(?:건|명|개)?$/.exec(label);
      if (m) label = m[1];
    } else {
      // '전체 31'처럼 라벨 끝에 붙은 건수는 오른쪽 숫자로 분리한다
      const m = /^(.+?\S)\s+([\d,]+(?:건|명|개)?)$/.exec(label);
      if (m) { label = m[1]; cnt = m[2]; }
    }
    return { label: label || cnt, cnt: mobFmtCnt(cnt) };
  }

  function mobBtnSelected(btn) {
    return btn.getAttribute('aria-selected') === 'true'
      || btn.getAttribute('aria-pressed') === 'true'
      || btn.classList.contains('on');
  }

  function closeMobSheet() {
    if (!mobSheetBd) return;
    mobSheetBd.classList.remove('open');
    mobSheetBd.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('mob-sheet-open');
    if (mobSheetActiveTrigger) {
      mobSheetActiveTrigger.setAttribute('aria-expanded', 'false');
      mobSheetActiveTrigger.focus?.();
      mobSheetActiveTrigger = null;
    }
  }

  function ensureMobSheet() {
    if (mobSheetBd && document.body.contains(mobSheetBd)) return mobSheetBd;
    mobSheetBd = document.createElement('div');
    mobSheetBd.className = 'mob-sheet-bd';
    mobSheetBd.setAttribute('aria-hidden', 'true');
    mobSheetBd.innerHTML = `<div class="mob-sheet" role="dialog" aria-modal="true" aria-labelledby="mobSheetTitle">
      <div class="mob-sheet-handle" aria-hidden="true"></div>
      <div class="mob-sheet-hd">
        <span class="mob-sheet-title" id="mobSheetTitle"></span>
        <button type="button" class="mob-sheet-close" aria-label="닫기">&times;</button>
      </div>
      <div class="mob-sheet-body" id="mobSheetBody"></div>
    </div>`;
    mobSheetBd.addEventListener('click', (e) => {
      if (e.target === mobSheetBd || e.target.closest('.mob-sheet-close')) closeMobSheet();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && mobSheetBd && mobSheetBd.classList.contains('open')) closeMobSheet();
    });
    document.body.appendChild(mobSheetBd);
    return mobSheetBd;
  }

  function openMobSheet(container, title, trigger) {
    const btns = [...container.querySelectorAll('button')];
    if (!btns.length) return;
    const bd = ensureMobSheet();
    bd.querySelector('#mobSheetTitle').textContent = title;
    const body = bd.querySelector('#mobSheetBody');
    body.innerHTML = '';
    btns.forEach((srcBtn) => {
      const { label, cnt } = mobBtnParts(srcBtn);
      const selected = mobBtnSelected(srcBtn);
      const opt = document.createElement('button');
      opt.type = 'button';
      opt.className = 'mob-sheet-opt' + (selected ? ' is-selected' : '');
      opt.setAttribute('aria-pressed', String(selected));
      opt.innerHTML = `<span>${esc(label)}</span>${cnt ? `<span class="mob-opt-cnt">${esc(cnt)}</span>` : ''}`;
      opt.addEventListener('click', () => {
        srcBtn.click();
        closeMobSheet();
        setTimeout(syncMobileFilterSheets, 0);
      });
      body.appendChild(opt);
    });
    mobSheetActiveTrigger = trigger;
    trigger.setAttribute('aria-expanded', 'true');
    bd.setAttribute('aria-hidden', 'false');
    document.body.classList.add('mob-sheet-open');
    requestAnimationFrame(() => bd.classList.add('open'));
  }

  function syncMobileFilterSheets() {
    MOB_FILTER_TARGETS.forEach(({ sel, key, title }) => {
      const container = document.querySelector(sel);
      const existing = document.querySelector(`.mob-filter-trigger[data-mob-for="${key}"]`);
      if (!container) {
        if (existing) existing.remove();
        return;
      }
      const btns = [...container.querySelectorAll('button')];
      if (!btns.length) {
        if (container.classList.contains('mob-has-sheet')) container.classList.remove('mob-has-sheet');
        if (existing) existing.hidden = true;
        return;
      }
      if (!container.classList.contains('mob-has-sheet')) container.classList.add('mob-has-sheet');
      const selectedBtn = btns.find(mobBtnSelected) || btns[0];
      const { label } = mobBtnParts(selectedBtn);
      const isActive = selectedBtn !== btns[0];
      const sig = `${label}|${isActive ? '1' : '0'}|${btns.length}`;
      let trigger = existing;
      if (!trigger || trigger.nextElementSibling !== container) {
        if (trigger) trigger.remove();
        trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.className = 'mob-filter-trigger';
        trigger.dataset.mobFor = key;
        trigger.setAttribute('aria-haspopup', 'dialog');
        trigger.setAttribute('aria-expanded', 'false');
        trigger.addEventListener('click', () => openMobSheet(container, title, trigger));
        container.parentNode.insertBefore(trigger, container);
      }
      if (trigger.hidden) trigger.hidden = false;
      if (trigger.dataset.mobSig === sig) return;
      trigger.dataset.mobSig = sig;
      trigger.classList.toggle('is-active', isActive);
      trigger.setAttribute('aria-label', `${title}: ${label}`);
      trigger.innerHTML = `<span class="mob-ft-val">${esc(label)}</span><svg class="mob-ft-chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>`;
    });
  }


  /* ------------------------------------------------------- 외부 브랜드 (LDS §18)
     언론사·기관 이름은 글자만 두지 않고 [심볼 + 텍스트]로 쓴다.
     심볼은 공용 풀(pyw31337/lets)에서 온다 — 언론사는 press_index.json(566개 이름)으로 풀고,
     기관은 아래 표에 있는 것만. 없거나 로드가 실패하면 모노그램 타일로 폴백한다(로고를 지어내지 않는다). */
  const POOL = 'https://pyw31337.github.io/lets';
  const AGENCIES = {
    '법제처': 'org-lawgo', '국가법령정보센터': 'org-lawgo', '법제처 국가법령정보센터': 'org-lawgo',
    '국회': 'org-assembly', '열린국회정보': 'org-assembly', '대한민국 국회': 'org-assembly', '22대 국회': 'org-assembly',
    '대법원': 'org-scourt', '법원': 'org-scourt', '대법원 양형위원회': 'org-scourt', '양형위원회': 'org-scourt',
    '헌법재판소': 'org-ccourt', '헌재': 'org-ccourt',
    '금융감독원': 'org-fss', '금감원': 'org-fss',
    'DART': 'org-dart', '전자공시': 'org-dart', 'DART 전자공시': 'org-dart',
    '한국은행': 'org-bok',
    '보험다모아': 'org-insmarket', '온라인보험슈퍼마켓': 'org-insmarket',
    '생명보험협회': 'org-klia', '손해보험협회': 'org-knia',
  };
  const bnorm = v => String(v ?? '').replace(/\s+/g, '').replace(/㈜|\(주\)/g, '').toLowerCase();
  const AGENCY_BY_KEY = (() => {
    const m = new Map();
    Object.entries(AGENCIES).forEach(([name, id]) => m.set(bnorm(name), id));
    return m;
  })();
  const PRESS = { names: null, promise: null };
  function loadBrands() {
    if (PRESS.names) return Promise.resolve(PRESS);
    if (!PRESS.promise) {
      PRESS.promise = fetch(`${POOL}/data/press_index.json`, { cache: 'force-cache' })
        .then(r => { if (!r.ok) throw new Error('press ' + r.status); return r.json(); })
        .then(j => {
          const m = new Map();
          Object.entries(j.names || {}).forEach(([name, file]) => m.set(bnorm(name), file));
          PRESS.names = m;
          return PRESS;
        })
        .catch(() => { PRESS.promise = null; return PRESS; });
    }
    return PRESS.promise;
  }
  function brandSrc(name) {
    const raw = String(name ?? '').trim();
    if (!raw) return '';
    const id = AGENCY_BY_KEY.get(bnorm(raw));
    if (id) return `${POOL}/assets/shared/brands/${id}/symbol.png`;
    if (PRESS.names) {
      const file = PRESS.names.get(bnorm(raw)) || PRESS.names.get(bnorm(raw).replace(/(뉴스|신문|일보|방송|경제|미디어|TV)$/, ''));
      if (file) return `${POOL}/assets/shared/brands/press/${file}`;
    }
    return '';
  }
  /* 이름 하나 → 록업 HTML. opts { size: 'sm'|'chip'|'head', cls, mono } */
  function brand(name, opts = {}) {
    const raw = String(name ?? '').trim();
    if (!raw) return '';
    const src = brandSrc(raw);
    const cls = ['lds-brand', opts.size && opts.size !== 'md' ? `lds-brand--${opts.size}` : '', opts.cls || '']
      .filter(Boolean).join(' ');
    const monoLen = opts.mono || 1;
    const mono = esc([...raw].slice(0, monoLen).join(''));
    if (!src) {
      return `<span class="${cls}"><span class="lds-brand__mono" aria-hidden="true">${mono}</span><span class="lds-brand__name">${esc(raw)}</span></span>`;
    }
    return `<span class="${cls}"><img class="lds-brand__sym" src="${esc(src)}" alt="" loading="lazy" decoding="async"`
      + ` onerror="this.style.display='none';var m=this.nextElementSibling;if(m)m.style.display='inline-grid'">`
      + `<span class="lds-brand__mono" aria-hidden="true" style="display:none">${mono}</span>`
      + `<span class="lds-brand__name">${esc(raw)}</span></span>`;
  }


  /* ⓘ — 상시 출처·설명·동기화 일자 문구 대신, 눌렀을 때만 보이는 정보.
     데스크톱 롤오버 · 키보드 포커스 · 손가락 탭 모두 동작한다(js/lds-tip.js). */
  function tip(text, cls = '', label = '자세히 보기') {
    return `<button class="lds-i${cls ? ' ' + cls : ''}" type="button" aria-label="${esc(label)}" aria-expanded="false" data-tip="${esc(text)}">${ic('info')}</button>`;
  }

  /* 화면에 내보낼 값인가 — 결측 표기와 '소관부처 확인 불가'·'범위 밖 — 확인 불가' 같은 안내성 결측 문구는
     값이 아니라 "확인하지 못했다"는 설명이므로 그 슬롯을 숨긴다(렛츠 데이터 표시 표준 §1 결측 숨김). 원본은 그대로 둔다. */
  const MISSING_EXACT = new Set(['', '-', '–', '—', '−', '없음', '미상', '미확인', '정보없음', '정보 없음', 'n/a', 'na', 'null', 'undefined', 'none', '알 수 없음', 'unknown', '확인 불가', '확인 필요', '?']);
  const MISSING_TAIL = /(?:확인\s*불가|확인\s*필요|범위\s*밖|미확인|미상|알\s*수\s*없음)\s*$/;
  function hasText(v) { const s = String(v == null ? '' : v).trim(); return !!s && !MISSING_EXACT.has(s.toLowerCase()) && !MISSING_TAIL.test(s); }

  return {
    $, $$, esc, ic, tip, fmtN, sampleGuard, dotDate, relTime, json, safeUrl, itemUrl, pic, catPic, leadHTML, bigDate, EXTRA, yearList, TYPE, TYPE_SHORT, TYPE_IC, hasText,
    mountChrome, openModal, closeModal, openItem, itemBody, toItem, rowHTML, openSearch, closeSearch, caseDetailHTML, linkCasePeople,
    showFreshness, inlineSoloTips, syncMobileFilterSheets,
    loadSearchIndex, searchAll, boot, reduced, cleanCaseTitle, shortCaseTitle,
    brand, loadBrands, brandSrc,
    motion, motionOpen, rollNumbers, bindPull, skel, likeBtn,
    recentItems, recordRecentItem, recentLaws, recordRecentLaw, searchHistory, recordSearch, clearLocalRecords,
  };
})();

/* 서비스 워커 등록 — /law/ 스코프 */
(function () {
  if (!('serviceWorker' in navigator)) return;
  var go = function () { navigator.serviceWorker.register('sw.js').catch(function () {}); };
  if (document.readyState === 'complete') { go(); window.LAW?.boot?.(); } else window.addEventListener('load', function () { go(); window.LAW?.boot?.(); });
})();
