from django.contrib import admin
from django.urls import include, path

from . import views
from .rights_views import rights_role, rights_roles
from .settings_views import LoginView, login_logo, login_preview, login_setting

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", LoginView.as_view(), name="login"),           # texts / colours / logo: Settings > Login Page
    path("login-logo/", login_logo, name="login_logo"),
    path("", include("django.contrib.auth.urls")),               # logout, password change (local users)
    path("", views.dashboard, name="dashboard"),
    path("soon/", views.coming_soon, name="coming_soon"),
    path("erp/employees/", views.erp_employees, name="erp_employees"),
    path("erp/suppliers/", views.erp_suppliers, name="erp_suppliers"),
    path("users/", views.users, name="users"),
    path("users/<int:pk>/", views.user_roles, name="user_roles"),
    path("rights/", rights_roles, name="rights_roles"),
    path("rights/<int:pk>/", rights_role, name="rights_role"),
    path("settings/login/", login_setting, name="login_setting"),
    path("settings/login/preview/", login_preview, name="login_preview"),
    path("", include("engine.urls")),                            # entry / setup screens
    path("", include("pos.urls")),                               # POS pages
]
