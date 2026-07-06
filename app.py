"""Media2MP3 application entry point."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Type

import customtkinter as ctk

from downloader import Downloader
from gui import Media2MP3App
from logger import configure_logging
from settings import SettingsManager


def _application_root() -> Path:
    """Return the writable root in source and PyInstaller builds."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _root_class() -> Type[ctk.CTk]:
    """Return a CTk root with drag-and-drop support when available."""
    try:
        from tkinterdnd2 import TkinterDnD

        class DragDropCTk(ctk.CTk):
            """CustomTkinter root initialized with the tkdnd extension."""

            def __init__(self) -> None:
                super().__init__()
                self.TkdndVersion = TkinterDnD._require(self)

            drop_target_register = TkinterDnD.DnDWrapper.drop_target_register
            dnd_bind = TkinterDnD.DnDWrapper.dnd_bind

        return DragDropCTk
    except ImportError:
        return ctk.CTk


def main() -> None:
    """Initialize services and start the GUI event loop."""
    base_path = _application_root()
    downloads_path = base_path / "downloads"
    downloads_path.mkdir(parents=True, exist_ok=True)
    logger = configure_logging(base_path / "logs" / "media2mp3.log")
    logger.info("Application start")

    settings_manager = SettingsManager(base_path / "settings.json", logger)
    settings = settings_manager.load(downloads_path)
    ctk.set_default_color_theme("blue")
    ctk.set_appearance_mode(settings.theme)

    root = _root_class()()
    Media2MP3App(
        root=root,
        downloader=Downloader(logger),
        settings_manager=settings_manager,
        settings=settings,
        logger=logger,
    )
    root.mainloop()


if __name__ == "__main__":
    main()
