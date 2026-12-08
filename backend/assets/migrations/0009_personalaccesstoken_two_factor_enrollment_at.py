from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("assets", "0008_extended_system_settings")]

    operations = [
        migrations.AddField(
            model_name="personalaccesstoken",
            name="two_factor_enrollment_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
