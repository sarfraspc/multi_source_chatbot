from django.test import TestCase
from apps.sources.services.ingestion.makita_chunker import build_makita_chunks

class MakitaChunkerTests(TestCase):
    def test_chunker_generates_rich_text_with_aliases(self):
        page_payloads = [{"page_number": 1, "text": "Some page text", "metadata": {}}]
        product_payloads = [
            {
                "part_number": "D-64484",
                "name": "Drill Bit",
                "description": "Powerful bit.",
                "category": "Drills",
                "specification_text": "HSS",
                "rating": "5 Star",
                "mrp": "1200",
                "unit": "pcs",
                "page_number": 1,
            }
        ]
        chunks = build_makita_chunks("Doc", page_payloads, product_payloads)
        
        # Check product chunk text content
        product_chunk = next(c for c in chunks if c["metadata_json"]["chunk_type"] == "product_row")
        content = product_chunk["content"]
        self.assertIn("Part No: D-64484", content)
        self.assertIn("Part Number: D-64484", content)
        self.assertIn("SKU: D-64484", content)
        self.assertIn("Price: 1200", content)
