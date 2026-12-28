from django.contrib import admin
from django.urls import include, path

from . import accounts_views, views
from .rights_views import rights_role, rights_roles
from . import app_settings_views
from .settings_views import LoginView, login_logo, login_preview, login_setting

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", LoginView.as_view(), name="login"),           # texts / colours / logo: Settings > Login Page
    path("login-logo/", login_logo, name="login_logo"),
    path("", include("django.contrib.auth.urls")),               # logout, password change (local users)
    path("", views.dashboard, name="dashboard"),
    path("soon/", views.coming_soon, name="coming_soon"),
    path("branch/switch/", views.switch_branch, name="switch_branch"),
    path("users/", views.users, name="users"),
    path("users/new/", views.user_edit, name="user_new"),
    path("users/<int:pk>/", views.user_edit, name="user_roles"),
    path("rights/", rights_roles, name="rights_roles"),
    path("rights/<int:pk>/", rights_role, name="rights_role"),
    path("settings/login/", login_setting, name="login_setting"),
    path("settings/application/", app_settings_views.app_settings, name="app_settings"),
    path("settings/login/preview/", login_preview, name="login_preview"),
    path("", include("engine.urls")),                            # entry / setup screens
    path("", include("pos.urls")),                               # POS pages
    path("accounts/settings/", accounts_views.accounts_settings, name="accounts_settings"),
    path("accounts/parties/", accounts_views.party_accounts, name="party_accounts"),
    path("", include("appauth.urls")),                           # accounts: report submit, choice lists
    path("", include("finance.urls")),                           # accounts pages (finance-*)
    path("", include("apifinance.urls")),                        # accounts lists (apifinance-*)
]
