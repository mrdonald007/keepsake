"""Saving videos with yt-dlp in the background: from a tracked playlist, or from any link."""

import json
import queue
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

from . import checksums, store, tools

JOBS = {}
SAFE_FOLDER = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

DATE = "%(upload_date>%Y-%m-%d|0000-00-00)s"
UPLOADER = "%(uploader,channel|Unknown)s"
NAMING = {
    "simple": {
        "label": "All in one folder",
        "example": "2016-05-01_Uploader_Title [id].mp4",
        "template": f"{DATE}_{UPLOADER}_%(title)s [%(id)s].%(ext)s",
    },
    "uploader": {
        "label": "A folder per uploader",
        "example": "Uploader/2016-05-01_Uploader_Title [id].mp4",
        "template": f"{UPLOADER}/{DATE}_{UPLOADER}_%(title)s [%(id)s].%(ext)s",
    },
    "year": {
        "label": "A folder per year",
        "example": "2016/2016-05-01_Title [id].mp4",
        "template": f"%(upload_date>%Y|Unknown)s/{DATE}_%(title)s [%(id)s].%(ext)s",
    },
}
DEFAULT_NAMING = "simple"


def folder_name(title):
    name = SAFE_FOLDER.sub("_", title or "Playlist").strip(" .")
    return name[:100] or "Playlist"


def _base_args(target, naming):
    template = NAMING.get(naming, NAMING[DEFAULT_NAMING])["template"]
    args = ["--ignore-config", "--no-colors", "--newline", "--ignore-errors",
            "-P", str(target), "-o", template, "--trim-filenames", "180",
            "--write-info-json", "--write-thumbnail",
            "--download-archive", str(store.DATA_DIR / "downloaded.txt"),
            "--progress-template", "download:KEEPSAKE_PROGRESS %(info.id)s %(progress._percent_str)s",
            "--print", "before_dl:KEEPSAKE_START %(id)s %(title)s",
            "--print", "after_move:KEEPSAKE_DONE %(id)s %(filepath)s",
            "--no-simulate", "--progress"]
    if shutil.which("ffmpeg"):
        # best quality: separate video and audio, merged into one mp4 (copied, not re-encoded)
        return ["-f", "bv*+ba/b", "--merge-output-format", "mp4", "--convert-thumbnails", "jpg"] + args
    return ["-f", "b"] + args  # best single file that doesn't need merging


def _new_job(kind, folder, total, **extra):
    job_id = uuid.uuid4().hex[:12]
    job = dict({"id": job_id, "kind": kind, "folder": str(folder), "total": total, "done": 0,
                "skipped": 0, "failed": [], "current": None, "percent": None,
                "state": "running", "started": time.time()}, **extra)
    JOBS[job_id] = job
    return job


def _run(job, args, sums_folder, before=None, after=None):
    """Run yt-dlp, follow its progress, and record a checksum for every finished video."""
    to_hash = queue.Queue()

    def hasher():  # separate thread, so hashing big files never holds up yt-dlp
        while True:
            path = to_hash.get()
            if path is None:
                return
            try:
                checksums.add(sums_folder, Path(path))
            except OSError as err:
                job["failed"].append(f"Couldn't record a checksum for {Path(path).name}: {err}")

    def run():
        hash_thread = threading.Thread(target=hasher, daemon=True)
        hash_thread.start()
        try:
            if before:
                before()
            proc = tools.start_ytdlp(args)
            with proc.stdout:
                for line in proc.stdout:
                    line = line.strip()
                    if line.startswith("KEEPSAKE_START "):
                        parts = line.split(" ", 2)
                        job["current"] = parts[2] if len(parts) > 2 else parts[1]
                        job["percent"] = 0
                    elif line.startswith("KEEPSAKE_PROGRESS "):
                        try:
                            job["percent"] = float(line.split()[-1].rstrip("%"))
                        except ValueError:
                            pass
                    elif line.startswith("KEEPSAKE_DONE "):
                        parts = line.split(" ", 2)
                        if len(parts) > 2 and parts[2] and parts[2] != "NA":
                            to_hash.put(parts[2])
                        job["done"] += 1
                        job["current"], job["percent"] = None, None
                    elif line.startswith("ERROR:"):
                        job["failed"].append(line[6:].strip()[:300])
            proc.wait()
            job["state"] = "finished"
        except Exception as err:  # keep the app running whatever happens
            job["state"] = "failed"
            job["failed"].append(str(err))
        finally:
            to_hash.put(None)
            hash_thread.join()
            if job["total"]:
                # videos that were neither saved nor failed had been saved before
                job["skipped"] = max(0, job["total"] - job["done"] - len(job["failed"]))
            job["current"], job["percent"] = None, None
            job["finished"] = time.time()
            if after:
                after()

    threading.Thread(target=run, daemon=True).start()
    return job


def start_playlist(playlist, base_folder, naming=DEFAULT_NAMING):
    available = [vid for vid in playlist.get("order", [])
                 if playlist["videos"].get(vid, {}).get("status") == "available"]
    if not available:
        raise ValueError("There are no available videos to save in this playlist.")
    target = Path(base_folder).expanduser() / folder_name(playlist.get("title"))
    target.mkdir(parents=True, exist_ok=True)

    job = _new_job("playlist", target, len(available), playlist=playlist["id"])
    batch = store.DATA_DIR / f"batch-{job['id']}.txt"
    batch.parent.mkdir(parents=True, exist_ok=True)
    batch.write_text("\n".join(f"https://www.youtube.com/watch?v={v}" for v in available), encoding="utf-8")
    args = _base_args(target, naming) + ["-a", str(batch)]
    return _run(job, args, target, after=lambda: batch.unlink(missing_ok=True))


def start_link(url, base_folder, naming=DEFAULT_NAMING):
    url = (url or "").strip()
    if not re.match(r"^https?://\S+$", url):
        raise ValueError("Paste a full link, starting with https://")
    target = Path(base_folder).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    job = _new_job("link", target, None, url=url)
    job["current"] = "Looking at the link..."

    def count():
        # Ask yt-dlp how many videos the link holds (a channel or playlist can hold many)
        result = tools.run_ytdlp(["--ignore-config", "--flat-playlist", "--dump-single-json",
                                  "--no-warnings", url], timeout=900)
        if result.returncode != 0 or not result.stdout.strip():
            errors = [l for l in result.stderr.splitlines() if l.startswith("ERROR")] or ["yt-dlp couldn't open this link."]
            raise RuntimeError(re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?", "", errors[-1]))
        info = json.loads(result.stdout)
        job["title"] = info.get("title")
        entries = info.get("entries")
        job["total"] = len(list(entries)) if entries is not None else 1
        job["current"] = None

    args = _base_args(target, naming) + [url]
    return _run(job, args, target, before=count)


def get(job_id):
    return JOBS.get(job_id)
