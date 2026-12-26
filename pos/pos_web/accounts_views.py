"""Accounts pages made for the POS (the rest of Accounts is the simplesales finance app):

- Accounts Settings (Administration > Settings): company lines of the reports + the main ledgers of the
  accounts (finance_application_settings: cash ledger, profit & loss ledger, ...).
- Party Accounts (Accounts > Party Accounts): the account (finance_accounts_balance) of each customer,
  supplier and employee (hr tables), keyed by client id  S<supplier id>  /  E<emp_id>.
  Customers are kept in sales_clients
  (sales_clients, id C000001 ...).
"""
import datetime
from urllib.parse import urlencode

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect, render

from core import rights as R
from core import site_settings
from pos import accounting as A

# client types of the accounts setup (Accounts > Setup > Client Types) and their account opening screens
KINDS = {
    "customer": {"title": "Customers", "prefix": "C", "screen": "CLIENT_ENTRY"},
    "supplier": {"title": "Suppliers", "prefix": "S", "screen": "SUPPLIER_ENTRY"},
    "employee": {"title": "Employees", "prefix": "E", "screen": "EMP_ENTRY"},
}


def _need(request, key, action):
    if not R.allowed(request.user, key, action):
        raise PermissionDenied


# ------------------------------------------------------------------ Accounts Settings

class FinanceSettingsForm(forms.Form):
    cash_gl_code = forms.CharField(label="Cash ledger (Cash In Hand)", max_length=13)
    asset_main_gl = forms.CharField(label="Assets main ledger", max_length=13)
    liabilities_main_gl = forms.CharField(label="Liabilities main ledger", max_length=13)
    income_main_gl = forms.CharField(label="Income main ledger", max_length=13)
    expenses_main_gl = forms.CharField(label="Expenses main ledger", max_length=13)
    profit_and_loss_ledger = forms.CharField(label="Profit & loss ledger", max_length=13)
    past_year_adj_ledger = forms.CharField(label="Past year adjustment ledger", max_length=13)
    profit_transfer_ledger = forms.CharField(label="Profit transfer ledger", max_length=13)
    inter_branch_ledger = forms.CharField(label="Inter branch ledger", max_length=13)
    fin_year_start_month = forms.IntegerField(label="Financial year starts in month (1-12)", min_value=1,
                                              max_value=12, required=False)
    transaction_doc_required = forms.BooleanField(label="Document no. required on transactions", required=False)
    accounts_voucher_print_auto = forms.BooleanField(label="Print the voucher after saving", required=False)
    show_address_ac_bl_report = forms.BooleanField(label="Show address on account balance report", required=False)

    def clean(self):
        from finance.models import General_Ledger
        data = super().clean()
        for name, f in self.fields.items():
            if name.endswith(("_gl", "_ledger", "_gl_code")) and data.get(name):
                if not General_Ledger.objects.filter(gl_code=data[name]).exists():
                    self.add_error(name, "No such ledger in the chart of accounts.")
        return data


@login_required
def accounts_settings(request):
    from finance.models import Application_Settings, General_Ledger
    _need(request, "page:accounts_settings", "view")
    row = Application_Settings.objects.first()
    names = list(FinanceSettingsForm.base_fields)
    company = site_settings.get_many(site_settings.COMPANY_FIELDS)
    pos_gl = site_settings.get_many([(k, lbl, d, "text") for k, lbl, d, _ in A.GL_FIELDS])
    if request.method == "POST":
        _need(request, "page:accounts_settings", "edit")
        form = FinanceSettingsForm(request.POST)
        bad = [lbl for key, lbl, *_ in A.GL_FIELDS if request.POST.get(key, "").strip()
               and not General_Ledger.objects.filter(gl_code=request.POST.get(key, "").strip()).exists()]
        if bad:
            form.is_valid()
            form.add_error(None, "POS ledger not in the chart of accounts: " + ", ".join(bad))
        if form.is_valid():
            with transaction.atomic():
                for key, *_ in site_settings.COMPANY_FIELDS:
                    site_settings.save(key, request.POST.get(key, "").strip())
                for key, *_ in A.GL_FIELDS:
                    site_settings.save(key, request.POST.get(key, "").strip())
                row = row or Application_Settings(app_user_id=request.session.get("app_user_id", request.user.username)[:20])
                for n in names:
                    setattr(row, n, form.cleaned_data[n])
                row.save()
            messages.success(request, "Accounts settings saved.")
            return redirect("accounts_settings")
        company = {k: request.POST.get(k, "") for k, *_ in site_settings.COMPANY_FIELDS}
    else:
        form = FinanceSettingsForm(initial={n: getattr(row, n) for n in names} if row else None)
    ledgers = list(General_Ledger.objects.filter(is_leaf_node=True).order_by("gl_code")
                   .values_list("gl_code", "gl_name")) if General_Ledger.objects.exists() else []
    return render(request, "accounts/accounts_settings.html", {
        "form": form, "ledgers": ledgers, "no_setup": row is None,
        "company": [(k, label, company.get(k, "")) for k, label, _, _ in site_settings.COMPANY_FIELDS],
        "pos_gl": [(k, label, request.POST.get(k, pos_gl.get(k, ""))) for k, label, _, _ in A.GL_FIELDS],
    })


# ------------------------------------------------------------------ Party Accounts

class CustomerForm(forms.Form):
    client_name = forms.CharField(label="Customer name", max_length=200)
    client_phone = forms.CharField(label="Phone", max_length=15, required=False)
    client_present_address = forms.CharField(label="Address", max_length=200, required=False)
    credit_limit = forms.DecimalField(label="Credit limit", max_digits=22, decimal_places=2, required=False)


def _accounts_by_client(ids):
    from finance.models import Accounts_Balance
    out = {}
    for a in Accounts_Balance.objects.filter(client_id__in=list(ids)).values(
            "client_id", "account_number", "account_type", "account_balance", "is_account_active"):
        out.setdefault(a["client_id"], []).append(a)
    return out


def _open_account(request, kind, client_id, name, address, phone, limit=0):
    from finance.utils import fn_open_account_transaction_screen
    s = request.session
    ok, err = fn_open_account_transaction_screen(
        KINDS[kind]["screen"], s["branch_code"], "0", s["app_user_id"], client_id, (name or "")[:200],
        (address or "")[:200], (phone or "")[:15], datetime.date.today(), limit or 0)
    if not ok:
        raise ValueError(err or "account not opened")


def _erp_rows(kind, q):
    if kind == "supplier":
        from hr.models import Supplier
        qs = Supplier.objects.all()
        if q:
            qs = qs.filter(Q(supp_name__icontains=q) | Q(supp_phone__icontains=q) | Q(key_person__icontains=q))
        return qs, lambda s: ("S%s" % s.st_supplier_id, s.supp_name, s.supp_address, s.key_per_mob or s.supp_phone,
                              str(s.st_supplier_id))
    from hr.models import Employee
    qs = Employee.objects.filter(active="Y")
    if q:
        qs = qs.filter(Q(ename__icontains=q) | Q(emp_display_id__icontains=q) | Q(barcode_no__icontains=q))
    return qs, lambda e: ("E%s" % e.emp_id, e.ename, "", e.phone1, e.emp_display_id or e.barcode_no or str(e.emp_id))


@login_required
def party_accounts(request):
    from sales.models import Clients
    kind = request.GET.get("kind") if request.GET.get("kind") in KINDS else "customer"
    _need(request, "page:party_accounts", "view")
    q = request.GET.get("q", "").strip()
    s = request.session

    if request.method == "POST":
        act = request.POST.get("act")
        _need(request, "page:party_accounts", "add")
        try:
            with transaction.atomic():
                if act == "new_customer":
                    form = CustomerForm(request.POST)
                    if not form.is_valid():
                        raise ValueError("; ".join(f"{k}: {v[0]}" for k, v in form.errors.items()))
                    from appauth.utils import get_inv_number
                    no = get_inv_number(30001, s["branch_code"], "", "Customer ID", 6)[0]
                    cid = "C" + str(no).zfill(6)
                    d = form.cleaned_data
                    Clients.objects.create(client_id=cid, branch_code=s["branch_code"], client_name=d["client_name"],
                                           client_type="CCL", client_phone=d["client_phone"] or None,
                                           client_present_address=d["client_present_address"] or None,
                                           client_joining_date=datetime.date.today(), app_user_id=s["app_user_id"])
                    _open_account(request, "customer", cid, d["client_name"], d["client_present_address"],
                                  d["client_phone"], d["credit_limit"])
                    messages.success(request, f"Customer {d['client_name']} ({cid}) added with its account.")
                elif act == "open":
                    cid = request.POST.get("client_id", "")
                    if kind == "customer":
                        c = Clients.objects.get(client_id=cid)
                        _open_account(request, kind, cid, c.client_name, c.client_present_address, c.client_phone)
                    else:
                        qs, row = _erp_rows(kind, "")
                        key = cid[1:]
                        obj = (qs.filter(st_supplier_id=key) if kind == "supplier" else qs.filter(emp_id=key)).first()
                        if obj is None:
                            raise ValueError("not found")
                        r = row(obj)
                        _open_account(request, kind, r[0], r[1], r[2], r[3])
                    messages.success(request, f"Account opened for {cid}.")
                elif act == "open_all" and kind == "supplier":
                    qs, row = _erp_rows(kind, q)
                    have = set(_accounts_by_client(["S%s" % i for i in qs.values_list("st_supplier_id", flat=True)]))
                    n = 0
                    for obj in qs:
                        r = row(obj)
                        if r[0] not in have:
                            _open_account(request, kind, r[0], r[1], r[2], r[3])
                            n += 1
                    messages.success(request, f"{n} supplier account(s) opened.")
        except Exception as e:
            messages.error(request, f"Not saved: {str(e).splitlines()[0][:300]}")
        return redirect(request.path + "?" + urlencode({"kind": kind, "q": q}))

    rows, page, error = [], None, ""
    try:
        if kind == "customer":
            qs = Clients.objects.all().order_by("client_name")
            if q:
                qs = qs.filter(Q(client_name__icontains=q) | Q(client_phone__icontains=q) | Q(client_id__icontains=q))
            page = Paginator(qs, 50).get_page(request.GET.get("page"))
            items = [(c.client_id, c.client_name, c.client_present_address or "", c.client_phone or "", c.client_id)
                     for c in page.object_list]
        else:
            qs, row = _erp_rows(kind, q)
            page = Paginator(qs, 50).get_page(request.GET.get("page"))
            items = [row(o) for o in page.object_list]
        acs = _accounts_by_client(i[0] for i in items)
        rows = [{"client_id": i[0], "name": i[1], "address": i[2], "phone": i[3], "ref": i[4],
                 "accounts": acs.get(i[0], [])} for i in items]
    except Exception as e:
        error = str(e).splitlines()[0][:300]
    return render(request, "accounts/party_accounts.html", {
        "kind": kind, "kinds": KINDS, "title": KINDS[kind]["title"], "q": q, "page": page, "rows": rows,
        "error": error, "customer_form": CustomerForm(),
        "can_add": R.allowed(request.user, "page:party_accounts", "add"),
    })
