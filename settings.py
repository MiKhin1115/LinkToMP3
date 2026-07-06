"""Persistent application settings."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from models import HistoryEntry


@dataclass(slots=True)
class AppSettings:
    """User-configurable and persisted application state."""

    window_size: str = "1100x700"
    theme: str = "dark"
    last_download_folder: str = ""
    preferred_bitrate: int = 320
    history: list[HistoryEntry] = field(default_factory=list)


class SettingsManager:
    """Load and save settings using an atomic JSON replacement."""

    def __init__(self, path: Path, logger: logging.Logger) -> None:
        self._path = path
        self._logger = logger

    def load(self, default_folder: Path) -> AppSettings:
        """Load settings, returning safe defaults on malformed input."""
        defaults = AppSettings(last_download_folder=str(default_folder))
        if not self._path.exists():
            return defaults
        try:
            data: dict[str, Any] = json.loads(
                self._path.read_text(encoding="utf-8")
            )
            bitrate = int(data.get("preferred_bitrate", 320))
            if bitrate not in {128, 192, 320}:
                bitrate = 320
            theme = str(data.get("theme", "dark")).lower()
            if theme not in {"dark", "light", "system"}:
                theme = "dark"
            history = [
                HistoryEntry.from_dict(item)
                for item in data.get("history", [])
                if isinstance(item, dict)
            ][:100]
            return AppSettings(
                window_size=str(data.get("window_size", "1100x700")),
                theme=theme,
                last_download_folder=str(
                    data.get("last_download_folder", default_folder)
                ),
                preferred_bitrate=bitrate,
                history=history,
            )
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            self._logger.warning("Could not load settings: %s", exc)
            return defaults

    def save(self, settings: AppSettings) -> None:
        """Persist settings without leaving a partially written file."""
        payload = {
            "window_size": settings.window_size,
            "theme": settings.theme,
            "last_download_folder": settings.last_download_folder,
            "preferred_bitrate": settings.preferred_bitrate,
            "history": [entry.to_dict() for entry in settings.history[:100]],
        }
        temporary = self._path.with_suffix(".tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            temporary.replace(self._path)
        except OSError as exc:
            self._logger.error("Could not save settings: %s", exc)
