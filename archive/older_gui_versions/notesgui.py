import re
import tkinter as tk
from tkinter import messagebox
from transformers import pipeline
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    InvalidVideoId,
    IpBlocked,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
)

_summarizer = None


def extract_video_id(value):
    value = value.strip()
    if re.fullmatch(r"[0-9A-Za-z_-]{11}", value):
        return value
    match = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([0-9A-Za-z_-]{11})", value)
    return match.group(1) if match else None


# Function to get YouTube transcript
def get_youtube_transcript(video_id):
    try:
        fetched = YouTubeTranscriptApi().fetch(video_id)
        return " ".join(entry.text for entry in fetched)
    except (IpBlocked, RequestBlocked):
        messagebox.showerror(
            "Rate Limited",
            "YouTube temporarily blocked or rate-limited this request (HTTP 429).\n\n"
            "Wait a bit, disconnect any VPN, or try another network.",
        )
        return None
    except TranscriptsDisabled:
        messagebox.showerror("Error", "Transcripts/captions are disabled for this video.")
        return None
    except NoTranscriptFound:
        messagebox.showerror("Error", "No English transcript was found for this video.")
        return None
    except (VideoUnavailable, InvalidVideoId):
        messagebox.showerror("Error", "The video is unavailable or the video ID/URL is invalid.")
        return None
    except Exception as e:
        messagebox.showerror("Error", f"Error fetching transcript: {e}")
        return None


def get_summarizer():
    global _summarizer
    if _summarizer is None:
        _summarizer = pipeline("summarization", model="sshleifer/distilbart-cnn-12-6")
    return _summarizer


# Function to summarize the text
def summarize_text(text, max_length=None):
    words = text.split()
    if len(words) < 25:
        return text.strip()
    if max_length is None:
        max_length = min(150, max(40, int(len(words) * 0.6)))
    min_length = min(30, max(10, max_length - 10))
    summary = get_summarizer()(text, max_length=max_length, min_length=min_length, do_sample=False)
    return summary[0]["summary_text"]


# Function to make notes from YouTube video
def make_notes_from_youtube():
    video_id = extract_video_id(video_id_entry.get())
    if not video_id:
        messagebox.showwarning("Input Error", "Please enter a valid YouTube video ID or URL.")
        return

    transcript = get_youtube_transcript(video_id)

    if transcript:
        chunk_size = 1000
        transcript_chunks = [transcript[i:i + chunk_size] for i in range(0, len(transcript), chunk_size)]

        notes = ""
        for chunk in transcript_chunks:
            chunk_summary = summarize_text(chunk)
            if chunk_summary:
                notes += chunk_summary + "\n\n"

        # Write notes to a text file
        with open("notes.txt", "w", encoding="utf-8") as notes_file:
            for line in notes.split("\n"):
                for sentence in line.split("."):
                    sentence = sentence.strip()
                    if sentence:
                        notes_file.write(sentence + "\n")

        # Write transcript to a separate text file
        with open("transcript.txt", "w", encoding="utf-8") as transcript_file:
            for line in transcript.split("\n"):
                for sentence in line.split("."):
                    sentence = sentence.strip()
                    if sentence:
                        transcript_file.write(sentence + "\n")

        # Display generated notes in the text box
        notes_text.delete(1.0, tk.END)
        notes_text.insert(tk.END, notes)
        messagebox.showinfo("Success", "Notes and transcript have been written to files.")


# Set up the GUI
app = tk.Tk()
app.title("YouTube Note Maker")
app.geometry("600x400")
app.configure(bg="#2E2E2E")  # Dark mode background

# Input for video ID
tk.Label(app, text="YouTube Video ID:", bg="#2E2E2E", fg="white").pack(pady=10)
video_id_entry = tk.Entry(app, width=50)
video_id_entry.pack(pady=5)

# Button to generate notes
generate_button = tk.Button(app, text="Generate Notes", command=make_notes_from_youtube, bg="#007ACC", fg="white")
generate_button.pack(pady=20)

# Text area to display generated notes
notes_text = tk.Text(app, wrap=tk.WORD, height=15, bg="#1C1C1C", fg="white")
notes_text.pack(pady=10, padx=10, fill=tk.BOTH, expand=True)

# Start the GUI event loop
app.mainloop()
