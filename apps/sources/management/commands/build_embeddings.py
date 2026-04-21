"""
Management command to generate semantic embeddings for document chunks.

Iterates through all SourceChunk records and upserts their content as vectors
into the ChromaDB collection for semantic retrieval.
"""

import logging

from django.core.management.base import BaseCommand

from apps.chat.services.vector_store import get_collection
from apps.sources.models import SourceChunk

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    """
    Django management command to synchronize SourceChunks with the vector store.
    """

    help = (
        "Builds semantic vectors for all existing SourceChunks and "
        "stores them in ChromaDB"
    )

    def add_arguments(self, parser):
        """
        Configure command line arguments.

        Args:
            parser: The argument parser instance.
        """
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Wipes the existing ChromaDB collection before rebuilding.",
        )

    def handle(self, *args, **options):
        """
        Execute the embedding generation process.

        Handles batching, empty content skipping, and vector store initialization.

        Args:
            *args: Arbitrary positional arguments.
            **options: Dictionary of command line options.
        """
        reset = options["reset"]

        if reset:
            self.stdout.write(
                self.style.WARNING(
                    "Reset flag detected. Purging existing vector store..."
                )
            )

        self.stdout.write(self.style.NOTICE("Initializing vector collection..."))
        collection = get_collection(reset=reset)

        batch_size = 500
        chunk_queryset = (
            SourceChunk.objects.select_related("source")
            .iterator(chunk_size=batch_size)
        )

        batch_ids = []
        batch_texts = []
        batch_metadatas = []

        processed = 0
        skipped = 0

        try:
            for chunk in chunk_queryset:
                content = chunk.content.strip() if chunk.content else ""

                if not content:
                    skipped += 1
                    continue

                batch_ids.append(str(chunk.id))
                batch_texts.append(content)
                batch_metadatas.append({
                    "source_id": str(chunk.source_id),
                })

                if len(batch_ids) >= batch_size:
                    self._upsert_batch(
                        collection, batch_ids, batch_texts, batch_metadatas
                    )
                    processed += len(batch_ids)
                    self.stdout.write(
                        self.style.NOTICE(f"Processed {processed} chunks...")
                    )

                    batch_ids, batch_texts, batch_metadatas = [], [], []

            if batch_ids:
                self._upsert_batch(
                    collection, batch_ids, batch_texts, batch_metadatas
                )
                processed += len(batch_ids)

            self.stdout.write(self.style.SUCCESS(
                f"Completed. Generated vectors for {processed} chunks. "
                f"Skipped {skipped} empty chunks."
            ))

        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"Failed during embedding build: {e}")
            )
            logger.error("Embedding generation failed", exc_info=True)

    def _upsert_batch(self, collection, ids, texts, metadatas):
        """
        Safely upsert a batch of documents into ChromaDB.

        Args:
            collection: The ChromaDB collection instance.
            ids: List of unique document identifiers.
            texts: List of document content strings.
            metadatas: List of metadata dictionaries.
        """
        try:
            collection.upsert(
                ids=ids,
                documents=texts,
                metadatas=metadatas
            )
        except Exception as e:
            logger.error("ChromaDB upsert batch failed", exc_info=True)
            self.stdout.write(self.style.ERROR(f"Batch upsert error: {e}"))