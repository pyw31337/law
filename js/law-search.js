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

  /* ------------------------------------------------------------ 압축 풀기 */
  /* 브라우저에 DecompressionStream 이 없을 때(iOS 16.3 이하 등) 쓰는 DEFLATE 해제(RFC 1951) */
  const LEN = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258];
  const LENX = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
  const DIST = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577];
  const ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];
  function inflate(src, at, size) {
    const out = new Uint8Array(size);
    let n = 0, hold = 0, have = 0;
    const bits = k => {
      while (have < k) { if (at >= src.length) throw new Error('압축 자료가 끊겼습니다'); hold |= src[at++] << have; have += 8; }
      const v = hold & ((1 << k) - 1); hold >>>= k; have -= k; return v;
    };
    const tree = lens => {
      const count = new Uint16Array(16), offs = new Uint16Array(16), symbol = new Uint16Array(lens.length);
      lens.forEach(l => { count[l]++; }); count[0] = 0;
      for (let i = 1; i < 16; i++) offs[i] = offs[i - 1] + count[i - 1];
      lens.forEach((l, s) => { if (l) symbol[offs[l]++] = s; });
      return { count, symbol };
    };
    const read = t => {
      for (let len = 1, code = 0, first = 0, index = 0; len < 16; len++) {
        code |= bits(1);
        const c = t.count[len];
        if (code - c < first) return t.symbol[index + code - first];
        index += c; first = (first + c) << 1; code <<= 1;
      }
      throw new Error('압축 자료가 잘못됐습니다');
    };
    for (let last = 0; !last;) {
      last = bits(1);
      const type = bits(2);
      if (type === 0) {
        hold = have = 0;
        const len = src[at] | src[at + 1] << 8;
        out.set(src.subarray(at + 4, at + 4 + len), n); at += 4 + len; n += len;
        continue;
      }
      let lit, dist;
      if (type === 1) {
        lit = tree(Array.from({ length: 288 }, (_, i) => (i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8)));
        dist = tree(Array(30).fill(5));
      } else {
        const nl = bits(5) + 257, nd = bits(5) + 1, nc = bits(4) + 4, cl = Array(19).fill(0), lens = [];
        for (let i = 0; i < nc; i++) cl[ORDER[i]] = bits(3);
        const ct = tree(cl);
        while (lens.length < nl + nd) {
          const s = read(ct);
          if (s < 16) lens.push(s);
          else {
            const v = s === 16 ? lens[lens.length - 1] : 0;
            for (let k = s === 16 ? 3 + bits(2) : s === 17 ? 3 + bits(3) : 11 + bits(7); k; k--) lens.push(v);
          }
        }
        lit = tree(lens.slice(0, nl)); dist = tree(lens.slice(nl));
      }
      for (let s = read(lit); s !== 256; s = read(lit)) {
        if (s < 256) { out[n++] = s; continue; }
        const len = LEN[s - 257] + bits(LENX[s - 257]), d = read(dist);
        const back = DIST[d] + bits(d < 4 ? 0 : (d >> 1) - 1);
        for (let k = 0; k < len; k++, n++) out[n] = out[n - back];
      }
    }
    return out;
  }
  /* gzip 바이트 → JSON. 서버가 이미 풀어서 준 경우(gzip 표시가 없음)는 그대로 읽는다. 머리말은 색인을 만들 때 쓰는 10바이트 고정 꼴 */
  async function unpack(buffer, native = typeof DecompressionStream !== 'undefined') {
    let bytes = new Uint8Array(buffer);
    if (bytes[0] === 0x1f && bytes[1] === 0x8b) {
      const e = bytes.length;
      bytes = native
        ? new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer())
        : inflate(bytes, 10, (bytes[e - 4] | bytes[e - 3] << 8 | bytes[e - 2] << 16 | bytes[e - 1] << 24) >>> 0);
    }
    return JSON.parse(new TextDecoder().decode(bytes));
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
        const [t, seq, title, no, date, org, cat, snip, hl] = (await load(`${await dir()}d/${Math.floor(d / ix.chunk)}.json.gz`))[d % ix.chunk];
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

  const api = { KINDS, squash, shardOf, decode, intersect, unpack, parse, findLaws, create };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.LawSearch = api;
})(typeof window !== 'undefined' ? window : globalThis);
