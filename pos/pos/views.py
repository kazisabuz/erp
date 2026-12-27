"""POS pages made by hand: reports (pos/reports.py), invoice and receipt prints."""
import datetime

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, render

from core import site_settings
from core import branch as B
from core.branch import scope

from . import accounting as A
from . import models as M
from . import reports as R
from . import stock as ST


def _date(v):
    try:
        return datetime.datetime.strptime(v, "%Y-%m-%d").date() if v else None
    except ValueError:
        return None


@login_required
def report(request, key):
    spec = R.REPORTS.get(key)
    if not spec:
        raise Http404
    params, boxes, run = {}, [], "run" in request.GET
    plist = list(spec["params"])
    if key not in R.NO_CENTER and not any(k == "center" for _, _, k in plist):
        plist.insert(0, R.P_CENTER)
    admin = B.is_admin(request.user)
    for name, label, kind in plist:
        raw = request.GET.get(name, "")
        if kind == "center":
            # a normal user: always their own branch; an administrator: the branch chosen at the top by default
            raw = (raw if run else request.session.get("pos_center", "")) if admin else B.view_center(request)
            params[name] = raw or None
            boxes.append({"name": name, "label": "Branch", "kind": "select", "value": raw,
                          "choices": B.branch_choices(request), "locked": not admin})
            continue
        if kind == "date":
            v = _date(raw)
            if v is None and not run:
                v = datetime.date.today().replace(day=1) if name == "from_date" else datetime.date.today()
            params[name] = v
            boxes.append({"name": name, "label": label, "kind": "date", "value": v.isoformat() if v else ""})
        else:
            params[name] = raw or None
            boxes.append({"name": name, "label": label, "kind": "select", "value": raw, "choices": R.choices(kind)})
    # lists that follow another list (client -> its invoices, group -> its products, branch -> its clients)
    by_kind = {kind: name for name, _, kind in plist}
    for b, (name, label, kind) in zip(boxes, plist):
        parent = by_kind.get(R.FOLLOW.get(kind))
        if b["kind"] != "select" or not parent:
            continue
        b["parent"], b["groups"] = parent, R.groups(kind)
        b["choices"] = [(v, l, b["groups"].get(str(v), "")) for v, l in b["choices"]]
    result, error = None, ""
    for b in boxes:                      # an invoice of another client (etc.) is not shown
        if b.get("parent") and b["value"] and params.get(b["parent"]):
            g = b["groups"].get(str(b["value"]))
            if g and str(g) != str(params[b["parent"]]):
                pb = next(x for x in boxes if x["name"] == b["parent"])
                error = f"{b['label']} {b['value']} is not of {pb['label'].lower()} {params[b['parent']]}."
                run = False
    if run:
        try:
            result = spec["fn"](params)
        except Exception as e:           # a report error is shown on the page
            error = str(e).splitlines()[0][:300]
    shown = []
    for b in boxes:
        if b["kind"] == "date" and b["value"]:
            shown.append(f"{b['label']}: {params[b['name']]:%d-%m-%Y}")
        elif b["kind"] == "select" and b["value"]:
            shown.append(f"{b['label']}: {dict((c[0], c[1]) for c in b['choices']).get(b['value'], b['value'])}")
    return render(request, "pos/report.html", {
        "key": key, "spec": spec, "boxes": boxes, "result": result, "error": error, "run": run,
        "shown": " · ".join(shown), "company": site_settings.company_info(), "now": datetime.datetime.now()})


@login_required
def invoice_print(request, pk):
    inv = get_object_or_404(scope(M.Invoice.objects.select_related("customer")), pk=pk)
    sup = ""
    if inv.supplier_id:
        try:
            from hr.models import Supplier
            s = Supplier.objects.filter(st_supplier_id=inv.supplier_id).first()
            sup = f"{s.supp_name} ({s.st_supplier_id})" if s else inv.supplier_id
        except Exception:
            sup = inv.supplier_id
    emp = ""
    try:
        from hr.models import Employee
        emp = Employee.objects.filter(emp_id=inv.entered_by).values_list("ename", flat=True).first() if inv.entered_by else ""
    except Exception:
        pass
    center = M.Center.objects.filter(center_code=inv.center_code).first()
    from django.shortcuts import redirect

    from . import sales_settings as SS
    fmt = request.GET.get("fmt") or SS.format_for(inv)
    if fmt not in SS.FORMAT_NAMES:
        fmt = "A4"
    if fmt == "POS80":
        return redirect("pos:quick_receipt", pk=inv.pk)
    title = dict(M.TRAN_TYPES)[inv.tran_type]
    if fmt == "CHALLAN":
        title = "Delivery Challan"
    elif inv.tran_type == "SL":
        title = "Sales Invoice"
    from .quick_sale import receipt_context
    ctx = receipt_context(request, inv)          # the same layout settings as the receipt
    ctx.update({
        "fmt": fmt, "a5": fmt == "A5", "challan": fmt == "CHALLAN", "formats": SS.FORMATS,
        "show_schedule": fmt == "A4EMI", "show_plan": fmt in ("A4", "A4EMI"),
        "plans": inv.emi_plans.all(), "schedule": inv.schedule.all(), "supplier": sup, "employee": emp,
        "title": title, "sale": inv.tran_type == "SL",
        "pay": A.payment_name(inv.payment_type) if inv.tran_type in ("SL", "RT", "PH", "PR") else "",
        "received": ST.emi_received(inv.pk) if inv.tran_type == "SL" else 0,
        "money": inv.tran_type not in ("DM", "AP", "TO", "TI")})
    return render(request, "pos/invoice_print.html", ctx)


@login_required
def receipt_print(request, kind, pk):
    if kind == "emi":
        r = get_object_or_404(scope(M.EmiReceive.objects.select_related("customer", "invoice")), pk=pk)
        rows = [("Sale", r.invoice.invoice_no), ("Installment", f"{r.amount:,.2f}"), ("Penalty", f"{r.penalty:,.2f}"),
                ("Total received", f"{r.amount + r.penalty:,.2f}"),
                ("Paid by", A.payment_name(r.payment_type) + (f" ({r.payment_ref})" if r.payment_ref else "")),
                ("Due now", f"{r.invoice.total_due:,.2f}")]
        title, date, memo, c = "Installment Receipt", r.entry_date, r.memo_no, r.customer
    elif kind == "deposit":
        r = get_object_or_404(scope(M.Deposit.objects.select_related("customer")), pk=pk)
        rows = [("Deposit", f"{r.amount:,.2f}"),
                ("Paid by", A.payment_name(r.payment_type) + (f" ({r.payment_ref})" if r.payment_ref else "")),
                ("Deposit balance", f"{ST.deposit_balance(r.customer_id):,.2f}")]
        title, date, memo, c = "Deposit Receipt", r.deposit_date, r.memo_no, r.customer
    else:
        raise Http404
    return render(request, "pos/receipt_print.html", {"title": title, "date": date, "memo": memo, "c": c, "rows": rows,
                                                      "company": site_settings.company_info()})


@login_required
def product_labels(request):
    """barcode stickers: ?ids=1,2,3 (or ?group=<id>) &copies=n"""
    ids = [i for i in request.GET.get("ids", "").split(",") if i.strip().isdigit()]
    qs = M.Product.objects.select_related("group")
    if ids:
        qs = qs.filter(pk__in=ids)
    elif request.GET.get("group", "").isdigit():
        qs = qs.filter(group_id=request.GET["group"], active=True)
    else:
        qs = qs.none()
    try:
        copies = max(1, min(int(request.GET.get("copies", "1")), 200))
    except ValueError:
        copies = 1
    labels = [p for p in qs.order_by("product_name") for _ in range(copies)]
    return render(request, "pos/product_labels.html", {"labels": labels, "copies": copies,
                                                       "ids": ",".join(ids), "company": site_settings.company_info()})


# ------------------------------------------------------------------ all sales invoices (list with print)

@login_required
def sales_list(request):
    from django.core.paginator import Paginator
    from django.db.models import Q, Sum

    from . import sales_settings as SS
    g = request.GET
    today = datetime.date.today()
    frm = _date(g.get("from")) or today.replace(day=1)
    to = _date(g.get("to")) or today
    qs = scope(M.Invoice.objects.filter(tran_type="SL", invoice_date__gte=frm, invoice_date__lte=to)
               .select_related("customer"))
    q = g.get("q", "").strip()
    if q:
        qs = qs.filter(Q(invoice_no__icontains=q) | Q(customer__client_name__icontains=q) |
                       Q(customer__client_id__icontains=q) | Q(customer__client_mobile__icontains=q))
    typ = g.get("type", "")
    if typ in ("NOR", "EMI"):
        qs = qs.filter(sales_type=typ)
    status = g.get("status", "")
    if status == "due":
        qs = qs.filter(total_due__gt=0)
    elif status == "paid":
        qs = qs.filter(total_due__lte=0)
    if B.is_admin(request.user) and g.get("branch"):
        qs = qs.filter(center_code=g["branch"])
    tot = qs.aggregate(n=Sum("net_amount"), p=Sum("total_pay"), d=Sum("total_due"))
    page = Paginator(qs.order_by("-invoice_date", "-invoice_no"), 50).get_page(g.get("page"))
    fmts = dict(M.CustomerInvoiceFormat.objects.filter(customer_id__in=[i.customer_id for i in page if i.customer_id])
                .values_list("customer_id", "fmt"))
    names = dict(M.Center.objects.values_list("center_code", "center_name"))
    rows = []
    for i in page:
        own = fmts.get(i.customer_id)
        fmt = own if own in SS.FORMAT_NAMES else SS.default_format(i.sales_type or "NOR")
        rows.append({"inv": i, "fmt": fmt, "fmt_name": SS.FORMAT_NAMES[fmt], "own": bool(own),
                     "print": SS.print_url(i, fmt), "branch": names.get(i.center_code, i.center_code),
                     "edit": ("pos_emi_sale" if i.sales_type == "EMI" else "pos_cash_sale")})
    keep = g.copy()
    keep.pop("page", None)
    return render(request, "pos/sales_list.html", {
        "rows": rows, "page": page, "tot": tot, "frm": frm, "to": to, "q": q, "type": typ, "status": status,
        "formats": SS.FORMATS, "admin": B.is_admin(request.user), "branches": B.branch_choices(request),
        "branch": g.get("branch", ""), "keep": keep.urlencode()})


# ------------------------------------------------------------------ Sales & Print Settings

@login_required
def sales_settings(request):
    from django.contrib import messages
    from django.shortcuts import redirect

    from . import sales_settings as SS
    if request.method == "POST":
        for key, _, _ in SS.DEFAULTS:
            v = request.POST.get(key, "")
            if v in SS.FORMAT_NAMES:
                site_settings.save(key, v)
        codes = set()
        for key, (sc, _, parts) in SS.OPTIONAL.items():
            for part, items in parts.items():
                for f, code, _ in items:
                    tag = f"{sc}:{code}" if part == "master" else f"{sc}.l:{code}"
                    if not request.POST.get(tag):
                        codes.add(tag)
        for code, _ in SS.QUICK:
            if not request.POST.get(f"q:{code}"):
                codes.add(f"q:{code}")
        SS.save_hidden(codes)
        SS.apply(force=True)
        order = []
        for c, _, _ in SS.PRODUCT_FIELDS:            # ticked fields, by their order number
            if request.POST.get(f"pf_{c}"):
                try:
                    pos_no = int(request.POST.get(f"po_{c}") or 99)
                except ValueError:
                    pos_no = 99
                order.append((pos_no, c))
        SS.save_product_fields([c for _, c in sorted(order)])
        SS.save_receipt(request.POST)
        SS.save_emi(request.POST)
        SS.save_memo_check(request.POST)
        if request.POST.get(SS.COST_KEY) in dict(SS.COST_METHODS):
            site_settings.save(SS.COST_KEY, request.POST[SS.COST_KEY])
        messages.success(request, "Sales & print settings saved.")
        return redirect("pos:sales_settings")
    hidden = SS.hidden_codes()
    vals = site_settings.get_many([(k, l, d, "text") for k, l, d in SS.DEFAULTS])
    screens = []
    for key, (sc, title, parts) in SS.OPTIONAL.items():
        screens.append({"title": title, "parts": [
            ("Top of the page", [(f"{sc}:{code}", label, f"{sc}:{code}" not in hidden) for f, code, label in parts["master"]]),
            ("Product lines", [(f"{sc}.l:{code}", label, f"{sc}.l:{code}" not in hidden) for f, code, label in parts["lines"]])]})
    quick = [(f"q:{code}", label, f"q:{code}" not in hidden) for code, label in SS.QUICK]
    defaults = [(k, l, vals.get(k) or d) for k, l, d in SS.DEFAULTS]
    chosen = SS.product_fields()
    pfields = sorted([(c, label, c in chosen, chosen.index(c) + 1 if c in chosen else "") for c, label, _ in SS.PRODUCT_FIELDS],
                     key=lambda r: (not r[2], r[3] or 99))
    sample = M.Product.objects.select_related("group").filter(active=True).first()
    return render(request, "pos/sales_settings.html", {"defaults": defaults, "formats": SS.FORMATS,
                                                       "screens": screens, "quick": quick, "pfields": pfields,
                                                       "sample": SS.product_label(sample) if sample else "",
                                                       "receipt": SS.receipt_form(),
                                                       "cost_methods": SS.COST_METHODS, "cost_method": SS.cost_method(),
                                                       "emi": SS.emi_defaults(), "emi_rounds": SS.EMI_ROUNDS, "emi_freqs": M.FREQUENCY, "memo_check": SS.memo_check(),
                                                       "last_sale": M.Invoice.objects.filter(tran_type="SL").order_by("-pk")
                                                       .values_list("pk", flat=True).first()})
