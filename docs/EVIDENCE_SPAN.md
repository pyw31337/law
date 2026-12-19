# 근거 span·조건 구조화

기존 스키마를 깨지 않는 additive 필드(quote/start/end/missing_reason, conditions/exceptions)를 사용한다. 근거는 접힌 details 영역으로 표시하고, 누락 시 사유 코드를 남긴다. 회귀 검증은 tests/test_evidence_span.py의 golden set으로 수행한다.
