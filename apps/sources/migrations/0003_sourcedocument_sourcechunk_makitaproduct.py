from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("sources", "0002_alter_usersourceaccess_unique_together_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="SourceDocument",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=255)),
                ("file_path", models.CharField(max_length=500)),
                ("document_type", models.CharField(max_length=100)),
                ("metadata_json", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "source",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="documents",
                        to="sources.source",
                    ),
                ),
            ],
            options={
                "ordering": ["title", "-created_at"],
            },
        ),
        migrations.CreateModel(
            name="MakitaProduct",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("part_number", models.CharField(blank=True, db_index=True, max_length=100, null=True)),
                ("name", models.CharField(max_length=255)),
                ("description", models.TextField()),
                ("category", models.CharField(blank=True, max_length=255, null=True)),
                ("specification_text", models.TextField(blank=True, null=True)),
                ("rating", models.CharField(blank=True, max_length=100, null=True)),
                ("mrp", models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                ("unit", models.CharField(blank=True, max_length=50, null=True)),
                ("page_number", models.PositiveIntegerField()),
                ("raw_row_json", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "document",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="makita_products",
                        to="sources.sourcedocument",
                    ),
                ),
                (
                    "source",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="makita_products",
                        to="sources.source",
                    ),
                ),
            ],
            options={
                "ordering": ["page_number", "name"],
            },
        ),
        migrations.CreateModel(
            name="SourceChunk",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("chunk_index", models.PositiveIntegerField()),
                ("content", models.TextField()),
                ("page_number", models.PositiveIntegerField()),
                ("section_title", models.CharField(blank=True, max_length=255, null=True)),
                ("metadata_json", models.JSONField(blank=True, default=dict)),
                ("citation_label", models.CharField(max_length=255)),
                (
                    "embedding_status",
                    models.CharField(
                        choices=[("pending", "Pending"), ("embedded", "Embedded"), ("failed", "Failed")],
                        default="pending",
                        max_length=20,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "document",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="chunks",
                        to="sources.sourcedocument",
                    ),
                ),
                (
                    "source",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="chunks",
                        to="sources.source",
                    ),
                ),
            ],
            options={
                "ordering": ["page_number", "chunk_index"],
            },
        ),
        migrations.AddConstraint(
            model_name="sourcedocument",
            constraint=models.UniqueConstraint(fields=("source", "file_path"), name="unique_source_document_file_path"),
        ),
        migrations.AddConstraint(
            model_name="sourcechunk",
            constraint=models.UniqueConstraint(fields=("document", "chunk_index"), name="unique_document_chunk_index"),
        ),
    ]
