#!/usr/bin/env python3
"""렛츠로 판례 심층 분석 추출기 (RULE #78).

판결문(법제처 OPEN API `판례내용`) 한 건에서 다음을 뽑는다.

- 주문(형량): 징역·금고·벌금·무기·사형·집행유예·선고유예·무죄·면소·공소기각
- 심급: 사건번호 접미(고합·고단 → 1심, 노 → 2심, 도 → 3심)와 법원명
- 원심: 【원심판결】의 법원·선고일·사건번호
- 판결문 안에서 언급된 다른 심급의 형량("원심은 징역 12년을 선고하였다")
- 범죄 대분류·세분류(교통사고는 교차로·졸음·스쿨존·음주·무면허·뺑소니로 다시 나눔)
- 장소·대상·지역
- 참조조문(법령명 + 조문 번호)
- 관련 인물(검사·변호인·재판장/판사 — 공적 직책이 드러난 이름만)

정규식 하나로 문장 전체를 삼키지 않도록, 추출 결과에는 항상 근거 문구(`evidence`)를 남긴다.
화면·보고서는 이 근거를 그대로 보여 주므로, 추출이 틀리면 어디서 틀렸는지 바로 보인다.
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path
from typing import Any, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import law_names  # noqa: E402

try:
    from evidence_span import evidence_span
except ImportError:  # 패키지로 실행될 때
    from scripts.evidence_span import evidence_span

# ------------------------------------------------------------------ 기본 정리
_TAG = re.compile(r"<[^>]+>")
_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
_WS = re.compile(r"[ \t\u00a0\u3000]+")


def strip_tags(value: str) -> str:
    if not value:
        return ""
    s = _BR.sub("\n", str(value))
    s = _TAG.sub(" ", s)
    s = html.unescape(s)
    s = _WS.sub(" ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def one_line(value: str, limit: int | None = None) -> str:
    s = strip_tags(value).replace("\n", " ")
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s[:limit] if limit else s


# ------------------------------------------------------------------ 주문·형량
_NUM_KO = {
    "영": 0, "일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9, "십": 10,
}

# "징역 1년 6월", "징역 10월", "징역 2년", "징역 무기", "금고 8월"
_TERM = re.compile(
    r"(?P<kind>징역|금고)\s*(?:(?P<life>무기)\s*(?:징역|금고)?|"
    r"(?:(?P<y>\d{1,2})\s*년)?\s*(?:(?P<m>\d{1,2})\s*(?:개월|월))?)"
)
_LIFE = re.compile(r"무기\s*(?:징역|금고)|(?:징역|금고)\s*무기")
_DEATH = re.compile(r"사형")
_LONG_SHORT = re.compile(r"(?:징역|금고)\s*(?P<ls>장기|단기)\s*(?:(?P<y>\d{1,2})\s*년)?\s*(?:(?P<m>\d{1,2})\s*(?:개월|월))?")
_FINE = re.compile(r"벌금\s*(?P<amount>[\d,]{1,15})\s*(?P<unit>억|만)?\s*원")
_SUSPEND = re.compile(r"집행유예\s*(?:(?P<y>\d{1,2})\s*년)?\s*(?:(?P<m>\d{1,2})\s*(?:개월|월))?")
_SUSPEND_DECL = re.compile(r"선고\s*유예|선고를\s*유예")
_SUSPEND_DECL_WIDE = re.compile(r"선고\s*유예|선고를\s*유예|형의\s*선고를\s*유예")
_ORDER_HEAD = re.compile(r"【\s*주\s*문\s*】")
_REASON_HEAD = re.compile(r"【\s*이\s*유\s*】|【\s*이유\s*】|【\s*범\s*죄\s*사\s*실\s*】")


def sections(text: str) -> dict[str, str]:
    """【주 문】·【이 유】 같은 대괄호 머리글 기준으로 구획을 나눈다."""
    out: dict[str, str] = {}
    marks = [(m.start(), m.group(0)) for m in re.finditer(r"【\s*([^】]{1,20})\s*】", text)]
    for idx, (pos, head) in enumerate(marks):
        end = marks[idx + 1][0] if idx + 1 < len(marks) else len(text)
        key = re.sub(r"\s+", "", head.strip("【】"))
        if key not in out:
            out[key] = text[pos + len(head): end].strip()
    return out


def order_text(text: str) -> str:
    sec = sections(text)
    for key in ("주문", "주 문"):
        if key in sec:
            return sec[key]
    m = _ORDER_HEAD.search(text)
    if m:
        rest = text[m.end():]
        e = _REASON_HEAD.search(rest)
        return (rest[: e.start()] if e else rest).strip()
    return ""


def _parse_terms(chunk: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for m in _TERM.finditer(chunk):
        if m.group("life"):
            rows.append({"kind": m.group("kind"), "life": True, "years": 99, "months": 0,
                         "raw": m.group(0).strip()})
            continue
        y = int(m.group("y") or 0)
        mo = int(m.group("m") or 0)
        if not y and not mo:
            continue                      # "징역"만 있는 문구는 형량이 아니다
        rows.append({"kind": m.group("kind"), "life": False, "years": y, "months": mo,
                     "raw": m.group(0).strip()})
    return rows


def parse_order(order: str) -> dict[str, Any]:
    """주문에서 형량·처분을 뽑는다. 여러 피고인이면 모두 남기고 최고 선고형을 따로 표시."""
    flat = one_line(order)
    terms = _parse_terms(flat)
    life = bool(_LIFE.search(flat))
    death = bool(re.search(r"사형에\s*처|사형을\s*선고", flat))
    if life and not any(t["life"] for t in terms):
        terms.append({"kind": "징역", "life": True, "years": 99, "months": 0,
                      "raw": _LIFE.search(flat).group(0)})
    for m in _LONG_SHORT.finditer(flat):        # 소년법 장기·단기
        y = int(m.group("y") or 0)
        mo = int(m.group("m") or 0)
        if y or mo:
            terms.append({"kind": "징역" + m.group("ls"), "life": False, "years": y, "months": mo,
                          "raw": m.group(0).strip()})
    fine_m = _FINE.search(flat)
    if fine_m:
        amount = int(fine_m.group("amount").replace(",", ""))
        amount *= {"억": 100_000_000, "만": 10_000}.get(fine_m.group("unit") or "", 1)
    else:
        amount = 0
    susp = _SUSPEND.search(flat)
    suspension = None
    if susp and (susp.group("y") or susp.group("m")):
        suspension = int(susp.group("y") or 0) * 12 + int(susp.group("m") or 0)
    elif "집행유예" in flat:
        suspension = 0
    elif re.search(r"집행을\s*유예", flat):
        m2 = re.search(r"(\d{1,2})\s*년간[^.]{0,30}집행을\s*유예", flat)
        suspension = int(m2.group(1)) * 12 if m2 else 0
    disposition = []
    for kw, label in (("파기", "파기"), ("환송", "환송"), ("기각", "기각"), ("무죄", "무죄"),
                      ("면소", "면소"), ("공소기각", "공소기각"), ("선고유예", "선고유예"),
                      ("이유무죄", "이유무죄"), ("각하", "각하"), ("취소", "취소")):
        if kw in flat:
            disposition.append(label)
    # 집행유예는 '그 형' 바로 뒤에 붙는다 — 가장 긴 형량 뒤 60자 안에 있을 때만 그 형의 유예로 본다
    top_pos, top_len = -1, -1
    for m in _TERM.finditer(flat):
        if not (m.group("life") or m.group("y") or m.group("m")):
            continue
        months = 99 * 12 if m.group("life") else int(m.group("y") or 0) * 12 + int(m.group("m") or 0)
        if months > top_len:
            top_len, top_pos = months, m.end()
    if life:
        lm = _LIFE.search(flat)
        top_len, top_pos = 99 * 12, (lm.end() if lm else top_pos)
    if top_pos >= 0:
        nxt = None
        for m in _TERM.finditer(flat, top_pos):
            if m.group("life") or m.group("y") or m.group("m"):
                nxt = m.start()
                break
        end = min(nxt if nxt else len(flat), top_pos + 100)
        tail = flat[top_pos:end]
        if "집행유예" not in tail and not re.search(r"집행을\s*유예", tail):
            suspension = None
    total_months = top_len if top_len > 0 else 0
    return {
        "terms": terms,
        "life": life,
        "death": death,
        "years": round(total_months / 12, 2) if total_months else 0,
        "months_total": total_months,
        "fine": amount,
        "fine_raw": fine_m.group(0) if fine_m else "",
        "suspension_months": suspension,
        "suspended": suspension is not None,
        "declared_suspended": bool(_SUSPEND_DECL.search(flat)),
        "disposition": disposition,
        "order": flat[:900],
    }


_GRADE_BOUNDS = (3, 5, 10, 15, 20)


def sentence_grade(years: float) -> str:
    """3년 이상 / 5년 이상 / 10년 이상 / 15년 이상 / 20년 이상 구간 이름."""
    if not years:
        return ""
    for b in reversed(_GRADE_BOUNDS):
        if years >= b:
            return f"{b}년 이상"
    return "3년 미만"


# ------------------------------------------------------------------ 심급
_INSTANCE_BY_SUFFIX = {
    "고합": 1, "고단": 1, "고정": 1, "고": 1, "모": 1, "초": 1, "초기": 1, "감고": 1, "재고합": 1,
    "재고단": 1, "재고": 1, "인": 1, "회": 1,
    "노": 2, "노정": 2, "감노": 2, "재노": 2, "전노": 2, "초적": 2,
    "도": 3, "감도": 3, "재도": 3, "전도": 3,
}
_CASE_NO = re.compile(
    r"(?<![\d가-힣])(?P<y>\d{4}|\d{2})\s*[-‐]?\s*(?P<kind>[가-힣]{1,3})\s*[-‐]?\s*(?P<n>\d{1,7})(?!\d)"
)


def _full_year(y: str) -> str:
    """'69' → 1969, '01' → 2001 (판례 사건번호는 두 자리 연도를 쓰기도 한다)."""
    if len(y) == 4:
        return y
    n = int(y)
    return str(1900 + n) if n >= 40 else str(2000 + n)


def parse_case_no(raw: str) -> dict[str, Any]:
    """'2024고합123', '수원지법-2024-노-123', '대법원-2018-두-34138' 를 공통 형태로."""
    s = (raw or "").strip()
    m = _CASE_NO.search(s.replace(" ", ""))
    if not m:
        return {"case_no": s, "year": "", "kind": "", "num": "", "instance": 0}
    year, kind, num = _full_year(m.group("y")), m.group("kind"), m.group("n")
    return {
        "case_no": f"{year}{kind}{num}",
        "year": year,
        "kind": kind,
        "num": num,
        "instance": _INSTANCE_BY_SUFFIX.get(kind, 0),
    }


# 부호만으로 심급이 정해지는 민사·행정·가사 사건(나·누·르=항소심). 법원명만 보면 지방법원 항소부를 1심으로 잘못 안다.
_CIVIL_INSTANCE = {"가합": 1, "가단": 1, "가소": 1, "구합": 1, "구단": 1, "드합": 1, "드단": 1, "나": 2, "누": 2, "르": 2}


def civil_instance(case_no: str) -> int:
    m = re.search(r"\d{2,4}\s*-?\s*([가-힣]+)", case_no or "")
    return _CIVIL_INSTANCE.get(re.sub(r"^재", "", m.group(1)), 0) if m else 0


def instance_of(case_no: str, court: str, judgment_type: str = "") -> int:
    """심급 판정 — 사건번호 접미가 1차 근거, 법원명이 2차."""
    got = parse_case_no(case_no)
    inst = got["instance"] or civil_instance(case_no)
    c = (court or "").replace(" ", "")
    if inst:
        return inst
    if "대법원" in c:
        return 3
    if "고등법원" in c or "고법" in c:
        return 2
    if "헌법재판소" in c:
        return 0
    if re.search(r"지방법원|지법|가정법원|행정법원|특허법원|회생법원|지원", c):
        return 1
    return 0


_INSTANCE_LABEL = {1: "1심", 2: "2심", 3: "3심"}


def instance_label(inst: int) -> str:
    return _INSTANCE_LABEL.get(inst, "")


_APPEAL = re.compile(
    r"【\s*원\s*심\s*판\s*결\s*】\s*(?P<body>[^\n【]{5,160})"
)


def parse_appeal(text: str) -> dict[str, str]:
    """【원심판결】 서울고법 2013. 5. 30. 선고 2012나3403 판결"""
    m = _APPEAL.search(text)
    if not m:
        return {}
    body = one_line(m.group("body"))
    cm = re.match(r"(?P<court>[가-힣()\s]{2,30}?)\s*(?P<date>\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.)?\s*선고\s*(?P<no>[0-9가-힣]{4,20})", body)
    out = {"raw": body}
    if cm:
        out["court"] = cm.group("court").strip()
        out["date"] = (cm.group("date") or "").replace(" ", "")
        out["case_no"] = parse_case_no(cm.group("no"))["case_no"]
    else:
        no = re.search(r"\d{2,4}[가-힣]{1,3}\d{1,7}", body)
        if no:
            out["case_no"] = parse_case_no(no.group(0))["case_no"]
    return out


_INSTANCE_WORD = re.compile(r"제?\s*1\s*심|제?\s*2\s*심|원심|항소심|상고심|대법원|파기환송심|환송 후")


def instance_sentences(text: str) -> list[dict[str, Any]]:
    """판결문 본문에서 '원심은 징역 12년을 선고하였다' 같은 다른 심급 형량 언급을 찾는다."""
    out: list[dict[str, Any]] = []
    flat = one_line(text)
    for m in _TERM.finditer(flat):
        if not (m.group("life") or m.group("y") or m.group("m")):
            continue
        window = flat[max(0, m.start() - 220): m.start()]
        hit = None
        for w in _INSTANCE_WORD.finditer(window):
            hit = w.group(0)
        if not hit:
            continue
        inst = 0
        if re.search(r"1\s*심", hit):
            inst = 1
        elif re.search(r"2\s*심|항소심|원심", hit):
            inst = 2
        elif re.search(r"상고심|대법원", hit):
            inst = 3
        if not inst:
            continue
        out.append({
            "instance": inst,
            "raw": m.group(0).strip(),
            "years": round(((int(m.group("y") or 0)) * 12 + int(m.group("m") or 0)) / 12, 2),
            "life": bool(m.group("life")),
            "evidence": window[-120:] + "[" + m.group(0).strip() + "]",
        })
    # 같은 심급·같은 형량이 반복되면 하나만
    uniq, seen = [], set()
    for row in out:
        key = (row["instance"], row["raw"], row["years"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(row)
    return uniq[:12]


# ------------------------------------------------------------------ 범죄 분류
CRIME_RULES: list[tuple[str, str, str]] = [
    # (대분류, 정규식, 설명)
    ("살인", r"살인|존속살해|영아살해|약취", ""),
    ("교통사고", r"교통사고|도로교통법|음주운전|위험운전|무면허|뺑소니|스쿨존|어린이보호구역|"
                 r"자동차운전|교통사고처리특례법", ""),
    ("과실치사상", r"업무상과실|과실치사|과실치상|중대재해|산업안전보건법|의료사고|의료법위반|교통사고처리", ""),
    ("성폭력", r"강간|강제추행|성폭력|성범죄|성추행|추행|아동[·ㆍ]?청소년의 성보호|청소년성보호|성매매|"
              r"카메라\s*등\s*이용|몰카|음란물|준강간|준강제추행|성적\s*침해|공중밀집장소에서의 추행", ""),
    ("상해·폭행", r"상해|폭행|폭력행위|중상해|존속폭행|아동학대|학대|가정폭력|협박|감금|유기", ""),
    ("절도·강도", r"절도|강도|야간주거침입|손괴|재물손괴|주거침입|점유이탈물횡령", ""),
    ("사기·횡령·배임", r"사기|횡령|배임|유사수신|다단계|보이스피싱|전기통신금융사기|편취|기망", ""),
    ("마약", r"마약|향정|대마|필로폰|메스암페타민|양귀비|코카인|엑스터시|야바|합성대마|임시마약", ""),
    ("뇌물·공직", r"뇌물|청탁금지|금품\s*(등\s*)?수수|직권남용|정치자금|공무집행방해|공직선거|"
                  r"선거법|국회의원|공직자|특별검사", ""),
    ("조세·경제", r"조세|관세|자본시장|증권|사문서|공문서|위조|변조|불법\s*사채|대부업|금융실명", ""),
    ("사이버·명예", r"정보통신망|개인정보|명예훼손|모욕|스토킹|데이트폭력|통신매체|불법촬영|"
                     r"전기통신|인터넷|해킹|랜섬", ""),
    ("공안·국가", r"국가보안법|간첩|반공법|내란|외환|이적|북한|보안관찰|남북교류", ""),
]

TRAFFIC_SUBCATS: list[tuple[str, str]] = [
    ("교차로", r"교차로|꼬리물기|좌회전|우회전|비보호|신호등|황색신호|적색신호"),
    ("졸음운전", r"졸음|피로운전|졸면서"),
    ("스쿨존", r"스쿨존|어린이보호구역|민식이법"),
    ("음주운전", r"음주운전|음주\s*측정|혈중알코올|만취\s*(운전|상태)|위험운전치사|음주운전치사"),
    ("무면허", r"무면허|면허\s*없이|무면허운전"),
    ("뺑소니", r"뺑소니|도주|사고\s*후\s*미조치"),
    ("신호·과속", r"신호위반|과속|속도위반|중앙선|횡단보도|보행자"),
    ("이륜차·자전거", r"오토바이|이륜차|자전거|킥보드|PM|전동킥보드"),
    ("화물차·버스", r"화물차|트럭|버스|덤프트럭|택시"),
]

_COURT_REGION = [
    # 지원(支院)이 있는 광역을 먼저 본다 — '대구지법 포항지원'을 대구로 세지 않기 위해서
    ("경기", r"수원|성남|의정부|고양|부천|안산|안양|평택|시흥|김포|여주|이천|포천|동두천|남양주|하남|오산|군포|의왕|과천|구리|용인|파주|양주|연천|가평|양평|화성|광명"),
    ("경북", r"대구지법\s*(?:안동|경주|김천|상주|영덕|의성|포항|영주|영천|문경|울진|봉화|청송|영양|예천|성주|칠곡|군위|고령|청도)|포항|안동|경주|김천|구미|영주|영천|상주|문경|경산|칠곡|성주|울진|울릉|경북"),
    ("경남", r"창원|마산|진주|김해|거제|통영|사천|밀양|함안|거창|양산|의령|창녕|고성|남해|하동|산청|함양|합천|진해|경남"),
    ("전북", r"전주|군산|익산|정읍|남원|김제|완주|무주|진안|장수|임실|순창|고창|부안|전북"),
    ("전남", r"광주지법\s*(?:목포|순천|여수|장흥|해남|광양|고흥|보성|화순|장성|곡성|구례|담양|영광|함평|나주|완도|진도|강진|영암|무안|신안)|목포|순천|여수|나주|광양|담양|곡성|구례|고흥|보성|화순|장흥|강진|해남|영암|무안|함평|영광|장성|완도|진도|신안|전남"),
    ("충남", r"대전지법\s*(?:서산|천안|홍성|공주|논산|보령|아산|예산|서천|청양|부여|태안)|천안|서산|아산|공주|논산|보령|당진|홍성|예산|태안|금산|부여|서천|청양|충남"),
    ("충북", r"청주|충주|제천|보은|옥천|영동|진천|괴산|음성|단양|충북"),
    ("강원", r"춘천|강릉|원주|속초|삼척|태백|영월|정선|철원|화천|양구|인제|홍천|횡성|평창|동해|강원"),
    ("제주", r"제주|서귀포"),
    ("서울", r"서울"), ("부산", r"부산"), ("대구", r"대구"), ("인천", r"인천"),
    ("광주", r"광주"), ("대전", r"대전"), ("울산", r"울산"), ("세종", r"세종"),
]


# 형사 사건부호(재심 '재'·형사보상 등 포함). 여기 없으면 민사·행정·가사·특허 등으로 보고 '혐의'·'피고인'을 쓰지 않는다.
CRIMINAL_CODES = {"도", "노", "고단", "고합", "고정", "고약", "감도", "감노", "감고", "전도", "전노", "전고", "보도", "보노",
                  "모", "로", "오", "초기", "초재", "노합", "노형공", "형상", "형공", "형항", "치도", "치노", "치고", "도형상"}


def is_criminal(case_no: str) -> bool:
    """사건번호의 부호로 형사 사건인지 가린다. '2024다315527'(민사)은 False, '2020재노12'(재심)는 True."""
    m = re.search(r"\d{2,4}\s*-?\s*([가-힣]+)\s*-?\s*\d", case_no or "")
    if not m:
        return False
    code = m.group(1)
    return code in CRIMINAL_CODES or re.sub(r"^(?:준재|재)", "", code) in CRIMINAL_CODES


KNOWN_LAWS = [
    "형법", "형사소송법", "민법", "민사소송법", "민사집행법", "상법", "가사소송법", "행정소송법", "헌법", "대한민국헌법",
    "특정범죄 가중처벌 등에 관한 법률", "특정경제범죄 가중처벌 등에 관한 법률", "폭력행위 등 처벌에 관한 법률",
    "성폭력범죄의 처벌 등에 관한 특례법", "아동·청소년의 성보호에 관한 법률", "청소년성보호법",
    "아동학대범죄의 처벌 등에 관한 특례법", "가정폭력범죄의 처벌 등에 관한 특례법", "스토킹범죄의 처벌 등에 관한 법률",
    "마약류 관리에 관한 법률", "마약류관리에관한법률", "아동복지법", "청소년 보호법", "성매매알선 등 행위의 처벌에 관한 법률",
    "도로교통법", "교통사고처리 특례법", "자동차손해배상 보장법", "도로법", "자동차관리법",
    "부정청탁 및 금품등 수수의 금지에 관한 법률", "공직선거법", "정치자금법", "국가공무원법", "지방공무원법", "공직자윤리법",
    "자본시장과 금융투자업에 관한 법률", "조세범 처벌법", "조세범처벌법", "관세법", "부가가치세법", "소득세법", "법인세법",
    "상속세 및 증여세법", "종합부동산세법", "지방세법", "국세기본법", "특정범죄가중처벌등에관한법률",
    "근로기준법", "근로자퇴직급여 보장법", "산업안전보건법", "중대재해 처벌 등에 관한 법률", "노동조합 및 노동관계조정법",
    "개인정보 보호법", "정보통신망 이용촉진 및 정보보호 등에 관한 법률", "저작권법",
    "부정경쟁방지 및 영업비밀보호에 관한 법률", "보험업법", "보험사기방지 특별법", "의료법", "약사법", "식품위생법",
    "주택임대차보호법", "상가건물 임대차보호법", "부동산등기법", "공인중개사법", "공동주택관리법",
    "국가보안법", "군형법", "범죄수익은닉의 규제 및 처벌 등에 관한 법률",
    "전기통신금융사기 피해 방지 및 피해자산 환급에 관한 특별법", "전기통신사업법", "전기통신기본법",
    "주민등록법", "출입국관리법", "국적법", "병역법", "환경범죄 처벌법", "폐기물관리법", "수질 및 수생태계 보전에 관한 법률",
]
LAW_ALIAS = dict(law_names.ABBR)   # 단일 원본: scripts/reference/law_alias.json
_LAW_NORM = {re.sub(r"\s+", "", n): n for n in KNOWN_LAWS}
_LAW_NORM.update({k: v for k, v in LAW_ALIAS.items() if v})
_LAW_NORM_KEYS = sorted(_LAW_NORM, key=len, reverse=True)


def canon_law(raw: str) -> str:
    """'하는 위계 기타 … 조세범처벌법' 처럼 앞 문장을 삼킨 이름을 아는 법령명으로 줄인다."""
    n = re.sub(r"\s+", "", raw or "")
    for key in _LAW_NORM_KEYS:
        if n.endswith(key):
            return _LAW_NORM[key]
    if 2 <= len(n) <= 12 and n.endswith(("법", "법률")) and n not in ("특례법", "법률", "특별법", "시행령", "시행규칙"):
        return raw.strip()
    return ""


_KNOWN_PATTERN = "|".join(
    re.escape(n).replace(r"\ ", r"\s*") for n in sorted(KNOWN_LAWS, key=len, reverse=True))
_LAW_CITE_KNOWN = re.compile(
    r"(?P<law>" + _KNOWN_PATTERN + r")\s*제\s*(?P<art>\d{1,4})\s*조(?:\s*의\s*(?P<sub>\d{1,3}))?")
_LAW_CITE_GENERIC = re.compile(
    r"(?P<law>[가-힣·ㆍ]{1,40}?(?:법|법률))\s*제\s*(?P<art>\d{1,4})\s*조(?:\s*의\s*(?P<sub>\d{1,3}))?")


def cites_from_text(body: str, limit: int = 24) -> list[dict[str, Any]]:
    """판결문 본문에 직접 적힌 '형법 제298조' 같은 인용을 센다(참조조문 메타가 없을 때).

    아는 법령명(공백 변형 허용)을 먼저 찾고, 그 자리를 비운 뒤 일반 패턴으로 나머지를 줍는다.
    그래야 '성폭력범죄의 처벌 등에 관한 특례법'을 '특례법'으로 잘라 세지 않는다.
    """
    text = body or ""
    spans: list[tuple[int, int]] = []
    counts: dict[tuple[str, int, int], int] = {}
    for m in _LAW_CITE_KNOWN.finditer(text):
        law = re.sub(r"\s+", " ", m.group("law")).strip()
        law = _LAW_NORM.get(re.sub(r"\s+", "", law), law)
        key = (law, int(m.group("art")), int(m.group("sub") or 0))
        counts[key] = counts.get(key, 0) + 1
        spans.append(m.span())
    masked = list(text)
    for a, b in spans:
        for i in range(a, b):
            masked[i] = " "
    for m in _LAW_CITE_GENERIC.finditer("".join(masked)):
        law = canon_law(m.group("law"))
        if not law:
            continue
        key = (law, int(m.group("art")), int(m.group("sub") or 0))
        counts[key] = counts.get(key, 0) + 1
    rows = sorted(counts.items(), key=lambda kv: -kv[1])[:limit]
    return [{"law": k[0], "article": k[1], "sub": k[2]} for k, _ in rows]


def _hits(text: str, rules: Iterable[tuple[str, str, str]]) -> dict[str, int]:
    out = {}
    for name, pat, _ in rules:
        n = len(re.findall(pat, text))
        if n:
            out[name] = n
    return out


def classify_crime(title: str, body: str, refs: str = "") -> dict[str, Any]:
    """사건명(6) > 참조조문(3) > 본문(1, 최대 2점).

    본문은 거의 모든 형사 판결문에 '살인'·'사기' 같은 단어가 스쳐 지나가므로 낮게 묶는다.
    그래야 '위증' 사건이 본문에 나온 살인 때문에 살인 사건이 되지 않는다.
    """
    scores: dict[str, int] = {}
    for label, pat, _ in CRIME_RULES:
        s = 6 * min(len(re.findall(pat, title or "")), 2)
        s += 3 * min(len(re.findall(pat, refs or "")), 2)
        s += 1 * min(len(re.findall(pat, (body or "")[:6000])), 2)
        if s:
            scores[label] = s
    if not scores:
        return {"primary": "", "cats": [], "traffic": [], "scores": {}}
    ordered = sorted(scores.items(), key=lambda kv: -kv[1])
    cats = [k for k, v in ordered if v >= 2][:3] or [ordered[0][0]]
    traffic = []
    if "교통사고" in cats:
        blob = f"{title} {body[:6000]}"
        traffic = [name for name, pat in TRAFFIC_SUBCATS if re.search(pat, blob)]
    return {"primary": ordered[0][0], "cats": cats, "traffic": traffic, "scores": scores}


# ------------------------------------------------------------------ 장소·대상·지역
PLACE_RULES: list[tuple[str, str]] = [
    # '…에서'처럼 사건이 벌어진 자리를 가리키는 꼴만 센다(단어만 나오면 회사·학교·도로가 다 걸린다).
    # 장소어와 조사 사이에 '주차장' 같은 말이 끼는 경우가 많아 여덟 자까지는 띄어 둔다.
    ("숙박·모텔", r"(?:모텔|여관|호텔|숙박업소|펜션|사우나|찜질방|목욕탕|숙소|게스트하우스)[^.]{0,8}?(?:에서|안에서|내에서)"),
    ("술집·유흥", r"(?:술집|주점|포차|호프집|유흥주점|단란주점|노래방|클럽|이자카야|선술집)[^.]{0,6}?(?:에서|안에서|내에서|앞에서)"),
    ("병원·의료", r"(?:병원|의원|응급실|요양병원|보건소|약국|의료기관|수술실)[^.]{0,6}?(?:에서|안에서|내에서)"),
    ("도로·교차로", r"(?:도로|교차로|고속도로|횡단보도|차도)(?:에서|상에서|안에서)"),
    ("학교·스쿨존", r"(?:어린이보호구역|스쿨존|초등학교|중학교|고등학교|유치원|어린이집|교실|학교)[^.]{0,6}?(?:에서|안에서|내에서|앞에서)"),
    ("주거지·가정", r"(?:자택|주거지|아파트|빌라|원룸|오피스텔|주택|가정집|고시원)[^.]{0,8}?(?:에서|안에서|내에서|에 있는)"),
    ("직장·사무실", r"(?:사무실|공장|작업장|매장|편의점|식당|음식점|카페|창고)[^.]{0,6}?(?:에서|안에서|내에서)"),
    ("대중교통·역", r"(?:지하철|버스|공항|터미널|승강장|택시)[^.]{0,4}?(?:에서|안에서|내에서)"),
    ("공원·야외", r"(?:공원|해변|골목|길거리|노상|광장|주차장|놀이터)(?:에서|안에서|앞에서)"),
]
_TARGET_RULES: list[tuple[str, str]] = [
    ("아동·청소년", r"아동|어린이|미성년|초등학생|중학생|고등학생|유아|소아|피해아동|만\s*\d{1,2}\s*세(?!\s*(?:이상|성인))|13세\s*미만|16세\s*미만"),
    ("노인", r"노인|고령|어르신|치매|경로당|만\s*(?:6[5-9]|[7-9]\d)\s*세"),
    ("여성", r"피해자\s*(?:여|여성)|여성\s*피해자|피해\s*여성|여자\s*피해자|(?:여,\s*\d{1,2}\s*세)|여성이|여성을"),
    ("남성", r"피해자\s*(?:남|남성)|남성\s*피해자|(?:남,\s*\d{1,2}\s*세)"),
]


def places_of(text: str, limit: int = 4) -> list[dict[str, str]]:
    out = []
    for name, pat in PLACE_RULES:
        m = re.search(pat, text or "")
        if m:
            out.append({"name": name, "evidence": one_line(text[max(0, m.start() - 30): m.end() + 30], 90)})
    return out[:limit]


def targets_of(text: str) -> list[dict[str, str]]:
    out = []
    for name, pat in _TARGET_RULES:
        m = re.search(pat, text or "")
        if m:
            out.append({"name": name, "evidence": one_line(text[max(0, m.start() - 25): m.end() + 25], 80)})
    return out[:3]


def region_of(court: str, text: str = "") -> str:
    """법원명 → 지역. 대법원처럼 법원만으로 알 수 없으면 본문 앞부분의 지명 단서."""
    c = (court or "").replace(" ", "")
    if "대법원" not in c:
        for region, pat in _COURT_REGION:
            if re.search(pat, c):
                return region
    head = (text or "")[:1200]
    for region, pat in _COURT_REGION:
        if re.search(pat, head):
            return region
    return "미상" if "대법원" in c else ("기타" if c else "미상")


# ------------------------------------------------------------------ 참조조문·인물
_LAW_TAIL = re.compile(r"(법|법률|특례법|규칙|령|조약|헌법)$")


def parse_statutes(refs: str) -> list[dict[str, Any]]:
    """'형법 제298조, 제307조 / [2] 성폭력범죄의 처벌 등에 관한 특례법 제10조' → [{law, articles}]"""
    flat = one_line(refs)
    if not flat:
        return []
    flat = re.sub(r"\(\s*\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.[^)]*\)", "", flat)   # 연혁 괄호 제거
    chunks = re.split(r"\s*/\s*|\s*\[[^\]]{1,3}\]\s*", flat)
    out: list[dict[str, Any]] = []
    cur_law = ""
    for ch in chunks:
        ch = ch.strip(" ,;")
        if not ch:
            continue
        m = re.match(r"(?P<law>[가-힣ㆍ·\s]{2,40}?(?:법|법률|특례법|헌법|규칙|령|조약))\s*(?P<rest>.*)$", ch)
        if m:
            cur_law = m.group("law").strip()
            rest = m.group("rest")
        else:
            rest = ch
        if not cur_law:
            continue
        arts = re.findall(r"제\s*(\d{1,4})\s*조(?:의\s*(\d{1,3}))?", rest)
        if not arts and not re.search(r"제\s*\d+\s*조", ch):
            continue
        for a, sub in arts:
            out.append({"law": cur_law, "article": int(a), "sub": int(sub) if sub else 0})
    # 중복 제거
    seen, uniq = set(), []
    for s in out:
        k = (s["law"], s["article"], s["sub"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(s)
    return uniq[:40]


_PERSON_HEAD = re.compile(r"【\s*(피\s*고\s*인|피고인들|검\s*사|변\s*호\s*인|변호인들|원심공동피고인)\s*】\s*([^\n【]{2,200})")
_JUDGE_LINE = re.compile(r"(?:판사|대법관|재판장|법원장)\s*([가-힣]{2,4}(?:\s*\([^)]{1,6}\))?(?:[\s,·][가-힣]{2,4}(?:\s*\([^)]{1,6}\))?)*)\s*$")


def _names(blob: str) -> list[str]:
    blob = re.sub(r"\([^)]*\)", " ", blob or "")
    blob = re.sub(r"외\s*\d+\s*인|법무법인\S*|법률사무소\S*|공공변호인|국선변호인|변호사|특별검사보|특별검사|파견검사|검사|(?:,|·)", " ", blob)
    out = []
    for tok in re.findall(r"[가-힣]{2,4}", blob):
        if tok in ("피고인", "피고인들", "공소외", "대한민국", "법무법인", "담당변호사", "변호인", "검사"):
            continue
        out.append(tok)
    return out[:8]


def persons_of(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"prosecutors": [], "counsel": [], "judges": []}
    for m in _PERSON_HEAD.finditer(text or ""):
        role = re.sub(r"\s+", "", m.group(1))
        names = _names(m.group(2))
        if role in ("검사",):
            out["prosecutors"] = names
        elif role in ("변호인", "변호인들"):
            out["counsel"] = names
    tail = one_line(text[-400:])
    jm = _JUDGE_LINE.search(tail)
    if jm:
        out["judges"] = _names(jm.group(1))
    if not out["judges"]:
        jm2 = re.search(r"((?:판사|대법관)\s*[가-힣]{2,4}(?:\s*\([^)]{1,6}\))?(?:[\s,·][가-힣]{2,4}(?:\s*\([^)]{1,6}\))?)*)", tail)
        if jm2:
            out["judges"] = _names(jm2.group(1).replace("판사", " ").replace("대법관", " "))
    return out


# ------------------------------------------------------------------ 전체
_BODY_TERM = re.compile(r"(?:징역|금고)\s*(?:(\d{1,2})\s*년)?\s*(?:(\d{1,2})\s*(?:개월|월))?")


def body_sentence(body: str) -> dict[str, Any]:
    """주문에 형량이 없을 때(대법원 상고심 등) 본문에서 '징역 N년을 선고' 언급을 찾는다."""
    best = {"years": 0, "raw": ""}
    for m in _BODY_TERM.finditer(body or ""):
        if not (m.group(1) or m.group(2)):
            continue
        ctx = body[max(0, m.start() - 60): m.end() + 60]
        if not re.search(r"선고|처한다|처할|양형|형을|구형", ctx):
            continue
        y = int(m.group(1) or 0) + int(m.group(2) or 0) / 12
        if y > best["years"]:
            best = {"years": round(y, 2), "raw": m.group(0).strip()}
    return best


def analyse(text: str, case_no: str, court: str, title: str, decided: str,
            refs: str = "", ctype: str = "", jtype: str = "") -> dict[str, Any]:
    """한 판례 원문 → 화면·분석에 쓰는 구조화 레코드."""
    body = strip_tags(text)
    order = order_text(body)
    sent = parse_order(order)
    sent_src = "주문"
    if not sent["years"] and not sent["suspended"] and not sent["declared_suspended"]:
        fallback = body_sentence(body)
        if fallback["years"]:
            sent["years"] = fallback["years"]
            sent["terms"] = [{"kind": "징역", "life": False, "years": int(fallback["years"]),
                             "months": 0, "raw": fallback["raw"]}]
            sent_src = "본문언급"
    inst = instance_of(case_no, court, jtype)
    appeal = parse_appeal(body)
    others = instance_sentences(body)
    crime = classify_crime(title or "", body, refs)
    persons = persons_of(body)
    statutes = parse_statutes(refs)
    if len(statutes) < 3:
        seen = {(s["law"], s["article"]) for s in statutes}
        for s in cites_from_text(body):
            if (s["law"], s["article"]) in seen:
                continue
            seen.add((s["law"], s["article"]))
            statutes.append(s)
            if len(statutes) >= 24:
                break
    region = region_of(court, body)
    place_src = body[:6000]
    return {
        "case_no": parse_case_no(case_no)["case_no"] or case_no,
        "case_year": parse_case_no(case_no)["year"],
        "title": one_line(title, 140),
        "court": court,
        "decided": decided,
        "ctype": ctype,
        "jtype": jtype,
        "instance": inst,
        "appeal": appeal,
        "sentence": {
            "years": sent["years"], "life": sent["life"], "death": sent["death"],
            "suspended": sent["suspended"], "suspension_months": sent["suspension_months"],
            "fine": sent["fine"], "disposition": sent["disposition"],
            "terms": [t["raw"] for t in sent["terms"]][:6], "order": sent["order"][:420],
            "source": sent_src,
        },
        "grade": sentence_grade(sent["years"]),
        "instance_sentences": [{"instance": o["instance"], "years": o["years"], "life": o["life"],
                                "raw": o["raw"]} for o in others[:6]],
        "crime": crime,
        "places": [p["name"] for p in places_of(place_src)],
        "targets": [t["name"] for t in targets_of(place_src)],
        "region": region,
        "statutes": statutes[:24],
        "refs": one_line(refs, 600),
        "persons": {k: v[:5] for k, v in persons.items()},
        "text_len": len(body),
        "has_order": bool(order),
        "order_excerpt": sent["order"][:420],
        "facts_excerpt": one_line(sections(body).get("이유", "") or "", 200),
        "order_span": evidence_span(body, sent["order"][:420]),
        "facts_span": evidence_span(body, (sections(body).get("이유", "") or "")[:200]),
    }


if __name__ == "__main__":   # 손으로 한 건 확인할 때
    import json
    import sys
    print(json.dumps(analyse(open(sys.argv[1], encoding="utf-8").read(), sys.argv[2] if len(sys.argv) > 2 else "",
                             "", "", ""), ensure_ascii=False, indent=2)[:4000])
