# Trade-offs, Assumptions, and Limitations

This document outlines the technical design decisions, assumptions made during development, and known limitations of the system.

## 1. Architectural Trade-offs

### Structured vs. Semantic Retrieval
*   **Trade-off**: For price-based queries (e.g., "Hammers under $100"), the system uses a **Regex-SQL Interceptor** instead of pure Vector Search.
*   **Rationale**: Semantic vector search is excellent for concepts but poor at numerical range comparisons. By intercepting these queries, it guarantee 100% mathematical accuracy for price filters, even though it limits the search to predefined patterns.
*   **Assumption**: It assume users will use standard English patterns for budget requests (e.g., "under", "less than").

### Local vs. Cloud Embeddings
*   **Trade-off**: The system uses `SentenceTransformers` (`all-MiniLM-L6-v2`) running locally.
*   **Rationale**: This ensures data privacy and eliminates per-token costs for embedding generation. 
*   **Limitation**: Ingestion is CPU-intensive. Bulk processing thousands of documents may require dedicated background workers or a transition to GPU-accelerated environments.

## 2. Technical Assumptions

*   **Document Format**: It assumes Makita catalogs follow a consistent tabular layout. While the parser has fallbacks, significant changes in catalog design may require regex updates in `parser.py`.
*   **YouTube Transcripts**: It assumes videos have either auto-generated or manual transcripts available in English. Videos without transcripts cannot be ingested.
*   **User Knowledge**: It assumes users have a basic understanding of the sources they are querying.

## 3. System Limitations

### Context Window Constraints
The LLM (Gemini/OpenRouter) has a finite context window. 
*   **Constraint**: It only retrieve the top 5-10 most relevant chunks. 
*   **Impact**: If a user asks a very broad question that requires information spread across 50 different pages, the answer may be incomplete.

### Hallucination Control
*   **Strategy**: It use "Strict Grounding." If no relevant chunks are found, the system refuses to answer.
*   **Risk**: If a chunk is retrieved that is semantically similar but factually unrelated (due to high vector noise), the LLM might still attempt to bridge the gap unless the system prompt is strictly followed.

### Multi-turn Memory
*   **Constraint**: Only the last 4 messages are sent to the LLM.
*   **Rationale**: This saves tokens and prevents the "context drift" that occurs in very long conversations.
