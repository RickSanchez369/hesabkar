from django.db import migrations
from django.db.models import Sum


def backfill_customer_totals(apps, schema_editor):
    """Customer.total_debt/total_paid were only maintained by signals and could be stale or 0
    for older rows. Recompute them from the invoices once."""
    Customer = apps.get_model("core", "Customer")
    Invoice = apps.get_model("core", "Invoice")
    for customer in Customer.objects.all():
        totals = Invoice.objects.filter(customer=customer).aggregate(
            debt=Sum("remaining_debt"), paid=Sum("amount_paid")
        )
        Customer.objects.filter(pk=customer.pk).update(
            total_debt=totals["debt"] or 0, total_paid=totals["paid"] or 0
        )


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_protect_relations_and_add_indexes"),
    ]

    operations = [
        migrations.RunPython(backfill_customer_totals, migrations.RunPython.noop),
    ]
