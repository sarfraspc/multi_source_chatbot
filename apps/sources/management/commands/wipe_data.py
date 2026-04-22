"""
Management command to clear all ingested content and the vector store.
"""

import shutil

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.sources.models import MakitaProduct, SourceChunk, SourceDocument


class Command(BaseCommand):
    """
    Safely clears project data artifacts including DB records and local files.
    """

    help = "Wipes all ingested data, processed files, and vector store."

    def add_arguments(self, parser):
        """
        Configure command line arguments.
        """
        parser.add_argument(
            "--force",
            action="store_true",
            help="Wipe data without interactive confirmation.",
        )

    def handle(self, *args, **options):
        """
        Execute the data wipe logic.
        """
        force = options["force"]

        if not force:
            confirm = input(
                "Are you sure you want to wipe all data? (yes/no): "
            ).strip().lower()
            if confirm != "yes":
                self.stdout.write(self.style.WARNING("Wipe operation aborted."))
                return

        # Clear Database Tables
        self.stdout.write(self.style.NOTICE("Clearing database tables..."))
        SourceChunk.objects.all().delete()
        MakitaProduct.objects.all().delete()
        SourceDocument.objects.all().delete()

        # Clear Processed Files
        processed_dir = settings.BASE_DIR / "data" / "processed"
        if processed_dir.exists():
            self.stdout.write(
                self.style.NOTICE(f"Clearing processed files in {processed_dir}...")
            )
            for folder in ["makita", "youtube"]:
                target = processed_dir / folder
                if target.exists():
                    try:
                        shutil.rmtree(target)
                        target.mkdir(parents=True, exist_ok=True)
                    except Exception as e:
                        self.stdout.write(
                            self.style.ERROR(f"Failed to delete {target}: {e}")
                        )

        # Clear Vector Store
        vector_dir = settings.BASE_DIR / "data" / "vectorstore"
        if vector_dir.exists():
            self.stdout.write(
                self.style.NOTICE(f"Clearing vector store in {vector_dir}...")
            )
            for item in list(vector_dir.iterdir()):
                try:
                    if item.is_dir():
                        shutil.rmtree(item)
                    else:
                        item.unlink()
                except Exception as e:
                    self.stdout.write(
                        self.style.ERROR(f"Failed to delete {item}: {e}")
                    )

        self.stdout.write(self.style.SUCCESS("Successfully wiped all ingested data."))
