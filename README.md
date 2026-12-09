# Python Based YouTube Note Maker

A collection of standalone Python desktop and command-line experiments for generating study notes from YouTube videos and drawing basic electrical circuits.

## Included Tools

### YouTube Note Maker

The YouTube scripts fetch a video's transcript, divide it into chunks, and summarize it with the Hugging Face `sshleifer/distilbart-cnn-12-6` model.

GUI versions are available in:

- `Youtube notemaker.py` - accepts a full YouTube URL, fetches the video title, and includes both Generate Notes and View Transcript controls
- `notesgui.py` - accepts a YouTube video ID and provides a dark-themed notes interface
- `srinivas.py` - summarizes a configured YouTube video and saves its notes and transcript

The generated notes and transcript are saved beside the script as `notes.txt` and `transcript.txt`.

Command-line and library-style versions are available in:

- `Notes1.py`
- `Notes2.py`
- `notes3.py`
- `srinivas.py`
- `notemakermaths.py`

These variants expose `make_notes_from_youtube(video_id)`, summarize the transcript, print the generated notes, and may also write text output files.

### Circuit Editor

`NotemakerGUI.py` opens a Tkinter drawing studio for placing and dragging:

- Resistors
- Capacitors
- Inductors
- DC and AC voltage sources
- Ground symbols
- Diodes
- Ammeters
- Voltmeters
- Wires

It supports undo, clearing the canvas, loading an image, and exporting the canvas area to PNG or PDF.

## Requirements

- Windows
- Python 3.10 or later
- Internet access for YouTube transcripts, video metadata, and the first model download
- A PDF/image environment supported by Tkinter, Pillow, and ReportLab

Install the dependencies used across the scripts:

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install transformers youtube-transcript-api requests torch pillow reportlab
```

Tkinter is normally included with the standard Windows Python installer. If `tkinter` is unavailable, install Python again with the Tcl/Tk component enabled.

## Running the Applications

Run a YouTube GUI:

```powershell
python "Youtube notemaker.py"
```

Run a smaller GUI variant:

```powershell
python notesgui.py
```

Run a command-line variant:

```powershell
python Notes2.py
```

Edit the `video_id` in the `if __name__ == "__main__"` block of a command-line script, then run it.

Run the circuit editor:

```powershell
python NotemakerGUI.py
```

## Configuration

The scripts that fetch a video title use the YouTube Data API. The full-URL GUI contains an API key placeholder and should not be shared or committed to public repositories.

For a safer setup, replace the embedded key with an environment variable:

```powershell
$env:YOUTUBE_DATA_API_KEY = "your-api-key"
python "Youtube notemaker.py"
```

In the script, read it with:

```python
import os

API_KEY = os.getenv("YOUTUBE_DATA_API_KEY")
```

> The repository's current scripts contain embedded YouTube API credentials and should be rotated before publishing this project.

## Project Structure

```text
.
|-- Youtube notemaker.py  Full-URL GUI note maker
|-- notesgui.py            Video-ID GUI note maker
|-- NotemakerGUI.py        Tkinter circuit drawing editor
|-- srinivas.py            CLI summarizer with text-file output
|-- Notes1.py              Basic CLI summarizer
|-- Notes2.py              CLI summarizer with text-file output
|-- notes3.py              CLI summarizer variant
|-- notemakermaths.py      CLI summarizer variant
|-- notes.txt              Example generated notes
|-- transcript.txt         Example generated transcript
|-- .venv/                 Local virtual environment
`-- README.md
```

## Notes and Limitations

- Summaries depend on the quality of the video's transcript.
- Videos without captions or transcripts cannot be summarized.
- Hugging Face may download model files the first time a summarizer starts.
- Chunk-based summaries are concatenated rather than summarized again into one final document.
- The transcript API and Hugging Face APIs may change over time.
- The circuit editor uses `ImageGrab`, so PNG/PDF export is intended primarily for Windows.
- `NotemakerGUI.py` currently defines `_init_` instead of `__init__`; rename this method before first-time use of the circuit editor.
- Several scripts are independent experiments and may differ slightly in features.

## Troubleshooting

- **Model download fails:** confirm internet access and that the Hugging Face package can reach the model registry.
- **Transcript unavailable:** try another video or check that English or another supported transcript is enabled.
- **YouTube title lookup fails:** verify that `YOUTUBE_DATA_API_KEY` is valid and has YouTube Data API access enabled.
- **Tkinter window does not open:** confirm Python's Tcl/Tk support and run the script from an activated virtual environment.
