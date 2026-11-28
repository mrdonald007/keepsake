"""Saving the videos that are still available, with yt-dlp, in the background."""

import re
import shutil
import threading
import time
import uuid
from pathlib import Path

from . import store, tools

JOBS = {}
OUTPUT = "%(upload_date>%Y-%m-%d|0000-00-00)s_%(uploader,channel|Unknown)s_%(title)s [%(id)s].%(ext)s"
SAFE_FOLDER = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def folder_name(title):
    name = SAFE_FOLDER.sub("_", title or "Playlist").strip(" .")
    return name[:100] or "Playlist"


def start(playlist, base_folder):
    available = [vid for vid in playlist.get("order", [])
                 if playlist["videos"].get(vid, {}).get("status") == "available"]
    if not available:
        raise ValueError("There are no available videos to save in this playlist.")
    target = Path(base_folder).expanduser() / folder_name(playlist.get("title"))
    target.mkdir(parents=True, exist_ok=True)

    job_id = uuid.uuid4().hex[:12]
    job = JOBS[job_id] = {"id": job_id, "playlist": playlist["id"], "folder": str(target),
                          "total": len(available), "done": 0, "skipped": 0, "failed": [],
                          "current": None, "percent": None, "state": "running", "started": time.time()}
    batch = store.DATA_DIR / f"batch-{job_id}.txt"
    batch.parent.mkdir(parents=True, exist_ok=True)
    batch.write_text("\n".join(f"https://www.youtube.com/watch?v={v}" for v in available), encoding="utf-8")

    has_ffmpeg = shutil.which("ffmpeg") is not None
    args = ["--ignore-config", "--no-colors", "--newline", "--ignore-errors",
            "-P", str(target), "-o", OUTPUT, "--trim-filenames", "180",
            "--write-info-json", "--write-thumbnail",
            "--download-archive", str(store.DATA_DIR / "downloaded.txt"),
            "--progress-template", "download:KEEPSAKE_PROGRESS %(info.id)s %(progress._percent_str)s",
            "--print", "before_dl:KEEPSAKE_START %(id)s %(title)s",
            "--print", "after_move:KEEPSAKE_DONE %(id)s",
            "--no-simulate", "--progress", "-a", str(batch)]
    if has_ffmpeg:
        # best quality: separate video and audio, merged into one mp4 (copied, not re-encoded)
        args = ["-f", "bv*+ba/b", "--merge-output-format", "mp4", "--convert-thumbnails", "jpg"] + args
    else:
        args = ["-f", "b"] + args  # best single file that doesn't need merging

    def run():
        try:
            proc = tools.start_ytdlp(args)
            with proc.stdout:
                for line in proc.stdout:
                    line = line.strip()
                    if line.startswith("KEEPSAKE_START "):
                        parts = line.split(" ", 2)
                        job["current"] = parts[2] if len(parts) > 2 else parts[1]
                        job["percent"] = 0
                    elif line.startswith("KEEPSAKE_PROGRESS "):
                        pct = line.split()[-1].rstrip("%")
                        try:
                            job["percent"] = float(pct)
                        except ValueError:
                            pass
                    elif line.startswith("KEEPSAKE_DONE "):
                        job["done"] += 1
                        job["current"], job["percent"] = None, None
                    elif line.startswith("ERROR:"):
                        job["failed"].append(line[6:].strip()[:300])
            proc.wait()
            # videos that were neither downloaded nor failed were already saved earlier
            job["skipped"] = max(0, job["total"] - job["done"] - len(job["failed"]))
            job["state"] = "finished"
        except Exception as err:  # keep the app running whatever happens
            job["state"] = "failed"
            job["failed"].append(str(err))
        finally:
            job["current"], job["percent"] = None, None
            job["finished"] = time.time()
            batch.unlink(missing_ok=True)

    threading.Thread(target=run, daemon=True).start()
    return job


def get(job_id):
    return JOBS.get(job_id)
