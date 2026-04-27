"""
Service module for managing the ChromaDB vector store collection.

Handles initialization, persistence, and retrieval of the document collection
and its associated embedding functions.
"""

import logging
import os

from django.conf import settings

import chromadb
from chromadb.utils import embedding_functions

logger = logging.getLogger(__name__)

# Singleton cache for the vector store collection
_COLLECTION = None


def get_collection(reset: bool = False):
    """
    Initialize and return the ChromaDB collection using a singleton cache.

    Note: The first execution will trigger an embedding model download
    (sentence-transformers/all-MiniLM-L6-v2), causing a one-time warmup delay.

    Args:
        reset: If True, destroys the existing collection to force a clean rebuild.

    Returns:
        chromadb.api.models.Collection.Collection: The initialized collection instance.

    Raises:
        Exception: If the vector store or embedding model fails to initialize.
    """
    global _COLLECTION

    if _COLLECTION is not None and not reset:
        return _COLLECTION

    vectorstore_dir = os.path.join(settings.BASE_DIR, "data", "vectorstore")
    os.makedirs(vectorstore_dir, exist_ok=True)

    try:
        client = chromadb.Client(
    settings=chromadb.config.Settings(
        persist_directory=vectorstore_dir
    )
)
        embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )

        collection_name = "document_chunks"

        if reset:
            try:
                client.delete_collection(name=collection_name)
                logger.info("Deleted existing collection: %s", collection_name)
            except (ValueError):
                logger.info("Collection did not exist. Fresh build starting.")

        _COLLECTION = client.get_or_create_collection(
            name=collection_name,
            embedding_function=embedding_fn,
            metadata={"hnsw:space": "cosine"}
        )
        return _COLLECTION

    except Exception as e:
        logger.critical(
            f"Failed to initialize ChromaDB or Embedding Model: {e}",
            exc_info=True
        )
        raise