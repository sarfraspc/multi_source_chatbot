"""
Management command to execute the full data lifecycle pipeline.
"""

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from apps.sources.models import Source


class Command(BaseCommand):
    """
    Orchestrates the wipe, seed, ingestion, and embedding steps into a single workflow.
    """

    help = "Runs full pipeline: reset → seed → ingest → embed"

    def handle(self, *args, **options):
        """
        Run the sequential pipeline steps with settings-based configuration.
        """
        self.stdout.write(self.style.NOTICE("PIPELINE START"))

        try:
            # Clear existing data
            self.stdout.write(self.style.NOTICE("Wiping data..."))
            call_command("wipe_data", force=True)

            # Seed project sources
            self.stdout.write(self.style.NOTICE("Seeding sources..."))
            call_command("seed_sources")

            # Resolve IDs by slug
            makita_source = Source.objects.get(slug="makita-catalogue")
            youtube_source = Source.objects.get(slug="youtube-logistic-regression")

            # Ingest Makita PDF
            self.stdout.write(self.style.NOTICE("Ingesting Makita PDF..."))
            call_command(
                "ingest_makita",
                source_id=makita_source.id,
                file=settings.MAKITA_PDF_PATH,
            )

            # Ingest YouTube Playlist
            self.stdout.write(self.style.NOTICE("Ingesting YouTube..."))
            call_command(
                "ingest_youtube",
                source_id=youtube_source.id,
                playlist_url=settings.YOUTUBE_PLAYLIST_URL,
            )

            # Build AI semantic memory
            self.stdout.write(self.style.NOTICE("Building embeddings..."))
            call_command("build_embeddings")

            self.stdout.write(self.style.SUCCESS("PIPELINE SUCCESS"))

        except Source.DoesNotExist as e:
            self.stdout.write(
                self.style.ERROR(
                    f"Pipeline failed: Required source slug not found. {e}"
                )
            )
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Pipeline failed: {str(e)}"))
            raise CommandError("Pipeline aborted due to errors.") from e
