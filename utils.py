"""Small cross-platform utilities."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse


class InvalidUrlError(ValueError):
    """Raised when a value is not a valid HTTP(S) URL."""


def validate_url(value: str) -> str:
    """Validate and normalize an HTTP(S) media URL."""
    url = value.strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise InvalidUrlError("Enter a complete video URL beginning with http:// or https://.")
    if any(character.isspace() for character in url):
        raise InvalidUrlError("The URL contains spaces. Please check it and try again.")
    return url


def sanitize_filename(value: str, max_length: int = 180) -> str:
    """Return a filename safe on Windows, macOS, and Linux."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        cleaned = "audio"
    reserved = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{number}" for number in range(1, 10)),
        *(f"LPT{number}" for number in range(1, 10)),
    }
    if cleaned.upper() in reserved:
        cleaned = f"_{cleaned}"
    return cleaned[:max_length].rstrip(" .")


def format_duration(seconds: int | None) -> str:
    """Format a duration as H:MM:SS or M:SS."""
    if seconds is None:
        return "Unknown"
    hours, remainder = divmod(max(0, seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def format_bytes_per_second(value: float | None) -> str:
    """Format a byte rate for display."""
    if value is None or value <= 0:
        return "—"
    units = ("B/s", "KB/s", "MB/s", "GB/s")
    rate = value
    for unit in units:
        if rate < 1024 or unit == units[-1]:
            return f"{rate:.1f} {unit}"
        rate /= 1024
    return "—"


def format_eta(seconds: int | None) -> str:
    """Format an ETA in a compact form."""
    if seconds is None or seconds < 0:
        return "—"
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:d}:{secs:02d}"


def open_folder(path: Path) -> None:
    """Open a folder in the platform's file manager."""
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
