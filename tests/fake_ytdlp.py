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
    list_id = url.split("list=")[-1]
    if list_id not in state["playlists"]:
        print(f"ERROR: [youtube:tab] {list_id}: The playlist does not exist.", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(state["playlists"][list_id]))
    sys.exit(0)

if "-a" in args:
    folder = Path(value("-P"))
    archive = Path(value("--download-archive"))
    done = set(archive.read_text().split()) if archive.exists() else set()
    for url in Path(value("-a")).read_text(encoding="utf-8").split():
        vid = url.split("v=")[-1]
        if f"youtube {vid}" in " ".join(f"youtube {d}" for d in done) or vid in done:
            continue
        if vid in state.get("fail_downloads", []):
            print(f"ERROR: [youtube] {vid}: Video unavailable. This video is not available", flush=True)
            continue
        title = state.get("titles", {}).get(vid, vid)
        print(f"KEEPSAKE_START {vid} {title}", flush=True)
        for pct in ("10.0%", "55.5%", "100.0%"):
            print(f"KEEPSAKE_PROGRESS {vid} {pct}", flush=True)
            time.sleep(float(os.environ.get("FAKE_YTDLP_DELAY", "0")))
        (folder / f"2013-01-01_Uploader_{title} [{vid}].mp4").write_bytes(b"fake video")
        (folder / f"2013-01-01_Uploader_{title} [{vid}].info.json").write_text("{}")
        with open(archive, "a") as f:
            f.write(f"{vid}\n")
        print(f"KEEPSAKE_DONE {vid}", flush=True)
    sys.exit(0)

print("ERROR: fake yt-dlp got unexpected arguments: " + " ".join(args), file=sys.stderr)
sys.exit(2)
