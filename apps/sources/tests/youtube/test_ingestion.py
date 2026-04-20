from unittest.mock import patch
from django.test import TestCase

from apps.sources.models import Source, SourceDocument, SourceChunk
from apps.sources.services.ingestion.youtube.service import (
    YouTubeIngestionService,
)


class TestYouTubeIngestionService(TestCase):

    def setUp(self):
        self.source = Source.objects.create(
            name="YouTube Logistic Regression",
            slug="youtube-logistic-regression",
            source_type="youtube",
            is_active=True,
        )
        self.service = YouTubeIngestionService()

    @patch("apps.sources.services.ingestion.youtube.service.chunk_transcript")
    @patch("apps.sources.services.ingestion.youtube.service.fetch_transcript")
    @patch("apps.sources.services.ingestion.youtube.service.get_playlist_videos")
    def test_ingest_playlist_creates_documents_and_chunks(
        self,
        mock_get_videos,
        mock_fetch,
        mock_chunk,
    ):
        mock_get_videos.return_value = [
            {"video_id": "abc123", "title": "Video One"}
        ]

        mock_fetch.return_value = [
            {"text": "hello world", "start": 0, "duration": 5}
        ]

        mock_chunk.return_value = [
            {"text": "hello world", "start": 0, "end": 5}
        ]

        summary = self.service.ingest_playlist(
            source_id=self.source.id,
            playlist_url="https://youtube.com/playlist?list=test"
        )

        self.assertEqual(summary["processed"], 1)
        self.assertEqual(summary["created"], 1)
        self.assertEqual(summary["failed"], 0)

        self.assertEqual(SourceDocument.objects.count(), 1)
        self.assertEqual(SourceChunk.objects.count(), 1)

        doc = SourceDocument.objects.first()
        self.assertEqual(doc.title, "Video One")
        self.assertEqual(doc.file_path, "youtube:abc123")

    @patch("apps.sources.services.ingestion.youtube.service.get_playlist_videos")
    def test_ingest_playlist_skips_existing_document(
        self,
        mock_get_videos,
    ):
        SourceDocument.objects.create(
            source=self.source,
            title="Existing",
            file_path="youtube:abc123",
            document_type="youtube_video",
            metadata_json={}
        )

        mock_get_videos.return_value = [
            {"video_id": "abc123", "title": "Video One"}
        ]

        summary = self.service.ingest_playlist(
            source_id=self.source.id,
            playlist_url="https://youtube.com/playlist?list=test"
        )

        self.assertEqual(summary["processed"], 1)
        self.assertEqual(summary["created"], 0)
        self.assertEqual(summary["skipped"], 1)

        self.assertEqual(SourceDocument.objects.count(), 1)

    @patch("apps.sources.services.ingestion.youtube.service.fetch_transcript")
    @patch("apps.sources.services.ingestion.youtube.service.get_playlist_videos")
    def test_ingest_playlist_handles_failed_video_and_continues(
        self,
        mock_get_videos,
        mock_fetch,
    ):
        mock_get_videos.return_value = [
            {"video_id": "bad1", "title": "Bad Video"},
            {"video_id": "bad2", "title": "Bad Video 2"},
        ]

        mock_fetch.side_effect = Exception("Transcript blocked")

        summary = self.service.ingest_playlist(
            source_id=self.source.id,
            playlist_url="https://youtube.com/playlist?list=test"
        )

        self.assertEqual(summary["processed"], 2)
        self.assertEqual(summary["failed"], 2)
        self.assertEqual(summary["created"], 0)

    def test_ingest_playlist_invalid_source(self):
        summary = self.service.ingest_playlist(
            source_id=99999,
            playlist_url="https://youtube.com/playlist?list=test"
        )

        self.assertEqual(summary["failed"], 1)