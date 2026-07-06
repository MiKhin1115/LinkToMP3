# Media2MP3

Media2MP3 is a modern desktop application that uses the `yt-dlp` Python API and
FFmpeg to save the audio track from supported media URLs as MP3. It includes
metadata analysis, thumbnail previews, selectable bitrates, live progress,
cancellation, persistent settings, and download history.

> **Use responsibly:** This project is for educational purposes. Download only
> content you own, content in the public domain, or content you have explicit
> permission to access. You are responsible for complying with copyright law and
> each website's terms of service.

Features

✔ YouTube support
✔ TikTok support
✔ MP3 conversion
✔ Progress bar
✔ Playlist support
✔ Dark theme
✔ Cross-platform
✔ Open Source

## Features

- Supports every website handled by the installed version of yt-dlp
- 128, 192, and 320 kbps MP3 conversion
- Title, uploader, duration, source extractor, and thumbnail preview
- Background analysis and downloading—the interface remains responsive
- Progress percentage, transfer speed, ETA, cancellation, and friendly errors
- Drag-and-drop URLs, clipboard paste, output-folder browser, and folder opening
- Persistent theme, window size, preferred bitrate, last folder, and history
- One-click retry for failed or cancelled downloads
- Safe cross-platform filenames and rotating application logs

## Requirements

- Python 3.12 or newer
- FFmpeg and FFprobe available on `PATH`
- Internet access to the media source
- A supported Windows, macOS, or Linux desktop environment with Tk

## Installation

```bash
git clone 
cd media2mp3
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# macOS or Linux
source .venv/bin/activate
```

Install Python dependencies:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

`tkinterdnd2` supplies drag-and-drop support. If it cannot load on a particular
platform, the application continues normally with paste and manual URL entry.

## Install FFmpeg

### Windows

Install with one of the following package managers, then open a new terminal:

```powershell
winget install Gyan.FFmpeg
```

or:

```powershell
choco install ffmpeg
```

### macOS

```bash
brew install ffmpeg
```

### Ubuntu or Debian

```bash
sudo apt update
sudo apt install ffmpeg
```

Verify the installation:

```bash
ffmpeg -version
ffprobe -version
```

## Run

From the `media2mp3` directory:

```bash
python app.py
```

Paste or drop a URL, choose **Analyze**, select an output folder and bitrate,
then choose **Download MP3**.

Runtime settings are stored in `settings.json`. Logs are written to
`logs/media2mp3.log`. Both files are created beside the application on first run.

## Build an executable with PyInstaller

Install dependencies first, then run this command from the project directory:

```bash
pyinstaller --noconfirm --clean --windowed --name Media2MP3 --collect-all customtkinter --collect-all tkinterdnd2 app.py
```

The executable is produced under `dist/Media2MP3/` (or as a platform-specific
application bundle). FFmpeg is intentionally not bundled; users must install it
and make it available on `PATH`. A one-file build is possible with `--onefile`,
but one-folder builds generally start faster and make support easier.

## Screenshot

![Media2MP3 screenshot placeholder](assets/screenshot-placeholder.svg)

Replace the placeholder with a current application capture when publishing a
release.

## Project structure

```text
media2mp3/
├── app.py              # Startup and dependency wiring
├── gui.py              # CustomTkinter view and UI controller
├── downloader.py       # yt-dlp/FFmpeg service
├── models.py           # Typed application data models
├── settings.py         # JSON persistence
├── utils.py            # Validation, formatting, and platform helpers
├── logger.py           # Rotating-file logging configuration
├── requirements.txt
├── README.md
├── assets/
├── downloads/
└── icons/
```

## Troubleshooting

- **FFmpeg not found:** confirm `ffmpeg -version` works in the same terminal used
  to launch the application.
- **A previously working site fails:** update yt-dlp with
  `python -m pip install --upgrade yt-dlp`.
- **Private or age-restricted media:** Media2MP3 intentionally does not collect
  credentials or bypass access controls.
- **No write access:** choose an output folder owned by your user account.

## License

MIT License

Copyright (c) 2026 Media2MP3 contributors

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS
FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER
IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
