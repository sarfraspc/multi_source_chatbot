from django.test import TestCase
from apps.sources.services.ingestion.makita_normalizer import normalize_makita_products

class MakitaNormalizerTests(TestCase):
    def test_normalize_products_maps_known_columns(self):
        page_payloads = [
            {
                "page_number": 3,
                "text": "DRILLS\nMakita catalogue page",
                "tables": [
                    [
                        ["Part No", "Description", "Rating", "MRP"],
                        ["MT870", "Rotary Hammer", "710W", "₹12,999"],
                    ]
                ],
                "metadata": {},
            }
        ]

        products = normalize_makita_products(
            source_id=1,
            document_id=2,
            page_payloads=page_payloads,
        )

        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]["part_number"], "MT870")
        self.assertEqual(products[0]["name"], "Rotary Hammer")
        self.assertEqual(str(products[0]["mrp"]), "12999")

    def test_normalize_products_accepts_various_makita_codes(self):
        codes = ["D-64484", "B-67505", "E-24561", "GA4030", "HR2470", "TMA071", "792267-1"]
        table = [["Part No", "Description", "MRP"]]
        for code in codes:
            table.append([code, f"Item {code}", "1,000"])

        page_payloads = [{"page_number": 1, "text": "TEST", "tables": [table]}]
        products = normalize_makita_products(1, 1, page_payloads)
        
        found_codes = [p["part_number"] for p in products]
        for code in codes:
            self.assertIn(code, found_codes)

    def test_normalize_products_rejects_digitless_and_headers(self):
        rows = [
            {"part_number": "BLACK", "description": "Black Heading", "mrp": "1,000"},
            {"part_number": "IMPACT", "description": "Impact Heading", "mrp": "1,000"},
            {"part_number": "TCT", "description": "Tct Header", "mrp": "1,000"},
            {"part_number": "D-12345", "description": "Valid Item", "mrp": "2,000"},
        ]
        page_payloads = [{"page_number": 1, "text": "HEAD", "tables": [rows]}]
        products = normalize_makita_products(1, 1, page_payloads)
        
        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]["part_number"], "D-12345")

    def test_normalize_products_splits_merged_rows(self):
        row = "D-64484 Metal drill bit 1,339 D-16710 HSS-Co cobalt 2,450"
        page_payloads = [{"page_number": 1, "text": "CAT", "tables": [[row]]}]
        products = normalize_makita_products(1, 1, page_payloads)

        self.assertEqual(len(products), 2)
        self.assertEqual(products[0]["part_number"], "D-64484")
        self.assertEqual(str(products[0]["mrp"]), "1339")
        self.assertEqual(products[1]["part_number"], "D-16710")
        self.assertEqual(str(products[1]["mrp"]), "2450")

    def test_normalize_products_splits_adjacent_text_rows(self):
        rows = [
            "D-64484 Some item 1,339 D-16710HSS-Co cobalt 2,450",
            "D-64836 Other item 1,000 B-67505Assortment box 1,500"
        ]
        page_payloads = [{"page_number": 1, "text": "CAT", "tables": [rows]}]
        products = normalize_makita_products(1, 1, page_payloads)

        self.assertEqual(len(products), 4)
        self.assertEqual(products[1]["part_number"], "D-16710")
        self.assertIn("HSS-Co", products[1]["description"])
        self.assertEqual(products[3]["part_number"], "B-67505")
        self.assertIn("Assortment", products[3]["description"])

    def test_normalize_products_removes_duplicates(self):
        row = "D-64484 Valid Item Details 1,339"
        page_payloads = [
            {"page_number": 1, "text": "P1", "tables": [[row]]},
            {"page_number": 1, "text": "P1", "tables": [[row]]},
        ]
        products = normalize_makita_products(1, 1, page_payloads)
        self.assertEqual(len(products), 1)
