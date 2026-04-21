"""
Tests for the RAG Orchestration Service.

Validates the end-to-end Retrieval-Augmented Generation pipeline, including
validation, context retrieval, history management, and LLM answer generation.
"""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.chat.models import Conversation, Message
from apps.chat.services.rag_service import build_rag_prompt, process_user_query

User = get_user_model()


@patch("apps.chat.services.rag_service.validate_conversation_access")
class RAGServiceTests(TestCase):
    """
    Test suite for the core RAG orchestration pipeline.
    """

    def setUp(self):
        """
        Set up user, conversation, and mock document chunks.
        """
        self.user = User.objects.create_user(
            username="rag_user",
            password="testpassword123"
        )
        self.conversation = Conversation.objects.create(
            user=self.user,
            title="Test RAG Chat"
        )
        
        self.mock_chunks = [
            {
                "chunk_id": 1,
                "content": "The Makita HR2470 is a rotary hammer.",
                "source_name": "Makita Catalogue",
                "citation_label": "HR2470 Specs",
                "page_number": 12,
            }
        ]

    def test_empty_question_raises_value_error(self, mock_validate):
        """
        Test that an empty or whitespace-only query immediately raises a ValueError.
        """
        mock_validate.return_value = (True, [])
        with self.assertRaisesMessage(ValueError, "The user query cannot be empty."):
            process_user_query(self.user, self.conversation, "   \n  ")

    def test_access_denied_raises_value_error(self, mock_validate):
        """
        Test that failure to validate conversation access halts the RAG pipeline.
        """
        mock_validate.return_value = (False, ["forbidden_source_access"])
        
        expected_msg = "Access denied to conversation: ['forbidden_source_access']"
        with self.assertRaisesMessage(ValueError, expected_msg):
            process_user_query(self.user, self.conversation, "What is a hammer?")

    @patch("apps.chat.services.rag_service.retrieve_context")
    @patch("apps.chat.services.rag_service.generate_answer")
    def test_greeting_query_bypasses_retrieval(
        self, mock_generate, mock_retrieve, mock_validate
    ):
        """
        Test that conversational greetings bypass ChromaDB retrieval.
        """
        mock_validate.return_value = (True, [])
        mock_generate.return_value = "Hello! How can I help you today?"
        
        result = process_user_query(self.user, self.conversation, "hello")
        
        mock_retrieve.assert_not_called()
        mock_generate.assert_called_once()
        self.assertEqual(result["citations"], [])
        self.assertEqual(result["answer"], "Hello! How can I help you today?")

    @patch("apps.chat.services.rag_service.retrieve_context")
    def test_retrieval_returns_no_chunks_fallback(self, mock_retrieve, mock_validate):
        """
        Test that an empty retrieval result triggers an immediate fallback answer.
        """
        mock_validate.return_value = (True, [])
        mock_retrieve.return_value = [] 
        
        result = process_user_query(
            self.user, self.conversation, "Tell me about Makita 99999"
        )
        
        expected_answer = "I cannot answer this based on the provided documents."
        self.assertEqual(result["answer"], expected_answer)
        self.assertEqual(result["citations"], [])
        
        assistant_msg = self.conversation.messages.filter(role="assistant").last()
        self.assertEqual(assistant_msg.content, expected_answer)

    @patch("apps.chat.services.rag_service.retrieve_context")
    @patch("apps.chat.services.rag_service.generate_answer")
    def test_successful_retrieval_and_llm_generation(
        self, mock_generate, mock_retrieve, mock_validate
    ):
        """
        Test the happy path: retrieval works, LLM works, citations format correctly.
        """
        mock_validate.return_value = (True, [])
        mock_retrieve.return_value = self.mock_chunks
        mock_generate.return_value = "The HR2470 is a robust rotary hammer."
        
        result = process_user_query(self.user, self.conversation, "What is the HR2470?")
        
        mock_retrieve.assert_called_once()
        mock_generate.assert_called_once()
        
        self.assertEqual(result["answer"], "The HR2470 is a robust rotary hammer.")
        self.assertEqual(len(result["citations"]), 1)
        self.assertEqual(result["citations"][0]["citation_label"], "HR2470 Specs")

    @patch("apps.chat.services.rag_service.retrieve_context")
    @patch("apps.chat.services.rag_service.generate_answer")
    def test_llm_runtime_error_handles_gracefully(
        self, mock_generate, mock_retrieve, mock_validate
    ):
        """
        Test that if the LLM provider crashes, a safe fallback is returned to user.
        """
        mock_validate.return_value = (True, [])
        mock_retrieve.return_value = self.mock_chunks
        mock_generate.side_effect = RuntimeError("OpenRouter API 500 Error")
        
        result = process_user_query(self.user, self.conversation, "What is the HR2470?")
        
        self.assertEqual(result["citations"], [])
        self.assertIn("technical issue while generating your response", result["answer"])
        
        assistant_msgs = self.conversation.messages.filter(role="assistant").count()
        self.assertEqual(assistant_msgs, 0)

    @patch("apps.chat.services.rag_service.retrieve_context")
    @patch("apps.chat.services.rag_service.generate_answer")
    def test_user_and_assistant_messages_persisted(
        self, mock_generate, mock_retrieve, mock_validate
    ):
        """
        Test that both user and assistant messages are saved to the database.
        """
        mock_validate.return_value = (True, [])
        mock_retrieve.return_value = self.mock_chunks
        mock_generate.return_value = "This is a tested response."
        
        self.assertEqual(Message.objects.count(), 0)
        
        process_user_query(self.user, self.conversation, "Persist me!")
        
        self.assertEqual(Message.objects.count(), 2)
        user_msg = Message.objects.get(role="user")
        assistant_msg = Message.objects.get(role="assistant")
        
        self.assertEqual(user_msg.content, "Persist me!")
        self.assertEqual(assistant_msg.content, "This is a tested response.")
        self.assertEqual(assistant_msg.citations_json[0]["chunk_id"], 1)

    def test_build_rag_prompt_includes_history_and_context(self, mock_validate):
        """
        Test prompt building logic and context injection.
        """
        question = "How heavy is it?"
        history = ["User: Tell me about the DHP482", "Assistant: It is an 18V drill."]
        
        prompt = build_rag_prompt(question, self.mock_chunks, history)
        
        self.assertIn("User: Tell me about the DHP482", prompt)
        self.assertIn("--- START SOURCE: Makita Catalogue (Page 12) ---", prompt)
        self.assertIn("The Makita HR2470 is a rotary hammer.", prompt)
        self.assertIn("CURRENT USER QUESTION:\nHow heavy is it?", prompt)