"""Branch-wise work. Branches are kept in the Branch Entry page (pos Center table). The branch code (101, 102 ...;
100 = Head Office) is also the branch of the accounts (appauth Branch), so each branch keeps its own books.

- A normal user works in the branch of their employee (Employees Entry > Branch): new entries go to that branch,
  and they see only that branch's entries, customers and reports. A user with no branch sees nothing.
- An administrator (superuser) sees every branch. The branch box at the top lets them look at one branch
  ("All branches" = everything); new entries go to the chosen branch, else to their own employee's branch.
"""
import datetime

from core.audit import _request

HEAD_OFFICE = 100
NONE = "-"                       # a normal user with no center: matches no record

# models that belong to a center: app label.model -> field holding the center code
SCOPED = {
    "pos.invoice": "center_code", "pos.emireceive": "center_code", "pos.deposit": "center_code",
    "pos.booktran": "center_code", "pos.cashtran": "center_code", "pos.salaryadvance": "center_code",
    "pos.salarysheet": "center_code", "sales.clients": "center_code",
    "pos.customerinvoiceformat": "customer__center_code",
}


def request():
    return _request.get()


def is_admin(user):
    return bool(user is not None and user.is_authenticated and user.is_superuser)


def own_center(user):
    try:
        from hr.models import user_center
        return user_center(user) or ""
    except Exception:
        return ""


def view_center(req=None):
    """the center whose records are shown: '' = all (administrator), '-' = none"""
    req = req or request()
    if req is None or not getattr(req, "user", None) or not req.user.is_authenticated:
        return ""
    if is_admin(req.user):
        return admin_center(req)
    return own_center(req.user) or NONE


def admin_center(req):
    """the branch an administrator picked at the top ('' = all); a code that no longer exists is dropped"""
    code = req.session.get("pos_center", "")
    if code and getattr(req, "_pos_center_ok", None) != code:
        from pos.models import Center
        if not Center.objects.filter(center_code=code).exists():
            req.session["pos_center"] = code = ""
        req._pos_center_ok = code
    return code


def entry_center(req=None):
    """the center of a new entry"""
    req = req or request()
    if req is None or not getattr(req, "user", None) or not req.user.is_authenticated:
        return ""
    if is_admin(req.user):
        return admin_center(req) or own_center(req.user)
    return own_center(req.user)


def can_see(center_code, req=None):
    v = view_center(req)
    return v == "" or (v != NONE and str(center_code or "") == v)


# rows of these models without a branch (center '0' / empty) are shared by all branches
SHARED_WHEN_UNSET = {"sales.clients"}


def scope_field(model):
    return SCOPED.get(model._meta.label_lower)


def scope(qs, req=None):
    """a queryset of a center-owned model, cut to the centers the user may see"""
    field = scope_field(qs.model)
    if not field:
        return qs
    v = view_center(req)
    if v == "":
        return qs
    if qs.model._meta.label_lower in SHARED_WHEN_UNSET:      # e.g. a customer with no branch: every branch sees it
        from django.db.models import Q
        return qs.filter(Q(**{field: v}) | Q(**{f"{field}__in": ("", "0")}) | Q(**{f"{field}__isnull": True}))
    return qs.filter(**{field: v})


# ------------------------------------------------------------------ centers as accounts branches

def branch_code(center_code):
    """accounts branch of a center (head office 100 when there is no center)"""
    if not center_code or center_code == NONE:
        return HEAD_OFFICE
    from pos.models import Center
    c = Center.objects.filter(center_code=center_code).first()
    if c is None:
        return HEAD_OFFICE
    return c.branch_code or ensure_branch(c)


def ensure_branch(center, app_user="SYSTEM"):
    """give the center its accounts branch (made when missing) and the cash / bank ledgers there"""
    from django.db.models import Max

    from appauth.models import Branch
    from pos.models import Center
    code = center.branch_code
    taken = set(Center.objects.exclude(pk=center.pk).exclude(branch_code=None).values_list("branch_code", flat=True))
    n = int(center.center_code) if str(center.center_code).isdigit() else 0
    if n >= HEAD_OFFICE and n not in taken:
        want = n                                  # branch code 101 = accounts branch 101 (100 = head office)
    elif code:
        want = code
    else:                                         # an old center no. (1, 2 ...): 100 + no.
        want = HEAD_OFFICE + n if n else 0
        if not want or want in taken or want == HEAD_OFFICE:
            want = max([HEAD_OFFICE, Branch.objects.aggregate(m=Max("branch_code"))["m"] or 0, *taken]) + 1
    if want != code:
        Center.objects.filter(pk=center.pk).update(branch_code=want)
        center.branch_code = code = want
    br = Branch.objects.filter(branch_code=code).first()
    if br is None:
        br = Branch.objects.create(branch_code=code, branch_name=center.center_name[:200],
                                   opening_date=center.opened_on or datetime.date.today(),
                                   branch_address=(center.address or "")[:500], manager_phone=(center.phone1 or "")[:200],
                                   app_user_id=app_user)
    elif br.branch_name != center.center_name:
        Branch.objects.filter(pk=br.pk).update(branch_name=center.center_name[:200])
    cash_bank_ledgers(br, app_user)
    return code


def cash_bank_ledgers(br, app_user="SYSTEM"):
    """the head office's cash & bank ledgers (and the payment types' ledgers) also listed for this branch"""
    try:
        from finance.models import Application_Settings, Cash_And_Bank_Ledger, General_Ledger

        from pos.models import PaymentType
        codes = set(Cash_And_Bank_Ledger.objects.filter(branch_code_id=HEAD_OFFICE).values_list("gl_code_id", flat=True))
        codes |= {g for g in PaymentType.objects.exclude(gl_code="").values_list("gl_code", flat=True)}
        cash = Application_Settings.objects.values_list("cash_gl_code", flat=True).first()
        if cash:
            codes.add(cash)
        have = set(Cash_And_Bank_Ledger.objects.filter(branch_code=br).values_list("gl_code_id", flat=True))
        for led in General_Ledger.objects.filter(gl_code__in=codes - have):
            Cash_And_Bank_Ledger.objects.create(gl_code=led, branch_code=br, app_user_id=app_user)
    except Exception:
        pass


def ensure_all_branches(app_user="SYSTEM"):
    """one branch list: every Branch Entry branch is an accounts branch with the same code and name, and every
    accounts branch (Head Office 100 included) is in Branch Entry"""
    from appauth.manage_session import head_office
    from appauth.models import Branch
    from pos.models import Center
    head_office()
    for br in Branch.objects.order_by("branch_code"):
        if not Center.objects.filter(branch_code=br.branch_code).exists() and \
                not Center.objects.filter(center_code=str(br.branch_code)).exists():
            Center.objects.create(center_code=str(br.branch_code), center_name=br.branch_name[:100],
                                  address=(br.branch_address or "")[:200], opened_on=br.opening_date,
                                  phone1=(br.manager_phone or "")[:30], branch_code=br.branch_code)
    return [(c.center_code, c.center_name, ensure_branch(c, app_user)) for c in Center.objects.order_by("center_code")]


def branch_choices(req=None):
    """centers the user may pick: all for an administrator, only their own otherwise"""
    from pos.models import Center
    req = req or request()
    qs = Center.objects.order_by("center_code")
    if not (req is not None and is_admin(req.user)):
        qs = qs.filter(center_code=view_center(req))
    return [(c.center_code, f"{c.center_name} ({c.center_code})") for c in qs]


def label(code):
    """'Branch name (code)' of a branch code"""
    from pos.models import Center
    if not code:
        return ""
    n = Center.objects.filter(center_code=code).values_list("center_name", flat=True).first()
    return f"{n} ({code})" if n else str(code)


# ------------------------------------------------------------------ old center numbers -> branch codes

CODE_COLUMNS = [("pos", "Invoice", "center_code"), ("pos", "Invoice", "to_center"), ("pos", "EmiReceive", "center_code"),
                ("pos", "Deposit", "center_code"), ("pos", "BookTran", "center_code"), ("pos", "CashTran", "center_code"),
                ("pos", "SalaryAdvance", "center_code"), ("pos", "SalarySheet", "center_code"),
                ("sales", "Clients", "center_code"), ("hr", "Employee", "center_code")]


def renumber(apply=False):
    """give every branch whose code is an old center no. (1, 2 ...) its branch code (101, 102 ...) everywhere"""
    from django.apps import apps
    from django.db import transaction

    from pos.models import Center
    out = []
    for c in Center.objects.order_by("center_code"):
        br = c.branch_code or ensure_branch(c)
        new = str(br)
        if c.center_code == new:
            continue
        if Center.objects.filter(center_code=new).exclude(pk=c.pk).exists():
            out.append(f"{c.center_name}: code {new} is already used by another branch - left as {c.center_code}")
            continue
        counts = []
        with transaction.atomic():
            for app, model, col in CODE_COLUMNS:
                m = apps.get_model(app, model)
                qs = m.objects.filter(**{col: c.center_code})
                k = qs.count()
                if k:
                    counts.append(f"{model}.{col} {k}")
                    if apply:
                        qs.update(**{col: new})
            if apply:
                Center.objects.filter(pk=c.pk).update(center_code=new)
        out.append(f"{c.center_name}: {c.center_code} -> {new}" + (f" ({', '.join(counts)})" if counts else ""))
    return out


# ------------------------------------------------------------------ accounts pages: a normal user stays in their branch

BRANCH_PARAMS = ("branch_code", "org_branch_code", "p_branch_code")


class BranchGuardMiddleware:
    """For a normal user every branch value sent to the accounts pages and lists (report boxes, API filters) is
    replaced by the user's own branch, and is added where it is missing, so another branch can not be asked
    for. Administrators are not changed."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, req):
        user = getattr(req, "user", None)
        if user is not None and user.is_authenticated and not is_admin(user):
            own = str(req.session.get("branch_code") or HEAD_OFFICE)
            path = req.path.lstrip("/")
            accounts = path.startswith(("finance", "apifinance", "appauth"))
            for attr in ("GET", "POST"):
                qd = getattr(req, attr)
                keys = [k for k in BRANCH_PARAMS if k in qd]
                if attr == "GET" and accounts and "branch_code" not in keys:
                    keys.append("branch_code")
                if keys and (attr == "GET" or req.method == "POST"):
                    qd = qd.copy()
                    for k in keys:
                        qd[k] = own
                    setattr(req, attr, qd)
        return self.get_response(req)
