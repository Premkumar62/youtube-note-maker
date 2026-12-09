import tkinter as tk
from tkinter import messagebox
from transformers import pipeline
from youtube_transcript_api import YouTubeTranscriptApi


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
    summarizer = pipeline("summarization", model="sshleifer/distilbart-cnn-12-6")
    if not max_length:
        max_length = int(len(text) * 0.6)

    summary = summarizer(text, max_length=max_length, min_length=30, do_sample=False)
    return summary[0]['summary_text']


# Function to make notes from YouTube video
def make_notes_from_youtube():
    video_id = video_id_entry.get().strip()
    if not video_id:
        messagebox.showwarning("Input Error", "Please enter a valid YouTube video ID.")
        return

    transcript = get_youtube_transcript(video_id)

    if transcript:
        chunk_size = 1000
        transcript_chunks = [transcript[i:i + chunk_size] for i in range(0, len(transcript), chunk_size)]

        notes = ""
        for chunk in transcript_chunks:
            notes += summarize_text(chunk) + "\n\n"

        # Write notes to a text file
        with open("notes.txt", "w") as notes_file:
            for line in notes.split('\n'):
                for sentence in line.split('.'):
                    sentence = sentence.strip()
                    if sentence:
                        notes_file.write(sentence + '\n')

        # Write transcript to a separate text file
        with open("transcript.txt", "w") as transcript_file:
            for line in transcript.split('\n'):
                for sentence in line.split('.'):
                    sentence = sentence.strip()
                    if sentence:
                        transcript_file.write(sentence + '\n')

        # Display generated notes in the text box
        notes_text.delete(1.0, tk.END)  # Clear previous content
        notes_text.insert(tk.END, notes)  # Insert new notes
        messagebox.showinfo("Success", "Notes and transcript have been written to files.")


# Function to view transcript in the text area
def view_transcript():
    video_id = video_id_entry.get().strip()
    if not video_id:
        messagebox.showwarning("Input Error", "Please enter a valid YouTube video ID.")
        return

    transcript = get_youtube_transcript(video_id)

    if transcript:
        # Clear previous transcript content
        transcript_text.delete(1.0, tk.END)
        transcript_text.insert(tk.END, transcript)  # Insert new transcript
    else:
        transcript_text.delete(1.0, tk.END)  # Clear text area if no transcript
        messagebox.showwarning("Warning", "Transcript could not be fetched.")


# Set up the GUI
app = tk.Tk()
app.title("YouTube Note Maker")
app.geometry("600x600")
app.configure(bg="#2E2E2E")  # Dark mode background

# Input for video ID
tk.Label(app, text="YouTube Video ID:", bg="#2E2E2E", fg="white").pack(pady=10)
video_id_entry = tk.Entry(app, width=50)
video_id_entry.pack(pady=5)

# Button to generate notes
generate_button = tk.Button(app, text="Generate Notes", command=make_notes_from_youtube, bg="#007ACC", fg="white")
generate_button.pack(pady=20)

# Button to view transcript
transcript_button = tk.Button(app, text="View Transcript", command=view_transcript, bg="#007ACC", fg="white")
transcript_button.pack(pady=10)

# Text area to display generated notes
notes_text = tk.Text(app, wrap=tk.WORD, height=10, bg="#1C1C1C", fg="white")
notes_text.pack(pady=10, padx=10, fill=tk.BOTH, expand=True)

# Text area to display transcript
transcript_text = tk.Text(app, wrap=tk.WORD, height=10, bg="#1C1C1C", fg="white")
transcript_text.pack(pady=10, padx=10, fill=tk.BOTH, expand=True)

# Start the GUI event loop
app.mainloop()
