#!/usr/bin/env python3
"""scripts/case_headline.py — 사건 헤드라인·한 줄 요약 생성 (RULE #78).

판결문 원문의 사건명은 죄명 나열이라 사람이 누를 이유가 없다. 이 모듈은 판결문
**범죄사실/이유**에서 사실만 뽑아 "무슨 일이 있었는지"가 남는 한 줄을 만든다.

원칙
- 판결문에 적힌 사실만 쓴다. 나이·직업·관계는 본문에 있을 때만 쓰고 없으면 '피고인'.
- 판결문에 없는 추정·수식어·감정 표현은 넣지 않는다.
- 피해자가 특정될 수 있는 조합(아동 사건의 지역+나이 등)은 일반화한다.
- 뉴스 보도가 연결된 사건은 보도 헤드라인을 그대로 쓴다(호출부에서 처리).

만드는 방식
1. 사실 구획을 고른다: 【범죄사실】 → 【이유】 안의 '범죄사실' 머리글 → 【이유】.
2. 사실에서 슬롯을 뽑는다: 행위(죄명·범죄 대분류로 고른 동사), 피해 대상, 장소, 금액, 약물.
3. 슬롯으로 한 줄을 짓는다: "모텔에서 20대 여성 성폭행한 피고인, 2심 징역 5년".
   슬롯이 모자라면 사실 문장을 다듬어 관형형으로 줄인다(추정 없이 원문 표현 그대로).
4. 형량은 주문에서 뽑은 값만 쓴다(없으면 파기·기각 같은 주문 처분).
"""
from __future__ import annotations

import re

from case_extract import is_criminal, sections, strip_tags

_INST = {1: "1심", 2: "2심", 3: "3심"}

_DATE = re.compile(r"\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.?(?:\s*\d{1,2}:\d{2})?\s*(?:경|무렵)?")
_DATE2 = re.compile(r"\d{2}\.\s*\d{1,2}\.\s*\d{1,2}\.?(?:\s*\d{1,2}:\d{2})?\s*(?:경|무렵)?")
_ANON = re.compile(r"공소외\s*\d*|공소외인")
_MASK = re.compile(r"[‘'\"(\[]?\s*[○△◇□ㅇ]{2,}\s*[’'\")\]]?")
_SPACE = re.compile(r"\s+")


# ------------------------------------------------------------------ 표기 도우미
def fmt_years(years: float) -> str:
    if not years:
        return ""
    if years >= 99:
        return "무기"
    n = int(years)
    m = round((years - n) * 12)
    if n and m:
        return f"{n}년 {m}개월"
    return f"{n}년" if n else f"{m}개월"


def fmt_money(amount: int) -> str:
    """뉴스에서 쓰는 어림 표기 — 1억 이상은 '약 38억 원', 그 아래는 '3,200만 원'."""
    if not amount:
        return ""
    amount = int(amount)
    if amount >= 100_000_000:
        eok = amount / 100_000_000
        if eok >= 100:
            return f"약 {round(eok / 10) * 10}억 원"
        txt = f"{eok:.1f}".rstrip("0").rstrip(".")
        return f"약 {txt}억 원"
    if amount >= 10_000_000:
        man = round(amount / 10_000_000) * 1_000
        return f"약 {man:,}만 원"
    if amount >= 100_000:
        man = round(amount / 100_000) * 10
        return f"약 {man:,}만 원"
    if amount >= 10_000:
        return f"{round(amount / 10_000):,}만 원"
    return f"{amount:,}원"


def josa(word: str, with_batchim: str, without: str) -> str:
    """받침 여부로 조사를 고른다(을/를, 이/가, 은/는)."""
    if not word:
        return without
    last = word[-1]
    code = ord(last)
    if 0xAC00 <= code <= 0xD7A3:
        return with_batchim if (code - 0xAC00) % 28 else without
    return without


def _clean(text: str) -> str:
    s = strip_tags(text or "")
    s = s.replace("\n", " ")
    s = re.sub(r"(?<=\d),\s+(?=\d)", ",", s)      # '629, 900, 000원' → '629,900,000원'
    s = _ANON.sub(" ", s)
    s = _MASK.sub(" ", s)
    s = s.replace("‘", "").replace("’", "")
    s = re.sub(r"\(\s*\)", " ", s)
    s = _SPACE.sub(" ", s)
    return s.strip(" ,·.")


_GOOD_END = (
    "하였다", "했다", "되었다", "받았다", "주었다", "마셨다", "먹었다", "갔다", "왔다", "이르렀다",
    "들어갔다", "나갔다", "입었다", "저질렀다", "죽었다", "죽였다", "썼다", "날렸다", "태웠다",
    "던졌다", "훔쳤다", "보냈다", "말했다", "가하였다", "행사하였다", "취득하였다", "편취하였다",
    "횡령하였다", "배임하였다", "강간하였다", "추행하였다", "살해하였다", "폭행하였다",
    "투약하였다", "매수하였다", "매도하였다", "소지하였다", "운반하였다", "제조하였다",
    "판매하였다", "유포하였다", "촬영하였다", "녹음하였다", "수수하였다", "공여하였다",
    "제공하였다", "교부하였다", "가로챘다", "부쉈다", "태웠다", "협박하였다", "감금하였다",
    "유인하였다", "약취하였다", "방화하였다", "도주하였다",
)


_SUBJ_HEAD = re.compile(r"^(?:\[\d{4}[가-힣]{1,3}\d+\]|[\[【(]?\s*(?:범죄사실|공소사실)\s*[\]】)]?|"
                        r"제?\s*\d{1,2}[).]|[①-⑳]|[가-하]\.|[\s,·])*(?:피고인|피해자|피해\s*아동|망인|그는|피고인들)")


_BAD_HEAD = re.compile(r"^(?:이를|이에|이후|그 후|그러나|결국|다만|또한|한편|같은 날|그 무렵|당시|위 |등 |"
                       r"제공받|받아|안면부|이와|이로|따라|그럼에도|비록|만약)")


def _starts_with_subject(sent: str) -> bool:
    t = (sent or "").strip()
    if _BAD_HEAD.match(t):
        return False
    if _SUBJ_HEAD.match(t):
        return True
    # 날짜·장소로 시작해도 피고인/피해자를 주어로 하는 서술 문장이면 쓴다
    return bool(re.match(r"^(?:\d{4}\.|\d{2}\.)", t)) and bool(re.search(r"피고인|피해자", t))


def _usable_fact_sentence(sent: str) -> bool:
    t = sent.strip().rstrip(".")
    if not t.endswith(_GOOD_END):
        return False
    if _LEGAL_NOISE.search(t) or _RECORD.search(t):
        return False
    if re.search(r"[」\"“”]|\([^)]*\d", t):
        return False
    return True


def _sentences(text: str) -> list[str]:
    flat = _clean(text)
    parts = re.split(r"(?<=다\.)\s+|(?<=요\.)\s+|(?<=음\.)\s+", flat)
    return [p.strip() for p in parts if len(p.strip()) >= 12]


# ------------------------------------------------------------------ 사실 구획
def facts_block(text: str) -> tuple[str, str]:
    """(사실 본문, 출처 이름). 범죄사실 → 이유 안의 범죄사실 표기 → 이유 순."""
    body = strip_tags(text or "")
    sec = sections(body)
    for key in ("범죄사실", "범죄사실및증거의요지", "공소사실", "공소사실의요지"):
        got = sec.get(key) or ""
        if len(got) >= 60:
            return got, "범죄사실"
    reason = sec.get("이유") or ""
    if reason:
        m = re.search(r"(?:^|\n)\s*(?:【\s*)?(?:범\s*죄\s*사\s*실|공\s*소\s*사\s*실)(?:\s*】)?", reason)
        if m and len(reason) - m.end() > 80:
            return reason[m.end():], "이유·범죄사실"
        return reason, "이유"
    if sec.get("주문"):
        return body, "주문"
    return body, "본문"


# ------------------------------------------------------------------ 슬롯: 행위
_ACT = {
    "살인": [(r"살해|죽게|살인", "살해")],
    # 법령명('성폭력범죄의 처벌…')이 아니라 서술어로 판별한다
    "성폭력": [(r"강간하였|강간했다|강간한|성폭행하였|성폭행했다|성폭행한", "성폭행"),
             (r"강제추행하였|성추행하였|추행하였|추행했다", "성추행"),
             (r"촬영하였|불법촬영|몰카", "불법 촬영"), (r"성매매알선|성매수|성매매하였", "성매매")],
    "상해·폭행": [(r"학대|가혹행위", "학대"), (r"폭행|때리|구타", "폭행"),
              (r"상해|다치게", "상해"), (r"협박", "협박"), (r"감금", "감금")],
    "절도·강도": [(r"강도|강취|강탈", "강도"), (r"절취|훔|점유이탈", "절도")],
    "사기·횡령·배임": [(r"횡령", "횡령"), (r"배임", "배임"),
                  (r"편취|사기|가로채|기망", "사기")],
    "마약": [(r"투약|투여|흡연|주사", "투약"), (r"매수", "매수"), (r"매도|판매|양도", "판매"),
           (r"소지|보관", "소지"), (r"운반|밀수|밀반입", "운반")],
    "교통사고": [(r"음주운전|혈중알코올|만취", "음주운전"), (r"무면허", "무면허 운전"),
             (r"역과|치어|들이받|충격|추돌", "교통사고")],
    "뇌물·공직": [(r"뇌물|금품.*수수|수수", "뇌물 수수"), (r"공여|제공", "뇌물 공여"),
              (r"직권남용", "직권남용"), (r"공무집행방해", "공무집행방해")],
    "조세·경제": [(r"포탈|탈세|조세", "탈세"), (r"위조|변조", "서류 위조"),
              (r"주가조작|자본시장|미공개", "주가조작"), (r"관세", "관세 포탈")],
    "사이버·명예": [(r"명예훼손", "명예훼손"), (r"모욕", "모욕"), (r"해킹|랜섬", "해킹"),
               (r"스토킹", "스토킹"), (r"정보통신망|개인정보", "개인정보 유출")],
    "공안·국가": [(r"간첩|국가보안", "간첩"), (r"내란|반란", "내란"), (r"북한|탈북", "북한 관련")],
    "과실치사상": [(r"업무상과실|과실치사|과실치상", "업무상 과실"), (r"중대재해|산업재해|안전", "산업재해")],
    "기타": [],
}
# 사건명(죄명)에서 행위를 먼저 확인한다 — 사실 문장에 동사가 없어도 죄명은 정확하다
_TITLE_ACT = [
    (r"살인|존속살해|영아살해", "살해"), (r"강간등살인", "성폭행 후 살해"),
    (r"강간|성폭행", "성폭행"), (r"강제추행|추행", "성추행"), (r"카메라등이용|불법촬영", "불법 촬영"),
    (r"성매매", "성매매"),
    (r"아동학대|학대", "학대"), (r"폭행|폭력행위", "폭행"), (r"상해", "상해"), (r"협박", "협박"),
    (r"감금|약취|유인", "감금·약취"),
    (r"강도", "강도"), (r"절도|점유이탈", "절도"),
    (r"횡령", "횡령"), (r"배임", "배임"), (r"사기|편취|유사수신|다단계", "사기"),
    (r"마약|향정|대마|필로폰", "마약"),
    (r"도로교통|교통사고", "교통사고"), (r"음주운전|위험운전", "음주운전"),
    (r"뇌물|청탁금지|금품", "뇌물"), (r"공직선거|정치자금", "선거법 위반"),
    (r"조세|관세", "탈세"), (r"자본시장|증권거래|주가조작|미공개중요정보", "주가조작"), (r"위조|변조", "서류 위조"),
    (r"명예훼손|모욕", "명예훼손"), (r"정보통신망|개인정보", "개인정보 침해"),
    (r"국가보안|간첩|내란", "국가보안"),
    (r"업무상과실|중대재해|산업안전", "업무상 과실"),
    (r"영업비밀|부정경쟁", "영업비밀 빼돌린"), (r"산업기술", "산업기술 빼돌린"),
    (r"외국환", "외환거래법 위반"), (r"농협|협동조합", "조합 자금"), (r"건강기능식품|식품위생", "식품위생법 위반"),
    (r"의료법|약사법", "의료법 위반"), (r"근로기준|퇴직금|임금", "임금 체불"), (r"산업재해보상", "보험사기"),
    (r"보험사기", "보험사기"), (r"도로교통|도주", "교통사고"), (r"성폭행", "성폭행"),
    (r"전자금융|금융실명", "금융거래법 위반"), (r"국민체육|국민체육진흥", "국민체육진흥법 위반"),
    (r"방화", "방화"), (r"재물손괴|손괴", "재물손괴"), (r"수뢰|증뢰", "뇌물"),
    (r"반공법|국가보안법", "반국가 행위"),
    (r"부정수표|수표", "부정수표 발행"), (r"사문서", "사문서 위조"), (r"공문서", "공문서 위조"),
    (r"공갈|갈취", "공갈"), (r"횡령|배임", "횡령"),
    (r"도박|복표", "도박"), (r"음화|음란물", "음란물 유포"), (r"도주|무면허", "무면허 운전"),
]


_ACT_LIST = [(pat, word) for pats in _ACT.values() for pat, word in pats] + list(_TITLE_ACT)


def pick_act(facts: str, crime: str, title: str) -> str:
    """죄명이 가장 정확한 근거다. 여러 죄가 나열되면 죄명에 먼저 적힌 죄를 쓴다."""
    title = title or ""
    cands = []
    for pat, word in _TITLE_ACT:
        m = re.search(pat, title)
        if m:
            cands.append((m.start(), -(m.end() - m.start()), word))
    if cands:
        return sorted(cands)[0][2]
    for pat, word in _ACT.get(crime, []):
        if re.search(pat, facts or ""):
            return word
    return ""


# ------------------------------------------------------------------ 슬롯: 대상·장소·금액
_PLACE_NOUN = (
    "모텔|여관|호텔|펜션|사우나|찜질방|목욕탕|숙소|주점|술집|포차|노래방|클럽|유흥주점|"
    "편의점|마트|식당|음식점|카페|매장|사무실|공장|창고|학원|병원|약국|요양원|"
    "아파트|빌라|원룸|오피스텔|주택|자택|주거지|고시원|텐트|승용차|화물차|버스|택시|"
    "지하철|터미널|공항|공원|골목|길거리|주차장|놀이터|피씨방|PC방|휴게소|"
    "은행|부동산|유치원|어린이집|초등학교|중학교|고등학교|교실|교무실"
)
_PLACE = re.compile(r"(?P<place>" + _PLACE_NOUN + r")(?=[^가-힣]|에서|에|로|로써|안|내)")

_VICTIM_ROLE = [
    ("아내", r"아내|그의 처|피해자 처"), ("남편", r"남편"),
    ("동거녀", r"동거녀|동거하던|함께 살던"), ("연인", r"여자친구|남자친구|연인|교제"),
    ("직원", r"직원|종업원|아르바이트|알바생"), ("손님", r"손님|고객"),
    ("이웃", r"이웃|옆집"), ("제자", r"제자|수강생"),
    # '아동·청소년의 성보호에 관한 법률' 같은 법령명이 대상으로 둔갑하지 않도록 좁게 본다
    ("아동", r"피해\s*아동|아동을|어린이를|초등학생을|유치원생을"),
    ("노인", r"노인을|어르신을|고령의"),
]


def victim_label(facts: str) -> str:
    facts = facts or ""
    m = re.search(r"피해자[^.]{0,20}?\(\s*(?:여|남)\s*,\s*(\d{1,2})\s*세", facts)
    if not m:
        m = re.search(r"피해자(?:인)?\s*(?:여|남)\s*,\s*(\d{1,2})\s*세", facts)
    m2 = re.search(r"피해자[^.]{0,20}?\(\s*(\d{1,2})\s*세", facts)
    if not m and m2:
        age = int(m2.group(1))
        return f"{age}세 아동" if age < 16 else f"{age // 10 * 10}대"
    if m:
        span = facts[m.start(): m.end() + 6]
        sex = "여" if re.search(r"여\s*,", span) else "남"
        age = int(m.group(1))
        if age < 16:
            return f"{age}세 아동"
        band = f"{age // 10 * 10}대"
        return f"{band} 여성" if sex == "여" else f"{band} 남성"
    for label, pat in _VICTIM_ROLE:
        if re.search(pat, facts):
            return label
    return ""


_CRIME_HIT = re.compile(r"강간|추행|성폭|폭행|살해|절취|훔|횡령|편취|가로채|강취|감금|협박|투약|매수|방화|태우|운전|충격|들이받|역과|치어|유인|약취|모욕|촬영")


_VICTIM_VERB = re.compile(
    r"(아내|남편|동거녀|연인|여자친구|남자친구|직원|종업원|손님|고객|이웃|제자|아동|어린이|노인)"
    r"[를을이가]?\s*(?:살해|강간|성폭행|성추행|추행|폭행|때려|감금|협박|유인|약취|학대)")


def victim_near_verb(facts: str) -> str:
    """범행 동사 바로 앞에 붙은 대상 — 문장이 길어도 이 조합은 믿을 수 있다."""
    m = _VICTIM_VERB.search(facts or "")
    return m.group(1) if m else ""


def place_label(facts: str) -> str:
    """범행 동사 바로 앞(30자 안)에 붙은 장소만 — 사후에 들른 병원 같은 곳은 쓰지 않는다."""
    text = facts or ""
    for m in _PLACE.finditer(text):
        tail = text[m.end(): m.end() + 8]
        if "에서" not in tail:
            continue
        # 같은 문장 안에서 범행 동사가 나와야 한다(사후에 들른 병원 같은 곳을 막는다)
        rest = text[m.end(): m.end() + 160]
        window = re.split(r"(?<=다\.)\s|\.", rest)[0]
        if _CRIME_HIT.search(window):
            return m.group("place")
    return ""


_AMOUNT = re.compile(r"(\d{1,3}(?:,\d{3})+|\d{4,})\s*원|(\d{1,3})\s*억(?:\s*(\d{1,4})\s*만)?\s*(?:(\d{1,4})\s*,?\s*)?원")
_ACT_MONEY = re.compile(r"횡령|배임|편취|사기|가로채|기망|절취|훔|강취|수수|공여|제공|교부|송금|포탈|탈세|차명|대여|투자")


def _amount_value(m: re.Match) -> int:
    if m.group(1):
        try:
            return int(m.group(1).replace(",", ""))
        except ValueError:
            return 0
    eok = int(m.group(2) or 0)
    man = int(m.group(3) or 0)
    won = int(m.group(4) or 0)
    return eok * 100_000_000 + man * 10_000 + won


def money_label(facts: str) -> str:
    """범행 동사 가까이에 있는 가장 큰 금액 — '38억 원 횡령'의 38억."""
    facts = facts or ""
    acts = [m.start() for m in _ACT_MONEY.finditer(facts[:4000])]
    best, near_best = 0, 0
    for m in _AMOUNT.finditer(facts[:4000]):
        value = _amount_value(m)
        if value < 10_000:
            continue
        if value > best:
            best = value
        if acts and min(abs(m.start() - a) for a in acts) <= 160 and value > near_best:
            near_best = value
    # 범행 동사 근처에 없는 금액은 다른 사건·다른 피고인의 돈일 수 있어 쓰지 않는다
    return fmt_money(near_best) if near_best else ""


_DRUG = re.compile(r"필로폰|메스암페타민|대마|코카인|엑스터시|야바|향정신성|합성대마|임시마약|MDMA|LSD")


def drug_label(facts: str) -> str:
    m = _DRUG.search(facts or "")
    return m.group(0) if m else ""


_ROLE = [
    ("회사 대표", r"대표이사|회사\s*대표|법인\s*대표"),
    ("의사", r"의사로서|치과의사|한의사|전공의|레지던트"),
    ("교사", r"교사로서|초등교사|교사로\s|기간제\s*교사"),
    ("교수", r"교수로서|대학교수"),
    ("공무원", r"공무원으로|공무원인|시청\s*직원|구청\s*직원"),
    ("경찰관", r"경찰관|경찰로서|의경"),
    ("군인", r"군인으로|장교|병사"),
    ("목사", r"목사"),
    ("변호사", r"변호사로서|법무법인\s*\S+에서\s*변호사"),
    ("보험설계사", r"보험설계사|보험\s*모집인"),
    ("유치원장", r"유치원장|어린이집\s*원장"),
    ("학원 강사", r"학원\s*강사|강사로서"),
    ("택시기사", r"택시\s*기사|택시운전"),
    ("버스기사", r"버스\s*기사|버스운전"),
    ("화물차 기사", r"화물차|덤프트럭|트럭\s*기사"),
    ("건설업자", r"건설업자|건설회사"),
    ("직원", r"직원으로\s|종업원으로\s"),
]


def subject_label(facts: str) -> str:
    """피고인 자신의 신분일 때만 쓴다 — '피고인은 … 대표이사로서/이다' 꼴.

    '… 대부업체 직원들에게' 처럼 문장 안에 스친 다른 사람의 직업을 끌어오지 않는다.
    """
    facts = facts or ""
    # 피고인이 여럿인 사건은 신분이 누구 것인지 화면에 담기지 않는다 → 쓰지 않는다
    if re.search(r"피고인\s*\d", facts):
        return ""
    for label, pat in _ROLE:
        if re.search(r"피고인[^.]{0,25}(?:" + pat + r")[^.]{0,6}?(?:로서|으로서|이며|이고|이다|인\s|으로\s)", facts):
            return label
    return ""


# ------------------------------------------------------------------ 문장 → 관형형(대체 경로)
_LEGAL_NOISE = re.compile(
    r"항소이유|상고이유|법리|채증|증거능력|판례|해석|양형|원심이|원심은|주장|다툼|논지|"
    r"인용한다|기재와 같|고치는 외에는|증거의 요지|법정진술|공소장|별지|몰수|추징|압수|"
    r"형사소송법|소송법|제\s*\d+\s*조|파기하고|판결한다|선고한다|처한다|기각한다|"
    r"공소사실의 증명|무죄를 선고|직권으로|변론을 거쳐|추정대로|인정된다|볼 수 있|판단된다|보이는바")
_RECORD = re.compile(r"범죄전력|전과|선고받|형이 확정|확정되었|재판계속|불구속|공소제기|기소되어")
_INTENT = re.compile(r"마음먹|생각하였|결심|작정")
_DATE_IN = re.compile(r"\d{2,4}\.\s*\d{1,2}\.\s*\d{1,2}\.")
_CRIME_VERB = {
    "살인": r"살해|죽게|살인", "성폭력": r"강간|추행|성폭|촬영|음란|성매매",
    "상해·폭행": r"폭행|상해|때려|협박|감금|학대|유기", "절도·강도": r"절취|훔|강취|강도",
    "사기·횡령·배임": r"편취|사기|기망|횡령|배임|유사수신", "마약": r"투약|매수|매도|소지|향정|대마|필로폰",
    "교통사고": r"운전|충격|들이받|역과|치어", "뇌물·공직": r"뇌물|수수|공여|청탁|금품",
    "조세·경제": r"조세|포탈|관세|위조|변조|주가", "사이버·명예": r"명예훼손|모욕|정보통신망|해킹|스토킹",
    "공안·국가": r"간첩|국가보안|내란", "과실치사상": r"과실|업무상|중대재해", "기타": r"",
}


def _sentence_score(sent: str, crime: str) -> int:
    score = 0
    pat = _CRIME_VERB.get(crime) or ""
    if pat and re.search(pat, sent):
        score += 6
    if re.search(r"피고인", sent):
        score += 2
    if _DATE_IN.search(sent):
        score += 5
    if re.search(r"\d+\s*(?:억|만)?\s*원", sent):
        score += 3
    if re.search(r"피해자|아내|남편|직원|손님|아동|여성|학생", sent):
        score += 2
    if len(sent) > 400:
        score -= 3
    if _LEGAL_NOISE.search(sent):
        score -= 8
    if _RECORD.search(sent):
        score -= 8
    if _INTENT.search(sent):
        score -= 4
    if re.search(r"000\s*원|000씩|\d{3,}씩", sent):
        score -= 6
    if sent.startswith(("등 ", "위 ", "그 ", "한편")):
        score -= 2
    return score


def _strip_lead(clause: str) -> str:
    s = clause
    s = re.sub(r"^[\[【(]?\s*(?:범죄사실|공소사실)\s*[\]】)]?\s*", "", s)
    s = re.sub(r"^(?:\d{1,2}[).]|[①-⑳]|[가-하]\.)\s*", "", s)
    s = re.sub(r"^피고인(?:들)?\s*(?:겸\s*[^은는이가]{0,20})?(?:은|는|이|가)\s*", "", s)
    s = _DATE.sub("", s)
    s = _DATE2.sub("", s)
    s = _MASK.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip(" ,ㆍ·")
    return s


_ENDING = [
    ("계속 중이다", "계속 중인"), ("중이다", "중인"), ("이었다", "인"), ("이다", "인"),
    ("사실이 있다", "있는"), ("자가 있다", "있는"), ("있다", "있는"),
    ("하였다", "한"), ("했다", "한"), ("한다", "하는"), ("하여", "한"), ("하고", "한"),
    ("되었다", "된"), ("됐다", "된"), ("주었다", "준"), ("받았다", "받은"),
    ("마셨다", "마신"), ("먹었다", "먹은"), ("갔다", "간"), ("이르렀다", "이른"),
    ("들어갔다", "들어간"), ("입었다", "입은"), ("저질렀다", "저지른"),
]
_NEWSY = [
    (r"강간하였", "성폭행했"), (r"강제추행하였", "성추행했"), (r"준강간하였", "성폭행했"),
    (r"절취하였", "훔쳤"), (r"편취하였", "가로챘"), (r"약취하였", "납치했"),
    (r"살해하였", "살해했"), (r"횡령하였", "횡령했"), (r"폭행하였", "폭행했"),
    (r"투약하였", "투약했"), (r"매수하였", "매수했"), (r"손괴하였", "부쉈"),
]


def _to_modifier(clause: str) -> str:
    s = clause.strip().rstrip(".")
    for pat, rep in _NEWSY:
        if re.search(pat + r"(?:다|었다|였다)?$", s):
            return re.sub(pat + r"(?:다|었다|였다)?$", rep, s)
    for end, mod in _ENDING:
        if s.endswith(end):
            return s[: -len(end)] + mod
    if s.endswith("다"):
        return s[:-1] + "한"
    return s


def _clip(text: str, limit: int) -> str:
    """요약 문장은 뒤만 자른다 — 앞을 떼면 문장이 조각이 된다."""
    t = (text or "").strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    sp = cut.rfind(" ")
    return (cut[:sp] if sp > 40 else cut).rstrip(" ,·") + "…"


def _shorten(clause: str, limit: int = 46) -> str:
    s = clause
    if len(s) <= limit:
        return s
    chunks = [c.strip() for c in re.split(r",\s*", s) if c.strip()]
    out = chunks[-1] if chunks else s
    i = len(chunks) - 1
    while i > 0 and len(chunks[i - 1] + ", " + out) <= limit:
        i -= 1
        out = chunks[i] + ", " + out
    if len(out) > limit:
        m = re.search(r"(?:에서|으로|에|로)\s", out)
        while m and len(out) > limit:
            out = out[m.end():]
            m = re.search(r"(?:에서|으로|에|로)\s", out)
        if len(out) > limit:
            cut = out[:limit]
            sp = cut.rfind(" ")
            out = (cut[:sp] if sp > 18 else cut).rstrip(" ,") + "…"
    return out


def fallback_core(facts: str, crime: str) -> str:
    """슬롯이 모자랄 때 — 사실 문장 하나를 골라 관형형으로 줄인다."""
    best = pick_sentence(facts, crime)
    if not best:
        return ""
    clause = _strip_lead(best["sentence"])
    clause = re.split(r"(?:라고\s*(?:할\s*것이다|판시|보인다|봄이)|고\s*봄이|는\s*것이다)", clause)[0]
    clause = re.sub(r"^[\d\s,·]+", "", clause)
    if len(clause) < 12:
        return ""
    mod = _to_modifier(_shorten(clause))
    return mod if len(mod) >= 10 else ""


def pick_sentence(facts: str, crime: str) -> dict | None:
    """헤드라인에 쓸 사실 문장 하나 — {sentence, score}."""
    sents = _sentences(facts)
    if not sents:
        return None
    scored = sorted(((_sentence_score(s, crime), -i, s) for i, s in enumerate(sents[:30])), reverse=True)
    crime_pat = _CRIME_VERB.get(crime) or ""
    for score, _neg, sent in scored:
        if score < 6:
            continue
        if sent.startswith(("등 ", "위 ", "그 ", "피고인 ")):
            continue
        if crime_pat and not re.search(crime_pat, sent):
            continue
        if not _starts_with_subject(sent):
            continue
        if not _usable_fact_sentence(sent):
            continue
        return {"sentence": sent, "score": score}
    return None


# ------------------------------------------------------------------ 헤드라인 조립
def core_phrase(facts: str, crime: str, title: str, with_act: bool = False):
    """(핵심 구, 쓰인 방식[, 행위]). 슬롯으로 짓고, 모자라면 사실 문장을 줄인다."""
    fact_all = facts or ""
    best = pick_sentence(fact_all, crime)
    scene = best["sentence"] if best else fact_all      # 범행 문장을 우선 창고로 쓴다
    act = pick_act(scene, crime, title)
    victim = victim_label(scene) or victim_near_verb(scene)   # 범행 문장·동사 옆에 있을 때만
    place = place_label(scene)
    money = money_label(scene) or money_label(fact_all)
    drug = drug_label(scene) or drug_label(fact_all)
    where = f"{place}에서 " if place else ""
    tgt = f"{victim}{josa(victim, '을', '를')} " if victim else ""
    died = bool(re.search(r"사망|숨져|숨졌|치사|사망하게", fact_all))

    core = ""
    how = "slot"
    if act == "살해":
        core = f"{where}{tgt}살해한" if (tgt or place) else "사람을 살해한"
    elif act == "성폭행":
        core = f"{where}{tgt}성폭행한"
    elif act == "성추행":
        core = f"{where}{tgt}성추행한"
    elif act == "불법 촬영":
        core = f"{tgt}불법 촬영한" if victim else "불법 촬영물을 제작·유포한"
    elif act == "성착취물 유포":
        core = "아동 성착취물을 제작·판매한"
    elif act == "학대":
        core = f"{tgt}학대한"
    elif act == "폭행":
        core = f"{where}{tgt}폭행한"
    elif act == "상해":
        core = f"{where}{tgt}상해 입힌"
    elif act == "협박":
        core = f"{tgt}협박한"
    elif act == "감금·약취":
        core = f"{tgt}감금·약취한"
    elif act == "강도":
        core = f"{where}{money or '금품'} 강취한" if (money or place) else "강도 행각을 벌인"
    elif act == "절도":
        core = f"{where}{money} 훔친" if money else (f"{where}금품 훔친" if place else "금품 훔친")
    elif act == "횡령":
        core = f"{money or '회삿돈'} 횡령한"
    elif act == "배임":
        core = f"{money or '회사에 손해를'} 배임한"
    elif act == "사기":
        core = f"{money + ' ' if money else '금품 '}가로챈"
    elif act in ("투약", "매수", "판매", "소지", "운반"):
        core = f"{drug + ' ' if drug else '마약 '}{act}한"
    elif act == "마약":
        core = f"{drug + ' ' if drug else ''}마약 관련 범행한"
    elif act in ("음주운전", "무면허 운전"):
        tail = "숨지게 한" if died else ("다치게 한" if re.search(r"상해|다치|부상", fact_all) else "한")
        core = f"{where}{act}{'으로 ' if tail != '한' else ''}{tail}"
    elif act == "교통사고":
        core = f"{where}{tgt}{'숨지게 한' if died else '다치게 한'}"
    elif act in ("뇌물 수수", "뇌물"):
        core = f"{money + ' ' if money else ''}뇌물 받은"
    elif act == "뇌물 공여":
        core = f"{money + ' ' if money else ''}뇌물 건넨"
    elif act == "탈세":
        core = f"{money + ' ' if money else ''}탈세한"
    elif act == "주가조작":
        core = "주가조작한"
    elif act == "서류 위조":
        core = "서류 위조한"
    elif act == "명예훼손":
        core = f"{tgt}명예훼손한" if victim else "인터넷에 허위 글 올린"
    elif act == "모욕":
        core = f"{tgt}모욕한"
    elif act == "개인정보 침해":
        core = "개인정보 빼낸"
    elif act == "스토킹":
        core = f"{tgt}스토킹한" if victim else "스토킹한"
    elif act == "부정수표 발행":
        core = "부정수표 발행한"
    elif act == "공갈":
        core = f"{money + ' ' if money else ''}공갈"
    elif act == "음란물 유포":
        core = "음란물 유포한"
    elif act == "도박":
        core = "도박한"
    elif act == "간첩":
        core = "간첩 혐의"
    elif act == "내란":
        core = "내란 혐의"
    elif act == "업무상 과실":
        core = f"{where}{tgt}숨지게 한" if (place or victim) else "업무상 과실로 숨지게 한"
    elif act == "산업재해":
        core = "산업재해 은폐·방치"
    if not core:
        core = fallback_core(facts, crime)
        how = "fact"
        if not core and act:
            core, how = f"{act} 혐의", "act"
        if not core:
            short = short_title(title)
            if short:
                core, how = f"{short} 혐의", "title"
    return _out(core, how, act, with_act)


def _out(core: str, how: str, act: str, with_act: bool):
    return (core, how, act) if with_act else (core, how)



def headline(core: str, subject: str, verdict: str) -> str:
    """'회삿돈 38억 원을 횡령한 회사 대표, 1심 징역 6년'."""
    if not core:
        return verdict
    if core.endswith(("혐의", "위반")):
        return f"{core}, {verdict}" if verdict else core
    who = subject or "피고인"
    body = f"{core} {who}"
    return f"{body}, {verdict}" if verdict else body


def civil_headline(title: str, verdict: str) -> str:
    """민사·행정·가사 사건의 한 줄. 범죄가 아니므로 행위를 지어내지 않고 사건명만 쓴다.

    대법원 사건명 뒤의 [ … 사건] 설명은 법원이 직접 붙인 요지라 있으면 그것을 쓴다.
    """
    note = re.search(r"\[([^\[\]]{12,})(\]?)\s*$", title or "")
    if note:
        name = _clip(note.group(1).strip(), 90)
        if not note.group(2) and not name.endswith("…"):
            name += "…"                  # 원장 제목이 140자에서 잘려 괄호가 닫히지 않은 경우
    else:
        parts = list(dict.fromkeys(x.strip() for p in title_parts(title) for x in p.split("·") if x.strip()))
        name = _clip("·".join(parts[:3]) + (f" 외 {len(parts) - 3}" if len(parts) > 3 else ""), 90)
    return ", ".join(x for x in (name, verdict) if x)


def summary(facts_line: str, verdict: str, chain_line: str = "") -> str:
    """한두 문장 — 무슨 일이 있었고, 심급별 형량이 어떻게 바뀌었는지."""
    a = (facts_line or "").strip()
    if a and not a.endswith("."):
        a += "."
    return f"{a} {chain_line or verdict}".strip() if a else (chain_line or verdict).strip()


# ------------------------------------------------------------------ 형량 표기
def sentence_label(rec: dict) -> str:
    s = rec.get("sentence") or {}
    y = s.get("years") or 0
    susp = bool(s.get("suspended"))
    fine = s.get("fine") or 0
    disp = s.get("disposition") or []
    if y:
        base = "무기징역" if y >= 99 else f"징역 {fmt_years(y)}"
        if susp:
            base += "·집행유예"
        if fine:
            base += f"·벌금 {fmt_money(fine)}"
        return base
    if fine:
        return f"벌금 {fmt_money(fine)}"
    if susp:
        return "집행유예"
    if "선고유예" in disp:
        return "선고유예"
    for kw in ("파기환송", "파기", "환송", "무죄", "면소", "공소기각", "각하", "취소", "기각"):
        if kw in disp:
            return kw
    return ""


def verdict_label(rec: dict) -> str:
    inst = _INST.get(rec.get("instance") or 0, "")
    src = (rec.get("sentence") or {}).get("source") or "주문"
    if src == "본문언급":
        disp = (rec.get("sentence") or {}).get("disposition") or []
        for kw in ("파기환송", "파기", "환송", "무죄", "면소", "공소기각", "각하", "취소", "기각"):
            if kw in disp:
                return f"{inst} {kw}".strip()
        return f"{inst} 선고형은 판결문 본문에만 언급".strip()
    label = sentence_label(rec)
    return f"{inst} {label}".strip() if label else inst


_LAW_WRAP = [
    (re.compile(r"특정경제범죄가중처벌등에관한법률위반\s*\(([^)]+)\)"), r"\1"),
    (re.compile(r"특정범죄가중처벌등에관한법률위반\s*\(([^)]+)\)"), r"\1"),
    (re.compile(r"폭력행위등처벌에관한법률위반\s*\(([^)]+)\)"), r"\1"),
    (re.compile(r"(?:성폭력범죄의|아동·청소년의성보호에관한)처벌등에관한법률위반\s*\(([^)]+)\)"), r"\1"),
    (re.compile(r"[가-힣·]*(?:처벌법|특례법)위반\s*\(([^)]+)\)"), r"\1"),
    (re.compile(r"[가-힣·]*법위반\s*\(([^)]+)\)"), r"\1"),
    (re.compile(r"\{[^}]*\}"), ""),
    (re.compile(r"\([^)]*(?:인정된|일부)[^)]*\)"), ""),
    (re.compile(r"피고인\s*\d*\s*(?:외\s*\d*)?\s*에\s*대하여\s*인정된\s*죄명"), ""),
    (re.compile(r"배상명령신청"), ""),
]


def title_parts(raw: str) -> list[str]:
    """원문 죄명 → 읽히는 조각들(화면의 cleanTitle 과 같은 규칙)."""
    t = re.sub(r"\[[^\]]*\]", " ", str(raw or "")).replace("ㆍ", "·")
    for rx, rep in _LAW_WRAP:
        t = rx.sub(rep, t)
    t = re.sub(r"\s+", " ", t).strip(" ·.,")
    parts = [x.strip() for x in re.split(r"[.,]", t) if x.strip()]
    seen, out = set(), []
    for p in parts:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def short_title(raw: str, keep: int = 2) -> str:
    parts = title_parts(raw)
    if not parts:
        return ""
    if len(parts) > keep:
        return " · ".join(parts[:keep]) + f" 외 {len(parts) - keep}"
    return " · ".join(parts)


def lead_sentence(facts: str, act: str = "", limit: int = 150) -> str:
    """요약에 쓸 첫 사실 문장 — 날짜·행위가 들어간 서술 문장만 쓴다(법리 문장은 버린다)."""
    pats = [pat for pat, word in _ACT_LIST if act and word == act]
    crime_pat = r"|".join(p for p, _w in _ACT_LIST) or r"강간|폭행|사기"
    picked = ""
    for s in _sentences(facts)[:16]:
        t = s.strip()
        # 머리글·번호가 붙은 문장은 주어부터 시작하게 다듬는다
        t = re.sub(r"^(?:\[[^\]]{1,20}\]|[\[【(]?\s*(?:범죄사실|공소사실)\s*[\]】)]?|"
                   r"제?\s*\d{1,2}[).]|[①-⑳]|[가-하]\.)\s*", "", t)
        i = t.find("피고인")
        if i < 0:
            i = t.find("피해자")
        if 0 < i <= 30:
            t = t[i:]
        if len(t) < 20 or t.startswith(("다.", "라.", "마.", "위 ", "등 ")):
            continue
        if _LEGAL_NOISE.search(t) or _RECORD.search(t):
            continue
        if re.search(r"[」\"“”]|\([^)]*\d", t):
            continue
        if not (_DATE_IN.search(t) or re.search(crime_pat, t)):
            continue
        if not _starts_with_subject(t):
            continue
        if pats and any(re.search(p, t) for p in pats):
            return _clip(t, limit)
        if not picked:
            picked = t
    return _clip(picked, limit) if picked else ""


def record_parts(text: str, rec: dict) -> dict:
    """판결문 원문 → 레코드에 저장할 헤드라인 재료(사실 기반)."""
    facts, source = facts_block(text)
    crime = (rec.get("crime") or {}).get("primary") or "기타"
    title = rec.get("title") or ""
    core, how, act = core_phrase(facts, crime, title, with_act=True) if facts else ("", "none", "")
    first = lead_sentence(facts, act)
    return {
        "core": core[:80],
        "who": subject_label(facts)[:20],
        "facts": first,
        "how": how,
        "src": source,
    }


def chain_line(nodes: list[dict]) -> str:
    """[{instance, label}] → '1심 징역 20년 → 2심 징역 5년 → 3심 파기환송'."""
    rows = []
    for n in nodes:
        inst = _INST.get(n.get("instance") or 0, "")
        label = (n.get("label") or "").strip()
        if not label:
            continue
        rows.append(f"{inst} {label}".strip())
    return " → ".join(rows)


def compose(rec: dict, src_rec: dict | None = None, news: list | None = None,
            chain_nodes: list[dict] | None = None) -> dict:
    """화면에 쓸 {headline, summary, source, raw} 한 묶음.

    src_rec: 사실 헤드라인 재료를 가져올 레코드(심급 체인의 가장 낮은 심급).
    news: 이 사건에 걸린 보도 목록([{t,u,d,s}]) — 있으면 그 헤드라인을 쓴다.
    """
    src = src_rec or rec
    hl = src.get("hl") or {}
    core = hl.get("core") or ""
    who = hl.get("who") or ""
    verdict = verdict_label(rec)
    verdicts = chain_nodes or [{"instance": rec.get("instance") or 0,
                                "label": sentence_label(rec) or verdict}]
    line = chain_line(verdicts)
    criminal = not rec.get("case_no") or is_criminal(rec["case_no"])   # 번호를 모르면 판단하지 않고 그대로 둔다
    if not criminal:
        hl = {}
    if news:
        head = (news[0].get("t") or "").strip()
        kind = "news"
        if not head:
            head = headline(core, who, verdict) if criminal else civil_headline(rec.get("title") or "", verdict)
            kind = "auto"
    else:
        head = headline(core, who, verdict) if criminal else civil_headline(rec.get("title") or "", verdict)
        kind = "auto"
    facts_line = hl.get("facts") or ""
    # 사실 문장이 없으면 요약은 비운다 — 형량만 되풀이하면 제목과 겹친다
    sm = summary(facts_line, verdict, line if len(verdicts) > 1 else "") if facts_line else ""
    return {
        "headline": head[:160],
        "summary": sm[:300],
        "source": kind,
        "raw": rec.get("title") or "",
        "news": bool(news),
    }


def node_label(node: dict) -> str:
    """심급 노드의 형량 표기 — '징역 5년·집행유예', '무기징역', '파기환송'."""
    years = node.get("years") or 0
    if years:
        base = "무기징역" if years >= 99 else f"징역 {fmt_years(years)}"
        if node.get("suspended"):
            base += "·집행유예"
        return base
    for kw in ("파기환송", "파기", "환송", "무죄", "면소", "공소기각", "각하", "취소", "기각"):
        if kw in (node.get("disposition") or []):
            return kw
    return "형량 미기재"
