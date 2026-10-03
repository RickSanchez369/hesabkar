"""Fill an EMPTY (local/dev) database with believable fake data for development and screenshots.

    python manage.py seed_demo

Safety: refuses to run if the database already holds customers that are not demo data, so it
cannot pollute a real database by accident. Demo customers all carry a 0900000xxxx phone number.
Demo logins: users `demo` and `demo2` (password: demo-pass-1234) - for local use only.
"""

import random
from decimal import Decimal

import jdatetime
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.exceptions import BusinessRuleError
from core.models import (
    Customer,
    Design,
    Expense,
    InventoryTransaction,
    Invoice,
    Stone,
)
from core.services.invoices import create_invoice
from core.services.payments import receive_customer_payment

DEMO_PHONE_PREFIX = "0900000"
DEMO_PASSWORD = "demo-pass-1234"  # noqa: S105  # nosec B105

CUSTOMERS = [
    "رضا احمدی",
    "مریم کاظمی",
    "علی‌اکبر صادقی",
    "فاطمه نوری",
    "حسین جعفری",
    "زهرا موسوی",
    "محمد رضایی",
    "سمیرا حیدری",
    "کامران یزدانی",
    "نرگس اصفهانی",
]
DESIGNS = ["گل‌دار کلاسیک", "هندسی مدرن", "ترنج", "اسلیمی", "ساده ساده"]
STONES = [("سنگ سفید", "42.50"), ("سنگ مشکی", "55.00"), ("سنگ سبز", "63.75"), ("سنگ طوسی", "38.00")]
NOTES = ["چک صادرات", "چک ملت", "چک ملی", "چک سپه"]


class Command(BaseCommand):
    help = "Seed an empty local database with fake demo data."

    @transaction.atomic
    def handle(self, *args, **options):
        if Customer.objects.exclude(phone__startswith=DEMO_PHONE_PREFIX).exists():
            raise CommandError("Database contains non-demo customers; refusing to seed.")
        if Customer.objects.exists():
            self.stdout.write("Demo data already present; nothing to do.")
            return

        rng = random.Random(1404)  # nosec B311
        User = get_user_model()
        users = []
        for name in ("demo", "demo2"):
            user, created = User.objects.get_or_create(username=name)
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            users.append(user)

        customers = [
            Customer.objects.create(name=n, phone=f"{DEMO_PHONE_PREFIX}{i:04d}", address="تهران")
            for i, n in enumerate(CUSTOMERS, 1)
        ]
        designs = [Design.objects.create(title=t) for t in DESIGNS]
        stones = [Stone.objects.create(name=n, price_per_box_usd=Decimal(p)) for n, p in STONES]

        today = jdatetime.date.today()

        def days_ago(n):
            return today - jdatetime.timedelta(days=n)

        for stone in stones:
            InventoryTransaction.objects.create(
                stone=stone,
                date=days_ago(170),
                quantity_box=Decimal(rng.randint(40, 80)),
                type="buy",
            )

        for _ in range(28):
            when = days_ago(rng.randint(0, 150))
            price = rng.choice([800_000, 1_200_000, 1_500_000, 2_400_000, 3_000_000])
            quantity = Decimal(rng.choice(["1", "2", "2.5", "3", "4", "5.5"]))
            discount = rng.choice([0, 0, 50_000, 100_000])
            total = int(price * quantity) - discount
            check = rng.random() < 0.3
            paid = rng.choice([0, total // 4, total // 2, total])
            create_invoice(
                {
                    "date": when,
                    "issuer": rng.choice(users),
                    "customer": rng.choice(customers),
                    "design": rng.choice(designs),
                    "stone": rng.choice(stones),
                    "design_price_per_piece": price,
                    "quantity": quantity,
                    "discount": discount,
                    "amount_paid": paid,
                    "payment_type": "check" if check else "cash",
                    "check_due_date": days_ago(-rng.randint(5, 90)) if check else None,
                    "note": rng.choice(NOTES) if check else "",
                },
                users[0],
            )

        for _ in range(14):
            InventoryTransaction.objects.create(
                stone=rng.choice(stones),
                date=days_ago(rng.randint(0, 140)),
                quantity_box=Decimal(rng.randint(1, 6)),
                type="consume",
            )
        for _ in range(12):
            Expense.objects.create(
                date=days_ago(rng.randint(0, 150)),
                user=rng.choice(users),
                amount=rng.choice([150_000, 320_000, 500_000, 1_200_000]),
                note=rng.choice(["کرایه", "قبض برق", "ابزار", "غذا", "حمل"]),
            )
        for customer in rng.sample(customers, 4):
            debt = sum(i.remaining_debt for i in Invoice.objects.filter(customer=customer))
            if debt > 0:
                try:
                    receive_customer_payment(
                        customer=customer,
                        receiver=rng.choice(users),
                        amount=max(1, debt // 3),
                        date=days_ago(rng.randint(0, 20)),
                        recorded_by=users[0],
                    )
                except BusinessRuleError:
                    pass

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Customer.objects.count()} customers, {Invoice.objects.count()} invoices."
            )
        )
