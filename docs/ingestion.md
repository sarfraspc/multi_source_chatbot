# Data Ingestion & Processing Pipeline

This document details the exact implementation of the multi-source RAG ingestion pipeline, handling Makita product catalogues (PDFs) and YouTube video transcripts.

## 1. Makita PDF Ingestion

The Makita catalogue ingestion workflow uses a multi-layered extraction technique to normalize unstructured product data into structured tabular rows.

- **Parsing Strategy (`parser.py`)**: 
  - Iterates page by page using `pypdf` (with `layout` mode extraction fallback).
  - Uses `pdfplumber` primarily for formal, layout-driven table extraction.
  - Falls back to heuristic text parsing (`_extract_tables_from_text`) if `pdfplumber` captures insufficient formal rows. It looks for header-driven rows, regex pattern-based rows, and positional product rows using `PART_NUMBER_PATTERN` and `MRP_PATTERN`.
- **Product Normalization**:
  - Matches precise product components (Part Number, Description, Rating, MRP).
  - Systematically parses inline strings to handle edge cases where multiple products clump into a single text block.

## 2. YouTube Ingestion

The YouTube ingestion pipeline securely converts video and playlist content into timestamp-aware text documents.

- **Multi-Video Support**: 
  - Leverages `get_playlist_videos` utilizing `yt-dlp` (with `extract_flat=True`) to efficiently fetch metadata arrays for all child videos within standard and shortened YouTube playlist URLs.
- **Transcript Extraction (`parser.py`)**:
  - Discovers primary subtitle tracks via `yt-dlp` metadata extraction, downloading `json3` configurations directly to map timing properties (`start`, `duration`).
  - Implements a solid fallback to the core `youtube-transcript-api` to process active `en` and `en-US` tracks.
  - Binds raw outputs locally to caching destinations (`data/processed/youtube/`) prior to DB storage.

## 3. Chunking Configurations

- **Makita Data (`chunker.py`)**: 
  - Standard text is batched dynamically maintaining natural paragraph grouping (`\n`), confined to `max_chars = 1200`.
  - Extracted formal table rows are deliberately reformatted into contextual key-value string matrices (e.g., `Product: NAME\nPart No: NUMBER\nMRP: PRICE\n`) to preserve deep object isolation during semantic lookup.
- **YouTube Transcripts (`chunker.py`)**:
  - Text tracks are batched into overlapping sentence segments.
  - Every batched snippet locks its temporal anchor value to properly compile accurate routing endpoints (`t=start_seconds`).

## 4. Storage Architecture

Data objects are managed securely in MySQL via definitive application-level routing tables:

- **SourceDocument Model**: Captures origin boundaries. For videos, `file_path` applies a definitive format constraint (`youtube:VIDEO_ID`) limiting duplicated ingestion states.
- **SourceChunk Model**: 
  - Persists discrete processed segments via the `content` field.
  - Encompasses structured alignment vectors like `chunk_index`, `page_number`, `section_title`, and `metadata_json`.
  - Auto-compiles specific granular tags to the `citation_label` (e.g., `Makita Catalogue - p.12` or `YouTube - VIDEO_ID - t=45`) ensuring absolute trace-ability in downstream answers.
- **Access Scope Constraints**: Both domain structures reference the core `Source` foreign key, empowering upstream database isolation limits tied inherently to runtime layer RBAC limits (`UserSourceAccess`).

## 5. Embeddings Build

Chunks are embedded using SentenceTransformers and stored in ChromaDB for retrieval.

- **Script Executable**: `python manage.py build_embeddings`
- **Architectural Flow**: 
  - Maps `chunk_size=500` iterator models natively restricting RAM memory allocations across heavy volume data passes.
  - Automatically filters failed or empty text properties.
  - Assigns unique `chunk.id` reference arrays synchronously bounded to source-level constraints `metadata={"source_id": chunk.source_id}`.
  - Immediately pushes batches into the ChromaDB collection driver where local SentenceTransformers generate and index absolute vectors for future RAG queries.

## 6. Pipeline Commands

Ingestion pipelines decouple via specific isolated Django management API scripts:
- **`ingest_makita`**: 
  - Usage: `python manage.py ingest_makita --source-id <id> --file <pdf_path>`
  - Action: Invokes full pypdf logic processing single PDF paths into product models and page chunks.
- **`ingest_youtube`**: 
  - Usage: `python manage.py ingest_youtube --source-id <id> --playlist-url <url>`
  - Action: Iterates through playlist videos sequentially, metadata checks, and subsequent batch chunk distributions.
