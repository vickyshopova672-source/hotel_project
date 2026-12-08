import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

STRONG_PASSWORD = "Vitosha-Sunrise-2026!"


@pytest.fixture(autouse=True)
def _clear_cache():
    """Throttle counters live in the cache; never let them leak between tests."""
    cache.clear()
    yield
    cache.clear()


class BrowserClient(APIClient):
    """Behaves like the SPA: real CSRF checks, token taken from the cookie."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, enforce_csrf_checks=True, **kwargs)

    def generic(self, method, path, *args, **kwargs):
        token = self.cookies.get("csrftoken")
        if token is not None:
            kwargs.setdefault("HTTP_X_CSRFTOKEN", token.value)
        return super().generic(method, path, *args, **kwargs)

    def fetch_csrf(self):
        return self.get("/api/v1/auth/csrf/")

    def login_as(self, email: str, password: str = STRONG_PASSWORD):
        self.fetch_csrf()
        return self.post("/api/v1/auth/login/", {"email": email, "password": password}, format="json")


@pytest.fixture
def browser() -> BrowserClient:
    return BrowserClient()


@pytest.fixture
def make_user(django_user_model):
    def _make(email="ivan@example.com", password=STRONG_PASSWORD, **extra):
        extra.setdefault("first_name", "Ivan")
        extra.setdefault("last_name", "Petrov")
        return django_user_model.objects.create_user(email, password, **extra)

    return _make
