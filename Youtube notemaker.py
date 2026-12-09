import tkinter as tk
from tkinter import messagebox
from transformers import pipeline
from youtube_transcript_api import YouTubeTranscriptApi
import requests
import re

# Load the summarization model only once
summarizer = pipeline("summarization", model="sshleifer/distilbart-cnn-12-6")

# Your YouTube Data API key (replace with your actual key)
API_KEY = 'AIzaSyDJD8LzPrMHzrHuQ_SsW5VTJBHPMF9hMRU'


# Function to extract video ID from YouTube URL
def extract_video_id(url):
    video_id_match = re.search(r"(?:v=|\/)([0-9A-Za-z_-]{11}).*", url)
    return video_id_match.group(1) if video_id_match else None


# Function to get YouTube video title using YouTube Data API
def get_youtube_video_title(video_id):
    try:
        url = f"https://www.googleapis.com/youtube/v3/videos?part=snippet&id={video_id}&key={API_KEY}"
        response = requests.get(url)
        response.raise_for_status()
        video_info = response.json()
        title = video_info['items'][0]['snippet']['title']
        return title
    except Exception as e:
        messagebox.showerror("Error", f"Error fetching video title: {e}")
        return None


# Function to get YouTube transcript
def get_youtube_transcript(video_id):
    try:
        transcript_list = YouTubeTranscriptApi.get_transcript(video_id)
        transcript_text = " ".join([entry['text'] for entry in transcript_list])
        return transcript_text
    except Exception as e:
        messagebox.showerror("Error", f"Error fetching transcript: {e}")
        return None


# Function to summarize the text
def summarize_text(text, max_length=None):
    if not max_length:
        max_length = int(len(text) * 0.6)
    try:
        summary = summarizer(text, max_length=max_length, min_length=30, do_sample=False)
        return summary[0]['summary_text']
    except Exception as e:
        messagebox.showerror("Error", f"Error summarizing text: {e}")
        return ""


# Function to make notes from YouTube video with title
def make_notes_from_youtube():
    video_url = video_url_entry.get().strip()

    if not video_url:
        messagebox.showwarning("Input Error", "Please enter a valid YouTube video link.")
        return

    # Extract video ID from the URL
    video_id = extract_video_id(video_url)
    if not video_id:
        messagebox.showerror("Error", "Invalid YouTube link. Please enter a valid YouTube video link.")
        return

    # Get video title
    video_title = get_youtube_video_title(video_id)
    if not video_title:
        return

    # Get transcript
    transcript = get_youtube_transcript(video_id)
    if transcript:
        chunk_size = 1000
        transcript_chunks = [transcript[i:i + chunk_size] for i in range(0, len(transcript), chunk_size)]

        notes = ""
        for chunk in transcript_chunks:
            notes += summarize_text(chunk) + "\n\n"

        # Write title, notes, and transcript to files
        with open("notes.txt", "w") as notes_file:
            notes_file.write(f"Title: {video_title}\n\n")
            for line in notes.split('\n'):
                for sentence in line.split('.'):
                    sentence = sentence.strip()
                    if sentence:
                        notes_file.write(sentence + '\n')

        with open("transcript.txt", "w") as transcript_file:
            for line in transcript.split('\n'):
                for sentence in line.split('.'):
                    sentence = sentence.strip()
                    if sentence:
                        transcript_file.write(sentence + '\n')

        # Display title and notes in the text box
        notes_text.delete(1.0, tk.END)
        notes_text.insert(tk.END, f"Title: {video_title}\n\n{notes}")
        messagebox.showinfo("Success", "Notes created successfully.")


# Function to view transcript in the text area
def view_transcript():
    video_url = video_url_entry.get().strip()
    if not video_url:
        messagebox.showwarning("Input Error", "Please enter a valid YouTube video link.")
        return

    # Extract video ID from the URL
    video_id = extract_video_id(video_url)
    if not video_id:
        messagebox.showerror("Error", "Invalid YouTube link. Please enter a valid YouTube video link.")
        return

    transcript = get_youtube_transcript(video_id)

    if transcript:
        transcript_text.delete(1.0, tk.END)
        transcript_text.insert(tk.END, transcript)
    else:
        transcript_text.delete(1.0, tk.END)
        messagebox.showwarning("Warning", "Transcript could not be fetched.")


# Set up the GUI
app = tk.Tk()
app.title("YouTube Note Maker")
app.geometry("600x600")
app.configure(bg="#2E2E2E")

tk.Label(app, text="YouTube Video Link:", bg="#2E2E2E", fg="white").pack(pady=10)
video_url_entry = tk.Entry(app, width=50)
video_url_entry.pack(pady=5)

generate_button = tk.Button(app, text="Generate Notes", command=make_notes_from_youtube, bg="#007ACC", fg="white")
generate_button.pack(pady=20)

transcript_button = tk.Button(app, text="View Transcript", command=view_transcript, bg="#007ACC", fg="white")
transcript_button.pack(pady=10)

notes_text = tk.Text(app, wrap=tk.WORD, height=10, bg="#1C1C1C", fg="white")
notes_text.pack(pady=10, padx=10, fill=tk.BOTH, expand=True)

transcript_text = tk.Text(app, wrap=tk.WORD, height=10, bg="#1C1C1C", fg="white")
transcript_text.pack(pady=10, padx=10, fill=tk.BOTH, expand=True)

app.mainloop()
