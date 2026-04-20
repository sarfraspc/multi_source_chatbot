"""
YouTube parsing service for document ingestion.
Handles extraction of IDs, playlist metadata via yt-dlp, and transcripts securely.
"""

import yt_dlp
from urllib.parse import urlparse, parse_qs
from typing import List, Dict, Any
from youtube_transcript_api import YouTubeTranscriptApi


class YouTubeTranscriptError(Exception):
    """Custom exception raised when transcript retrieval fails."""
    pass


def extract_playlist_id(url: str) -> str:
    """
    Extracts the playlist ID from a YouTube URL.
    Supports both standard playlist URLs and watch URLs with an attached playlist.
    
    Args:
        url (str): The YouTube URL to parse.
        
    Returns:
        str: The extracted playlist ID.
        
    Raises:
        ValueError: If the URL is invalid or no playlist ID can be extracted.
    """
    if not url or not isinstance(url, str):
        raise ValueError("A valid URL string must be provided.")

    parsed_url = urlparse(url)

    if parsed_url.hostname in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
        # Support both /playlist?list=... and /watch?v=...&list=...
        if parsed_url.path in ('/playlist', '/watch'):
            query_params = parse_qs(parsed_url.query)
            playlist_ids = query_params.get('list')
            if playlist_ids:
                return playlist_ids[0]

    raise ValueError(f"Invalid or unsupported YouTube playlist URL: {url}")


def is_playlist_url(url: str) -> bool:
    """
    Checks if a given URL contains a valid YouTube playlist ID.
    
    Args:
        url (str): The URL to check.
        
    Returns:
        bool: True if it contains a playlist ID, False otherwise.
    """
    try:
        extract_playlist_id(url)
        return True
    except ValueError:
        return False


def extract_video_id(url: str) -> str:
    """
    Extracts the YouTube video ID from standard and shortened URLs.
    Safely ignores extra query parameters.
    
    Args:
        url (str): The YouTube URL to parse.
        
    Returns:
        str: The extracted video ID.
        
    Raises:
        ValueError: If the URL is invalid or no video ID can be extracted.
    """
    if not url or not isinstance(url, str):
        raise ValueError("A valid URL string must be provided.")

    parsed_url = urlparse(url)

    # Handle shortened URLs (youtu.be/VIDEOID)
    if parsed_url.hostname == 'youtu.be':
        video_id = parsed_url.path.lstrip('/')
        if video_id:
            return video_id

    # Handle standard watch URLs (youtube.com/watch?v=VIDEOID)
    elif parsed_url.hostname in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
        if parsed_url.path == '/watch':
            query_params = parse_qs(parsed_url.query)
            video_ids = query_params.get('v')
            if video_ids:
                return video_ids[0]

    raise ValueError(f"Invalid or unsupported YouTube video URL: {url}")


def get_playlist_videos(url: str) -> List[Dict[str, str]]:
    """
    Retrieves metadata for all videos within a given YouTube playlist.
    
    Args:
        url (str): The YouTube playlist URL.
        
    Returns:
        List[Dict[str, str]]: A list of dictionaries containing video_id and title.
        
    Raises:
        ValueError: If playlist extraction fails or the URL is invalid.
    """
    if not is_playlist_url(url):
        raise ValueError(f"Provided URL does not contain a valid playlist ID: {url}")

    ydl_opts = {
        'extract_flat': True,
        'quiet': True,
        'skip_download': True
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            
            if not info or 'entries' not in info:
                return []
                
            videos = []
            for entry in info['entries']:
                if entry and entry.get('id') and entry.get('title'):
                    videos.append({
                        'video_id': entry['id'],
                        'title': entry['title']
                    })
            return videos
    except Exception as e:
        raise ValueError(f"Failed to fetch playlist metadata: {str(e)}") from e


def fetch_transcript(video_id: str) -> List[Dict[str, Any]]:
    """
    Fetch transcript using yt-dlp first, then youtube-transcript-api fallback.
    """
    import json
    import urllib.request
    import yt_dlp

    url = f"https://www.youtube.com/watch?v={video_id}"

    # Primary: yt-dlp subtitle metadata
    try:
        ydl_opts = {
            "skip_download": True,
            "quiet": True,
            "no_warnings": True,
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

        sources = [
            info.get("subtitles", {}),
            info.get("automatic_captions", {}),
        ]

        for source in sources:
            for lang in ["en", "en-US", "en-GB"]:
                if lang not in source:
                    continue

                for fmt in source[lang]:
                    if fmt.get("ext") == "json3" and fmt.get("url"):
                        with urllib.request.urlopen(fmt["url"], timeout=10) as r:
                            data = json.loads(r.read().decode("utf-8"))

                        transcript = []

                        for event in data.get("events", []):
                            segs = event.get("segs", [])
                            text = "".join(
                                seg.get("utf8", "") for seg in segs
                            ).replace("\n", " ").strip()

                            if text:
                                transcript.append({
                                    "text": text,
                                    "start": event.get("tStartMs", 0) / 1000.0,
                                    "duration": event.get("dDurationMs", 0) / 1000.0,
                                })

                        if transcript:
                            return transcript

    except Exception:
        pass

    # Fallback: youtube-transcript-api new API
    try:
        api = YouTubeTranscriptApi()
        fetched = api.fetch(video_id, languages=["en", "en-US"])

        return [
            {
                "text": item.text,
                "start": float(item.start),
                "duration": float(item.duration),
            }
            for item in fetched
        ]

    except Exception as e:
        raise YouTubeTranscriptError(
            f"Transcript extraction failed for video '{video_id}': {str(e)}"
        ) from e