"""
Tests for the Conversation Management Service.

Validates creation of conversations, verification of source permissions during 
initialization, and proper filtering of inactive sources.
"""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.chat.models import Conversation
from apps.chat.services.conversation_service import create_conversation_for_user
from apps.sources.models import Source

User = get_user_model()


class ConversationServiceTests(TestCase):
    """
    Test suite for conversation lifecycle and initialization logic.
    """

    def setUp(self):
        """
        Set up users and sources for test cases.
        """
        self.user = User.objects.create_user(
            username="makita_user", 
            password="testpassword123"
        )
        
        self.source_active = Source.objects.create(
            name="Makita Catalogue", 
            slug="makita-catalogue", 
            source_type="pdf", 
            is_active=True
        )
        self.source_inactive = Source.objects.create(
            name="Old Product Specs", 
            slug="old-specs", 
            source_type="pdf", 
            is_active=False
        )
        self.source_forbidden = Source.objects.create(
            name="Competitor Data", 
            slug="competitor", 
            source_type="video", 
            is_active=True
        )

    @patch("apps.chat.services.conversation_service.validate_requested_source_ids")
    def test_create_conversation_success(self, mock_validate):
        """
        Test that a conversation is successfully created with allowed sources.
        """
        mock_validate.return_value = (True, [])
        
        conversation = create_conversation_for_user(
            user=self.user,
            title="Makita Drill Inquiry",
            source_ids=[self.source_active.id]
        )
        
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(conversation.user, self.user)
        self.assertEqual(conversation.title, "Makita Drill Inquiry")
        self.assertIn(self.source_active, conversation.sources.all())

    @patch("apps.chat.services.conversation_service.validate_requested_source_ids")
    def test_forbidden_source_raises_value_error(self, mock_validate):
        """
        Test that attempting to access a forbidden source halts creation.
        """
        mock_validate.return_value = (False, [self.source_forbidden.id])
        
        expected_error_msg = (
            f"User is not allowed to access source IDs: [{self.source_forbidden.id}]"
        )
        
        with self.assertRaisesMessage(ValueError, expected_error_msg):
            create_conversation_for_user(
                user=self.user,
                title="Hacking Attempt",
                source_ids=[self.source_forbidden.id]
            )
        
        self.assertEqual(Conversation.objects.count(), 0)

    @patch("apps.chat.services.conversation_service.validate_requested_source_ids")
    def test_empty_source_ids_works(self, mock_validate):
        """
        Test that passing None or an empty list successfully creates a global conversation.
        """
        mock_validate.return_value = (True, [])
        
        conversation = create_conversation_for_user(
            user=self.user,
            title="General Chat",
            source_ids=[]
        )
        
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(conversation.sources.count(), 0)

    @patch("apps.chat.services.conversation_service.validate_requested_source_ids")
    def test_only_active_sources_attached(self, mock_validate):
        """
        Test that even if a source is requested and valid, inactive ones are filtered out.
        """
        mock_validate.return_value = (True, [])
        
        conversation = create_conversation_for_user(
            user=self.user,
            title="Active Check Chat",
            source_ids=[self.source_active.id, self.source_inactive.id]
        )
        
        attached_sources = list(conversation.sources.all())
        
        self.assertEqual(len(attached_sources), 1)
        self.assertEqual(attached_sources[0], self.source_active)

    @patch("apps.chat.services.conversation_service.validate_requested_source_ids")
    def test_title_saved_correctly(self, mock_validate):
        """
        Test that the conversation title is respected.
        """
        mock_validate.return_value = (True, [])
        
        expected_title = "Pricing comparison for DHP482"
        conversation = create_conversation_for_user(
            user=self.user,
            title=expected_title,
            source_ids=None
        )
        
        self.assertEqual(conversation.title, expected_title)