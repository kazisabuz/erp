"""
Django settings of the POS (point of sale + small accounting).
One database "pos": users, employees, suppliers, POS and accounts are all kept here.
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
    "hr",          # employees, designations, suppliers
    "engine",      # screen engine (entry / setup screens)
    "pos",         # the POS itself (screens come from the Oracle POS forms)
    # --- accounts (taken from simplesales) ---
    "rest_framework",
    "crispy_forms",
    "crispy_bootstrap4",
    "appauth",     # branch (one: 100 Head Office), user settings, report tables
    "sales",       # customers (+ stock value history read by the balance sheet)
    "finance",     # accounts: ledgers, transactions, vouchers, reports
    "apifinance",  # the lists the accounts pages load
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "appauth.manage_session.AppSessionMiddleware",    # session values the accounts pages read (branch, user)
    "core.branch.BranchGuardMiddleware",              # a normal user's accounts pages stay in their branch
    "pos.sales_settings.SalesFieldsMiddleware",       # fields hidden on the sales pages (Sales & Print Settings)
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
}

# --- login: POS users and their passwords (Administration > Users) ---------------------------------
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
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
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# accounts pages (simplesales): crispy forms + REST lists
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap4"
CRISPY_TEMPLATE_PACK = "bootstrap4"
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

USE_X_FORWARDED_FOR = env("USE_X_FORWARDED_FOR", "0") == "1"
