"""The POS menu. A target is "url:<url name>|<argument>" (reverse), a plain path, or None (= not made yet:
"coming soon" page with the Oracle form name). The Oracle POS menu is added here when its forms are converted.
Every item gets a right key (core/rights.py) for Roles & Rights."""

# ---- the POS (filled from the Oracle POS forms)
POS = [
    ("Sales", [
        ("Sale (POS screen)", None, ""),
        ("Sales Return", None, ""),
    ], ""),
    ("Purchase", [
        ("Purchase Entry", None, ""),
    ], ""),
    ("Setup", [
        ("Items", None, ""),
    ], ""),
    ("Reports", [
        ("Daily Sales", None, ""),
    ], ""),
]

ACCOUNTS = [
    ("Vouchers", None, ""),
    ("Cash Book", None, ""),
    ("Ledger", None, ""),
]

# from the spinning mills ERP (read only)
FROM_ERP = [
    ("Employees", "url:erp_employees", ""),
    ("Suppliers", "url:erp_suppliers", ""),
]

MENU = [
    ("POS", "fas fa-cash-register", POS),
    ("Accounts", "fas fa-book", ACCOUNTS),
    ("From ERP", "fas fa-link", FROM_ERP),
]

ADMINISTRATION = [
    ("Users", "fas fa-user-shield", [
        ("Users", "url:users", ""),
        ("Roles & Rights", "url:rights_roles", ""),
    ]),
    ("Settings", "fas fa-cog", [
        ("Login Page", "url:login_setting", ""),
    ]),
]


def _resolve(target, label, oracle):
    from urllib.parse import urlencode

    from django.urls import NoReverseMatch, reverse
    if target is None:
        return reverse("coming_soon") + "?" + urlencode({"t": label, "f": oracle}), True
    if target.startswith("url:"):
        name, _, arg = target[4:].partition("|")
        try:
            return reverse(name, args=[arg] if arg else None), False
        except NoReverseMatch:
            return reverse("coming_soon") + "?" + urlencode({"t": label, "f": oracle}), True
    return target, False


def build(items):
    out = []
    for label, target, oracle in items:
        if isinstance(target, list):
            out.append({"label": label, "children": build(target)})
        else:
            url, soon = _resolve(target, label, oracle)
            from core.rights import key_for_target
            out.append({"label": label, "url": url, "soon": soon, "oracle": oracle, "key": key_for_target(target)})
    return out


_CACHE = {}


def _cached(name, sections):
    """the menu is the same for every page: built once (URLs, right keys), a fresh copy per request
    (the copy gets the 'you are here' marks)"""
    import copy
    if name not in _CACHE:
        _CACHE[name] = [{"label": label, "icon": icon, "children": build(items)} for label, icon, items in sections]
    return copy.deepcopy(_CACHE[name])


def menu_tree():
    return _cached("menu", MENU)


def admin_menu_tree():
    return _cached("admin", ADMINISTRATION)
