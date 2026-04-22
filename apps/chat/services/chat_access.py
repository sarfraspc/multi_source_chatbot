import logging
from apps.sources.services.permissions import get_user_allowed_source_ids

# Specialized security logger (Configured in settings.py)
security_logger = logging.getLogger("security_audit")


def validate_requested_source_ids(user, requested_source_ids):
    """
    Validate that requested sources stay within user scope.
    Safely normalizes IDs to integers to handle standard form and JSON types.
    """
    allowed_source_ids = {
        int(x) for x in get_user_allowed_source_ids(user)
    }

    normalized_requested = set()
    for item in requested_source_ids or []:
        try:
            normalized_requested.add(int(item))
        except (TypeError, ValueError):
            continue

    forbidden_source_ids = normalized_requested - allowed_source_ids
    is_valid = len(forbidden_source_ids) == 0

    return is_valid, sorted(forbidden_source_ids)


def validate_conversation_access(user, conversation):
    """Ensure the user owns the conversation and still has all source access."""
    if not getattr(user, "is_authenticated", False):
        return False, ["authentication_required"]

    if conversation.user_id != user.id:
        errors = ["conversation_owner_mismatch"]
        security_logger.warning(
            "ACCESS_DENIED | User: %s | Conv: %s | Reason: %s",
            getattr(user, "username", str(user.id)),
            conversation.id,
            errors
        )
        return False, errors

    conversation_source_ids = list(
        conversation.sources.values_list("id", flat=True)
    )

    is_valid, forbidden = validate_requested_source_ids(user, conversation_source_ids)
    
    if not is_valid:
        security_logger.warning(
            "ACCESS_DENIED | User: %s | Conv: %s | Attempted Sources: %s | Forbidden: %s",
            getattr(user, "username", str(user.id)),
            conversation.id,
            conversation_source_ids,
            forbidden
        )
    
    return is_valid, forbidden
