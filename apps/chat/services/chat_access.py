from apps.sources.services.permissions import get_user_allowed_source_ids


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
        return False, ["conversation_owner_mismatch"]

    # Re-check source access so later permission changes do not leak data.
    conversation_source_ids = list(
        conversation.sources.values_list("id", flat=True)
    )

    return validate_requested_source_ids(user, conversation_source_ids)
