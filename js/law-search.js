/* 렛츠로 검색 — 검색어 해석과 색인 조회. 화면(DOM)을 다루지 않아 Node 로 시험할 수 있다(tests/test_search.py).
   색인은 배포할 때 scripts/build_search_lookup.py 가 만든다(구조 설명도 그 파일에). */
(root => {
  'use strict';
  const KINDS = ['prec', 'detc', 'expc', 'decc', 'comm', 'spec', 'rule', 'ordin', 'form', 'bill'];

  /* 띄어쓰기·기호를 없앤 비교용 글(색인을 만들 때와 같은 규칙) */
  const squash = s => String(s || '').toLowerCase().replace(/[^0-9a-z가-힣]+/g, '');
  function shardOf(key, shards) {
    let h = 2166136261;
    for (let i = 0; i < key.length; i++) h = Math.imul(h ^ key.charCodeAt(i), 16777619) >>> 0;
    return h % shards;
  }
  function decode(b64) {
    const bin = atob(b64 || '');
    const out = [];
    let doc = -1, gap = 0, shift = 0;
    for (let i = 0; i < bin.length; i++) {
      const c = bin.charCodeAt(i);
      gap |= (c & 127) << shift;
      if (c & 128) { shift += 7; } else { doc += gap; out.push(doc); gap = 0; shift = 0; }
    }
    return out;
  }
  function intersect(a, b) {
    const out = [];
    for (let i = 0, j = 0; i < a.length && j < b.length;) {
      if (a[i] === b[j]) { out.push(a[i]); i++; j++; } else if (a[i] < b[j]) i++; else j++;
    }
    return out;
  }

  /* ------------------------------------------------------------ 검색어 해석 */
  const JOSA = /(?:에서|에게|한테|으로|까지|부터|이랑|하고|을|를|이|가|은|는|에|의|로|와|과|도)$/;
  /* 서술어: '못 받았어요', '안 줘요', '되나요', '했는데' — 찾을 단어가 아니다 */
  const VERB = /^(?:못|안|좀|왜|어떻게|어떡해|얼마|제가|내가|저는|나는|너무|자꾸|계속|많이|갑자기|아직|정말|진짜|어디서?|언제|무엇|뭐|받을|받는|있는|없는|하는|되는)$|(?:요|니다|니까|나요|까|죠|는데|했어|됐어|받았어|못해|안줘|싶어|싶은|돼)$/;
  function parse(raw, dict) {
    const text = String(raw || '').trim();
    const same = dict.same || {}, soft = new Set(dict.soft || []);
    const words = [];
    for (const token of text.split(/[\s,./·ㆍ!?~"'()[\]]+/)) {
      const w = squash(token);
      if (!w) continue;
      const hint = Object.keys(same).filter(k => (k.length > 1 ? w.startsWith(k) : w === k || (w.startsWith(k) && JOSA.test(w) && w.length === 2))).sort((a, b) => b.length - a.length)[0];
      if (!hint && VERB.test(w)) continue;
      let base = w.length > 2 ? w.replace(JOSA, '') || w : w;
      if (/^[가-힣]{2,}죄$/.test(base)) base = base.slice(0, -1);        // 사기죄 → 사기
      const any = [...new Set([hint || base, ...(hint ? same[hint] : [])].map(squash))].filter(x => x.length > 1);
      if (any.length && !words.some(x => x.any[0] === any[0])) words.push({ any, soft: soft.has(base) });
    }
    if (words.length && words.every(w => w.soft)) words.forEach(w => { w.soft = false; });
    const no = /(?:^|\s)(\d{2,4})\s*([가-힣]{1,4})\s*(\d{1,7})(?=$|\s)/.exec(text);
    const topic = (dict.topics || []).find(([, re]) => new RegExp(re).test(text));
    return { text, words, caseNo: no && !/년|월|조|일/.test(no[2]) ? squash(no[0]) : '', topic: topic ? topic[0] : '' };
  }

  /* 법령·조문 바로가기: '형법 347조', '특가법', '층간소음' */
  function findLaws(raw, laws, parsed) {
    const text = String(raw || '').trim();
    const m = /제?\s*(\d{1,4})\s*조(?:\s*의\s*(\d{1,3}))?/.exec(text);
    const name = squash(m ? text.slice(0, m.index) : text);
    const ids = laws.laws.map(l => squash(l[1]));
    let law = ids.indexOf(name);
    if (law < 0 && name in laws.alias) law = laws.alias[name];
    if (law < 0 && name.startsWith('구')) { law = ids.indexOf(name.slice(1)); }
    const link = (i, label) => {
      const k = /제(\d+)조(?:의(\d+))?/.exec(label || '');
      return `statutes.html?law=${encodeURIComponent(laws.laws[i][0])}${k ? `&art=${k[1]}${k[2] ? `-${k[2]}` : ''}` : ''}`;
    };
    if (m) {
      const label = `제${+m[1]}조${m[2] ? `의${+m[2]}` : ''}`;
      if (law < 0) return [];
      if (laws.laws[law][2]) return [{ law: laws.laws[law][1], art: label, title: '', href: link(law, label) }];   // 조문 목록을 싣지 않은 법령
      const art = laws.arts.find(a => a[0] === law && a[1] === label);
      return art ? [{ law: laws.laws[law][1], art: label, title: art[2], href: link(law, label) }]
        : [{ law: laws.laws[law][1], art: '', title: `현행 법령에 없는 조문입니다(${label})`, href: link(law) }];
    }
    const out = [];
    if (law >= 0) out.push(law);
    else if (name.length >= 2) ids.forEach((n, i) => { if (n.includes(name) && out.length < 3) out.push(i); });
    const cards = out.map(i => ({ law: laws.laws[i][1], art: '', title: '', href: link(i) }));
    if (cards.length) return cards;
    const hard = (parsed ? parsed.words : []).filter(w => !w.soft);
    if (!hard.length) return [];
    // 두 글자 단어는 어절 첫머리에서만 맞춘다('사기'가 '분사기'·'조사기관'에 걸리지 않게)
    const hit = (title, x) => (x.length > 2 ? squash(title).includes(x) : title.split(/[\s,ㆍ·()]+/).some(t => squash(t).startsWith(x)));
    const found = laws.arts.filter(([, , title]) => hard.every(w => w.any.some(x => hit(title, x))));
    const rank = ([, , title]) => (hard.some(w => w.any.includes(squash(title))) ? 0 : 1);
    return found.sort((a, b) => rank(a) - rank(b) || a[2].length - b[2].length).slice(0, 4)
      .map(([i, label, title]) => ({ law: laws.laws[i][1], art: label, title, href: link(i, label) }));
  }

  /* ------------------------------------------------------------ 색인 조회 */
  function create(load, base = 'data/archive/lookup/') {
    let index = null, tries = 0;
    const meta = async () => index || (index = await load(`${base}index.json${tries ? `?r=${tries}` : ''}`));
    const dir = async () => `${base}${(await meta()).build}/`;
    /* 화면을 열어 둔 사이 새로 배포되면 옛 색인 폴더가 사라진다 — 목차를 새로 받아 한 번 더 찾는다 */
    const fresh = fn => async arg => {
      try { return await fn(arg); } catch (e) { if (!index) throw e; index = null; tries += 1; return fn(arg); }
    };
    async function posting(key) {
      const ix = await meta();
      return decode((await load(`${await dir()}p/${shardOf(key, ix.shards)}.json`))[key]);
    }
    /* 한 단어가 들어 있는 문서. 두 글자 조각이 모두 있는 문서로 좁힌다 */
    async function docsWith(field, word) {
      const grams = [...new Set(Array.from({ length: word.length - 1 }, (_, i) => word.slice(i, i + 2)))];
      const lists = (await Promise.all(grams.map(g => posting(field + g)))).sort((a, b) => a.length - b.length);
      return lists.reduce((a, b) => (a.length ? intersect(a, b) : a));
    }
    async function wordDocs(w) {
      const parts = await Promise.all(w.any.map(async x => [await docsWith('t', x), await docsWith('b', x)]));
      const score = new Map();
      for (const [title, body] of parts) {
        body.forEach(d => { if (!score.has(d)) score.set(d, 1); });
        title.forEach(d => score.set(d, 3));
      }
      return score;
    }
    /* → {ids: {유형: [문서 번호…]}, total, relaxed}. 제목에 맞는 것 먼저, 같으면 최신순 */
    async function find(parsed) {
      const ix = await meta();
      let ranked = [], relaxed = false;
      if (parsed.caseNo) ranked = (await posting(`#${parsed.caseNo}`)).map(d => [d, 9]);
      if (!ranked.length && parsed.words.length) {
        const maps = await Promise.all(parsed.words.map(wordDocs));
        const hard = maps.filter((_, i) => !parsed.words[i].soft);
        const softs = maps.filter((_, i) => parsed.words[i].soft);
        const sum = new Map(), n = new Map();
        hard.forEach(m => m.forEach((s, d) => { sum.set(d, (sum.get(d) || 0) + s); n.set(d, (n.get(d) || 0) + 1); }));
        const need = k => { const out = []; sum.forEach((s, d) => { if (n.get(d) >= k) out.push([d, s + 4 * (n.get(d) - k)]); }); return out; };
        ranked = need(hard.length);
        for (let k = hard.length - 1; !ranked.length && k >= Math.max(1, Math.ceil(hard.length / 2)); k--) { ranked = need(k); relaxed = true; }
        const names = parsed.words.filter(w => !w.soft).map(w => w.any[0]);
        if (ranked.length && !relaxed && names.length > 1) {             // '보증금 반환' → 제목에 '보증금반환'이 이어진 것을 앞으로
          const joined = new Set(await docsWith('t', names.join('')));
          ranked.forEach(r => { if (joined.has(r[0])) r[1] += 2; });
        }
        ranked.forEach(r => softs.forEach(m => { if (m.has(r[0])) r[1] += 1; }));
      }
      ranked.sort((a, b) => b[1] - a[1] || a[0] - b[0]);
      const ids = {};
      KINDS.forEach(k => {
        const [from, to] = ix.ranges[k] || [0, 0];
        ids[k] = ranked.filter(r => r[0] >= from && r[0] < to).map(r => r[0]);
      });
      return { ids, total: ranked.length, relaxed: relaxed && ranked.length > 0 };
    }
    /* 문서 번호 → 화면 항목 */
    async function docs(ids) {
      const ix = await meta();
      return Promise.all(ids.map(async d => {
        const [t, seq, title, no, date, org, cat, snip, hl] = (await load(`${await dir()}d/${Math.floor(d / ix.chunk)}.json`))[d % ix.chunk];
        return { t, seq, title, no, date, org, cat, snip, ...(hl ? { hl } : {}) };
      }));
    }
    /* 한 유형의 한 연도 목록(최신순). 연도별 목록 파일이 없는 유형이 쓴다 */
    async function year({ kind, y }) {
      const [from, to] = ((await meta()).years?.[kind] || {})[y] || [0, 0];
      return { total: to - from, page: (at, n) => docs(Array.from({ length: Math.max(0, Math.min(n, to - from - at)) }, (_, i) => from + at + i)) };
    }
    return { meta, find: fresh(find), docs, year: fresh(year), laws: fresh(async () => load(`${await dir()}laws.json`)) };
  }

  const api = { KINDS, squash, shardOf, decode, intersect, parse, findLaws, create };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.LawSearch = api;
})(typeof window !== 'undefined' ? window : globalThis);
