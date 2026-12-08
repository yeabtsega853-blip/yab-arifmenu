from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta

from core.models import MenuItem, Payment, Place, Report

DEMO = [
    ("Abebe Kitfo", "restaurant", "Bole", "gold", True, True, [("Kitfo", "Traditional", 350), ("Shiro", "Fasting", 120), ("Tibs", "Traditional", 280)]),
    ("Sunrise Café", "cafe", "Piassa", "silver", True, False, [("Macchiato", "Drinks", 45), ("Croissant", "Breakfast", 80), ("Avocado juice", "Drinks", 70)]),
    ("Blue Nile Hotel", "hotel", "Kazanchis", "diamond", True, True, [("Club sandwich", "Lunch", 260), ("Doro wot", "Traditional", 320)]),
    ("Pizza Corner", "fastfood", "Bole", "free", True, False, [("Margherita", "Pizza", 300), ("Burger", "Fast food", 220)]),
    ("Lideta Fasting House", "restaurant", "Lideta", "free", False, False, [("Shiro", "Fasting", 90), ("Misir wot", "Fasting", 100)]),
]


class Command(BaseCommand):
    help = "Create demo data and logins for local testing"

    def handle(self, *a, **kw):
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@example.com", "admin12345")
        owner, _ = User.objects.get_or_create(username="demo_owner", defaults={"email": "owner@example.com"})
        owner.set_password("demo12345")
        owner.save()
        if Place.objects.exists():
            return self.stdout.write("Places already exist, skipping demo places.")
        for name, t, area, plan, active, verified, items in DEMO:
            p = Place.objects.create(owner=owner, name=name, place_type=t, area=area, phone="0911000000", plan=plan,
                                     plan_expires=timezone.now() + timedelta(days=30) if plan != "free" else None,
                                     is_active=active, is_verified=verified, opening_hours="Mon-Sun 7:00-22:00",
                                     promo_text="20% off on Wednesdays" if plan in ("gold", "diamond") else "")
            for n, c, price in items:
                MenuItem.objects.create(place=p, name=n, category=c, price=price)
        pending = Place.objects.get(name="Lideta Fasting House")
        Payment.objects.create(place=pending, user=owner, plan="silver", months=1, amount=300, method="manual",
                               reference="am-demo1", proof_ref="TXN123456")
        Report.objects.create(place=Place.objects.get(name="Pizza Corner"), reason="wrong", details="Prices are different")
        self.stdout.write(self.style.SUCCESS("Demo data created."))
