"""Simple staff control panel at /staff/ (only for users with is_staff)."""
from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.db.models import Count, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .models import PLAN_RULES, Payment, Place, Report


def staff_only(view):
    @wraps(view)
    def wrapper(request, *a, **kw):
        if not (request.user.is_authenticated and request.user.is_staff):
            raise Http404
        return view(request, *a, **kw)
    return wrapper


def _annotated():
    return Place.objects.select_related("owner").annotate(
        nitems=Count("items", distinct=True), nreports=Count("reports", distinct=True))


@staff_only
def home(request):
    now = timezone.now()
    month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    live_paid = Q(plan_expires__isnull=True) | Q(plan_expires__gt=now)
    income = Payment.objects.filter(status="paid", paid_at__gte=month).aggregate(s=Sum("amount"))["s"] or 0
    return render(request, "staff_home.html", {
        "stats": [
            ("Places", Place.objects.count()),
            ("Live", Place.objects.filter(is_active=True).count()),
            ("Paying", Place.objects.exclude(plan="free").filter(live_paid).count()),
            ("Income this month", f"{int(income):,} birr"),
        ],
        "pending_places": _annotated().filter(is_active=False).order_by("-created"),
        "pending_payments": Payment.objects.filter(status="pending").select_related("place", "user"),
        "open_reports": Report.objects.filter(resolved=False).select_related("place"),
    })


@staff_only
def places(request):
    q = request.GET.get("q", "").strip()
    f = request.GET.get("f", "")
    qs = _annotated()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(area__icontains=q) | Q(phone__icontains=q)
                       | Q(owner__username__icontains=q) | Q(owner__email__icontains=q))
    if f == "pending":
        qs = qs.filter(is_active=False)
    elif f == "live":
        qs = qs.filter(is_active=True)
    elif f == "verified":
        qs = qs.filter(is_verified=True)
    elif f == "paid":
        qs = qs.exclude(plan="free")
    elif f == "reported":
        qs = qs.filter(nreports__gt=0)
    return render(request, "staff_places.html", {
        "places": qs.order_by("-created")[:100], "q": q, "f": f,
        "plans": [(k, r["label"]) for k, r in PLAN_RULES.items()],
        "filters": [("", "All"), ("pending", "Pending"), ("live", "Live"), ("verified", "Verified"), ("paid", "Paid plans"), ("reported", "Reported")],
    })


@staff_only
@require_POST
def act(request):
    kind, action, pk = request.POST.get("kind"), request.POST.get("action"), request.POST.get("id")
    if kind == "place":
        p = get_object_or_404(Place, pk=pk)
        flags = {"approve": ("is_active", True), "hide": ("is_active", False),
                 "verify": ("is_verified", True), "unverify": ("is_verified", False),
                 "feature": ("is_featured", True), "unfeature": ("is_featured", False)}
        if action in flags:
            setattr(p, *flags[action])
            p.save()
        elif action == "set_plan" and request.POST.get("plan") in PLAN_RULES:
            p.plan = request.POST["plan"]
            days = int(request.POST.get("days") or 0) if (request.POST.get("days") or "0").isdigit() else 0
            p.plan_expires = timezone.now() + timedelta(days=days) if (days and p.plan != "free") else None
            p.save()
        elif action == "delete":
            p.delete()
        messages.success(request, f"Done: {action} · {p.name}")
    elif kind == "payment":
        pay = get_object_or_404(Payment, pk=pk)
        if action == "confirm":
            pay.activate()
            messages.success(request, f"Plan activated for {pay.place.name}")
        elif action == "reject" and pay.status != "paid":
            pay.status = "rejected"
            pay.save(update_fields=["status"])
            messages.success(request, "Payment rejected")
    elif kind == "report":
        r = get_object_or_404(Report, pk=pk)
        if action == "hide_place":
            r.place.is_active = False
            r.place.save()
        r.resolved = True
        r.save()
        messages.success(request, "Report handled")
    nxt = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        nxt = "/staff/"
    return redirect(nxt)
