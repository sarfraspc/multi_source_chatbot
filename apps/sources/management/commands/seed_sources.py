"""
Management command to initialize mandatory data sources.
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from apps.sources.models import Source

User = get_user_model()

class Command(BaseCommand):
    """
    Seeds the database with required source configurations and User RBAC rules.
    """

    help = "Seeds initial data sources (Makita, YouTube, Video Search)"

    def handle(self, *args, **options):
        """
        Create default sources using a stable slug identifier.
        """
        sources = [
            {
                "name": "Makita Catalogue",
                "slug": "makita-catalogue",
                "source_type": "pdf",
            },
            {
                "name": "YouTube Logistic Regression",
                "slug": "youtube-logistic-regression",
                "source_type": "youtube",
            },
        ]

        for source_data in sources:
            # Using slug as the stable identifier instead of ID
            # to avoid tight coupling with database auto-increment state.
            obj, created = Source.objects.get_or_create(
                slug=source_data["slug"], defaults=source_data
            )

            if created:
                self.stdout.write(
                    self.style.SUCCESS(f"Created source: {obj.slug}")
                )
            else:
                self.stdout.write(
                    self.style.WARNING(f"Source already exists: {obj.slug}")
                )
