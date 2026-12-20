#!/usr/bin/env python3
"""Integrate historical precedents, solutions, live Assembly bills, and law.go.kr syncs
into domain-level analytics for Let's Law, Let's Insu, Asset, and Limery."""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

DOMAINS: list[dict[str, Any]] = [
    {"id": "housing_lease", "label": "주거·전월세·부동산", "targets": ["asset", "limery"], "keywords": ["주택", "전세", "월세", "임대차", "전월세", "보증금", "부동산", "청약", "관리비"]},
    {"id": "insurance_liability", "label": "보험·배상·의료", "targets": ["insu", "limery"], "keywords": ["보험", "실손", "약관", "장해", "상해", "질병", "배상", "의료", "진단비", "면책"]},
    {"id": "family_welfare", "label": "가족·보육·복지", "targets": ["limery"], "keywords": ["육아", "아동", "돌봄", "출산", "양육", "가족", "복지", "기초생활", "노인", "연금"]},
    {"id": "labor_tax", "label": "근로·고용·조세", "targets": ["limery", "asset"], "keywords": ["근로", "퇴직", "임금", "산재", "고용", "소득세", "상속", "증여", "세금"]},
    {"id": "traffic_safety", "label": "교통·운전·생활안전", "targets": ["insu", "cctv"], "keywords": ["교통", "자동차", "음주", "도로", "운전", "사고", "재난"]},
    {"id": "consumer_digital", "label": "소비자·개인정보·상거래", "targets": ["cart", "buy", "pick"], "keywords": ["소비자", "환불", "전자상거래", "개인정보", "통신", "플랫폼", "저작권"]},
]


def _load(name: str, default: Any) -> Any:
    p = DATA / name
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _text(item: dict[str, Any], *keys: str) -> str:
    return " ".join(str(item.get(k) or "") for k in keys)


def main() -> int:
    bills_doc = _load("korean_bills_live.json", {})
    lawgo_doc = _load("korean_lawgo_live.json", {})
    prec_doc = _load("precedents_db.json", {})
    sol_doc = _load("daily_life_legal_solutions_db.json", {})

    bills = bills_doc.get("bills") or []
    precs = (lawgo_doc.get("precedents_recent") or []) + (prec_doc.get("cases") or prec_doc.get("precedents") or [])
    detcs = lawgo_doc.get("constitutional_recent") or []
    expcs = lawgo_doc.get("interpretations_recent") or []
    solutions = sol_doc.get("solutions") or sol_doc.get("categories") or []

    # Deduplicate precedents by case_number or title
    seen_p = set()
    uniq_precs = []
    for p in precs:
        key = str(p.get("case_number") or p.get("title") or "")
        if key and key in seen_p:
            continue
        if key:
            seen_p.add(key)
        uniq_precs.append(p)

    committee_counts = Counter(str(b.get("committee") or "미지정") for b in bills)
    proc_counts = Counter(str(b.get("proc_result") or "계류·심사중") for b in bills)

    domain_rows = []
    cross_signals = []
    for dom in DOMAINS:
        kws = dom["keywords"]
        m_bills = [b for b in bills if any(k in _text(b, "title", "committee") for k in kws)]
        m_precs = [p for p in uniq_precs if any(k in _text(p, "title", "summary", "category", "case_type") for k in kws)]
        m_detcs = [d for d in detcs if any(k in _text(d, "title", "summary") for k in kws)]
        m_expcs = [e for e in expcs if any(k in _text(e, "title", "summary") for k in kws)]
        m_sols = [s for s in solutions if isinstance(s, dict) and any(k in _text(s, "title", "category", "summary", "law") for k in kws)]

        domain_rows.append({
            "domain_id": dom["id"],
            "label": dom["label"],
            "target_services": dom["targets"],
            "counts": {
                "assembly_bills": len(m_bills),
                "court_precedents": len(m_precs),
                "constitutional_rulings": len(m_detcs),
                "legal_interpretations": len(m_expcs),
                "daily_solutions": len(m_sols),
                "total_linked": len(m_bills) + len(m_precs) + len(m_detcs) + len(m_expcs) + len(m_sols),
            },
            "top_bills": [{"bill_no": b.get("bill_no"), "title": b.get("title"), "propose_dt": b.get("propose_dt"), "url": b.get("public_url")} for b in m_bills[:5]],
            "top_precedents": [{"case_number": p.get("case_number"), "title": p.get("title"), "decision_date": p.get("decision_date"), "url": p.get("public_url")} for p in m_precs[:5]],
        })
        if m_bills or m_precs:
            cross_signals.append({
                "domain": dom["label"],
                "targets": dom["targets"],
                "signal": f"22대 의안 {len(m_bills)}건 · 판례 {len(m_precs)}건 · 법령해석 {len(m_expcs)}건 교차연결",
            })

    out = {
        "schema": "letslaw.integrated_analytics.v1",
        "generated_at": datetime.now(KST).isoformat(),
        "sources": {
            "bills_count": len(bills),
            "bills_catalog_total": ((bills_doc.get("meta") or {}).get("total_catalog_count")),
            "lawgo_archive_total": ((lawgo_doc.get("archive_totals") or {}).get("total")),
            "recent_unique_precedents": len(uniq_precs),
            "recent_constitutional": len(detcs),
            "recent_interpretations": len(expcs),
            "daily_solutions": len(solutions),
        },
        "bill_stage_breakdown": dict(proc_counts.most_common(10)),
        "top_committees": dict(committee_counts.most_common(10)),
        "domain_matrix": domain_rows,
        "cross_service_signals": cross_signals,
    }
    out_path = DATA / "integrated_legal_analytics.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] integrated_legal_analytics.json: domains={len(domain_rows)}, total_bills={len(bills)}, unique_precs={len(uniq_precs)}")
    return 0


def _details_ran_recently(hours: float = 6) -> bool:
    """판례 전문 수집(collect_precedent_details)이 최근에 끝났는지 — 상태 파일의 at 으로 판단."""
    import os
    if os.environ.get("LETSLAW_DETAILS_DONE") == "1":
        return True
    try:
        at = json.loads((Path(__file__).resolve().parents[1] / "data" / "collect_state.json")
                        .read_text(encoding="utf-8")).get("detail_analysis", {}).get("at", "")
        return (datetime.now(KST) - datetime.fromisoformat(at)).total_seconds() < hours * 3600
    except (OSError, ValueError, TypeError):
        return False


def run_case_analysis_pipeline() -> None:
    """판례 심층 분석(RULE #78)을 같은 일일 작업 안에서 갱신한다.

    워크플로 YAML 은 GitHub App 의 `workflows` 권한이 있어야 고칠 수 있어서,
    이미 매일 도는 이 스크립트에서 전문 수집 → 구조화 → 화면 색인 생성을 이어서 돌린다.
    실패·시간 초과는 ::warning:: 으로 로그에 남기고 다음 단계로 넘어간다(하루치 수집 결과는 커밋되게).
    """
    import os
    import subprocess
    import sys
    from pathlib import Path

    here = Path(__file__).resolve().parent
    # (명령, 제한 시간 초). 한 단계가 늘어져도 하루치 수집 전체가 240분 한도에 걸려 버려지지 않게 끊고 다음으로 간다.
    # 2026-12-15·17: 이 단계가 214분 걸려 작업 전체가 취소됐다.
    steps = [(cmd, 1800) for cmd in ([
        [sys.executable, str(here / "collect_precedent_details.py"),
         "--limit", os.environ.get("LETSLAW_DETAIL_LIMIT", "700"), "--workers", "3",
         "--scope", os.environ.get("LETSLAW_DETAIL_SCOPE", "auto")],
    ] if not _details_ran_recently() else [])]   # 워크플로우의 앞 단계(funnel)에서 방금 수집했으면 다시 돌지 않는다
    steps.append(([sys.executable, str(here / "build_case_analysis.py")], 900))
    # 뉴스·세계 사례는 하루 걸러 한 번(외부 요청이 많은 단계)
    day_of_year = datetime.now(KST).timetuple().tm_yday
    if os.environ.get("LETSLAW_ANALYSIS_EXTRAS", "1") == "1" and day_of_year % 2 == 0:
        # 요청 간격 3.5초·동시 1개 — 구글 뉴스 RSS 가 짧은 간격에 429/503 을 준다(2026-12-08 실측)
        at = len(steps) - 1   # 사례 분석 전에 넣는다
        steps.insert(at, ([sys.executable, str(here / "build_case_news.py"),
                           "--limit", "120", "--min-years", "5", "--workers", "1", "--interval", "3.5"], 1500))
        steps.insert(at, ([sys.executable, str(here / "build_global_crimes.py")], 600))
    failed = []
    for cmd, limit in steps:
        name = Path(cmd[1]).name
        print(f"[analysis] {' '.join(cmd[1:])} (최대 {limit // 60}분)", flush=True)
        try:
            r = subprocess.run(cmd, timeout=limit)
            if r.returncode:
                failed.append(f"{name} exit {r.returncode}")
        except subprocess.TimeoutExpired:
            # 각 수집기는 중간 저장(체크포인트)을 하므로 다음 실행에서 이어 간다
            failed.append(f"{name} 시간 초과({limit // 60}분)")
    if failed:
        print("::warning::분석 단계 일부 중단 — " + ", ".join(failed), flush=True)


if __name__ == "__main__":
    run_case_analysis_pipeline()
    raise SystemExit(main())
