"""User rights: Role (auth group) x menu item x View / Add / Edit / Delete.

Every menu item has a right KEY:
    screen:<screen key>   the entry / setup screens (engine/screens.py), all their URLs (list, new, edit, grid, delete)
    report:<report key>   a report (View only)
    page:<name>           the hand-made pages (PAGE_FAMILY), e.g. page:users, page:rights
A user's rights = the union of the rights of their roles. Superusers may do everything.

Checking is OFF until Administration > Users > Roles & Rights > "Rights checking: ON" (AppSetting RIGHTS_ON = Y),
so installing this changes nothing. With it on:
  - the menu shows only items the user may View;
  - RightsMiddleware refuses a page without View, a POST without Add (new) / Edit (change, run) / Delete;
  - the grid screens check each row: new rows need Add, changed rows Edit, ticked rows Delete.
URLs that belong to no menu item (dashboard, login, leave pages, lookups of no screen) are open to every user.
"""
from django.core.exceptions import PermissionDenied
from django.urls import Resolver404, resolve

ACTIONS = ("view", "add", "edit", "delete")

# hand-made pages: URL name -> right key
PAGE_FAMILY = {
    # hand-made pages of the POS: URL name -> right key (add the POS pages here as they are made)
    "users": "users", "user_roles": "users", "user_new": "users",
    "rights_roles": "rights", "rights_role": "rights",
    "login_setting": "login_setting", "login_preview": "login_setting",
    "accounts_settings": "accounts_settings", "party_accounts": "party_accounts", "app_settings": "app_settings", "data_import": "data_import",
    "data_import_template": "data_import", "data_import_run": "data_import", "data_import_delete": "data_import",
    "quick_sale": "quick_sale", "quick_find": "quick_sale", "quick_customers": "quick_sale", "quick_save": "quick_sale",
    "sales_list": "sales_list", "sales_settings": "sales_settings",
}

# --- accounts pages (simplesales finance): URL names "finance-<page>-<action>" ----------------------------
# The right of a finance URL is the right of its menu page (key page:finance-<page>), e.g.
# finance-ledger-insert / -edit belong to finance-ledger-create (Chart of Accounts).
# Choice lists, lookups and the apifinance lists are open (they only feed the pages).
FIN_SUFFIX_ACTION = [
    ("-print-view", "view"), ("-createlist", "view"), ("-create", "view"), ("-insert", "add"), ("-traninsert", "add"),
    ("-edit", "edit"), ("-post", "add"), ("-approve", "edit"), ("-accept", "edit"), ("-auth", "edit"),
    ("-reject", "edit"), ("-cancel", "delete"), ("-delete-all", "delete"), ("-delete", "delete"),
    ("-submit", "view"), ("-view", "view"),
]
# finance URL stems that share one menu page
FIN_STEM_PAGE = {
    "finance-ledger": "finance-ledger-create",
    "finance-transaction": "finance-ledger-transaction",          # post a ledger / account transaction
    "finance-transaction-query": "finance-transaction-query",
    "finance-transaction-authlist": "finance-transaction-authlist",
    "finance-transaction-voucherlist": "finance-transaction-voucherlist",
    "finance-telbaltrf": "finance-telbaltrf-view",
    "finance-ibrorg": "finance-ibrorg-transaction",
    "finance-ibrtran": "finance-ibrtran-list",
}
FIN_OPEN_PARTS = ("-choice-", "-api", "-byacnumber", "-details-list", "-actran-details")


# finance URLs whose page is not found from the name
FIN_EXACT = {
    "finance-transaction-post": (None, None),          # posts of the Ledger and the Account Transaction pages
    "finance-transaction-approve": ("finance-transaction-authlist", "edit"),
    "finance-transaction-reject": ("finance-transaction-authlist", "edit"),
    "finance-transaction-cancel": ("finance-transaction-query", "delete"),
    "finance-telbaltrf-accept": ("finance-telbaltrf-authlist", "edit"),
    "finance-telbaltrf-reject": ("finance-telbaltrf-authlist", "edit"),
    "finance-report-account-statement-print-view": ("finance-accounts-statement", "view"),
    "finance-report-coa-print-view": ("finance-ledger-create", "view"),
    "finance-report-voucher-print-view": (None, None),  # voucher print after posting / from the lists
}


def finance_key(url_name):
    """(right key, action) of a finance-* URL; (None, None) = open to every user.
    Finance pages that are in no menu (inter-branch pages: one branch) get page:finance-other (superusers)."""
    if any(p in url_name for p in FIN_OPEN_PARTS):
        return None, None
    if url_name in FIN_EXACT:
        page, act = FIN_EXACT[url_name]
        return (f"page:{page}" if page else None), act
    from pos_web import menu
    pages = menu.finance_pages()
    if url_name in pages:
        return f"page:{url_name}", "view"
    for suf, act in FIN_SUFFIX_ACTION:
        if url_name.endswith(suf):
            stem = url_name[: -len(suf)]
            for cand in (stem + "-createlist", stem + "-create", stem, stem + "-view", stem + "-list",
                         FIN_STEM_PAGE.get(stem, "")):
                if cand in pages:
                    return f"page:{cand}", act
            break
    return "page:finance-other", "view"
    from pos_web import menu
    pages = menu.finance_pages()
    if url_name in pages:
        return f"page:{url_name}", "view"
    for suf, act in FIN_SUFFIX_ACTION:
        if url_name.endswith(suf):
            stem = url_name[: -len(suf)]
            for cand in (stem + "-createlist", stem + "-create", stem, stem + "-view", stem + "-list",
                         FIN_STEM_PAGE.get(stem, "")):
                if cand in pages:
                    return f"page:{cand}", act
            if stem.startswith("finance-report-"):           # print views of a report
                return (f"page:{stem}", "view") if stem in pages else (None, None)
            break
    if url_name in ("finance-transaction-post", "finance-transaction-approve", "finance-transaction-reject"):
        return ("page:finance-ledger-transaction", "add") if url_name.endswith("post") else \
               ("page:finance-transaction-authlist", "edit")
    return None, None
# which columns a key offers (others are shown greyed)
PROCESS_PAGES = {"rights", "login_setting", "users", "accounts_settings", "app_settings", "data_import"}
VIEW_ONLY_PAGES = set()
SCREEN_URLS = {"screen_list", "screen_new", "screen_grid", "screen_edit", "screen_delete", "screen_action", "screen_fill", "screen_scan", "screen_line_fill"}


def key_for(url_name, args=(), kwargs=None):
    """right key of a URL (name without namespace), None = open to everyone"""
    kwargs = kwargs or {}
    if url_name in SCREEN_URLS:
        k = kwargs.get("key") or (args[0] if args else None)
        if not k:
            return None
        try:                     # a drill-down screen (lines of a record) has the right of its top screen
            from engine import screens as S
            s, seen = S.get(k), set()
            while s is not None and s.parent and s.key not in seen:
                seen.add(s.key)
                k = s.parent[0]
                s = S.get(k)
        except Exception:
            pass
        return f"screen:{k}"
    if url_name == "report":
        k = kwargs.get("key") or kwargs.get("name") or (args[0] if args else None)
        return f"report:{k}" if k else None
    fam = PAGE_FAMILY.get(url_name)
    if fam:
        return f"page:{fam}"
    if url_name.startswith("finance-"):
        return finance_key(url_name)[0]
    return None


def key_for_target(target):
    """right key of a menu target 'url:engine:screen_grid|pos_item'"""
    if not target or not target.startswith("url:"):
        return None
    name, _, arg = target[4:].partition("|")
    arg = arg.split("?", 1)[0]                 # a query string (?type=BIL) does not change the right
    return key_for(name.split(":")[-1], [arg] if arg else [])


def columns(key):
    """the actions a key offers"""
    if not key:
        return ()
    if key.startswith(("report:", "page:finance-report-")) or (key.startswith("page:") and key[5:] in VIEW_ONLY_PAGES):
        return ("view",)
    if key.startswith("page:") and key[5:] in PROCESS_PAGES:
        return ("view", "edit")
    return ACTIONS


# ------------------------------------------------------------------ settings / lookups

def is_on():
    from .models import AppSetting
    try:
        return AppSetting.objects.filter(key="RIGHTS_ON", value="Y").exists()
    except Exception:            # table not made yet (before migrate)
        return False


def set_on(on):
    from .models import AppSetting
    AppSetting.objects.update_or_create(key="RIGHTS_ON", defaults={"value": "Y" if on else "N"})


def user_rights(user):
    """{key: {actions}} of the user's roles (cached on the user object for the request)"""
    if hasattr(user, "_rights_cache"):
        return user._rights_cache
    from .models import RoleRight
    out = {}
    rows = RoleRight.objects.filter(group__user=user).values_list("key", "can_view", "can_add", "can_edit", "can_delete")
    for key, v, a, e, d in rows:
        s = out.setdefault(key, set())
        for flag, act in ((v, "view"), (a, "add"), (e, "edit"), (d, "delete")):
            if flag:
                s.add(act)
    user._rights_cache = out
    return out


def allowed(user, key, action="view"):
    """may this user do <action> on <key>? (always True while checking is off, and for superusers)"""
    if key is None or not getattr(user, "is_authenticated", False):
        return key is None
    if user.is_superuser or not checking(user):
        return True
    acts = user_rights(user).get(key, set())
    if action == "view":
        return bool(acts)       # any right on the item includes seeing it
    return action in acts


def checking(user=None):
    """is rights checking on (cached on the user for the request)"""
    if user is not None:
        if not hasattr(user, "_rights_on"):
            user._rights_on = is_on()
        return user._rights_on
    return is_on()


def need(user, key, action):
    if not allowed(user, key, action):
        raise PermissionDenied(f"No {action} right for this screen.")


def perm_or_right(perm):
    """decorator for views that used permission_required: with rights checking on the middleware has
    checked the right already, with it off the old Django permission is needed"""
    from functools import wraps

    def deco(fn):
        @wraps(fn)
        def inner(request, *a, **kw):
            if not request.user.is_superuser and not checking(request.user) and not request.user.has_perm(perm):
                raise PermissionDenied
            return fn(request, *a, **kw)
        return inner
    return deco


def staff_or_right(user, perm, key, action="edit"):
    """for the HRM process pages: right when checking is on, else the old permission test"""
    if user.is_superuser:
        return True
    if checking(user):
        return allowed(user, key, action)
    return user.has_perm(perm) or user.is_staff


# ------------------------------------------------------------------ the request check

def action_for(request, url_name):
    if url_name.startswith("finance-"):
        act = finance_key(url_name)[1] or "view"
        return "view" if act == "view" or (request.method in ("GET", "HEAD", "OPTIONS") and act in ("view", "add")) \
            else act
    if url_name in ("party_accounts", "quick_save") and request.method == "POST":
        return "add"
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return "view"
    if url_name.endswith("_delete") or url_name == "screen_delete":
        return "delete"
    if url_name in ("screen_new",) or url_name.endswith("_new"):
        return "add"
    if url_name == "screen_grid":
        return None              # mixed: the grid view checks each row
    if url_name == "screen_edit":
        # screen_new and screen_edit share a view; a POST without pk is a new record
        return "add" if not (request.resolver_match and request.resolver_match.kwargs.get("pk")) else "edit"
    return "edit"


class RightsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, args, kwargs):
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated or user.is_superuser or not checking(user):
            return None
        try:
            match = request.resolver_match or resolve(request.path_info)
        except Resolver404:
            return None
        name = match.url_name or ""
        key = key_for(name, match.args, match.kwargs)
        if key is None:
            return None
        act = action_for(request, name)
        if act is None:            # grid POST: at least one change right; rows are checked in the view
            if not any(allowed(user, key, a) for a in ("add", "edit", "delete")):
                raise PermissionDenied
            return None
        if not allowed(user, key, act):
            raise PermissionDenied
        return None


def filter_menu(tree, user):
    """drop menu items the user may not View (and empty sub-menus)"""
    if user.is_superuser or not checking(user):
        return tree
    out = []
    for it in tree:
        if it.get("children") is not None:
            kids = filter_menu(it["children"], user)
            if kids:
                out.append({**it, "children": kids})
        elif it.get("key") is None or allowed(user, it["key"], "view"):
            out.append(it)
    return out
