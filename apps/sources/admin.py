from django.contrib import admin

from .models import Source, UserSourceAccess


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