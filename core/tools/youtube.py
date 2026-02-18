"""YouTube transcript extraction tool."""

import json
import logging
import re

log = logging.getLogger(__name__)


def extract_video_id(url: str) -> str | None:
    """Extract YouTube video ID from various URL formats."""
    patterns = [
        r"(?:v=|/v/|youtu\.be/)([a-zA-Z0-9_-]{11})",
        r"(?:embed/)([a-zA-Z0-9_-]{11})",
        r"(?:shorts/)([a-zA-Z0-9_-]{11})",
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None


def get_transcript(video_url: str, lang: str = "en") -> dict:
    """Extract transcript from a YouTube video.

    Returns:
        {
            "video_id": "...",
            "segments": [{"text": "...", "start": 0.0, "duration": 2.5}, ...],
            "full_text": "...",
        }
    """
    video_id = extract_video_id(video_url)
    if not video_id:
        return {"error": f"Could not extract video ID from: {video_url}"}

    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        segments = YouTubeTranscriptApi.get_transcript(video_id, languages=[lang, "en"])
        full_text = " ".join(seg["text"] for seg in segments)

        return {
            "video_id": video_id,
            "segments": segments[:500],  # cap at 500 segments
            "full_text": full_text[:15000],  # cap at 15k chars
        }
    except ImportError:
        return {"error": "youtube-transcript-api not installed. Run: pip install youtube-transcript-api"}
    except Exception as e:
        log.warning("YouTube transcript extraction failed for %s: %s", video_id, e)
        return {"error": f"Could not extract transcript: {e}"}


# Tool definition for OpenAI function calling
TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "youtube_transcript",
        "description": "Extract the transcript/captions from a YouTube video. Use when the user asks to summarize, analyze, or search within a YouTube video.",
        "parameters": {
            "type": "object",
            "properties": {
                "video_url": {
                    "type": "string",
                    "description": "The YouTube video URL",
                },
                "lang": {
                    "type": "string",
                    "description": "Language code for transcript (default: en)",
                    "default": "en",
                },
            },
            "required": ["video_url"],
        },
    },
}
