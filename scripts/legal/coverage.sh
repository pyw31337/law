#!/bin/bash
# 범주별 요약표(coverage.json)를 legal 브랜치 최신 상태에서 다시 만들어 올린다.
#   bash scripts/legal/coverage.sh <legal 체크아웃>
# legal-archive 와 legal-extra 가 함께 쓰는 파일이라 수집 결과와 같은 커밋에 넣으면, 두 작업이 겹칠 때 충돌해 수집 결과까지 못 올린다.
# 반드시 수집 결과를 올린 뒤에 부른다(체크아웃을 원격 최신으로 되돌린다). 그 사이 다른 작업이 올렸으면 새 상태에서 다시 만든다.
set -euo pipefail
LG="$1"; HERE="$(cd "$(dirname "$0")" && pwd)"
for i in 1 2 3 4 5; do
  git -C "$LG" fetch -q --depth 1 origin legal
  git -C "$LG" reset -q --hard FETCH_HEAD
  python3 "$HERE/catalog.py" "$LG" >/dev/null
  git -C "$LG" add coverage.json legal/v1/coverage.json
  git -C "$LG" diff --cached --quiet && exit 0
  git -C "$LG" commit -qm "legal coverage $(date -u +%FT%H:%MZ)"
  git -C "$LG" push -q origin HEAD:legal && exit 0
  sleep "${RETRY_WAIT:-5}"
done
echo "::error::범주별 요약표를 올리지 못했습니다(수집 결과는 이미 저장됨)"
exit 1
