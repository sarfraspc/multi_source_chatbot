"""
Service to convert payloads into searchable chunks.
"""
from typing import Any


def build_makita_chunks(
    document_title: str,
    page_payloads: list[dict[str, Any]],
    product_payloads: list[dict[str, Any]],
    max_chars: int = 1200,
) -> list[dict[str, Any]]:
    """
    Build retrieval chunks from page text and normalized product rows.
    """
    chunks: list[dict[str, Any]] = []
    chunk_index = 0
    products_by_page: dict[int, list[dict[str, Any]]] = {}

    for product in product_payloads:
        products_by_page.setdefault(product["page_number"], []).append(product)

    for page_payload in page_payloads:
        page_number = int(page_payload["page_number"])
        section_title = _guess_section_title(page_payload.get("text", ""))
        citation_label = f"{document_title} - p.{page_number}"

        for text_chunk in _split_text(page_payload.get("text", ""), max_chars=max_chars):
            chunks.append(
                {
                    "chunk_index": chunk_index,
                    "content": text_chunk,
                    "page_number": page_number,
                    "section_title": section_title,
                    "citation_label": citation_label,
                    "metadata_json": {
                        "chunk_type": "page_text",
                        "page_metadata": page_payload.get("metadata", {}),
                    },
                }
            )
            chunk_index += 1

        for product in products_by_page.get(page_number, []):
            product_text = _build_product_chunk_text(product)
            chunks.append(
                {
                    "chunk_index": chunk_index,
                    "content": product_text,
                    "page_number": page_number,
                    "section_title": product.get("category") or section_title,
                    "citation_label": citation_label,
                    "metadata_json": {
                        "chunk_type": "product_row",
                        "part_number": product.get("part_number"),
                        "name": product.get("name"),
                    },
                }
            )
            chunk_index += 1

    return chunks


def _split_text(text: str, max_chars: int) -> list[str]:
    normalized = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not normalized:
        return []

    paragraphs = normalized.split("\n")
    chunks: list[str] = []
    current = ""

    for paragraph in paragraphs:
        candidate = paragraph if not current else f"{current}\n{paragraph}"
        if len(candidate) <= max_chars:
            current = candidate
            continue

        if current:
            chunks.append(current)

        current = paragraph

    if current:
        chunks.append(current)

    return chunks


def _build_product_chunk_text(product: dict[str, Any]) -> str:
    """
    Format normalized product attributes into a readable retrieval string.
    """
    parts = [f"Product: {product['name']}"]

    if product.get("part_number"):
        parts.append(f"Part No: {product['part_number']}")
        parts.append(f"Part Number: {product['part_number']}")
        parts.append(f"SKU: {product['part_number']}")

    parts.append(f"Description: {product['description']}")

    if product.get("category"):
        parts.append(f"Category: {product['category']}")

    if product.get("specification_text"):
        parts.append(f"Specifications: {product['specification_text']}")

    if product.get("rating"):
        parts.append(f"Rating: {product['rating']}")

    if product.get("mrp") is not None:
        parts.append(f"MRP: {product['mrp']}")
        parts.append(f"Price: {product['mrp']}")

    if product.get("unit"):
        parts.append(f"Unit: {product['unit']}")

    return "\n".join(parts)


def _guess_section_title(text: str) -> str | None:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and len(stripped) <= 80 and stripped == stripped.upper():
            return stripped.title()

    return None