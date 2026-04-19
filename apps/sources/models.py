from django.conf import settings
from django.db import models


class Source(models.Model):
    SOURCE_TYPE_CHOICES = [
        ("pdf", "PDF"),
        ("youtube", "YouTube"),
        ("video", "Video"),
    ]

    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True)
    source_type = models.CharField(max_length=20, choices=SOURCE_TYPE_CHOICES)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.source_type})"


class UserSourceAccess(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="source_accesses",
    )
    source = models.ForeignKey(
        Source,
        on_delete=models.CASCADE,
        related_name="user_accesses",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "source"],
                name="unique_user_source_access",
            )
        ]

    def __str__(self):
        return f"{self.user.get_username()} -> {self.source.slug}"