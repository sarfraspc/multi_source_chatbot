"""
Orchestrates the Makita ingestion pipeline.
"""
import json
import logging
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.sources.models import MakitaProduct, Source, SourceChunk, SourceDocument
from apps.sources.services.ingestion.makita.chunker import build_makita_chunks
from apps.sources.services.ingestion.makita.normalizer import normalize_makita_products
from apps.sources.services.ingestion.makita.parser import PARSER_VERSION, parse_makita_pdf

logger = logging.getLogger(__name__)


def ingest_makita_document(
    source: Source,
    document: SourceDocument,
    file_path: str,
) -> dict[str, Any]:
    """
    Parse, normalize, and persist Makita products and retrieval chunks.
    """
    page_payloads = parse_makita_pdf(file_path)

    product_payloads = normalize_makita_products(
        source_id=source.id,
        document_id=document.id,
        page_payloads=page_payloads,
    )

    chunk_payloads = build_makita_chunks(
        document_title=document.title,
        page_payloads=page_payloads,
        product_payloads=product_payloads,
    )

    products_by_page: dict[int, int] = {}

    for payload in product_payloads:
        page_number = payload["page_number"]
        products_by_page[page_number] = products_by_page.get(page_number, 0) + 1

    for page_payload in page_payloads:
        page_number = int(page_payload["page_number"])

        logger.debug(
            "Makita ingestion page=%s tables=%s inferred_rows=%s products=%s",
            page_number,
            page_payload.get("metadata", {}).get("table_count", 0),
            page_payload.get("metadata", {}).get("inferred_row_count", 0),
            products_by_page.get(page_number, 0),
        )

    with transaction.atomic():
        MakitaProduct.objects.filter(document=document).delete()
        SourceChunk.objects.filter(document=document).delete()

        products = [
            MakitaProduct(
                source=source,
                document=document,
                part_number=payload["part_number"],
                name=payload["name"],
                description=payload["description"],
                category=payload["category"],
                specification_text=payload["specification_text"],
                rating=payload["rating"],
                mrp=payload["mrp"],
                unit=payload["unit"],
                page_number=payload["page_number"],
                raw_row_json=payload["raw_row_json"],
            )
            for payload in product_payloads
        ]

        chunks = [
            SourceChunk(
                source=source,
                document=document,
                chunk_index=payload["chunk_index"],
                content=payload["content"],
                page_number=payload["page_number"],
                section_title=payload["section_title"],
                metadata_json=payload["metadata_json"],
                citation_label=payload["citation_label"],
            )
            for payload in chunk_payloads
        ]

        if products:
            MakitaProduct.objects.bulk_create(products)

        if chunks:
            SourceChunk.objects.bulk_create(chunks)

        document.metadata_json = {
            "ingestion": {
                "parser": "makita_pdf_parser",
                "parser_version": PARSER_VERSION,
                "created_at": timezone.now().isoformat(),
                "page_count": len(page_payloads),
                "product_count": len(products),
                "chunk_count": len(chunks),
                "page_debug": [
                    {
                        "page_number": int(page["page_number"]),
                        "table_count": page.get("metadata", {}).get("table_count", 0),
                        "inferred_row_count": page.get("metadata", {}).get(
                            "inferred_row_count", 0
                        ),
                        "product_count": products_by_page.get(
                            int(page["page_number"]), 0
                        ),
                    }
                    for page in page_payloads
                ],
            },
            "source_name": source.name,
            "file_name": Path(file_path).name,
        }

        document.save(update_fields=["metadata_json"])

        # Save processed data to data/processed for audit and verification
        processed_dir = settings.BASE_DIR / "data" / "processed" / "makita"
        processed_dir.mkdir(parents=True, exist_ok=True)
        
        output_filename = f"products_{document.id}_{Path(file_path).stem}.json"
        output_path = processed_dir / output_filename
        
        with open(output_path, "w", encoding="utf-8") as f:
            # Handle Decimals in JSON serialization
            def default_serializer(obj):
                from decimal import Decimal
                if isinstance(obj, Decimal):
                    return str(obj)
                raise TypeError(f"Object of type {obj.__class__.__name__} is not JSON serializable")
                
            json.dump(product_payloads, f, indent=2, default=default_serializer)
            
        logger.info(f"Saved processed Makita data to {output_path}")

    return {
        "document_id": document.id,
        "page_count": len(page_payloads),
        "product_count": len(products),
        "chunk_count": len(chunks),
    }