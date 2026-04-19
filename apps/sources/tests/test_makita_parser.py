from unittest.mock import MagicMock, patch

from django.test import TestCase

from apps.sources.services.ingestion.makita_pdf_parser import (
    PARSER_VERSION,
    _contains_multiple_products,
    _extract_page_text,
    _parse_text_row_to_dict,
    parse_makita_pdf,
)


class MakitaParserTests(TestCase):
    def test_parser_version_exists(self):
        self.assertTrue(PARSER_VERSION)

    def test_extract_page_text_fallback(self):
        page = MagicMock()
        page.extract_text.side_effect = [
            TypeError(),
            "fallback text",
        ]

        result = _extract_page_text(page)

        self.assertEqual(result, "fallback text")

    def test_parse_text_row_to_dict(self):
        row = _parse_text_row_to_dict(
            "D-12345 Sample Drill Bit 1,250"
        )

        self.assertIsNotNone(row)
        self.assertEqual(row["part_number"], "D-12345")
        self.assertEqual(row["mrp"], "1,250")
        self.assertIn("Sample", row["description"])

    def test_contains_multiple_products_detects_embedded_code(self):
        text = (
            "Metal bit 1,339 D16710 Another Product"
        )

        result = _contains_multiple_products(
            text=text,
            primary_part_number="D-64484",
        )

        self.assertTrue(result)

    @patch(
        "apps.sources.services.ingestion.makita_pdf_parser."
        "_extract_tables_with_pdfplumber"
    )
    @patch(
        "apps.sources.services.ingestion.makita_pdf_parser."
        "_load_pdf_reader"
    )
    def test_parse_makita_pdf_returns_payloads(
        self,
        mock_reader,
        mock_plumber,
    ):
        page = MagicMock()
        page.extract_text.return_value = (
            "D-12345 Sample Item 1,000"
        )

        mock_reader.return_value.pages = [page]
        mock_plumber.return_value = {}

        payloads = parse_makita_pdf("dummy.pdf")

        self.assertEqual(len(payloads), 1)

        payload = payloads[0]

        self.assertEqual(payload["page_number"], 1)
        self.assertIn("text", payload)
        self.assertIn("tables", payload)
        self.assertIn("metadata", payload)

        self.assertEqual(
            payload["metadata"]["file_name"],
            "dummy.pdf",
        )