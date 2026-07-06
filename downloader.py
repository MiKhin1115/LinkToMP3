"""yt-dlp based metadata and audio download service."""

from __future__ import annotations

import logging
import shutil
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from models import DownloadProgress, DownloadState, VideoInfo
from utils import sanitize_filename, validate_url

ProgressCallback = Callable[[DownloadProgress], None]


class Media2MP3Error(RuntimeError):
    """Base exception containing a user-friendly message."""


class DownloadCancelled(Media2MP3Error):
    """Raised when the user cancels an active operation."""


class FFmpegMissingError(Media2MP3Error):
    """Raised when FFmpeg cannot be located."""


class Downloader:
    """Retrieve metadata and convert supported media into MP3 files."""

    def __init__(self, logger: logging.Logger) -> None:
        self._logger = logger
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        """Request cancellation of the current download."""
        self._cancel_event.set()

    def analyze(self, url: str) -> VideoInfo:
        """Retrieve metadata without downloading media."""
        normalized_url = validate_url(url)
        options: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
            "socket_timeout": 20,
        }
        try:
            with YoutubeDL(options) as ydl:
                data = ydl.extract_info(normalized_url, download=False)
            if data is None:
                raise Media2MP3Error("No media information was returned for this URL.")
            if "entries" in data:
                entries = [item for item in data.get("entries", []) if item]
                if not entries:
                    raise Media2MP3Error("This URL does not contain an available video.")
                data = entries[0]
            return VideoInfo(
                url=normalized_url,
                title=str(data.get("title") or "Untitled media"),
                uploader=str(data.get("uploader") or data.get("channel") or "Unknown"),
                duration=_optional_int(data.get("duration")),
                thumbnail_url=data.get("thumbnail"),
                extractor=str(data.get("extractor_key") or data.get("extractor") or "Unknown"),
                media_id=str(data.get("id") or "media"),
            )
        except DownloadError as exc:
            self._logger.warning("Metadata extraction failed for %s: %s", normalized_url, exc)
            raise Media2MP3Error(_friendly_download_error(str(exc))) from exc

    def download(
        self,
        video: VideoInfo,
        output_folder: Path,
        bitrate: int,
        callback: ProgressCallback,
    ) -> Path:
        """Download the best audio stream and convert it to MP3."""
        if bitrate not in {128, 192, 320}:
            raise ValueError("Unsupported bitrate")
        ffmpeg_found = shutil.which("ffmpeg") or shutil.which("ffmpeg.exe")
        ffprobe_found = shutil.which("ffprobe") or shutil.which("ffprobe.exe")
        if ffmpeg_found is None or ffprobe_found is None:
            raise FFmpegMissingError(
                "FFmpeg was not found. Install it and ensure 'ffmpeg' is available on PATH."
            )
        self._cancel_event.clear()
        try:
            output_folder.mkdir(parents=True, exist_ok=True)
        except PermissionError as exc:
            raise Media2MP3Error("Media2MP3 cannot write to the selected folder.") from exc
        except OSError as exc:
            raise Media2MP3Error(f"The output folder could not be created: {exc}") from exc

        basename = f"{sanitize_filename(video.title)} [{sanitize_filename(video.media_id, 40)}]"
        template = str(output_folder / f"{basename}.%(ext)s")
        final_path = output_folder / f"{basename}.mp3"

        def progress_hook(data: dict[str, Any]) -> None:
            self._raise_if_cancelled()
            status = data.get("status")
            if status == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                downloaded = float(data.get("downloaded_bytes") or 0)
                percent = (downloaded / float(total) * 100) if total else 0.0
                callback(DownloadProgress(
                    state=DownloadState.DOWNLOADING,
                    percent=min(percent, 100.0),
                    speed_bytes=data.get("speed"),
                    eta_seconds=_optional_int(data.get("eta")),
                    message="Downloading audio…",
                ))
            elif status == "finished":
                callback(DownloadProgress(
                    state=DownloadState.CONVERTING,
                    percent=100.0,
                    message="Converting to MP3…",
                ))

        def postprocessor_hook(data: dict[str, Any]) -> None:
            self._raise_if_cancelled()
            if data.get("status") == "started":
                callback(DownloadProgress(
                    state=DownloadState.CONVERTING,
                    percent=100.0,
                    message="Converting and writing metadata…",
                ))

        options: dict[str, Any] = {
            "format": "bestaudio/best",
            "outtmpl": template,
            "noplaylist": True,
            "socket_timeout": 30,
            "retries": 3,
            "fragment_retries": 3,
            "quiet": True,
            "no_warnings": True,
            "progress_hooks": [progress_hook],
            "postprocessor_hooks": [postprocessor_hook],
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": str(bitrate),
                },
                {"key": "FFmpegMetadata", "add_metadata": True},
            ],
        }
        self._logger.info(
            "Starting download: title=%r extractor=%s bitrate=%s folder=%s",
            video.title,
            video.extractor,
            bitrate,
            output_folder,
        )
        try:
            callback(DownloadProgress(
                state=DownloadState.DOWNLOADING,
                message="Starting download…",
            ))
            with YoutubeDL(options) as ydl:
                ydl.download([video.url])
            self._raise_if_cancelled()
            if not final_path.exists():
                matches = sorted(
                    output_folder.glob(f"{basename}*.mp3"),
                    key=lambda path: path.stat().st_mtime,
                    reverse=True,
                )
                if not matches:
                    raise Media2MP3Error("Conversion finished, but the MP3 file was not found.")
                final_path = matches[0]
            callback(DownloadProgress(
                state=DownloadState.COMPLETED,
                percent=100.0,
                message="Download complete",
            ))
            self._logger.info("Download completed: %s", final_path)
            return final_path
        except DownloadCancelled:
            self._logger.info("Download cancelled: %s", video.url)
            _cleanup_temporary_files(output_folder, basename, self._logger)
            raise
        except PermissionError as exc:
            raise Media2MP3Error("Permission was denied while writing the MP3 file.") from exc
        except OSError as exc:
            disk_full = exc.errno == 28 or getattr(exc, "winerror", None) == 112
            message = "The disk may be full or unavailable." if disk_full else str(exc)
            raise Media2MP3Error(f"Could not write the audio file: {message}") from exc
        except DownloadError as exc:
            _cleanup_temporary_files(output_folder, basename, self._logger)
            if self._cancel_event.is_set() or "cancelled by user" in str(exc).lower():
                raise DownloadCancelled("Download cancelled.") from exc
            self._logger.error("yt-dlp download failed: %s", exc)
            raise Media2MP3Error(_friendly_download_error(str(exc))) from exc

    def _raise_if_cancelled(self) -> None:
        if self._cancel_event.is_set():
            raise DownloadCancelled("Download cancelled.")


def _optional_int(value: Any) -> int | None:
    """Convert yt-dlp numeric values safely."""
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _friendly_download_error(raw_message: str) -> str:
    """Translate common yt-dlp failures into actionable messages."""
    message = raw_message.lower()
    mappings = (
        (
            ("unsupported url", "no suitable extractor"),
            "This website or URL is not supported by the installed version "
            "of yt-dlp.",
        ),
        (
            ("private video", "login required"),
            "This video is private or requires an authenticated account.",
        ),
        (
            ("age-restricted", "age restricted", "sign in to confirm your age"),
            "This video is age-restricted and cannot be accessed without "
            "authentication.",
        ),
        (
            ("video unavailable", "not available", "has been removed"),
            "This video is unavailable, removed, or blocked in your region.",
        ),
        (
            ("timed out", "timeout"),
            "The connection timed out. Check your internet connection and "
            "try again.",
        ),
        (
            (
                "unable to download webpage",
                "network is unreachable",
                "name resolution",
            ),
            "Media2MP3 could not reach the website. Check your internet "
            "connection.",
        ),
        (
            ("ffmpeg", "ffprobe"),
            "FFmpeg could not process this media. Verify that FFmpeg is "
            "installed and up to date.",
        ),
        (
            ("no space left", "disk full"),
            "The selected drive does not have enough free space.",
        ),
        (
            ("permission denied",),
            "Permission was denied while accessing the selected folder.",
        ),
    )
    for needles, friendly in mappings:
        if any(needle in message for needle in needles):
            return friendly
    return (
        "yt-dlp could not process this URL. The media may be unavailable "
        "or protected."
    )


def _cleanup_temporary_files(
    output_folder: Path,
    basename: str,
    logger: logging.Logger,
) -> None:
    """Remove partial files created by the current download only."""
    for suffix in ("*.part", "*.ytdl", "*.temp.*"):
        for path in output_folder.glob(f"{basename}.{suffix}"):
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("Could not remove temporary file %s: %s", path, exc)
