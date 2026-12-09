from transformers import pipeline
from youtube_transcript_api import YouTubeTranscriptApi


def get_youtube_transcript(video_id):
    """
    Fetch the transcript of a YouTube video using the video ID.

    Parameters:
    video_id (str): The YouTube video ID.

    Returns:
    transcript_text (str): The transcript of the video as plain text.
    """
    try:
        transcript_list = YouTubeTranscriptApi.get_transcript(video_id)
        # Join the transcript into a single string
        transcript_text = " ".join([entry['text'] for entry in transcript_list])
        return transcript_text
    except Exception as e:
        print(f"Error fetching transcript: {e}")
        return None


def summarize_text(text, max_length=None):
    """
    Summarize the given text using a pre-trained transformer model.

    Parameters:
    text (str): The text to summarize.
    max_length (int): Maximum length of the summary (Optional).

    Returns:
    summary (str): Summarized notes.
    """
    summarizer = pipeline("summarization", model="sshleifer/distilbart-cnn-12-6")
    if not max_length:
        max_length = int(len(text) * 0.6)

    summary = summarizer(text, max_length=max_length, min_length=30, do_sample=False)
    return summary[0]['summary_text']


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
            notes += summarize_text(chunk) + "\n\n"

        # Write notes to a text file
        with open("notes.txt", "w") as notes_file:
            for line in notes.split('\n'):
                # Write each sentence on a new line
                for sentence in line.split('.'):
                    sentence = sentence.strip()  # Remove leading/trailing whitespace
                    if sentence:  # Avoid writing empty sentences
                        notes_file.write(sentence + '\n')  # Write sentence and add a new line

        # Write transcript to a separate text file
        with open("transcript.txt", "w") as transcript_file:
            for line in transcript.split('\n'):
                # Write each sentence on a new line
                for sentence in line.split('.'):
                    sentence = sentence.strip()  # Remove leading/trailing whitespace
                    if sentence:  # Avoid writing empty sentences
                        transcript_file.write(sentence + '\n')  # Write sentence and add a new line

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
