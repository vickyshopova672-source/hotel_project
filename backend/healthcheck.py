"""Docker health check: asks the application the way nginx does, for the real domain and as HTTPS."""

import os
import sys
import urllib.request

host = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost").split(",")[0].strip().lstrip(".")
request = urllib.request.Request(
    "http://127.0.0.1:8000/api/v1/health/", headers={"Host": host, "X-Forwarded-Proto": "https"}
)
sys.exit(0 if urllib.request.urlopen(request, timeout=4).status == 200 else 1)
