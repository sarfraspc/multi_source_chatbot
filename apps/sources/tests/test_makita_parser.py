from unittest.mock import MagicMock, patch
from django.test import TestCase
from apps.sources.services.ingestion.makita_pdf_parser import parse_makita_pdf

class MakitaParserTests(TestCase):
    @patch("apps.sources.services.ingestion.makita_pdf_parser._load_pdf_reader")
    def test_parse_makita_pdf_basic(self, mock_load):
        # Mock PDF page with some text
        mock_page = MagicMock()
        mock_page.extract_text.return_value = "D-12345 Item Description 1,000"
        
        mock_reader = MagicMock()
        mock_reader.pages = [mock_page]
        mock_load.return_value = mock_reader
        
        payloads = parse_makita_pdf("dummy.pdf")
        
        self.assertEqual(len(payloads), 1)
        self.assertEqual(payloads[0]["page_number"], 1)
        self.assertIn("D-12345", payloads[0]["text"])
