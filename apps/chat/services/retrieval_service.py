"""
Context Retrieval Service Module.

Implements a hybrid retrieval pipeline combining exact lexical matching (SKUs/Codes),
tokenized keyword search, and semantic vector search via ChromaDB. Enforces multi-level
RBAC to ensure users only retrieve data from authorized sources.
"""

import logging
import operator
import re
from functools import reduce
from typing import Any, Dict, List, Optional

from django.contrib.auth import get_user_model
from django.db.models import Case, IntegerField, Q, Value, When

from apps.chat.services.vector_store import get_collection
from apps.sources.models import SourceChunk, MakitaProduct
from apps.sources.services.permissions import get_user_allowed_source_ids

logger = logging.getLogger(__name__)
User = get_user_model()


def extract_identifiers(query: str) -> List[str]:
    """
    Extract product codes, SKUs, and specifications from the query.

    Looks for alphanumeric strings that contain at least one digit, optionally
    including hyphens (e.g., D-64250, HR2470, 18V, 500W).

    Args:
        query: User input string.

    Returns:
        List[str]: Unique list of detected identifiers.
    """
    if not query:
        return []
    
    # Matches words containing at least one digit, allowing hyphens inside
    raw_matches = re.findall(r'\b[a-zA-Z0-9\-]*[0-9][a-zA-Z0-9\-]*\b', query)
    
    # Clean up leading/trailing hyphens and keep length >= 2
    identifiers = [m.strip('-') for m in raw_matches if len(m.strip('-')) >= 2]
    
    return list(dict.fromkeys(identifiers))


def extract_price_range(query: str) -> Optional[float]:
    """
    Extract a maximum price limit from the query.
    Looks for phrases like 'under X', 'less than X', 'below X'.
    """
    if not query:
        return None
    match = re.search(r'(?:under|less than|below|cheaper than)\s*\$?(\d+(?:\.\d{1,2})?)', query.lower())
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            pass
    return None


def extract_descriptive_tokens(query: str) -> List[str]:
    """
    Extract plain descriptive words for keyword-based ranking.

    Excludes purely numeric or mixed alphanumeric identifiers. Ignores common
    short stop words.

    Args:
        query: User input string.

    Returns:
        List[str]: Low-cased descriptive tokens.
    """
    if not query:
        return []
        
    # Matches purely alphabetic words with length >= 3
    raw_matches = re.findall(r'\b[a-zA-Z]{3,}\b', query)
    tokens = list(dict.fromkeys([m.lower() for m in raw_matches]))
    
    # Basic stop words filtering
    stop_words = {
        'the', 'and', 'for', 'with', 'this', 'that', 'how', 'what', 'are', 'can', 'you'
    }
    return [t for t in tokens if t not in stop_words][:20]


def retrieve_context(
    user: User,
    query: str,
    source_ids: Optional[List[int]] = None,
    top_k: int = 5
) -> List[Dict[str, Any]]:
    """
    Execute a multi-stage hybrid retrieval process.

    Stages:
        1. Exact Lexical (SKUs/Identifiers) - Highest Priority
        2. Token Lexical (Descriptive words) - AND-style ranking fallback
        3. Semantic Vector Search - General context fallback

    Args:
        user: The authentication user requesting context.
        query: The user's query text.
        source_ids: Optional explicit filter for specific conversation sources.
        top_k: Maximum number of chunks to return (1-10).

    Returns:
        List[Dict[str, Any]]: List of formatted chunk objects with metadata.
    """
    top_k = max(1, min(10, top_k))
    query = (query or "").strip()[:1000]

    try:
        allowed_ids = get_user_allowed_source_ids(user)

        if source_ids is not None:
            allowed_ids = list(set(allowed_ids).intersection(set(source_ids)))

        if not allowed_ids or not query:
            logger.info(
                "User %s has no valid source access or provided empty query.", user.id
            )
            return []

        merged_chunks = []
        seen_chunk_ids = set()
        lexical_matches_count = 0
        token_matches_count = 0
        semantic_count = 0
        
        identifiers = extract_identifiers(query)
        tokens = extract_descriptive_tokens(query)

        if identifiers:
            lexical_q = Q()
            for ident in identifiers:
                ident_norm = ident.replace('-', '')
                
                # Search exact string match
                lexical_q |= Q(content__icontains=ident) | Q(citation_label__icontains=ident)
                
                # Search normalized (hyphen-less) string if it differs
                if ident != ident_norm:
                    lexical_q |= (
                        Q(content__icontains=ident_norm) | 
                        Q(citation_label__icontains=ident_norm)
                    )

            # DB Lookup enforcing RBAC Layer 2: Chunk Ownership/Access
            exact_matches = (
                SourceChunk.objects.filter(source_id__in=allowed_ids)
                .filter(lexical_q)
                .select_related('source', 'document')
                .order_by("page_number", "chunk_index", "id")
            )

            for chunk in exact_matches:
                if chunk.id not in seen_chunk_ids:
                    merged_chunks.append(chunk)
                    seen_chunk_ids.add(chunk.id)
                    lexical_matches_count += 1
                    
        semantic_candidates = []
        if len(merged_chunks) < top_k:
            str_allowed_ids = [str(sid) for sid in allowed_ids]
            candidate_pool_size = top_k * 2
            collection = get_collection()
            
            # Execute ChromaDB search enforcing RBAC via metadata
            results = collection.query(
                query_texts=[query],
                n_results=candidate_pool_size,
                where={"source_id": {"$in": str_allowed_ids}}
            )

            if results['ids'] and results['ids'][0]:
                retrieved_str_ids = results['ids'][0]
                valid_int_ids = [int(cid) for cid in retrieved_str_ids if cid.isdigit()]
                
                if valid_int_ids:
                    # Hydrate candidates via DB to ensure state integrity
                    db_chunks = (
                        SourceChunk.objects.filter(
                            id__in=valid_int_ids,
                            source_id__in=allowed_ids
                        )
                        .select_related('source', 'document')
                    )
                    
                    chunk_map = {chunk.id: chunk for chunk in db_chunks}
                    
                    for cid in valid_int_ids:
                        if cid in chunk_map and cid not in seen_chunk_ids:
                            semantic_candidates.append(chunk_map[cid])

        lexical_candidates = []
        if len(merged_chunks) < top_k and tokens:
            token_q = Q()
            match_expressions = []
            
            for token in tokens:
                q_cond = Q(content__icontains=token) | Q(citation_label__icontains=token)
                token_q |= q_cond
                
                # Assign a score of 1 for every token matched
                match_expressions.append(
                    Case(
                        When(q_cond, then=Value(1)),
                        default=Value(0),
                        output_field=IntegerField()
                    )
                )
            
            if match_expressions:
                # Sum score to create AND-style ranking (higher match_count = more relevant)
                match_count_expr = reduce(operator.add, match_expressions)
                
                token_matches = (
                    SourceChunk.objects.filter(source_id__in=allowed_ids)
                    .filter(token_q)
                    .exclude(id__in=seen_chunk_ids)
                    .annotate(match_count=match_count_expr)
                    .select_related('source', 'document')
                    .order_by('-match_count', "page_number", "chunk_index", "id")[:top_k]
                )
                
                for chunk in token_matches:
                    if chunk.id not in seen_chunk_ids:
                        lexical_candidates.append(chunk)

        # Interleave semantic and lexical candidates
        idx = 0
        while len(merged_chunks) < top_k and (idx < len(semantic_candidates) or idx < len(lexical_candidates)):
            if len(merged_chunks) < top_k and idx < len(semantic_candidates):
                chk = semantic_candidates[idx]
                if chk.id not in seen_chunk_ids:
                    merged_chunks.append(chk)
                    seen_chunk_ids.add(chk.id)
                    semantic_count += 1
                    
            if len(merged_chunks) < top_k and idx < len(lexical_candidates):
                chk = lexical_candidates[idx]
                if chk.id not in seen_chunk_ids:
                    merged_chunks.append(chk)
                    seen_chunk_ids.add(chk.id)
                    token_matches_count += 1
                    
            idx += 1

        # Diagnostic logging
        logger.info(
            "Lexical matches=%s token_matches=%s semantic_added=%s query='%s'",
            lexical_matches_count,
            token_matches_count,
            semantic_count,
            query
        )

        formatted_results = []
        
        # Price Range Query Injection
        max_price = extract_price_range(query)
        if max_price is not None:
            affordable_products = MakitaProduct.objects.filter(
                source_id__in=allowed_ids,
                mrp__lte=max_price
            ).order_by('-mrp')[:15]
            
            if affordable_products.exists():
                lines = [f"Database explicitly lists these products under ${max_price}:"]
                for p in affordable_products:
                    lines.append(f"- {p.name} (Part No: {p.part_number}): ${p.mrp}")
                
                formatted_results.append({
                    "chunk_id": "db_price_query",
                    "content": "\n".join(lines),
                    "source_id": affordable_products[0].source_id,
                    "source_name": "Product Database",
                    "section_title": f"Products under ${max_price}",
                    "citation_label": "Price Filter Query",
                    "page_number": None
                })

        for chunk in merged_chunks[:top_k]:
            formatted_results.append({
                "chunk_id": chunk.id,
                "content": chunk.content,
                "source_id": chunk.source_id,
                "source_name": chunk.source.name if chunk.source else "Unknown",
                "section_title": chunk.section_title,
                "citation_label": chunk.citation_label,
                "page_number": getattr(chunk, 'page_number', None)
            })

        return formatted_results

    except Exception as e:
        logger.error(
            "Hybrid retrieval failed for user %s, query '%s': %s", 
            user.id, query, str(e), exc_info=True
        )
        return []