"""Chapa (https://chapa.co) checkout. Always confirms payments by asking Chapa's server, never by trusting the browser."""
import json
import urllib.error
import urllib.request

from django.conf import settings

API = "https://api.chapa.co/v1"


def _call(path, payload=None):
    req = urllib.request.Request(
        API + path, data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except Exception:
            return {"status": "failed", "message": f"HTTP {e.code}"}
    except Exception as e:
        return {"status": "failed", "message": str(e)}


def initialize(payment, user, return_url, callback_url):
    data = _call("/transaction/initialize", {
        "amount": str(payment.amount), "currency": "ETB", "email": user.email,
        "first_name": user.username[:30], "last_name": "Owner", "tx_ref": payment.reference,
        "callback_url": callback_url, "return_url": return_url,
        "customization": {"title": "Arif Menu", "description": f"{payment.plan} plan {payment.months} months"},
    })
    url = (data.get("data") or {}).get("checkout_url")
    if data.get("status") == "success" and url:
        return True, url
    msg = data.get("message")
    return False, msg if isinstance(msg, str) else "please try again or use bank transfer"


def verify(reference):
    data = _call(f"/transaction/verify/{reference}")
    d = data.get("data") or {}
    return (data.get("status") == "success" and d.get("status") == "success"), d
