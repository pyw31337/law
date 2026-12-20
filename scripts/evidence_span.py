"""원문 근거 span과 조건을 additive하게 구조화한다."""
import html, re
MISSING_REASONS={"SOURCE_ABSENT":"원문이 없음","QUOTE_NOT_FOUND":"인용문이 원문에서 발견되지 않음","CONDITION_ABSENT":"조건 문구가 없음","FIELD_ABSENT":"대상 필드가 없음"}
def _collapse(text):
    out=[]; pos=[]; prev_space=True
    for i,ch in enumerate(text):
        if ch.isspace():
            if not prev_space:
                out.append(' '); pos.append(i); prev_space=True
        else:
            out.append(ch); pos.append(i); prev_space=False
    if out and out[-1]==' ':
        out.pop(); pos.pop()
    return ''.join(out), pos
def evidence_span(source, quote):
    if not source: return {"quote":quote or "","start":None,"end":None,"missing_reason":"SOURCE_ABSENT"}
    if not quote: return {"quote":"","start":None,"end":None,"missing_reason":"FIELD_ABSENT"}
    i=source.find(quote)
    if i>=0: return {"quote":quote,"start":i,"end":i+len(quote),"missing_reason":None}
    # 추출문은 한 줄로 접히고 원문은 줄바꿈을 유지하므로 공백 차이만 무시하고 찾는다.
    # 위치는 정규화본이 아니라 원문 인덱스로 되돌린다.
    norm,pos=_collapse(source); nq,_=_collapse(quote)
    j=norm.find(nq) if nq else -1
    if j<0: return {"quote":quote,"start":None,"end":None,"missing_reason":"QUOTE_NOT_FOUND"}
    return {"quote":quote,"start":pos[j],"end":pos[j+len(nq)-1]+1,"missing_reason":None}
def structure_conditions(text):
    if not text: return {"conditions":[],"exceptions":[],"missing_reason":"CONDITION_ABSENT"}
    parts=[p.strip() for p in re.split(r"(?<=다\.)\s+|;\s*",text) if p.strip()]
    cond=[p for p in parts if re.search(r"경우|때|조건|이상|이하|초과|미만",p)]
    exc=[p for p in parts if re.search(r"다만|예외|제외",p)]
    return {"conditions":cond,"exceptions":exc,"missing_reason":None if cond or exc else "CONDITION_ABSENT"}
def render_details_html(span,label="근거 원문"):
    q=html.escape(span.get("quote") or "")
    body=q if q else html.escape(MISSING_REASONS.get(span.get("missing_reason"),"근거 없음"))
    return f"<details class=\"evidence-span\"><summary>{html.escape(label)}</summary><blockquote>{body}</blockquote></details>"
