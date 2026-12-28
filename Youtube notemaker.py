"""YouTube Note Maker — desktop GUI app to fetch transcripts and generate study notes.

Fetches a YouTube video's title and transcript, splits the transcript along
sentence/word boundaries, summarizes it locally using Hugging Face's
``sshleifer/distilbart-cnn-12-6`` model on a background thread, and exports
bullet-point study notes plus the full transcript as UTF-8 text files.
"""

from __future__ import annotations

import os
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

import requests
from youtube_transcript_api._errors import (
    InvalidVideoId,
    IpBlocked,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
)
from youtube_transcript_api._transcripts import Transcript, TranscriptListFetcher

MODEL_NAME = "sshleifer/distilbart-cnn-12-6"
DEFAULT_CHUNK_CHARS = 1200
OUTPUT_DIR = Path(__file__).resolve().parent / "output"
ENGLISH_PRIORITY = ("en", "en-IN", "en-US", "en-GB")
DEFAULT_LANG_OPTION = "English (default)"

# Summary preset -> (ratio of input words, min tokens, max tokens)
SUMMARY_PRESETS: dict[str, tuple[float, int, int]] = {
    "Concise": (0.35, 25, 80),
    "Balanced": (0.55, 35, 130),
    "Detailed": (0.75, 50, 190),
}

# Optional YouTube Data API v3 key (falls back to public oEmbed endpoint if unset)
YOUTUBE_API_KEY = os.getenv("YOUTUBE_DATA_API_KEY")

# Color palette (dark theme)
BG_MAIN = "#1E1F22"
BG_PANEL = "#2B2D31"
BG_INPUT = "#151618"
FG_TEXT = "#F2F3F5"
FG_MUTED = "#B5BAC1"
ACCENT_BLUE = "#007ACC"
ACCENT_GREEN = "#2E7D32"
ACCENT_GRAY = "#44474E"

_summarizer = None
_summarizer_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Core logic (independent of GUI for readability and testability)
# ---------------------------------------------------------------------------


def extract_video_id(value: str) -> Optional[str]:
    """Extract an 11-character YouTube video ID from a URL or raw ID."""
    value = value.strip()
    if not value:
        return None
    if re.fullmatch(r"[0-9A-Za-z_-]{11}", value):
        return value
    match = re.search(
        r"(?:v=|youtu\.be/|shorts/|embed/|live/)([0-9A-Za-z_-]{11})", value
    )
    return match.group(1) if match else None


def sanitize_filename(name: str, max_length: int = 60) -> str:
    """Convert a video title into a safe Windows/POSIX filename stem."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "", name).strip()
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._")
    return (cleaned[:max_length].rstrip("._")) or "youtube_video"


def fetch_video_title(video_id: str) -> str:
    """Fetch video title via Data API (if key set) or public oEmbed endpoint."""
    if YOUTUBE_API_KEY:
        try:
            url = (
                "https://www.googleapis.com/youtube/v3/videos"
                f"?part=snippet&id={video_id}&key={YOUTUBE_API_KEY}"
            )
            resp = requests.get(url, timeout=10)
            resp.raise_for_status()
            items = resp.json().get("items", [])
            if items:
                return items[0]["snippet"]["title"]
        except Exception:
            pass

    try:
        oembed_url = (
            "https://www.youtube.com/oembed"
            f"?url=https://www.youtube.com/watch?v={video_id}&format=json"
        )
        resp = requests.get(oembed_url, timeout=10)
        resp.raise_for_status()
        return resp.json().get("title") or video_id
    except Exception:
        return video_id


def format_transcript_label(transcript) -> str:
    """Return a concise, unique label for a transcript track."""
    lang_name = re.sub(
        r"\s*\(auto-generated\)\s*$", "", transcript.language, flags=re.IGNORECASE
    ).strip()
    kind = "Auto" if transcript.is_generated else "Manual"
    return f"{lang_name} ({transcript.language_code}) [{kind}]"


def is_mostly_english(text: str, threshold: float = 0.70) -> bool:
    """Return True if alphabetic characters are predominantly ASCII Latin letters.

    Helps detect mislabeled YouTube caption tracks (e.g. Bengali text tagged as
    ``en``) before feeding them to an English-only summarization model.
    """
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return False
    ascii_letters = sum(1 for ch in letters if "a" <= ch.lower() <= "z")
    return (ascii_letters / len(letters)) >= threshold


def _english_sort_key(transcript) -> tuple[int, int, int, int, str]:
    """Prefer clean/official English tracks over test/mislabeled ones, manual first."""
    code = transcript.language_code
    name_lower = transcript.language.lower()
    is_testing_label = 1 if ("test" in name_lower or "nptel-testing" in name_lower) else 0
    is_generated = 1 if transcript.is_generated else 0
    is_official = 0 if ("official" in name_lower or "verified" in name_lower) else 1
    priority = (
        ENGLISH_PRIORITY.index(code)
        if code in ENGLISH_PRIORITY
        else len(ENGLISH_PRIORITY)
    )
    return (is_testing_label, is_generated, is_official, priority, code)


def _english_candidates(transcripts: list) -> list:
    """Return all English-labeled tracks ordered by preference."""
    english_tracks = [
        tr
        for tr in transcripts
        if tr.language_code == "en" or tr.language_code.startswith("en-")
    ]
    english_tracks.sort(key=_english_sort_key)
    return english_tracks


def select_transcript(transcripts: list, selected_label: str = DEFAULT_LANG_OPTION):
    """Pick the exact user-selected track, or the best strictly-English track."""
    if selected_label and selected_label != DEFAULT_LANG_OPTION:
        for tr in transcripts:
            if format_transcript_label(tr) == selected_label:
                return tr
        available = ", ".join(format_transcript_label(t) for t in transcripts) or "none"
        raise RuntimeError(
            f"Selected transcript '{selected_label}' is not available for this video.\n\n"
            f"Available options: {available}"
        )

    english_tracks = _english_candidates(transcripts)
    if not english_tracks:
        available = ", ".join(format_transcript_label(t) for t in transcripts) or "none"
        raise RuntimeError(
            "No English transcript was found for this video.\n\n"
            f"Available options: {available}\n\n"
            "Click 'Fetch Languages' to choose a transcript from the dropdown."
        )

    return english_tracks[0]


def _extract_caption_name(caption: dict) -> str:
    """Safely extract display name from a YouTube captionTrack entry."""
    name_obj = caption.get("name", {})
    runs = name_obj.get("runs")
    if runs and isinstance(runs, list) and runs[0].get("text"):
        return runs[0]["text"]
    return name_obj.get("simpleText") or caption.get("languageCode", "Unknown")


def list_transcripts(video_id: str) -> list:
    """List ALL available caption tracks for a video without losing duplicates.

    ``youtube-transcript-api``'s ``TranscriptList.build()`` stores tracks in a
    dict keyed by ``languageCode``, so when a video has multiple tracks sharing
    ``en`` (e.g. ``English - NPTEL Official``, ``English - NPTEL Verified``,
    ``English - NPTEL-Testing``), only the last one survives. Reading every
    entry from ``captionTracks`` directly preserves all tracks.
    """
    session = requests.Session()
    fetcher = TranscriptListFetcher(session, None)
    try:
        captions_json = fetcher._fetch_captions_json(video_id)
        return [
            Transcript(
                session,
                video_id,
                caption["baseUrl"].replace("&fmt=srv3", ""),
                _extract_caption_name(caption),
                caption["languageCode"],
                caption.get("kind", "") == "asr",
                [],
            )
            for caption in captions_json["captionTracks"]
        ]
    except (IpBlocked, RequestBlocked) as exc:
        raise RuntimeError(
            "YouTube temporarily rate-limited or blocked this request (HTTP 429).\n\n"
            "Wait a few minutes (or disconnect a VPN / try another network), or load "
            "a transcript manually using 'Load .txt' and 'Summarize Transcript'."
        ) from exc
    except TranscriptsDisabled as exc:
        raise RuntimeError("Transcripts/captions are disabled for this video.") from exc
    except (VideoUnavailable, InvalidVideoId) as exc:
        raise RuntimeError(
            "The video is unavailable or the video URL/ID is invalid."
        ) from exc
    except Exception as exc:
        raise RuntimeError(f"Error listing transcripts: {exc}") from exc


def fetch_transcript(
    video_id: str, selected_label: str = DEFAULT_LANG_OPTION
) -> tuple[str, str, list[str]]:
    """Fetch a single video transcript using a single list() API call.

    When using ``DEFAULT_LANG_OPTION``, checks English-labeled candidates in
    preference order and skips tracks whose text is not actually English
    (e.g. mislabeled uploader test captions).

    Returns ``(transcript_text, chosen_label, available_labels)``.
    Raises ``RuntimeError`` with a clear user-facing message on failure.
    """
    transcripts = list_transcripts(video_id)
    available_labels = [format_transcript_label(t) for t in transcripts]

    if selected_label and selected_label != DEFAULT_LANG_OPTION:
        candidates = [select_transcript(transcripts, selected_label)]
    else:
        candidates = _english_candidates(transcripts)
        if not candidates:
            available = ", ".join(available_labels) or "none"
            raise RuntimeError(
                "No English transcript was found for this video.\n\n"
                f"Available options: {available}\n\n"
                "Click 'Fetch Languages' to choose a transcript from the dropdown."
            )

    last_text = ""
    last_label = ""
    for chosen in candidates:
        chosen_label = format_transcript_label(chosen)
        try:
            fetched = chosen.fetch()
            text = " ".join(
                re.sub(r"\s+", " ", entry.text).strip()
                for entry in fetched
                if entry.text.strip()
            )
        except (IpBlocked, RequestBlocked) as exc:
            raise RuntimeError(
                "YouTube temporarily rate-limited or blocked this request (HTTP 429).\n\n"
                "Wait a few minutes (or disconnect a VPN / try another network), or load "
                "a transcript manually using 'Load .txt' and 'Summarize Transcript'."
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                f"Error fetching '{chosen_label}' transcript: {exc}"
            ) from exc

        last_text, last_label = text, chosen_label
        if (
            selected_label != DEFAULT_LANG_OPTION
            or is_mostly_english(text)
        ):
            return text, chosen_label, available_labels

    return last_text, last_label, available_labels


def split_into_chunks(text: str, max_chars: int = DEFAULT_CHUNK_CHARS) -> list[str]:
    """Split text into chunks without cutting words or sentences mid-way."""
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []
    if len(normalized) <= max_chars:
        return [normalized]

    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        if len(sentence) <= max_chars:
            candidate = f"{current} {sentence}".strip() if current else sentence
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    chunks.append(current)
                current = sentence
        else:
            # Sentence itself exceeds max_chars (common in auto-generated captions)
            if current:
                chunks.append(current)
                current = ""
            for word in sentence.split(" "):
                candidate = f"{current} {word}".strip() if current else word
                if len(candidate) <= max_chars:
                    current = candidate
                else:
                    if current:
                        chunks.append(current)
                    current = word

    if current:
        chunks.append(current)
    return chunks


def get_summarizer():
    """Thread-safe lazy loader for the Hugging Face summarization pipeline."""
    global _summarizer
    with _summarizer_lock:
        if _summarizer is None:
            from transformers import pipeline

            _summarizer = pipeline("summarization", model=MODEL_NAME)
        return _summarizer


def summarize_chunk(text: str, preset: str = "Balanced") -> str:
    """Summarize a single text chunk using the selected length preset."""
    words = text.split()
    if len(words) < 25:
        return text.strip()

    ratio, min_cap, max_cap = SUMMARY_PRESETS.get(preset, SUMMARY_PRESETS["Balanced"])
    target_max = max(min_cap + 10, min(max_cap, int(len(words) * ratio)))
    target_min = min(min_cap, max(10, target_max - 15))

    result = get_summarizer()(
        text,
        max_length=target_max,
        min_length=target_min,
        do_sample=False,
        truncation=True,
    )
    return result[0]["summary_text"].strip()


def format_notes_as_bullets(raw_summaries: list[str]) -> str:
    """Convert chunk summaries into clean, readable bullet-point notes."""
    bullets: list[str] = []
    for block in raw_summaries:
        for sentence in re.split(r"(?<=[.!?])\s+", block.strip()):
            cleaned = sentence.strip()
            if not cleaned:
                continue
            if cleaned[-1] not in ".!?":
                cleaned += "."
            bullets.append(f"- {cleaned}")
    return "\n".join(bullets)


def generate_notes(
    transcript: str,
    preset: str = "Balanced",
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
) -> str:
    """Chunk and summarize a full English transcript into bullet-point notes."""
    if not is_mostly_english(transcript):
        raise RuntimeError(
            "This transcript appears to be mostly non-English text "
            "(some YouTube videos have mislabeled 'en' caption tracks).\n\n"
            f"The local summarizer ({MODEL_NAME}) only supports English, so it was "
            "stopped to avoid garbled notes or token-limit errors.\n\n"
            "The full transcript is still available in the Transcript box below — "
            "choose an English transcript from the dropdown or paste an English "
            "transcript to summarize."
        )

    chunks = split_into_chunks(transcript)
    if not chunks:
        return ""

    if progress_callback:
        progress_callback(0, len(chunks), f"Loading model ({MODEL_NAME})...")
    get_summarizer()

    summaries: list[str] = []
    total = len(chunks)
    for idx, chunk in enumerate(chunks, start=1):
        if progress_callback:
            progress_callback(idx - 1, total, f"Summarizing chunk {idx}/{total}...")
        summary = summarize_chunk(chunk, preset=preset)
        if summary:
            summaries.append(summary)
        if progress_callback:
            progress_callback(idx, total, f"Summarized chunk {idx}/{total}")

    return format_notes_as_bullets(summaries)


def save_outputs(video_title: str, notes: str, transcript: str) -> tuple[Path, Path]:
    """Save notes and transcript to UTF-8 text files inside OUTPUT_DIR."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = sanitize_filename(video_title)
    notes_path = OUTPUT_DIR / f"{stem}_notes.txt"
    transcript_path = OUTPUT_DIR / f"{stem}_transcript.txt"

    notes_path.write_text(
        f"Title: {video_title}\n\n{notes}\n",
        encoding="utf-8",
    )
    transcript_path.write_text(
        f"Title: {video_title}\n\n{transcript}\n",
        encoding="utf-8",
    )
    return notes_path, transcript_path


# ---------------------------------------------------------------------------
# Desktop GUI
# ---------------------------------------------------------------------------


class YouTubeNoteMakerApp:
    """Dark-themed Tkinter desktop interface for YouTube Note Maker."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("YouTube Note Maker")
        self.root.geometry("920x740")
        self.root.minsize(820, 580)
        self.root.configure(bg=BG_MAIN)

        self._busy = False
        self._last_title = ""
        self._last_notes_path: Optional[Path] = None
        self._languages_video_id: Optional[str] = None
        self.action_buttons: list[tk.Button] = []

        self._build_ui()

    def _build_ui(self) -> None:
        # Header
        header = tk.Frame(self.root, bg=BG_MAIN)
        header.pack(fill=tk.X, padx=16, pady=(14, 6))

        tk.Label(
            header,
            text="YouTube Note Maker",
            font=("Segoe UI", 16, "bold"),
            bg=BG_MAIN,
            fg=FG_TEXT,
        ).pack(anchor="w")
        tk.Label(
            header,
            text="Fetch transcripts and generate local AI study notes from any YouTube video.",
            font=("Segoe UI", 9),
            bg=BG_MAIN,
            fg=FG_MUTED,
        ).pack(anchor="w")

        # Input row
        input_card = tk.Frame(self.root, bg=BG_PANEL, padx=12, pady=10)
        input_card.pack(fill=tk.X, padx=16, pady=(4, 8))

        tk.Label(
            input_card,
            text="YouTube URL or Video ID:",
            font=("Segoe UI", 9, "bold"),
            bg=BG_PANEL,
            fg=FG_TEXT,
        ).grid(row=0, column=0, sticky="w", padx=(0, 8))

        self.url_entry = tk.Entry(
            input_card,
            font=("Segoe UI", 10),
            bg=BG_INPUT,
            fg=FG_TEXT,
            insertbackground=FG_TEXT,
            relief=tk.FLAT,
        )
        self.url_entry.grid(row=0, column=1, sticky="ew", ipady=5, padx=(0, 12))
        self.url_entry.bind("<Return>", lambda _event: self.on_generate_notes())

        tk.Label(
            input_card,
            text="Length:",
            font=("Segoe UI", 9, "bold"),
            bg=BG_PANEL,
            fg=FG_TEXT,
        ).grid(row=0, column=2, sticky="w", padx=(0, 6))

        self.preset_var = tk.StringVar(value="Balanced")
        self.preset_menu = ttk.Combobox(
            input_card,
            textvariable=self.preset_var,
            values=list(SUMMARY_PRESETS.keys()),
            state="readonly",
            width=10,
        )
        self.preset_menu.grid(row=0, column=3, sticky="e")

        tk.Label(
            input_card,
            text="Transcript Language:",
            font=("Segoe UI", 9, "bold"),
            bg=BG_PANEL,
            fg=FG_TEXT,
        ).grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(8, 0))

        self.lang_var = tk.StringVar(value=DEFAULT_LANG_OPTION)
        self.lang_menu = ttk.Combobox(
            input_card,
            textvariable=self.lang_var,
            values=[DEFAULT_LANG_OPTION],
            state="readonly",
        )
        self.lang_menu.grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=(8, 0))

        self.btn_languages = tk.Button(
            input_card,
            text="Fetch Languages",
            command=self.on_fetch_languages,
            bg=ACCENT_GRAY,
            fg=FG_TEXT,
            activebackground="#5A5E66",
            activeforeground=FG_TEXT,
            disabledforeground="#888888",
            relief=tk.FLAT,
            padx=10,
            pady=3,
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        self.btn_languages.grid(row=1, column=2, columnspan=2, sticky="ew", pady=(8, 0))
        input_card.columnconfigure(1, weight=1)

        # Action buttons
        btn_row = tk.Frame(self.root, bg=BG_MAIN)
        btn_row.pack(fill=tk.X, padx=16, pady=(2, 8))

        self.btn_generate = self._make_button(
            btn_row, "Generate Notes", self.on_generate_notes, ACCENT_BLUE
        )
        self.btn_view = self._make_button(
            btn_row, "View Transcript", self.on_view_transcript, ACCENT_BLUE
        )
        self.btn_load = self._make_button(
            btn_row, "Load .txt", self.on_load_file, ACCENT_GRAY
        )
        self.btn_summarize = self._make_button(
            btn_row, "Summarize Transcript", self.on_summarize_existing, ACCENT_GREEN
        )
        self.action_buttons = [
            self.btn_generate,
            self.btn_view,
            self.btn_load,
            self.btn_summarize,
            self.btn_languages,
        ]

        # Utility buttons on the right
        tk.Button(
            btn_row,
            text="Clear",
            command=self.on_clear,
            bg=ACCENT_GRAY,
            fg=FG_TEXT,
            activebackground="#5A5E66",
            activeforeground=FG_TEXT,
            relief=tk.FLAT,
            padx=8,
            pady=5,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side=tk.RIGHT, padx=(4, 0))

        tk.Button(
            btn_row,
            text="Save Notes As...",
            command=self.on_save_as,
            bg=ACCENT_GRAY,
            fg=FG_TEXT,
            activebackground="#5A5E66",
            activeforeground=FG_TEXT,
            relief=tk.FLAT,
            padx=8,
            pady=5,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side=tk.RIGHT, padx=4)

        tk.Button(
            btn_row,
            text="Copy Notes",
            command=self.on_copy_notes,
            bg=ACCENT_GRAY,
            fg=FG_TEXT,
            activebackground="#5A5E66",
            activeforeground=FG_TEXT,
            relief=tk.FLAT,
            padx=8,
            pady=5,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side=tk.RIGHT, padx=4)

        # Generated Notes panel
        notes_header = tk.Frame(self.root, bg=BG_MAIN)
        notes_header.pack(fill=tk.X, padx=16, pady=(4, 2))
        tk.Label(
            notes_header,
            text="Generated Notes",
            font=("Segoe UI", 10, "bold"),
            bg=BG_MAIN,
            fg=FG_TEXT,
        ).pack(side=tk.LEFT)
        self.title_label = tk.Label(
            notes_header,
            text="",
            font=("Segoe UI", 9),
            bg=BG_MAIN,
            fg=FG_MUTED,
        )
        self.title_label.pack(side=tk.RIGHT)

        self.notes_text = self._make_text_area(height=12)

        # Transcript panel
        tk.Label(
            self.root,
            text="Transcript (fetched, loaded, or pasted)",
            font=("Segoe UI", 10, "bold"),
            bg=BG_MAIN,
            fg=FG_TEXT,
            anchor="w",
        ).pack(fill=tk.X, padx=16, pady=(8, 2))

        self.transcript_text = self._make_text_area(height=9)

        # Status bar & progress bar
        status_frame = tk.Frame(self.root, bg=BG_PANEL, padx=12, pady=6)
        status_frame.pack(fill=tk.X, side=tk.BOTTOM)

        self.status_var = tk.StringVar(value="Ready.")
        tk.Label(
            status_frame,
            textvariable=self.status_var,
            font=("Segoe UI", 9),
            bg=BG_PANEL,
            fg=FG_MUTED,
            anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.progress = ttk.Progressbar(
            status_frame, mode="determinate", length=200
        )
        self.progress.pack(side=tk.RIGHT, padx=(10, 0))

    def _make_button(
        self, parent: tk.Widget, text: str, command: Callable[[], None], color: str
    ) -> tk.Button:
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            bg=color,
            fg=FG_TEXT,
            activebackground=color,
            activeforeground=FG_TEXT,
            disabledforeground="#888888",
            relief=tk.FLAT,
            padx=10,
            pady=5,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        btn.pack(side=tk.LEFT, padx=(0, 6))
        return btn

    def _make_text_area(self, height: int) -> tk.Text:
        frame = tk.Frame(self.root, bg=BG_INPUT)
        frame.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 2))

        scrollbar = tk.Scrollbar(frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        text_widget = tk.Text(
            frame,
            wrap=tk.WORD,
            height=height,
            bg=BG_INPUT,
            fg=FG_TEXT,
            insertbackground=FG_TEXT,
            relief=tk.FLAT,
            padx=10,
            pady=8,
            font=("Segoe UI", 10),
            yscrollcommand=scrollbar.set,
        )
        text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=text_widget.yview)
        return text_widget

    # -- Thread-safe UI helpers ---------------------------------------------

    def _set_busy(self, busy: bool, message: str = "") -> None:
        self._busy = busy
        state = tk.DISABLED if busy else tk.NORMAL
        for btn in self.action_buttons:
            btn.config(state=state)
        if message:
            self.status_var.set(message)
        if not busy:
            self.progress.stop()
            self.progress.config(mode="determinate")

    def _update_progress(self, current: int, total: int, message: str) -> None:
        def apply() -> None:
            self.status_var.set(message)
            if total > 0:
                self.progress.config(mode="determinate", maximum=total, value=current)

        self.root.after(0, apply)

    def _run_in_background(self, target: Callable[[], None]) -> None:
        threading.Thread(target=target, daemon=True).start()

    def _effective_language(self, video_id: str) -> str:
        """Reset to default English preference when switching to a different video."""
        if self._languages_video_id != video_id:
            return DEFAULT_LANG_OPTION
        return self.lang_var.get() or DEFAULT_LANG_OPTION

    def _set_language_options(
        self, video_id: str, available_labels: list[str], selected: Optional[str] = None
    ) -> None:
        self._languages_video_id = video_id
        options = [DEFAULT_LANG_OPTION, *available_labels]
        self.lang_menu.config(values=options)
        if selected and selected in options:
            self.lang_var.set(selected)
        elif self.lang_var.get() not in options:
            self.lang_var.set(DEFAULT_LANG_OPTION)

    # -- Actions ------------------------------------------------------------

    def on_fetch_languages(self) -> None:
        if self._busy:
            return
        video_id = extract_video_id(self.url_entry.get())
        if not video_id:
            messagebox.showwarning(
                "Input Error", "Please enter a valid YouTube URL or 11-character video ID."
            )
            return

        self._set_busy(True, "Fetching available transcript languages...")
        self.progress.config(mode="indeterminate")
        self.progress.start(12)

        def worker() -> None:
            try:
                transcripts = list_transcripts(video_id)
                labels = [format_transcript_label(t) for t in transcripts]
                try:
                    preferred = format_transcript_label(select_transcript(transcripts))
                except RuntimeError:
                    preferred = labels[0] if labels else DEFAULT_LANG_OPTION

                def on_done() -> None:
                    self._set_language_options(video_id, labels, selected=preferred)
                    self._set_busy(
                        False,
                        f"Found {len(labels)} transcript track(s). Selected: {preferred}",
                    )

                self.root.after(0, on_done)
            except Exception as exc:
                msg = str(exc)
                self.root.after(0, lambda: self._handle_error("Language Error", msg))

        self._run_in_background(worker)

    def on_view_transcript(self) -> None:
        if self._busy:
            return
        video_id = extract_video_id(self.url_entry.get())
        if not video_id:
            messagebox.showwarning(
                "Input Error", "Please enter a valid YouTube URL or 11-character video ID."
            )
            return

        selected_lang = self._effective_language(video_id)
        self._set_busy(True, "Fetching transcript...")
        self.progress.config(mode="indeterminate")
        self.progress.start(12)

        def worker() -> None:
            try:
                title = fetch_video_title(video_id)
                transcript, chosen_label, available_labels = fetch_transcript(
                    video_id, selected_lang
                )
                words = len(transcript.split())

                def on_done() -> None:
                    self._last_title = title
                    self.title_label.config(text=title)
                    self._set_language_options(
                        video_id, available_labels, selected=chosen_label
                    )
                    self.transcript_text.delete(1.0, tk.END)
                    self.transcript_text.insert(tk.END, transcript)
                    self._set_busy(
                        False, f"Transcript loaded: {chosen_label} ({words:,} words)."
                    )

                self.root.after(0, on_done)
            except Exception as exc:
                msg = str(exc)
                self.root.after(0, lambda: self._handle_error("Transcript Error", msg))

        self._run_in_background(worker)

    def on_generate_notes(self) -> None:
        if self._busy:
            return
        video_id = extract_video_id(self.url_entry.get())
        if not video_id:
            messagebox.showwarning(
                "Input Error", "Please enter a valid YouTube URL or 11-character video ID."
            )
            return

        preset = self.preset_var.get()
        selected_lang = self._effective_language(video_id)
        self._set_busy(True, "Fetching video title and transcript...")
        self.progress.config(mode="indeterminate")
        self.progress.start(12)

        def worker() -> None:
            try:
                title = fetch_video_title(video_id)
                transcript, chosen_label, available_labels = fetch_transcript(
                    video_id, selected_lang
                )

                def show_transcript() -> None:
                    self._last_title = title
                    self.title_label.config(text=title)
                    self._set_language_options(
                        video_id, available_labels, selected=chosen_label
                    )
                    self.transcript_text.delete(1.0, tk.END)
                    self.transcript_text.insert(tk.END, transcript)
                    self.progress.stop()
                    self.progress.config(mode="determinate", value=0)

                self.root.after(0, show_transcript)

                notes = generate_notes(
                    transcript,
                    preset=preset,
                    progress_callback=self._update_progress,
                )
                notes_path, _ = save_outputs(title, notes, transcript)

                def on_done() -> None:
                    self._last_notes_path = notes_path
                    self.notes_text.delete(1.0, tk.END)
                    self.notes_text.insert(tk.END, f"Title: {title}\n\n{notes}")
                    self._set_busy(
                        False, f"Done ({chosen_label})! Saved to {notes_path.name}"
                    )
                    messagebox.showinfo(
                        "Success", f"Notes and transcript saved to:\n{OUTPUT_DIR}"
                    )

                self.root.after(0, on_done)
            except Exception as exc:
                msg = str(exc)
                self.root.after(0, lambda: self._handle_error("Error", msg))

        self._run_in_background(worker)

    def on_summarize_existing(self) -> None:
        if self._busy:
            return
        transcript = self.transcript_text.get(1.0, tk.END).strip()
        if not transcript:
            messagebox.showwarning("Input Error", "Paste or load a transcript first.")
            return

        video_id = extract_video_id(self.url_entry.get())
        preset = self.preset_var.get()
        self._set_busy(True, "Preparing to summarize transcript...")

        def worker() -> None:
            try:
                title = (
                    fetch_video_title(video_id)
                    if video_id
                    else (self._last_title or "Manual Transcript")
                )
                notes = generate_notes(
                    transcript,
                    preset=preset,
                    progress_callback=self._update_progress,
                )
                notes_path, _ = save_outputs(title, notes, transcript)

                def on_done() -> None:
                    self._last_title = title
                    self._last_notes_path = notes_path
                    self.title_label.config(text=title)
                    self.notes_text.delete(1.0, tk.END)
                    self.notes_text.insert(tk.END, f"Title: {title}\n\n{notes}")
                    self._set_busy(False, f"Done! Saved to {notes_path.name}")
                    messagebox.showinfo(
                        "Success", f"Notes and transcript saved to:\n{OUTPUT_DIR}"
                    )

                self.root.after(0, on_done)
            except Exception as exc:
                msg = str(exc)
                self.root.after(0, lambda: self._handle_error("Summarization Error", msg))

        self._run_in_background(worker)

    def on_load_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Open Transcript File",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            content = Path(path).read_text(encoding="utf-8").strip()
        except Exception as exc:
            messagebox.showerror("File Error", f"Could not read file: {exc}")
            return
        self._last_title = Path(path).stem
        self.title_label.config(text=self._last_title)
        self.transcript_text.delete(1.0, tk.END)
        self.transcript_text.insert(tk.END, content)
        self.status_var.set(f"Loaded {Path(path).name} ({len(content.split()):,} words).")

    def on_copy_notes(self) -> None:
        notes = self.notes_text.get(1.0, tk.END).strip()
        if not notes:
            messagebox.showinfo("Nothing to Copy", "Generate notes first.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(notes)
        self.status_var.set("Notes copied to clipboard.")

    def on_save_as(self) -> None:
        notes = self.notes_text.get(1.0, tk.END).strip()
        if not notes:
            messagebox.showinfo("Nothing to Save", "Generate notes first.")
            return
        default_name = (
            f"{sanitize_filename(self._last_title)}_notes.txt"
            if self._last_title
            else "notes.txt"
        )
        path = filedialog.asksaveasfilename(
            title="Save Notes As",
            defaultextension=".txt",
            initialfile=default_name,
            filetypes=[("Text files", "*.txt"), ("Markdown files", "*.md"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            Path(path).write_text(notes + "\n", encoding="utf-8")
            self.status_var.set(f"Saved notes to {Path(path).name}.")
        except Exception as exc:
            messagebox.showerror("Save Error", f"Could not save file: {exc}")

    def on_clear(self) -> None:
        if self._busy:
            return
        self.url_entry.delete(0, tk.END)
        self.notes_text.delete(1.0, tk.END)
        self.transcript_text.delete(1.0, tk.END)
        self.title_label.config(text="")
        self._last_title = ""
        self._languages_video_id = None
        self.lang_menu.config(values=[DEFAULT_LANG_OPTION])
        self.lang_var.set(DEFAULT_LANG_OPTION)
        self.progress.config(value=0)
        self.status_var.set("Ready.")

    def _handle_error(self, title: str, message: str) -> None:
        self._set_busy(False, "Error — see dialog for details.")
        messagebox.showerror(title, message)


def main() -> None:
    root = tk.Tk()
    YouTubeNoteMakerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
