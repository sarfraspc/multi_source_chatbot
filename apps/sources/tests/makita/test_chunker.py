from django.test import TestCase

from apps.sources.services.ingestion.makita.chunker import (
    _guess_section_title,
    _split_text,
    build_makita_chunks,
)


class MakitaChunkerTests(TestCase):
    def test_split_text_creates_chunks(self):
        text = "Line one\nLine two\nLine three"

        chunks = _split_text(text, max_chars=10)

        self.assertGreaterEqual(len(chunks), 2)

    def test_guess_section_title(self):
        text = "DRILL ACCESSORIES\nSome content"

        title = _guess_section_title(text)

        self.assertEqual(title, "Drill Accessories")

    def test_build_chunks_from_page_and_product(self):
        page_payloads = [
            {
                "page_number": 1,
                "text": "DRILL TOOLS\nUseful text here",
                "metadata": {},
            }
        ]

        product_payloads = [
            {
                "page_number": 1,
                "name": "Hammer Drill",
                "part_number": "D-12345",
                "description": "Heavy duty drill",
                "category": "Power Tools",
                "specification_text": "650W",
                "rating": "5A",
                "mrp": 2500,
                "unit": "pc",
            }
        ]

        chunks = build_makita_chunks(
            document_title="Makita Catalog",
            page_payloads=page_payloads,
            product_payloads=product_payloads,
        )

        self.assertGreaterEqual(len(chunks), 2)

        product_chunk = chunks[-1]["content"]

        self.assertIn("Product: Hammer Drill", product_chunk)
        self.assertIn("Part No: D-12345", product_chunk)
        self.assertIn("Part Number: D-12345", product_chunk)
        self.assertIn("SKU: D-12345", product_chunk)
        self.assertIn("Description: Heavy duty drill", product_chunk)
        self.assertIn("MRP: 2500", product_chunk)
        self.assertIn("Price: 2500", product_chunk)

    def test_chunk_has_citation_label(self):
        chunks = build_makita_chunks(
            document_title="Makita Catalog",
            page_payloads=[
                {
                    "page_number": 2,
                    "text": "Sample text",
                    "metadata": {},
                }
            ],
            product_payloads=[],
        )

        self.assertEqual(
            chunks[0]["citation_label"],
            "Makita Catalog - p.2",
        )