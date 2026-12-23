"""Base settings, shared by every environment. Env-driven via python-decouple."""
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from decouple import Csv, config
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# --- Security -------------------------------------------------------------
SECRET_KEY = config("DJANGO_SECRET_KEY", default="unsafe-dev-key-do-not-use-in-production-change-me")
DEBUG = config("DJANGO_DEBUG", default=False, cast=bool)
ALLOWED_HOSTS = config("DJANGO_ALLOWED_HOSTS", default="localhost,127.0.0.1", cast=Csv())

# Shown in e-mails and the API title. Change it to rebrand your app.
PRODUCT_NAME = config("PRODUCT_NAME", default="Next.js Django AI Agent Starter")

# --- Optional features (toggles) --------------------------------------------
# Corporate directory login (django-python3-ldap). Off unless you have a server.
LDAP_AUTH_ENABLED = config("LDAP_AUTH_ENABLED", default=False, cast=bool)
# E-mail one-time code at login. Off by default; mails land in Mailpit in dev.
OTP_ENABLED = config("OTP_ENABLED", default=False, cast=bool)
OTP_REQUIRED_FOR_ALL = config("OTP_REQUIRED_FOR_ALL", default=True, cast=bool)
OTP_TTL = config("OTP_TTL", default=300, cast=int)
OTP_MAX_ATTEMPTS = config("OTP_MAX_ATTEMPTS", default=3, cast=int)
OTP_RESEND_COOLDOWN = config("OTP_RESEND_COOLDOWN", default=60, cast=int)

# --- Applications ---------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",  # ArrayField, full-text search
    # Third party
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    # Local
    "apps.core",
    "apps.users",
    "apps.chat",
    "apps.documents",
    "apps.library",
    "apps.tasks",
    "apps.presentations",
    "apps.mailbox",
]
if LDAP_AUTH_ENABLED:
    INSTALLED_APPS.insert(INSTALLED_APPS.index("drf_spectacular"), "django_python3_ldap")

MIDDLEWARE = [
    # First: everything after it (errors included) carries the request id.
    "apps.core.request_logging.RequestIdMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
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

# --- Database ---------------------------------------------------------------
# PostgreSQL only, tests included: the documents schema relies on pgvector, on a
# full-text trigger and on ArrayField, none of which exist in SQLite. There is
# deliberately no fallback, so a missing variable fails loudly instead of
# silently running on another engine.
#
# Docker passes DATABASE_URL explicitly. Run natively (backend on your machine), it
# is usually left unset: we then build it from the SAME `POSTGRES_*` variables of
# `.env` that the compose Postgres uses, on localhost. One password, one place.
DATABASE_URL = config("DATABASE_URL", default="")
if not DATABASE_URL:
    _pg_password = config("POSTGRES_PASSWORD", default="")
    if not _pg_password:
        raise ImproperlyConfigured(
            "No database configured. This project needs PostgreSQL (pgvector image): start it with "
            "`make infra`, and set POSTGRES_PASSWORD in .env (or a full DATABASE_URL, e.g. "
            "postgres://starter:<password>@localhost:5432/starter). See .env.example."
        )
    DATABASE_URL = "postgres://{user}:{password}@localhost:{port}/{db}".format(
        user=quote(config("POSTGRES_USER", default="starter"), safe=""),
        password=quote(_pg_password, safe=""),
        port=config("POSTGRES_PORT", default="5432"),
        db=config("POSTGRES_DB", default="starter"),
    )

_parsed = urlparse(DATABASE_URL)
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _parsed.path.lstrip("/"),
        "USER": unquote(_parsed.username or ""),
        "PASSWORD": unquote(_parsed.password or ""),
        "HOST": _parsed.hostname or "localhost",
        "PORT": str(_parsed.port or "5432"),
    }
}

AUTH_USER_MODEL = "users.User"

# --- Cache / Redis / Celery ---------------------------------------------------
REDIS_URL = config("REDIS_URL", default="")

if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": REDIS_URL,
            "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        }
    }
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "starter"}}

CELERY_BROKER_URL = config("CELERY_BROKER_URL", default=REDIS_URL or "memory://")
CELERY_RESULT_BACKEND = config("CELERY_RESULT_BACKEND", default=REDIS_URL or "cache+memory://")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TASK_TIME_LIMIT = 600
CELERY_TASK_SOFT_TIME_LIMIT = 540
# Run tasks inline, without a worker (tests, or a quick run with no Redis).
CELERY_TASK_ALWAYS_EAGER = config("CELERY_TASK_ALWAYS_EAGER", default=False, cast=bool)

# --- Internationalisation / static -------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = config("TIME_ZONE", default="UTC")
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = config("STATIC_ROOT", default=str(BASE_DIR / "staticfiles"))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- E-mail (OTP, notifications) --------------------------------------------
EMAIL_BACKEND = config("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = config("EMAIL_HOST", default="localhost")
EMAIL_PORT = config("EMAIL_PORT", default=1025, cast=int)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=False, cast=bool)
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="noreply@example.com")

# --- CORS ---------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = config("CORS_ALLOWED_ORIGINS", default="http://localhost:3000", cast=Csv())

# --- DRF ----------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.EnvelopePagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "apps.core.exceptions.custom_exception_handler",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.users.authentication.StarterJWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    # Rules: apps/core/throttling.py (broad per-user quota, strict scoped quotas).
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/min",
        "user": "600/min",
        "login": "5/min",
        "login_account": "5/min",
        "login_unknown_ip": "60/min",
        "2fa": "10/min",
        "2fa_unknown_ip": "60/min",
        "refresh": "30/min",
        "agent": "1000/day",
        "upload": "60/hour",
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": f"{PRODUCT_NAME} API",
    "VERSION": "1.0.0",
    "DESCRIPTION": f"{PRODUCT_NAME} backend API, consumed by the Next.js BFF.",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": "/api/v1",
}

# --- Logging ----------------------------------------------------------------
from apps.core.request_logging import build_logging_config as _logging_configuration  # noqa: E402

LOGGING = _logging_configuration(
    log_format=config("LOG_FORMAT", default="text"),
    level=config("LOG_LEVEL", default="INFO"),
    ldap_level=config("LDAP_LOG_LEVEL", default="WARNING"),
)

# --- Authentication backends ------------------------------------------------
# The LDAP backend is only listed when enabled: the flag must remove it from
# the list, not just its config, otherwise the directory is still called.


def build_authentication_backends(ldap_enabled: bool) -> list[str]:
    backends = ["apps.users.ldap_backend.DirectoryLDAPBackend"] if ldap_enabled else []
    backends += [
        "apps.users.backends.EmailOrUsernameBackend",
        "django.contrib.auth.backends.ModelBackend",
    ]
    return backends


AUTHENTICATION_BACKENDS = build_authentication_backends(LDAP_AUTH_ENABLED)

if LDAP_AUTH_ENABLED:
    # See https://github.com/etianen/django-python3-ldap for every LDAP_AUTH_* option.
    LDAP_AUTH_URL = config("LDAP_AUTH_URL", default="ldap://localhost:389")
    LDAP_AUTH_USE_TLS = config("LDAP_AUTH_USE_TLS", default=False, cast=bool)
    LDAP_AUTH_CONNECT_TIMEOUT = config("LDAP_AUTH_CONNECT_TIMEOUT", default=3, cast=float)
    # ldap3 does struct.pack('LL', receive_timeout, 0): must be an int.
    LDAP_AUTH_RECEIVE_TIMEOUT = config("LDAP_AUTH_RECEIVE_TIMEOUT", default=5, cast=int)
    LDAP_AUTH_SEARCH_BASE = config("LDAP_AUTH_SEARCH_BASE", default="DC=example,DC=com")
    LDAP_AUTH_OBJECT_CLASS = config("LDAP_AUTH_OBJECT_CLASS", default="user")
    LDAP_AUTH_USER_FIELDS = {
        "username": "sAMAccountName",
        "first_name": "givenName",
        "last_name": "sn",
        "email": "mail",
    }
    LDAP_AUTH_SEARCH_FILTER = "(|(sAMAccountName={username})(mail={username}))"
    # Active Directory accepts the UPN format (user@domain) for the bind.
    LDAP_AUTH_FORMAT_USERNAME = "django_python3_ldap.utils.format_username_active_directory_principal"
    LDAP_AUTH_ACTIVE_DIRECTORY_DOMAIN = config("LDAP_AUTH_ACTIVE_DIRECTORY_DOMAIN", default="example.com")
    LDAP_AUTH_CONNECTION_USERNAME = config("LDAP_AUTH_CONNECTION_USERNAME", default="")
    LDAP_AUTH_CONNECTION_PASSWORD = config("LDAP_AUTH_CONNECTION_PASSWORD", default="")
    LDAP_AUTH_CLEAN_USER_DATA = "django_python3_ldap.utils.clean_user_data"

    # TLS: without it every user's directory password crosses the network.
    LDAP_AUTH_CA_FILE = config("LDAP_AUTH_CA_FILE", default="")
    LDAP_AUTH_VERIFY_CERT = config("LDAP_AUTH_VERIFY_CERT", default=True, cast=bool)
    import ssl as _ssl  # noqa: E402

    _ldap_tls = {"validate": _ssl.CERT_REQUIRED if LDAP_AUTH_VERIFY_CERT else _ssl.CERT_NONE}
    if LDAP_AUTH_CA_FILE:
        _ldap_tls["ca_certs_file"] = LDAP_AUTH_CA_FILE
    if LDAP_AUTH_USE_TLS:
        LDAP_AUTH_TLS_ARGS = _ldap_tls
    elif str(LDAP_AUTH_URL).lower().startswith("ldaps://"):
        import ldap3 as _ldap3  # noqa: E402

        LDAP_AUTH_CONNECT_ARGS = {"tls": _ldap3.Tls(**_ldap_tls)}

# --- JWT (simplejwt) -----------------------------------------------------------
JWT_SIGNING_KEY = config("JWT_SIGNING_KEY", default=SECRET_KEY)

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=5),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": JWT_SIGNING_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}
# Maximum session length: weekly reset (Monday=0 ... Sunday=6), default Friday 00:00.
JWT_SESSION_RESET_DAY = config("JWT_SESSION_RESET_DAY", default=4, cast=int)
JWT_SESSION_RESET_HOUR = config("JWT_SESSION_RESET_HOUR", default=0, cast=int)
# Window during which an already-rotated refresh returns the same pair
# (concurrent rotations: several tabs or BFF instances).
JWT_REFRESH_GRACE_SECONDS = config("JWT_REFRESH_GRACE_SECONDS", default=10, cast=int)

# --- Real browser IP (apps/core/ip_client.py) ---------------------------------
# Addresses / CIDR networks of the Next.js BFF whose X-Client-IP header is trusted.
BFF_TRUSTED_IPS = config("BFF_TRUSTED_IPS", default="127.0.0.1,::1", cast=Csv())

# --- Inter-service (Django <-> agent-service) ------------------------------------
INTERNAL_TOKEN = config("INTERNAL_TOKEN", default="")
AGENT_SERVICE_URL = config("AGENT_SERVICE_URL", default="http://127.0.0.1:8508")
# Upper bound of a chat request body (checked before DRF reads it).
CHAT_BODY_MAX_BYTES = config("CHAT_BODY_MAX_BYTES", default=5 * 1024 * 1024, cast=int)

# --- Documents -----------------------------------------------------------------
# A FOLDER, not an object store. A relative path is anchored on the repo root.
# The backend and the Celery worker MUST point at the same folder.
STORAGE_ROOT = config("STORAGE_ROOT", default="var/storage")
DOCUMENT_MAX_UPLOAD_BYTES = config("DOCUMENT_MAX_UPLOAD_BYTES", default=20 * 1024 * 1024, cast=int)
# A provisional upload (a file sent BEFORE the form that attaches it) is purged after
# this delay if nothing attached it. See apps/documents/provisional.py.
DOCUMENT_PROVISIONAL_TTL_HOURS = config("DOCUMENT_PROVISIONAL_TTL_HOURS", default=24, cast=int)
# Size of the vectors stored in `DocumentChunk.embedding` / `Document.embedding`.
# It is baked into the column type AND the HNSW index by the migration: changing it
# later means a new migration (alter the column, rebuild the index) and re-embedding
# every chunk. Pick it from your embedding model (1024 = bge-m3; OpenAI small = 1536).
EMBEDDING_DIMENSIONS = config("EMBEDDING_DIMENSIONS", default=1024, cast=int)
# Keep Django's in-memory upload limit in line with ours.
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

# --- Typesense (full-text search, optional) ----------------------------------------
# Off by default: search then falls back to the database (`apps/documents/search.py`).
TYPESENSE_ENABLED = config("TYPESENSE_ENABLED", default=False, cast=bool)
TYPESENSE_HOST = config("TYPESENSE_HOST", default="localhost")
TYPESENSE_PORT = config("TYPESENSE_PORT", default=8108, cast=int)
TYPESENSE_PROTOCOL = config("TYPESENSE_PROTOCOL", default="http")
TYPESENSE_API_KEY = config("TYPESENSE_API_KEY", default="")

# --- Mail channel: the agent answers e-mails (apps/mailbox) --------------------------
# `imap` (default: Gmail, Outlook.com, Dovecot, GreenMail...) or `ews` (Exchange, optional).
MAIL_TRANSPORT = config("MAIL_TRANSPORT", default="imap")
MAIL_POLL_SECONDS = config("MAIL_POLL_SECONDS", default=10, cast=int)
MAIL_BACKOFF_INITIAL_SECONDS = config("MAIL_BACKOFF_INITIAL_SECONDS", default=10, cast=int)
MAIL_BACKOFF_MAX_SECONDS = config("MAIL_BACKOFF_MAX_SECONDS", default=300, cast=int)

# IMAP mailbox the watcher reads.
MAIL_IMAP_HOST = config("MAIL_IMAP_HOST", default="localhost")
MAIL_IMAP_PORT = config("MAIL_IMAP_PORT", default=3143, cast=int)
MAIL_IMAP_USER = config("MAIL_IMAP_USER", default="assistant@example.com")
MAIL_IMAP_PASSWORD = config("MAIL_IMAP_PASSWORD", default="")
MAIL_IMAP_SSL = config("MAIL_IMAP_SSL", default=False, cast=bool)
MAIL_IMAP_FOLDER = config("MAIL_IMAP_FOLDER", default="INBOX")

# Answers go out through Django's e-mail backend (SMTP: EMAIL_HOST...), or through EWS.
MAIL_REPLY_ENABLED = config("MAIL_REPLY_ENABLED", default=True, cast=bool)
MAIL_REPLY_FROM = config("MAIL_REPLY_FROM", default="assistant@example.com")

# Security (see apps/mailbox/security.py). Only these domains are served or written to.
MAIL_ALLOWED_DOMAINS = config("MAIL_ALLOWED_DOMAINS", default="example.com", cast=Csv())
# Require the receiving server's proof that the sender is genuine (dkim/spf pass).
# Turn it on for a PUBLIC mailbox: a `From` header alone is trivially forged.
MAIL_REQUIRE_AUTH_RESULTS = config("MAIL_REQUIRE_AUTH_RESULTS", default=False, cast=bool)
MAIL_DAILY_QUOTA = config("MAIL_DAILY_QUOTA", default=50, cast=int)
MAIL_PROMPT_MAX_CHARS = config("MAIL_PROMPT_MAX_CHARS", default=32000, cast=int)

# `send_test_mail` delivers here (GreenMail's SMTP in docker compose).
MAIL_TEST_SMTP_HOST = config("MAIL_TEST_SMTP_HOST", default="localhost")
MAIL_TEST_SMTP_PORT = config("MAIL_TEST_SMTP_PORT", default=3025, cast=int)

# EWS (only when MAIL_TRANSPORT=ews; install with `uv sync --extra ews`).
EWS_SERVER = config("EWS_SERVER", default="")
EWS_MAILBOX = config("EWS_MAILBOX", default="")
EWS_USER = config("EWS_USER", default="")
EWS_PASSWORD = config("EWS_PASSWORD", default="")
EWS_AUTH_TYPE = config("EWS_AUTH_TYPE", default="NTLM")
EWS_VERIFY_CERT = config("EWS_VERIFY_CERT", default=True, cast=bool)
