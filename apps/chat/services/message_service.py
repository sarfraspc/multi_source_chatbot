from apps.chat.models import Message
from apps.chat.services.chat_access import validate_conversation_access


def add_user_message(user, conversation, content):
    """Persist a user message after conversation access is validated."""
    is_valid, errors = validate_conversation_access(user, conversation)
    if not is_valid:
        raise ValueError(f"Access denied: {errors}")

    return Message.objects.create(
        conversation=conversation,
        role="user",
        content=content,
    )


def add_assistant_message(user, conversation, content, citations=None):
    """Persist an assistant message within the same validated conversation scope."""
    is_valid, errors = validate_conversation_access(user, conversation)
    if not is_valid:
        raise ValueError(f"Access denied: {errors}")

    return Message.objects.create(
        conversation=conversation,
        role="assistant",
        content=content,
        citations_json=citations or [],
    )
