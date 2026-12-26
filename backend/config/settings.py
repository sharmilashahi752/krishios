"""Django settings for KrishiOS.

Configuration comes from environment variables (see ../.env.example).
If POSTGRES_DB is not set, a local SQLite file is used so the project
can run with zero setup during development.
"""
import os
from datetime import timedelta
from pathlib import Path

from corsheaders.defaults import default_headers
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# Read backend/.env if it exists (simple KEY=VALUE lines; real env vars win).
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    for _line in _env_file.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).lower() in {"1", "true", "yes", "on"}


DEBUG = env_bool("DJANGO_DEBUG", True)
DEV_KEY = "dev-only-insecure-key-change-me-before-deploying"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", DEV_KEY)
if not DEBUG and (SECRET_KEY in (DEV_KEY, "change-me-to-a-long-random-string") or len(SECRET_KEY) < 40):
    # Sign-ins are signed with this key: with a known one, anybody could sign in as anybody.
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY to a random string of 40 characters or more.")
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "accounts",
    "farms",
    "crops",
    "planner",
    "diary",
    "analytics",
    "vision",
    "copilot",
    "weather",
    "advisor",
    "billing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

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

WSGI_APPLICATION = "config.wsgi.application"

if os.environ.get("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["POSTGRES_DB"],
            "USER": os.environ.get("POSTGRES_USER", "postgres"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
            # Each gunicorn thread keeps its connection: with 100 people at once this was about four times faster.
            "CONN_MAX_AGE": int(os.environ.get("POSTGRES_CONN_MAX_AGE", "60")),
            "CONN_HEALTH_CHECKS": True,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.environ.get("SQLITE_PATH") or BASE_DIR / "db.sqlite3",  # screen tests use their own copy
            # Two people saving at the same moment wait for each other instead of failing.
            "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
        }
    }

AUTHENTICATION_BACKENDS = ["accounts.signin_limit.LimitedBackend"]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kathmandu"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
# See accounts/backup.py. Holds every farm's data, so never inside a folder that the web server shows.
BACKUP_DIR = Path(os.environ.get("BACKUP_DIR") or BASE_DIR / "backups")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": ["farms.filters.TenantFilterBackend"],
    # See config/throttles.py. An address can be a whole village behind one router, so not too low.
    "DEFAULT_THROTTLE_RATES": {
        "login": os.environ.get("THROTTLE_LOGIN", "30/min"),
        "signup": os.environ.get("THROTTLE_SIGNUP", "20/hour"),
        "report": "10/min",
        "public": "60/min",
        "sensor": "300/min",  # many farms can share one address of the phone company
        "ai": os.environ.get("THROTTLE_AI", "20/min"),
    },
    # How many proxies stand in front of Django; without it a caller could invent their address.
    "NUM_PROXIES": int(os.environ.get("NUM_PROXIES", "0")),
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),  # in a cookie, see accounts/session.py
    "CHECK_REVOKE_TOKEN": True,  # changing the password signs out every other device
}

CORS_ALLOW_HEADERS = (*default_headers, "idempotency-key")
CORS_ALLOW_CREDENTIALS = True  # the sign-in cookie, when the website is on another port
CORS_ALLOWED_ORIGINS = os.environ.get(
    "CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
).split(",")

# Uploads (leaf photos, knowledge documents)
DATA_UPLOAD_MAX_MEMORY_SIZE = 25 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# --- Krishi Copilot (Gemini + RAG) ------------------------------------------
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")
# Used when the main model is overloaded or out of quota. Set it empty to turn the backup off.
GEMINI_FALLBACK_MODEL = os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite")
GEMINI_EMBED_MODEL = os.environ.get("GEMINI_EMBED_MODEL", "gemini-embedding-001")
# pgvector is used when running on PostgreSQL with the extension installed.
USE_PGVECTOR = bool(os.environ.get("POSTGRES_DB")) and env_bool("USE_PGVECTOR", True)

# --- Weather (Open-Meteo) ---------------------------------------------------
# The free address needs no key but is for non-commercial use only.
WEATHER_API_URL = os.environ.get("WEATHER_API_URL", "https://api.open-meteo.com/v1/forecast")

# --- Market prices (Kalimati) -----------------------------------------------
MARKET_PRICE_URL = os.environ.get("MARKET_PRICE_URL", "https://kalimatimarket.gov.np/api/daily-prices/en")

# Show saved prices and forecasts at once and fetch new ones meanwhile. The tests wait instead.
FETCH_IN_BACKGROUND = True

# Alerts on phones (advisor/push.py). Apple asks for a contact: "mailto:..." or the https address of the site.
PUSH_CONTACT = os.environ.get("PUSH_CONTACT", "")

# --- Krishi Vision (PyTorch disease model) ----------------------------------
VISION_MODEL_DIR = BASE_DIR / "ml_models"
VISION_CONFIDENCE_THRESHOLD = float(os.environ.get("VISION_CONFIDENCE_THRESHOLD", "0.70"))
VISION_MIN_MARGIN = float(os.environ.get("VISION_MIN_MARGIN", "0.15"))

# In development, accept the frontend on any localhost port (Next picks 3001, 3100… when 3000 is busy).
if DEBUG:
    CORS_ALLOWED_ORIGIN_REGEXES = [r"^http://(localhost|127\.0\.0\.1):\d+$"]

# --- Online (DJANGO_DEBUG=false) ----------------------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]  # checked from inside the server, without HTTPS
    SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", "3600"))
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    CSRF_TRUSTED_ORIGINS = [o for o in CORS_ALLOWED_ORIGINS if o.startswith("https://")]
    # The site's own pages use the JSON API; the browsable one is for development.
    REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] = ["rest_framework.renderers.JSONRenderer"]
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")  # styles of the /admin/ pages

# Several server processes must share the counters above and the saved forecasts.
if os.environ.get("REDIS_URL"):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": os.environ["REDIS_URL"]}}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"line": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "line"},
                 "problems": {"class": "accounts.problem_log.ProblemLog", "level": "ERROR"}},
    "root": {"handlers": ["console", "problems"], "level": os.environ.get("LOG_LEVEL", "WARNING")},
}
