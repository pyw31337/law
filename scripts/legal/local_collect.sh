#!/bin/bash
# iMac 에서 하루 한 번 공식 판례·결정례를 모아 'legal' 브랜치에 올린다 (LaunchAgent com.lets.law-local-collect, 03:00).
# GitHub 러너가 국내 기관에 접속하지 못하는 날(2026-12-22~23 연속 3회)에도 최신 판례가 밀리지 않게 하는 예비 경로.
# - 외장하드 볼트는 쓰지 않는다. 작업 폴더는 내장 디스크의 WORK 하나뿐이다.
# - 결과는 로컬 커밋으로 먼저 남기고 올린다(RULE #79). 못 올린 커밋은 다음 실행이 먼저 올린다.
# - 외부 의존 지점: law.go.kr(수집), github.com(원장 받기·올리기)
set -uo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin GIT_TERMINAL_PROMPT=0
WORK="$HOME/Library/Application Support/LETS/law-local-collect"
URL=https://github.com/pyw31337/law.git
LG="$WORK/lg"; CODE="$WORK/code"
log() { echo "$(date '+%F %T') $*"; }
fail() { log "실패: $*"; exit 1; }
mkdir -p "$WORK"

push() {
  for _ in 1 2 3; do
    if git -C "$LG" push -q origin HEAD:legal; then git -C "$LG" tag -f pushed HEAD >/dev/null; return 0; fi
    if ! git -C "$LG" pull -q --rebase origin legal; then
      git -C "$LG" rebase --abort 2>/dev/null; return 1
    fi
  done
  return 1
}

# 같은 브랜치에 쓰는 GitHub 작업이 돌고 있으면 끝날 때까지 기다린다(최대 90분)
for _ in $(seq 1 90); do
  busy=0
  for w in legal-archive legal-extra; do
    n=$(gh run list -R pyw31337/law --workflow "$w.yml" -L 5 --json status -q '[.[]|select(.status!="completed")]|length') || n=0
    busy=$((busy + ${n:-0}))
  done
  [ "$busy" = 0 ] && break
  sleep 60
done

# 원장: 처음이면 받고, 못 올린 커밋이 있으면 먼저 올린다
if [ ! -d "$LG/.git" ]; then
  git clone -q --depth 1 --branch legal "$URL" "$LG" || fail "원장 받기"
  git -C "$LG" config user.name letslaw-bot; git -C "$LG" config user.email bot@users.noreply.github.com
  git -C "$LG" tag -f pushed HEAD >/dev/null
elif [ "$(git -C "$LG" rev-parse HEAD)" != "$(git -C "$LG" rev-parse pushed)" ]; then
  if push; then log "지난번에 못 올린 결과를 올림"
  else b="unsent-$(date +%Y%m%d-%H%M%S)"; git -C "$LG" branch "$b"; log "충돌로 못 올린 결과를 $b 에 보관"; fi
fi
git -C "$LG" fetch -q --depth 1 origin legal || fail "원장 갱신"
git -C "$LG" reset -q --hard FETCH_HEAD && git -C "$LG" clean -fdq || fail "원장 정리"
git -C "$LG" tag -f pushed HEAD >/dev/null
git -C "$LG" gc -q --auto

# 코드: 작업 트리(다른 에이전트가 고치는 중일 수 있음)가 아니라 GitHub main 을 쓴다
rm -rf "$CODE.new"
git clone -q --depth 1 --filter=blob:none --sparse "$URL" "$CODE.new" && git -C "$CODE.new" sparse-checkout set scripts || fail "코드 받기"
rm -rf "$CODE" && mv "$CODE.new" "$CODE"

log "수집 시작"
python3 "$CODE/scripts/legal/collect.py" "$LG" --official-only || fail "수집"
python3 - "$LG/legal/v1/runs.json" <<'P' || fail "법제처 접속(다음 실행에서 다시 시도)"
import json, sys
r = json.load(open(sys.argv[1]))[-1]['sources'].get('law.go.kr', {})
sys.exit(0 if r.get('reachable') is True and 'prec_head_pages' in r else 1)
P
python3 "$CODE/scripts/legal/catalog.py" "$LG" >/dev/null || fail "범주별 현황"
save() {
  git -C "$LG" add -A
  git -C "$LG" diff --cached --quiet && return 0
  git -C "$LG" commit -qm "$1 $(date -u +%FT%H:%MZ) (iMac)" || fail "커밋"
  push || fail "올리기(결과는 $LG 에 커밋으로 남음, 다음 실행에서 다시 올림)"
}
save legal
# 법령 조문도 같은 접속 문제를 겪으므로 이어서 확인한다. 실패해도 위에서 올린 판례는 그대로다.
log "법령 확인"
if python3 "$CODE/scripts/legal/statutes.py" "$LG" --deadline-minutes 15; then save "legal statutes"; else log "법령 확인 실패(다음 실행에서 다시 시도)"; fi
log "완료 $(git -C "$LG" rev-parse --short HEAD)"
