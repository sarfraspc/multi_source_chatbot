# Multi-Source Chatbot

## 1. Overview
A fully functional multi-source RAG chatbot prototype built on Django. The system ingests structured and unstructured data, generates semantic embeddings via SentenceTransformers, and persists them in a local ChromaDB instance. User queries are grounded in recovered context and passed to the configured LLM Providers: Gemini and OpenRouter (configurable) for generation. Strict Role-Based Access Control (RBAC) prevents cross-source data leakage, enforced identically at both the application and retrieval layers.

## 2. Features
* **Multi-Source Ingestion (`apps.sources`)**: Automated parsing, chunking, and metadata extraction of PDF documents (e.g., Makita manuals) and YouTube video transcripts into `SourceChunk` models.
* **Semantic Hybrid Retrieval (`apps.chat`)**: Converts user queries into dense vectors using local SentenceTransformers for similarity search against indexed sources.
* **Strict Security Enforcement**: Multi-layer RBAC guarantees users only query and retrieve context from data sources they explicitly own or have role-based permission to view.
* **Hallucination Control**: Prompt engineering forces the LLM to answer strictly from retrieved chunks, returning exact source metadata such as `page_number` and `citation_label`.
* **Automated Data Pipelines**: Custom Django management commands handle bulk database seeding, embedding builds, and ingestion automation.

## 3. Tech Stack
* **Web Framework**: Django (Python)
* **Databases**: MySQL (relational storage for users, conversations, and sources) & ChromaDB (local vector storage).
* **AI & Embeddings**: SentenceTransformers (local embedding models) & OpenRouter API (external LLM provider inference).
* **Ingestion Ecosystem**: Python PDF parsing libraries and `youtube-transcript-api` for video ingestion.

## 4. Setup Instructions

```bash
# 1. Setup virtual environment and dependencies
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 2. Configure Environment
cp .env.example .env
# Edit .env to configure MySQL credentials and API_KEY.

# 3. Apply Migrations
python manage.py migrate

# 4. Ingest Sources and Build Semantics
python manage.py seed_sources
python manage.py build_embeddings

# 5. Start Server
python manage.py runserver
```

## 5. Example Queries
* "What is the battery fully-charged voltage for the Makita driver drill?"
* "Summarize the safety warnings regarding power tool grounding."
* "List the maintenance steps mentioned in the latest ingested YouTube tutorial."

## 6. Evaluation Approach
* **Unit Testing (`apps.chat.tests`)**: Validates system resilience against edge cases such as greeting bypasses, empty retrieval fallbacks, OpenRouter API runtime limits, and invalid inputs.
* **Security & RBAC Auditing**: Integration tests assert that user queries cannot retrieve vector chunks unassociated with their authorized scopes.
* **Groundedness Verification**: Mocks test deterministic extraction of metadata fields (`page_number`, `citation_label`) to ensure RAG pipelines accurately map LLM citations back to their origin.

## 7. Limitations
* **Local Embedding Performance**: Running SentenceTransformers on CPU during mass document chunking introduces ingestion bottlenecks under heavy load.
* **API Rate Limiting**: Intermittent 429 Too Many Requests errors from OpenRouter API are mitigated via exponential backoff, but concurrent throughput remains externally constrained.
* **Context Truncation Constraints**: Retrievals are systematically truncated to fit maximum LLM context windows, which may orphan lower-ranked but relevant peripheral chunks.
