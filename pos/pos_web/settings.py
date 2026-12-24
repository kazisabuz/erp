"""
Django settings of the POS (point of sale + small accounting).
Own database "pos"; users, employees and suppliers are read live from the spinning mills ERP database
("erp" connection, read-only - see erp/ and pos_web/db_router.py).
Secrets and DB details come from the .env file - never hard-code them.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
except ImportError:
    pass

SECRET_KEY = env("DJANGO_SECRET_KEY", "change-me-in-.env")
DEBUG = env("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "core",        # rights, settings, audit, login page
    "erp",         # read-only link to the ERP: users, employees, suppliers
    "engine",      # screen engine (entry / setup screens)
    "pos",         # the POS itself (screens come from the Oracle POS forms)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "erp.auth.ErpUserCheckMiddleware",                # a user blocked in the ERP is signed out here too
    "core.audit.AuditMiddleware",                     # created_on / created_by / ip_address of new rows
    "core.rights.RightsMiddleware",                   # Roles & Rights
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "pos_web.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "pos_web.context_processors.app_context",
    ]},
}]
WSGI_APPLICATION = "pos_web.wsgi.application"

# --- databases ------------------------------------------------------------------------------
DATABASES = {
    # the POS's own data
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("PG_DB", "pos"),
        "USER": env("PG_USER", "pos"),
        "PASSWORD": env("PG_PASSWORD", ""),
        "HOST": env("PG_HOST", "localhost"),
        "PORT": env("PG_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    },
    # the spinning mills ERP: read only (users, employees, suppliers)
    "erp": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("ERP_DB", "erp"),
        "USER": env("ERP_USER", "pos_reader"),
        "PASSWORD": env("ERP_PASSWORD", ""),
        "HOST": env("ERP_HOST", "localhost"),
        "PORT": env("ERP_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "OPTIONS": {"options": "-c default_transaction_read_only=on"},   # never writes to the ERP
        "TEST": {"MIRROR": "default"},
    },
}
DATABASE_ROUTERS = ["pos_web.db_router.ErpRouter"]

# --- login: the ERP's users and passwords; a local superuser (createsuperuser) still works -----------
AUTHENTICATION_BACKENDS = [
    "erp.auth.ErpBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

ORACLE_SOURCE = {
    "dsn": env("ORACLE_DSN", ""),
    "user": env("ORACLE_USER", ""),
    "password": env("ORACLE_PASSWORD", ""),
    "client_lib_dir": env("ORACLE_CLIENT_LIB", ""),
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Dhaka"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]          # Looper theme: copied from D:\erp\static by setup.bat
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

APPLICATION_TITLE = env("APPLICATION_TITLE", "MCTM POS")
APPLICATION_SHORT_TITLE = env("APPLICATION_SHORT_TITLE", "POS")
COMPANY_NAME = env("COMPANY_NAME", "Mosharaf Composite Textile Mills Ltd.")
USE_X_FORWARDED_FOR = env("USE_X_FORWARDED_FOR", "0") == "1"
