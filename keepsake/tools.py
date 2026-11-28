"""Finding and running the outside tools Keepsake uses: yt-dlp (required), ffmpeg and Deno (recommended)."""

import os
import platform
import shutil
import ssl
import subprocess
import sys
import urllib.request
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


YTDLP_DOWNLOAD = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/" + ytdlp_asset()

# Hide the console window yt-dlp would otherwise open on Windows
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}


def ytdlp_command():
    """The yt-dlp to run, as a list (so a script can be used in tests).
    Order: KEEPSAKE_YTDLP setting, Keepsake's own copy, then yt-dlp on PATH."""
    override = os.environ.get("KEEPSAKE_YTDLP")
    if override:
        return override.split("|")
    own = DATA_DIR / YTDLP_NAME
    if own.exists():
        return [str(own)]
    found = shutil.which("yt-dlp")
    return [found] if found else None


def ytdlp_version():
    cmd = ytdlp_command()
    if not cmd:
        return None
    try:
        out = subprocess.run(cmd + ["--version"], capture_output=True, text=True, timeout=30, **NO_WINDOW)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def status():
    cmd = ytdlp_command()
    return {
        "ytdlp": {"found": cmd is not None, "version": ytdlp_version(), "own_copy": bool(cmd) and cmd[0] == str(DATA_DIR / YTDLP_NAME)},
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "deno": shutil.which("deno") is not None,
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


def install_ytdlp():
    """Download the official yt-dlp into Keepsake's data folder."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    target = DATA_DIR / YTDLP_NAME
    tmp = target.with_suffix(".part")
    with urllib.request.urlopen(YTDLP_DOWNLOAD, timeout=120, context=_ssl_context()) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    tmp.replace(target)
    if not IS_WINDOWS:
        target.chmod(0o755)
    return ytdlp_version()


def update_ytdlp():
    """Ask yt-dlp to update itself. Returns yt-dlp's own message."""
    cmd = ytdlp_command()
    if not cmd:
        raise RuntimeError("yt-dlp isn't installed yet.")
    out = subprocess.run(cmd + ["-U"], capture_output=True, text=True, timeout=300, **NO_WINDOW)
    return (out.stdout + out.stderr).strip().splitlines()[-1:] or ["Done."]


def run_ytdlp(args, timeout=600):
    cmd = ytdlp_command()
    if not cmd:
        raise RuntimeError("yt-dlp isn't installed yet. Use the Get yt-dlp button first.")
    return subprocess.run(cmd + args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, **NO_WINDOW)


def start_ytdlp(args):
    """Start yt-dlp in the background and stream its output line by line."""
    cmd = ytdlp_command()
    if not cmd:
        raise RuntimeError("yt-dlp isn't installed yet. Use the Get yt-dlp button first.")
    return subprocess.Popen(cmd + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", bufsize=1, **NO_WINDOW)


def open_folder(path):
    path = str(path)
    if IS_WINDOWS:
        os.startfile(path)  # noqa: only exists on Windows
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])
