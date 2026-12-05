#!/usr/bin/env python3
"""Keep verified LetsLaw archive generations on the iMac vault."""
import argparse
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import tarfile
import tempfile

ORIGIN = "https://github.com/pyw31337/law.git"
REF = "refs/heads/legal"
KINDS = ("prec", "detc", "expc", "decc")


def git(repository, *args, **kwargs):
    return subprocess.run(["/usr/bin/git", "--git-dir", str(repository), *args], check=True,
                          timeout=120, **kwargs)


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def verify(generation, revision):
    tree = generation / "legal" / "v1"
    coverage = json.loads((tree / "index.json").read_text(encoding="utf-8"))
    counts = {}
    for kind in KINDS:
        ids = set()
        for shard in (tree / "lawgo" / kind).glob("*.json.gz"):
            with gzip.open(shard, "rt", encoding="utf-8") as source:
                ids.update(row["id"] for row in json.load(source))
        if not ids or len(ids) != coverage["lawgo"][kind]:
            raise ValueError(f"ID count mismatch for {kind}")
        counts[kind] = len(ids)
    files = {str(p.relative_to(generation)): sha256(p) for p in sorted(tree.rglob("*")) if p.is_file()}
    return {"revision": revision, "owner_updated_at": coverage["updated"],
            "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "counts": counts, "files": files}


def update(root):
    repository = root / "owner.git"
    generations = root / "generations"
    generations.mkdir(exist_ok=True)
    latest = root / "latest"
    with tempfile.TemporaryDirectory(dir=root, prefix=".incoming-") as scratch:
        staging = Path(scratch)
        if not repository.exists():
            staged_repo = staging / "owner.git"
            subprocess.run(["/usr/bin/git", "clone", "--quiet", "--single-branch", "--branch", "legal",
                            "--depth", "1", "--bare", ORIGIN, str(staged_repo)], check=True, timeout=120)
            os.rename(staged_repo, repository)
        else:
            origin = git(repository, "remote", "get-url", "origin", capture_output=True, text=True).stdout.strip()
            if origin != ORIGIN:
                raise ValueError("Unexpected archive origin")
            git(repository, "fetch", "--quiet", "--no-tags", "origin", f"{REF}:{REF}")
        revision = git(repository, "rev-parse", REF, capture_output=True, text=True).stdout.strip()
        target = generations / revision

        previous = latest.resolve() if latest.is_symlink() else None
        if previous and (previous.parent != generations or not previous.is_dir()):
            raise ValueError("Unexpected latest archive link")
        if not target.exists():
            expanded = staging / "expanded"
            expanded.mkdir()
            archive = staging / "legal.tar"
            with archive.open("wb") as output:
                git(repository, "archive", revision, "legal/v1", stdout=output)
            with tarfile.open(archive, "r") as source:
                if any(not (m.isfile() or m.isdir()) for m in source.getmembers()):
                    raise ValueError("Unexpected entry in official archive")
                source.extractall(expanded, filter="data")

            receipt = verify(expanded, revision)
            if previous:
                prior = json.loads((previous / "receipt.json").read_text(encoding="utf-8"))
                for relative, digest in receipt["files"].items():
                    previous_file = previous / relative
                    if prior["files"].get(relative) == digest and sha256(previous_file) == digest:
                        path = expanded / relative
                        shared = path.with_suffix(path.suffix + ".linked")
                        os.link(previous_file, shared)
                        os.replace(shared, path)
            (expanded / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            os.rename(expanded, target)
        receipt = json.loads((target / "receipt.json").read_text(encoding="utf-8"))
        if receipt["revision"] != revision:
            raise ValueError("Archive receipt does not match Git revision")
        if previous != target:
            link = staging / "latest"
            link.symlink_to(Path("generations") / revision)
            os.replace(link, latest)
        observed = {key: receipt[key] for key in ("revision", "owner_updated_at", "counts")}
        observed["checked_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        check = staging / "last-check.json"
        check.write_text(json.dumps(observed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(check, root / "last-check.json")
        print(json.dumps(observed, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, required=True)
    parser.add_argument("--volume-uuid", required=True)
    args = parser.parse_args()
    volume = args.vault.parent
    raw = subprocess.check_output(["/usr/sbin/diskutil", "info", "-plist", str(volume)], timeout=10)
    info = plistlib.loads(raw)
    if (info.get("VolumeUUID") != args.volume_uuid or info.get("MountPoint") != str(volume)
            or not args.vault.is_dir()):
        raise SystemExit("External vault mount or UUID could not be verified")
    root = args.vault / "services/law/data/official-mirror"
    if root.resolve() != root or not root.parent.is_dir() or root.parent.stat().st_dev != volume.stat().st_dev:
        raise SystemExit("Unexpected official mirror directory")
    os.umask(0o077)
    root.mkdir(exist_ok=True)
    with (root / ".mirror.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        update(root)


if __name__ == "__main__":
    main()
