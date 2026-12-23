import django.db.models.deletion
from django.db import migrations, models


def copy_names(apps, schema_editor):
    for p in apps.get_model("billing", "Payment").objects.select_related("organization"):
        p.organization_name = p.organization.name
        p.save(update_fields=["organization_name"])


class Migration(migrations.Migration):
    dependencies = [("billing", "0002_first_plans")]
    operations = [
        migrations.AddField("payment", "organization_name", models.CharField(default="", max_length=150), preserve_default=False),
        migrations.RunPython(copy_names, migrations.RunPython.noop),
        migrations.AlterField("payment", "organization", models.ForeignKey(
            null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="payments", to="accounts.organization")),
    ]
