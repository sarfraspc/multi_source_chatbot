from apps.chat.models import Conversation
from apps.sources.models import Source
from apps.chat.services.chat_access import validate_requested_source_ids


def create_conversation_for_user(user, title="", source_ids=None):
    """
    Create a conversation only within the user's allowed source scope.
    """
    source_ids = source_ids or []

    is_valid, forbidden_source_ids = validate_requested_source_ids(user, source_ids)
    if not is_valid:
        raise ValueError(
            f"User is not allowed to access source IDs: {forbidden_source_ids}"
        )

    conversation = Conversation.objects.create(
        user=user,
        title=title,
    )

    if source_ids:
        # Only attach active sources that passed access validation.
        sources = Source.objects.filter(id__in=source_ids, is_active=True)
        conversation.sources.set(sources)

    return conversation
