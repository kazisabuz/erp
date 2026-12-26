"""appauth pages the accounts (finance) app calls (trimmed from simplesales appauth/views.py):
the page data (get_global_data / get_global_report_data), report submit and the small choice lists."""
import json
import logging
import sys

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import redirect, render

from core import site_settings
from .manage_session import fill_session
from .models import Branch, Report_Configuration, Report_Parameter, User_Settings
from .utils import get_business_date  # noqa: F401  (finance imports it from here)

logger = logging.getLogger(__name__)


def get_global_data(request):
    """what the simplesales pages expect in their context (page wrapper templates/appauth/appauth-home.html)"""
    if not request.user.is_authenticated:
        return HttpResponseRedirect("/")
    fill_session(request)
    s = request.session
    company = site_settings.company_info()
    context = {
        "user": request.user,
        "user_full_name": s["user_full_name"],
        "app_user_id": s["app_user_id"],
        "all_permissions": set(),
        "branch_code": s["branch_code"],
        "branch_name": f'{s["branch_code"]} - {s["branch_name"]}',
        "global_branch_code": s["branch_code"],
        "is_head_office_user": True,
        "is_head_office_user_bool": True,
        "application_title": s["application_title"],
        "is_bengali_format": s["is_bengali_format"],
        "barcode_enable": s["barcode_enable"],
        "sales_price_edit": s["sales_price_edit"],
        "invoice_print_auto": s["invoice_print_auto"],
        "emi_receipt_print_auto": s["emi_receipt_print_auto"],
        "purchase_cost_manage": s["purchase_cost_manage"],
        "sales_invoice_print_order_invoice": s["sales_invoice_print_order_invoice"],
        "is_distributor_business": False,
        "logo_url": s.get("logo_url", ""),
        "company_name": company["company_name"],
        "business_day": s["business_day"],
        "D99999999": True,
    }
    return context


def get_global_report_data(request):
    """report pages: company lines come from Administration > Settings > Accounts Settings"""
    if not request.user.is_authenticated:
        return {}
    fill_session(request)
    s = request.session
    data = {
        "user": request.user,
        "user_full_name": s["user_full_name"],
        "app_user_id": s["app_user_id"],
        "branch_code": s["branch_code"],
        "application_title": s["application_title"],
        "company_logo": "",
    }
    data.update(site_settings.company_info())
    return data


def appauth_report_submit(request):
    """saves the report parameters (appauth_report_parameter) and runs fn_run_report, which fills the report
    tables; the page then opens the print view: report_urls + '/' + <print view URL>"""
    if not request.user.is_authenticated:
        return HttpResponseRedirect("/")
    fill_session(request)
    data = {}
    report_url = ""                       # the print views are pages of this site
    cfg = Report_Configuration.objects.first()
    if cfg and cfg.report_url and cfg.report_url.startswith("/"):
        report_url = cfg.report_url.rstrip("/")
    if request.method == "GET":
        data["form_is_valid"] = True
        data["report_urls"] = report_url
        return JsonResponse(data)

    report_data = request.POST.getlist("report_data")
    data_dict = json.loads(report_data[0]) if report_data else {}
    from core.branch import is_admin
    if not is_admin(request.user):            # a normal user's accounts reports: only their own branch
        for k in ("branch_code", "p_branch_code"):
            if k in data_dict:
                data_dict[k] = str(request.session.get("branch_code"))
    report_name = request.POST.get("report_name", "")
    request.session["report_name"] = report_name
    app_user_id = request.session["app_user_id"]
    try:
        rows = [Report_Parameter(app_user_id=app_user_id, report_name=report_name, parameter_name=k,
                                 parameter_values=v) for k, v in data_dict.items()]
        Report_Parameter.objects.filter(app_user_id=app_user_id).delete()
        Report_Parameter.objects.bulk_create(rows)
        with connection.cursor() as cursor:
            cursor.callproc("fn_run_report", [app_user_id, report_name])
            row = cursor.fetchone()
        if row[0] != "S":
            raise Exception(row[1])
        data["form_is_valid"] = True
        data["report_urls"] = report_url
    except Exception as e:
        logger.error("appauth_report_submit line %s: %s", sys.exc_info()[-1], e)
        data["form_is_valid"] = False
        data["error_message"] = "Report Error : " + str(e)
    return JsonResponse(data)


def appauth_choice_appuserlist(request):
    branch_code = request.GET.get("branch_code") or 100
    list_data = User_Settings.objects.filter(branch_code=branch_code).values(
        "employee_name", "app_user_id").order_by("employee_name")
    return render(request, "appauth/appauth-choice-appuserlist.html", {"list_data": list_data})


def appauth_choice_branchlist(request):
    list_data = Branch.objects.values("branch_code", "branch_name").order_by("branch_name")
    from core.branch import is_admin
    if not is_admin(request.user):           # a normal user: only their own branch
        list_data = list_data.filter(branch_code=request.session.get("branch_code"))
    return render(request, "appauth/appauth-choice-branchlist.html", {"list_data": list_data})


def appauth_choice_employeelist(request):
    """simplesales employee lists: the POS users (each linked to an employee)"""
    list_data = User_Settings.objects.values("app_user_id", "employee_name").order_by("employee_name")
    from django.http import HttpResponse
    from django.utils.html import escape
    out = ['<option value="">----------</option>'] + [
        f'<option value="{escape(r["app_user_id"])}">{escape(r["app_user_id"])} - {escape(r["employee_name"] or "")}</option>'
        for r in list_data]
    return HttpResponse("\n".join(out))


def appauth_login(request):
    """old simplesales links: the POS login page"""
    return redirect("login")


@login_required
def appauth_home(request):
    return redirect("dashboard")


def center_list(request):
    """simplesales dealer centers: none in the POS (one list item, all)"""
    from django.http import HttpResponse
    return HttpResponse('<option value="">All</option>')
