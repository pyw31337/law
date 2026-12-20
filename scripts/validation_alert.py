#!/usr/bin/env python3
"""교차검증 새 불일치 알림.

직전 커밋의 data/cross_validation.json 과 지금 결과를 비교해, 새로 생긴 불일치(flagged)와
검토 대기 중인 조문 개정을 모아 .cache/validation_alert.md 로 쓴다.
GitHub Actions 는 이 파일이 있으면 'validation-alert' 라벨의 열린 이슈에 댓글을 달거나 새 이슈를 연다.
새 불일치가 없으면 파일을 만들지 않는다.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".cache" / "validation_alert.md"


def key(check_id: str, it: dict) -> str:
    return "|".join(str(it.get(k, "")) for k in ("law", "art", "topic", "idx", "id", "case_no", "url", "concept")) + "|" + check_id


def flagged(doc: dict) -> dict[str, tuple[str, dict]]:
    unver = {"single_source", "not_in_archive", "unsourced_metric", "in_attachment"}
    out = {}
    for c in doc.get("checks", []):
        for it in c.get("items", []):
            st = it.get("status")
            if st not in ("ok", "n/a") and st not in unver:
                # 50년 초과 보도 형량(외국 법원 판결 등)은 통계에서 자동 제외되는 알려진 유형 — 알림 대상 아님
                if c["id"] == "news_case_bounds" and "50년 초과" in (it.get("note") or ""):
                    continue
                out[key(c["id"], it)] = (c["title"], it)
    return out


def main() -> int:
    cur = json.loads((ROOT / "data" / "cross_validation.json").read_text(encoding="utf-8"))
    try:
        prev = json.loads(subprocess.check_output(["git", "-C", str(ROOT), "show", "HEAD:data/cross_validation.json"], text=True))
    except Exception:  # noqa: BLE001
        prev = {"checks": []}
    now, before = flagged(cur), flagged(prev)
    new = {k: v for k, v in now.items() if k not in before}
    changes = json.loads((ROOT / "data" / "statute_changes.json").read_text(encoding="utf-8")) if (ROOT / "data" / "statute_changes.json").exists() else {"events": []}
    open_amend = [e for e in changes.get("events", []) if e.get("status") != "reviewed"]
    if OUT.exists():
        OUT.unlink()
    if not new and not any(e.get("detected") == cur.get("generated_at", "")[:10] for e in open_amend):
        print(f"[alert] 새 불일치 없음 (현재 불일치 {len(now)}건)")
        return 0
    s = cur.get("summary", {})
    lines = [f"## 교차검증 {cur.get('generated_at', '')[:10]} — 새 불일치 {len(new)}건",
             f"대조 {s.get('records', 0):,}건 · 일치 {s.get('passed', 0):,} · 불일치 {s.get('flagged', 0):,} · 확인 불가 {s.get('unverified', 0):,}", ""]
    for title, it in list(new.values())[:40]:
        what = it.get("law") and f"{it['law']} {it.get('art', '')}" or it.get("label") or it.get("charge") or it.get("case_no") or it.get("id") or ""
        link = f" ([원문]({it['url']}))" if str(it.get("url", "")).startswith("http") else ""
        lines.append(f"- **{title}** · {what} — {it.get('note') or it.get('status')}{link}")
    if open_amend:
        lines += ["", f"### 검토 대기 조문 개정 {len(open_amend)}건",
                  "확인·수정 후 `data/statute_changes.json` 의 status 를 `reviewed` 로 바꿔 주세요."]
        for e in open_amend[:20]:
            lines.append(f"- {e['detected']} {e['law']} {e['art']} → 인용: {', '.join(e.get('used_in', [])[:3])} ([원문]({e.get('url')}))")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[alert] 새 불일치 {len(new)}건 · 검토 대기 개정 {len(open_amend)}건 → {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
