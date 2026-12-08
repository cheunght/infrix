from django.db import migrations, models
import assets.models


class Migration(migrations.Migration):
    dependencies = [("assets", "0007_asset_numbering_and_webhook")]

    operations = [
        migrations.AddField(
            model_name="systemsetting",
            name="asset_no_reset_policy",
            field=models.CharField(
                choices=[("never", "永不重置"), ("yearly", "按年重置"), ("monthly", "按月重置")],
                default="never",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="asset_no_last_reset_period",
            field=models.CharField(blank=True, default="", max_length=16),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="default_depreciation_years",
            field=models.PositiveSmallIntegerField(default=5),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="default_residual_rate",
            field=models.PositiveSmallIntegerField(default=5),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="default_rack_total_u",
            field=models.PositiveSmallIntegerField(default=45),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="password_require_complexity",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="two_factor_policy",
            field=models.CharField(
                choices=[("optional", "不强制"), ("admins", "仅管理员强制"), ("all_local", "全部本地账号强制")],
                default="optional",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="session_idle_timeout_minutes",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="smtp_allow_insecure_tls",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="webhook_realtime_fault",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="systemsetting",
            name="webhook_alert_kinds",
            field=models.JSONField(blank=True, default=assets.models.default_webhook_alert_kinds),
        ),
    ]
