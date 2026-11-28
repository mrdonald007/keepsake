"""Fingerprints (SHA-256 checksums) for saved videos, so damaged or missing files can be found later.

Each save folder gets a SHA256SUMS.txt in the standard format (`<hash>  <path>`),
which other tools can check too, e.g. `sha256sum -c SHA256SUMS.txt` on Linux.
"""

import hashlib
import re
import threading
import time
import uuid
from pathlib import Path

from . import store

SUMS_NAME = "SHA256SUMS.txt"
_lock = threading.Lock()


def sha256_of(path, chunk=8 * 1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def read(sums_file):
    """Read a SHA256SUMS.txt into {relative path: hash}."""
    entries = {}
    with open(sums_file, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if len(line) > 66 and line[64:66] in ("  ", " *"):
                entries[line[66:]] = line[:64].lower()
    return entries


def add(folder, file_path):
    """Record a file's checksum in the folder's SHA256SUMS.txt (replacing an older entry for it)."""
    folder, file_path = Path(folder), Path(file_path)
    rel = file_path.resolve().relative_to(folder.resolve()).as_posix()
    digest = sha256_of(file_path)
    sums_file = folder / SUMS_NAME
    with _lock:
        entries = read(sums_file) if sums_file.exists() else {}
        entries[rel] = digest
        tmp = sums_file.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            for name in sorted(entries):
                f.write(f"{entries[name]}  {name}\n")
        tmp.replace(sums_file)


# --- checking an archive ------------------------------------------------------
JOBS = {}
VIDEO_ID = re.compile(r"\[([A-Za-z0-9_-]+)\]\.[^.\\/]+$")


def forget_downloads(paths):
    """Let damaged or missing videos be saved again: take them off yt-dlp's 'already saved' list."""
    ids = {m.group(1) for m in (VIDEO_ID.search(p) for p in paths) if m}
    if not ids:
        return
    with _lock:
        for archive in (store.DATA_DIR / "downloaded.txt", store.DATA_DIR / "downloaded-audio.txt"):
            if not archive.exists():
                continue
            lines = archive.read_text(encoding="utf-8").splitlines()
            kept = [line for line in lines if not line.split() or line.split()[-1] not in ids]
            if len(kept) != len(lines):
                archive.write_text("".join(l + "\n" for l in kept), encoding="utf-8")


def start_verify(folder):
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise ValueError("That folder doesn't exist.")
    sums_files = sorted(root.rglob(SUMS_NAME))
    if not sums_files:
        raise ValueError("No checksums found in that folder. Keepsake records them for videos it saves from version 1.1 on.")
    plan = []
    for sums in sums_files:
        for rel, digest in read(sums).items():
            plan.append((sums.parent, rel, digest))

    job_id = uuid.uuid4().hex[:12]
    job = JOBS[job_id] = {"id": job_id, "kind": "verify", "folder": str(root), "total": len(plan),
                          "checked": 0, "ok": 0, "damaged": [], "missing": [], "current": None,
                          "state": "running", "started": time.time()}

    def run():
        try:
            for base, rel, digest in plan:
                path = base / rel
                shown = path.relative_to(root).as_posix() if root in path.parents else str(path)
                job["current"] = shown
                if not path.is_file():
                    job["missing"].append(shown)
                elif sha256_of(path) != digest:
                    job["damaged"].append(shown)
                else:
                    job["ok"] += 1
                job["checked"] += 1
            forget_downloads(job["damaged"] + job["missing"])
            job["state"] = "finished"
        except Exception as err:  # keep the app running whatever happens
            job["state"] = "failed"
            job["damaged"].append(f"Check stopped: {err}")
        finally:
            job["current"] = None
            job["finished"] = time.time()

    threading.Thread(target=run, daemon=True).start()
    return job


def get(job_id):
    return JOBS.get(job_id)
