from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("assets", "0006_customfield_global_scope")]

    operations = [
        migrations.AddField(
            model_name="systemsetting",
            name="asset_no_auto_enabled",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="asset_no_prefix",
            field=models.CharField(blank=True, default="AST", max_length=24),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="asset_no_pattern",
            field=models.CharField(blank=True, default="{PREFIX}-{YYYY}-{SEQ}", max_length=80),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="asset_no_seq_digits",
            field=models.PositiveSmallIntegerField(default=4),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="asset_no_next_seq",
            field=models.PositiveIntegerField(default=1),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="webhook_enabled",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="webhook_provider",
            field=models.CharField(
                choices=[
                    ("wecom", "企业微信"),
                    ("dingtalk", "钉钉"),
                    ("feishu", "飞书"),
                    ("generic", "通用 Webhook"),
                ],
                default="wecom",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="webhook_url_encrypted",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="webhook_secret_encrypted",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="webhook_timeout",
            field=models.PositiveSmallIntegerField(default=10),
        ),
    ]
