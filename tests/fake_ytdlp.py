"""A stand-in for yt-dlp used by the tests. It answers the commands Keepsake uses,
reading playlist contents from the JSON file in the FAKE_YTDLP_STATE environment variable."""

import json
import os
import sys
import time
from pathlib import Path

args = sys.argv[1:]

if "--version" in args:
    print("2026.11.01")
    sys.exit(0)
if "-U" in args:
    print("Latest version: 2026.11.01, Current version: 2026.11.01")
    print("yt-dlp is up to date (2026.11.01)")
    sys.exit(0)

state = json.loads(Path(os.environ["FAKE_YTDLP_STATE"]).read_text(encoding="utf-8"))


def value(flag):
    return args[args.index(flag) + 1] if flag in args else None


if "--flat-playlist" in args:
    url = args[-1]
    if url in state.get("links", {}):  # any other link: a single video, or a channel with several
        link = state["links"][url]
        if "entries" in link:
            print(json.dumps({"id": "channel", "title": link.get("title"), "entries": [{"id": v} for v in link["entries"]]}))
        else:
            print(json.dumps({"id": link["id"], "title": link.get("title")}))
        sys.exit(0)
    list_id = url.split("list=")[-1]
    if list_id not in state["playlists"]:
        print(f"ERROR: [youtube:tab] {list_id}: The playlist does not exist.", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(state["playlists"][list_id]))
    sys.exit(0)

if "-P" in args:
    folder = Path(value("-P"))
    template = value("-o")
    archive = Path(value("--download-archive"))
    done = set(archive.read_text().split()) if archive.exists() else set()
    if "-a" in args:
        ids = [url.split("v=")[-1] for url in Path(value("-a")).read_text(encoding="utf-8").split()]
    else:
        link = state.get("links", {}).get(args[-1])
        if link is None:
            print(f"ERROR: Unsupported URL: {args[-1]}", flush=True)
            sys.exit(1)
        ids = link.get("entries") or [link["id"]]
    # where the naming option puts files: a folder per uploader, per year, or none
    sub = "Uploader/" if template.startswith("%(uploader") else "2013/" if template.startswith("%(upload_date>%Y|") else ""
    for vid in ids:
        if vid in done:
            continue
        if vid in state.get("fail_downloads", []):
            print(f"ERROR: [youtube] {vid}: Video unavailable. This video is not available", flush=True)
            continue
        title = state.get("titles", {}).get(vid, vid)
        print(f"KEEPSAKE_START {vid} {title}", flush=True)
        for pct in ("10.0%", "55.5%", "100.0%"):
            print(f"KEEPSAKE_PROGRESS {vid} {pct}", flush=True)
            time.sleep(float(os.environ.get("FAKE_YTDLP_DELAY", "0")))
        ext = "mp3" if "-x" in args else "mp4"
        video = folder / f"{sub}2013-01-01_Uploader_{title} [{vid}].{ext}"
        video.parent.mkdir(parents=True, exist_ok=True)
        video.write_bytes(f"fake video {vid}".encode())
        video.with_suffix(".info.json").write_text("{}")
        with open(archive, "a") as f:
            f.write(f"{vid}\n")
        print(f"KEEPSAKE_DONE {vid} {video}", flush=True)
    sys.exit(0)

print("ERROR: fake yt-dlp got unexpected arguments: " + " ".join(args), file=sys.stderr)
sys.exit(2)
