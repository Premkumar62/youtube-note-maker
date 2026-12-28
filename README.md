# YouTube Note Maker

A Python desktop app that fetches a YouTube video's title and transcript, splits the transcript along sentence/word boundaries, summarizes it **locally** using Hugging Face's `sshleifer/distilbart-cnn-12-6` model, and exports structured bullet-point study notes.

## Features

- **Flexible input** — accepts full YouTube URLs (`watch`, `youtu.be`, `shorts`, `embed`, `live`) or raw 11-character video IDs. Press `Enter` to generate notes.
- **Responsive UI** — runs transcript fetching and ML inference on a background thread with live status updates and a progress bar so the window never freezes.
- **Smart chunking** — splits transcripts on sentence/word boundaries instead of slicing words mid-character.
- **Adjustable summary length** — choose **Concise**, **Balanced**, or **Detailed**.
- **Explicit transcript language selection** — reads every caption track directly (avoiding `youtube-transcript-api`'s duplicate `languageCode` overwrite bug when videos have multiple `en` tracks like NPTEL Official / Verified / Testing), prefers clean/official English, verifies text isn't mislabeled non-English, and lets you choose any track from the **Fetch Languages** dropdown.
- **Automatic title lookup** — uses YouTube's public oEmbed endpoint with no API key required (optional `YOUTUBE_DATA_API_KEY` support for Data API v3).
- **Resilient error handling & fallback** — clear messages for HTTP 429 rate limits, disabled captions, or missing transcripts (listing available languages), plus **Load .txt** and paste-to-summarize fallback.
- **Easy export** — saves only when you click **Save Notes As…** (`.txt` or `.md`, UTF-8), plus a **Copy Notes** button.
- **Privacy & security** — no hardcoded API keys; summarization runs locally after the first model download.

## Project Structure

```text
.
├── Youtube notemaker.py         # Main GUI application (entry point)
├── requirements.txt             # Python dependencies
├── .gitignore                   # Excludes venv, IDE files, and runtime outputs
├── README.md                    # Documentation
├── sample_output/               # Example output from a real run
│   ├── notes.txt
│   └── transcript.txt
└── archive/                     # Earlier iterations kept for reference
    ├── cli_versions/
    │   ├── Notes1.py            # Early CLI prototype (writes notes.txt)
    │   ├── Notes2.py            # Early CLI prototype (prints to console)
    │   └── notes3.py            # CLI prototype (writes notes + transcript)
    └── older_gui_versions/
        ├── notesgui.py          # Minimal early GUI
        ├── NotemakerGUI.py      # Intermediate GUI (no title lookup)
        └── notemakermaths.py    # Duplicate GUI variant
```

## How It Works

```text
YouTube URL / ID
       │
       ▼
extract_video_id() ──► fetch_video_title()  (oEmbed / optional Data API)
       │
       ▼
fetch_transcript()  (youtube-transcript-api v1.x)
       │
       ▼
split_into_chunks() (sentence / word boundary safe)
       │
       ▼
summarize_chunk()   (lazy-loaded DistilBART CNN 12-6 on worker thread)
       │
       ▼
format_notes_as_bullets() ──► GUI display (export via Save Notes As… / Copy Notes)
```

## Setup & Usage

**Requirements:** Python 3.10+, Tkinter (included with standard Windows Python), and internet access for fetching YouTube data and the first Hugging Face model download.

```powershell
# 1. Install dependencies
python -m pip install -r requirements.txt

# 2. Run the app
python "Youtube notemaker.py"
```

### Optional: Use YouTube Data API v3 for titles

No API key is required, since the app falls back to YouTube's public oEmbed endpoint. To use your own YouTube Data API key:

```powershell
$env:YOUTUBE_DATA_API_KEY = "your-api-key"
python "Youtube notemaker.py"
```

## Troubleshooting

- **HTTP 429 / Rate limited:** YouTube temporarily throttles automated transcript requests on some IPs or VPNs. Wait a few minutes, disconnect any VPN, or open the video's transcript in your browser and use **Load .txt** / paste + **Summarize Transcript**.
- **First run is slow:** Hugging Face downloads `sshleifer/distilbart-cnn-12-6` (~1.2 GB) once and caches it locally for future runs.
- **No English transcript:** Check the error message for available language codes or paste a transcript manually.
