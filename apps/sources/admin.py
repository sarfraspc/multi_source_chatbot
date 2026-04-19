from django.contrib import admin

from .models import MakitaProduct, Source, SourceChunk, SourceDocument, UserSourceAccess


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "slug", "source_type", "is_active")
    search_fields = ("name", "slug")
    list_filter = ("source_type", "is_active")


@admin.register(UserSourceAccess)
class UserSourceAccessAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "source", "created_at")
    search_fields = ("user__username", "source__name", "source__slug")
    list_filter = ("source__source_type", "source__is_active")


@admin.register(SourceDocument)
class SourceDocumentAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "source", "document_type", "created_at")
    search_fields = ("title", "file_path", "source__name", "source__slug")
    list_filter = ("document_type", "source")


@admin.register(SourceChunk)
class SourceChunkAdmin(admin.ModelAdmin):
    list_display = ("id", "document", "page_number", "chunk_index", "embedding_status")
    search_fields = ("citation_label", "content", "document__title")
    list_filter = ("embedding_status", "source")


@admin.register(MakitaProduct)
class MakitaProductAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "part_number", "category", "mrp", "page_number")
    search_fields = ("name", "part_number", "description", "document__title")
    list_filter = ("category", "source")
