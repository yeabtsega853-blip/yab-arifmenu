from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone
from django.utils.text import slugify

from .validators import validate_image_size

# Edit prices/limits here. items=None means unlimited.
PLAN_RULES = {
    "free":    dict(label="Free",    emoji="🆓", price=0,    items=15,   photos=False, promo=False, stats=False, boost=0, nobrand=False),
    "silver":  dict(label="Silver",  emoji="🥈", price=300,  items=40,   photos=True,  promo=False, stats=True,  boost=1, nobrand=False),
    "gold":    dict(label="Gold",    emoji="🥇", price=600,  items=100,  photos=True,  promo=True,  stats=True,  boost=2, nobrand=False),
    "diamond": dict(label="Diamond", emoji="💎", price=1200, items=None, photos=True,  promo=True,  stats=True,  boost=3, nobrand=True),
}
DURATIONS = {1: Decimal("1.0"), 3: Decimal("0.9"), 12: Decimal("0.8")}  # months -> price factor (discount)


def plan_price(plan, months):
    return (Decimal(PLAN_RULES[plan]["price"]) * months * DURATIONS[months]).quantize(Decimal("1"))


def ranked(qs):
    """Order: Diamond > Gold > Silver > Free (expired plans count as Free), then featured, then name."""
    now = timezone.now()

    def tier(name, n):
        live = models.Q(plan_expires__isnull=True) | models.Q(plan_expires__gt=now)
        return models.When(models.Q(plan=name) & live, then=n)

    return qs.annotate(rank=models.Case(tier("diamond", 3), tier("gold", 2), tier("silver", 1),
                                        default=0, output_field=models.IntegerField())
                       ).order_by("-rank", "-is_featured", "name")


class Place(models.Model):
    TYPES = [("restaurant", "Restaurant"), ("cafe", "Café"), ("hotel", "Hotel"),
             ("fastfood", "Fast food"), ("bar", "Bar & lounge"), ("bakery", "Bakery")]
    EMOJI = {"restaurant": "🍛", "cafe": "☕", "hotel": "🏨", "fastfood": "🍔", "bar": "🍹", "bakery": "🥐"}
    PLANS = [(k, v["label"]) for k, v in PLAN_RULES.items()]
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="places")
    name = models.CharField(max_length=150)
    place_type = models.CharField(max_length=20, choices=TYPES, default="restaurant", verbose_name="Type")
    slug = models.SlugField(unique=True, blank=True)
    description = models.CharField(max_length=300, blank=True)
    promo_text = models.CharField(max_length=140, blank=True, verbose_name="Promo / special offer",
                                  help_text="Shown as a banner, e.g. 20% off fasting food on Wednesdays")
    area = models.CharField(max_length=100, help_text="e.g. Bole, Piassa")
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    opening_hours = models.CharField(max_length=120, blank=True, help_text="e.g. Mon-Sat 7:00-22:00")
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    cover = models.ImageField(upload_to="covers/", blank=True, validators=[validate_image_size])
    plan = models.CharField(max_length=20, choices=PLANS, default="free")
    plan_expires = models.DateTimeField(null=True, blank=True, help_text="Empty = never expires (e.g. a plan you granted)")
    is_active = models.BooleanField(default=False, help_text="Approved by admin")
    is_verified = models.BooleanField(default=False, help_text="You called or visited and confirmed it is real")
    is_featured = models.BooleanField(default=False)
    views = models.PositiveIntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_featured", "name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "place"
            slug, n = base, 2
            while Place.objects.filter(slug=slug).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def active_plan(self):
        if self.plan != "free" and self.plan_expires and self.plan_expires <= timezone.now():
            return "free"
        return self.plan

    @property
    def rules(self):
        return PLAN_RULES.get(self.active_plan, PLAN_RULES["free"])

    plan_label = property(lambda s: s.rules["label"])
    plan_emoji = property(lambda s: s.rules["emoji"])
    can_photos = property(lambda s: s.rules["photos"])
    can_promo = property(lambda s: s.rules["promo"])
    can_stats = property(lambda s: s.rules["stats"])
    max_items = property(lambda s: s.rules["items"])

    @property
    def emoji(self):
        return self.EMOJI.get(self.place_type, "🍽")

    def __str__(self):
        return self.name


class MenuItem(models.Model):
    place = models.ForeignKey(Place, related_name="items", on_delete=models.CASCADE)
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=80, help_text="e.g. Fasting, Breakfast, Drinks")
    price = models.DecimalField(max_digits=8, decimal_places=2)
    description = models.CharField(max_length=200, blank=True)
    photo = models.ImageField(upload_to="items/", blank=True, validators=[validate_image_size])
    is_available = models.BooleanField(default=True, verbose_name="Available today")

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} ({self.place})"


class Payment(models.Model):
    METHODS = [("chapa", "Online (Chapa)"), ("manual", "Bank / Telebirr transfer")]
    STATUS = [("pending", "Pending"), ("paid", "Paid"), ("rejected", "Rejected")]
    place = models.ForeignKey(Place, on_delete=models.CASCADE, related_name="payments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    plan = models.CharField(max_length=20, choices=Place.PLANS)
    months = models.PositiveSmallIntegerField(default=1)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=10, choices=METHODS)
    status = models.CharField(max_length=10, choices=STATUS, default="pending")
    reference = models.CharField(max_length=64, unique=True)
    proof_ref = models.CharField("Transaction ID", max_length=60, blank=True)
    proof_image = models.ImageField(upload_to="proofs/", blank=True, validators=[validate_image_size])
    created = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]

    def activate(self):
        """Give the place its plan. Safe to call twice (only the first call does anything)."""
        with transaction.atomic():
            pay = Payment.objects.select_for_update().get(pk=self.pk)
            if pay.status == "paid":
                return False
            now = timezone.now()
            p = pay.place
            same = p.plan == pay.plan and p.plan_expires and p.plan_expires > now
            start = p.plan_expires if same else now
            p.plan = pay.plan
            p.plan_expires = start + timedelta(days=30 * pay.months)
            p.save(update_fields=["plan", "plan_expires"])
            pay.status, pay.paid_at = "paid", now
            pay.save(update_fields=["status", "paid_at"])
            self.status, self.paid_at = pay.status, pay.paid_at
        return True

    def __str__(self):
        return f"{self.place} · {self.plan} x{self.months} · {self.status}"


class Report(models.Model):
    REASONS = [("scam", "Looks like a scam / fake"), ("wrong", "Wrong prices or info"),
               ("closed", "Place is closed"), ("bad", "Inappropriate content"), ("other", "Other")]
    place = models.ForeignKey(Place, on_delete=models.CASCADE, related_name="reports")
    reason = models.CharField(max_length=10, choices=REASONS)
    details = models.CharField(max_length=500, blank=True)
    resolved = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["resolved", "-created"]

    def __str__(self):
        return f"{self.place}: {self.get_reason_display()}"
