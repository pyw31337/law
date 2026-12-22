#!/usr/bin/env python3
"""렛츠로 분야 분류기 (RULE #77 law 분류 체계 + 생활법안용 복지·보건).

첫 매칭 방식은 '교육', '보험' 같은 넓은 단어 하나에 끌려가 오분류가 잦았다.
사건명(가중치 3) > 참조조문(2) > 본문(1) 점수 합산 방식으로 바꾸고,
점수가 없으면 사건 종류(형사/민사/가사/행정)로 보정한다.
"""
from __future__ import annotations

import re

CATEGORIES = [
    "헌법·선거",
    "형사·반부패",
    "민사·부동산",
    "노동·산업안전",
    "행정·조세",
    "가사·상속",
    "교통·손해배상",
    "IT·지식재산",
    "복지·보건",
]

_RULES: dict[str, re.Pattern] = {
    "헌법·선거": re.compile(r"헌법|위헌|헌법소원|헌법불합치|선거|정당|국민투표|기본권|탄핵"),
    "형사·반부패": re.compile(
        r"사기|횡령|배임|뇌물|청탁금지|부정청탁|금품등수수|살인|상해|폭행|절도|강도|마약|성폭력|강제추행|"
        r"명예훼손|모욕|업무방해|공무집행방해|과실치사|과실치상|위증|무고|협박|공갈|전기통신금융사기|"
        r"범죄수익|정치자금|직권남용|피고인|공소|형사소송|형법|형의 집행|보호관찰|성범죄|스토킹"
    ),
    "민사·부동산": re.compile(
        r"임대차|전세|보증금|부동산|소유권|등기|가등기|토지인도|건물|집합건물|분양|재건축|재개발|"
        r"약정금|부당이득|민사소송|민사집행|매매대금|대여금|채권|채무|근저당|경매|배당|예금|공사대금|유치권|사해행위"
    ),
    "노동·산업안전": re.compile(
        r"근로|임금|퇴직|해고|산업재해|산재|중대재해|산업안전|노동조합|부당노동|최저임금|고용|교원소청|"
        r"주휴|징계|직장 내 괴롭힘"
    ),
    "행정·조세": re.compile(
        r"처분취소|취소청구|부과처분|과세|소득세|법인세|부가가치세|지방세|취득세|양도소득|종합부동산세|관세|"
        r"행정심판|허가|인가|보험업|금융|은행|사업계획|영업정지|공무원|국가배상|폐기물|수용|보상금|행정절차|정보공개"
    ),
    "가사·상속": re.compile(
        r"이혼|위자료|재산분할|양육|친권|면접교섭|상속|유류분|유언|입양|친생|가사소송|이행명령|후견|혼인"
    ),
    "교통·손해배상": re.compile(
        r"교통사고|도로교통|자동차|음주운전|위험운전|운전자|스쿨존|어린이보호구역|보행자|자동차보험|"
        r"교통사고처리|자동차손해배상|도로|교통|철도|주차"
    ),
    "IT·지식재산": re.compile(
        r"특허|상표|저작권|디자인보호|영업비밀|부정경쟁|개인정보|정보통신망|전자금융|인공지능|데이터|"
        r"소프트웨어|플랫폼|가상자산|전자상거래|반도체"
    ),
    "복지·보건": re.compile(
        r"복지|기초생활|아동|영유아|보육|장애인|노인|건강보험|국민연금|의료|요양|교육|학교|출산|육아|돌봄|"
        r"감염병|약사|식품|청소년|연금"
    ),
}

_CASE_TYPE_FALLBACK = {
    "형사": "형사·반부패",
    "민사": "민사·부동산",
    "가사": "가사·상속",
    "일반행정": "행정·조세",
    "세무": "행정·조세",
    "특허": "IT·지식재산",
}

# 국회 상임위원회 → 분야 (의안명에 단서가 약할 때 보정)
_COMMITTEE_HINT = {
    "법제사법": "형사·반부패",
    "국토교통": "민사·부동산",
    "환경노동": "노동·산업안전",
    "기후에너지환경노동": "노동·산업안전",
    "기획재정": "행정·조세",
    "재정경제": "행정·조세",
    "행정안전": "행정·조세",
    "과학기술정보방송통신": "IT·지식재산",
    "보건복지": "복지·보건",
    "교육": "복지·보건",
    "여성가족": "가사·상속",
    "성평등가족": "가사·상속",
    "정무": "행정·조세",
}


def by_title(title: str) -> str:
    """제목만으로 분야가 정해지는 사건. 학교폭력 '가해학생 징계'는 '징계' 때문에 노동 분야로 갔다."""
    return "복지·보건" if re.search(r"학교\s*폭력|가해\s*학생", title or "") else ""


def _score(text: str, weight: int, scores: dict[str, int]) -> None:
    if not text:
        return
    for cat, pat in _RULES.items():
        hits = len(pat.findall(text))
        if hits:
            scores[cat] = scores.get(cat, 0) + weight * min(hits, 3)


def classify(
    title: str = "",
    statutes: str = "",
    body: str = "",
    case_type: str = "",
    committee: str = "",
    default: str = "민사·부동산",
) -> str:
    if by_title(title):
        return by_title(title)
    scores: dict[str, int] = {}
    _score(title, 3, scores)
    _score(statutes, 2, scores)
    _score(body[:600] if body else "", 1, scores)
    # 본문 속 '헌법 제27조' 같은 인용만으로 헌법 분야가 되지 않도록 제목에 없으면 본문 점수를 뺀다
    if "헌법·선거" in scores and not _RULES["헌법·선거"].search(title or ""):
        body_hits = len(_RULES["헌법·선거"].findall((body or "")[:600]))
        scores["헌법·선거"] -= min(body_hits, 3)
        if scores["헌법·선거"] <= 0:
            scores.pop("헌법·선거")
    for key, cat in _COMMITTEE_HINT.items():
        if committee and key in committee:
            scores[cat] = scores.get(cat, 0) + 2
            break
    if case_type in _CASE_TYPE_FALLBACK:
        scores[_CASE_TYPE_FALLBACK[case_type]] = scores.get(_CASE_TYPE_FALLBACK[case_type], 0) + 1
    if not scores:
        return default
    # 동점이면 CATEGORIES 순서(더 구체적인 법 영역 우선)
    return max(CATEGORIES, key=lambda c: (scores.get(c, 0), -CATEGORIES.index(c)))
