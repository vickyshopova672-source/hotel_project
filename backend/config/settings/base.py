"""Settings shared by all environments. Values come from environment variables / .env."""

from pathlib import Path

import environ
from django.utils.translation import gettext_lazy as _

from .database import build_databases

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

# --------------------------------------------------------------------------
# Applications
# --------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
THIRD_PARTY_APPS = [
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "simple_history",
]
LOCAL_APPS = [
    "apps.core",
    "apps.audit",
    "apps.accounts",
    "apps.nomenclatures",
    "apps.organizations",
    "apps.rooms",
    "apps.catalog",
    "apps.parties",
    "apps.pricing",
    "apps.reservations",
    "apps.booking",
    "apps.esti",
    "apps.invoicing",
    "apps.reports",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.CurrentUserMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------
DATABASES = build_databases(env, BASE_DIR)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------
# Authentication
# --------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["apps.accounts.backends.EmailBackend"]
# E-mail is unique only among non-deleted users (see apps.core.models.unique_alive),
# so it cannot carry a plain unique index. The custom backend handles login.
SILENCED_SYSTEM_CHECKS = ["auth.W004"]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Account lockout after repeated wrong passwords (per account, stored in the DB).
LOGIN_MAX_ATTEMPTS = env.int("LOGIN_MAX_ATTEMPTS", default=5)
LOGIN_LOCKOUT_MINUTES = env.int("LOGIN_LOCKOUT_MINUTES", default=15)

# Everybody must log in with a code from their phone as well. When off, each user decides.
TWO_FACTOR_REQUIRED = env.bool("TWO_FACTOR_REQUIRED", default=False)

# A DBA-issued superadmin recovery code is valid at most this long (see docs/recovery/).
SUPERADMIN_RECOVERY_MAX_MINUTES = env.int("SUPERADMIN_RECOVERY_MAX_MINUTES", default=60)

# Encryption of personal numbers and documents (see apps.core.encryption). The first key encrypts.
PERSONAL_DATA_KEYS = env.list("PERSONAL_DATA_KEYS", default=[])
PERSONAL_DATA_INDEX_KEY = env("PERSONAL_DATA_INDEX_KEY", default="")

# Personal data is anonymized after this many full years (manage.py anonymize_old_data). 0: never.
# Guests: since they left. Clients: since the last reservation, stay, document or change.
GUEST_RETENTION_YEARS = env.int("GUEST_RETENTION_YEARS", default=0)
CLIENT_RETENTION_YEARS = env.int("CLIENT_RETENTION_YEARS", default=0)

# Number of our own reverse proxies in front of Django (nginx = 1). Used to read the
# real client IP from X-Forwarded-For; 0 means "use the socket address".
NUM_PROXIES = env.int("NUM_PROXIES", default=0)

# --------------------------------------------------------------------------
# Sessions / cookies (the SPA is served from the same origin)
# --------------------------------------------------------------------------
SESSION_COOKIE_AGE = env.int("SESSION_COOKIE_AGE", default=60 * 60 * 8)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])

# --------------------------------------------------------------------------
# Internationalisation
# Source strings are English; Bulgarian is the default UI language.
# --------------------------------------------------------------------------
LANGUAGE_CODE = "bg"
LANGUAGES = [
    ("bg", _("Bulgarian")),
    ("en", _("English")),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
USE_I18N = True
TIME_ZONE = "Europe/Sofia"
USE_TZ = True

# --------------------------------------------------------------------------
# Static / media
# --------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# --------------------------------------------------------------------------
# REST API
# --------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
        "apps.accounts.permissions.AccountReady",
    ],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "login": env("THROTTLE_LOGIN", default="20/min"),
        "superadmin_recovery": env("THROTTLE_SUPERADMIN_RECOVERY", default="5/hour"),
        # The public booking page, for one IP address.
        "booking_search": env("THROTTLE_BOOKING_SEARCH", default="60/min"),
        "booking_request": env("THROTTLE_BOOKING_REQUEST", default="10/hour"),
    },
    "NUM_PROXIES": NUM_PROXIES,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "apps.core.api.pagination.DefaultPagination",
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "EXCEPTION_HANDLER": "apps.core.api.exception_handler.api_exception_handler",
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Hotel Management API",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    # The API description is not public.
    "SERVE_PERMISSIONS": [
        "rest_framework.permissions.IsAuthenticated",
        "apps.accounts.permissions.AccountReady",
    ],
    "COMPONENT_SPLIT_REQUEST": True,
    # Fields with the same name and different values.
    "ENUM_NAME_OVERRIDES": {
        "EstiFileStateEnum": "apps.esti.models.FileState",
        "StateEnum": "apps.invoicing.models.State",
        "InvoiceKindEnum": "apps.invoicing.models.Kind",
        "ReportColumnTypeEnum": "apps.reports.table.ColumnType",
        "ReportPeriodEnum": "apps.reports.registry.PeriodKind",
        "PaymentKindEnum": "apps.nomenclatures.models.PaymentKind",
        "ShareKindEnum": "apps.pricing.policies.ShareKind",
        "ReservedRoomStatusEnum": "apps.reservations.models.Status",
    },
}

# --------------------------------------------------------------------------
# E-mail
# --------------------------------------------------------------------------
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_TIMEOUT = 10  # seconds; a guest may be waiting
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="hotel-system@localhost")

# --------------------------------------------------------------------------
# History (django-simple-history)
# --------------------------------------------------------------------------
SIMPLE_HISTORY_HISTORY_ID_USE_UUID = False
SIMPLE_HISTORY_REVERT_DISABLED = True

# --------------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}
