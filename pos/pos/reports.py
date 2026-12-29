"""POS reports, made from the Oracle reports (Report.7z, *.rdf) and their parameter forms (FRM_PARA_*.fmb).

Each report: title, Oracle names, parameters and a function(params) -> {"columns", "rows", "totals", "groups"}.
Columns: (key, label, kind) with kind "text" | "num" | "date". Rows are dicts. A report may return
"sections": [(title, columns, rows, totals)] instead (e.g. the pass book: sale + installments).
"""
import datetime
from collections import OrderedDict
from decimal import Decimal

from django.db.models import F, Q, Sum

from core.branch import scope

from . import models as M
from . import shop as SH
from . import stock as ST

P_FROM = ("from_date", "From Date", "date")
P_TO = ("to_date", "To Date", "date")
P_CUSTOMER = ("customer", "Client", "customer")
P_SUPPLIER = ("supplier", "Supplier", "supplier")
P_PRODUCT = ("product", "Product", "product")
P_GROUP = ("group", "Product Group", "group")
P_BRAND = ("brand", "Brand", "brand")
P_CENTER = ("center", "Branch", "center")
P_BOOK = ("book", "Book", "book")
P_EMPLOYEE = ("employee", "Employee", "employee")
P_SALE = ("invoice", "Sales Invoice", "sale")
P_DATE = ("date", "Date", "date")


def _d(v):
    return Decimal(str(v or 0))


def _range(qs, field, p):
    if p.get("from_date"):
        qs = qs.filter(**{f"{field}__gte": p["from_date"]})
    if p.get("to_date"):
        qs = qs.filter(**{f"{field}__lte": p["to_date"]})
    return qs


def _emp_names():
    try:
        from hr.models import Employee
        return {str(i): n for i, n in Employee.objects.values_list("emp_id", "ename")}
    except Exception:
        return {}


def _sup_names():
    try:
        from hr.models import Supplier
        return {str(i): n for i, n in Supplier.objects.values_list("st_supplier_id", "supp_name")}
    except Exception:
        return {}


def _centers():
    return dict(M.Center.objects.values_list("center_code", "center_name"))


def _c(qs, p, field="center_code"):
    """only the chosen branch (a normal user's report is always their own branch: pos/views.report)"""
    return qs.filter(**{field: p["center"]}) if p.get("center") else qs


def _totals(rows, keys):
    return {k: sum(_d(r.get(k)) for r in rows) for k in keys}


# ------------------------------------------------------------------ product details (PKG_PRODUCT_TRANDTL.FU_*_DATAILS)

def _tran_details(tran_type, party):
    def run(p):
        qs = M.InvoiceLine.objects.filter(invoice__tran_type=tran_type).select_related("invoice", "product", "invoice__customer")
        qs = _c(_range(qs, "invoice__invoice_date", p), p, "invoice__center_code")
        if p.get("product"):
            qs = qs.filter(product_id=p["product"])
        if party == "customer" and p.get("customer"):
            qs = qs.filter(invoice__customer_id=p["customer"])
        if party == "supplier" and p.get("supplier"):
            qs = qs.filter(invoice__supplier_id=p["supplier"])
        sup = _sup_names() if party == "supplier" else {}
        rows = []
        for ln in qs.order_by("invoice__invoice_date", "invoice__invoice_no", "id"):
            inv = ln.invoice
            who = (f"{inv.customer.client_name} ({inv.customer_id})" if inv.customer_id else
                   f"{sup.get(inv.supplier_id, '')} ({inv.supplier_id})" if inv.supplier_id else "")
            rows.append({"date": inv.invoice_date, "no": inv.invoice_no, "party": who,
                         "type": inv.get_sales_type_display() if inv.sales_type else "",
                         "product": str(ln.product), "unit": ln.unit, "qty": ln.quantity, "rate": ln.rate,
                         "amount": ln.total_price, "discount": ln.total_discount, "net": ln.net_price})
        cols = [("date", "Date", "date"), ("no", "No", "text"), ("party", "Client" if party == "customer" else "Supplier", "text")]
        if tran_type == "SL":
            cols.append(("type", "Sales Type", "text"))
        cols += [("product", "Product", "text"), ("unit", "Unit", "text"), ("qty", "Quantity", "num"),
                 ("rate", "Rate", "num"), ("amount", "Amount", "num"), ("discount", "Discount", "num"), ("net", "Net", "num")]
        return {"columns": cols, "rows": rows, "totals": _totals(rows, ["qty", "amount", "discount", "net"])}
    return run


# ------------------------------------------------------------------ product stock (RPT_PRODUCT_STOCK)

def product_stock(p):
    frm = p.get("from_date") or datetime.date(2000, 1, 1)
    to = p.get("to_date") or datetime.date.today()
    prods = M.Product.objects.select_related("group", "brand").order_by("group__group_name", "product_name")
    if p.get("product"):
        prods = prods.filter(pk=p["product"])
    if p.get("group"):
        prods = prods.filter(group_id=p["group"])
    if p.get("brand"):
        prods = prods.filter(brand_id=p["brand"])
    base = _c(M.InvoiceLine.objects.filter(product__in=prods, invoice__tran_type__in=list(ST.SIGN)), p, "invoice__center_code")
    opening = {}
    for pid, t, q in base.filter(invoice__invoice_date__lt=frm).values_list("product_id", "invoice__tran_type").annotate(q=Sum("quantity")):
        opening[pid] = opening.get(pid, Decimal(0)) + ST.SIGN[t] * _d(q)
    period = {}
    for pid, t, q in base.filter(invoice__invoice_date__gte=frm, invoice__invoice_date__lte=to).values_list(
            "product_id", "invoice__tran_type").annotate(q=Sum("quantity")):
        period.setdefault(pid, {})[t] = _d(q)
    rows = []
    for pr in prods:
        mv = period.get(pr.pk, {})
        op = opening.get(pr.pk, Decimal(0)) + mv.get("OS", 0)       # opening stock brought in counts as opening
        if not op and not mv and p.get("hide_empty", True):
            continue
        close = op + mv.get("PH", 0) + mv.get("RT", 0) + mv.get("TI", 0) - mv.get("SL", 0) - mv.get("DM", 0) \
            - mv.get("PR", 0) - mv.get("TO", 0)
        rows.append({"group": pr.group.group_name, "brand": pr.brand.brand_name if pr.brand_id else "",
                     "product": pr.product_name, "model": pr.model_no, "opening": op,
                     "purchase": mv.get("PH", 0), "return": mv.get("RT", 0), "sales": mv.get("SL", 0),
                     "damage": mv.get("DM", 0), "preturn": mv.get("PR", 0), "tin": mv.get("TI", 0),
                     "tout": mv.get("TO", 0), "closing": close, "value": close * _d(pr.purchase_price),
                     "alert": "LOW" if pr.stock_alert and close <= pr.stock_alert else "",
                     "size": SH.size_text(pr), "ctnpcs": SH.stock_text(close, pr) if SH.is_tile(pr) else "",
                     "sft": (close * SH.sft_per_pc(pr)).quantize(Decimal("0.01")) if SH.is_tile(pr) else Decimal(0)})
    if SH.is_tiles():                    # Tiles: size, closing stock in ctn + pcs and in sft
        cols = [("group", "Group", "text"), ("brand", "Brand", "text"), ("product", "Product", "text"), ("size", "Size", "text"),
                ("opening", "Opening pcs", "num"), ("purchase", "Purchase", "num"), ("return", "Return", "num"),
                ("sales", "Sales", "num"), ("damage", "Damage", "num"), ("preturn", "Pur. Return", "num"),
                ("closing", "Closing pcs", "num"), ("ctnpcs", "Closing ctn + pcs", "text"), ("sft", "Closing sft", "num"),
                ("value", "Value (cost)", "num"), ("alert", "", "text")]
        return {"columns": cols, "rows": rows,
                "totals": _totals(rows, ["opening", "purchase", "return", "sales", "damage", "preturn", "closing", "sft", "value"])}
    cols = [("group", "Group", "text"), ("brand", "Brand", "text"), ("product", "Product", "text"), ("model", "Model", "text"),
            ("opening", "Opening", "num"), ("purchase", "Purchase", "num"), ("return", "Return", "num"),
            ("sales", "Sales", "num"), ("damage", "Damage", "num"), ("preturn", "Pur. Return", "num"), ("tin", "Transfer In", "num"), ("tout", "Transfer Out", "num"),
            ("closing", "Closing", "num"),
            ("value", "Value (cost)", "num"), ("alert", "", "text")]
    return {"columns": cols, "rows": rows,
            "totals": _totals(rows, ["opening", "purchase", "return", "sales", "damage", "preturn", "tin", "tout", "closing",
                                     "value"])}


# ------------------------------------------------------------------ clients (RPT_CLIENTS)

def clients(p):
    from sales.models import Clients
    qs = Clients.objects.filter(client_id__startswith="C")
    if p.get("center"):
        qs = qs.filter(center_code=p["center"])
    cen = _centers()
    rows = [{"code": c.customer_code, "id": c.client_id, "name": c.client_name, "father": c.client_father_name,
             "mobile": c.client_mobile or c.client_phone, "address": c.client_present_address,
             "center": f"{cen.get(c.center_code, '')} ({c.center_code})"} for c in qs.order_by("-client_id")]
    return {"columns": [("code", "Customer No", "text"), ("id", "Client", "text"), ("name", "Name", "text"),
                        ("father", "Father", "text"), ("mobile", "Mobile", "text"), ("address", "Address", "text"),
                        ("center", "Branch", "text")], "rows": rows, "totals": {}}


# ------------------------------------------------------------------ deposits (RPT_DEPOSIT / RPT_DEPOSIT_REPORT)

def deposits(p):
    qs = _range(M.Deposit.objects.select_related("customer"), "deposit_date", p)
    if p.get("center"):
        qs = qs.filter(center_code=p["center"])
    if p.get("customer"):
        qs = qs.filter(customer_id=p["customer"])
    emp, cen = _emp_names(), _centers()
    rows = [{"date": d.deposit_date, "memo": d.memo_no, "code": d.customer.customer_code,
             "name": d.customer.client_name, "center": cen.get(d.center_code, d.center_code),
             "narration": d.narration or ("Deposit" if d.amount > 0 else ""),
             "in": d.amount if d.amount > 0 else 0, "out": -d.amount if d.amount < 0 else 0,
             "by": emp.get(d.entered_by, d.entered_by)} for d in qs.order_by("deposit_date", "day_serial")]
    out = {"columns": [("date", "Date", "date"), ("memo", "Memo No", "text"), ("code", "Customer No", "text"),
                       ("name", "Name", "text"), ("center", "Branch", "text"), ("narration", "Narration", "text"),
                       ("in", "Deposit", "num"), ("out", "Withdrawn", "num"), ("by", "Received By", "text")],
           "rows": rows, "totals": _totals(rows, ["in", "out"])}
    if p.get("customer"):
        out["note"] = f"Deposit balance now: {ST.deposit_balance(p['customer']):,.2f}"
    return out


# ------------------------------------------------------------------ installments received (RPT_INST_RCV)

def installments(p):
    qs = _range(M.EmiReceive.objects.select_related("customer", "invoice"), "entry_date", p)
    if p.get("employee"):
        qs = qs.filter(entered_by=p["employee"])
    if p.get("center"):
        qs = qs.filter(center_code=p["center"])
    if p.get("customer"):
        qs = qs.filter(customer_id=p["customer"])
    emp, cen = _emp_names(), _centers()
    rows = [{"date": r.entry_date, "memo": r.memo_no, "code": r.customer.customer_code, "name": r.customer.client_name,
             "center": cen.get(r.center_code, r.center_code), "sale": r.invoice.invoice_no, "amount": r.amount,
             "penalty": r.penalty, "by": emp.get(r.entered_by, r.entered_by)}
            for r in qs.order_by("entry_date", "day_serial")]
    return {"columns": [("date", "Date", "date"), ("memo", "Memo No", "text"), ("code", "Customer No", "text"),
                        ("name", "Name", "text"), ("center", "Branch", "text"), ("sale", "Sale", "text"),
                        ("amount", "Installment", "num"), ("penalty", "Penalty", "num"), ("by", "Received By", "text")],
            "rows": rows, "totals": _totals(rows, ["amount", "penalty"])}


# ------------------------------------------------------------------ installment due (RPT_INST_DUE)

def installment_due(p):
    """from the EMI schedule: installments due by the date and not (fully) paid"""
    from django.db.models import Count, Min
    ason = p.get("date") or datetime.date.today()
    qs = M.EmiSchedule.objects.filter(due_date__lte=ason, invoice__payment_status="I").exclude(status="P")
    if p.get("center"):
        qs = qs.filter(invoice__center_code=p["center"])
    if p.get("customer"):
        qs = qs.filter(invoice__customer_id=p["customer"])
    agg = qs.values("invoice_id").annotate(n=Count("pk"), amt=Sum(F("amount") - F("paid_amount")), first=Min("due_date"))
    invs = {i.pk: i for i in M.Invoice.objects.filter(pk__in=[a["invoice_id"] for a in agg]).select_related("customer")}
    cen = _centers()
    rows = []
    for a in agg:
        inv = invs[a["invoice_id"]]
        inst = inv.schedule.count()
        paid_no = inv.schedule.filter(status="P").count()
        rows.append({"code": inv.customer.customer_code, "name": inv.customer.client_name,
                     "mobile": inv.customer.client_mobile or inv.customer.client_phone or "",
                     "center": cen.get(inv.center_code, inv.center_code), "sale": inv.invoice_no,
                     "inst": inst, "paid_no": paid_no, "due_no": a["n"], "since": a["first"],
                     "late": (ason - a["first"]).days, "due": a["amt"], "total_due": inv.total_due})
    rows.sort(key=lambda r: (r["center"], -r["late"]))
    return {"columns": [("code", "Customer No", "text"), ("name", "Name", "text"), ("mobile", "Mobile", "text"),
                        ("center", "Branch", "text"), ("sale", "Sale", "text"), ("inst", "No. of Inst.", "num"),
                        ("paid_no", "Inst. Paid", "num"), ("due_no", "Inst. Due", "num"), ("since", "Due Since", "date"),
                        ("late", "Days Late", "num"), ("due", "Due Amount", "num"), ("total_due", "Total Balance", "num")],
            "rows": rows, "totals": _totals(rows, ["due", "total_due"]), "note": f"As on {ason:%d-%m-%Y}"}


# ------------------------------------------------------------------ pass book / customer account (RPT_CUST_PASBOOK, RPT_CUST_REG)

def pass_book(p):
    inv = None
    if p.get("invoice"):
        inv = _c(M.Invoice.objects.filter(invoice_no=p["invoice"], tran_type="SL"), p).select_related("customer").first()
    elif p.get("customer"):
        inv = _c(M.Invoice.objects.filter(customer_id=p["customer"], tran_type="SL"), p).order_by("-invoice_date").first()
    if not inv:
        return {"columns": [], "rows": [], "totals": {}, "note": "Give a client or a sales invoice."}
    c = inv.customer
    head = [("Customer No", c.customer_code), ("Name", c.client_name), ("Father", c.client_father_name or ""),
            ("Mobile", c.client_mobile or c.client_phone or ""), ("Address", c.client_present_address or ""),
            ("Branch", _centers().get(inv.center_code, inv.center_code)), ("Sale", f"{inv.invoice_no} of {inv.invoice_date:%d-%m-%Y}"),
            ("Sales type", inv.get_sales_type_display())]
    lines = [{"product": str(ln.product), "qty": ln.quantity, "rate": ln.rate, "amount": ln.net_price} for ln in inv.lines.all()]
    plans = [{"amount": pl.repay_amount, "freq": pl.get_frequency_display(), "from": pl.from_date, "inst": pl.installments,
              "total": pl.total_repay, "last": pl.expiry_date} for pl in inv.emi_plans.all()]
    sched = [{"no": s.inst_no, "date": s.due_date, "amount": s.amount, "paid": s.paid_amount, "on": s.paid_date,
              "status": s.get_status_display()} for s in inv.schedule.order_by("inst_no")]
    emp = _emp_names()
    bal = _d(inv.net_amount) - _d(inv.total_pay)
    inst = []
    for r in inv.installments.order_by("entry_date", "day_serial"):
        bal -= _d(r.amount)
        inst.append({"date": r.entry_date, "memo": r.memo_no, "amount": r.amount, "penalty": r.penalty, "balance": bal,
                     "by": emp.get(r.entered_by, r.entered_by)})
    return {"head": head, "sections": [
        ("Products", [("product", "Product", "text"), ("qty", "Quantity", "num"), ("rate", "Rate", "num"),
                      ("amount", "Amount", "num")], lines, _totals(lines, ["amount"])),
        ("Installment plan", [("amount", "Installment", "num"), ("freq", "Frequency", "text"), ("from", "From", "date"),
                              ("inst", "No.", "num"), ("total", "Total Repay", "num"), ("last", "Last Date", "date")], plans, {}),
        ("EMI schedule", [("no", "Inst. No", "num"), ("date", "Due Date", "date"), ("amount", "Amount", "num"),
                          ("paid", "Paid", "num"), ("on", "Paid On", "date"), ("status", "Status", "text")],
         sched, _totals(sched, ["amount", "paid"])),
        ("Installments received", [("date", "Date", "date"), ("memo", "Memo No", "text"), ("amount", "Amount", "num"),
                                   ("penalty", "Penalty", "num"), ("balance", "Balance Due", "num"),
                                   ("by", "Received By", "text")], inst, _totals(inst, ["amount", "penalty"]))],
        "note": f"Total {inv.net_amount:,.2f}  ·  down payment {inv.total_pay:,.2f}  ·  due now {inv.total_due:,.2f}"}


# ------------------------------------------------------------------ books (RPT_BOOK_*)

def _book_details(tran_type):
    def run(p):
        qs = _range(M.BookTranLine.objects.filter(tran__tran_type=tran_type).select_related("tran", "book"), "tran__tran_date", p)
        if p.get("book"):
            qs = qs.filter(book_id=p["book"])
        if p.get("center"):
            qs = qs.filter(tran__center_code=p["center"])
        cen = _centers()
        rows = [{"date": ln.tran.tran_date, "no": ln.tran.tran_no, "center": cen.get(ln.tran.center_code, ln.tran.center_code),
                 "book": str(ln.book), "qty": ln.quantity, "unit": ln.unit, "price": ln.price,
                 "amount": _d(ln.price) * ln.quantity, "from": ln.from_leaf, "to": ln.to_leaf}
                for ln in qs.order_by("tran__tran_date", "tran__tran_no")]
        cols = [("date", "Date", "date"), ("no", "No", "text")]
        if tran_type != "PH":
            cols.append(("center", "Branch", "text"))
        cols += [("book", "Book", "text"), ("qty", "Quantity", "num"), ("unit", "Unit", "text")]
        cols += [("price", "Price", "num"), ("amount", "Amount", "num")] if tran_type == "PH" else \
                [("from", "From Leaf", "text"), ("to", "To Leaf", "text")]
        return {"columns": cols, "rows": rows, "totals": _totals(rows, ["qty", "amount"])}
    return run


def book_stock(p):
    books = M.Book.objects.all()
    if p.get("book"):
        books = books.filter(pk=p["book"])
    rows = []
    for b in books:
        q = {t: _d(b.lines.filter(tran__tran_type=t).aggregate(s=Sum("quantity"))["s"]) for t in ("PH", "IS", "DM")}
        rows.append({"book": str(b), "type": b.get_book_type_display(), "ph": q["PH"], "is": q["IS"], "dm": q["DM"],
                     "stock": q["PH"] - q["IS"] - q["DM"]})
    return {"columns": [("book", "Book", "text"), ("type", "Type", "text"), ("ph", "Purchased", "num"),
                        ("is", "Issued", "num"), ("dm", "Damaged", "num"), ("stock", "In Stock", "num")],
            "rows": rows, "totals": _totals(rows, ["ph", "is", "dm", "stock"])}


# ------------------------------------------------------------------ daily cash book (RPT_CASHBOOK / PROC_CASHBOOK)

def cash_book(p):
    """receipts and payments of the day, with how each was paid (payment type); 'net cash' counts Cash only"""
    day = p.get("date") or datetime.date.today()
    sup = _sup_names()
    types = dict(M.PaymentType.objects.values_list("code", "name"))
    kinds = dict(M.PaymentType.objects.values_list("code", "kind"))

    def by(code):
        return types.get(code or "C", "Cash")
    inc, cost = [], []
    for i in _c(M.Invoice.objects.filter(invoice_date=day, total_pay__gt=0), p).select_related("customer"):
        who = i.customer.client_name if i.customer_id else sup.get(i.supplier_id, i.supplier_id)
        if i.tran_type == "SL" and kinds.get(i.payment_type, "C") != "D":
            inc.append({"head": "Sales", "source": who, "particular": i.invoice_no + (f" ({i.payment_ref})" if i.payment_ref else ""),
                        "by": by(i.payment_type), "code": i.payment_type or "C", "amount": i.total_pay})
        elif i.tran_type == "PH":
            cost.append({"head": "Purchase", "particular": f"{i.invoice_no} {who}", "by": "Cash", "code": "C", "amount": i.total_pay})
        elif i.tran_type == "PR":
            inc.append({"head": "Purchase return refund", "source": who, "particular": i.invoice_no,
                        "by": by(i.payment_type), "code": i.payment_type or "C", "amount": i.total_pay})
        elif i.tran_type == "RT":
            cost.append({"head": "Sales return refund", "particular": f"{i.invoice_no} {who}", "by": "Cash", "code": "C", "amount": i.total_pay})
    for r in _c(M.EmiReceive.objects.filter(entry_date=day), p).select_related("customer", "invoice"):
        if kinds.get(r.payment_type, "C") == "D":
            continue
        inc.append({"head": "Installment", "source": r.customer.client_name, "particular": f"{r.invoice.invoice_no} memo {r.memo_no}",
                    "by": by(r.payment_type), "code": r.payment_type or "C", "amount": _d(r.amount) + _d(r.penalty)})
    for d in _c(M.Deposit.objects.filter(deposit_date=day, source="DEP"), p).select_related("customer"):
        inc.append({"head": "Deposit", "source": d.customer.client_name, "particular": f"memo {d.memo_no}",
                    "by": by(d.payment_type), "code": d.payment_type or "C", "amount": d.amount})
    from finance.models import General_Ledger
    gl = dict(General_Ledger.objects.values_list("gl_code", "gl_name"))
    for t in _c(M.CashTran.objects.filter(tran_date=day), p).prefetch_related("lines").select_related("customer", "purchase"):
        if t.tran_type == "GEN":
            for ln in t.lines.all():
                row = {"head": f"{ln.gl_code} {gl.get(ln.gl_code, '')}", "source": "", "particular": ln.narration or t.narration,
                       "by": "Cash", "code": "C", "amount": ln.amount}
                (inc if ln.receive_payment == "R" else cost).append(row)
        elif t.tran_type == "BIL":
            cost.append({"head": "Supplier bill", "particular": f"{t.purchase.invoice_no} {sup.get(t.purchase.supplier_id, '')}",
                         "by": "Cash", "code": "C", "amount": t.amount})
        elif t.tran_type == "DEP":
            cost.append({"head": "Deposit closure", "particular": t.customer.client_name if t.customer_id else "",
                         "by": "Cash", "code": "C", "amount": t.amount})
    for a in _c(M.SalaryAdvance.objects.filter(adv_date=day), p):
        cost.append({"head": "Salary advance", "particular": a.narration or str(a.emp_id), "by": by(a.payment_type),
                     "code": a.payment_type or "C", "amount": a.amount})
    for s in _c(M.SalarySheet.objects.filter(pay_date=day), p):
        net = sum(_d(x.net_pay) for x in s.lines.all())
        cost.append({"head": "Salary", "particular": f"{s.salary_month:%B %Y} ({s.lines.count()} employees)",
                     "by": by(s.payment_type), "code": s.payment_type or "C", "amount": net})
    ti, tc = sum(_d(r["amount"]) for r in inc), sum(_d(r["amount"]) for r in cost)
    cash_in = sum(_d(r["amount"]) for r in inc if kinds.get(r["code"], "C") == "C")
    cash_out = sum(_d(r["amount"]) for r in cost if kinds.get(r["code"], "C") == "C")
    per = {}
    for r in inc:
        per[r["by"]] = per.get(r["by"], Decimal(0)) + _d(r["amount"])
    split = ", ".join(f"{k} {v:,.2f}" for k, v in per.items())
    return {"sections": [
        ("Receipts (income)", [("head", "Head", "text"), ("source", "From", "text"), ("particular", "Particular", "text"),
                               ("by", "Paid By", "text"), ("amount", "Amount", "num")], inc, {"amount": ti}),
        ("Payments (cost)", [("head", "Head", "text"), ("particular", "Particular", "text"), ("by", "Paid By", "text"),
                             ("amount", "Amount", "num")], cost, {"amount": tc})],
        "note": f"{day:%d-%m-%Y}: receipts {ti:,.2f} ({split or 'none'}), payments {tc:,.2f}; "
                f"cash in hand from the day {cash_in - cash_out:,.2f}"}


# ------------------------------------------------------------------ salary

def salary_sheet(p):
    from django.db.models import Sum as S_
    emp = _emp_names()
    qs = _c(M.SalaryLine.objects.select_related("sheet"), p, "sheet__center_code")
    if p.get("sheet"):
        qs = qs.filter(sheet__sheet_no=p["sheet"])
    else:
        qs = _range(qs, "sheet__salary_month", p)
    if p.get("employee"):
        qs = qs.filter(emp_id=p["employee"])
    rows = [{"month": f"{ln.sheet.salary_month:%b %Y}", "emp": emp.get(ln.emp_id, ln.emp_id), "basic": ln.basic,
             "allow": ln.allowance, "ded": ln.deduction, "adv": ln.advance_adjust, "net": ln.net_pay,
             "paid": ln.sheet.pay_date, "sign": ""} for ln in qs.order_by("sheet__salary_month", "id")]
    return {"columns": [("month", "Month", "text"), ("emp", "Employee", "text"), ("basic", "Salary", "num"),
                        ("allow", "Bonus / Allow.", "num"), ("ded", "Deduction", "num"), ("adv", "Advance Back", "num"),
                        ("net", "Net Pay", "num"), ("paid", "Paid On", "date"), ("sign", "Signature", "text")],
            "rows": rows, "totals": _totals(rows, ["basic", "allow", "ded", "adv", "net"])}


def salary_advance(p):
    emp = _emp_names()
    ids = set(_c(M.SalaryAdvance.objects, p).values_list("emp_id", flat=True)) | set(
        _c(M.SalaryLine.objects.filter(advance_adjust__gt=0), p, "sheet__center_code").values_list("emp_id", flat=True))
    if p.get("employee"):
        ids = {p["employee"]}
    rows = []
    for eid in ids:
        moves = [(a.adv_date, f"Advance {a.adv_no}", a.amount, 0) for a in _c(M.SalaryAdvance.objects.filter(emp_id=eid), p)]
        moves += [(ln.sheet.pay_date, f"Salary {ln.sheet.salary_month:%b %Y}", 0, ln.advance_adjust)
                  for ln in _c(M.SalaryLine.objects.filter(emp_id=eid, advance_adjust__gt=0), p, "sheet__center_code")
                  .select_related("sheet")]
        bal = Decimal(0)
        for d, what, give, back in sorted(moves, key=lambda m: m[0]):
            if p.get("to_date") and d > p["to_date"]:
                continue
            bal += _d(give) - _d(back)
            if p.get("from_date") and d < p["from_date"]:
                continue
            rows.append({"emp": emp.get(eid, eid), "date": d, "what": what, "give": give, "back": back, "bal": bal})
    rows.sort(key=lambda r: (r["emp"], r["date"]))
    return {"columns": [("emp", "Employee", "text"), ("date", "Date", "date"), ("what", "Particular", "text"),
                        ("give", "Advance Given", "num"), ("back", "Taken Back", "num"), ("bal", "Balance", "num")],
            "rows": rows, "totals": _totals(rows, ["give", "back"])}


# ------------------------------------------------------------------ the list

# ------------------------------------------------------------------ party statements (PostgreSQL functions)

def install_sql():
    """create / update the functions of pos/sql/pos_functions.sql"""
    from pathlib import Path

    from django.db import connection
    sql = (Path(__file__).resolve().parent / "sql" / "pos_functions.sql").read_text(encoding="utf-8")
    with connection.cursor() as c:
        c.execute(sql)


def _call(fn, party, p):
    """rows of a statement function (installed on first use if it is missing)"""
    from django.db import ProgrammingError, connection, transaction
    args = [party, p.get("from_date"), p.get("to_date"), p.get("center")]
    sql = f"SELECT row_no, tran_date, particular, ref_no, debit, credit, balance FROM {fn}(%s, %s, %s, %s)"
    try:
        with transaction.atomic(), connection.cursor() as c:
            c.execute(sql, args)
            return c.fetchall()
    except ProgrammingError as e:
        if "does not exist" not in str(e):
            raise
    install_sql()
    with connection.cursor() as c:
        c.execute(sql, args)
        return c.fetchall()


def _statement(fn, party, p, dr_word, cr_word):
    if not party:
        return {"columns": [("msg", "Choose", "text")], "rows": [{"msg": "Choose the party first."}], "totals": {}}
    rows = []
    for no, d, what, ref, dr, cr, bal in _call(fn, party, p):
        if no == 1 and d is None and not dr and not cr:        # no From Date: no opening line
            continue
        bal = _d(bal)
        rows.append({"date": d, "what": what, "ref": ref or "", "dr": dr or 0, "cr": cr or 0,
                     "bal": abs(bal), "side": dr_word if bal > 0 else (cr_word if bal < 0 else "")})
    tot = _totals(rows, ["dr", "cr"])
    if rows:
        tot["bal"] = rows[-1]["bal"]            # closing balance (its Dr / Cr is on the last line)
    return {"columns": [("date", "Date", "date"), ("what", "Particular", "text"), ("ref", "Ref No", "text"),
                        ("dr", "Debit", "num"), ("cr", "Credit", "num"), ("bal", "Balance", "num"), ("side", "", "text")],
            "rows": rows, "totals": tot}


def customer_statement(p):
    """customer account: balance Dr = the customer owes, Cr = paid in advance"""
    return _statement("fn_pos_customer_statement", p.get("customer"), p, "Dr", "Cr")


def supplier_statement(p):
    """supplier account: balance Cr = we owe the supplier, Dr = paid in advance"""
    return _statement("fn_pos_supplier_statement", p.get("supplier"), p, "Cr", "Dr")


# ------------------------------------------------------------------ product profit / loss (PostgreSQL function)

def product_profit(p):
    """profit per product for the period: net sales (after discounts and returns) - cost of sales (FIFO or
    weighted average) - damaged stock; plus the stock left and its value. Data: fn_pos_product_profit."""
    from django.db import connection

    from . import sales_settings as SS
    method = p.get("method") or SS.cost_method()
    sql = ("SELECT product_code, product_name, group_name, sold_qty, net_sales, cost_of_sales, gross_profit, margin_pct,"
           " ret_qty, dmg_qty, dmg_cost, net_profit, close_qty, close_value FROM fn_pos_product_profit(%s, %s, %s, %s, %s)")
    args = [p.get("from_date"), p.get("to_date"), p.get("center"),
            int(p["product"]) if str(p.get("product") or "").isdigit() else None, method]
    try:
        with connection.cursor() as c:
            c.execute(sql, args)
            data = c.fetchall()
    except Exception:
        install_sql()
        with connection.cursor() as c:
            c.execute(sql, args)
            data = c.fetchall()
    rows = []
    for code, name, grp, sq, ns, cs, gp, mg, rq, dq, dc, np_, cq, cv in data:
        if p.get("group") and str(grp or "") != str(p["group"]) and not str(p["group"]).isdigit():
            continue
        rows.append({"code": code, "name": name, "group": grp or "", "qty": sq or 0, "sales": ns or 0, "cost": cs or 0,
                     "gross": gp or 0, "margin": f"{mg:.2f}%" if mg is not None else "", "ret": rq or 0,
                     "dmg": dc or 0, "net": np_ or 0, "stock": cq or 0, "value": cv or 0})
    if p.get("group") and str(p["group"]).isdigit():
        names = set(M.ProductGroup.objects.filter(pk=p["group"]).values_list("group_name", flat=True))
        rows = [r for r in rows if r["group"] in names]
    tot = _totals(rows, ["qty", "sales", "cost", "gross", "ret", "dmg", "net", "stock", "value"])
    if tot.get("sales"):
        tot["margin"] = f"{_d(tot['gross']) * 100 / _d(tot['sales']):.2f}%"
    return {"columns": [("code", "ID", "text"), ("name", "Product", "text"), ("group", "Group", "text"),
                        ("qty", "Sold Qty", "num"), ("sales", "Net Sales", "num"), ("cost", "Cost of Sales", "num"),
                        ("gross", "Gross Profit", "num"), ("margin", "Margin", "text"), ("ret", "Returned", "num"),
                        ("dmg", "Damage Cost", "num"), ("net", "Net Profit", "num"), ("stock", "Stock Left", "num"),
                        ("value", "Stock Value", "num")],
            "rows": rows, "totals": tot,
            "note": f"Costing: {dict(SS.COST_METHODS)[method]}. Net sales = sales after discount less returns. "
                    "Net profit = gross profit less the cost of damaged stock."}


NO_CENTER = {"book_stock", "book_purchase"}     # head office books: not per branch

def customer_due(p):
    """Customer Due Report, one flat table: Customer Name | Invoice No | Product | Qty | Price | Disc % | Discount |
    Total Price (line, after discount) |
    Invoice Total | Total Paid | Total Due. The customer name is on the customer's first line, the invoice no and
    its total / paid / due on the invoice's first line; a total line per customer and for the report.
    Show: all invoices (default) or only invoices with something due. As on a date (sales, payments, returns
    up to then). The walk-in customer (always paid in full) is left out.
      invoice total = sale amount after discount - sales returned (less cash refunded)
      paid          = paid at sale + installments / dues received;   due = invoice total - paid"""
    from django.db.models import F
    upto = p.get("date") or datetime.date.today()
    only_due = p.get("show") == "DUE"
    sales = _c(M.Invoice.objects.filter(tran_type="SL", invoice_date__lte=upto, customer__isnull=False), p) \
        .exclude(customer_id="C000000").select_related("customer").order_by("invoice_date", "invoice_no")
    if p.get("customer"):
        sales = sales.filter(customer_id=p["customer"])
    if p.get("stype") == "EMI":
        sales = sales.filter(sales_type="EMI")
    elif p.get("stype") == "NOR":
        sales = sales.exclude(sales_type="EMI")
    sales = list(sales)
    ids = [s.pk for s in sales]
    lines_of = {}
    for ln in M.InvoiceLine.objects.filter(invoice_id__in=ids).select_related("product").order_by("id"):
        lines_of.setdefault(ln.invoice_id, []).append(ln)
    recv = dict(M.EmiReceive.objects.filter(invoice_id__in=ids, entry_date__lte=upto).values_list("invoice_id")
                .annotate(s=Sum("amount")).values_list("invoice_id", "s"))
    rets = dict(M.Invoice.objects.filter(tran_type="RT", invoice_date__lte=upto, reference_no__in=[s.invoice_no for s in sales])
                .values_list("reference_no").annotate(s=Sum(F("net_amount") - F("total_pay"))).values_list("reference_no", "s"))
    clients = {}
    for s in sales:
        ret = _d(rets.get(s.invoice_no))
        value = _d(s.net_amount) - ret
        paid = _d(s.total_pay) + _d(recv.get(s.pk))
        due = value - paid
        if only_due and due <= Decimal("0.005"):
            continue
        clients.setdefault(s.customer_id, (s.customer, []))[1].append((s, ret, value, paid, due))
    order = sorted(clients.items(), key=lambda kv: (-sum(x[4] for x in kv[1][1]), kv[1][0].client_name))
    rows, invs = [], []
    for n, (cid, (c, inv)) in enumerate(order, start=1):
        first_of_client = True
        for s, ret, value, paid, due in inv:
            lines = [(f"{ln.product.product_name}" + (f" {ln.product.model_no}" if ln.product.model_no and ln.product.model_no not in ln.product.product_name else ""),
                      ln.quantity, ln.rate, _d(ln.discount_rate) or None,
                      _d(ln.total_discount) or (_d(ln.total_price) - _d(ln.net_price)) or None, ln.net_price)
                     for ln in lines_of.get(s.pk, [])]
            disc = sum(_d(x[5]) for x in lines) - _d(s.net_amount)
            if disc > Decimal("0.005"):                   # a discount on the whole invoice (besides the line discounts)
                lines.append(("Less invoice discount", None, None, None, disc, -disc))
            if ret:
                lines.append(("Less returned", None, None, None, None, -ret))
            lines = lines or [("-", None, None, None, None, None)]
            for j, (prod, q, price, dpct, damt, tot) in enumerate(lines):
                row = {"rowtype": "line", "no": n if first_of_client else "",
                       "customer": f"{c.client_name} ({cid})" if first_of_client else "",
                       "invoice": f"{s.invoice_no} · {s.invoice_date:%d-%m-%Y}" + (" · EMI" if s.sales_type == "EMI" else "") if j == 0 else "",
                       "product": prod, "qty": q, "price": price, "dpct": dpct, "disc": damt, "total": tot}
                if j == 0:
                    row.update({"inv_total": value, "paid": paid, "due": due})
                rows.append(row)
                first_of_client = False
            invs.append({"inv_total": value, "paid": paid, "due": due})
        cdue = sum(x[4] for x in inv)
        rows.append({"rowtype": "sub", "no": "", "customer": f"Total of {c.client_name}"
                     + (" (paid more than owed: refund / advance)" if cdue < 0 else ""),
                     "invoice": f"{len(inv)} invoice{'s' if len(inv) > 1 else ''}",
                     "inv_total": sum(x[2] for x in inv), "paid": sum(x[3] for x in inv), "due": sum(x[4] for x in inv)})
    cols = [("customer", "Customer Name", "text"), ("invoice", "Invoice No", "text"), ("product", "Product", "wrap"),
            ("qty", "Qty", "num"), ("price", "Price", "num"), ("dpct", "Disc %", "num"), ("disc", "Discount", "num"),
            ("total", "Total Price", "num"),
            ("inv_total", "Invoice Total", "num"), ("paid", "Total Paid", "num"), ("due", "Total Due", "num")]
    return {"columns": cols, "rows": rows, "totals": _totals(invs, ["inv_total", "paid", "due"]),
            "note": f"{len(order)} customer{'s' if len(order) != 1 else ''}, {len(invs)} invoice{'s' if len(invs) != 1 else ''}"
                    f"{' with due' if only_due else ''} as on {upto:%d-%m-%Y}"
                    + ("" if p.get("center") else " · all branches") }


REPORTS = OrderedDict([
    ("product_stock", {"title": "Product Stock Report", "oracle": "FRM_PARA_STOCKDTL / RPT_PRODUCT_STOCK",
                       "params": [P_FROM, P_TO, P_GROUP, P_BRAND, P_PRODUCT], "fn": product_stock, "landscape": True}),
    ("product_damage", {"title": "Product Damage Report", "oracle": "FRM_PARA_DAMAGEDTL / RPT_DAMAGE",
                        "params": [P_FROM, P_TO, P_SUPPLIER, P_PRODUCT], "fn": _tran_details("DM", "supplier")}),
    ("product_return", {"title": "Product Return Report", "oracle": "FRM_PARA_RETURNDTL / RPT_RETURN",
                        "params": [P_FROM, P_TO, P_CUSTOMER, P_PRODUCT], "fn": _tran_details("RT", "customer")}),
    ("product_sales", {"title": "Product Sales Report", "oracle": "FRM_PARA_SALESDTL / RPT_SALES",
                       "params": [P_FROM, P_TO, P_CUSTOMER, P_PRODUCT], "fn": _tran_details("SL", "customer"), "landscape": True}),
    ("product_application", {"title": "Products Application Report", "oracle": "FRM_PARA_TRANDTL / RPT_APPLICATION",
                             "params": [P_FROM, P_TO, P_CUSTOMER, P_PRODUCT], "fn": _tran_details("AP", "customer")}),
    ("product_purchase", {"title": "Product Purchase Report", "oracle": "FRM_PARA_PURDTL / RPT_PURCHASE",
                          "params": [P_FROM, P_TO, P_SUPPLIER, P_PRODUCT], "fn": _tran_details("PH", "supplier")}),
    ("purchase_return", {"title": "Purchase Return Report", "oracle": "",
                         "params": [P_FROM, P_TO, P_SUPPLIER, P_PRODUCT], "fn": _tran_details("PR", "supplier")}),
    ("salary_sheet", {"title": "Salary Sheet", "oracle": "", "params": [("sheet", "Salary Sheet", "sheet"), P_FROM, P_TO, P_EMPLOYEE],
                      "fn": salary_sheet, "landscape": True}),
    ("salary_advance", {"title": "Advance Salary Statement", "oracle": "", "params": [P_FROM, P_TO, P_EMPLOYEE],
                        "fn": salary_advance}),
    ("product_profit", {"title": "Product Profit / Loss", "oracle": "",
                        "params": [P_FROM, P_TO, P_GROUP, P_PRODUCT, ("method", "Costing method", "method")],
                        "fn": product_profit, "landscape": True}),
    ("customer_due", {"title": "Customer Due Report", "oracle": "",
                      "params": [("date", "As on Date", "date"), P_CUSTOMER, ("stype", "Sale Type", "stype"),
                                 ("show", "Show", "dueshow")],
                      "fn": customer_due, "paper": "legal"}),       # prints on Legal paper
    ("customer_statement", {"title": "Customer Account Statement", "oracle": "", "params": [P_CUSTOMER, P_FROM, P_TO],
                            "fn": customer_statement}),
    ("supplier_statement", {"title": "Supplier Account Statement", "oracle": "", "params": [P_SUPPLIER, P_FROM, P_TO],
                            "fn": supplier_statement}),
    ("pass_book", {"title": "Customer Pass Book", "oracle": "FRM_PARA_PASSBOOK / RPT_CUST_PASBOOK",
                   "params": [P_CUSTOMER, P_SALE], "fn": pass_book}),
    ("customer_deposit", {"title": "Customer Deposit Report", "oracle": "FRM_PARA_DEPDTL / RPT_DEPOSIT",
                          "params": [P_FROM, P_TO, P_CENTER, P_CUSTOMER], "fn": deposits}),
    ("customer_installment", {"title": "Customer Installment Report", "oracle": "FRM_PARAM_INSTRCVDTL / RPT_INST_RCV",
                              "params": [P_FROM, P_TO, P_CENTER, P_EMPLOYEE, P_CUSTOMER], "fn": installments}),
    ("book_stock", {"title": "Book Stock Report", "oracle": "FRM_PARA_BKSTOCKDTL", "params": [P_BOOK], "fn": book_stock}),
    ("book_issue", {"title": "Book Issue Report", "oracle": "FRM_PARA_BKISSDTL / RPT_BOOK_ISSDTL",
                    "params": [P_FROM, P_TO, P_BOOK, P_CENTER], "fn": _book_details("IS")}),
    ("book_purchase", {"title": "Book Purchase Report", "oracle": "FRM_PARA_BKPURDTL / RPT_BOOK_PURDTL",
                       "params": [P_FROM, P_TO, P_BOOK], "fn": _book_details("PH")}),
    ("installment_due", {"title": "Installment Due Report", "oracle": "FRM_PARA_INSTRCVDTL / RPT_INST_DUE",
                         "params": [("date", "As On", "date"), P_CENTER, P_CUSTOMER], "fn": installment_due, "landscape": True}),
    ("book_damage", {"title": "Book Damage Report", "oracle": "FRM_PARA_BKDAMDTL / RPT_BOOK_DAMDTL",
                     "params": [P_FROM, P_TO, P_BOOK, P_CENTER], "fn": _book_details("DM")}),
    ("customer_account", {"title": "Customer Account Report", "oracle": "FRM_PARA_CUSTOREG / RPT_CUST_REG",
                          "params": [P_CUSTOMER, P_SALE], "fn": pass_book}),
    ("cash_book", {"title": "Daily Cash Book", "oracle": "FRM_PARA_CASHBOOK / RPT_CASHBOOK", "params": [P_DATE],
                   "fn": cash_book}),
    ("clients", {"title": "Clients Report", "oracle": "FRM_PARA_CLIENTS / RPT_CLIENTS", "params": [P_CENTER],
                 "fn": clients}),
])


def choices(kind):
    """lists of the parameter boxes"""
    if kind == "customer":
        from sales.models import Clients
        return [(c, f"{n} ({c})") for c, n in scope(Clients.objects.filter(client_id__startswith="C")).order_by("client_name")
                .values_list("client_id", "client_name")]
    if kind == "supplier":
        from engine.screens import LOVS
        try:
            return LOVS["supplier"]()
        except Exception:
            return []
    if kind == "employee":
        from engine.screens import LOVS
        try:
            return LOVS["employee"]()
        except Exception:
            return []
    if kind == "product":
        return [(str(p.pk), str(p)) for p in M.Product.objects.all()]
    if kind == "group":
        return [(str(g.pk), g.group_name) for g in M.ProductGroup.objects.all()]
    if kind == "brand":
        return [(str(b.pk), b.brand_name) for b in M.Brand.objects.all()]
    if kind == "center":
        return [(c.center_code, str(c)) for c in M.Center.objects.all()]
    if kind == "book":
        return [(str(b.pk), str(b)) for b in M.Book.objects.all()]
    if kind == "dueshow":
        return [("DUE", "Only invoices with due")]
    if kind == "stype":
        return [("NOR", "Cash sale (due)"), ("EMI", "EMI sale")]
    if kind == "method":
        from . import sales_settings as SS
        return SS.COST_METHODS
    if kind == "sheet":
        return [(str(s.sheet_no), f"{s.sheet_no} - {s.salary_month:%B %Y}") for s in scope(M.SalarySheet.objects.all())[:200]]
    if kind == "sale":
        return [(i.invoice_no, f"{i.invoice_no} {i.customer.client_name if i.customer_id else ''}")
                for i in scope(M.Invoice.objects.filter(tran_type="SL")).select_related("customer").order_by("-invoice_date")[:3000]]
    return []


# a parameter list that follows another one on the same report: kind -> parent kind. Picking the client shows
# only that client's invoices, the group only its products, the branch only its clients.
FOLLOW = {"sale": "customer", "product": "group", "customer": "center"}


def groups(kind):
    """{option value: parent value} of a following list (see FOLLOW)"""
    if kind == "sale":
        return {i: c or "" for i, c in scope(M.Invoice.objects.filter(tran_type="SL"))
                .values_list("invoice_no", "customer_id")}
    if kind == "product":
        return {str(p): str(g or "") for p, g in M.Product.objects.values_list("pk", "group_id")}
    if kind == "customer":
        from sales.models import Clients
        return {c: (b or "") for c, b in scope(Clients.objects.filter(client_id__startswith="C"))
                .values_list("client_id", "center_code") if b not in ("0",)}
    return {}
