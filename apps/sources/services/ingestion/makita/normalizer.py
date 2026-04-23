from decimal import Decimal, InvalidOperation
import re
from typing import Any

"""
Normalize raw extracted table and text rows into clean Makita products.
"""


HEADER_ALIASES = {
    "part_number": {
        "part no",
        "part no.",
        "part number",
        "part #",
        "part#",
        "model no",
        "model number",
    },
    "name": {"name", "product", "item"},
    "description": {"description", "details"},
    "category": {"category", "segment"},
    "specification_text": {"specification", "specifications", "spec", "features"},
    "rating": {"rating", "capacity"},
    "mrp": {"mrp", "price", "list price"},
    "unit": {"unit", "uom"},
}

PART_NUMBER_PATTERN = re.compile(r"^(?=.*\d)[A-Z0-9][A-Z0-9./-]{1,}$")
STRICT_PRODUCT_CODE_FINDER = re.compile(r"\b([A-Z]{1,5}\d{2,}[A-Z0-9./-]*)\b")
MRP_PATTERN = re.compile(r"^\d{1,3}(?:,\d{3})+$|^\d{3,6}(?:\.\d{2})?$")
STAR_PATTERN = re.compile(r"[★☆]+")

TEXT_ROW_PATTERN = re.compile(
    r"^(?P<part_number>[A-Z0-9][A-Z0-9./-]{1,})\s+"
    r"(?P<body>.+?)\s+"
    r"(?P<mrp>\d{1,3}(?:,\d{3})+|\d{3,6})(?:\.\d{2})?$"
)


def normalize_makita_products(
    source_id: int,
    document_id: int,
    page_payloads: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Normalize parsed Makita rows into clean product payloads.
    """
    normalized_products: list[dict[str, Any]] = []

    for page_payload in page_payloads:
        page_number = int(page_payload["page_number"])
        section_title = _guess_section_title(page_payload.get("text", ""))

        for table in page_payload.get("tables", []):
            normalized_products.extend(
                _normalize_table(
                    source_id=source_id,
                    document_id=document_id,
                    page_number=page_number,
                    table=table,
                    section_title=section_title,
                )
            )

    return _dedupe_products(normalized_products)


def _normalize_table(
    source_id: int,
    document_id: int,
    page_number: int,
    table: list[Any],
    section_title: str | None,
) -> list[dict[str, Any]]:
    if not table:
        return []

    first_row = table[0]

    if isinstance(first_row, dict):
        return _normalize_dict_rows(
            source_id,
            document_id,
            page_number,
            table,
            section_title,
        )

    if isinstance(first_row, str):
        return _normalize_text_rows(
            source_id,
            document_id,
            page_number,
            table,
            section_title,
        )

    return _normalize_list_rows(
        source_id,
        document_id,
        page_number,
        table,
        section_title,
    )


def _normalize_dict_rows(
    source_id: int,
    document_id: int,
    page_number: int,
    rows: list[dict[str, Any]],
    section_title: str | None,
) -> list[dict[str, Any]]:
    products = []

    for row in rows:
        normalized_row = {key: _stringify(value) for key, value in row.items()}
        values = _map_dict_row(normalized_row)

        products.extend(
            _build_row_payloads(
                source_id,
                document_id,
                page_number,
                section_title,
                values,
                row,
            )
        )

    return products


def _normalize_text_rows(
    source_id: int,
    document_id: int,
    page_number: int,
    rows: list[str],
    section_title: str | None,
) -> list[dict[str, Any]]:
    products = []

    for row in rows:
        values = _parse_text_row(row)

        products.extend(
            _build_row_payloads(
                source_id,
                document_id,
                page_number,
                section_title,
                values,
                row,
            )
        )

    return products


def _normalize_list_rows(
    source_id: int,
    document_id: int,
    page_number: int,
    rows: list[list[str]],
    section_title: str | None,
) -> list[dict[str, Any]]:
    header_index, header_map = _find_header_mapping(rows)

    if header_map is not None:
        data_rows = rows[header_index + 1 :]
        return _normalize_list_rows_with_header(
            source_id,
            document_id,
            page_number,
            data_rows,
            section_title,
            header_map,
        )

    products = []

    for row in rows:
        values = _parse_list_row_without_header(row)

        products.extend(
            _build_row_payloads(
                source_id,
                document_id,
                page_number,
                section_title,
                values,
                row,
            )
        )

    return products


def _normalize_list_rows_with_header(
    source_id: int,
    document_id: int,
    page_number: int,
    rows: list[list[str]],
    section_title: str | None,
    header_map: dict[str, int],
) -> list[dict[str, Any]]:
    products = []

    for row in rows:
        if _is_noise_row(row):
            continue

        values = {
            field_name: _get_cell(row, index)
            for field_name, index in header_map.items()
        }

        products.extend(
            _build_row_payloads(
                source_id,
                document_id,
                page_number,
                section_title,
                values,
                row,
            )
        )

    return products


def _find_header_mapping(
    table: list[list[str]],
) -> tuple[int, dict[str, int] | None]:
    for row_index, row in enumerate(table):
        mapping = {}

        for cell_index, cell in enumerate(row):
            normalized = _normalize_header(cell)

            for field_name, aliases in HEADER_ALIASES.items():
                if normalized in aliases and field_name not in mapping:
                    mapping[field_name] = cell_index

        if "description" in mapping and "mrp" in mapping:
            return row_index, mapping

    return -1, None


def _map_dict_row(row: dict[str, str]) -> dict[str, str]:
    values: dict[str, str] = {}

    for key, value in row.items():
        normalized_key = _normalize_header(key)

        for field_name, aliases in HEADER_ALIASES.items():
            if normalized_key in aliases:
                values[field_name] = value.strip()

    if not values:
        values = {
            "part_number": row.get("part_number", "").strip(),
            "description": row.get("description", "").strip(),
            "rating": row.get("rating", "").strip(),
            "mrp": row.get("mrp", "").strip(),
            "name": row.get("name", "").strip(),
        }

    return values


def _parse_text_row(row: str) -> dict[str, str]:
    normalized = _normalize_whitespace(row)
    match = TEXT_ROW_PATTERN.match(normalized)

    if not match:
        return {}

    description, rating = _split_description_and_rating(match.group("body"))

    return {
        "part_number": match.group("part_number").strip(),
        "description": description,
        "rating": rating,
        "mrp": match.group("mrp").strip(),
    }


def _parse_list_row_without_header(row: list[str]) -> dict[str, str]:
    cleaned_row = [cell.strip() for cell in row if cell and cell.strip()]

    if _is_noise_row(cleaned_row):
        return {}

    if len(cleaned_row) < 3:
        return {}

    if not PART_NUMBER_PATTERN.match(cleaned_row[0]):
        return {}

    if not MRP_PATTERN.match(cleaned_row[-1]):
        return {}

    middle_cells = cleaned_row[1:-1]
    rating = ""

    if middle_cells and _looks_like_rating(middle_cells[-1]):
        rating = middle_cells.pop()

    description = " ".join(middle_cells).strip()

    return {
        "part_number": cleaned_row[0],
        "description": description,
        "rating": rating,
        "mrp": cleaned_row[-1],
    }


def _build_row_payloads(
    source_id: int,
    document_id: int,
    page_number: int,
    section_title: str | None,
    values: dict[str, str],
    raw_row: Any,
) -> list[dict[str, Any]]:
    if not values:
        return []

    expanded_values = _expand_merged_values(values)
    payloads = []

    for value in expanded_values:
        product = _build_single_row_payload(
            source_id,
            document_id,
            page_number,
            section_title,
            value,
            raw_row,
        )

        if product is not None:
            payloads.append(product)

    return payloads


def _expand_merged_values(values: dict[str, str]) -> list[dict[str, str]]:
    """
    Split merged product rows into independent distinct product dictionaries.
    """
    description = (values.get("description") or values.get("name") or "").strip()
    part_number = (values.get("part_number") or "").strip()
    mrp_final = (values.get("mrp") or "").strip()

    match = re.search(
        r"(?<![A-Z0-9-])([A-Z]{1,4}-?\d{3,6})([A-Z](?:\s|$))?",
        description,
    )

    if not match:
        for candidate in STRICT_PRODUCT_CODE_FINDER.finditer(description):
            token = candidate.group(0)

            if token != part_number and PART_NUMBER_PATTERN.match(token):
                match = candidate
                break

    if not match:
        return [values]

    part2 = match.group(1) if match.lastindex and match.lastindex >= 1 else match.group(0)
    before = description[: match.start()].strip()
    after = description[match.end() :].strip()

    mrp_pattern = re.compile(
        r"\b(?P<mrp>\d{1,3}(?:,\d{3})+|\d{3,6})(?:\.\d{2})?\b"
    )

    mrp_matches = list(mrp_pattern.finditer(before))
    mrp1_match = mrp_matches[-1] if mrp_matches else None

    v1 = values.copy()
    v2 = values.copy()

    v1.pop("name", None)
    v1.pop("rating", None)
    v2.pop("name", None)
    v2.pop("rating", None)

    if mrp1_match:
        v1["mrp"] = mrp1_match.group("mrp")
        v1["description"] = before[: mrp1_match.start()].strip()
    else:
        v1["description"] = before

    v2["part_number"] = part2
    v2["description"] = after
    v2["mrp"] = mrp_final

    return [v1, v2]


def _build_single_row_payload(
    source_id: int,
    document_id: int,
    page_number: int,
    section_title: str | None,
    values: dict[str, str],
    raw_row: Any,
) -> dict[str, Any] | None:
    part_number = values.get("part_number", "").strip() or None
    name = (values.get("name") or values.get("description") or "").strip()
    description = (values.get("description") or values.get("name") or "").strip()

    mrp = _parse_decimal(values.get("mrp"))

    star_rating = _extract_star_rating(name, description)
    cleaned_name = _strip_star_symbols(name)
    cleaned_description = _strip_star_symbols(description)

    rating = values.get("rating", "").strip()

    if not rating:
        desc_only, extracted_rating = _split_description_and_rating(
            cleaned_description
        )
        rating = extracted_rating or star_rating
        cleaned_description = desc_only

    if _is_noise_values(values):
        return None

    if not cleaned_description:
        return None

    if not part_number and mrp is None:
        return None

    if part_number and not PART_NUMBER_PATTERN.match(part_number):
        return None

    if _contains_other_part_number(cleaned_name, part_number):
        return None

    if _contains_other_part_number(cleaned_description, part_number):
        return None

    return {
        "source_id": source_id,
        "document_id": document_id,
        "part_number": part_number,
        "name": (cleaned_name or part_number or "")[:255],
        "description": cleaned_description,
        "category": (values.get("category") or section_title or "").strip() or None,
        "specification_text": (
            values.get("specification_text") or ""
        ).strip() or None,
        "rating": rating or None,
        "mrp": mrp,
        "unit": (values.get("unit") or "").strip() or None,
        "page_number": page_number,
        "raw_row_json": {
            "raw_row": raw_row,
            "mapped_values": values,
            "section_title": section_title,
        },
    }


def _dedupe_products(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped = []
    seen = set()

    for product in products:
        key = (
            product.get("page_number"),
            product.get("part_number"),
            product.get("description"),
            str(product.get("mrp")),
        )

        if key in seen:
            continue

        seen.add(key)
        deduped.append(product)

    return deduped


def _contains_other_part_number(
    text: str,
    primary_part_number: str | None,
) -> bool:
    if not text:
        return False

    found = {
        token
        for token in STRICT_PRODUCT_CODE_FINDER.findall(text)
        if PART_NUMBER_PATTERN.match(token)
    }

    if primary_part_number:
        found.discard(primary_part_number)

    return len(found) > 0


def _is_noise_values(values: dict[str, str]) -> bool:
    text = " ".join(v for v in values.values() if v).strip()

    if not text:
        return True

    normalized = _normalize_header(text)

    return normalized.startswith("part no") or normalized == "description"


def _is_noise_row(row: list[str]) -> bool:
    if not row:
        return True

    text = " ".join(cell.strip() for cell in row if cell and cell.strip())

    if not text:
        return True

    normalized = _normalize_header(text)

    if normalized.startswith("part no") and "mrp" in normalized:
        return True

    if normalized in {"mrp", "description", "rating"}:
        return True

    return False


def _guess_section_title(text: str) -> str | None:
    for line in text.splitlines():
        stripped = line.strip()

        if stripped and len(stripped) <= 80 and stripped == stripped.upper():
            return stripped.title()

    return None


def _normalize_header(value: str) -> str:
    value = _normalize_whitespace(value).lower().replace("_", " ")
    return re.sub(r"[^a-z0-9# ]+", "", value)


def _normalize_whitespace(value: str) -> str:
    return re.sub(r"[ \u00a0]+", " ", value).strip()


def _get_cell(row: list[str], index: int) -> str:
    if index >= len(row):
        return ""

    return row[index].strip()


def _split_description_and_rating(body: str) -> tuple[str, str]:
    body = _normalize_whitespace(body)

    rating_match = re.search(
        r"(?P<rating>\d+(?:\.\d+)?\s*(?:w|v|a|ah|rpm|mm|kg|l|ml|m|nm|bar|db|cm|inch|in))$",
        body,
        re.IGNORECASE,
    )

    if not rating_match:
        return body, ""

    rating = rating_match.group("rating").strip()
    description = body[: rating_match.start()].strip(" -")

    return description, rating


def _looks_like_rating(value: str) -> bool:
    return bool(
        re.search(
            r"\d+(?:\.\d+)?\s*(?:w|v|a|ah|rpm|mm|kg|l|ml|m|nm|bar|db|cm|inch|in)$",
            value.strip(),
            re.IGNORECASE,
        )
    )


def _parse_decimal(value: str | None) -> Decimal | None:
    if not value:
        return None

    cleaned = re.sub(r"[^0-9.]", "", value)

    if not cleaned:
        return None

    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _extract_star_rating(*values: str) -> str:
    for value in values:
        match = STAR_PATTERN.search(value or "")

        if match:
            return match.group(0)

    return ""


def _strip_star_symbols(value: str) -> str:
    cleaned = STAR_PATTERN.sub(" ", value or "")
    return _normalize_whitespace(cleaned)


def _stringify(value: Any) -> str:
    if value is None:
        return ""

    return str(value)