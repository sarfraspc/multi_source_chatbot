# RAG Pipeline

## Overview
The Retrieval-Augmented Generation (RAG) pipeline is coordinated by `apps.chat`, interacting with `apps.accounts` for authentication and `apps.sources` for ingestion. Role-Based Access Control (RBAC) is strictly enforced at both the application and retrieval layers.

## 1. Ingestion
Data ingestion is managed within `apps.sources`:
*   **PDF Parsing**: Handled via Makita to extract structured textual data.
*   **YouTube Transcripts**: Uses transcript extraction tooling for processing video content.

## 2. Chunking
Parsed text from sources is split into manageable pieces (chunks) suitable for both indexing and context limit formatting.

## 3. Embeddings
Chunks are transformed into dense vector representations.
*   **Library**: `SentenceTransformers`
*   **Model**: `all-MiniLM-L6-v2`

## 4. Storage
*   **Vector Database**: Persistent ChromaDB instance indexing the generated document embeddings and corresponding metadata for rapid lookups.

## 5. Retrieval
Retrieval uses a hybrid strategy against ChromaDB:
*   **Exact Match**: Explicit lookup for known entities (e.g., product codes).
*   **Keyword Search**: Lexical matching for distinct query terms.
*   **Semantic Similarity**: Distance-based vector matching via embeddings.
*   **RBAC**: Retrieval-layer filtering ensures the query only returns chunks the authenticated user is permitted to access.

## 6. Prompt Construction
Prompts are built dynamically prior to LLM submission:
*   **Context Injection**: The retrieved chunks are formatted and injected as grounding material.
*   **Conversation History**: Previous messages are appended to provide conversational context.

## 7. LLM Generation
The constructed prompt is transmitted for text generation.
*   **Providers**: Configured to route through Gemini or OpenRouter APIs.

## 8. Citations
Answers returned to the user include traceable references. Metadata from the retrieved chunks provides:
*   Source Name
*   Citation Label
*   Page Number (for paginated documents)

## 9. Hallucination Control
*   **Strict Fallback Response**: A system limit is applied requiring the LLM to output a static fallback message if the retrieved context contains insufficient information to fulfill the user's query.
