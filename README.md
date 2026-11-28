<p align="center">
  <img src="docs/logo.png" width="100" alt="Keepsake logo">
</p>

<h1 align="center">Keepsake</h1>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-2ea44f" alt="license: MIT">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-0078d4" alt="platform: Windows, macOS, Linux">
  <img src="https://img.shields.io/badge/powered%20by-yt--dlp-f59e0b" alt="powered by yt-dlp">
</p>

<p align="center"><b>Never lose track of the videos in your YouTube playlists, and keep the ones you save safe.</b></p>

![Keepsake](docs/screenshot.png)

## What is Keepsake?

Old playlists fill up with **"Deleted video"** and **"Private video"**, with no clue what those videos were. Add a playlist to Keepsake and it remembers every video in it. When a video disappears later, you still see its title, can look for copies in web archives, and can save everything that's still online to your computer.

It also saves any other video, channel or playlist link, and checks your saved videos for damage over time.

Everything stays on your computer: no account, no sign-in, no cloud.

## Features

- **Remembers titles** of videos that get deleted, go private or vanish from the playlist.
- **Shows what changed** since the last check, including new videos.
- **Finds copies** with one click on [Filmot](https://filmot.com) and the [Wayback Machine](https://web.archive.org).
- **Saves what's still online** in the best quality, with details and thumbnails, never twice.
- **Saves any link**: a video, channel or playlist on YouTube or [any site yt-dlp supports](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md).
- **Arranges files your way**: all in one folder, a folder per uploader, or a folder per year.
- **Checks your archive**: records a fingerprint of every saved video (`SHA256SUMS.txt`) and finds damaged or missing files later.
- Light and dark mode.

## Download and start

Get the file for your computer from the [latest release](../../releases/latest):

| Computer | File | How to start |
|---|---|---|
| Windows | `Keepsake-Windows.exe` | Double-click it. If Windows warns about an unknown publisher, click **More info → Run anyway**. |
| Mac (M1 and newer) | `Keepsake-macOS.zip` | Unzip, then right-click **Keepsake → Open**. If macOS blocks it, go to **System Settings → Privacy & Security** and click **Open Anyway**. |
| Linux | `Keepsake-Linux.tar.gz` | Extract it and run `./Keepsake`. |

A small window opens (keep it open while you use Keepsake) and Keepsake appears in your browser. The first time, click **Get yt-dlp**, then paste a playlist link and click **Add playlist**. Click **Check now** every so often: the more often a playlist is checked, the more titles Keepsake can save.

The warnings appear because the app isn't code-signed. You can see exactly how it's built in [`build.yml`](.github/workflows/build.yml).

## Recommended extras

For saving videos, install **ffmpeg** (best quality) and **Deno** (used by yt-dlp for YouTube):

| Computer | Command |
|---|---|
| Windows (PowerShell) | `winget install Gyan.FFmpeg` and `winget install DenoLand.Deno` |
| Mac ([Homebrew](https://brew.sh)) | `brew install ffmpeg deno` |
| Linux | Install `ffmpeg` with your package manager, and Deno from [deno.com](https://deno.com) |

Use **Update yt-dlp** at the bottom of the screen now and then, so Keepsake keeps working when YouTube changes.

## Good to know

- Keepsake can only save titles of videos it has seen. For videos already gone when you added a playlist, use the Filmot and Wayback buttons.
- Private playlists can't be read, because Keepsake doesn't sign in to YouTube.
- Your saved titles live in `%APPDATA%\Keepsake` on Windows and `~/.keepsake` on Mac and Linux. Back that folder up to keep them.
- Checksums are recorded for videos saved with version 1.1 or newer. The `SHA256SUMS.txt` files work with other tools too, like `sha256sum -c` on Linux.
- Keepsake is a desktop app. Phones and tablets aren't supported.
- Saving videos is meant for your personal archive. Respect the creators and each site's terms.

## Run from source

On any computer with Python 3.9 or newer (including Intel Macs and ARM Linux): `python -m keepsake`. Tests: `python -m unittest discover tests`.

## Credits

Built on [yt-dlp](https://github.com/yt-dlp/yt-dlp). Lookups link to [Filmot](https://filmot.com) and the [Internet Archive's Wayback Machine](https://web.archive.org).

## License

MIT. See [LICENSE](LICENSE).
