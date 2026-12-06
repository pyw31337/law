#!/bin/bash
# 렛츠로 → 외장하드 볼트 정기 동기화 (LaunchAgent com.lets.law-vault-sync 가 실행)
# 1) main 이 깨끗하면 GitHub 최신 데이터(매일 자동 수집 결과)를 받아 온다
# 2) data·scripts·docs·원천 캐시를 볼트에 미러링하고 SHA-256 으로 검증한다
set -u
REPO="/Users/pyw31337/Developer/law"
PY="/opt/homebrew/bin/python3"
cd "$REPO" || exit 1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') vault sync"
branch=$(/usr/bin/git rev-parse --abbrev-ref HEAD)
if [ "$branch" = "main" ] && [ -z "$(/usr/bin/git status --porcelain --untracked-files=no)" ]; then
  /usr/bin/git pull --ff-only --quiet origin main && echo "pulled $(/usr/bin/git rev-parse --short HEAD)"
else
  echo "skip pull: branch=$branch or local changes present"
fi
"$PY" scripts/migration/sync_to_external_vault.py
