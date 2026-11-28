"""Reading YouTube playlists with yt-dlp and keeping track of what disappears."""

import datetime
import json
import re
from urllib.parse import parse_qs, urlparse

from . import store, tools

LIST_ID = re.compile(r"^[A-Za-z0-9_-]{10,64}$")
DELETED = "[Deleted video]"
PRIVATE = "[Private video]"
UNAVAILABLE_KINDS = {"private", "needs_auth", "subscriber_only", "premium_only"}


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def playlist_id_from(text):
    """Accept a playlist link (or a video link inside a playlist) or a bare playlist ID."""
    text = text.strip()
    if LIST_ID.match(text) and not text.startswith("http"):
        return text
    try:
        query = parse_qs(urlparse(text).query)
    except ValueError:
        query = {}
    list_id = (query.get("list") or [""])[0]
    if LIST_ID.match(list_id):
        return list_id
    raise ValueError("That doesn't look like a YouTube playlist link. It should contain \"list=\".")


def fetch(playlist_id):
    """Ask yt-dlp for the playlist's current contents (titles only, nothing is downloaded)."""
    url = f"https://www.youtube.com/playlist?list={playlist_id}"
    result = tools.run_ytdlp(["--ignore-config", "--flat-playlist", "--dump-single-json",
                              "--no-warnings", url], timeout=900)
    if result.returncode != 0 or not result.stdout.strip():
        lines = [l for l in result.stderr.splitlines() if l.startswith("ERROR")] or result.stderr.splitlines()[-1:]
        message = lines[-1] if lines else "yt-dlp couldn't read this playlist."
        message = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?([A-Za-z0-9_-]+:\s*)?", "", message)  # drop yt-dlp's technical prefix
        if "does not exist" in message or "unavailable" in message.lower():
            message += " (Private playlists can't be read without signing in.)"
        raise RuntimeError(message)
    return json.loads(result.stdout)


def entry_status(entry):
    title = entry.get("title") or ""
    if title == DELETED:
        return "deleted"
    if title == PRIVATE:
        return "private"
    if entry.get("availability") in UNAVAILABLE_KINDS:
        return "unavailable"
    return "available"


def apply_check(playlist, data):
    """Merge a fresh read of the playlist into what Keepsake already knows.
    Titles are only ever overwritten by a real title, so a video that gets deleted keeps its old one."""
    checked = now()
    first_check = not playlist.get("videos")
    videos = playlist.setdefault("videos", {})
    playlist["title"] = data.get("title") or playlist.get("title") or playlist["id"]
    playlist["channel"] = data.get("channel") or data.get("uploader") or playlist.get("channel")

    seen = []
    for position, entry in enumerate(data.get("entries") or []):
        vid = entry.get("id")
        if not vid or vid in seen:
            continue
        seen.append(vid)
        status = entry_status(entry)
        rec = videos.get(vid)
        if rec is None:
            rec = videos[vid] = {"title": None, "channel": None, "first_seen": checked,
                                 "last_seen_available": None, "new": not first_check}
        else:
            rec["new"] = False
        if status == "available":
            rec["title"] = entry.get("title") or rec["title"]
            rec["channel"] = entry.get("channel") or entry.get("uploader") or rec["channel"]
            rec["duration"] = entry.get("duration") or rec.get("duration")
            rec["last_seen_available"] = checked
        if rec.get("status") not in (None, status) and status != "available":
            rec["changed"] = checked  # when it went missing
        rec["status"] = status
        rec["position"] = position

    # Videos YouTube dropped from the playlist completely: keep them, marked as removed
    for vid, rec in videos.items():
        if vid not in seen and rec.get("status") != "removed":
            rec["status"] = "removed"
            rec["changed"] = checked
            rec["new"] = False

    playlist["order"] = seen + [v for v in playlist.get("order", []) if v not in seen and v in videos] + \
        [v for v in videos if v not in seen and v not in playlist.get("order", [])]
    playlist["last_checked"] = checked
    counts = summary_counts(playlist)
    playlist.setdefault("history", []).append(dict(counts, time=checked))
    playlist["history"] = playlist["history"][-100:]
    return playlist


def summary_counts(playlist):
    counts = {"available": 0, "deleted": 0, "private": 0, "unavailable": 0, "removed": 0, "saved_titles": 0}
    for rec in playlist.get("videos", {}).values():
        counts[rec.get("status", "available")] = counts.get(rec.get("status", "available"), 0) + 1
        if rec.get("status") != "available" and rec.get("title"):
            counts["saved_titles"] += 1
    counts["gone"] = counts["deleted"] + counts["private"] + counts["unavailable"] + counts["removed"]
    return counts


def add(text):
    playlist_id = playlist_id_from(text)
    playlist = store.load_playlist(playlist_id) or {
        "id": playlist_id, "url": f"https://www.youtube.com/playlist?list={playlist_id}", "added": now()}
    return check(playlist_id, playlist)


def check(playlist_id, playlist=None):
    playlist = playlist or store.load_playlist(playlist_id)
    if playlist is None:
        raise KeyError(playlist_id)
    apply_check(playlist, fetch(playlist_id))
    store.save_playlist(playlist)
    return playlist


def summary(playlist):
    return {"id": playlist["id"], "title": playlist.get("title"), "channel": playlist.get("channel"),
            "url": playlist.get("url"), "last_checked": playlist.get("last_checked"),
            "counts": summary_counts(playlist)}


def lookup_links(video_id):
    return {
        "filmot": f"https://filmot.com/video/{video_id}",
        "wayback": f"https://web.archive.org/web/*/https://www.youtube.com/watch?v={video_id}*",
        "wayback_video": f"https://web.archive.org/web/2oe_/http://wayback-fakeurl.archive.org/yt/{video_id}",
    }


def detail(playlist):
    out = summary(playlist)
    videos = playlist.get("videos", {})
    out["videos"] = [dict(videos[v], id=v, url=f"https://www.youtube.com/watch?v={v}", links=lookup_links(v))
                     for v in playlist.get("order", []) if v in videos]
    return out
