import logging
from typing import Any, Dict, List, Optional

from django.contrib.auth import get_user_model
from django.db.models import Case, When, IntegerField

from apps.sources.models import SourceChunk
from apps.sources.services.permissions import get_user_allowed_source_ids
from apps.chat.services.vector_store import get_collection


logger = logging.getLogger(__name__)
User = get_user_model()


def retrieve_context(
    user: User,
    query: str,
    source_ids: Optional[List[int]] = None,
    top_k: int = 5
) -> List[Dict[str, Any]]:
    """
    Semantically retrieves document chunks matching the user's query.
    Enforces RBAC at the vector DB level and hydrates results from the database.
    """
    top_k = max(1, min(10, top_k))
    
    query = (query or "").strip()[:1000]

    try:
        allowed_ids = get_user_allowed_source_ids(user)

        if source_ids is not None:
            allowed_ids = list(set(allowed_ids).intersection(set(source_ids)))

        # Fix 4: Simplified empty query check
        if not allowed_ids or not query:
            logger.info(f"User {user.id} has no valid source access or provided empty query.")
            return []

        str_allowed_ids = [str(sid) for sid in allowed_ids]

        collection = get_collection()
        
        results = collection.query(
            query_texts=[query],
            n_results=top_k,
            where={"source_id": {"$in": str_allowed_ids}},
            include=["metadatas"] 
        )

        if not results['ids'] or not results['ids'][0]:
            return []

        retrieved_str_ids = results['ids'][0]

        valid_int_ids = []
        for cid in retrieved_str_ids:
            try:
                valid_int_ids.append(int(cid))
            except ValueError:
                logger.warning("Invalid non-integer chunk ID found in ChromaDB: %s", cid)

        if not valid_int_ids:
            return []

        preserved_order = Case(
            *[When(id=pk, then=pos) for pos, pk in enumerate(valid_int_ids)],
            output_field=IntegerField()
        )

        db_chunks = (
            SourceChunk.objects.filter(
                id__in=valid_int_ids,
                source_id__in=allowed_ids
            )
            .select_related('source', 'document')
            .order_by(preserved_order)
        )

        formatted_results = []
        for chunk in db_chunks:
            formatted_results.append({
                "chunk_id": chunk.id,
                "content": chunk.content,
                "source_id": chunk.source_id,
                "source_name": chunk.source.name,
                "citation_label": chunk.citation_label,
                "page_number": chunk.page_number
            })


        return formatted_results

    except Exception as e:
        logger.error(
            "Semantic retrieval failed for user %s, query '%s': %s", 
            user.id, query, str(e), exc_info=True
        )
        return []