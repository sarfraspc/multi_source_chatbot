from django.test import TestCase

from apps.sources.services.ingestion.makita_normalizer import (
    _contains_other_part_number,
    _parse_decimal,
    normalize_makita_products,
)


class MakitaNormalizerTests(TestCase):
    def test_parse_decimal(self):
        self.assertEqual(str(_parse_decimal("1,250")), "1250")
        self.assertEqual(str(_parse_decimal("999.50")), "999.50")
        self.assertIsNone(_parse_decimal("abc"))

    def test_contains_other_part_number(self):
        text = "Drill bit D16710 Extra Item"

        self.assertTrue(
            _contains_other_part_number(
                text=text,
                primary_part_number="D-64484",
            )
        )

    def test_normalize_text_row(self):
        page_payloads = [
            {
                "page_number": 1,
                "text": "",
                "tables": [
                    [
                        "D-12345 Sample Bit 1,250",
                    ]
                ],
            }
        ]

        products = normalize_makita_products(
            source_id=1,
            document_id=1,
            page_payloads=page_payloads,
        )

        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]["part_number"], "D-12345")
        self.assertEqual(str(products[0]["mrp"]), "1250")

    def test_normalize_list_row(self):
        page_payloads = [
            {
                "page_number": 1,
                "text": "",
                "tables": [
                    [
                        ["D-54321", "Hammer Drill", "2,500"]
                    ]
                ],
            }
        ]

        products = normalize_makita_products(
            source_id=1,
            document_id=1,
            page_payloads=page_payloads,
        )

        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]["part_number"], "D-54321")

    def test_reject_header_like_row(self):
        page_payloads = [
            {
                "page_number": 1,
                "text": "",
                "tables": [
                    [
                        ["PART NO", "DESCRIPTION", "MRP"]
                    ]
                ],
            }
        ]

        products = normalize_makita_products(
            source_id=1,
            document_id=1,
            page_payloads=page_payloads,
        )

        self.assertEqual(products, [])

    def test_split_merged_row_into_two_products(self):
        page_payloads = [
            {
                "page_number": 1,
                "text": "",
                "tables": [
                    [
                        {
                            "part_number": "D-64484",
                            "name": (
                                "Metal drill bit 1,339 "
                                "D16710 HSS-Co cobalt"
                            ),
                            "mrp": "1205",
                        }
                    ]
                ],
            }
        ]

        products = normalize_makita_products(
            source_id=1,
            document_id=1,
            page_payloads=page_payloads,
        )

        self.assertEqual(len(products), 2)

    def test_dedupes_duplicate_products(self):
        row = ["D-11111", "Same Product", "999"]

        page_payloads = [
            {
                "page_number": 1,
                "text": "",
                "tables": [
                    [row, row]
                ],
            }
        ]

        products = normalize_makita_products(
            source_id=1,
            document_id=1,
            page_payloads=page_payloads,
        )

        self.assertEqual(len(products), 1)