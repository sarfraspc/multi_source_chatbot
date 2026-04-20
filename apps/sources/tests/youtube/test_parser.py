import json
from unittest.mock import patch, MagicMock
from django.test import SimpleTestCase

from apps.sources.services.ingestion.youtube.parser import (
    fetch_transcript,
    YouTubeTranscriptError,
)


class TestYouTubeParserFetchTranscript(SimpleTestCase):

    @patch("urllib.request.urlopen")
    @patch("apps.sources.services.ingestion.youtube.parser.yt_dlp.YoutubeDL")
    def test_fetch_transcript_returns_ytdlp_json3_transcript(
        self,
        mock_ytdl,
        mock_urlopen,
    ):
        mock_instance = mock_ytdl.return_value.__enter__.return_value

        mock_instance.extract_info.return_value = {
            "subtitles": {
                "en": [
                    {
                        "ext": "json3",
                        "url": "https://mock.url/json3",
                    }
                ]
            },
            "automatic_captions": {},
        }

        payload = json.dumps({
            "events": [
                {
                    "segs": [{"utf8": "Hello "} , {"utf8": "world"}],
                    "tStartMs": 1500,
                    "dDurationMs": 2500,
                }
            ]
        }).encode("utf-8")

        mock_response = MagicMock()
        mock_response.read.return_value = payload
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        result = fetch_transcript("abc")

        self.assertEqual(result[0]["text"], "Hello world")

    @patch("apps.sources.services.ingestion.youtube.parser.YouTubeTranscriptApi")
    @patch("apps.sources.services.ingestion.youtube.parser.yt_dlp.YoutubeDL")
    def test_fetch_transcript_fallback(
        self,
        mock_ytdl,
        mock_api,
    ):
        mock_instance = mock_ytdl.return_value.__enter__.return_value
        mock_instance.extract_info.side_effect = Exception("blocked")

        mock_item = MagicMock()
        mock_item.text = "fallback"
        mock_item.start = 0
        mock_item.duration = 1

        mock_api.return_value.fetch.return_value = [mock_item]

        result = fetch_transcript("abc")

        self.assertEqual(result[0]["text"], "fallback")
        self.assertEqual(result[0]["start"], 0)

    @patch("apps.sources.services.ingestion.youtube.parser.YouTubeTranscriptApi")
    @patch("apps.sources.services.ingestion.youtube.parser.yt_dlp.YoutubeDL")
    def test_fetch_transcript_both_fail(
        self,
        mock_ytdl,
        mock_api,
    ):
        mock_instance = mock_ytdl.return_value.__enter__.return_value
        mock_instance.extract_info.side_effect = Exception("blocked")

        mock_api.return_value.fetch.side_effect = Exception("blocked")

        with self.assertRaises(YouTubeTranscriptError):
            fetch_transcript("abc")