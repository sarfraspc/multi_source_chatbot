from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from apps.sources.models import Source, SourceDocument
from apps.sources.services.ingestion.makita_ingestion_service import ingest_makita_document

class MakitaIngestionServiceTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(name="Makita", slug="makita", source_type="pdf")
        self.document = SourceDocument.objects.create(
            source=self.source, title="Cat", file_path="makita.pdf", document_type="catalog_pdf"
        )

    @patch("apps.sources.services.ingestion.makita_ingestion_service.parse_makita_pdf")
    def test_ingestion_stores_standardized_metadata(self, mock_parse):
        mock_parse.return_value = [
            {
                "page_number": 1, 
                "text": "D-12345 Item 1,000", 
                "tables": [["D-12345 Item 1,000"]], 
                "metadata": {}
            }
        ]
        ingest_makita_document(self.source, self.document, "makita.pdf")
        
        self.document.refresh_from_db()
        meta = self.document.metadata_json["ingestion"]
        self.assertIn("parser_version", meta)
        self.assertIn("created_at", meta)
        self.assertEqual(meta["product_count"], 1)


class MakitaCommandTests(TestCase):
    def test_command_ingest_makita_runs(self):
        source = Source.objects.create(name="Makita", slug="makita-cmd", source_type="pdf")
        with NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            temp_path = Path(tmp.name)
            
        try:
            with patch("apps.sources.services.ingestion.makita_ingestion_service.ingest_makita_document") as mock_ingest:
                mock_ingest.return_value = {
                    "document_id": 1,
                    "page_count": 1,
                    "product_count": 5,
                    "chunk_count": 10
                }
                call_command("ingest_makita", source_id=source.id, file=str(temp_path))
                mock_ingest.assert_called_once()
        finally:
            temp_path.unlink(missing_ok=True)
