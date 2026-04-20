import logging

import google.generativeai as genai
from google.api_core.exceptions import GoogleAPIError
from google.generativeai.types import GenerationConfig

from django.conf import settings


logger = logging.getLogger(__name__)


def generate_answer(prompt: str) -> str:
    """
    Generate a response using the configured Google Gemini LLM.

    Args:
        prompt: The fully constructed string containing context and user query.

    Returns:
        str: The raw, successfully parsed text response from the LLM.

    Raises:
        ValueError: If provider is unsupported or API key is missing.
        RuntimeError: If API call fails, times out, or returns blocked content.
    """
    provider = getattr(settings, 'ACTIVE_LLM_PROVIDER', '').lower()
    
    if provider != 'gemini':
        raise ValueError(
            f"Unsupported LLM provider configured: '{provider}'. "
            "Currently only 'gemini' is supported."
        )

    api_key = getattr(settings, 'GEMINI_API_KEY', None)
    
    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing from Django settings.")

    model_name = getattr(settings, 'GEMINI_MODEL', 'gemini-1.5-flash')
    temperature = float(getattr(settings, 'LLM_TEMPERATURE', 0.1))
    timeout = float(getattr(settings, 'LLM_TIMEOUT_SECONDS', 30.0))
    max_tokens = getattr(settings, 'LLM_MAX_OUTPUT_TOKENS', None)

    logger.info(
        "Executing LLM generation. Prompt length: %d characters.",
        len(prompt)
    )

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
                raise RuntimeError("LLM returned an empty text payload.")
            
            return parsed_text.strip()

        except ValueError as ve:
            logger.warning(
                "LLM response blocked by safety filters or improperly formatted."
            )
            raise RuntimeError(
                "The AI model blocked the response or returned unparseable content."
            ) from ve

    except GoogleAPIError as api_error:
        logger.error("Google API communication failure: %s", str(api_error))
        raise RuntimeError(
            "Failed to communicate with the LLM provider."
        ) from api_error

    except Exception as e:
        if isinstance(e, (ValueError, RuntimeError)):
            raise e

        logger.error(
            "Unexpected error during LLM generation: %s",
            str(e),
            exc_info=True
        )
        raise RuntimeError(
            "An internal system error occurred during LLM generation."
        ) from e