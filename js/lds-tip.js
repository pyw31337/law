/* ⓘ — 상시 문구 대신 눌러서 보는 정보.
   데스크톱은 롤오버(hover), 키보드는 포커스, 손가락 화면은 한 번 눌러 열고
   바깥을 누르거나 Escape로 닫는다. CSS(css/asset.css의 .lds-i)가 말풍선을 그린다. */
(function () {
  var open = null;
  function close() {
    if (!open) return;
    open.classList.remove('open');
    open.setAttribute('aria-expanded', 'false');
    open = null;
  }
  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target.closest('.lds-i') : null;
    if (!t) { close(); return; }
    // 한 번 누르면 열리고, 다시 누르거나 바깥을 누르면 닫힌다(손가락 화면).
    if (open === t) { close(); return; }
    close();
    t.classList.add('open');
    t.setAttribute('aria-expanded', 'true');
    open = t;
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && open) { var t = open; close(); t.focus(); }
  });
  document.addEventListener('focusout', function (e) {
    if (open && e.target === open && !open.matches(':hover')) close();
  });
})();
