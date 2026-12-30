/* 렛츠로 절차와 기한 — 절차 노선 · 마감일 계산 · 기한 목록 (guide.html) */
(() => {
  'use strict';
  const L = window.LAW, G = window.LawGuide;
  const { $, esc } = L;
  const DAY = '일월화수목금토';
  const today = () => new Date(Date.now() + 9 * 36e5).toISOString().slice(0, 10);

  function mountCalc(g, start) {
    const sel = $('#dlKind'), date = $('#dlDate');
    sel.innerHTML = g.deadlines.map(d => `<option value="${d.id}">${esc(d.name)} (${G.span(d)})</option>`).join('');
    sel.value = g.deadlines.some(d => d.id === start) ? start : 'dismissal-relief';
    date.value = today();
    const draw = () => {
      const d = g.deadlines.find(x => x.id === sel.value);
      $('#dlSince').textContent = d.since;
      if (!date.value) { $('#dlOut').innerHTML = '<p class="empty">날짜를 고르면 마감일이 나옵니다.</p>'; return; }
      const { due, raw, moved } = G.dueDate(date.value, d.n, d.unit);
      const left = Math.round((due - new Date(`${today()}T00:00:00Z`)) / 864e5);
      /* 날짜 표기 — LDS §27 · docs/DATE_FORMAT.md : 2026.12.30 (수) */
      const p2 = n => (n < 10 ? '0' : '') + n;
      const f = x => `${x.getUTCFullYear()}.${p2(x.getUTCMonth() + 1)}.${p2(x.getUTCDate())} (${DAY[x.getUTCDay()]})`;
      $('#dlOut').innerHTML = `<p class="k">${esc(d.name)} 마감일</p>
        <p class="due">${f(due)}</p>
        <p class="left${left < 0 ? ' over' : ''}">${left > 0 ? `${L.fmtN(left)}일 남았습니다` : left === 0 ? '오늘이 마감일입니다' : `${L.fmtN(-left)}일 지났습니다`}</p>
        <p class="note">${moved ? `${f(raw)}이 주말이라 다음 평일로 넘겼습니다. ` : ''}첫날은 세지 않았습니다. 공휴일은 반영하지 않았고, 사정에 따라 시작일이나 기한이 달라질 수 있으니 실제로는 며칠 앞서 내세요.</p>
        <div class="tk-act"><button type="button" class="btn line" data-law="${esc(d.law)}" data-art="${esc(d.art)}">${esc(d.law)} ${esc(d.art)}</button><a class="btn line" href="${G.topicUrl(d.topic)}">관련 상황 안내</a></div>`;
    };
    sel.addEventListener('change', () => { history.replaceState(null, '', `guide.html?d=${sel.value}`); draw(); });
    date.addEventListener('input', draw);
    draw();
  }

  async function boot() {
    L.mountChrome('guide');
    const p = new URLSearchParams(location.search);
    try {
      const g = await G.load();
      G.mountTracks($('#tracks'), g, p.get('track'));
      mountCalc(g, p.get('d'));
      $('#deadlines').innerHTML = g.deadlines.map(d => G.deadlineRow(d)).join('');
      if (location.hash === '#calc') $('#calc').scrollIntoView();
    } catch (e) {
      console.error(e);
      $('#tracks').innerHTML = '<p class="empty" role="alert">안내 자료를 불러오지 못했습니다. 연결을 확인하고 새로고침해 주세요.</p>';
    }
    L.boot();
  }
  document.addEventListener('click', e => {
    const a = e.target.closest('#deadlines a'); if (!a) return;
    e.preventDefault();
    const sel = $('#dlKind'); sel.value = new URL(a.href).searchParams.get('d'); sel.dispatchEvent(new Event('change', { bubbles: true }));
    $('#calc').scrollIntoView({ behavior: L.reduced ? 'auto' : 'smooth' });
    $('#dlDate').focus({ preventScroll: true });
  });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
