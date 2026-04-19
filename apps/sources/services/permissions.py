from apps.sources.models import Source, UserSourceAccess


def get_user_allowed_source_ids(user):
    """Return active source IDs the authenticated user may access."""
    if not getattr(user, "is_authenticated", False):
        return []

    return list(
        UserSourceAccess.objects.filter(
            user=user,
            source__is_active=True,
        ).values_list("source_id", flat=True)
    )


def get_user_allowed_sources(user):
    """Return active Source records explicitly granted to the user."""
    if not getattr(user, "is_authenticated", False):
        return Source.objects.none()

    return Source.objects.filter(
        user_accesses__user=user,
        is_active=True,
    ).distinct()
