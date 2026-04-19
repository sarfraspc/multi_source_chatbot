from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from apps.sources.models import (
    MakitaProduct,
    Source,
    SourceChunk,
    SourceDocument,
)
from apps.sources.services.ingestion.makita_ingestion_service import (
    ingest_makita_document,
)


class MakitaIngestionServiceTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(
            name="Makita",
            slug="makita",
            source_type="pdf",
        )

        self.document = SourceDocument.objects.create(
            source=self.source,
            title="Makita Catalog",
            file_path="makita.pdf",
            document_type="catalog_pdf",
        )

    @patch(
        "apps.sources.services.ingestion.makita_ingestion_service.parse_makita_pdf"
    )
    def test_ingestion_saves_products_chunks_and_metadata(self, mock_parse):
        mock_parse.return_value = [
            {
                "page_number": 1,
                "text": "D-12345 Sample Item 1,000",
                "tables": [[["D-12345", "Sample Item", "1,000"]]],
                "metadata": {
                    "table_count": 1,
                    "inferred_row_count": 0,
                },
            }
        ]

        summary = ingest_makita_document(
            source=self.source,
            document=self.document,
            file_path="makita.pdf",
        )

        self.assertEqual(summary["page_count"], 1)
        self.assertEqual(summary["document_id"], self.document.id)

        self.assertEqual(MakitaProduct.objects.count(), 1)
        self.assertGreaterEqual(SourceChunk.objects.count(), 1)

        self.document.refresh_from_db()
        meta = self.document.metadata_json["ingestion"]

        self.assertEqual(meta["parser"], "makita_pdf_parser")
        self.assertIn("parser_version", meta)
        self.assertIn("created_at", meta)
        self.assertEqual(meta["page_count"], 1)
        self.assertEqual(meta["product_count"], 1)
        self.assertIn("chunk_count", meta)
        self.assertIn("page_debug", meta)


class MakitaCommandTests(TestCase):
    def test_ingest_makita_command_runs(self):
        source = Source.objects.create(
            name="Makita Command",
            slug="makita-command",
            source_type="pdf",
        )

        with NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            temp_path = Path(tmp.name)

        try:
            with patch(
                "apps.sources.management.commands.ingest_makita."
                "ingest_makita_document"
            ) as mock_ingest:
                mock_ingest.return_value = {
                    "document_id": 1,
                    "page_count": 1,
                    "product_count": 1,
                    "chunk_count": 1,
                }

                call_command(
                    "ingest_makita",
                    source_id=source.id,
                    file=str(temp_path),
                )

                mock_ingest.assert_called_once()

        finally:
            temp_path.unlink(missing_ok=True)