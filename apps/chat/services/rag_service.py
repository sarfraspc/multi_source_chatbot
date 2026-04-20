import logging
from typing import Any, Dict, List

from django.contrib.auth import get_user_model

from apps.chat.models import Conversation
from apps.chat.services.chat_access import validate_conversation_access
from apps.chat.services.llm_provider import generate_answer
from apps.chat.services.message_service import (
    add_assistant_message,
    add_user_message
)
from apps.chat.services.retrieval_service import retrieve_context


logger = logging.getLogger(__name__)
User = get_user_model()


def build_rag_prompt(
    question: str,
    chunks: List[Dict[str, Any]],
    max_chunk_length: int = 1500
) -> str:
    """
    Construct a context-bound prompt for the LLM while enforcing chunk limits.

    Args:
        question: The user's query.
        chunks: The list of context dictionaries retrieved from the search.
        max_chunk_length: Character limit per chunk to prevent overflow.

    Returns:
        str: A fully formatted string prompt ready for the LLM.
    """
    context_texts = []
    
    for chunk in chunks:
        source_name = chunk.get('source_name', 'Unknown Source')
        page = chunk.get('page_number', 'N/A')
        content = chunk.get('content', '').strip()

        if len(content) > max_chunk_length:
            content = content[:max_chunk_length] + "... [truncated]"

        context_texts.append(
            f"--- START SOURCE: {source_name} (Page {page}) ---\n"
            f"{content}\n"
            "--- END SOURCE ---"
        )

    context_block = "\n\n".join(context_texts)

    prompt = (
        "You are a strictly factual assistant. Your task is to answer the user's "
        "question RELYING ONLY on the context provided below. "
        "Do not use outside knowledge.\n\n"
        "RULES:\n"
        "1. If the answer is not explicitly contained in the context, you must "
        "respond exactly with: "
        "'I cannot answer this based on the provided documents.'\n"
        "2. Do not hallucinate or make up information.\n"
        "3. Keep your answer clear, concise, and professional.\n"
        "CONTEXT:\n"
        f"{context_block}\n\n"
        "USER QUESTION:\n"
        f"{question}\n"
    )

    return prompt


def process_user_query(
    user: User,
    conversation: Conversation,
    question: str
) -> Dict[str, Any]:
    """
    Orchestrate the complete RAG pipeline for a user query.

    Args:
        user: The Django User instance making the request.
        conversation: The Conversation model instance.
        question: The raw text query from the user.

    Returns:
        Dict[str, Any]: Dictionary containing generated answer and citations.

    Raises:
        ValueError: If user input is empty or access is denied.
    """
    if not question or not question.strip():
        raise ValueError("The user query cannot be empty.")

    clean_question = question.strip()

    is_valid, errors = validate_conversation_access(user, conversation)
    
    if not is_valid:
        raise ValueError(f"Access denied to conversation: {errors}")

    add_user_message(user, conversation, clean_question)

    source_ids = list(conversation.sources.values_list('id', flat=True))

    chunks = retrieve_context(
        user=user,
        query=clean_question,
        source_ids=source_ids,
        top_k=5
    )

    citations = [
        {
            "chunk_id": chunk.get("chunk_id"),
            "source_name": chunk.get("source_name"),
            "citation_label": chunk.get("citation_label"),
            "page_number": chunk.get("page_number"),
        }
        for chunk in chunks
    ]

    if not chunks:
        fallback_answer = (
            "I am sorry, but I could not find any relevant information "
            "in the documents assigned to this conversation."
        )
        add_assistant_message(
            user,
            conversation,
            fallback_answer,
            citations=[]
        )
        return {
            "answer": fallback_answer,
            "citations": []
        }

    prompt = build_rag_prompt(clean_question, chunks)

    try:
        answer_text = generate_answer(prompt)
        
    except RuntimeError as e:
        logger.error("LLM Generation failed during process_user_query: %s", str(e))
        error_answer = (
            "I encountered a technical issue while generating your response. "
            "Please try again later."
        )
        add_assistant_message(user, conversation, error_answer, citations=[])
        return {
            "answer": error_answer,
            "citations": []
        }

    add_assistant_message(user, conversation, answer_text, citations=citations)

    return {
        "answer": answer_text,
        "citations": citations
    }