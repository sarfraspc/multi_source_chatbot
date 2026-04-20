import re
from pathlib import Path
from typing import Any

"""
Parse Makita PDF catalogues into structured text and tabular rows.
"""


PARSER_VERSION = "1.0.0"

HEADER_PATTERN = re.compile(
    r"part\s*(?:no|number)\.?.*description.*mrp",
    re.IGNORECASE,
)

PART_NUMBER_PATTERN = re.compile(r"^(?=.*\d)[A-Z0-9][A-Z0-9./-]{1,}$")
STRICT_PRODUCT_CODE_FINDER = re.compile(r"\b[A-Z]{1,5}\d{2,}[A-Z0-9./-]*\b")
MRP_PATTERN = re.compile(r"(?P<mrp>\d{1,3}(?:,\d{3})+|\d{3,6})(?:\.\d{2})?$")

TEXT_ROW_PATTERN = re.compile(
    r"^(?P<part_number>[A-Z0-9][A-Z0-9./-]{1,})\s+"
    r"(?P<body>.+?)\s+"
    r"(?P<mrp>\d{1,3}(?:,\d{3})+|\d{3,6})(?:\.\d{2})?$"
)


def parse_makita_pdf(file_path: str) -> list[dict[str, Any]]:
    """
    Parse Makita catalogue page by page.

    Strategy:
    1. Extract raw text using pypdf
    2. Extract tables using pdfplumber when available
    3. Infer table rows from text when table extraction is weak
    """
    reader = _load_pdf_reader(file_path)
    plumber_tables_by_page = _extract_tables_with_pdfplumber(file_path)

    page_payloads: list[dict[str, Any]] = []

    for index, page in enumerate(reader.pages, start=1):
        text = _extract_page_text(page).strip()

        text_tables = _extract_tables_from_text(text)
        formal_tables = plumber_tables_by_page.get(index - 1, [])

        usable_formal_row_count = _count_usable_formal_rows(formal_tables)

        if usable_formal_row_count >= 2:
            tables = formal_tables
        else:
            tables = formal_tables + text_tables

        page_payloads.append(
            {
                "page_number": index,
                "text": text,
                "tables": tables,
                "metadata": {
                    "file_name": Path(file_path).name,
                    "character_count": len(text),
                    "formal_table_count": len(formal_tables),
                    "text_table_count": len(text_tables),
                    "table_count": len(tables),
                    "inferred_row_count": sum(len(table) for table in text_tables),
                    "usable_formal_row_count": usable_formal_row_count,
                    "used_formal_tables_only": usable_formal_row_count >= 2,
                },
            }
        )

    return page_payloads


def _load_pdf_reader(file_path: str):
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "pypdf is required for Makita PDF ingestion."
        ) from exc

    return PdfReader(file_path)


def _extract_page_text(page: Any) -> str:
    """
    Extract page text using layout mode, falling back to basic extraction.
    """
    try:
        text = page.extract_text(extraction_mode="layout")
        if text:
            return text
    except TypeError:
        pass

    return page.extract_text() or ""


def _extract_tables_with_pdfplumber(
    file_path: str,
) -> dict[int, list[list[Any]]]:
    try:
        import pdfplumber
    except ImportError:
        return {}

    extracted_tables: dict[int, list[list[Any]]] = {}

    with pdfplumber.open(file_path) as pdf:
        for page_index, page in enumerate(pdf.pages):
            page_tables = []

            for table in page.extract_tables() or []:
                cleaned_table = []

                for row in table:
                    cells = [
                        str(cell).strip() if cell is not None else ""
                        for cell in row
                    ]

                    if any(cells):
                        cleaned_table.append(cells)

                if cleaned_table:
                    page_tables.append(cleaned_table)

            if page_tables:
                extracted_tables[page_index] = page_tables

    return extracted_tables


def _extract_tables_from_text(text: str) -> list[list[Any]]:
    if not text:
        return []

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    tables: list[list[Any]] = []

    header_rows = _extract_header_driven_rows(lines)
    if header_rows:
        tables.append(header_rows)

    inferred_rows = _extract_pattern_rows(lines)
    if inferred_rows:
        tables.append(inferred_rows)

    positional_rows = _extract_positional_rows(lines)
    if positional_rows:
        tables.append(positional_rows)

    return _dedupe_tables(tables)


def _extract_header_driven_rows(lines: list[str]) -> list[dict[str, str]]:
    rows = []
    header_seen = False

    for line in lines:
        normalized_line = _normalize_line(line)

        if HEADER_PATTERN.search(normalized_line):
            header_seen = True
            continue

        if not header_seen:
            continue

        row = _parse_text_row_to_dict(line)

        if row:
            rows.append(row)
            continue

        cells = _split_table_line(line)

        if _looks_like_product_cells(cells):
            rows.append(_cells_to_row_dict(cells))
            continue

        if rows and not _looks_like_continuation(line):
            break

    return rows


def _extract_pattern_rows(lines: list[str]) -> list[str]:
    rows = []

    for line in lines:
        if _parse_text_row_to_dict(line):
            rows.append(line)

    return rows


def _extract_positional_rows(lines: list[str]) -> list[list[str]]:
    rows = []

    for line in lines:
        cells = _split_table_line(line)

        if _looks_like_product_cells(cells):
            rows.append(cells)

    return rows


def _dedupe_tables(tables: list[list[Any]]) -> list[list[Any]]:
    deduped = []
    seen_signatures: set[tuple[str, ...]] = set()

    for table in tables:
        signature = tuple(
            _row_signature(row)
            for row in table
            if _row_signature(row)
        )

        if not signature:
            continue

        if signature in seen_signatures:
            continue

        seen_signatures.add(signature)
        deduped.append(table)

    return deduped


def _row_signature(row: Any) -> str:
    if isinstance(row, dict):
        return "|".join(
            f"{key}:{row.get(key, '')}"
            for key in sorted(row)
        )

    if isinstance(row, list):
        return "|".join(str(cell).strip() for cell in row)

    return str(row).strip()


def _parse_text_row_to_dict(line: str) -> dict[str, str] | None:
    """
    Parse a raw inferred text line into a standardized product dictionary.
    """
    normalized_line = _normalize_line(line)
    match = TEXT_ROW_PATTERN.match(normalized_line)

    if not match:
        return None

    body = match.group("body").strip()
    part_number = match.group("part_number").strip()

    if _contains_multiple_products(body, part_number):
        merge_pattern = re.search(
            r"(\d{1,3}(?:,\d{3})+|\d{3,6})(?:\.\d{2})?\s+[A-Z]{1,5}\d{2,}",
            body,
            re.IGNORECASE,
        )

        if not merge_pattern:
            return None

    description, rating = _split_description_and_rating(body)

    if not description:
        return None

    return {
        "part_number": part_number,
        "description": description,
        "rating": rating,
        "mrp": match.group("mrp").strip(),
    }


def _split_description_and_rating(body: str) -> tuple[str, str]:
    rating_match = re.search(
        r"(?P<rating>\d+(?:\.\d+)?\s*(?:w|v|a|ah|rpm|mm|kg|l|ml|m|nm|bar|db|cm|inch|in))$",
        body,
        re.IGNORECASE,
    )

    if not rating_match:
        return body.strip(), ""

    rating = rating_match.group("rating").strip()
    description = body[: rating_match.start()].strip(" -")

    return description, rating


def _split_table_line(line: str) -> list[str]:
    normalized = _normalize_line(line)

    if "\t" in normalized:
        return [
            cell.strip()
            for cell in normalized.split("\t")
            if cell.strip()
        ]

    return [
        cell.strip()
        for cell in re.split(r"\s{2,}", normalized)
        if cell.strip()
    ]


def _looks_like_product_cells(cells: list[str]) -> bool:
    if len(cells) < 3:
        return False

    if not PART_NUMBER_PATTERN.match(cells[0]):
        return False

    if not MRP_PATTERN.search(cells[-1]):
        return False

    return True


def _cells_to_row_dict(cells: list[str]) -> dict[str, str]:
    part_number = cells[0].strip()
    mrp = cells[-1].strip()

    middle_cells = [
        cell.strip()
        for cell in cells[1:-1]
        if cell.strip()
    ]

    rating = ""

    if middle_cells and _looks_like_rating(middle_cells[-1]):
        rating = middle_cells.pop()

    description = " ".join(middle_cells).strip()

    return {
        "part_number": part_number,
        "description": description,
        "rating": rating,
        "mrp": mrp,
    }


def _looks_like_rating(value: str) -> bool:
    return bool(
        re.search(
            r"\d+(?:\.\d+)?\s*(?:w|v|a|ah|rpm|mm|kg|l|ml|m|nm|bar|db|cm|inch|in)$",
            value.strip(),
            re.IGNORECASE,
        )
    )


def _looks_like_continuation(line: str) -> bool:
    stripped = line.strip()

    if not stripped:
        return False

    if HEADER_PATTERN.search(stripped):
        return False

    first_token = stripped.split()[0]

    return not PART_NUMBER_PATTERN.match(first_token)


def _normalize_line(line: str) -> str:
    return re.sub(r"[ \u00a0]+", " ", line).strip()


def _count_usable_formal_rows(
    formal_tables: list[list[Any]],
) -> int:
    count = 0

    for table in formal_tables:
        for row in table:
            if isinstance(row, dict):
                if (
                    row.get("part_number")
                    or row.get("Part No.")
                    or row.get("Description")
                ):
                    count += 1

            elif isinstance(row, list):
                cleaned = [
                    str(cell).strip()
                    for cell in row
                    if str(cell).strip()
                ]

                if _looks_like_product_cells(cleaned):
                    count += 1

    return count


def _contains_multiple_products(
    text: str,
    primary_part_number: str,
) -> bool:
    found = {
        token
        for token in STRICT_PRODUCT_CODE_FINDER.findall(text)
        if PART_NUMBER_PATTERN.match(token)
    }

    found.discard(primary_part_number)

    return len(found) > 0