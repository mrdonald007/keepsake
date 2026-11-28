<p align="center">
  <img src="docs/logo.png" width="100" alt="Keepsake logo">
</p>

<h1 align="center">Keepsake</h1>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-2ea44f" alt="license: MIT">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-0078d4" alt="platform: Windows, macOS, Linux">
  <img src="https://img.shields.io/badge/powered%20by-yt--dlp-f59e0b" alt="powered by yt-dlp">
</p>

<p align="center"><b>Save videos, playlists and channels in one click, and never lose track of what was in them.</b></p>

![Keepsake](docs/screenshot.png)

## What is Keepsake?

Paste a link and Keepsake saves it to your computer: a video, a whole playlist or a channel, from YouTube or [any site yt-dlp supports](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md).

Playlists you save are also remembered. Old playlists fill up with **"Deleted video"** and **"Private video"**, with no clue what those videos were. Keepsake keeps every title, so you always know what disappeared and can look for copies.

Everything stays on your computer: no account, no sign-in, no cloud.

## Features

- **One box for everything**: paste a video, playlist or channel link and click Download.
- **Choose the quality**: best, 4K, 1080p, 720p, 480p, or audio only (MP3).
- **Keeps your playlists up to date**: click Update to save new videos; titles of deleted and private videos are kept.
- **Finds copies** of gone videos with one click on [Filmot](https://filmot.com) and the [Wayback Machine](https://web.archive.org).
- **Arranges files your way**: all in one folder, a folder per uploader, or a folder per year. Each video comes with its details and thumbnail, and is never downloaded twice.
- **Checks your archive**: records a fingerprint of every saved video (`SHA256SUMS.txt`) and finds damaged or missing files later.
- **Nothing to install**: Keepsake sets up the tools it needs by itself. Light and dark mode.

## Download and start

Get the file for your computer from the [latest release](../../releases/latest):

| Computer | File | How to start |
|---|---|---|
| Windows | `Keepsake-Windows.exe` | Double-click it. If Windows warns about an unknown publisher, click **More info → Run anyway**. |
| Mac (M1 and newer) | `Keepsake-macOS.zip` | Unzip, then right-click **Keepsake → Open**. If macOS blocks it, go to **System Settings → Privacy & Security** and click **Open Anyway**. |
| Linux | `Keepsake-Linux.tar.gz` | Extract it and run `./Keepsake`. |

A small window opens (keep it open while you use Keepsake) and Keepsake appears in your browser. The first time, click **Set up**: Keepsake downloads the free tools it uses ([yt-dlp](https://github.com/yt-dlp/yt-dlp), [ffmpeg](https://ffmpeg.org) and [Deno](https://deno.com), about 200 MB) into its own folder. Then paste a link and click **Download**.

The warnings appear because the app isn't code-signed. You can see exactly how it's built in [`build.yml`](.github/workflows/build.yml).

## Good to know

- Click **Update yt-dlp** at the bottom of the screen now and then, so downloads keep working when sites change.
- Keepsake can only keep titles of videos it has seen. For videos already gone when you first saved a playlist, use the Filmot and Wayback buttons.
- Private playlists can't be read, because Keepsake doesn't sign in.
- "Best quality" videos are saved as MP4 without re-encoding. Some very high-quality YouTube videos use formats that older players can't open; [VLC](https://www.videolan.org) plays them all.
- Keepsake's own files (kept titles and its tools) live in `%APPDATA%\Keepsake` on Windows and `~/.keepsake` on Mac and Linux. Back that folder up to keep the titles.
- The `SHA256SUMS.txt` files work with other tools too, like `sha256sum -c` on Linux.
- Keepsake is a desktop app. Phones and tablets aren't supported.
- Saving videos is meant for your personal archive. Respect the creators and each site's terms.

## Run from source

On any computer with Python 3.9 or newer (including Intel Macs and ARM Linux): `python -m keepsake`. Tests: `python -m unittest discover tests`.

## Credits

Built on [yt-dlp](https://github.com/yt-dlp/yt-dlp), with [ffmpeg](https://ffmpeg.org) (Windows and Linux builds by [yt-dlp/FFmpeg-Builds](https://github.com/yt-dlp/FFmpeg-Builds), Mac builds by [Martin Riedl](https://ffmpeg.martin-riedl.de)) and [Deno](https://deno.com). Lookups link to [Filmot](https://filmot.com) and the [Internet Archive's Wayback Machine](https://web.archive.org).

## License

MIT. See [LICENSE](LICENSE).
