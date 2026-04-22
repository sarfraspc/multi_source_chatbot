"""
YouTube Ingestion Service.
Coordinates the fetching, chunking, and database insertion of YouTube playlist transcripts
using the existing SourceDocument and SourceChunk database schema.
"""

import json
import logging
from typing import Dict
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.core.exceptions import ObjectDoesNotExist

from apps.sources.models import Source, SourceDocument, SourceChunk
from apps.sources.services.ingestion.youtube.parser import (
    get_playlist_videos,
    fetch_transcript,
    YouTubeTranscriptError
)
from apps.sources.services.ingestion.youtube.chunker import chunk_transcript

logger = logging.getLogger(__name__)


class YouTubeIngestionService:
    """
    Service class responsible for ingesting YouTube playlists into the RAG database.
    Ensures safe, transactional processing and graceful error handling per video.
    """

    def ingest_playlist(self, source_id: int, playlist_url: str) -> Dict[str, int]:
        """
        Ingests all videos from a given YouTube playlist URL.
        
        Args:
            source_id (int): The ID of the parent Source model.
            playlist_url (str): The URL of the YouTube playlist to ingest.
            
        Returns:
            Dict[str, int]: A summary of the ingestion execution.
        """
        summary = {
            "processed": 0,
            "created": 0,
            "skipped": 0,
            "failed": 0
        }

        try:
            source = Source.objects.get(id=source_id)
        except ObjectDoesNotExist:
            logger.error(f"Source with id {source_id} does not exist.")
            summary["failed"] += 1
            return summary

        try:
            videos = get_playlist_videos(playlist_url)
        except Exception as e:
            logger.error(f"Failed to extract playlist {playlist_url}: {str(e)}")
            summary["failed"] += 1
            return summary

        for video in videos:
            summary["processed"] += 1
            try:
                created = self._process_single_video(source, video, playlist_url)
                if created:
                    summary["created"] += 1
                else:
                    summary["skipped"] += 1
            except Exception as e:
                logger.error(f"Failed to process video {video.get('video_id')}: {str(e)}")
                summary["failed"] += 1
                # Continue processing remaining videos despite a single failure

        return summary

    def _process_single_video(self, source: Source, video: Dict[str, str], playlist_url: str) -> bool:
        """
        Processes a single video: fetches transcript, chunks it, and saves to the database.
        
        Args:
            source (Source): The parent Source instance.
            video (Dict[str, str]): Video metadata dict containing 'video_id' and 'title'.
            playlist_url (str): The origin playlist URL for metadata tracking.
            
        Returns:
            bool: True if a new Document was created, False if it was skipped due to existing data.
            
        Raises:
            YouTubeTranscriptError: If transcript fetching fails.
            ValueError: If video data is missing.
            Exception: For database or chunking errors.
        """
        video_id = video.get("video_id")
        video_title = video.get("title", f"YouTube Video {video_id}")

        if not video_id:
            raise ValueError("Video dictionary missing 'video_id'.")

        file_path = f"youtube:{video_id}"

        # Check for existing document by unique constraint (source, file_path)
        if SourceDocument.objects.filter(source=source, file_path=file_path).exists():
            logger.info(f"Document for video {video_id} already exists. Skipping.")
            return False

        # Fetch and chunk the transcript
        raw_transcript = fetch_transcript(video_id)
        chunks = chunk_transcript(raw_transcript)

        # Transactional insert to ensure Document and Chunks are created together safely
        with transaction.atomic():
            doc = SourceDocument.objects.create(
                source=source,
                title=video_title,
                file_path=file_path,
                document_type="youtube_video",
                metadata_json={
                    "source_type": "youtube",
                    "video_id": video_id,
                    "playlist_url": playlist_url,
                    "video_url": f"https://www.youtube.com/watch?v={video_id}"
                }
            )

            chunk_instances = []
            for index, chunk_data in enumerate(chunks):
                start_seconds = int(chunk_data.get("start", 0))
                citation_label = f"YouTube - {video_id} - t={start_seconds}"
                
                chunk_instances.append(
                    SourceChunk(
                        source=source,
                        document=doc,
                        chunk_index=index,
                        content=chunk_data.get("text", ""),
                        page_number=1,
                        section_title=video_title,
                        citation_label=citation_label,
                        metadata_json={
                            "start": chunk_data.get("start"),
                            "end": chunk_data.get("end")
                        }
                    )
                )

            # Bulk create chunks for optimal database performance
            if chunk_instances:
                SourceChunk.objects.bulk_create(chunk_instances)

            # Save processed data to data/processed for audit and verification
            processed_dir = settings.BASE_DIR / "data" / "processed" / "youtube"
            processed_dir.mkdir(parents=True, exist_ok=True)
            
            output_filename = f"transcript_{doc.id}_{video_id}.json"
            output_path = processed_dir / output_filename
            
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump({
                    "video_id": video_id,
                    "title": video_title,
                    "transcript": raw_transcript
                }, f, indent=2)
            
            logger.info(f"Saved processed YouTube data to {output_path}")

        return True