"""Data models used by Media2MP3."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path
from typing import Any


class DownloadState(StrEnum):
    """Lifecycle states for a download."""

    PENDING = "pending"
    DOWNLOADING = "downloading"
    CONVERTING = "converting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(slots=True, frozen=True)
class VideoInfo:
    """Metadata describing a supported media URL."""

    url: str
    title: str
    uploader: str
    duration: int | None
    thumbnail_url: str | None
    extractor: str
    media_id: str


@dataclass(slots=True, frozen=True)
class DownloadProgress:
    """A progress update emitted by the downloader."""

    state: DownloadState
    percent: float = 0.0
    speed_bytes: float | None = None
    eta_seconds: int | None = None
    message: str = ""


@dataclass(slots=True)
class HistoryEntry:
    """A serializable download-history record."""

    url: str
    title: str
    output_folder: str
    bitrate: int
    state: DownloadState
    timestamp: str
    file_path: str | None = None
    error: str | None = None

    @classmethod
    def create(
        cls,
        video: VideoInfo,
        output_folder: Path,
        bitrate: int,
    ) -> "HistoryEntry":
        """Create a pending entry for a new download."""
        return cls(
            url=video.url,
            title=video.title,
            output_folder=str(output_folder),
            bitrate=bitrate,
            state=DownloadState.PENDING,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible mapping."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HistoryEntry":
        """Build a history entry from persisted JSON data."""
        return cls(
            url=str(data.get("url", "")),
            title=str(data.get("title", "Unknown title")),
            output_folder=str(data.get("output_folder", "")),
            bitrate=int(data.get("bitrate", 320)),
            state=DownloadState(data.get("state", DownloadState.FAILED)),
            timestamp=str(data.get("timestamp", "")),
            file_path=data.get("file_path"),
            error=data.get("error"),
        )
