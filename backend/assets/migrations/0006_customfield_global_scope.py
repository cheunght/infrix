from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("assets", "0005_backfill_audit_timeline_asset")]

    operations = [
        migrations.AddField(
            model_name="customfield",
            name="is_global",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="customfield",
            name="global_required",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="customfield",
            name="global_group",
            field=models.CharField(blank=True, default="", max_length=80),
        ),
        migrations.AddField(
            model_name="customfield",
            name="global_sort_order",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
