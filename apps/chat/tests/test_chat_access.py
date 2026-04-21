"""
Tests for the Chat Access Service.

Validates multi-level access control, including user-to-conversation ownership
and user-to-source permission enforcement.
"""

from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.chat.services.chat_access import (
    validate_conversation_access,
    validate_requested_source_ids,
)

User = get_user_model()


class ChatAccessTests(TestCase):
    """
    Test suite for chat access and source permission validation.
    """

    def setUp(self):
        """
        Set up standard and secondary users for ownership tests.
        """
        self.user = User.objects.create_user(
            username="testuser", password="securepassword123"
        )
        self.other_user = User.objects.create_user(
            username="otheruser", password="securepassword123"
        )

    @patch("apps.chat.services.chat_access.get_user_allowed_source_ids")
    def test_validate_requested_source_ids_allows_valid_sources(self, mock_get_allowed):
        """
        Test that a request strictly within allowed source IDs passes.
        """
        mock_get_allowed.return_value = [1, 2, 3, 4]
        
        is_valid, forbidden = validate_requested_source_ids(self.user, [2, 3])
        
        self.assertTrue(is_valid)
        self.assertEqual(forbidden, [])

    @patch("apps.chat.services.chat_access.get_user_allowed_source_ids")
    def test_validate_requested_source_ids_blocks_forbidden_sources(self, mock_get_allowed):
        """
        Test that requesting IDs outside the allowed scope is caught and returned.
        """
        mock_get_allowed.return_value = [1, 2]
        
        is_valid, forbidden = validate_requested_source_ids(self.user, [1, 3, 5])
        
        self.assertFalse(is_valid)
        self.assertEqual(forbidden, [3, 5])

    def test_validate_conversation_access_rejects_anonymous_user(self):
        """
        Test that unauthenticated users are immediately rejected.
        """
        from django.contrib.auth.models import AnonymousUser
        anonymous_user = AnonymousUser()
        conversation_mock = MagicMock()

        is_valid, errors = validate_conversation_access(anonymous_user, conversation_mock)
        
        self.assertFalse(is_valid)
        self.assertEqual(errors, ["authentication_required"])

    def test_validate_conversation_access_rejects_owner_mismatch(self):
        """
        Test that a user cannot access another user's conversation.
        """
        conversation_mock = MagicMock()
        conversation_mock.user_id = self.other_user.id  # Belongs to someone else

        is_valid, errors = validate_conversation_access(self.user, conversation_mock)
        
        self.assertFalse(is_valid)
        self.assertEqual(errors, ["conversation_owner_mismatch"])

    @patch("apps.chat.services.chat_access.validate_requested_source_ids")
    def test_validate_conversation_access_rejects_revoked_source_access(
        self, mock_validate_sources
    ):
        """
        Test that if a previously accessible source in the conversation is revoked, 
        access fails.
        """
        mock_validate_sources.return_value = (False, [99])
        
        conversation_mock = MagicMock()
        conversation_mock.user_id = self.user.id
        conversation_mock.sources.values_list.return_value = [1, 99]

        is_valid, errors = validate_conversation_access(self.user, conversation_mock)
        
        self.assertFalse(is_valid)
        self.assertEqual(errors, [99])
        mock_validate_sources.assert_called_once_with(self.user, [1, 99])

    @patch("apps.chat.services.chat_access.validate_requested_source_ids")
    def test_validate_conversation_access_allows_valid_owner_and_sources(
        self, mock_validate_sources
    ):
        """
        Test that a valid owner with intact source permissions is allowed.
        """
        mock_validate_sources.return_value = (True, [])
        
        conversation_mock = MagicMock()
        conversation_mock.user_id = self.user.id
        conversation_mock.sources.values_list.return_value = [1, 2]

        is_valid, errors = validate_conversation_access(self.user, conversation_mock)
        
        self.assertTrue(is_valid)
        self.assertEqual(errors, [])
        mock_validate_sources.assert_called_once_with(self.user, [1, 2])