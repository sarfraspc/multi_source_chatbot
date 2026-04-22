"""
RAG Orchestration Service Module.

Coordinates the end-to-end Retrieval-Augmented Generation (RAG) pipeline, including
validation, conversation history management, context retrieval, prompt construction,
and LLM interaction.
"""

import logging
import string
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

# Specialized logger for auditing RAG exchanges (Configured in settings.py)
audit_logger = logging.getLogger("rag_audit")

User = get_user_model()


def is_conversational_greeting(query: str) -> bool:
    """
    Detect basic greetings or conversational pleasantries to bypass RAG retrieval.

    Args:
        query: The raw user query string.

    Returns:
        bool: True if the query is a common greeting, False otherwise.
    """
    cleaned = query.translate(str.maketrans('', '', string.punctuation)).lower().strip()
    return cleaned in {
        "hello", "hi", "hey", "thanks", "thank you", "bye", "goodbye", "ok", "okay"
    }


def build_rag_prompt(
    question: str,
    chunks: List[Dict[str, Any]],
    history: List[str],
    max_chunk_length: int = 1500
) -> str:
    """
    Construct a context-bound prompt for the LLM including multi-turn memory.

    Args:
        question: The current user query.
        chunks: List of retrieved context dictionaries.
        history: Formatted list of recent conversation strings.
        max_chunk_length: Maximum character length per context chunk to prevent overflow.

    Returns:
        str: The fully assembled prompt for the LLM.
    """
    context_texts = []
    for chunk in chunks:
        source_name = chunk.get('source_name', 'Unknown Source')
        section = chunk.get('section_title')
        citation = chunk.get('citation_label', 'Unknown')
        page = chunk.get('page_number', 'N/A')
        content = chunk.get('content', '').strip()

        if len(content) > max_chunk_length:
            content = content[:max_chunk_length] + "... [truncated]"

        header = f"{source_name}"
        if section:
            header += f" - {section}"
        header += f" ({citation})"

        context_texts.append(
            f"--- START SOURCE: {header} (Page {page}) ---\n"
            f"{content}\n"
            "--- END SOURCE ---"
        )
    context_block = "\n\n".join(context_texts) if context_texts else "No context provided."

    history_block = "\n".join(history) if history else "No previous conversation."

    prompt = f"""SYSTEM RULES:
You are a strictly factual assistant. Your task is to answer the user's CURRENT USER QUESTION relying ONLY on the RETRIEVED DOCUMENT CONTEXT.
1. If the user asks about a specific product (e.g., HR2470, D-64250) and the context contains specifications, pricing, or details for it, synthesize those details into a clear, descriptive answer.
2. If the context contains partial or fragmented information relevant to the question, form the best possible answer based ONLY on what is provided. ONLY if the context is completely irrelevant or lacking any useful facts, you must respond exactly with: 'I cannot answer this based on the provided documents.'
3. Do not hallucinate or make up information. Use no outside knowledge.
4. Use the RECENT CONVERSATION only to resolve ambiguous references (e.g., "that one", "compare those", "the cheaper one"). Do not use it as a source of facts.
5. Keep your answer clear, concise, and professional.

RECENT CONVERSATION:
{history_block}

RETRIEVED DOCUMENT CONTEXT:
{context_block}

CURRENT USER QUESTION:
{question}
"""
    return prompt


def process_user_query(
    user: User,
    conversation: Conversation,
    question: str
) -> Dict[str, Any]:
    """
    Orchestrate the complete multi-step RAG pipeline for a user query.

    Steps:
        1. Validate user access to the conversation.
        2. Fetch and format conversation memory.
        3. Save the incoming user message.
        4. Detect greetings or perform hybrid retrieval.
        5. Build prompt and generate LLM answer.
        6. Persist assistant response and return output.

    Args:
        user: The User instance making the request.
        conversation: The target Conversation model instance.
        question: The user query string.

    Returns:
        Dict[str, Any]: A dictionary containing the 'answer' and 'citations'.

    Raises:
        ValueError: If query is empty or access is denied.
    """
    source_ids = []
    if not question or not question.strip():
        raise ValueError("The user query cannot be empty.")

    clean_question = question.strip()[:1000]

    is_valid, errors = validate_conversation_access(user, conversation)
    if not is_valid:
        raise ValueError(f"Access denied to conversation: {errors}")

    recent_msgs_qs = conversation.messages.order_by('-created_at')[:4]
    recent_msgs = list(recent_msgs_qs)[::-1]
    
    formatted_history = []
    for msg in recent_msgs:
        role_label = "User" if msg.role == "user" else "Assistant"
        content = msg.content.strip()
        if len(content) > 500:
            content = content[:500] + "... [truncated]"
        formatted_history.append(f"{role_label}: {content}")

    add_user_message(user, conversation, clean_question)

    if is_conversational_greeting(clean_question):
        history_block = (
            "\n".join(formatted_history) if formatted_history 
            else "No previous conversation."
        )
        prompt = (
            "You are a helpful and polite AI assistant. The user is making "
            "conversational chat. Respond politely and briefly without using "
            "external context.\n\n"
            f"RECENT CONVERSATION:\n{history_block}\n\n"
            f"CURRENT USER QUESTION:\n{clean_question}"
        )
        citations = []

    else:
        source_ids = list(conversation.sources.values_list('id', flat=True))
        chunks = retrieve_context(
            user=user,
            query=clean_question,
            source_ids=source_ids,
            top_k=5
        )

        if not chunks:
            fallback_answer = "I cannot answer this based on the provided documents."
            add_assistant_message(user, conversation, fallback_answer, citations=[])
            return {
                "answer": fallback_answer,
                "citations": []
            }

        # Build a unique set of citations to avoid repetitive UI list
        temp_citations = []
        seen_keys = set()
        
        for chunk in chunks:
            s_name = chunk.get("source_name", "Unknown")
            section = chunk.get("section_title")
            label = chunk.get("citation_label", "Unknown")
            
            # For YouTube, prioritize video title in the display name
            display_name = s_name
            if section:
                display_name = f"{s_name} - {section}"
            
            # UNIQUE LOGIC:
            # For YouTube, deduplicate by DISPLAY NAME (Title) only.
            # For others (Makita), deduplicate by LABEL (Page-level).
            if "youtube" in s_name.lower():
                cite_key = display_name
                page_num = None
            else:
                cite_key = f"{display_name}|{label}"
                page_num = chunk.get("page_number")
            
            if cite_key not in seen_keys:
                temp_citations.append({
                    "chunk_id": chunk.get("chunk_id"),
                    "source_name": display_name,
                    "citation_label": label,
                    "page_number": page_num,
                })
                seen_keys.add(cite_key)
        
        citations = temp_citations
        prompt = build_rag_prompt(clean_question, chunks, formatted_history)

        audit_logger.info("Retrieval context length: %d chunks", len(chunks))
        for idx, c in enumerate(chunks):
            audit_logger.info("Chunk %d content: %s...", idx, c.get("content", "")[:150].replace('\n', ' '))

    try:
        answer_text = generate_answer(prompt)
        
        # Super-aggressive post-processing: If AI refuses/fails, strip citations.
        fail_markers = [
            "i cannot", 
            "i am sorry", 
            "i'm sorry",
            "not mentioned", 
            "is not discussed",
            "does not contain",
            "does not provide"
        ]
        
        answer_lower = answer_text.lower()
        if any(marker in answer_lower for marker in fail_markers):
            citations = []
            
    except RuntimeError as e:
        logger.error("LLM Generation failed during process_user_query: %s", str(e))
        error_answer = (
            "I encountered a technical issue while generating your response. "
            "Please try again later."
        )
        return {
            "answer": error_answer,
            "citations": []
        }

    add_assistant_message(user, conversation, answer_text, citations=citations)

    # Minimal Professional Logging
    audit_logger.info(
        "RAG_EXCHANGE | User: %s | Query: %s | Sources: %s | Answer: %s",
        getattr(user, "username", str(user.id)),
        clean_question,
        source_ids,
        answer_text[:200].replace('\n', ' ')
    )

    return {
        "answer": answer_text,
        "citations": citations
    }