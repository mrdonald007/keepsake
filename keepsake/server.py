"""A small web server that only listens on this computer and serves Keepsake's screen."""

import json
import mimetypes
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import checksums, __version__, downloads, playlists, store, tools

STATIC = Path(__file__).resolve().parent / "static"
TOKEN = secrets.token_urlsafe(24)
ROUTE = re.compile(r"^/api/playlists/([A-Za-z0-9_-]{2,64})(?:/(check|download))?$")


class Handler(BaseHTTPRequestHandler):
    server_version = "Keepsake"

    def log_message(self, *args):  # keep the console quiet
        pass

    # --- helpers -------------------------------------------------------
    def _allowed_host(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _authorised(self):
        return self._allowed_host() and secrets.compare_digest(self.headers.get("X-Keepsake-Token", ""), TOKEN)

    def _send(self, code, body, content_type="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' https://i.ytimg.com data:; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _error(self, code, message):
        self._send(code, {"error": message})

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > 100_000:
            raise ValueError("Request too large")
        return json.loads(self.rfile.read(length) or b"{}")

    # --- routes --------------------------------------------------------
    def do_GET(self):
        if not self._allowed_host():
            return self._error(403, "Forbidden")
        path = self.path.split("?")[0]
        if not path.startswith("/api/"):
            return self._static(path)
        if not self._authorised():
            return self._error(403, "Forbidden")
        if path == "/api/state":
            return self._send(200, {
                "version": __version__, "tools": tools.status(), "settings": store.load_settings(),
                "naming": {k: {"label": v["label"], "example": v["example"]} for k, v in downloads.NAMING.items()},
                "playlists": [playlists.summary(p) for p in store.all_playlists()],
            })
        m = ROUTE.match(path)
        if m and not m.group(2):
            playlist = store.load_playlist(m.group(1))
            return self._send(200, playlists.detail(playlist)) if playlist else self._error(404, "Playlist not found")
        if path.startswith("/api/jobs/"):
            job_id = path.rsplit("/", 1)[-1]
            job = downloads.get(job_id) or checksums.get(job_id)
            return self._send(200, job) if job else self._error(404, "Job not found")
        self._error(404, "Not found")

    def do_POST(self):
        if not self._authorised():
            return self._error(403, "Forbidden")
        path = self.path.split("?")[0]
        try:
            body = self._body()
            if path == "/api/playlists":
                return self._send(200, playlists.detail(playlists.add(body.get("url", ""))))
            if path == "/api/tools/ytdlp/install":
                return self._send(200, {"version": tools.install_ytdlp()})
            if path == "/api/tools/ytdlp/update":
                return self._send(200, {"message": " ".join(tools.update_ytdlp())})
            if path == "/api/settings":
                settings = store.load_settings()
                folder = str(body.get("download_dir", "")).strip()
                if folder:
                    settings["download_dir"] = folder
                if body.get("naming") in downloads.NAMING:
                    settings["naming"] = body["naming"]
                store.save_settings(settings)
                return self._send(200, settings)
            if path == "/api/save-link":
                settings = store.load_settings()
                folder = str(body.get("folder") or settings["download_dir"])
                naming = body.get("naming") or settings.get("naming")
                return self._send(200, downloads.start_link(body.get("url", ""), folder, naming))
            if path == "/api/verify":
                folder = str(body.get("folder") or store.load_settings()["download_dir"])
                return self._send(200, checksums.start_verify(folder))
            if path == "/api/open-folder":
                folder = Path(str(body.get("folder", "")))
                if not folder.is_dir():
                    return self._error(400, "That folder doesn't exist (yet).")
                tools.open_folder(folder)
                return self._send(200, {"ok": True})
            m = ROUTE.match(path)
            if m and m.group(2) == "check":
                return self._send(200, playlists.detail(playlists.check(m.group(1))))
            if m and m.group(2) == "download":
                playlist = store.load_playlist(m.group(1))
                if not playlist:
                    return self._error(404, "Playlist not found")
                settings = store.load_settings()
                folder = str(body.get("folder") or settings["download_dir"])
                naming = body.get("naming") or settings.get("naming")
                return self._send(200, downloads.start_playlist(playlist, folder, naming))
            self._error(404, "Not found")
        except KeyError:
            self._error(404, "Playlist not found")
        except (ValueError, RuntimeError, OSError) as err:
            self._error(400, str(err))
        except Exception as err:  # never crash the app over one request
            self._error(500, f"Something went wrong: {err}")

    def do_DELETE(self):
        if not self._authorised():
            return self._error(403, "Forbidden")
        m = ROUTE.match(self.path.split("?")[0])
        if m and not m.group(2):
            store.delete_playlist(m.group(1))
            return self._send(200, {"ok": True})
        self._error(404, "Not found")

    def _static(self, path):
        name = "index.html" if path in ("", "/") else path.lstrip("/")
        file = (STATIC / name).resolve()
        if STATIC.resolve() not in file.parents or not file.is_file():
            return self._error(404, "Not found")
        ctype = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
            ctype += "; charset=utf-8"
        self._send(200, file.read_bytes(), ctype)


def make_server(port=0):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
