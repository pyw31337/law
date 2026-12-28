/* 홈 히어로 슬라이드 — 매일 04:00 일일 파이프라인이 갱신하는
   data/linked_feeds.json의 사건·사고 기사(news.items)를 최신순으로,
   법률 개념이 겹치지 않게 최대 5건 골라 소개한다. 부제는 지어내지 않고
   data/legal_concepts.json의 개념 풀이(plain)를 그대로 쓴다.
   기사 사진·언론사 등 출처는 접힌 출처 영역에만 적는다. */
(() => {
  const $ = s => document.querySelector(s);
  const hero = $('#hero');
  if (!hero) return;
  const DUR = 6000;
  const json = u => fetch(u).then(r => { if (!r.ok) throw new Error(u); return r.json(); });
  const dot = d => String(d || '').replaceAll('-', '. ') + '.';

  /* 기사 제목·요약에 검색어가 실제로 나오는 개념을 대표 개념으로 삼는다. */
  function primary(item, concepts) {
    const text = `${item.title || ''} ${item.summary || ''}`;
    const ids = (item.concepts || []).filter(id => concepts[id]);
    return ids.find(id => (concepts[id].search || []).some(w => text.includes(w))) || ids[0] || null;
  }

  function pick(items, concepts) {
    const rows = items
      .filter(x => x && x.title && x.url && x.image && x.date)
      .map(x => ({ ...x, concept: primary(x, concepts) }))
      .filter(x => x.concept)
      .sort((a, b) => b.date.localeCompare(a.date) || (b.score || 0) - (a.score || 0));
    const used = new Set(), out = [];
    for (const x of rows) { if (!used.has(x.concept)) { used.add(x.concept); out.push(x); } if (out.length === 5) break; }
    for (const x of rows) { if (out.length === 5) break; if (!out.includes(x)) out.push(x); }
    return out;
  }

  function render(feed, concepts) {
    const slides = pick(feed.news?.items || [], concepts);
    if (slides.length < 2) return; /* 데이터가 모자라면 정적 히어로를 그대로 둔다 */
    const box = $('#heroSlides'), tabs = $('#heroTabs'), src = $('#heroSrc');
    const title = $('#heroTitle'), sub = $('#heroSub'), cta = $('#heroCta');
    const date = $('#heroDate'), count = $('#heroCount'), pause = $('#heroPause');
    let cur = 0, timer = null, stopped = matchMedia('(prefers-reduced-motion: reduce)').matches;
    hero.style.setProperty('--hero-dur', `${DUR}ms`);

    slides.forEach((x, i) => {
      const img = document.createElement('img');
      img.src = x.image; img.alt = ''; img.decoding = 'async';
      if (i) img.loading = 'lazy';
      img.addEventListener('error', () => img.remove());
      box.append(img);
      const tab = document.createElement('button');
      tab.type = 'button'; tab.className = 'hero-tab'; tab.setAttribute('role', 'tab');
      const thumb = document.createElement('img');
      thumb.src = x.image; thumb.alt = ''; thumb.loading = 'lazy';
      thumb.addEventListener('error', () => thumb.remove());
      const label = document.createElement('span');
      label.textContent = concepts[x.concept].name;
      tab.append(thumb, label);
      tab.addEventListener('click', () => { show(i); restart(); });
      tabs.append(tab);
      const li = document.createElement('li');
      const a = document.createElement('a');
      a.href = x.url; a.target = '_blank'; a.rel = 'noopener'; a.textContent = x.title;
      li.append(`${x.press || '출처 미상'} · ${dot(x.date)} `, a);
      src.append(li);
    });
    const note = document.createElement('li');
    note.textContent = `뉴스보드 연동 데이터 갱신 ${dot(String(feed.generated_at || '').slice(0, 10))} · 개념 풀이는 렛츠로 법률 개념 사전`;
    src.append(note);

    function show(i) {
      cur = (i + slides.length) % slides.length;
      const x = slides[cur], c = concepts[x.concept];
      [...box.children].forEach((el, k) => el.classList.toggle('on', k === cur));
      [...tabs.children].forEach((el, k) => {
        el.setAttribute('aria-selected', String(k === cur));
        el.tabIndex = k === cur ? 0 : -1;
      });
      title.textContent = x.title;
      sub.textContent = `${c.name} — ${c.plain}`;
      date.textContent = dot(x.date); date.dateTime = x.date;
      count.firstChild.textContent = `${String(cur + 1).padStart(2, '0')} / ${String(slides.length).padStart(2, '0')}`;
      const topic = (x.topics || [])[0];
      if (topic) { cta.href = `topics.html?id=${encodeURIComponent(topic)}`; cta.removeAttribute('target'); cta.textContent = '관련 상황 보기'; }
      else { cta.href = x.url; cta.target = '_blank'; cta.rel = 'noopener'; cta.textContent = '기사 원문 보기'; }
    }
    function restart() {
      clearInterval(timer); timer = null;
      hero.classList.toggle('paused', stopped);
      pause.textContent = stopped ? '재생' : '일시정지';
      pause.setAttribute('aria-pressed', String(stopped));
      if (!stopped) timer = setInterval(() => show(cur + 1), DUR);
    }
    pause.hidden = false;
    pause.addEventListener('click', () => { stopped = !stopped; restart(); });
    tabs.addEventListener('keydown', e => {
      if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
      show(cur + (e.key === 'ArrowRight' ? 1 : -1)); restart();
      tabs.children[cur].focus();
    });
    document.addEventListener('visibilitychange', () => { if (document.hidden) clearInterval(timer); else restart(); });
    show(0); restart();
  }

  Promise.all([json('data/linked_feeds.json'), json('data/legal_concepts.json')])
    .then(([feed, raw]) => render(feed, Object.fromEntries((raw.concepts || []).map(c => [c.id, c]))))
    .catch(() => {}); /* 실패하면 정적 히어로 유지 */
})();
