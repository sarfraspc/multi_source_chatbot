# Access Control and RBAC

This document outlines the implementation of Role-Based Access Control (RBAC) and data isolation within the multi-source RAG chatbot, spanning the `accounts`, `chat`, and `sources` apps.

## 1. User Ownership

All user interactions are strictly partitioned by identity at the database level.

*   **Conversation Linkage:** The `Conversation` model (`apps/chat/models.py`) utilizes a direct `ForeignKey` to the Django User model (`settings.AUTH_USER_MODEL`) with `on_delete=models.CASCADE`.
*   **Ownership Enforcement:** A user can only view, interact with, and append messages to conversations directly linked to their `user_id`.

## 2. Source-Level Permissions

Access to ingested data sources is explicitly granted and resolved per user.

*   **Allowed Sources:** Users only have access to a specific subset of sources. This is resolved via `get_user_allowed_source_ids(user)` from `apps.sources.services.permissions`.
*   **Conversation Scope:** When a conversation is created or queried, it defines a requested scope of sources. This scope must always remain a subset of the user's currently allowed sources.

## 3. Enforcement Layers

Access control is enforced both when a user attempts to interact with a conversation and when the RAG pipeline attempts to retrieve context.

### Application Layer
The application layer validates requests before any processing or retrieval occurs.

*   **Routine:** `validate_conversation_access(user, conversation)` in `apps/chat/services/chat_access.py`.
*   **Checks:**
    1.  Verifies `conversation.user_id == user.id` (Owner mismatch verification).
    2.  Extracts requested sources from the conversation (`conversation.sources`).
    3.  Validates that all requested source IDs are present in the user's allowed sources via `validate_requested_source_ids()`.

### Retrieval Layer
The retrieval service (`apps/chat/services/retrieval_service.py`) acts as the final enforcement point, physically limiting the query scope.

*   **Allowed Pool:** Retrieves the current `allowed_ids = get_user_allowed_source_ids(user)`.
*   **Database Search (Lexical/Token):** DB queries are strictly filtered using `.filter(source_id__in=allowed_ids)`.
*   **Vector Search (ChromaDB):** Converts permitted IDs to strings and applies a metadata filter in ChromaDB: `where={"source_id": {"$in": str_allowed_ids}}`.
*   **Hydration Verification:** Context returned from ChromaDB is re-hydrated via the Django ORM, re-applying `.filter(source_id__in=allowed_ids)` to ensure state integrity.

## 4. Security Guarantees

The dual-layer enforcement guarantees strict data isolation:

*   **Prevents Cross-Source Leakage:** By injecting the permitted `source_id` constraints directly into the ChromaDB `where` clause and Django ORM `filter()`, the vector database and relational database are mathematically prevented from returning chunks belonging to unauthorized sources, regardless of semantic similarity.
*   **Defense-in-Depth:** Even if the application layer validation is bypassed, the retrieval layer will drop any chunks not belonging to the authorized pool.

## 5. Security Logging

Unauthorized access attempts are aggressively logged for audit purposes.

*   **Audit Logger:** Utilizes a specialized security logger configured in `settings.py` (`logging.getLogger("security_audit")`).
*   **Access Denied Events:** If `validate_conversation_access()` fails, a warning is emitted logging the `ACCESS_DENIED` event. The log captures:
    *   The user attempting access.
    *   The targeted Conversation ID.
    *   The list of attempted source IDs.
    *   The calculated forbidden source IDs causing the rejection.
