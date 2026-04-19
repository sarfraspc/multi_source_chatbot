"""
Management command for Makita PDF ingestion.
"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.sources.models import Source, SourceDocument
from apps.sources.services.ingestion.makita_ingestion_service import ingest_makita_document


class Command(BaseCommand):
    help = "Ingest a Makita PDF catalogue into products and retrieval chunks."

    def add_arguments(self, parser):
        parser.add_argument("--source-id", type=int, required=True)
        parser.add_argument("--file", type=str, required=True)

    def handle(self, *args, **options):
        """
        Execute the ingestion pipeline for a specific file and source.
        """
        source_id = options["source_id"]
        file_path = options["file"]
        pdf_path = Path(file_path)

        if not pdf_path.exists():
            raise CommandError(f"File does not exist: {file_path}")

        try:
            source = Source.objects.get(id=source_id)
        except Source.DoesNotExist as exc:
            raise CommandError(f"Source not found for id={source_id}") from exc

        document, _created = SourceDocument.objects.update_or_create(
            source=source,
            file_path=str(pdf_path),
            defaults={
                "title": pdf_path.stem.replace("_", " ").strip() or pdf_path.name,
                "document_type": "catalog_pdf",
            },
        )

        summary = ingest_makita_document(
            source=source,
            document=document,
            file_path=str(pdf_path),
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Ingestion complete: "
                f"document_id={summary['document_id']} "
                f"pages={summary['page_count']} "
                f"products={summary['product_count']} "
                f"chunks={summary['chunk_count']}"
            )
        )