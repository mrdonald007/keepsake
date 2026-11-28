"""Tests for Keepsake's core, using the fake yt-dlp. Run from the project folder:
    python -m unittest discover tests
"""

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="keepsake-test-"))
os.environ["KEEPSAKE_DATA"] = str(TMP / "data")
os.environ["FAKE_YTDLP_STATE"] = str(TMP / "state.json")
os.environ["KEEPSAKE_YTDLP"] = f"{sys.executable}|{HERE / 'fake_ytdlp.py'}"
sys.path.insert(0, str(HERE.parent))

from keepsake import checksums, downloads, playlists, store  # noqa: E402

LIST = "PLtest0000000001"


def entry(vid, title, **extra):
    return dict({"id": vid, "title": title, "channel": "Some Channel", "duration": 300}, **extra)


def wait(job):
    for _ in range(200):
        if job["state"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("job didn't finish")


def set_state(entries, fail=(), links=None, titles=None):
    state = {"playlists": {LIST: {"id": LIST, "title": "Saved for later", "channel": "Skippy", "entries": entries}},
             "fail_downloads": list(fail), "titles": dict({e["id"]: e["title"] for e in entries}, **(titles or {})),
             "links": links or {}}
    (TMP / "state.json").write_text(json.dumps(state))


class KeepsakeTests(unittest.TestCase):
    def test_1_link_parsing(self):
        self.assertEqual(playlists.playlist_id_from(f"https://www.youtube.com/playlist?list={LIST}"), LIST)
        self.assertEqual(playlists.playlist_id_from(f"https://youtube.com/watch?v=abc&list={LIST}&index=2"), LIST)
        self.assertEqual(playlists.playlist_id_from(LIST), LIST)
        with self.assertRaises(ValueError):
            playlists.playlist_id_from("https://www.youtube.com/watch?v=abcdefghijk")

    def test_2_titles_survive_deletion(self):
        set_state([entry("vid00000001", "Easy pasta recipe"), entry("vid00000002", "How to fix a squeaky door"),
                   entry("vid00000003", "Sunset timelapse")])
        p = playlists.add(f"https://www.youtube.com/playlist?list={LIST}")
        self.assertEqual(playlists.summary_counts(p)["available"], 3)

        # vid2 gets deleted, vid3 goes private, a new video appears
        set_state([entry("vid00000001", "Easy pasta recipe"), entry("vid00000002", "[Deleted video]"),
                   entry("vid00000003", "[Private video]"), entry("vid00000004", "Morning stretch routine")])
        p = playlists.check(LIST)
        v = p["videos"]
        self.assertEqual(v["vid00000002"]["status"], "deleted")
        self.assertEqual(v["vid00000002"]["title"], "How to fix a squeaky door")        # title kept
        self.assertEqual(v["vid00000003"]["status"], "private")
        self.assertEqual(v["vid00000003"]["title"], "Sunset timelapse")
        self.assertTrue(v["vid00000004"]["new"])

        # YouTube drops the deleted video from the playlist entirely
        set_state([entry("vid00000001", "Easy pasta recipe"), entry("vid00000003", "[Private video]"),
                   entry("vid00000004", "Morning stretch routine")])
        p = playlists.check(LIST)
        self.assertEqual(p["videos"]["vid00000002"]["status"], "removed")
        self.assertEqual(p["videos"]["vid00000002"]["title"], "How to fix a squeaky door")
        self.assertIn("vid00000002", p["order"])                           # still listed
        self.assertFalse(p["videos"]["vid00000004"]["new"])
        counts = playlists.summary_counts(p)
        self.assertEqual((counts["available"], counts["gone"], counts["saved_titles"]), (2, 2, 2))

        # the private video comes back
        set_state([entry("vid00000001", "Easy pasta recipe"), entry("vid00000003", "Sunset timelapse (remastered)"),
                   entry("vid00000004", "Morning stretch routine")])
        p = playlists.check(LIST)
        self.assertEqual(p["videos"]["vid00000003"]["status"], "available")
        self.assertEqual(p["videos"]["vid00000003"]["title"], "Sunset timelapse (remastered)")

    def test_3_unknown_title_when_already_deleted(self):
        other = "PLtest0000000002"
        state = json.loads((TMP / "state.json").read_text())
        state["playlists"][other] = {"id": other, "title": "Old favourites", "entries": [entry("vid00000009", "[Deleted video]")]}
        (TMP / "state.json").write_text(json.dumps(state))
        p = playlists.add(other)
        self.assertEqual(p["videos"]["vid00000009"]["status"], "deleted")
        self.assertIsNone(p["videos"]["vid00000009"]["title"])
        links = playlists.detail(p)["videos"][0]["links"]
        self.assertTrue(links["filmot"].endswith("/video/vid00000009"))

    def test_4_missing_playlist_error(self):
        with self.assertRaises(RuntimeError) as ctx:
            playlists.add("PLdoesnotexist0001")
        self.assertIn("does not exist", str(ctx.exception))

    def test_5_downloads(self):
        set_state([entry("vid00000001", "Easy pasta recipe"), entry("vid00000005", "Travel vlog"),
                   entry("vid00000006", "Guitar lesson")], fail=["vid00000005"])
        p = playlists.check(LIST)
        folder = TMP / "videos"
        job = downloads.start_playlist(p, folder)
        for _ in range(100):
            if job["state"] != "running":
                break
            time.sleep(0.05)
        self.assertEqual(job["state"], "finished")
        self.assertEqual(job["done"], 2)
        self.assertEqual(len(job["failed"]), 1)
        saved = list(Path(job["folder"]).glob("*.mp4"))
        self.assertEqual(len(saved), 2)
        self.assertEqual(Path(job["folder"]).name, "Saved for later")

        # second run: everything that succeeded is skipped
        job2 = downloads.start_playlist(p, folder)
        for _ in range(100):
            if job2["state"] != "running":
                break
            time.sleep(0.05)
        self.assertEqual((job2["done"], job2["skipped"], len(job2["failed"])), (0, 2, 1))

        # every saved video got a checksum
        sums = checksums.read(Path(job["folder"]) / "SHA256SUMS.txt")
        self.assertEqual(sorted(sums), sorted(p.name for p in saved))

    def test_8_save_any_link_with_naming(self):
        channel = "https://example.com/@somechannel/videos"
        set_state([], links={channel: {"title": "Some channel", "entries": ["chv00000001", "chv00000002"]}},
                  titles={"chv00000001": "First upload", "chv00000002": "Second upload"})
        folder = TMP / "links"
        job = wait(downloads.start_link(channel, folder, "uploader"))
        self.assertEqual((job["state"], job["total"], job["done"]), ("finished", 2, 2))
        saved = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*.mp4"))
        self.assertEqual(saved, ["Uploader/2013-01-01_Uploader_First upload [chv00000001].mp4",
                                 "Uploader/2013-01-01_Uploader_Second upload [chv00000002].mp4"])
        self.assertEqual(sorted(checksums.read(folder / "SHA256SUMS.txt")), saved)
        with self.assertRaises(ValueError):
            downloads.start_link("not a link", folder)
        bad = wait(downloads.start_link("https://example.com/nothing-here", folder))
        self.assertTrue(bad["failed"])

    def test_9_check_archive_finds_damage(self):
        folder = TMP / "links"
        report = wait(checksums.start_verify(folder))
        self.assertEqual((report["ok"], report["damaged"], report["missing"]), (2, [], []))
        first, second = sorted(folder.rglob("*.mp4"))
        first.write_bytes(b"damaged!")
        second.unlink()
        report = wait(checksums.start_verify(folder))
        self.assertEqual(report["ok"], 0)
        self.assertEqual(len(report["damaged"]), 1)
        self.assertEqual(len(report["missing"]), 1)
        # both can be saved again: they're off the "already saved" list
        archive = (store.DATA_DIR / "downloaded.txt").read_text()
        self.assertNotIn("chv00000001", archive)
        self.assertNotIn("chv00000002", archive)
        self.assertIn("vid00000001", archive)
        with self.assertRaises(ValueError):
            checksums.start_verify(TMP / "data")  # no checksums there

    def test_6_right_ytdlp_for_each_system(self):
        from keepsake import tools
        self.assertEqual(tools.ytdlp_asset("win32", "AMD64"), "yt-dlp.exe")
        self.assertEqual(tools.ytdlp_asset("win32", "ARM64"), "yt-dlp_arm64.exe")
        self.assertEqual(tools.ytdlp_asset("darwin", "arm64"), "yt-dlp_macos")
        self.assertEqual(tools.ytdlp_asset("darwin", "x86_64"), "yt-dlp_macos")
        self.assertEqual(tools.ytdlp_asset("linux", "x86_64"), "yt-dlp_linux")
        self.assertEqual(tools.ytdlp_asset("linux", "aarch64"), "yt-dlp_linux_aarch64")

    def test_7_unsafe_ids_rejected(self):
        with self.assertRaises(ValueError):
            store.playlist_path("../../etc/passwd")


if __name__ == "__main__":
    unittest.main()
