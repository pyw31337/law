#!/usr/bin/env python3
"""렛츠로 → 외장하드 볼트 동기화 (RULE #78).

볼트 위치는 기기마다 다르므로 순서대로 찾는다:
  1. 환경변수 LETS_VAULT
  2. /Volumes/LETS-Developer/LETS_DATA_VAULT
     (UX550A 외장하드의 Developer/LETS-Developer.sparsebundle 을 마운트한 볼륨)
  3. /Volumes/UX550A/LETS_DATA_VAULT
  4. /Volumes/My Passport for Mac/LETS_DATA_VAULT  (예전 경로)
sparsebundle 이 마운트되어 있지 않으면 hdiutil 로 붙인다.

동기화 대상 (services/law/ 아래):
  data/      원천·발행 데이터 (SQLite 포함)
  scripts/   수집·검증·콘텐츠 파이프라인
  docs/      운영 문서
  source_cache/  .cache 의 원천 스냅샷 (법령 원문 Markdown, 판례 원장 gz, 보도 판결 gz)
볼트에만 있는 파일은 지우지 않는다(이전 기기의 산출물 보존). 대신 파일별 SHA-256 매니페스트를 남겨
로컬과 볼트가 같은지 검증한다.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KST = timezone(timedelta(hours=9))
SPARSEBUNDLE = Path("/Volumes/UX550A/Developer/LETS-Developer.sparsebundle")
CANDIDATES = [
    Path("/Volumes/LETS-Developer/LETS_DATA_VAULT"),
    Path("/Volumes/UX550A/LETS_DATA_VAULT"),
    Path("/Volumes/My Passport for Mac/LETS_DATA_VAULT"),
]
TARGETS = [("data", "data"), ("scripts", "scripts"), ("docs", "docs"), (".cache", "source_cache")]
EXCLUDES = ["__pycache__", "*.pyc", ".DS_Store", "*.sock"]


def find_vault() -> Path | None:
    env = os.environ.get("LETS_VAULT")
    if env and Path(env).is_dir():
        return Path(env)
    for c in CANDIDATES:
        if c.is_dir():
            return c
    if SPARSEBUNDLE.exists():
        print(f"[vault] sparsebundle 마운트: {SPARSEBUNDLE}")
        subprocess.run(["hdiutil", "attach", "-nobrowse", str(SPARSEBUNDLE)], capture_output=True)
        if CANDIDATES[0].is_dir():
            return CANDIDATES[0]
    return None


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def files(base: Path):
    for p in sorted(base.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc" and p.name != ".DS_Store":
            yield p


def main() -> int:
    vault = find_vault()
    if not vault:
        print("[vault] 외장하드 볼트를 찾지 못했습니다 (UX550A 연결 여부 확인).", file=sys.stderr)
        return 1
    dst_root = vault / "services" / "law"
    now = datetime.now(KST).isoformat(timespec="seconds")
    manifest = {"schema": "letslaw.vault_sync.v1", "synced_at": now, "vault": str(vault),
                "source": str(ROOT), "commit": "", "targets": {}}
    try:
        manifest["commit"] = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    except Exception:  # noqa: BLE001
        pass
    mismatched = []
    for src_name, dst_name in TARGETS:
        src = ROOT / src_name
        if not src.is_dir():
            continue
        dst = dst_root / dst_name
        dst.mkdir(parents=True, exist_ok=True)
        cmd = ["rsync", "-a", "--checksum"] + [f"--exclude={e}" for e in EXCLUDES] + [f"{src}/", f"{dst}/"]
        subprocess.run(cmd, check=True)
        n = size = 0
        for p in files(src):
            rel = p.relative_to(src)
            q = dst / rel
            n += 1
            size += p.stat().st_size
            if not q.exists() or q.stat().st_size != p.stat().st_size or sha256(p) != sha256(q):
                mismatched.append(f"{dst_name}/{rel}")
        manifest["targets"][dst_name] = {"files": n, "bytes": size}
        print(f"[vault] {src_name:8} → {dst_name:13} {n:5} files {size / 1048576:8.1f} MB")
    manifest["verified"] = not mismatched
    manifest["mismatched"] = mismatched[:50]
    (dst_root / "VAULT_SYNC.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    mf = vault / "manifests"
    mf.mkdir(exist_ok=True)
    (mf / "law_vault_sync_latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[vault] {'검증 완료 — 로컬과 볼트가 SHA-256 기준으로 일치' if not mismatched else f'불일치 {len(mismatched)}건'} · {dst_root}")
    return 0 if not mismatched else 2


if __name__ == "__main__":
    sys.exit(main())
