"""CustomTkinter user interface for Media2MP3."""

from __future__ import annotations

import io
import logging
import queue
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any

import customtkinter as ctk
from PIL import Image

from downloader import (
    DownloadCancelled,
    Downloader,
    Media2MP3Error,
)
from models import DownloadProgress, DownloadState, HistoryEntry, VideoInfo
from settings import AppSettings, SettingsManager
from utils import (
    InvalidUrlError,
    format_bytes_per_second,
    format_duration,
    format_eta,
    open_folder,
    validate_url,
)


@dataclass(slots=True)
class UiMessage:
    """A message passed from a worker thread to the Tk event loop."""

    kind: str
    payload: Any = None


class Media2MP3App:
    """Main application controller and view."""

    def __init__(
        self,
        root: ctk.CTk,
        downloader: Downloader,
        settings_manager: SettingsManager,
        settings: AppSettings,
        logger: logging.Logger,
    ) -> None:
        self._root = root
        self._downloader = downloader
        self._settings_manager = settings_manager
        self._settings = settings
        self._logger = logger
        self._messages: queue.Queue[UiMessage] = queue.Queue()
        self._executor = ThreadPoolExecutor(
            max_workers=2,
            thread_name_prefix="media2mp3-worker",
        )
        self._video: VideoInfo | None = None
        self._active_history: HistoryEntry | None = None
        self._thumbnail_image: ctk.CTkImage | None = None
        self._is_busy = False
        self._retry_after_analysis = False

        self._url_var = ctk.StringVar()
        self._folder_var = ctk.StringVar(value=settings.last_download_folder)
        self._bitrate_var = ctk.IntVar(value=settings.preferred_bitrate)
        self._status_var = ctk.StringVar(value="Ready")
        self._percent_var = ctk.StringVar(value="0%")
        self._speed_var = ctk.StringVar(value="—")
        self._eta_var = ctk.StringVar(value="—")

        self._configure_window()
        self._build_layout()
        self._configure_drop_target()
        self._render_history()
        self._root.after(100, self._process_messages)

    def _configure_window(self) -> None:
        """Configure top-level window behavior."""
        self._root.title("Media2MP3")
        self._root.geometry(self._settings.window_size)
        self._root.minsize(850, 620)
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_layout(self) -> None:
        """Create the responsive two-column interface."""
        self._root.grid_columnconfigure(0, weight=1, minsize=580)
        self._root.grid_columnconfigure(1, weight=0, minsize=260)
        self._root.grid_rowconfigure(0, weight=1)

        main = ctk.CTkScrollableFrame(self._root, corner_radius=0)
        main.grid(row=0, column=0, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        self._build_main_panel(main)

        sidebar = ctk.CTkFrame(self._root, corner_radius=0, width=280)
        sidebar.grid(row=0, column=1, sticky="nsew")
        sidebar.grid_rowconfigure(1, weight=1)
        sidebar.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            sidebar,
            text="Download History",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).grid(row=0, column=0, padx=16, pady=(20, 10), sticky="w")
        self._history_frame = ctk.CTkScrollableFrame(sidebar, fg_color="transparent")
        self._history_frame.grid(row=1, column=0, padx=8, pady=4, sticky="nsew")
        self._history_frame.grid_columnconfigure(0, weight=1)

        theme_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        theme_frame.grid(row=2, column=0, padx=16, pady=12, sticky="ew")
        theme_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(theme_frame, text="Appearance").grid(row=0, column=0, sticky="w")
        self._theme_menu = ctk.CTkOptionMenu(
            theme_frame,
            values=["dark", "light", "system"],
            command=self._change_theme,
            width=110,
        )
        self._theme_menu.set(self._settings.theme)
        self._theme_menu.grid(row=0, column=1, sticky="e")

    def _build_main_panel(self, parent: ctk.CTkScrollableFrame) -> None:
        """Build URL, metadata, output, and progress controls."""
        ctk.CTkLabel(
            parent,
            text="Media2MP3",
            font=ctk.CTkFont(size=30, weight="bold"),
        ).grid(row=0, column=0, padx=28, pady=(24, 2), sticky="w")
        ctk.CTkLabel(
            parent,
            text="Convert media you have permission to access into MP3 audio.",
            text_color=("gray35", "gray65"),
        ).grid(row=1, column=0, padx=28, pady=(0, 20), sticky="w")

        url_frame = ctk.CTkFrame(parent)
        url_frame.grid(row=2, column=0, padx=28, pady=6, sticky="ew")
        url_frame.grid_columnconfigure(0, weight=1)
        self._url_entry = ctk.CTkEntry(
            url_frame,
            textvariable=self._url_var,
            placeholder_text="Paste or drop a supported video URL",
            height=42,
        )
        self._url_entry.grid(row=0, column=0, padx=(12, 6), pady=12, sticky="ew")
        ctk.CTkButton(
            url_frame,
            text="Paste",
            width=70,
            command=self._paste_clipboard,
        ).grid(row=0, column=1, padx=6, pady=12)
        self._analyze_button = ctk.CTkButton(
            url_frame,
            text="Analyze",
            width=90,
            command=self._analyze,
        )
        self._analyze_button.grid(row=0, column=2, padx=(6, 12), pady=12)

        info_frame = ctk.CTkFrame(parent)
        info_frame.grid(row=3, column=0, padx=28, pady=12, sticky="ew")
        info_frame.grid_columnconfigure(1, weight=1)
        self._thumbnail_label = ctk.CTkLabel(
            info_frame,
            text="Thumbnail preview",
            width=224,
            height=126,
            fg_color=("gray78", "gray22"),
            corner_radius=8,
        )
        self._thumbnail_label.grid(row=0, column=0, rowspan=4, padx=14, pady=14)
        self._title_label = self._info_label(
            info_frame,
            0,
            "Analyze a URL to view its title",
            True,
        )
        self._uploader_label = self._info_label(info_frame, 1, "Uploader: —")
        self._duration_label = self._info_label(info_frame, 2, "Duration: —")
        self._site_label = self._info_label(info_frame, 3, "Website: —")

        output_frame = ctk.CTkFrame(parent)
        output_frame.grid(row=4, column=0, padx=28, pady=6, sticky="ew")
        output_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(output_frame, text="Output folder").grid(
            row=0, column=0, columnspan=3, padx=14, pady=(12, 2), sticky="w"
        )
        self._folder_entry = ctk.CTkEntry(output_frame, textvariable=self._folder_var)
        self._folder_entry.grid(row=1, column=0, padx=(14, 6), pady=(4, 14), sticky="ew")
        ctk.CTkButton(output_frame, text="Browse", width=78, command=self._browse_folder).grid(
            row=1, column=1, padx=6, pady=(4, 14)
        )
        ctk.CTkButton(output_frame, text="Open", width=68, command=self._open_folder).grid(
            row=1, column=2, padx=(6, 14), pady=(4, 14)
        )

        quality_frame = ctk.CTkFrame(parent)
        quality_frame.grid(row=5, column=0, padx=28, pady=6, sticky="ew")
        ctk.CTkLabel(quality_frame, text="Audio quality").grid(
            row=0, column=0, padx=14, pady=12, sticky="w"
        )
        for column, bitrate in enumerate((128, 192, 320), start=1):
            ctk.CTkRadioButton(
                quality_frame,
                text=f"{bitrate} kbps",
                variable=self._bitrate_var,
                value=bitrate,
                command=self._remember_preferences,
            ).grid(row=0, column=column, padx=12, pady=12)

        actions = ctk.CTkFrame(parent, fg_color="transparent")
        actions.grid(row=6, column=0, padx=28, pady=(12, 4), sticky="ew")
        actions.grid_columnconfigure(0, weight=1)
        self._download_button = ctk.CTkButton(
            actions,
            text="Download MP3",
            height=44,
            state="disabled",
            command=self._start_download,
        )
        self._download_button.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self._cancel_button = ctk.CTkButton(
            actions,
            text="Cancel",
            width=90,
            height=44,
            fg_color="#9e363a",
            hover_color="#7f292d",
            state="disabled",
            command=self._cancel_download,
        )
        self._cancel_button.grid(row=0, column=1, padx=(6, 0))

        progress_frame = ctk.CTkFrame(parent)
        progress_frame.grid(row=7, column=0, padx=28, pady=(6, 24), sticky="ew")
        progress_frame.grid_columnconfigure(0, weight=1)
        self._progress_bar = ctk.CTkProgressBar(progress_frame)
        self._progress_bar.set(0)
        self._progress_bar.grid(row=0, column=0, padx=(14, 8), pady=(16, 8), sticky="ew")
        ctk.CTkLabel(progress_frame, textvariable=self._percent_var, width=45).grid(
            row=0, column=1, padx=(0, 14), pady=(16, 8)
        )
        stats = ctk.CTkFrame(progress_frame, fg_color="transparent")
        stats.grid(row=1, column=0, columnspan=2, padx=14, pady=(0, 12), sticky="ew")
        stats.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(stats, textvariable=self._status_var).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(stats, text="Speed:").grid(row=0, column=1, padx=(8, 3))
        ctk.CTkLabel(stats, textvariable=self._speed_var).grid(row=0, column=2, padx=(0, 12))
        ctk.CTkLabel(stats, text="ETA:").grid(row=0, column=3, padx=(8, 3))
        ctk.CTkLabel(stats, textvariable=self._eta_var).grid(row=0, column=4)

    def _info_label(
        self,
        parent: ctk.CTkFrame,
        row: int,
        text: str,
        prominent: bool = False,
    ) -> ctk.CTkLabel:
        label = ctk.CTkLabel(
            parent,
            text=text,
            anchor="w",
            justify="left",
            wraplength=420,
            font=ctk.CTkFont(size=17, weight="bold") if prominent else None,
        )
        label.grid(row=row, column=1, padx=(0, 14), pady=4, sticky="ew")
        return label

    def _configure_drop_target(self) -> None:
        """Enable URL drops when tkinterdnd2 is installed."""
        try:
            self._root.drop_target_register("DND_Text")  # type: ignore[attr-defined]
            self._root.dnd_bind("<<Drop>>", self._on_drop)  # type: ignore[attr-defined]
        except Exception as exc:
            self._logger.warning("Drag-and-drop is unavailable: %s", exc)

    def _on_drop(self, event: Any) -> str:
        value = str(event.data).strip().strip("{}")
        self._url_var.set(value)
        self._analyze()
        return "break"

    def _paste_clipboard(self) -> None:
        try:
            self._url_var.set(self._root.clipboard_get().strip())
        except Exception:
            messagebox.showinfo("Clipboard", "The clipboard does not contain text.")

    def _analyze(self) -> None:
        if self._is_busy:
            return
        try:
            url = validate_url(self._url_var.get())
        except InvalidUrlError as exc:
            messagebox.showerror("Invalid URL", str(exc))
            return
        self._set_busy(True, downloading=False)
        self._status_var.set("Analyzing URL…")
        self._video = None
        self._download_button.configure(state="disabled")
        self._executor.submit(self._analyze_worker, url)

    def _analyze_worker(self, url: str) -> None:
        try:
            video = self._downloader.analyze(url)
            thumbnail = self._fetch_thumbnail(video.thumbnail_url)
            self._messages.put(UiMessage("analysis_ok", (video, thumbnail)))
        except (Media2MP3Error, InvalidUrlError) as exc:
            self._messages.put(UiMessage("analysis_error", str(exc)))
        except Exception as exc:
            self._logger.exception("Unexpected metadata error")
            self._messages.put(UiMessage("analysis_error", f"Could not analyze this URL: {exc}"))

    @staticmethod
    def _fetch_thumbnail(url: str | None) -> bytes | None:
        if not url:
            return None
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(request, timeout=12) as response:
                return response.read(8_000_000)
        except (OSError, ValueError):
            return None

    def _show_video(self, video: VideoInfo, thumbnail: bytes | None) -> None:
        self._video = video
        self._title_label.configure(text=video.title)
        self._uploader_label.configure(text=f"Uploader: {video.uploader}")
        self._duration_label.configure(text=f"Duration: {format_duration(video.duration)}")
        self._site_label.configure(text=f"Website: {video.extractor}")
        if thumbnail:
            try:
                image = Image.open(io.BytesIO(thumbnail)).convert("RGB")
                self._thumbnail_image = ctk.CTkImage(image, size=(224, 126))
                self._thumbnail_label.configure(image=self._thumbnail_image, text="")
            except (OSError, ValueError):
                self._thumbnail_label.configure(image=None, text="Preview unavailable")
        else:
            self._thumbnail_label.configure(image=None, text="Preview unavailable")

    def _browse_folder(self) -> None:
        selected = filedialog.askdirectory(
            initialdir=self._folder_var.get() or str(Path.home()),
            title="Choose MP3 output folder",
        )
        if selected:
            self._folder_var.set(selected)
            self._remember_preferences()

    def _open_folder(self) -> None:
        try:
            open_folder(Path(self._folder_var.get()).expanduser())
        except OSError as exc:
            messagebox.showerror("Open folder", f"The folder could not be opened: {exc}")

    def _start_download(self) -> None:
        if self._is_busy or self._video is None:
            return
        folder_text = self._folder_var.get().strip()
        if not folder_text:
            messagebox.showerror("Output folder", "Choose an output folder first.")
            return
        folder = Path(folder_text).expanduser()
        bitrate = self._bitrate_var.get()
        self._remember_preferences()
        self._active_history = HistoryEntry.create(self._video, folder, bitrate)
        self._settings.history.insert(0, self._active_history)
        self._render_history()
        self._set_busy(True, downloading=True)
        self._progress_bar.set(0)
        self._percent_var.set("0%")
        self._executor.submit(self._download_worker, self._video, folder, bitrate)

    def _download_worker(self, video: VideoInfo, folder: Path, bitrate: int) -> None:
        try:
            result = self._downloader.download(
                video,
                folder,
                bitrate,
                lambda progress: self._messages.put(UiMessage("progress", progress)),
            )
            self._messages.put(UiMessage("download_ok", result))
        except DownloadCancelled as exc:
            self._messages.put(UiMessage("download_cancelled", str(exc)))
        except Media2MP3Error as exc:
            self._logger.error("Download failed: %s", exc)
            self._messages.put(UiMessage("download_error", str(exc)))
        except Exception as exc:
            self._logger.exception("Unexpected download error")
            self._messages.put(UiMessage("download_error", f"The download failed: {exc}"))

    def _cancel_download(self) -> None:
        self._status_var.set("Cancelling…")
        self._cancel_button.configure(state="disabled")
        self._downloader.cancel()

    def _process_messages(self) -> None:
        try:
            while True:
                message = self._messages.get_nowait()
                self._handle_message(message)
        except queue.Empty:
            pass
        if self._root.winfo_exists():
            self._root.after(100, self._process_messages)

    def _handle_message(self, message: UiMessage) -> None:
        if message.kind == "analysis_ok":
            video, thumbnail = message.payload
            self._show_video(video, thumbnail)
            self._set_busy(False)
            self._status_var.set("Ready to download")
            if self._retry_after_analysis:
                self._retry_after_analysis = False
                self._start_download()
        elif message.kind == "analysis_error":
            self._retry_after_analysis = False
            self._set_busy(False)
            self._status_var.set("Analysis failed")
            messagebox.showerror("Could not analyze URL", message.payload)
        elif message.kind == "progress":
            self._update_progress(message.payload)
        elif message.kind == "download_ok":
            self._finish_history(DownloadState.COMPLETED, file_path=str(message.payload))
            self._set_busy(False)
            self._status_var.set("Download complete")
            messagebox.showinfo("Media2MP3", f"MP3 saved to:\n{message.payload}")
        elif message.kind == "download_cancelled":
            self._finish_history(DownloadState.CANCELLED, error=message.payload)
            self._set_busy(False)
            self._status_var.set("Download cancelled")
        elif message.kind == "download_error":
            self._finish_history(DownloadState.FAILED, error=message.payload)
            self._set_busy(False)
            self._status_var.set("Download failed")
            messagebox.showerror("Download failed", message.payload)

    def _update_progress(self, progress: DownloadProgress) -> None:
        self._progress_bar.set(max(0.0, min(progress.percent / 100, 1.0)))
        self._percent_var.set(f"{progress.percent:.0f}%")
        self._speed_var.set(format_bytes_per_second(progress.speed_bytes))
        self._eta_var.set(format_eta(progress.eta_seconds))
        self._status_var.set(progress.message or progress.state.value.title())
        if self._active_history:
            self._active_history.state = progress.state

    def _finish_history(
        self,
        state: DownloadState,
        file_path: str | None = None,
        error: str | None = None,
    ) -> None:
        if self._active_history:
            self._active_history.state = state
            self._active_history.file_path = file_path
            self._active_history.error = error
        self._active_history = None
        self._settings_manager.save(self._settings)
        self._render_history()

    def _render_history(self) -> None:
        for widget in self._history_frame.winfo_children():
            widget.destroy()
        if not self._settings.history:
            ctk.CTkLabel(
                self._history_frame,
                text="Completed and failed downloads\nwill appear here.",
                text_color=("gray45", "gray65"),
            ).grid(row=0, column=0, padx=10, pady=20)
            return
        for row, entry in enumerate(self._settings.history[:100]):
            self._add_history_card(row, entry)

    def _add_history_card(self, row: int, entry: HistoryEntry) -> None:
        card = ctk.CTkFrame(self._history_frame)
        card.grid(row=row, column=0, padx=2, pady=4, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card,
            text=entry.title,
            anchor="w",
            justify="left",
            wraplength=205,
            font=ctk.CTkFont(weight="bold"),
        ).grid(row=0, column=0, columnspan=2, padx=10, pady=(8, 2), sticky="ew")
        color = {
            DownloadState.COMPLETED: "#4caf72",
            DownloadState.FAILED: "#e16066",
            DownloadState.CANCELLED: "#d5a84b",
        }.get(entry.state, ("gray40", "gray65"))
        ctk.CTkLabel(card, text=entry.state.value.title(), text_color=color).grid(
            row=1, column=0, padx=10, pady=(0, 8), sticky="w"
        )
        if entry.state in {DownloadState.FAILED, DownloadState.CANCELLED}:
            ctk.CTkButton(
                card,
                text="Retry",
                width=54,
                height=25,
                command=lambda item=entry: self._retry(item),
            ).grid(row=1, column=1, padx=8, pady=(0, 8), sticky="e")

    def _retry(self, entry: HistoryEntry) -> None:
        if self._is_busy:
            return
        self._url_var.set(entry.url)
        self._folder_var.set(entry.output_folder)
        self._bitrate_var.set(entry.bitrate)
        self._retry_after_analysis = True
        self._analyze()

    def _set_busy(self, busy: bool, downloading: bool = False) -> None:
        self._is_busy = busy
        self._analyze_button.configure(state="disabled" if busy else "normal")
        self._download_button.configure(
            state="normal" if not busy and self._video is not None else "disabled"
        )
        self._cancel_button.configure(state="normal" if busy and downloading else "disabled")

    def _remember_preferences(self) -> None:
        self._settings.last_download_folder = self._folder_var.get()
        self._settings.preferred_bitrate = self._bitrate_var.get()
        self._settings_manager.save(self._settings)

    def _change_theme(self, theme: str) -> None:
        ctk.set_appearance_mode(theme)
        self._settings.theme = theme
        self._settings_manager.save(self._settings)

    def _on_close(self) -> None:
        self._downloader.cancel()
        self._settings.window_size = self._root.geometry().split("+")[0]
        self._settings.last_download_folder = self._folder_var.get()
        self._settings.preferred_bitrate = self._bitrate_var.get()
        self._settings_manager.save(self._settings)
        self._executor.shutdown(wait=False, cancel_futures=True)
        self._root.destroy()
