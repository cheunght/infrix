from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import assets.models


class Migration(migrations.Migration):
    dependencies = [
        ("assets", "0009_personalaccesstoken_two_factor_enrollment_at"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Supplier",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("revision", models.PositiveBigIntegerField(default=1, editable=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=160, unique=True)),
                ("code", models.CharField(blank=True, default="", max_length=40)),
                (
                    "supplier_type",
                    models.CharField(
                        choices=[("vendor", "供货商"), ("maintenance", "维保服务商"), ("both", "供货与维保")],
                        default="both",
                        max_length=20,
                    ),
                ),
                ("contact_name", models.CharField(blank=True, default="", max_length=80)),
                ("contact_phone", models.CharField(blank=True, default="", max_length=60)),
                ("contact_email", models.EmailField(blank=True, default="", max_length=254)),
                ("address", models.CharField(blank=True, default="", max_length=255)),
                ("website", models.URLField(blank=True, default="", max_length=255)),
                ("is_active", models.BooleanField(default=True)),
                ("notes", models.TextField(blank=True, default="")),
            ],
            options={
                "ordering": ["name", "id"],
            },
        ),
        migrations.CreateModel(
            name="ServiceContract",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("revision", models.PositiveBigIntegerField(default=1, editable=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("contract_no", models.CharField(max_length=100, unique=True)),
                ("name", models.CharField(max_length=180)),
                ("provider_name", models.CharField(blank=True, default="", max_length=160)),
                ("start_date", models.DateField(blank=True, null=True)),
                ("expiry_date", models.DateField(blank=True, db_index=True, null=True)),
                ("amount", models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ("sla_level", models.CharField(blank=True, default="", max_length=80)),
                (
                    "status",
                    models.CharField(
                        choices=[("active", "生效中"), ("expired", "已过期"), ("terminated", "已终止")],
                        default="active",
                        max_length=20,
                    ),
                ),
                ("notes", models.TextField(blank=True, default="")),
                (
                    "supplier",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="service_contracts",
                        to="assets.supplier",
                    ),
                ),
            ],
            options={
                "ordering": ["expiry_date", "contract_no", "id"],
                "indexes": [models.Index(fields=["status", "expiry_date"], name="assets_svccontract_status_idx")],
            },
        ),
        migrations.CreateModel(
            name="ServiceContractAsset",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "asset",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="service_contract_links",
                        to="assets.asset",
                    ),
                ),
                (
                    "contract",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="contract_assets",
                        to="assets.servicecontract",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at", "-id"],
            },
        ),
        migrations.CreateModel(
            name="ServiceContractAttachment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("file", models.FileField(max_length=255, upload_to=assets.models.contract_attachment_upload_to)),
                ("original_filename", models.CharField(max_length=255)),
                ("content_type", models.CharField(blank=True, default="", max_length=120)),
                ("size_bytes", models.PositiveBigIntegerField(default=0)),
                ("sha256", models.CharField(blank=True, default="", max_length=64)),
                ("note", models.CharField(blank=True, default="", max_length=255)),
                ("uploaded_by_name", models.CharField(blank=True, default="", max_length=150)),
                ("uploaded_at", models.DateTimeField(auto_now_add=True)),
                (
                    "contract",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="attachments",
                        to="assets.servicecontract",
                    ),
                ),
                (
                    "uploaded_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="uploaded_contract_attachments",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-uploaded_at", "-id"],
            },
        ),
        migrations.AddConstraint(
            model_name="servicecontractasset",
            constraint=models.UniqueConstraint(fields=("contract", "asset"), name="uniq_service_contract_asset"),
        ),
    ]
