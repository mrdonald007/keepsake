"""Where Keepsake keeps its data: one JSON file per playlist, in a folder on your own computer."""

import json
import os
import re
import sys
from pathlib import Path


def _data_dir():
    override = os.environ.get("KEEPSAKE_DATA")
    if override:
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home())) / "Keepsake"
    return Path.home() / ".keepsake"


DATA_DIR = _data_dir()
PLAYLIST_DIR = DATA_DIR / "playlists"
SETTINGS_FILE = DATA_DIR / "settings.json"
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{2,64}$")


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    tmp.replace(path)  # never leave a half-written file behind


def playlist_path(playlist_id):
    if not SAFE_ID.match(playlist_id):
        raise ValueError("Invalid playlist ID")
    return PLAYLIST_DIR / f"{playlist_id}.json"


def load_playlist(playlist_id):
    return _read(playlist_path(playlist_id), None)


def save_playlist(playlist):
    _write(playlist_path(playlist["id"]), playlist)


def delete_playlist(playlist_id):
    path = playlist_path(playlist_id)
    if path.exists():
        path.unlink()


def all_playlists():
    if not PLAYLIST_DIR.exists():
        return []
    items = [_read(p, None) for p in sorted(PLAYLIST_DIR.glob("*.json"))]
    return [p for p in items if p]


def load_settings():
    default_dir = Path.home() / "Videos" / "Keepsake"
    settings = {"download_dir": str(default_dir), "naming": "simple", "quality": "best"}
    settings.update(_read(SETTINGS_FILE, {}))
    return settings


def save_settings(settings):
    _write(SETTINGS_FILE, settings)
