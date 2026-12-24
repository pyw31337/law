/* 렛츠로 — 상단 신규 입법·시행 알림 배너 (index / statutes / bills 공용) */
(() => {
  'use strict';
  const L = window.LAW;
  const $ = s => document.querySelector(s);
  const esc = L.esc;

  const STATUS_TAG = { '공포·시행': '시행', '가결·공포 대기': '가결', '계류': '계류', '종료(폐기·철회)': '종료' };

  function when(it) {
    if (it.prom_dt) return `공포 ${it.prom_dt}`;
    if (it.proc_dt) return `${it.proc_result || '처리'} ${it.proc_dt}`;
    return `발의 ${it.propose_dt}`;
  }

  function itemHTML(it) {
    const tag = STATUS_TAG[it.status] || '발의';
    const cat = it.re_category ? `<span class="tag-c">${esc(it.re_category)}</span>` : '';
    const special = it.is_special_law ? '<span class="tag-c">특별법</span>' : '';
    return `<button type="button" class="la-row" data-bill="${esc(it.no)}">
      <span class="la-state s-${tag}">${tag}</span>
      <span class="la-name">${esc(it.name)}</span>
      <span class="la-meta">${esc(when(it))}${it.prom_law && it.prom_law !== it.name ? ` · ${esc(it.prom_law)}` : ''}</span>
      <span class="la-tags">${cat}${special}</span>
    </button>`;
  }

  async function boot() {
    const host = $('#lawAlert');
    if (!host) return;
    let feed;
    try {
      feed = await L.json('data/laws/alerts_light.json');
    } catch (e) {
      return;
    }
    const items = (feed && feed.items) || [];
    if (!items.length) return;
    /* 최근 공포·가결을 먼저, 그다음 최근 발의 */
    const rank = { '공포·시행': 0, '가결·공포 대기': 1, '계류': 2, '종료(폐기·철회)': 3 };
    items.sort((a, b) => (rank[a.status] ?? 9) - (rank[b.status] ?? 9) || String(b.proc_dt || b.propose_dt).localeCompare(String(a.proc_dt || a.propose_dt)));
    /* 홈은 이미 공포된 법만 날짜순으로 간단히 보여 준다 */
    if (host.dataset.view === 'home') {
      const seen = new Set();
      const laws = items.filter(i => i.prom_dt && i.prom_law).sort((a, b) => b.prom_dt.localeCompare(a.prom_dt)).filter(i => !seen.has(i.prom_law) && seen.add(i.prom_law)).slice(0, 5);
      if (!laws.length) return;
      const m = +laws[0].prom_dt.slice(5, 7);
      const same = laws.every(i => +i.prom_dt.slice(5, 7) === m);
      host.innerHTML = `<h2>${same ? `${m}월에 공포된 법` : '새로 공포된 법'}</h2><ul class="lw">${laws.map(i => `<li><a href="bills.html?no=${encodeURIComponent(i.no)}"><time datetime="${esc(i.prom_dt)}">${same ? '' : `${+i.prom_dt.slice(5, 7)}.`}${+i.prom_dt.slice(8)}${same ? '일' : ''}</time>${esc(i.prom_law)}</a></li>`).join('')}</ul><a class="more2" href="bills.html?scope=promulgated">새 법과 법안 모두 보기</a>`;
      host.closest('section[hidden]')?.removeAttribute('hidden');
      host.hidden = false;
      return;
    }
    const top = items.slice(0, 4);
    host.innerHTML = `
      <div class="la-head">
        <span class="la-title">${L.ic('landmark', 'sm')}요즘 법이 이렇게 바뀝니다</span>
        <a class="la-more" href="bills.html?scope=promulgated">역대 법안 원장 →</a>
      </div>
      <div class="la-body">${top.map(itemHTML).join('')}</div>
      <p class="la-note">최근 120일 발의·가결·공포 법안 중 최신순. 시행일·계도기간은 법령 부칙에서 확인된 것만 표시합니다.</p>`;
    host.hidden = false;
    host.addEventListener('click', e => {
      const b = e.target.closest('[data-bill]');
      if (b) location.href = `bills.html?no=${encodeURIComponent(b.dataset.bill)}`;
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
