"""Administration > Settings > Application Settings: what kind of shop the POS runs (General / Tiles) and the
software's own names. Kept in the database (core_app_setting)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from core import site_settings
from pos import shop

from .accounts_views import _need


@login_required
def app_settings(request):
    _need(request, "page:app_settings", "view")
    if request.method == "POST":
        _need(request, "page:app_settings", "edit")
        shop.save(request.POST)
        for key, *_ in site_settings.APP_NAME_FIELDS:
            site_settings.save(key, request.POST.get(key, "").strip())
        try:                                   # the sales / purchase pages follow the new shop type at once
            from pos import sales_settings as SS
            SS.apply(force=True)
        except Exception:
            pass
        messages.success(request, "Application settings saved.")
        return redirect("app_settings")
    names = site_settings.get_many(site_settings.APP_NAME_FIELDS)
    return render(request, "settings/app_settings.html", {
        "shop": shop.settings(), "shop_types": shop.SHOP_TYPES,
        "names": [(k, label, names.get(k, "")) for k, label, _, _ in site_settings.APP_NAME_FIELDS]})
