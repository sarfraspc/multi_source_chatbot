from django.test import SimpleTestCase

from apps.sources.services.ingestion.youtube.chunker import (
    chunk_transcript,
)


class TestYouTubeChunker(SimpleTestCase):

    def test_returns_empty_list_for_empty_segments(self):
        result = chunk_transcript([])
        self.assertEqual(result, [])

    def test_ignores_blank_segments(self):
        segments = [
            {"text": "", "start": 0, "duration": 1},
            {"text": "   ", "start": 1, "duration": 1},
        ]

        result = chunk_transcript(segments)
        self.assertEqual(result, [])

    def test_combines_small_segments_into_single_chunk(self):
        segments = [
            {"text": "Hello world", "start": 0, "duration": 1},
            {"text": "This is a test.", "start": 1, "duration": 1},
        ]

        result = chunk_transcript(
            segments,
            min_chars=10,
            max_chars=500,
        )

        self.assertEqual(len(result), 1)
        self.assertIn("Hello world", result[0]["text"])
        self.assertEqual(result[0]["start"], 0.0)
        self.assertEqual(result[0]["end"], 2.0)

    def test_splits_when_max_chars_exceeded(self):
        segments = [
            {"text": "A" * 50, "start": 0, "duration": 1},
            {"text": "B" * 50, "start": 1, "duration": 1},
            {"text": "C" * 50, "start": 2, "duration": 1},
        ]

        result = chunk_transcript(
            segments,
            min_chars=10,
            max_chars=60,
        )

        self.assertGreaterEqual(len(result), 2)

    def test_preserves_start_and_end_timestamps(self):
        segments = [
            {"text": "First sentence.", "start": 5, "duration": 2},
            {"text": "Second sentence.", "start": 7, "duration": 3},
        ]

        result = chunk_transcript(
            segments,
            min_chars=10,
            max_chars=500,
        )

        self.assertEqual(result[0]["start"], 5.0)
        self.assertEqual(result[0]["end"], 7.0)

    def test_sentence_boundary_creates_chunk(self):
        segments = [
            {"text": "Hello there.", "start": 0, "duration": 1},
            {"text": "Next line starts", "start": 1, "duration": 1},
        ]

        result = chunk_transcript(
            segments,
            min_chars=5,
            max_chars=500,
        )

        self.assertGreaterEqual(len(result), 1)