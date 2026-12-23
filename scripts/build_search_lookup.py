#!/usr/bin/env python3
"""scripts/build_search_lookup.py — 검색어에 걸리는 조각만 내려받는 검색 색인을 만든다.

  python3 scripts/build_search_lookup.py [출력 폴더=data/archive/lookup]

배포(pages.yml)할 때마다 새로 만들고 **저장소에는 커밋하지 않는다**(매일 바뀌는 수십 MB 가 이력에 쌓이지 않게).
화면(js/law-search.js)은 이 색인이 없으면 예전 방식(search/<유형>-<연도>.json 순차 읽기)으로 찾는다.

구조
  index.json      현재 묶음 폴더 이름(build)·유형별(ranges)·연도별(years) 문서 번호 구간·묶음 크기. 문서 번호는 유형별 → 최신순이라 번호 순서가 곧 최신순이다
  <build>/d/<n>.json.gz  문서 DOC_CHUNK 건씩 [유형, 일련번호, 제목, 사건번호, 날짜, 기관, 분야, 요지 앞부분, 헤드라인]
  <build>/p/<n>.json  {두 글자: 문서 번호 목록}. 't가나'=제목, 'b가나'=요지, '#사건번호'=정확한 번호
                  번호 목록은 앞 번호와의 차이를 7비트씩 이어 쓴 뒤(varint) base64 로 적는다
  <build>/laws.json   법령 이름·별칭·조문 제목
"""
from __future__ import annotations

import base64
import gzip
import html
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import law_names  # noqa: E402
import lawdb  # noqa: E402
import publish_extra  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
KINDS = ("prec", "detc", "expc", "decc", "comm", "spec", "rule", "ordin", "form", "bill")
DOC_CHUNK = 64
SHARDS = 2048
BODY_MAX = 400
EXTRA_BODY = 200          # 배포 때 합치는 유형은 자료가 많아 요지를 짧게 싣는다(사이트 한도 1GB)
_KEEP = re.compile(r"[^0-9a-z가-힣]+")


def squash(text: str) -> str:
    """띄어쓰기·기호를 없앤 비교용 글. '손해 배상'과 '손해배상'을 같게 본다(js/law-search.js 와 같은 규칙)."""
    return _KEEP.sub("", (text or "").lower())


def shard_of(key: str) -> int:
    """js/law-search.js shardOf 와 같은 해시(FNV-1a, UTF-16 단위)."""
    h = 2166136261
    for ch in key:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h % SHARDS


def put(store: dict, last: dict, key: str, doc: int) -> None:
    gap = doc - last.get(key, -1)
    last[key] = doc
    buf = store.get(key)
    if buf is None:
        buf = store[key] = bytearray()
    while gap > 127:
        buf.append(gap & 127 | 128)
        gap >>= 7
    buf.append(gap)


def write(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def write_gz(path: Path, data) -> None:
    """문서 묶음은 색인에서 가장 커서 압축해 싣는다(사이트 한도 1GB). 화면은 law-search.js unpack 으로 푼다."""
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    path.write_bytes(gzip.compress(raw, 9, mtime=0))


def headlines(data: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in (data / "analysis" / "head").glob("*.json"):
        for seq, item in json.loads(path.read_text(encoding="utf-8"))["items"].items():
            out[seq] = item[0]
    return out


def build(rows, heads: dict[str, str], base: Path, build_id: str) -> tuple[dict, Path]:
    """rows: (kind, seq, title, case_no, decided, court, cat, summary). 유형별·최신순으로 정렬해 번호를 매긴다."""
    rows = sorted((r for r in rows if r[0] in KINDS), key=lambda r: (r[4] or "", r[1]), reverse=True)
    rows.sort(key=lambda r: KINDS.index(r[0]))
    if base.exists():
        shutil.rmtree(base)
    out = base / build_id
    (out / "d").mkdir(parents=True)
    (out / "p").mkdir()
    store: dict[str, bytearray] = {}
    last: dict[str, int] = {}
    ranges: dict[str, list[int]] = {}
    years: dict[str, dict[str, list[int]]] = {}      # 연도별 목록 파일이 없는 유형은 화면이 이 구간으로 목록을 만든다
    chunk: list = []
    for doc, (kind, seq, title, no, decided, court, cat, summary) in enumerate(rows):
        ranges.setdefault(kind, [doc, doc])[1] = doc + 1
        if kind in publish_extra.KINDS:
            years.setdefault(kind, {}).setdefault((decided or "")[:4] or "0000", [doc, doc])[1] = doc + 1
        t = squash(title)
        head = heads.get(seq, "") if kind == "prec" else ""
        b = squash(f"{head} {(summary or '')[:EXTRA_BODY if kind in publish_extra.KINDS else BODY_MAX]}")
        for key in {"t" + t[i:i + 2] for i in range(len(t) - 1)}:
            put(store, last, key, doc)
        for key in {"b" + b[i:i + 2] for i in range(len(b) - 1)}:
            put(store, last, key, doc)
        if no:
            put(store, last, "#" + squash(no), doc)
        snip = re.sub(r"\s+", " ", summary or "").strip()[:110]
        chunk.append([kind, seq, " ".join((title or no or "").split())[:160], no or "", decided or "", court or "",
                      cat or "", snip, head])
        if len(chunk) == DOC_CHUNK:
            write_gz(out / "d" / f"{doc // DOC_CHUNK}.json.gz", chunk)
            chunk = []
    if chunk:
        write_gz(out / "d" / f"{(len(rows) - 1) // DOC_CHUNK}.json.gz", chunk)
    shards: list[dict] = [{} for _ in range(SHARDS)]
    for key, buf in store.items():
        shards[shard_of(key)][key] = base64.b64encode(buf).decode("ascii")
    for i, shard in enumerate(shards):
        write(out / "p" / f"{i}.json", shard)
    index = {"schema": "letslaw.lookup.v1", "build": build_id, "total": len(rows), "chunk": DOC_CHUNK, "shards": SHARDS, "ranges": ranges, "years": years}
    write(base / "index.json", index)
    return index, out


def archive_summaries(root: str) -> dict[str, str]:
    """원장(legal 브랜치)의 요지. DB 에 요지가 없는 판례·행정심판을 본문 검색에 넣는다."""
    out: dict[str, str] = {}
    fields = {"prec": ("판결요지", "판시사항"), "detc": ("결정요지", "판시사항"), "decc": ("재결요지", "이유")}
    for kind, names in fields.items():
        for path in sorted((Path(root) / "lawgo" / kind).glob("*.json.gz")) if root else []:
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                for item in json.load(fh):
                    summary = item.get("summary") or {}
                    text = next((summary[n] for n in names if summary.get(n)), "")
                    if text:
                        out[item["id"]] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(str(text)))).strip()[:BODY_MAX]
    return out


def build_laws(data: Path, out: Path) -> int:
    """법령·조문 바로가기. 조문은 [법령 순번, 조문 표기, 제목]."""
    rows = json.loads((data / "archive" / "statutes.json").read_text(encoding="utf-8"))
    arts = []
    for i, row in enumerate(rows):
        if len(row) > 7:       # 배포 때 합친 법령은 이름만 싣는다(조문 제목까지 넣으면 검색 한 번에 수 MB)
            continue
        law = json.loads((data / "archive" / "law" / f"{row[0]}.json").read_text(encoding="utf-8"))
        arts += [[i, a[0], a[1]] for a in law["articles"]]
    ids = {law_names.key(r[1]): i for i, r in enumerate(rows)}
    alias = {law_names.key(k): ids[law_names.key(v)]
             for k, v in {**law_names.ABBR, **law_names.RENAMED, "헌법": "대한민국헌법"}.items()
             if law_names.key(v) in ids}
    write(out / "laws.json", {"laws": [[r[0], r[1], *r[7:8]] for r in rows], "alias": alias, "arts": arts})
    return len(arts)


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA / "archive" / "lookup"
    with sqlite3.connect(lawdb.MAIN_DB) as conn:
        sql = lawdb.all_rows_sql(conn)
        rows = [(r[0], r[1].split(":", 1)[-1], *r[2:]) for r in conn.execute(
            f"SELECT kind, id, title, case_no, decided, court, cat, summary FROM ({sql})")]
    legal = os.environ.get("LETSLAW_LEGAL_ROOT", "")
    extra = archive_summaries(legal)
    rows = [r if r[7] else (*r[:7], extra.get(f"{r[0]}:{r[1]}", "")) for r in rows]
    shown = json.loads((DATA / "archive" / "manifest.json").read_text(encoding="utf-8"))["totals"]
    rows += [r for r in publish_extra.rows(Path(legal)) if shown.get(r[0])] if legal else []      # 목록에 실은 유형만
    bills = json.loads((DATA / "archive" / "search" / "bill-all.json").read_text(encoding="utf-8"))
    rows += [("bill", no, name, no, day, "국회", "", "") for no, name, day in bills]
    # 폴더 이름을 배포마다 바꿔, 새 목차와 옛 조각이 섞여 엉뚱한 문서를 가리키지 않게 한다
    index, made = build(rows, headlines(DATA), out, time.strftime("%Y%m%d%H%M%S", time.gmtime()))
    arts = build_laws(DATA, made)
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(json.dumps({"docs": index["total"], "ranges": index["ranges"], "articles": arts, "with_summary": sum(1 for r in rows if r[7]),
                      "mb": round(size / 1e6, 1)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
