"""
Tests for the Message Service.

Validates the persistence of user and assistant messages, ensuring proper 
role assignment, citation handling, and strictly enforced access control.
"""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.chat.models import Conversation, Message
from apps.chat.services.message_service import add_assistant_message, add_user_message

User = get_user_model()


class MessageServiceTests(TestCase):
    """
    Test suite for message creation and persistence requirements.
    """

    def setUp(self):
        """
        Set up database records necessary to satisfy foreign key constraints.
        """
        self.user = User.objects.create_user(
            username="testuser", password="securepassword123"
        )
        self.conversation = Conversation.objects.create(
            user=self.user, 
            title="Test Conversation"
        )

    @patch("apps.chat.services.message_service.validate_conversation_access")
    def test_add_user_message_success(self, mock_validate):
        """
        Test that a user message is properly created when access is valid.
        """
        mock_validate.return_value = (True, [])
        content = "Can you summarize the 2024 Q1 report?"

        message = add_user_message(self.user, self.conversation, content)

        self.assertEqual(Message.objects.count(), 1)
        self.assertEqual(message.role, "user")
        self.assertEqual(message.content, content)
        self.assertEqual(message.conversation, self.conversation)
        mock_validate.assert_called_once_with(self.user, self.conversation)

    @patch("apps.chat.services.message_service.validate_conversation_access")
    def test_add_user_message_denied_raises_value_error(self, mock_validate):
        """
        Test that ValueError is raised and no message is saved if access is denied.
        """
        mock_validate.return_value = (False, ["conversation_owner_mismatch"])

        with self.assertRaises(ValueError) as context:
            add_user_message(self.user, self.conversation, "Attempted breach")

        self.assertIn("Access denied", str(context.exception))
        self.assertIn("conversation_owner_mismatch", str(context.exception))
        self.assertEqual(Message.objects.count(), 0)

    @patch("apps.chat.services.message_service.validate_conversation_access")
    def test_add_assistant_message_success_with_citations(self, mock_validate):
        """
        Test that an assistant message is created with correct role and citations.
        """
        mock_validate.return_value = (True, [])
        content = "Based on the provided sources, the revenue increased by 15%."
        citations = [
            {"chunk_id": 42, "page_number": 5, "citation_label": "Q1 Report"},
            {"chunk_id": 43, "page_number": 1, "citation_label": "Intro"}
        ]

        message = add_assistant_message(
            self.user, 
            self.conversation, 
            content, 
            citations=citations
        )

        self.assertEqual(Message.objects.count(), 1)
        self.assertEqual(message.role, "assistant")
        self.assertEqual(message.content, content)
        self.assertEqual(message.citations_json, citations)
        mock_validate.assert_called_once_with(self.user, self.conversation)

    @patch("apps.chat.services.message_service.validate_conversation_access")
    def test_add_assistant_message_success_without_citations(self, mock_validate):
        """
        Test that an assistant message saves an empty list if citations are None.
        """
        mock_validate.return_value = (True, [])
        
        message = add_assistant_message(self.user, self.conversation, "No sources found.")

        self.assertEqual(message.role, "assistant")
        self.assertEqual(message.citations_json, [])

    @patch("apps.chat.services.message_service.validate_conversation_access")
    def test_add_assistant_message_denied_raises_value_error(self, mock_validate):
        """
        Test that ValueError is raised for assistant messages if source 
        access is revoked mid-generation.
        """
        mock_validate.return_value = (False, ["revoked_source_access"])

        with self.assertRaises(ValueError) as context:
            add_assistant_message(
                self.user, self.conversation, "Here is the sensitive data."
            )

        self.assertIn("Access denied: ['revoked_source_access']", str(context.exception))
        self.assertEqual(Message.objects.count(), 0)