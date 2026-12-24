/* 렛츠로 도움 — 상담 전화 · 상황별 기관 · 사진 출처 (help.html) */
(() => {
  'use strict';
  const L = window.LAW, G = window.LawGuide;
  const { $, esc, ic, json, safeUrl } = L;
  async function boot() {
    L.mountChrome('help');
    try {
      const [g, topics] = await Promise.all([G.load(), json('data/topics.json')]);
      $('#contacts').innerHTML = g.contacts.map(c => `<li><a href="tel:${esc(c.tel)}"><b>${esc(c.tel)}</b><span>${esc(c.name)}</span><small>${esc(c.for)}</small></a></li>`).join('');
      /* 상황 안내에 적힌 기관을 기관별로 다시 묶는다 */
      const m = new Map();
      topics.topics.forEach(t => (t.agencies || []).forEach(a => {
        const k = a.name; if (!m.has(k)) m.set(k, { ...a, topics: [] });
        m.get(k).topics.push(t);
      }));
      $('#agencies').innerHTML = [...m.values()].sort((a, b) => b.topics.length - a.topics.length).map(a => `<li><div class="ag-n"><b>${esc(a.name)}</b>${a.url ? `<a href="${esc(safeUrl(a.url))}" target="_blank" rel="noopener">누리집 ${ic('ext', 'sm')}</a>` : ''}</div>
        <div class="ag-t">${a.topics.map(t => `<a href="${G.topicUrl(t.id)}">${esc(t.name)}</a>`).join('')}</div>${a.tel ? `<a class="tel" href="tel:${esc(a.tel.replace(/[^\d]/g, ''))}">${esc(a.tel)}</a>` : '<span></span>'}</li>`).join('');
      $('#photoList').innerHTML = g.credits.map(c => `<li>${G.photo(c.photo[0], '110px')}<span><a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.title)}</a> · ${esc(c.by)} · <a href="${esc(c.license_url)}" target="_blank" rel="noopener">${esc(c.license)}</a></span></li>`).join('') + `<li><span>${esc(g.credits_rest)}</span></li>`;
      if (location.hash === '#photos') $('#photos').scrollIntoView();
    } catch (e) {
      console.error(e);
      $('#contacts').innerHTML = '<li class="empty" role="alert">연락처를 불러오지 못했습니다. 무료 법률 상담은 132입니다.</li>';
    }
    L.boot();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
