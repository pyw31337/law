#!/bin/bash
# 역대 법안 원장 일일 증분 (맥·CI 공용)
#  - 제22·21대 의안을 다시 훑어 새 법안·처리결과를 반영하고, 가결 법안의 공포 정보를 보강한다.
#  - 결과는 data/ 에 쓰고, 호출한 쪽이 커밋·푸시한다(스크립트는 git 을 건드리지 않는다).
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f data/laws_ledger.db ] || gunzip -c data/laws_ledger.db.gz > data/laws_ledger.db
python3 scripts/collect_laws_ledger.py list --ages 22,21 --budget "${BUDGET:-1500}" --workers 24
python3 scripts/collect_laws_ledger.py prom --budget 600 --workers 24
python3 scripts/collect_laws_ledger.py enrich
python3 scripts/collect_statute_digests.py --limit 200 --workers 8 --budget 600
python3 scripts/collect_bill_votes.py --ages 22,21 && python3 scripts/collect_laws_ledger.py join
python3 scripts/collect_laws_ledger.py export
gzip -9 -c data/laws_ledger.db > data/laws_ledger.db.gz
rm -f data/laws_ledger.db data/laws_ledger_state.json
echo "[ledger] done $(date -u +%FT%TZ)"
