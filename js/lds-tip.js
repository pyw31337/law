/* ⓘ — 상시 출처·설명·수집일자 문구 대신, 눌렀을 때만 보이는 정보.
   말풍선을 document.body 에 붙는 position:fixed 요소로 그린다. 화면 어디를 눌러도
   상단·하단 고정 메뉴(z-index 100~1000대)보다 위에 뜨고, 아래 공간이 모자라면 위로
   뒤집히며, 좌우 끝에서는 화면 안으로 밀어 넣어 잘리지 않는다.
   데스크톱 롤오버 · 키보드 포커스 · 손가락 탭 모두 동작한다. */
(function () {
  var Z = 2147483000;          // 고정 내비게이션보다 항상 위
  var MARGIN = 10;             // 화면 가장자리 여백
  var GAP = 9;                 // 버튼과 말풍선 사이
  var bubble = null;
  var openFor = null;

  function ensure() {
    if (bubble && document.body.contains(bubble)) return bubble;
    bubble = document.createElement('div');
    bubble.className = 'lds-tip-bubble';
    bubble.setAttribute('role', 'tooltip');
    bubble.style.position = 'fixed';
    bubble.style.zIndex = String(Z);
    bubble.style.maxWidth = 'min(290px, calc(100vw - 20px))';
    document.body.appendChild(bubble);
    return bubble;
  }

  function place(el) {
    var tip = el.getAttribute('data-tip') || '';
    if (!tip) return hide();
    var b = ensure();
    b.textContent = tip;
    b.classList.add('on');
    var r = el.getBoundingClientRect();
    var vw = window.innerWidth, vh = window.innerHeight;
    var bw = b.offsetWidth, bh = b.offsetHeight;
    // 위쪽 공간이 모자라면 아래로 뒤집는다.
    var below = r.top < bh + GAP + MARGIN;
    var top = below ? r.bottom + GAP : r.top - GAP - bh;
    var left = r.left + r.width / 2 - bw / 2;
    left = Math.max(MARGIN, Math.min(left, vw - bw - MARGIN));
    if (top + bh > vh - MARGIN) top = Math.max(MARGIN, vh - MARGIN - bh);
    if (top < MARGIN) top = MARGIN;
    b.style.left = Math.round(left) + 'px';
    b.style.top = Math.round(top) + 'px';
    b.classList.toggle('is-below', below);
    openFor = el;
    el.setAttribute('aria-expanded', 'true');
  }

  function hide() {
    if (bubble) bubble.classList.remove('on');
    if (openFor) { openFor.setAttribute('aria-expanded', 'false'); openFor = null; }
  }

  function target(e) {
    return e.target && e.target.closest ? e.target.closest('.lds-i') : null;
  }

  document.addEventListener('mouseover', function (e) {
    var t = target(e);
    if (t) place(t);
  });
  document.addEventListener('mouseout', function (e) {
    var t = target(e);
    if (t && e.relatedTarget !== t && !t.contains(e.relatedTarget)) {
      if (!t.classList.contains('open')) hide();
    }
  });
  document.addEventListener('focusin', function (e) {
    var t = target(e);
    if (t) place(t);
  });
  document.addEventListener('focusout', function (e) {
    var t = target(e);
    if (t && !t.classList.contains('open')) hide();
  });
  document.addEventListener('click', function (e) {
    var t = target(e);
    if (!t) { if (openFor) { openFor.classList.remove('open'); hide(); } return; }
    e.preventDefault();
    e.stopPropagation();
    var wasOpen = t.classList.contains('open');
    if (openFor) openFor.classList.remove('open');
    if (wasOpen) { hide(); return; }
    t.classList.add('open');
    place(t);
  }, true);
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && openFor) { var t = openFor; t.classList.remove('open'); hide(); t.focus(); }
  });
  window.addEventListener('scroll', function () { if (openFor) place(openFor); }, true);
  window.addEventListener('resize', function () { if (openFor) place(openFor); });
})();
