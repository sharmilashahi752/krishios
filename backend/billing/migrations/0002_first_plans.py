"""The three plans to start with (a platform admin can change prices and limits in the app).
Businesses that already use KrishiOS lose nothing: they get the Business plan for a year."""
import datetime as dt

from django.db import migrations
from django.utils import timezone

PLANS = [
    # code, name, month, year, farms, people, documents, AI questions, leaf photos
    ("free", "Free", 0, 0, 1, 3, 2, 30, 10),
    ("grower", "Grower", 499, 4990, 3, 10, 20, 300, 100),
    ("business", "Business", 1499, 14990, None, None, 100, 1500, 500),
]


def add(apps, schema_editor):
    Tier = apps.get_model("billing", "PlanTier")
    for i, (code, name, m, y, farms, people, docs, ai, photos) in enumerate(PLANS):
        Tier.objects.get_or_create(code=code, defaults=dict(
            name=name, position=i, price_month_npr=m, price_year_npr=y, max_farms=farms, max_members=people,
            max_documents=docs, ai_questions=ai, leaf_photos=photos))
    business = Tier.objects.get(code="business")
    Subscription = apps.get_model("billing", "Subscription")
    for org in apps.get_model("accounts", "Organization").objects.all():
        Subscription.objects.get_or_create(organization=org, defaults=dict(
            tier=business, source="gift", ends_on=timezone.localdate() + dt.timedelta(days=365)))


class Migration(migrations.Migration):
    dependencies = [("billing", "0001_initial")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
