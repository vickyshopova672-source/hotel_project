from django.conf import settings
from django.http import HttpRequest


def get_client_ip(request: HttpRequest | None) -> str | None:
    """Client IP address.

    ``X-Forwarded-For`` is trusted only for the number of reverse proxies we
    run ourselves (``NUM_PROXIES``, e.g. 1 for nginx). Otherwise anyone could
    fake their address by sending the header.
    """
    if request is None:
        return None
    num_proxies = getattr(settings, "NUM_PROXIES", 0)
    if num_proxies:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        addresses = [a.strip() for a in forwarded.split(",") if a.strip()]
        if addresses:
            return addresses[-min(num_proxies, len(addresses))]
    return request.META.get("REMOTE_ADDR")
