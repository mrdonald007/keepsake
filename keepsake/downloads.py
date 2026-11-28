"""Saving videos with yt-dlp in the background.

One entry point, start_save(): a YouTube playlist link is downloaded *and* remembered
(so deleted videos keep their titles); any other link (a video, a channel, another site)
is saved once.
"""

import json
import queue
import re
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import checksums, playlists, store, tools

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

QUALITY = {
    "best": "Best quality",
    "2160": "Up to 4K",
    "1080": "Up to 1080p",
    "720": "Up to 720p",
    "480": "Up to 480p",
    "audio": "Audio only (MP3)",
}
DEFAULT_QUALITY = "best"


def folder_name(title):
    name = SAFE_FOLDER.sub("_", title or "Playlist").strip(" .")
    return name[:100] or "Playlist"


def playlist_id_of(url):
    """The playlist ID if this is a link to a YouTube playlist itself (not a video playing inside one)."""
    parts = urlparse(url)
    host = parts.netloc.lower()
    if not (host.endswith("youtube.com") or host.endswith("youtu.be")):
        return None
    query = parse_qs(parts.query)
    if "list" in query and "v" not in query and not host.endswith("youtu.be"):
        return query["list"][0]
    return None


def is_video_in_playlist(url):
    query = parse_qs(urlparse(url).query)
    return "list" in query and ("v" in query or "youtu.be" in urlparse(url).netloc)


def format_args(quality, has_ffmpeg):
    quality = quality if quality in QUALITY else DEFAULT_QUALITY
    if quality == "audio":
        if has_ffmpeg:
            return ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", "0", "--convert-thumbnails", "jpg"]
        return ["-f", "ba/b"]  # the original audio file, as no converting is possible
    limit = "" if quality == "best" else f"[height<={quality}]"
    if has_ffmpeg:
        # separate best video and audio, merged into one mp4 (copied, not re-encoded)
        return ["-f", f"bv*{limit}+ba/b{limit}/b", "--merge-output-format", "mp4", "--convert-thumbnails", "jpg"]
    return ["-f", f"b{limit}/b"]  # best single file that doesn't need merging


def archive_file(quality):
    # Audio and video are remembered separately, so saving a song's audio doesn't block saving its video
    return store.DATA_DIR / ("downloaded-audio.txt" if quality == "audio" else "downloaded.txt")


def _ytdlp_args(target, naming, quality):
    template = NAMING.get(naming, NAMING[DEFAULT_NAMING])["template"]
    return format_args(quality, tools.find("ffmpeg") is not None) + [
        "--ignore-config", "--no-colors", "--newline", "--ignore-errors",
        "-P", str(target), "-o", template, "--trim-filenames", "180",
        "--write-info-json", "--write-thumbnail",
        "--download-archive", str(archive_file(quality)),
        "--progress-template", "download:KEEPSAKE_PROGRESS %(info.id)s %(progress._percent_str)s",
        "--print", "before_dl:KEEPSAKE_START %(id)s %(title)s",
        "--print", "after_move:KEEPSAKE_DONE %(id)s %(filepath)s",
        "--no-simulate", "--progress"]


def busy():
    return any(j["state"] == "running" for j in JOBS.values())


def _run(job, prepare):
    """Run yt-dlp in the background, follow its progress, and record a checksum for every
    finished video. prepare() runs first (in the background too) and returns
    (yt-dlp arguments, folder for the checksum file, clean-up function or None)."""
    to_hash = queue.Queue()

    def hasher():  # separate thread, so hashing big files never holds up yt-dlp
        while True:
            item = to_hash.get()
            if item is None:
                return
            folder, path = item
            try:
                checksums.add(folder, Path(path))
            except (OSError, ValueError) as err:
                job["failed"].append(f"Couldn't record a checksum for {Path(path).name}: {err}")

    def run():
        hash_thread = threading.Thread(target=hasher, daemon=True)
        hash_thread.start()
        cleanup = None
        try:
            args, sums_folder, cleanup = prepare()
            if args is None:
                job["state"] = "finished"
                return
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
                            to_hash.put((sums_folder, parts[2]))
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
            if cleanup:
                cleanup()

    threading.Thread(target=run, daemon=True).start()
    return job


def start_save(url, base_folder, naming=DEFAULT_NAMING, quality=DEFAULT_QUALITY):
    """Save whatever a link points to. Returns the job, which runs in the background."""
    url = (url or "").strip()
    if re.match(r"^(PL|UU|OL|FL)[A-Za-z0-9_-]{10,}$", url):  # a bare playlist ID
        url = f"https://www.youtube.com/playlist?list={url}"
    if not re.match(r"^https?://\S+$", url):
        raise ValueError("Paste a full link, starting with https://")
    if busy():
        raise ValueError("Wait for the current download to finish first.")
    if not tools.ytdlp_command():
        raise RuntimeError("Keepsake isn't set up yet. Click Set up first.")
    base = Path(base_folder).expanduser()
    base.mkdir(parents=True, exist_ok=True)
    store.DATA_DIR.mkdir(parents=True, exist_ok=True)  # yt-dlp keeps its "already saved" list here

    job_id = uuid.uuid4().hex[:12]
    job = JOBS[job_id] = {"id": job_id, "kind": "save", "url": url, "folder": str(base), "total": None,
                          "done": 0, "skipped": 0, "failed": [], "current": "Looking at the link...",
                          "percent": None, "state": "running", "started": time.time(), "quality": quality}
    list_id = playlist_id_of(url)

    def prepare_playlist():
        # Remember the playlist (and any titles of videos that disappeared), then save what's online
        playlist = playlists.add(list_id)
        job["playlist"] = playlist["id"]
        job["title"] = playlist.get("title")
        available = [v for v in playlist.get("order", [])
                     if playlist["videos"].get(v, {}).get("status") == "available"]
        job["total"] = len(available)
        job["current"] = None
        target = base / folder_name(playlist.get("title"))
        job["folder"] = str(target)
        if not available:
            return None, None, None
        target.mkdir(parents=True, exist_ok=True)
        batch = store.DATA_DIR / f"batch-{job_id}.txt"
        batch.write_text("\n".join(f"https://www.youtube.com/watch?v={v}" for v in available), encoding="utf-8")
        args = _ytdlp_args(target, naming, quality) + ["-a", str(batch)]
        return args, target, lambda: batch.unlink(missing_ok=True)

    def prepare_link():
        # Ask yt-dlp what the link holds: one video, or many (a channel, a playlist on another site)
        single = ["--no-playlist"] if is_video_in_playlist(url) else []
        result = tools.run_ytdlp(["--ignore-config", "--flat-playlist", "--dump-single-json",
                                  "--no-warnings"] + single + [url], timeout=900)
        if result.returncode != 0 or not result.stdout.strip():
            errors = [l for l in result.stderr.splitlines() if l.startswith("ERROR")] or ["yt-dlp couldn't open this link."]
            raise RuntimeError(re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?", "", errors[-1]))
        info = json.loads(result.stdout)
        job["title"] = info.get("title")
        entries = info.get("entries")
        job["total"] = len(list(entries)) if entries is not None else 1
        job["current"] = None
        return _ytdlp_args(base, naming, quality) + single + [url], base, None

    return _run(job, prepare_playlist if list_id else prepare_link)


def get(job_id):
    return JOBS.get(job_id)
