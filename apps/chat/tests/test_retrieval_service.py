"""
Tests for the Context Retrieval Service.

Validates identifier extraction, descriptive token filtering, multi-stage 
hybrid search (lexical -> token -> semantic), and strict RBAC enforcement.
"""

from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.chat.services.retrieval_service import (
    extract_descriptive_tokens,
    extract_identifiers,
    retrieve_context,
)
from apps.sources.models import (
    Source,
    SourceChunk,
    SourceDocument,
    UserSourceAccess,
)

User = get_user_model()


class RetrievalServiceTests(TestCase):
    """
    Test suite for hybrid retrieval logic and RBAC security.
    """

    def setUp(self):
        """
        Set up users, allowed/denied sources, documents, and chunks for retrieval.
        """
        self.user = User.objects.create_user(username="testuser", password="password")
        self.unauthorized_user = User.objects.create_user(
            username="baduser", password="password"
        )

        self.allowed_source = Source.objects.create(
            name="Makita Catalog", slug="makita-cat", source_type="pdf", is_active=True
        )
        self.denied_source = Source.objects.create(
            name="Bosch Catalog", slug="bosch-cat", source_type="pdf", is_active=True
        )

        UserSourceAccess.objects.create(user=self.user, source=self.allowed_source)

        self.doc_allowed = SourceDocument.objects.create(
            source=self.allowed_source, title="Makita 2024", file_path="/docs/makita.pdf"
        )
        self.doc_denied = SourceDocument.objects.create(
            source=self.denied_source, title="Bosch 2024", file_path="/docs/bosch.pdf"
        )

        self.chunk_sku = SourceChunk.objects.create(
            source=self.allowed_source, 
            document=self.doc_allowed, 
            chunk_index=1, 
            page_number=10,
            content="Heavy duty drill model D-64250 includes a fast charger.",
            citation_label="D-64250 Specs"
        )
        self.chunk_token = SourceChunk.objects.create(
            source=self.allowed_source, 
            document=self.doc_allowed, 
            chunk_index=2, 
            page_number=11,
            content="The premium rotary hammer provides excellent concrete drilling.",
            citation_label="Hammer Info"
        )
        self.chunk_semantic = SourceChunk.objects.create(
            source=self.allowed_source, 
            document=self.doc_allowed, 
            chunk_index=3, 
            page_number=12,
            content="Ergonomic grip and balanced weight distribution for long hours.",
            citation_label="Ergonomics"
        )
        
        self.chunk_denied = SourceChunk.objects.create(
            source=self.denied_source, 
            document=self.doc_denied, 
            chunk_index=1, 
            page_number=5,
            content="Bosch D-64250 compatible battery system.",
            citation_label="Bosch Battery"
        )

    def test_extract_identifiers(self):
        """
        Verify that alphanumeric codes are correctly identified.
        """
        query = "Need specs for D-64250 and HR2470 running on 18V battery"
        identifiers = extract_identifiers(query)
        self.assertIn("D-64250", identifiers)
        self.assertIn("HR2470", identifiers)
        self.assertIn("18V", identifiers)
        self.assertNotIn("specs", identifiers)

    def test_extract_descriptive_tokens(self):
        """
        Verify that common junk words are filtered from keyword search.
        """
        query = "What are the hammer features for this drill?"
        tokens = extract_descriptive_tokens(query)
        self.assertIn("hammer", tokens)
        self.assertIn("features", tokens)
        self.assertIn("drill", tokens)
        self.assertNotIn("the", tokens)
        self.assertNotIn("for", tokens)
        self.assertNotIn("this", tokens)
        self.assertNotIn("what", tokens)

    @patch('apps.chat.services.retrieval_service.get_collection')
    def test_no_access_returns_empty(self, mock_get_collection):
        """
        Ensure user without access returns zero results.
        """
        mock_collection = MagicMock()
        mock_collection.query.return_value = {"ids": [[]]}
        mock_get_collection.return_value = mock_collection

        results = retrieve_context(self.unauthorized_user, "D-64250")
        self.assertEqual(results, [])

    @patch('apps.chat.services.retrieval_service.get_collection')
    def test_lexical_identifier_priority(self, mock_get_collection):
        """
        Ensure identifiers (SKUs) take priority in retrieval.
        """
        mock_collection = MagicMock()
        mock_collection.query.return_value = {"ids": [[]]}
        mock_get_collection.return_value = mock_collection

        results = retrieve_context(self.user, "I want D-64250")
        self.assertTrue(len(results) > 0)
        self.assertEqual(results[0]["chunk_id"], self.chunk_sku.id)
        self.assertEqual(results[0]["source_name"], "Makita Catalog")

    @patch('apps.chat.services.retrieval_service.get_collection')
    def test_token_search_returns_results(self, mock_get_collection):
        """
        Verify keyword token matching fallback.
        """
        mock_collection = MagicMock()
        mock_collection.query.return_value = {"ids": [[]]}
        mock_get_collection.return_value = mock_collection

        results = retrieve_context(self.user, "premium rotary hammer")
        self.assertTrue(len(results) > 0)
        self.assertEqual(results[0]["chunk_id"], self.chunk_token.id)

    @patch('apps.chat.services.retrieval_service.get_collection')
    def test_semantic_fallback(self, mock_get_collection):
        """
        Verify ChromaDB semantic search fallback when lexical match is absent.
        """
        mock_collection = MagicMock()
        mock_collection.query.return_value = {
            "ids": [[str(self.chunk_semantic.id)]],
            "documents": [[self.chunk_semantic.content]],
            "metadatas": [[{
                "source_id": str(self.allowed_source.id),
                "page_number": self.chunk_semantic.page_number,
                "citation_label": self.chunk_semantic.citation_label
            }]]
        }
        mock_get_collection.return_value = mock_collection

        results = retrieve_context(self.user, "comfort and holding weight")
        
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["chunk_id"], self.chunk_semantic.id)
        self.assertEqual(results[0]["page_number"], 12)
        self.assertEqual(results[0]["citation_label"], "Ergonomics")
        mock_collection.query.assert_called_once()

    @patch('apps.chat.services.retrieval_service.get_collection')
    def test_duplicate_chunks_removed(self, mock_get_collection):
        """
        Ensure hybrid stages do not return the same chunk multiple times.
        """
        mock_collection = MagicMock()
        mock_collection.query.return_value = {
            "ids": [[str(self.chunk_sku.id)]],
            "documents": [[self.chunk_sku.content]],
            "metadatas": [[{
                "source_id": str(self.allowed_source.id),
                "page_number": self.chunk_sku.page_number,
                "citation_label": self.chunk_sku.citation_label
            }]]
        }
        mock_get_collection.return_value = mock_collection

        results = retrieve_context(self.user, "D-64250 and ergonomics")
        
        chunk_ids = [res["chunk_id"] for res in results]
        self.assertEqual(len(chunk_ids), len(set(chunk_ids)), "Duplicate chunks found.")
        self.assertIn(self.chunk_sku.id, chunk_ids)

    @patch('apps.chat.services.retrieval_service.get_collection')
    def test_respects_source_rbac_filters(self, mock_get_collection):
        """
        Ensure users cannot retrieve chunks from sources they don't own.
        """
        mock_collection = MagicMock()
        mock_collection.query.return_value = {"ids": [[]]}
        mock_get_collection.return_value = mock_collection

        results = retrieve_context(self.user, "D-64250")
        
        chunk_ids = [res["chunk_id"] for res in results]
        self.assertIn(self.chunk_sku.id, chunk_ids)
        self.assertNotIn(
            self.chunk_denied.id, chunk_ids, "RBAC leakage: Denied chunk retrieved."
        )

    @patch('apps.chat.services.retrieval_service.get_collection')
    def test_top_k_respected(self, mock_get_collection):
        """
        Verify that the top_k parameter limits the result set size.
        """
        mock_collection = MagicMock()
        mock_collection.query.return_value = {"ids": [[]]}
        mock_get_collection.return_value = mock_collection

        for i in range(10):
            SourceChunk.objects.create(
                source=self.allowed_source, 
                document=self.doc_allowed, 
                chunk_index=i+10, 
                page_number=20,
                content=f"Generic hammer text {i}", 
                citation_label=f"Gen {i}"
            )
            
        results = retrieve_context(self.user, "hammer text", top_k=3)
        self.assertEqual(len(results), 3)