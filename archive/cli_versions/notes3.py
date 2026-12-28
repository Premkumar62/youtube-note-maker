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


def get_youtube_transcript(video_id):
    """
    Fetch the transcript of a YouTube video using the video ID.

    Parameters:
    video_id (str): The YouTube video ID.

    Returns:
    transcript_text (str): The transcript of the video as plain text.
    """
    try:
        fetched = YouTubeTranscriptApi().fetch(video_id)
        return " ".join(entry.text for entry in fetched)
    except (IpBlocked, RequestBlocked):
        print("YouTube temporarily blocked or rate-limited this request (HTTP 429).")
        return None
    except TranscriptsDisabled:
        print("Transcripts/captions are disabled for this video.")
        return None
    except NoTranscriptFound:
        print("No English transcript was found for this video.")
        return None
    except (VideoUnavailable, InvalidVideoId):
        print("The video is unavailable or the video ID is invalid.")
        return None
    except Exception as e:
        print(f"Error fetching transcript: {e}")
        return None


def get_summarizer():
    global _summarizer
    if _summarizer is None:
        _summarizer = pipeline("summarization", model="sshleifer/distilbart-cnn-12-6")
    return _summarizer


def summarize_text(text, max_length=None):
    """
    Summarize the given text using a pre-trained transformer model.

    Parameters:
    text (str): The text to summarize.
    max_length (int): Maximum length of the summary (Optional).

    Returns:
    summary (str): Summarized notes.
    """
    words = text.split()
    if len(words) < 25:
        return text.strip()
    if max_length is None:
        max_length = min(150, max(40, int(len(words) * 0.6)))
    min_length = min(30, max(10, max_length - 10))
    summary = get_summarizer()(text, max_length=max_length, min_length=min_length, do_sample=False)
    return summary[0]["summary_text"]


def make_notes_from_youtube(video_id):
    """
    Fetch transcript from YouTube video and summarize it to make notes.

    Parameters:
    video_id (str): YouTube video ID.

    Returns:
    summary (str): Summarized notes from the video transcript.
    """
    transcript = get_youtube_transcript(video_id)

    if transcript:
        print("Transcript fetched successfully!")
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

        print("Notes have been written to notes.txt.")
        print("Transcript has been written to transcript.txt.")
        return notes
    else:
        return "Transcript not available."


# Example usage:
if __name__ == "__main__":
    video_id = 'gZjiHYH-jd0'  # Replace with the actual YouTube video ID
    notes = make_notes_from_youtube(video_id)
    print("Generated Notes:\n", notes)
