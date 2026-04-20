import re
from typing import Any, Dict, List, Optional

from django.contrib.auth import get_user_model
from django.db.models import Case, IntegerField, Value, When

from apps.sources.models import SourceChunk
from apps.sources.services.permissions import get_user_allowed_source_ids


User = get_user_model()


def tokenize_query(query: str) -> List[str]:
    """
    Extract unique, meaningful keywords from a raw query string.
    Filters out short words (length < 3) and preserves the original order.

    Args:
        query: The raw search query string.

    Returns:
        List[str]: A list of ordered, deduplicated, lowercase keywords.
    """
    if not query:
        return []

    clean_words = re.findall(r'\b\w{3,}\b', query.lower())
    
    return list(dict.fromkeys(clean_words))


def retrieve_context(
    user: User,
    query: str,
    source_ids: Optional[List[int]] = None,
    top_k: int = 5
) -> List[Dict[str, Any]]:
    """
    Retrieve and rank relevant document chunks based on user permissions, 
    optimized database relations, and keyword overlap.

    Args:
        user: The Django User instance making the request.
        query: The search string.
        source_ids: Optional list of source IDs to narrow down context.
        top_k: Maximum number of chunks to return (clamped between 1 and 10).

    Returns:
        List[Dict[str, Any]]: List of dictionaries containing formatted chunk data.
    """
    top_k = max(1, min(10, top_k))

    allowed_ids = get_user_allowed_source_ids(user)

    if source_ids is not None:
        allowed_ids = list(
            dict.fromkeys([sid for sid in source_ids if sid in allowed_ids])
        )

    if not allowed_ids:
        return []

    keywords = tokenize_query(query)

    if not keywords:
        return []

    qs = SourceChunk.objects.filter(
        source_id__in=allowed_ids
    ).select_related('source', 'document')

    score_expression = Value(0, output_field=IntegerField())

    for kw in keywords:
        score_expression += Case(
            When(content__icontains=kw, then=Value(1)),
            default=Value(0),
            output_field=IntegerField()
        )

    qs = (
        qs.annotate(match_score=score_expression)
        .filter(match_score__gt=0)
        .order_by('-match_score', 'page_number', 'chunk_index')
    )

    results = []
    
    for chunk in qs[:top_k]:
        results.append({
            "chunk_id": chunk.id,
            "content": chunk.content,
            "source_id": chunk.source_id,
            "source_name": chunk.source.name,
            "citation_label": chunk.citation_label,
            "page_number": chunk.page_number
        })

    return results