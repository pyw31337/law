"""원문 근거 span과 조건을 additive하게 구조화한다."""
import html, re
MISSING_REASONS={"SOURCE_ABSENT":"원문이 없음","QUOTE_NOT_FOUND":"인용문이 원문에서 발견되지 않음","CONDITION_ABSENT":"조건 문구가 없음","FIELD_ABSENT":"대상 필드가 없음"}
def evidence_span(source, quote):
    if not source: return {"quote":quote or "","start":None,"end":None,"missing_reason":"SOURCE_ABSENT"}
    if not quote: return {"quote":"","start":None,"end":None,"missing_reason":"FIELD_ABSENT"}
    i=source.find(quote)
    if i<0: return {"quote":quote,"start":None,"end":None,"missing_reason":"QUOTE_NOT_FOUND"}
    return {"quote":quote,"start":i,"end":i+len(quote),"missing_reason":None}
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
