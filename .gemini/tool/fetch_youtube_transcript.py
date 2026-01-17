#!/usr/bin/env python3
import argparse
import sys
from youtube_transcript_api import YouTubeTranscriptApi

def fetch_transcript(video_id_or_url: str) -> str:
    """
    Fetches the transcript for a given YouTube video ID or URL.
    Returns the transcript as a single string.
    """
    # Simple extraction of ID if full URL is given
    if "v=" in video_id_or_url:
        video_id = video_id_or_url.split("v=")[1].split("&")[0]
    elif "youtu.be/" in video_id_or_url:
        video_id = video_id_or_url.split("youtu.be/")[1].split("?")[0]
    else:
        video_id = video_id_or_url

    try:
        # Based on local environment testing, instantiation is required for this version
        # of the library, or at least it's the reliable path found.
        api = YouTubeTranscriptApi()
        transcript = api.fetch(video_id)
        
        full_text = []
        for entry in transcript:
            # Handle both object (with .text) and dict (with ['text'])
            if hasattr(entry, 'text'):
                    full_text.append(entry.text)
            elif isinstance(entry, dict) and 'text' in entry:
                    full_text.append(entry['text'])
        
        return "\n".join(full_text)

    except AttributeError:
         # Fallback to static method if instance method fails (older versions)
        transcript_list = YouTubeTranscriptApi.get_transcript(video_id)
        full_text = []
        for entry in transcript_list:
            if isinstance(entry, dict) and 'text' in entry:
                full_text.append(entry['text'])
        return "\n".join(full_text)

    except Exception as e:
        raise RuntimeError(f"Failed to fetch transcript: {e}")

def main():
    parser = argparse.ArgumentParser(description="Fetch YouTube video transcript.")
    parser.add_argument("video_id", help="YouTube Video ID or URL")
    parser.add_argument("-o", "--output", help="Output file path")
    
    args = parser.parse_args()
    
    try:
        text = fetch_transcript(args.video_id)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(text)
            print(f"Transcript saved to {args.output}")
        else:
            print(text)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
