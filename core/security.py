from django.core.cache import cache


def client_ip(request):
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    return xff.split(",")[0].strip() if xff else request.META.get("REMOTE_ADDR", "")


def throttled(request, name, limit, window, who=None):
    """True if this IP (or `who`) did `name` more than `limit` times in `window` seconds."""
    key = f"thr:{name}:{who or client_ip(request)}"
    cache.add(key, 0, window)
    try:
        return cache.incr(key) > limit
    except ValueError:
        cache.set(key, 1, window)
        return False
