"""The free tools Keepsake runs: yt-dlp (downloads), ffmpeg (best quality, audio) and Deno (needed by yt-dlp for YouTube).
Keepsake downloads its own copies into its data folder, so nothing has to be installed by hand."""

import os
import platform
import shutil
import ssl
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import uuid
import zipfile
from .store import DATA_DIR

IS_WINDOWS = sys.platform == "win32"
YTDLP_NAME = "yt-dlp.exe" if IS_WINDOWS else "yt-dlp"  # name of Keepsake's own copy


def ytdlp_asset(system=None, machine=None):
    """The standalone yt-dlp build for this computer (no Python needed)."""
    system = system or sys.platform
    machine = (machine or platform.machine()).lower()
    if system == "win32":
        return "yt-dlp_arm64.exe" if machine in ("arm64", "aarch64") else "yt-dlp.exe"
    if system == "darwin":
        return "yt-dlp_macos"  # runs on both Apple Silicon and Intel Macs
    if machine in ("aarch64", "arm64"):
        return "yt-dlp_linux_aarch64"
    return "yt-dlp_linux"


# Hide the console window yt-dlp would otherwise open on Windows
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}


TOOLS_DIR = DATA_DIR / "tools"  # Keepsake's own copies of yt-dlp, ffmpeg and Deno
EXE = ".exe" if IS_WINDOWS else ""
JOBS = {}
_setup_lock = threading.Lock()


def tool_sources(system=None, machine=None):
    """Where to get each tool for this computer: {tool: [(url, files to take out of it)]}.
    A file list of None means the download is the program itself."""
    system = system or sys.platform
    arm = (machine or platform.machine()).lower() in ("arm64", "aarch64")
    gh = "https://github.com"
    ffbuilds = f"{gh}/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-"
    deno = f"{gh}/denoland/deno/releases/latest/download/deno-"
    if system == "win32":
        ffmpeg = [(ffbuilds + ("winarm64" if arm else "win64") + "-gpl.zip", ["ffmpeg.exe", "ffprobe.exe"])]
        deno_url = deno + ("aarch64" if arm else "x86_64") + "-pc-windows-msvc.zip"
    elif system == "darwin":
        riedl = "https://ffmpeg.martin-riedl.de/redirect/latest/macos/" + ("arm64" if arm else "amd64") + "/release/"
        ffmpeg = [(riedl + "ffmpeg.zip", ["ffmpeg"]), (riedl + "ffprobe.zip", ["ffprobe"])]
        deno_url = deno + ("aarch64" if arm else "x86_64") + "-apple-darwin.zip"
    else:
        ffmpeg = [(ffbuilds + ("linuxarm64" if arm else "linux64") + "-gpl.tar.xz", ["ffmpeg", "ffprobe"])]
        deno_url = deno + ("aarch64" if arm else "x86_64") + "-unknown-linux-gnu.zip"
    return {
        "yt-dlp": [(f"{gh}/yt-dlp/yt-dlp/releases/latest/download/{ytdlp_asset(system, machine)}", None)],
        "ffmpeg": ffmpeg,
        "deno": [(deno_url, ["deno" + (".exe" if system == "win32" else "")])],
    }


def find(name):
    """Keepsake's own copy of a tool, or else the one installed on the computer."""
    own = TOOLS_DIR / (name + EXE)
    if own.exists():
        return str(own)
    if name == "yt-dlp" and (DATA_DIR / YTDLP_NAME).exists():  # where version 1.0 kept it
        return str(DATA_DIR / YTDLP_NAME)
    return shutil.which(name)


def tool_env():
    """Let yt-dlp find Keepsake's own ffmpeg and Deno."""
    env = dict(os.environ)
    env["PATH"] = str(TOOLS_DIR) + os.pathsep + env.get("PATH", "")
    return env


def ytdlp_command():
    """The yt-dlp to run, as a list (so a script can be used in tests)."""
    override = os.environ.get("KEEPSAKE_YTDLP")
    if override:
        return override.split("|")
    found = find("yt-dlp")
    return [found] if found else None


_version_cache = {}


def ytdlp_version():
    """yt-dlp's version. Remembered until the program file changes, because asking can take
    several seconds (especially the first time on a Mac)."""
    cmd = ytdlp_command()
    if not cmd:
        return None
    try:
        key = (tuple(cmd), os.path.getmtime(cmd[-1]))
    except OSError:
        key = (tuple(cmd), None)
    if key in _version_cache:
        return _version_cache[key]
    try:
        out = subprocess.run(cmd + ["--version"], capture_output=True, text=True, timeout=60, **NO_WINDOW)
        version = out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        version = None
    if version:
        _version_cache[key] = version
    return version


def status():
    cmd = ytdlp_command()
    found = {"ytdlp": cmd is not None, "ffmpeg": find("ffmpeg") is not None, "deno": find("deno") is not None}
    return {
        "ytdlp": {"found": found["ytdlp"], "version": ytdlp_version(),
                  "own_copy": bool(cmd) and str(DATA_DIR) in cmd[0]},
        "ffmpeg": found["ffmpeg"],
        "deno": found["deno"],
        "ready": all(found.values()),
    }


def _ssl_context():
    """Trusted certificates for secure downloads. The packaged app can't always find the
    computer's own (a known problem on macOS), so use the bundled certifi list or a known location."""
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        for path in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt"):
            if os.path.exists(path):
                ctx.load_verify_locations(path)
                break
    return ctx


def _download(url, target, job):
    """Download a file, showing progress in the job."""
    req = urllib.request.Request(url, headers={"User-Agent": "Keepsake"})
    with urllib.request.urlopen(req, timeout=120, context=_ssl_context()) as r, open(target, "wb") as f:
        size = int(r.headers.get("Content-Length") or 0)
        got = 0
        while True:
            block = r.read(1024 * 1024)
            if not block:
                break
            f.write(block)
            got += len(block)
            job["percent"] = got / size * 100 if size else None
            job["mb"] = round(got / 1e6)


def extract(archive, names, dest):
    """Take the named programs out of a .zip or .tar.xz, wherever they sit inside it."""
    wanted = set(names)
    found = set()
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                base = info.filename.rsplit("/", 1)[-1]
                if base in wanted and not info.is_dir():
                    with z.open(info) as src, open(dest / base, "wb") as out:
                        shutil.copyfileobj(src, out)
                    found.add(base)
    else:
        with tarfile.open(archive) as t:
            for member in t:
                base = member.name.rsplit("/", 1)[-1]
                if base in wanted and member.isfile():
                    with t.extractfile(member) as src, open(dest / base, "wb") as out:
                        shutil.copyfileobj(src, out)
                    found.add(base)
    missing = wanted - found
    if missing:
        raise RuntimeError("The download didn't contain " + ", ".join(sorted(missing)) + ".")
    for name in found:
        if not IS_WINDOWS:
            (dest / name).chmod(0o755)


def install(name, job):
    """Download one tool into Keepsake's tools folder."""
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    for url, files in tool_sources()[name]:
        part = TOOLS_DIR / ("download-" + url.rsplit("/", 1)[-1] + ".part")
        try:
            _download(url, part, job)
            if files is None:
                target = TOOLS_DIR / (name + EXE)
                part.replace(target)
                if not IS_WINDOWS:
                    target.chmod(0o755)
            else:
                extract(part, files, TOOLS_DIR)
        finally:
            part.unlink(missing_ok=True)


def start_setup():
    """Download whatever is missing of yt-dlp, ffmpeg and Deno, one after the other."""
    with _setup_lock:  # a second click while setting up joins the same setup
        for job in JOBS.values():
            if job["state"] == "running":
                return job
        todo = [name for name in ("yt-dlp", "ffmpeg", "deno")
                if not (ytdlp_command() if name == "yt-dlp" else find(name))]
        job_id = uuid.uuid4().hex[:12]
        job = JOBS[job_id] = {"id": job_id, "kind": "setup", "tools": todo, "done": [], "current": None,
                              "percent": None, "mb": 0, "failed": [], "state": "running", "started": time.time()}

    def run():
        for name in todo:
            job["current"], job["percent"], job["mb"] = name, 0, 0
            try:
                install(name, job)
                job["done"].append(name)
            except Exception as err:  # carry on with the other tools
                job["failed"].append(f"{name}: {err}")
        job["current"] = None
        job["state"] = "finished" if not job["failed"] else "failed"
        job["finished"] = time.time()

    threading.Thread(target=run, daemon=True).start()
    return job


def get(job_id):
    return JOBS.get(job_id)


def run_ytdlp(args, timeout=600):
    cmd = ytdlp_command()
    if not cmd:
        raise RuntimeError("Keepsake isn't set up yet. Click Set up first.")
    return subprocess.run(cmd + args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=tool_env(), **NO_WINDOW)


def start_ytdlp(args):
    """Start yt-dlp in the background and stream its output line by line."""
    cmd = ytdlp_command()
    if not cmd:
        raise RuntimeError("Keepsake isn't set up yet. Click Set up first.")
    return subprocess.Popen(cmd + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", bufsize=1, env=tool_env(), **NO_WINDOW)


def open_folder(path):
    path = str(path)
    if IS_WINDOWS:
        os.startfile(path)  # noqa: only exists on Windows
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])
