"""Session values and permission check the accounts (finance) app expects (simplesales appauth).

AppSessionMiddleware fills, for every logged-in POS user, the session keys finance reads
(app_user_id, branch_code, branch_name, business_day ...) and makes sure the user has a User_Settings row
and that the head office branch exists. Head office is branch 100; each center (pos Center) is its own branch, see core/branch.py."""
import datetime
import logging

from django.conf import settings
from django.contrib.auth.models import User

logger = logging.getLogger(__name__)
HEAD_OFFICE = 100
NO_LIMIT = 999999999999.00


def head_office():
    from .models import Branch
    br, _ = Branch.objects.get_or_create(branch_code=HEAD_OFFICE, defaults={
        "branch_name": "Head Office", "opening_date": datetime.date.today(), "branch_address": "", "manager_phone": "",
        "app_user_id": "SYSTEM"})
    return br


def user_settings(user):
    """the simplesales User_Settings of a POS user (made on first use): head office, no limits"""
    from .models import User_Settings
    us = User_Settings.objects.filter(app_user_id=user.username[:20]).first()
    if us is None:
        emp_code, emp_name = None, user.get_full_name() or user.username
        try:
            from hr.models import employee_of
            e = employee_of(user)
            if e:
                emp_code, emp_name = e.emp_display_id, e.ename or emp_name
        except Exception:
            pass
        cash_gl = None
        try:
            from finance.models import Application_Settings
            cash_gl = Application_Settings.objects.values_list("cash_gl_code", flat=True).first()
        except Exception:
            pass
        # no limits by default (the posting functions refuse amounts over the user's daily limits and send
        # vouchers over voucher_posting_limit to Authorize): change per user in /admin/ > User settings
        big = NO_LIMIT
        us = User_Settings.objects.create(app_user_id=user.username[:20], branch_code=HEAD_OFFICE, django_user_id=user.pk,
                                          employee_id=emp_code, employee_name=emp_name[:200], reset_user_password=False,
                                          head_office_admin=user.is_superuser, back_date_posting=True, cash_gl_code=cash_gl,
                                          daily_debit_limit=big, daily_credit_limit=big, voucher_posting_limit=big)
    elif not us.cash_gl_code:
        try:
            from finance.models import Application_Settings
            cash_gl = Application_Settings.objects.values_list("cash_gl_code", flat=True).first()
            if cash_gl:
                User_Settings.objects.filter(pk=us.pk).update(cash_gl_code=cash_gl)
                us.cash_gl_code = cash_gl
        except Exception:
            pass
    return us


def _user_center(request):
    """the center (branch) the user works in now: core/branch.py"""
    try:
        from core import branch as B
        if B.is_admin(request.user):
            return request.session.get("pos_center", "")      # "" = all branches: head office books
        return B.own_center(request.user)
    except Exception:
        return ""


def fill_session(request):
    s = request.session
    center = _user_center(request)
    if s.get("app_user_id") == request.user.username[:20] and s.get("branch_code") and s.get("branch_center") == center:
        return
    br = head_office()
    us = user_settings(request.user)
    try:                       # each center keeps its own accounts (its branch); no center = head office
        from core import branch as B
        code = B.branch_code(center)
    except Exception:
        code = HEAD_OFFICE
    br = br if code == br.branch_code else (type(br).objects.filter(branch_code=code).first() or br)
    if us.branch_code != br.branch_code:
        type(us).objects.filter(pk=us.pk).update(branch_code=br.branch_code)
    s["branch_center"] = center
    s["app_user_id"] = request.user.username[:20]
    s["user_full_name"] = request.user.get_full_name() or request.user.username
    s["branch_code"] = br.branch_code
    s["branch_name"] = br.branch_name
    s["is_head_office_user"] = "Y"
    s["application_title"] = getattr(settings, "APPLICATION_TITLE", "POS")
    s["is_bengali_format"] = bool(us.is_bengali_format)
    s["business_day"] = datetime.date.today().strftime("%d-%b-%Y")
    s["back_date_tran"] = bool(us.back_date_posting)
    # simplesales sales options (not used by the accounts pages, but read by its shared helpers)
    for k in ("barcode_enable", "sales_price_edit", "invoice_print_auto", "emi_receipt_print_auto", "purchase_cost_manage",
              "invoice_payment_history", "model_column_invoice", "sales_invoice_print_order_invoice", "distributor_business"):
        s.setdefault(k, False)
    s.setdefault("logo_url", "")


class AppSessionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(request, "user", None) is not None and request.user.is_authenticated:
            try:
                fill_session(request)
            except Exception as e:           # tables not made yet (before migrate)
                logger.warning("appauth session: %s", e)
        return self.get_response(request)


def fn_is_user_permition_exist(p_app_user_name, p_program_id, p_app_name):
    """simplesales program rights (e.g. Finance.F0000xx)"""
    if not User.objects.filter(username=p_app_user_name).exists():
        return False
    # the page itself is guarded by Roles & Rights (core/rights.py: a right per finance menu item, with
    # Add / Edit / Delete for its insert / edit / cancel URLs), so the old per-program check is not needed
    return True
