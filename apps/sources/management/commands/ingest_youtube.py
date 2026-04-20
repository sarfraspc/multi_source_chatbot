"""
Django management command to ingest YouTube playlists.
Facilitates CLI-based execution of the YouTube ingestion and chunking pipeline.
"""

from django.core.management.base import BaseCommand, CommandError
from apps.sources.services.ingestion.youtube_ingestion_service import YouTubeIngestionService


class Command(BaseCommand):
    """
    Management command to execute the YouTube playlist ingestion service.
    
    Usage:
        python manage.py ingest_youtube --source-id <id> --playlist-url <url>
    """
    
    help = 'Ingests YouTube playlist transcripts and chunks them into the database.'

    def add_arguments(self, parser):
        """
        Defines the accepted command-line arguments.
        """
        parser.add_argument(
            '--source-id',
            type=int,
            required=True,
            help='The integer ID of the parent Source model.'
        )
        parser.add_argument(
            '--playlist-url',
            type=str,
            required=True,
            help='The URL of the YouTube playlist to ingest.'
        )

    def handle(self, *args, **options):
        """
        Executes the command logic.
        """
        source_id = options['source_id']
        playlist_url = options['playlist_url']

        self.stdout.write(self.style.NOTICE(
            f"Starting YouTube ingestion for Source ID: {source_id}\nPlaylist: {playlist_url}"
        ))

        try:
            service = YouTubeIngestionService()
            summary = service.ingest_playlist(source_id=source_id, playlist_url=playlist_url)
        except Exception as e:
            # Catching top-level critical failures (e.g., severe misconfigurations)
            raise CommandError(f"Fatal startup error during YouTube ingestion: {str(e)}") from e

        # Output the summary block precisely as requested
        self.stdout.write(self.style.SUCCESS("\nIngestion process finished. Summary:"))
        self.stdout.write(f"Processed: {summary.get('processed', 0)}")
        self.stdout.write(f"Created: {summary.get('created', 0)}")
        self.stdout.write(f"Skipped: {summary.get('skipped', 0)}")
        self.stdout.write(f"Failed: {summary.get('failed', 0)}")