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


class SourceDocument(models.Model):
    source = models.ForeignKey(
        Source,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    title = models.CharField(max_length=255)
    file_path = models.CharField(max_length=500)
    document_type = models.CharField(max_length=100)
    metadata_json = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "file_path"],
                name="unique_source_document_file_path",
            )
        ]

    def __str__(self):
        return f"{self.title} ({self.source.slug})"


class SourceChunk(models.Model):
    EMBEDDING_STATUS_CHOICES = [
        ("pending", "Pending"),
        ("embedded", "Embedded"),
        ("failed", "Failed"),
    ]

    source = models.ForeignKey(
        Source,
        on_delete=models.CASCADE,
        related_name="chunks",
    )
    document = models.ForeignKey(
        SourceDocument,
        on_delete=models.CASCADE,
        related_name="chunks",
    )
    chunk_index = models.PositiveIntegerField()
    content = models.TextField()
    page_number = models.PositiveIntegerField()
    section_title = models.CharField(max_length=255, null=True, blank=True)
    metadata_json = models.JSONField(default=dict, blank=True)
    citation_label = models.CharField(max_length=255)
    embedding_status = models.CharField(
        max_length=20,
        choices=EMBEDDING_STATUS_CHOICES,
        default="pending",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["page_number", "chunk_index"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "chunk_index"],
                name="unique_document_chunk_index",
            )
        ]

    def __str__(self):
        return f"{self.document_id}#{self.chunk_index} p.{self.page_number}"


class MakitaProduct(models.Model):
    source = models.ForeignKey(
        Source,
        on_delete=models.CASCADE,
        related_name="makita_products",
    )
    document = models.ForeignKey(
        SourceDocument,
        on_delete=models.CASCADE,
        related_name="makita_products",
    )
    part_number = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    name = models.CharField(max_length=255)
    description = models.TextField()
    category = models.CharField(max_length=255, null=True, blank=True)
    specification_text = models.TextField(null=True, blank=True)
    rating = models.CharField(max_length=100, null=True, blank=True)
    mrp = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=50, null=True, blank=True)
    page_number = models.PositiveIntegerField()
    raw_row_json = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["page_number", "name"]

    def __str__(self):
        if self.part_number:
            return f"{self.part_number} - {self.name}"
        return self.name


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
