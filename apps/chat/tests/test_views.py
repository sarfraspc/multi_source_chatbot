"""
Tests for Chat Application Views.

Validates endpoint security (login requirements), ownership enforcement, 
JSON payload handling, and successful template rendering.
"""

import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.chat.models import Conversation, Message

User = get_user_model()


class ChatViewsTestCase(TestCase):
    """
    Test suite for chat API endpoints and UI views.
    """

    def setUp(self):
        """
        Initialize test client and users.
        """
        self.client = Client()
        self.user = User.objects.create_user(
            username="testuser",
            password="testpassword123"
        )
        self.other_user = User.objects.create_user(
            username="otheruser",
            password="testpassword123"
        )
        self.conversation = Conversation.objects.create(
            user=self.user,
            title="Test Conversation"
        )

    def test_login_required_redirects_anonymous_users(self):
        """
        Ensure unauthenticated users are redirected to the login page.
        """
        self.client.logout()
        endpoints = [
            reverse("chat:conversations"),
            reverse("chat:create"),
            reverse("chat:ask"),
            reverse("chat:messages", args=[self.conversation.id]),
            reverse("chat:ui"),
        ]
        
        for url in endpoints:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn("login", response.url.lower())

    def test_ownership_denial_returns_404(self):
        """
        Test that a user cannot access or query another user's conversation.
        """
        self.client.login(username="otheruser", password="testpassword123")
        
        # Try to ask a question in User A's conversation
        url = reverse("chat:ask")
        payload = {
            "conversation_id": self.conversation.id,
            "question": "Checking access"
        }
        response = self.client.post(
            url, data=json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 404)
        
        # Try to view message history of User A's conversation
        history_url = reverse("chat:messages", args=[self.conversation.id])
        response = self.client.get(history_url)
        self.assertEqual(response.status_code, 404)

    def test_create_conversation_success(self):
        """
        Test creating a conversation with valid JSON payload.
        """
        self.client.login(username="testuser", password="testpassword123")
        url = reverse("chat:create")
        payload = {"title": "New Tool Query", "source_ids": []}
        
        response = self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json"
        )
        
        self.assertEqual(response.status_code, 201)
        response_data = response.json()
        self.assertEqual(response_data["title"], "New Tool Query")
        self.assertTrue("id" in response_data)

    def test_create_conversation_invalid_json(self):
        """
        Test that invalid JSON returns a 400 Bad Request.
        """
        self.client.login(username="testuser", password="testpassword123")
        url = reverse("chat:create")
        
        response = self.client.post(
            url,
            data="this is not valid json",
            content_type="application/json"
        )
        
        self.assertEqual(response.status_code, 400)
        self.assertIn("Invalid JSON payload", response.json().get("error", ""))

    @patch("apps.chat.views.create_conversation_for_user")
    def test_create_conversation_forbidden_source(self, mock_create):
        """
        Test that attempting to use a forbidden source ID returns a 403.
        """
        self.client.login(username="testuser", password="testpassword123")
        url = reverse("chat:create")
        payload = {"title": "Forbidden Query", "source_ids": [999]}
        
        mock_create.side_effect = ValueError(
            "User is not allowed to access source IDs: [999]"
        )
        
        response = self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json"
        )
        
        self.assertEqual(response.status_code, 403)
        self.assertIn("not allowed to access", response.json().get("error", ""))

    @patch("apps.chat.views.process_user_query")
    def test_chat_ask_success(self, mock_process_query):
        """
        Test successful question submission and mock pipeline execution.
        """
        self.client.login(username="testuser", password="testpassword123")
        url = reverse("chat:ask")
        payload = {
            "conversation_id": self.conversation.id,
            "question": "What is the price of HR2470?"
        }
        
        mock_process_query.return_value = {
            "answer": "The price is 5,000.",
            "citations": [
                {
                    "chunk_id": 101,
                    "source_name": "Price List",
                    "citation_label": "HR2470 Price",
                    "page_number": 5
                }
            ]
        }
        
        response = self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json"
        )
        
        self.assertEqual(response.status_code, 200)
        response_data = response.json()
        self.assertEqual(response_data["answer"], "The price is 5,000.")
        self.assertEqual(len(response_data["citations"]), 1)
        mock_process_query.assert_called_once()

    def test_chat_ask_missing_fields(self):
        """
        Test missing conversation_id or question fields return 400.
        """
        self.client.login(username="testuser", password="testpassword123")
        url = reverse("chat:ask")
        
        # Test missing question
        payload = {"conversation_id": self.conversation.id}
        response = self.client.post(
            url, data=json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Missing required fields", response.json()["error"])

        # Test missing conversation_id
        payload = {"question": "Missing conversation ID"}
        response = self.client.post(
            url, data=json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Missing required fields", response.json()["error"])

    def test_conversation_history_returns_messages(self):
        """
        Test that the history endpoint fetches all messages correctly.
        """
        self.client.login(username="testuser", password="testpassword123")
        Message.objects.create(
            conversation=self.conversation,
            role="user",
            content="Hello"
        )
        Message.objects.create(
            conversation=self.conversation,
            role="assistant",
            content="Hi there!",
            citations_json=[{
                "source_name": "Test Source",
                "page_number": 1,
                "citation_label": "Reference 1"
            }]
        )
        
        url = reverse("chat:messages", args=[self.conversation.id])
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, 200)
        messages = response.json().get("messages", [])
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["role"], "user")
        self.assertEqual(messages[1]["role"], "assistant")
        self.assertEqual(messages[1]["citations"][0]["source_name"], "Test Source")

    def test_chat_ui_loads(self):
        """
        Test that the frontend HTML template loads for authenticated users.
        """
        self.client.login(username="testuser", password="testpassword123")
        url = reverse("chat:ui")
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "chat/ui.html")