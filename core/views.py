import io
import json
import uuid
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import F, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.contrib.auth.views import LoginView
import segno

from . import payments
from .forms import ItemForm, PlaceCreateForm, PlaceForm, SignupForm, UpgradeForm
from .security import throttled
from .models import DURATIONS, PLAN_RULES, MenuItem, Payment, Place, Report, plan_price, ranked
from django.conf import settings


def home(request):
    q = request.GET.get("q", "").strip()
    area = request.GET.get("area", "").strip()
    category = request.GET.get("category", "").strip()
    max_price = request.GET.get("max_price", "").strip()
    ptype = request.GET.get("type", "").strip()
    searching = any([q, area, category, max_price, ptype])
    base = Place.objects.filter(is_active=True)
    places = base
    dishes = MenuItem.objects.none()

    if ptype:
        places = places.filter(place_type=ptype)
    if area:
        places = places.filter(area__iexact=area)
    if q:
        places = places.filter(Q(name__icontains=q) | Q(area__icontains=q) | Q(items__name__icontains=q)).distinct()
    if q or category or max_price:
        dishes = MenuItem.objects.filter(place__is_active=True, is_available=True).select_related("place")
        if q:
            dishes = dishes.filter(name__icontains=q)
        if ptype:
            dishes = dishes.filter(place__place_type=ptype)
        if area:
            dishes = dishes.filter(place__area__iexact=area)
        if category:
            dishes = dishes.filter(category__iexact=category)
        if max_price:
            try:
                dishes = dishes.filter(price__lte=Decimal(max_price))
            except InvalidOperation:
                pass
        dishes = dishes.order_by("price")[:40]
        if category or max_price:
            ids = {d.place_id for d in dishes}
            places = places.filter(id__in=ids)

    ctx = {
        "q": q, "ptype": ptype, "types": [(k, l, Place.EMOJI[k]) for k, l in Place.TYPES], "area": area, "category": category, "max_price": max_price,
        "searching": searching, "places": ranked(places)[:60], "dishes": dishes,
        "featured": [] if searching else ranked(base).filter(Q(is_featured=True) | Q(rank=3))[:8],
        "areas": base.values_list("area", flat=True).distinct().order_by("area"),
        "categories": MenuItem.objects.filter(place__is_active=True).values_list("category", flat=True).distinct().order_by("category"),
    }
    return render(request, "home.html", ctx)


def place_detail(request, slug):
    place = get_object_or_404(Place, slug=slug)
    if not place.is_active and place.owner != request.user and not request.user.is_staff:
        return render(request, "pending.html", {"place": place}, status=404)
    if place.is_active and place.owner != request.user:
        Place.objects.filter(pk=place.pk).update(views=F("views") + 1)
    grouped = {}
    for it in place.items.all():
        grouped.setdefault(it.category, []).append(it)
    return render(request, "place_detail.html", {"place": place, "grouped": grouped})


def place_qr(request, slug):
    place = get_object_or_404(Place, slug=slug)
    url = request.build_absolute_uri(reverse("place_detail", args=[place.slug]))
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="svg", scale=10, border=2)
    resp = HttpResponse(buf.getvalue(), content_type="image/svg+xml")
    if request.GET.get("download"):
        resp["Content-Disposition"] = f'attachment; filename="{place.slug}-qr.svg"'
    return resp


def signup(request):
    if request.method == "POST" and throttled(request, "signup", 5, 3600):
        messages.error(request, "Too many sign-up attempts. Please try again later.")
        return redirect("signup")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        return redirect("place_create")
    return render(request, "registration/signup.html", {"form": form})


@login_required
def dashboard(request):
    places = Place.objects.all() if request.user.is_staff else request.user.places.all()
    return render(request, "dashboard.html", {"places": places})


@login_required
def place_create(request):
    if not request.user.is_staff and request.user.places.count() >= settings.MAX_PLACES_PER_USER:
        messages.error(request, f"You can add up to {settings.MAX_PLACES_PER_USER} places per account.")
        return redirect("dashboard")
    if request.method == "POST" and throttled(request, "newplace", 5, 86400, who=request.user.pk):
        messages.error(request, "Too many places created today. Try again tomorrow.")
        return redirect("dashboard")
    form = PlaceCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        place = form.save(commit=False)
        place.owner = request.user
        place.save()
        messages.success(request, "Great! Now add your menu items. You can add photos and more details below.")
        return redirect("manage_place", slug=place.slug)
    return render(request, "form.html", {"form": form, "title": "Add your place"})


def _own(request, slug):
    if request.user.is_staff:  # admin can manage any place (e.g. places you set up for owners)
        return get_object_or_404(Place, slug=slug)
    return get_object_or_404(Place, slug=slug, owner=request.user)


@login_required
def manage_place(request, slug):
    place = _own(request, slug)
    form = PlaceForm(request.POST or None, request.FILES or None, instance=place)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saved.")
        return redirect("manage_place", slug=place.slug)
    return render(request, "manage_place.html", {"place": place, "form": form, "items": place.items.all()})


@login_required
def item_edit(request, slug, pk=None):
    place = _own(request, slug)
    item = get_object_or_404(MenuItem, pk=pk, place=place) if pk else None
    if not item and place.max_items and place.items.count() >= place.max_items:
        messages.error(request, f"The {place.plan_label} plan allows {place.max_items} items. Upgrade to add more.")
        return redirect("upgrade", slug=place.slug)
    form = ItemForm(request.POST or None, request.FILES or None, instance=item, allow_photo=place.can_photos)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.place = place
        obj.save()
        return redirect("manage_place", slug=place.slug)
    return render(request, "form.html", {"form": form, "title": "Edit item" if item else "Add menu item"})


@login_required
@require_POST
def item_toggle(request, slug, pk):
    item = get_object_or_404(MenuItem, pk=pk, place=_own(request, slug))
    item.is_available = not item.is_available
    item.save(update_fields=["is_available"])
    return redirect("manage_place", slug=slug)


@login_required
@require_POST
def item_delete(request, slug, pk):
    get_object_or_404(MenuItem, pk=pk, place=_own(request, slug)).delete()
    return redirect("manage_place", slug=slug)


def plans(request):
    cards = []
    for key, r in PLAN_RULES.items():
        cards.append({"key": key, "emoji": r["emoji"], "label": r["label"], "price": r["price"], "features": [
            (f"Up to {r['items']} menu items" if r["items"] else "Unlimited menu items", True),
            ("Photos: cover and dishes", r["photos"]),
            ("See how many people viewed you", r["stats"]),
            ("Promo / offer banner", r["promo"]),
            ("Higher position in search", r["boost"] > 0),
            ("Shown on the front page", key == "diamond"),
            ("No Arif Menu branding", r["nobrand"]),
        ]})
    return render(request, "plans.html", {
        "cards": cards, "tg": settings.CONTACT_TELEGRAM.lstrip("@"), "phone": settings.CONTACT_PHONE})


class ThrottledLogin(LoginView):
    def post(self, request, *a, **kw):
        if throttled(request, "login", 10, 600):
            messages.error(request, "Too many login attempts. Please wait 10 minutes.")
            return self.render_to_response(self.get_context_data(form=self.get_form()), status=429)
        return super().post(request, *a, **kw)


def terms(request):
    return render(request, "terms.html")


@require_POST
def report_place(request, slug):
    place = get_object_or_404(Place, slug=slug)
    if throttled(request, "report", 5, 3600):
        messages.error(request, "Too many reports. Please try again later.")
    elif request.POST.get("reason") in dict(Report.REASONS):
        Report.objects.create(place=place, reason=request.POST["reason"], details=request.POST.get("details", "")[:500])
        messages.success(request, "Thank you. We will review this place.")
    return redirect("place_detail", slug=slug)


@login_required
def upgrade(request, slug):
    place = _own(request, slug)
    form = UpgradeForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        if throttled(request, "pay", 15, 3600, who=request.user.pk):
            messages.error(request, "Too many attempts. Please try again later.")
        elif form.is_valid():
            d = form.cleaned_data
            plan, months = d["plan"], int(d["months"])
            base = dict(place=place, user=request.user, plan=plan, months=months,
                        amount=plan_price(plan, months), reference="am-" + uuid.uuid4().hex)
            if d["method"] == "chapa":
                if not settings.CHAPA_SECRET_KEY or not request.user.email:
                    messages.error(request, "Online payment is not available. Please use bank transfer.")
                else:
                    pay = Payment.objects.create(method="chapa", **base)
                    ok, result = payments.initialize(
                        pay, request.user,
                        request.build_absolute_uri(reverse("payment_return", args=[pay.reference])),
                        request.build_absolute_uri(reverse("chapa_callback")))
                    if ok:
                        return redirect(result)
                    pay.status = "rejected"
                    pay.save(update_fields=["status"])
                    messages.error(request, f"Could not start online payment: {result}")
            else:
                Payment.objects.create(method="manual", proof_ref=d["proof_ref"].strip(),
                                       proof_image=d.get("proof_image") or "", **base)
                messages.success(request, "Received! We check your payment and activate your plan, usually within a few hours.")
                return redirect("upgrade", slug=place.slug)
    plan_list = [(k, r) for k, r in PLAN_RULES.items() if k != "free"]
    return render(request, "upgrade.html", {
        "place": place, "form": form, "plan_list": plan_list,
        "factors": {str(m): float(f) for m, f in DURATIONS.items()},
        "chapa": bool(settings.CHAPA_SECRET_KEY and request.user.email),
        "pay_telebirr": settings.PAY_TELEBIRR, "pay_bank": settings.PAY_BANK,
        "history": place.payments.all()[:8]})


def _settle(pay):
    """Ask Chapa if this payment really succeeded; activate the plan if so."""
    if pay.status != "pending":
        return pay.status == "paid"
    ok, d = payments.verify(pay.reference)
    try:
        good = ok and Decimal(str(d.get("amount", "0"))) >= pay.amount and d.get("currency", "ETB") == "ETB"
    except InvalidOperation:
        good = False
    if good:
        pay.activate()
    return pay.status == "paid"


def payment_return(request, ref):
    pay = get_object_or_404(Payment, reference=ref, method="chapa")
    if _settle(pay):
        messages.success(request, f"Payment received. Your place is now {pay.place.plan_label}! 🎉")
    else:
        messages.warning(request, "We have not received confirmation yet. If you paid, it will activate automatically within a few minutes.")
    if request.user.is_authenticated and (request.user == pay.user or request.user.is_staff):
        return redirect("manage_place", slug=pay.place.slug)
    return redirect("home")


@csrf_exempt
def chapa_callback(request):
    ref = request.GET.get("trx_ref") or request.GET.get("tx_ref")
    if not ref and request.body:
        try:
            body = json.loads(request.body)
            ref = body.get("tx_ref") or body.get("trx_ref")
        except (ValueError, AttributeError):
            pass
    pay = Payment.objects.filter(reference=ref, method="chapa").first() if ref else None
    if pay:
        _settle(pay)
    return HttpResponse("ok")
