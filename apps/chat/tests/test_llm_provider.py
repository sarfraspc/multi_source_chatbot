"""
Tests for the LLM Provider Service.

Validates provider configuration, API key presence, and successful 
payload parsing for both Gemini and OpenRouter integrations. Ensures network 
errors and rate limits (429) are gracefully caught and raised as RuntimeErrors.
"""

from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings

from apps.chat.services.llm_provider import generate_answer


class LLMProviderTests(TestCase):
    """
    Test suite for multi-provider LLM communication logic.
    """

    @override_settings(ACTIVE_LLM_PROVIDER='invalid_provider', LLM_API_KEY='dummy-key')
    def test_unsupported_provider_raises_value_error(self):
        """
        Ensure an invalid provider in settings blocks execution.
        """
        with self.assertRaises(ValueError) as context:
            generate_answer("Hello, world!")
        
        self.assertIn("Unsupported LLM provider configured", str(context.exception))

    @override_settings(ACTIVE_LLM_PROVIDER='gemini', LLM_API_KEY='')
    def test_missing_api_key_raises_value_error(self):
        """
        Ensure missing API keys block execution early.
        """
        with self.assertRaises(ValueError) as context:
            generate_answer("Hello, world!")
            
        self.assertIn("LLM_API_KEY is missing", str(context.exception))

    @override_settings(ACTIVE_LLM_PROVIDER='gemini', LLM_API_KEY='fake-gemini-key')
    @patch('apps.chat.services.llm_provider.genai')
    def test_gemini_path_returns_parsed_text(self, mock_genai):
        """
        Mock the Gemini SDK and verify text parsing.
        """
        mock_model = MagicMock()
        mock_response = MagicMock()
        mock_response.text = "This is a mocked Gemini response."
        
        mock_model.generate_content.return_value = mock_response
        mock_genai.GenerativeModel.return_value = mock_model

        result = generate_answer("What is the speed of light?")
        
        self.assertEqual(result, "This is a mocked Gemini response.")
        mock_genai.configure.assert_called_once_with(api_key='fake-gemini-key')
        mock_model.generate_content.assert_called_once()

    @override_settings(ACTIVE_LLM_PROVIDER='openrouter', LLM_API_KEY='fake-or-key')
    @patch('apps.chat.services.llm_provider.requests.post')
    def test_openrouter_path_returns_parsed_text(self, mock_post):
        """
        Mock OpenRouter REST API and verify standard response extraction.
        """
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [
                {"message": {"content": "This is a mocked OpenRouter response."}}
            ]
        }
        mock_post.return_value = mock_response

        result = generate_answer("Tell me a joke.")
        
        self.assertEqual(result, "This is a mocked OpenRouter response.")
        mock_post.assert_called_once()

    @override_settings(ACTIVE_LLM_PROVIDER='openrouter', LLM_API_KEY='fake-or-key')
    @patch('apps.chat.services.llm_provider.requests.post')
    def test_openrouter_429_raises_runtime_error(self, mock_post):
        """
        Ensure HTTP 429 Too Many Requests triggers a controlled exception.
        """
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_post.return_value = mock_response

        with self.assertRaises(RuntimeError) as context:
            generate_answer("Trigger rate limit.")
            
        self.assertIn("overloaded or rate-limited", str(context.exception))

    @override_settings(ACTIVE_LLM_PROVIDER='openrouter', LLM_API_KEY='fake-or-key')
    @patch('apps.chat.services.llm_provider.requests.post')
    def test_openrouter_malformed_response_raises_runtime_error(self, mock_post):
        """
        Ensure missing 'choices' array raises a controlled exception.
        """
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "error": "Model failed to generate"
        }
        mock_post.return_value = mock_response

        with self.assertRaises(RuntimeError) as context:
            generate_answer("Trigger malformed JSON.")
            
        self.assertIn("OpenRouter LLM error", str(context.exception))