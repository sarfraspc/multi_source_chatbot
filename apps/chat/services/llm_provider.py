"""
LLM Provider Service Module.

This module acts as an abstraction layer for communicating with various Large Language
Model (LLM) providers. It currently supports Google Gemini (via SDK) and OpenRouter
(via REST API).
"""

import logging
from typing import Optional

import google.generativeai as genai
import requests
from django.conf import settings
from google.api_core.exceptions import GoogleAPIError, ResourceExhausted
from google.generativeai.types import GenerationConfig

logger = logging.getLogger(__name__)


def _generate_with_gemini(
    prompt: str,
    api_key: str,
    model_name: str,
    temperature: float,
    timeout: float,
    max_tokens: Optional[int]
) -> str:
    """
    Handles internal interaction with the Google Generative AI SDK.

    Args:
        prompt: The constructed text prompt to send to the model.
        api_key: The authenticated Google AI API key.
        model_name: The specific Gemini model identifier.
        temperature: Controls randomness (0.0=deterministic, 1.0=creative).
        timeout: Maximum seconds to wait for a response.
        max_tokens: The maximum number of tokens to generate.

    Returns:
        str: The raw, trimmed text response from Gemini.

    Raises:
        RuntimeError: If the model blocks the response or communication fails.
    """
    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(model_name=model_name)
        
        kwargs = {"temperature": temperature}
        if max_tokens is not None:
            kwargs["max_output_tokens"] = int(max_tokens)
            
        generation_config = GenerationConfig(**kwargs)

        response = model.generate_content(
            prompt,
            generation_config=generation_config,
            request_options={"timeout": timeout}
        )

        try:
            parsed_text = response.text
            if not parsed_text:
                raise RuntimeError("Gemini returned an empty text payload.")
            return parsed_text.strip()
        except ValueError as ve:
            logger.warning(
                "Gemini response blocked by safety filters or improperly formatted."
            )
            raise RuntimeError(
                "The AI model blocked the response or returned unparseable content."
            ) from ve

    except ResourceExhausted:
        logger.error("Gemini Rate Limit Exceeded (429). Model: %s", model_name)
        raise RuntimeError(
            "The AI provider is currently overloaded or rate-limited. "
            "Please wait a moment or try again."
        )
    except GoogleAPIError as api_error:
        logger.error("Google API communication failure: %s", str(api_error))
        raise RuntimeError("Failed to communicate with the Gemini provider.") from api_error


def _generate_with_openrouter(
    prompt: str,
    api_key: str,
    model_name: str,
    temperature: float,
    timeout: float,
    max_tokens: Optional[int]
) -> str:
    """
    Handles internal interaction with the OpenRouter REST API.

    Args:
        prompt: The constructed text prompt to send to the model.
        api_key: The authenticated OpenRouter API key.
        model_name: The target model identifier supported by OpenRouter.
        temperature: Controls randomness.
        timeout: Maximum seconds to wait for a response.
        max_tokens: Optional token limit for generation.

    Returns:
        str: The raw, trimmed text response from OpenRouter.

    Raises:
        RuntimeError: If response status is non-200 or parsing fails.
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:8000",
        "X-Title": "Multi-Source Chatbot"
    }
    
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
    }
    
    if max_tokens is not None:
        payload["max_tokens"] = int(max_tokens)
        
    openrouter_url = "https://openrouter.ai/api/v1/chat/completions"

    try:
        response = requests.post(
            openrouter_url, headers=headers, json=payload, timeout=timeout
        )
        
        if response.status_code == 429:
            logger.error("OpenRouter Rate Limit Exceeded (429). Model: %s", model_name)
            raise RuntimeError(
                "The AI provider is currently overloaded or rate-limited. "
                "Please wait a moment or try switching models."
            )
            
        response.raise_for_status()
        
        response_json = response.json()
        choices = response_json.get("choices", [])
        
        if not choices:
            error_info = response_json.get("error", "Unknown error")
            raise RuntimeError(f"OpenRouter LLM error: {error_info}")
            
        parsed_text = choices[0].get("message", {}).get("content")
        if not parsed_text:
            raise RuntimeError("OpenRouter returned an empty text payload.")
            
        return parsed_text.strip()
        
    except requests.exceptions.RequestException as req_error:
        detail = ""
        if hasattr(req_error, 'response') and req_error.response is not None:
            detail = f" - {req_error.response.text}"
        logger.error("OpenRouter API communication failure: %s%s", str(req_error), detail)
        raise RuntimeError(
            f"Failed to communicate with the OpenRouter provider: {str(req_error)}"
        ) from req_error


def generate_answer(prompt: str) -> str:
    """
    Generate a response using the configured LLM (Gemini or OpenRouter).

    Args:
        prompt: The fully constructed string containing context and user query.

    Returns:
        str: The raw, successfully parsed text response from the LLM.

    Raises:
        ValueError: If provider is unsupported or LLM_API_KEY is missing.
        RuntimeError: If API call fails, times out, limits exceeded, or returns blocked content.
    """
    provider = getattr(settings, 'ACTIVE_LLM_PROVIDER', '').lower()
    if provider not in ['gemini', 'openrouter']:
        raise ValueError(
            f"Unsupported LLM provider configured: '{provider}'. "
            "Currently only 'gemini' and 'openrouter' are supported."
        )

    api_key = getattr(settings, 'LLM_API_KEY', None)
    if not api_key:
        raise ValueError("LLM_API_KEY is missing from Django settings.")

    model_name = getattr(settings, 'LLM_MODEL', 'gemini-2.5-flash')
    temperature = float(getattr(settings, 'LLM_TEMPERATURE', 0.1))
    timeout = float(getattr(settings, 'LLM_TIMEOUT_SECONDS', 30.0))
    max_tokens = getattr(settings, 'LLM_MAX_OUTPUT_TOKENS', None)

    logger.info(
        "Executing LLM generation. Provider: %s, Prompt length: %d chars.",
        provider, len(prompt)
    )

    try:
        if provider == 'gemini':
            return _generate_with_gemini(
                prompt, api_key, model_name, temperature, timeout, max_tokens
            )
        else:
            return _generate_with_openrouter(
                prompt, api_key, model_name, temperature, timeout, max_tokens
            )
            
    except Exception as e:
        # Re-raise known, handled errors directly
        if isinstance(e, (ValueError, RuntimeError)):
            raise e
            
        # Catch unexpected Python errors safely
        logger.error("Unexpected error during LLM generation: %s", str(e), exc_info=True)
        raise RuntimeError("An internal system error occurred during LLM generation.") from e