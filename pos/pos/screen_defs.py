"""POS screens: one Screen(...) per Oracle form of MENU.mmb (engine/screens.py serves them).

Ported triggers (FRM_*.fmb):
* numbers: invoices <type>+6 digits (SL000001 ...), book transactions PH/IS/DM+6, client 6 digits + serial in the
  center, center / group / book / transaction = MAX+1 (PRE-INSERT)
* product lines: product -> rate, unit, stock (POST-CHANGE); quantity over the stock is refused for sales and
  damage (FUN_PRODUCT_STOCK); discount % not over 100; amount = qty x rate - discount
* EMI sale: plan (INSTREPAY) from date = sale date + 7 / 30 days, total = amount x installments, last date
* paid from deposit: the amount is taken from the customer's deposit (DEPINFO row -amount), not over the balance
* EMI receive: memo no. must be a leaf of a memo book issued to the center (BOKTRANDTL IS, BOOK_INFO_TYPE M),
  once only; the sale's payment status turns P (paid) when nothing is due (PRO_PAYMENT_STATUS)
* deposit: memo no. once only, the date not after today
* book issue / damage: not over the book stock (FUN_BOOK_STOCK)
* transaction entry: GEN ledger lines, BIL purchase bill payment (supplier), DEP deposit closure (customer)
Every record that moves money or stock is posted to Accounts (pos/accounting.py).
"""
import datetime
from decimal import Decimal

from django.db.models import Max, Q
from django.urls import reverse

from engine import screens as S
from engine.screens import Child, Screen, dec, next_number, register

from . import accounting as A
from . import models as M
from . import emi as EMI
from . import sales_settings as SS
from . import shop as SH
from . import stock as ST

POS = "POS"
SETUP = "Administration › Setup › POS"


# --------------------------------------------------------------------------- helpers

def _request():
    from core.audit import _request as r
    return r.get()


def _app_user():
    req = _request()
    if req is not None and getattr(req, "user", None) and req.user.is_authenticated:
        return (req.session.get("app_user_id") or req.user.username)[:20]
    return "SYSTEM"


def _my_employee():
    """the employee of the logged-in user (default 'entered by')"""
    req = _request()
    try:
        from hr.models import employee_of
        e = employee_of(req.user) if req else None
        return str(e.emp_id) if e else ""
    except Exception:
        return ""


def _my_center():
    """the center of the logged-in user's employee (Employees Entry): the default center of every entry"""
    from core import branch as B
    return B.entry_center()


def _type_number(model, field, prefix, type_field, type_value):
    """<prefix> || LPAD(NVL(MAX(SUBSTR(no,3,6)),0)+1,6,0) of one type"""
    best = 0
    for v in model.objects.filter(**{type_field: type_value}).values_list(field, flat=True):
        tail = (v or "")[len(prefix):]
        if tail.isdigit():
            best = max(best, int(tail))
    return f"{prefix}{best + 1:06d}"


def _rows(fs):
    """saved / kept lines of a formset (cleaned data), deleted and empty ones left out"""
    out = []
    for f in fs.forms:
        cd = getattr(f, "cleaned_data", None) or {}
        if not cd or cd.get("DELETE") or not S.row_has_data(f):
            continue
        if "ctn" in cd and "sft_rate" in cd and cd.get("product") is not None:     # a Tiles line (shop.py)
            p = cd["product"]
            if SH.is_tile(p):
                v = SH.line_values(p, cd.get("ctn"), cd.get("pcs"), cd.get("sft_rate"))
            else:
                v = {"quantity": dec(cd.get("pcs")), "rate": dec(cd.get("sft_rate"))}
            cd["quantity"], cd["rate"] = v["quantity"], v["rate"]
        out.append(cd)
    return out


def _customer_label(c):
    return f"{c.client_name} ({c.client_id})" if c else ""


# --------------------------------------------------------------------------- lists (LOVs)

def _lov_center():
    return [(c.center_code, f"{c.center_name} ({c.center_code})") for c in M.Center.objects.filter(status="A")]


def _lov_gl():
    """leaf ledgers of the chart of accounts (transaction heads)"""
    from finance.models import General_Ledger
    return [(g, f"{g} - {n}") for g, n in General_Ledger.objects.filter(is_leaf_node=True, is_active=True)
            .order_by("gl_code").values_list("gl_code", "gl_name")]


def _lov_invoices(tran_type, **extra):
    def f():
        from core import branch as B
        qs = B.scope(M.Invoice.objects.filter(tran_type=tran_type, **extra).select_related("customer"))
        return [(i.invoice_no, f"{i.invoice_no} {i.invoice_date:%d-%m-%Y} {i.customer.client_name if i.customer_id else i.supplier_id}")
                for i in qs.order_by("-invoice_date", "-invoice_no")[:2000]]
    return f


def _lov_payment(with_deposit=True):
    def f():
        qs = M.PaymentType.objects.filter(active=True)
        if not with_deposit:
            qs = qs.exclude(kind="D")
        out = [(p.code, p.name) for p in qs]
        return out or [("C", "Cash")]
    return f


def _pay_kind(code):
    return M.PaymentType.objects.filter(code=code or "C").values_list("kind", flat=True).first() or "C"


def _invoice_parties(tran_type, field):
    """{invoice no: client id / supplier id}: an invoice list follows the client (supplier) of the form"""
    def f():
        from core import branch as B
        return {n: str(p or "") for n, p in B.scope(M.Invoice.objects.filter(tran_type=tran_type)).values_list("invoice_no", field)}
    return f


# the invoice lists of the entry pages show only the invoices of the client / supplier chosen on the page
S.LOV_PARENT.update({
    "application": ("customer", _invoice_parties("AP", "customer_id")),
    "sale": ("customer", _invoice_parties("SL", "customer_id")),
    "purchase": ("supplier_id", _invoice_parties("PH", "supplier_id")),
})

S.LOVS.update({
    "center": _lov_center, "gl": _lov_gl,
    "payment": _lov_payment(True), "payment_in": _lov_payment(False),
    "application": _lov_invoices("AP"),
    "sale": _lov_invoices("SL"),
    "purchase": _lov_invoices("PH"),
    "unit": lambda: [(u, u) for u in M.UNITS],
})


# --------------------------------------------------------------------------- setup: centers, products, books

def _next_branch_code(o=None):
    """branch codes start at 101 (100 = head office)"""
    used = [int(c) for c in M.Center.objects.values_list("center_code", flat=True) if str(c).isdigit()]
    from appauth.models import Branch
    used += list(Branch.objects.values_list("branch_code", flat=True))
    return str(max([100, *used]) + 1)


register(Screen(
    key="pos_center", title="Branch Entry", oracle="FRM_CENTER_INFO.fmx", model=M.Center,
    fields=["center_name", "address", "location", "category", "opened_on", "emp_id", "phone1", "phone2", "fax",
            "email", "weekly_holiday", "status", "closure_date"],
    labels={"center_name": "Branch Name", "address": "Address", "location": "Location / Area", "category": "Branch Type",
            "opened_on": "Opened On", "emp_id": "Branch Manager (Employee)", "phone1": "Phone 1", "phone2": "Phone 2",
            "fax": "Fax", "email": "Email", "weekly_holiday": "Weekly Holiday", "status": "Status",
            "closure_date": "Closed On"},
    lov={"emp_id": "employee"}, choices={"weekly_holiday": M.WEEK_DAYS},
    required=["center_name"], key_field="center_code", key_label="Branch Code",
    new_key=_next_branch_code,
    sections=[("Branch", ["center_name", "address", "location", "category", "opened_on", "emp_id", "status", "closure_date"]),
              ("Contact", ["phone1", "phone2", "fax", "email", "weekly_holiday"])],
    list_columns=[("Branch Code", "center_code"), ("Branch Name", "center_name"), ("Address", "address"),
                  ("Manager", lambda o: A._emp_name(o.emp_id) if o.emp_id else ""), ("Phone", "phone1"),
                  ("Users", lambda o: _branch_users(o.center_code)), ("Status", "status")],
    search=["center_code__icontains", "center_name__icontains", "location__icontains"], order=["center_code"],
    icon="fas fa-code-branch", group=SETUP,
    after_save=lambda o, r, n: _center_branch(o, r),
    readonly=[("Users of this branch", lambda o: _branch_users(o.center_code)),
              ("Employees", lambda o: _branch_emps(o.center_code))],
    note="A branch keeps its own entries, stock and accounts. Users work in the branch of their employee "
         "(Employees Entry > Branch). The branch code is given on save (101, 102 ...; 100 = Head Office).",
))


def _branch_emps(code):
    from hr.models import Employee
    return Employee.objects.filter(center_code=code, active="Y").count()


def _branch_users(code):
    from hr.models import Employee
    return Employee.objects.filter(center_code=code).exclude(user=None).count()


def _center_branch(obj, request):
    from core import branch as B
    B.ensure_branch(obj, request.user.username[:20])


def _product_fill(value, request, price="sales_price"):
    p = M.Product.objects.filter(pk=value).first() if str(value).isdigit() else None
    if not p:
        return {}
    stock = ST.product_stock(p.pk, center=_my_center())
    out = {"rate": getattr(p, price), "unit": p.unit, "info": f"{p.product_name}: stock {stock:g} {p.unit}"}
    if p.stock_alert and stock <= p.stock_alert:
        out["info"] += f" (alert level {p.stock_alert:g})"
    return out


def find_product(code, active_only=True):
    """barcode first, then product ID, then a name that only one product has"""
    code = (code or "").strip()
    if not code:
        return None
    qs = M.Product.objects.all()
    if active_only:
        qs = qs.filter(active=True)
    p = qs.filter(barcode=code).first() or qs.filter(product_code=code).first()
    if not p and len(code) >= 3:                   # the search fields of Sales & Print Settings
        from .sales_settings import product_search
        hits = list(product_search(qs, code)[:2])
        p = hits[0] if len(hits) == 1 else None
    return p


def _scan_product(price="sales_price"):
    def scan(code, request):
        p = find_product(code)
        if not p:
            return {"error": "no active product with this barcode / ID"}
        stock = ST.product_stock(p.pk, center=_my_center())
        return {"key": "product", "inc": "quantity",
                "row": {"product": [p.pk, str(p)], "unit": p.unit, "rate": getattr(p, price), "quantity": 1},
                "info": f"{p.product_name} (stock {stock:g} {p.unit})"}
    return scan


register(Screen(
    key="pos_product_group", title="Product Group", oracle="", model=M.ProductGroup, mode="grid",
    fields=["group_name", "status"], labels={"group_name": "Group Name", "status": "Status"},
    required=["group_name"], numbers={"group_code": lambda o: int(S.next_code(M.ProductGroup, "group_code"))},
    grid_readonly=[("Group ID", lambda o: o.group_code), ("Products", lambda o: o.products.count() if o.pk else "")],
    grid_extra=3, grid_filters=[("q", "Search", ["group_name__icontains"], "search")], order=["group_name"],
    icon="fas fa-layer-group", group=SETUP, note="Groups of products (e.g. Mobile, TV, Fridge). Products are added "
                                                 "in Product Entry.",
))


register(Screen(
    key="pos_brand", title="Brand", oracle="", model=M.Brand, mode="grid",
    fields=["brand_name", "company", "country", "phone", "remarks", "status"],
    labels={"brand_name": "Brand Name", "company": "Company / Importer", "country": "Country", "phone": "Phone",
            "remarks": "Remarks", "status": "Status"},
    required=["brand_name"], numbers={"brand_code": lambda o: int(S.next_code(M.Brand, "brand_code"))},
    grid_readonly=[("Brand ID", lambda o: o.brand_code), ("Products", lambda o: o.products.count() if o.pk else "")],
    grid_extra=3, grid_filters=[("q", "Search", ["brand_name__icontains", "company__icontains", "country__icontains"], "search")],
    order=["brand_name"], icon="fas fa-copyright", group=SETUP,
    note="Brands of the products (e.g. RAK, Akij, Walton). Pick the brand on Product Entry.",
))


def _product_barcode_fill(value, request):
    p = M.Product.objects.filter(barcode=value).first() if value else None
    if not p:
        return {"info": "New barcode: fill in the product and save."}
    if "/new" in request.META.get("HTTP_REFERER", ""):
        return {"goto": reverse("engine:screen_edit", args=["pos_product", p.pk])}
    return {"info": f"This barcode is {p.product_name} ({p.product_code})."}


def _product_clean(form, sets, obj):
    cd = form.cleaned_data
    errs = []
    bc = (cd.get("barcode") or "").strip()
    if bc and M.Product.objects.filter(barcode=bc).exclude(pk=obj.pk if obj else None).exists():
        errs.append(f"Barcode {bc} is already given to another product.")
    return errs


register(Screen(
    key="pos_product", title="Product Entry", oracle="FRM_PROD_INFO.fmx", model=M.Product,
    fields=["barcode", "product_name", "group", "brand", "model_no", "unit", "purchase_price", "sales_price", "stock_alert",
            "active"],
    labels={"barcode": "Barcode (scan)", "product_name": "Product Name", "group": "Product Group", "brand": "Brand",
            "model_no": "Model No", "unit": "Unit", "purchase_price": "Purchase Price", "sales_price": "Sales Price",
            "stock_alert": "Alert Quantity", "active": "Active"},
    lov={"unit": "unit"}, required=["product_name", "group"], key_field="product_code", key_label="Product ID",
    numbers={"product_code": lambda o: S.next_code(M.Product, "product_code")},
    store={"barcode": lambda o: (o.barcode or "").strip() or o.product_code},
    initial=lambda r: {"unit": "Pcs", "active": True, "barcode": r.GET.get("barcode", "")},
    fill={"barcode": _product_barcode_fill}, clean=_product_clean,
    readonly=[("Stock now", lambda o: f"{ST.product_stock(o.pk):g} {o.unit}")],
    links=[("Print barcode labels", "fas fa-barcode", lambda o: reverse("pos:product_labels") + f"?ids={o.pk}", True)],
    list_columns=[("Product ID", "product_code"), ("Barcode", "barcode"), ("Product", "product_name"),
                  ("Group", lambda o: o.group.group_name), ("Brand", lambda o: o.brand.brand_name if o.brand_id else ""),
                  ("Sales Price", "sales_price"),
                  ("Stock", lambda o: ST.product_stock(o.pk)), ("Active", lambda o: "Yes" if o.active else "No")],
    search=["barcode__iexact", "product_code__iexact", "product_name__icontains", "model_no__icontains",
            "group__group_name__icontains", "brand__brand_name__icontains"],
    order=["product_name"], icon="fas fa-box", group=SETUP,
    note="Scan the barcode first: a barcode already saved opens that product. With no barcode the product ID is "
         "used as its barcode (print it with Print barcode labels).",
))


register(Screen(
    key="pos_book", title="Book Entry Form", oracle="FRM_BOOK_INFO.fmx", model=M.Book, mode="grid",
    fields=["book_name", "book_type", "purpose"], labels={"book_name": "Book Name", "book_type": "Book Type",
                                                          "purpose": "Book Purpose"},
    required=["book_name"], numbers={"book_code": lambda o: f"{int(S.next_code(M.Book, 'book_code')):02d}"},
    grid_readonly=[("Book ID", lambda o: o.book_code), ("Stock", lambda o: ST.book_stock(o.pk))],
    grid_extra=5, grid_filters=[("q", "Search", ["book_name__icontains"], "search")], order=["book_code"],
    icon="fas fa-book", group=SETUP, note="Memo books (receipts) are issued to branches; their leaf numbers are the "
                                          "memo numbers of installments and deposits.",
))


# --------------------------------------------------------------------------- customers (Clients Entry / Edit Form)

def _client_numbers():
    from sales.models import Clients

    def client_id(o):
        best = 0
        for v in Clients.objects.filter(client_id__startswith="C").values_list("client_id", flat=True):
            if v[1:].isdigit():
                best = max(best, int(v[1:]))
        return f"C{best + 1:06d}"

    def serial(o):
        best = 0
        for v in Clients.objects.filter(center_code=o.center_code).values_list("client_center_serial", flat=True):
            v = str(v if v is not None else "").strip()
            if v.isdigit():
                best = max(best, int(v))
        return f"{best + 1:06d}"

    def branch(o):                      # the customer's accounts branch = the branch it belongs to
        from core import branch as B
        return B.branch_code(o.center_code or _my_center())
    return {"client_id": client_id, "client_center_serial": serial, "branch_code": branch,
            "app_user_id": lambda o: _app_user(), "client_type": lambda o: o.client_type or "CCL"}


def _client_after_save(obj, request, is_new):
    A.party_account(request, "customer", obj.client_id, obj.client_name, obj.client_present_address, obj.client_phone)


def _build_client_screen():
    from sales.models import Clients
    return Screen(
        key="pos_client", title="Clients Entry Form", oracle="FRM_CLIENT_INFO.fmx", model=Clients,
        fields=["client_name", "center_code", "client_father_name", "client_mother_name", "client_sex",
                "client_date_of_birth", "client_religion", "client_marital_status", "client_blood_group",
                "client_education", "client_national_id", "client_nationality", "client_occupation",
                "client_occupation_address", "client_phone", "client_mobile", "client_email",
                "client_present_address", "client_permanent_address", "client_monthly_income",
                "client_annual_income", "client_joining_date", "client_status", "client_entered_by", "client_comments"],
        labels={"client_name": "Client Name", "center_code": "Branch", "client_father_name": "Father's Name",
                "client_mother_name": "Mother's Name", "client_sex": "Gender", "client_date_of_birth": "Birth Date",
                "client_religion": "Religion", "client_marital_status": "Marital Status",
                "client_blood_group": "Blood Group", "client_education": "Education", "client_national_id": "NID No",
                "client_nationality": "Nationality", "client_occupation": "Occupation",
                "client_occupation_address": "Occupation Address", "client_phone": "Phone",
                "client_mobile": "Mobile", "client_email": "E-mail", "client_present_address": "Present Address",
                "client_permanent_address": "Permanent Address", "client_monthly_income": "Monthly Income",
                "client_annual_income": "Annual Income", "client_joining_date": "Opening Date",
                "client_status": "Status", "client_entered_by": "Entered By", "client_comments": "Remarks"},
        lov={"center_code": "center", "client_entered_by": "employee"},
        required=["client_name", "center_code"], numbers=_client_numbers(),
        badge="client_id", badge_label="Client",
        initial=lambda r: {"client_joining_date": datetime.date.today(), "client_entered_by": _my_employee(),
                           "client_nationality": "Bangladeshi"},
        sections=[("Client", ["client_name", "center_code", "client_father_name", "client_mother_name", "client_sex",
                              "client_date_of_birth", "client_religion", "client_marital_status", "client_blood_group",
                              "client_education", "client_national_id", "client_nationality"]),
                  ("Contact & work", ["client_phone", "client_mobile", "client_email", "client_present_address",
                                      "client_permanent_address", "client_occupation", "client_occupation_address",
                                      "client_monthly_income", "client_annual_income"]),
                  ("Account", ["client_joining_date", "client_status", "client_entered_by", "client_comments"])],
        children=[Child(
            model=M.CustomerNominee, prefix="nominee", title="Nominee / contact persons", parent_key="client_id",
            link="customer_id",
            fields=["name", "relationship", "birth_date", "father_name", "mother_name", "spouse_name", "nid",
                    "mobile", "address"],
            labels={"name": "Name", "relationship": "Relationship", "birth_date": "Birth Date",
                    "father_name": "Father", "mother_name": "Mother", "spouse_name": "Spouse", "nid": "NID",
                    "mobile": "Mobile", "address": "Address"},
            required=["name"], auto_id="serial")],
        delete_children=True, after_save=_client_after_save,
        list_columns=[("Client", "client_id"), ("Customer No", lambda o: o.customer_code), ("Name", "client_name"),
                      ("Branch", "center_code"), ("Mobile", "client_mobile"), ("Phone", "client_phone")],
        search=["client_id__icontains", "client_name__icontains", "client_mobile__icontains",
                "client_phone__icontains", "client_national_id__icontains"],
        order=["-client_id"], icon="fas fa-user-friends", group=SETUP,
        note="The client gets a customer account in Accounts when saved.",
    )


register(_build_client_screen())


# --------------------------------------------------------------------------- invoices (sales / purchase / ...)

def _invoice_store_lines():
    def total(r):
        return (dec(r.quantity) * dec(r.rate)).quantize(Decimal("0.01"))

    def disc(r):
        return (total(r) * dec(r.discount_rate) / 100).quantize(Decimal("0.01"))
    return {"total_price": total, "total_discount": disc, "net_price": lambda r: total(r) - disc(r),
            "cost_rate": lambda r: r.cost_rate or (r.product.purchase_price if r.product_id else 0),
            "unit": lambda r: r.unit or (r.product.unit if r.product_id else "Pcs")}


LINE_CALC = {"amount": ("Amount", "v('quantity')*v('rate')"),
             "net": ("Net", "v('quantity')*v('rate')*(1-v('discount_rate')/100)")}


def _lines(tran_type, price="sales_price", extra_fields=()):
    return Child(
        model=M.InvoiceLine, prefix="lines", title="Products", parent_key="id", link="invoice_id",
        fields=["product", "unit", "quantity", "rate", "discount_rate", *extra_fields],
        labels={"product": "Product", "unit": "Unit", "quantity": "Quantity", "rate": "Rate",
                "discount_rate": "Discount %", "serial_no": "Serial No", "service_end": "Warranty To"},
        lov={"unit": "unit"}, calc=LINE_CALC, totals=["quantity", "amount", "net"],
        required=["product", "quantity", "rate"], store=_invoice_store_lines(),
        fill={"product": lambda v, r: _product_fill(v, r, price)},
        scan=_scan_product(price),
    )


def _check_lines(form, sets, obj, tran_type, check_stock):
    errs = []
    rows = _rows(sets["lines"]) if "lines" in sets else []
    if tran_type in ("RT", "PR"):              # returns: lines left at 0 are not returned (not saved)
        rows = [cd for cd in rows if dec(cd.get("quantity")) > 0]
        if not rows:
            errs.append("Give the quantity returned on at least one line.")
    if not rows and tran_type not in ("AP", "RT", "PR"):
        errs.append("Give at least one product line.")
    want = {}
    for cd in rows:
        if dec(cd.get("discount_rate")) > 100:
            errs.append("Discount percent can not be greater than 100.")
        if dec(cd.get("quantity")) <= 0:
            errs.append("Quantity must be more than 0.")
        p = cd.get("product")
        if p:
            want[p] = want.get(p, Decimal(0)) + dec(cd.get("quantity"))
    if check_stock:
        center = (obj.center_code if obj is not None and obj.pk and obj.center_code else "") or _my_center()
        for p, q in want.items():
            have = ST.product_stock(p.pk, exclude_invoice=obj.pk if obj else None, center=center)
            if have <= 0:
                errs.append(f"{p.product_name}: out of stock.")
            elif q > have:
                errs.append(f"{p.product_name}: quantity {q:g} is more than the stock {have:g}.")
    return errs, rows


def refresh_invoice(inv):
    """totals from the lines, what is due (paid now + installments / bills paid later), payment status"""
    from django.db.models import Sum
    agg = inv.lines.aggregate(q=Sum("quantity"), t=Sum("total_price"), d=Sum("total_discount"), n=Sum("net_price"))
    inv.total_quantity, inv.total_price = agg["q"] or 0, agg["t"] or 0
    inv.total_discount, inv.net_amount = agg["d"] or 0, agg["n"] or 0
    inv.discount_rate = (dec(inv.total_discount) * 100 / dec(inv.total_price)).quantize(Decimal("0.01")) if inv.total_price else 0
    later = (ST.emi_received(inv.pk) + ST.sales_returned(inv.invoice_no)) if inv.tran_type == "SL" else \
        (ST.bills_paid(inv.pk) + ST.purchase_returned(inv.invoice_no)) if inv.tran_type == "PH" else 0
    paid = dec(inv.total_pay) + dec(later)
    net = dec(inv.net_amount)
    inv.total_due = max(net - paid, Decimal(0))
    inv.advance_balance = max(paid - net, Decimal(0))
    if inv.tran_type == "SL":
        inv.payment_status = "P" if inv.total_due == 0 else "I"
    M.Invoice.objects.filter(pk=inv.pk).update(
        total_quantity=inv.total_quantity, total_price=inv.total_price, total_discount=inv.total_discount,
        net_amount=inv.net_amount, discount_rate=inv.discount_rate, total_due=inv.total_due,
        advance_balance=inv.advance_balance, payment_status=inv.payment_status)
    return inv


def apply_costing(inv):
    """cost of each line that takes stock out (sale, damage, transfer out), by the costing method of
    Sales & Print Settings (FIFO or weighted average) - the accounts' cost of goods sold then matches the
    Product Profit / Loss report. The cost comes from the PostgreSQL function fn_pos_unit_cost."""
    if inv.tran_type not in ("SL", "DM", "TO"):
        return
    from django.db import connection

    from . import sales_settings as SS
    from .reports import install_sql
    method = SS.cost_method()
    qty = {}
    for ln in inv.lines.all():
        qty[ln.product_id] = qty.get(ln.product_id, Decimal(0)) + dec(ln.quantity)
    sql = "SELECT fn_pos_unit_cost(%s, %s, %s, %s, %s, %s)"
    matched = set()
    if method == "SERIAL":
        # a line with a serial no costs what that unit was bought for; the other lines go FIFO
        for ln in inv.lines.all():
            if not (ln.serial_no or "").strip():
                continue
            cost = _sql_value("SELECT fn_pos_serial_cost(%s, %s, %s)", [ln.product_id, ln.serial_no, ln.quantity])
            if cost is not None:
                M.InvoiceLine.objects.filter(pk=ln.pk).update(cost_rate=cost)
                qty[ln.product_id] -= dec(ln.quantity)
                matched.add(ln.pk)
    for pid, q in qty.items():
        if q <= 0:
            continue
        args = [pid, inv.center_code, inv.invoice_date, q, method, inv.pk]
        try:
            with connection.cursor() as c:
                try:
                    c.execute(sql, args)
                except Exception:
                    install_sql()                        # first use: the function is not there yet
                    c.execute(sql, args)
                unit = c.fetchone()[0]
        except Exception:
            continue                                     # keep the purchase price already on the line
        if unit is not None:
            M.InvoiceLine.objects.filter(invoice=inv, product_id=pid).exclude(pk__in=matched).update(cost_rate=unit)


def _sql_value(sql, args):
    from django.db import connection

    from .reports import install_sql
    try:
        with connection.cursor() as c:
            try:
                c.execute(sql, args)
            except Exception:
                install_sql()
                c.execute(sql, args)
            row = c.fetchone()
            return row[0] if row else None
    except Exception:
        return None


def _invoice_after_save(obj, request, is_new):
    refresh_invoice(obj)
    apply_costing(obj)
    if obj.tran_type == "PH":
        # the product's purchase price = its last purchase rate (cost of later sales and damages)
        for ln in obj.lines.all():
            if dec(ln.rate) > 0:
                M.Product.objects.filter(pk=ln.product_id).update(purchase_price=ln.rate)
    if obj.tran_type == "SL":
        # paid from the customer's deposit (FRM_SALSE_INFO_EMI KEY-COMMIT: DEPINFO -TOTAL_PAY)
        M.Deposit.objects.filter(invoice=obj, source="SALE").delete()
        if _pay_kind(obj.payment_type) == "D" and dec(obj.total_pay) > 0:
            M.Deposit.objects.create(customer=obj.customer, center_code=obj.center_code, deposit_date=obj.invoice_date,
                                     memo_no=obj.invoice_no, amount=-dec(obj.total_pay), entered_by=obj.entered_by,
                                     narration="Amount deduction from deposit", source="SALE", invoice=obj)
    A.post_invoice(request, obj)
    if obj.tran_type == "SL" and obj.sales_type == "EMI":
        EMI.build(obj)
    if obj.tran_type == "RT" and obj.reference_no:
        _after_sales_return(obj.reference_no)


def _after_sales_return(ref):
    """a return against a sale: the sale's due goes down; an EMI sale's unpaid installments are worked out again"""
    for sale in M.Invoice.objects.filter(tran_type="SL", invoice_no=ref):
        refresh_invoice(sale)
        if sale.sales_type == "EMI":
            EMI.revise(sale)


def _invoice_after_delete(obj):
    req = _request()
    A.cancel(req, obj, f"POS {obj.invoice_no} deleted")
    if obj.tran_type == "RT" and obj.reference_no:      # the sale's due (and EMI installments) go back up
        from django.db import transaction
        ref_rt = obj.reference_no
        transaction.on_commit(lambda: _after_sales_return(ref_rt))
    if obj.tran_type == "PR" and obj.reference_no:      # the purchase's due goes back up
        from django.db import transaction
        ref = obj.reference_no
        transaction.on_commit(lambda: [refresh_invoice(i) for i in M.Invoice.objects.filter(tran_type="PH", invoice_no=ref)])


def _customer_fill(value, request):
    from sales.models import Clients
    c = Clients.objects.filter(pk=value).first()
    if not c:
        return {"error": "Client not found"}
    dep = ST.deposit_balance(c.client_id)
    out = {"master": {}, "info": f"{c.client_name}, {c.client_present_address or ''} - deposit balance {dep:,.2f}"}
    if not _my_center():                  # the user's own center comes first; else the client's center
        out["master"]["center_code"] = c.center_code or ""
    return out


def _invoice_screen(key, title, oracle, tran_type, *, sales_type=None, party="customer", price="sales_price",
                    check_stock=False, extra_master=(), extra_children=(), line_fields=(), clean=None, note="",
                    icon="fas fa-file-invoice", labels=None, lov=None, party_required=True, extra_links=()):
    base = {"tran_type": tran_type}
    if sales_type:
        base["sales_type"] = sales_type
    party_fields = ["customer", "center_code"] if party == "customer" else ["supplier_id", "center_code"]
    fields = ["invoice_date", *party_fields, *extra_master, "entered_by", "remarks"]
    lbl = {"invoice_date": "Date", "customer": "Client", "center_code": "Branch", "supplier_id": "Supplier",
           "reference_no": "Reference No", "entered_by": "Entered By", "remarks": "Remarks",
           "payment_type": "Payment Type", "payment_ref": "Trx ID / Ref No", "total_pay": "Paid Now",
           "sales_type": "Sales Type"}
    lbl.update(labels or {})
    lv = {"center_code": "center", "supplier_id": "supplier", "entered_by": "employee", "payment_type": "payment"}
    lv.update(lov or {})

    def _clean(form, sets, obj):
        errs, rows = _check_lines(form, sets, obj, tran_type, check_stock)
        cd = form.cleaned_data
        if party == "customer" and not cd.get("customer"):
            errs.append("Give the client.")
        if party == "supplier" and party_required and not cd.get("supplier_id"):
            errs.append("Give the supplier.")
        if dec(cd.get("total_pay")) < 0:
            errs.append("Paid amount can not be negative.")
        if clean:
            errs += clean(form, sets, obj, rows) or []
        return errs

    def party_name(o):
        if o.customer_id:
            return o.customer.client_name
        if o.supplier_id:
            try:
                from hr.models import Supplier
                n = Supplier.objects.filter(st_supplier_id=o.supplier_id).values_list("supp_name", flat=True).first()
            except Exception:
                n = None
            return f"{n} ({o.supplier_id})" if n else o.supplier_id
        return ""

    return Screen(
        key=key, title=title, oracle=oracle, model=M.Invoice, base_filter=base,
        fields=fields, labels=lbl, lov=lv,
        choices={"sales_type": M.SALES_TYPES},
        required=["invoice_date"], badge="invoice_no", badge_label="No",
        numbers={"invoice_no": lambda o, t=tran_type: _type_number(M.Invoice, "invoice_no", t, "tran_type", t)},
        store={"tran_type": lambda o, t=tran_type: t, **({"sales_type": lambda o, st=sales_type: st} if sales_type else {})},
        initial=lambda r: {"invoice_date": datetime.date.today(), "entered_by": _my_employee(), "payment_type": "C"},
        readonly=[("Total", lambda o: f"{o.net_amount:,.2f}"), ("Due", lambda o: f"{o.total_due:,.2f}"),
                  ("Accounts voucher", lambda o: f"{o.voucher_batch} ({o.voucher_date:%d-%m-%Y})" if o.voucher_batch else "-")],
        fill={"customer": _customer_fill} if party == "customer" else {},
        children=[_lines(tran_type, price, line_fields), *extra_children],
        clean=_clean, after_save=_invoice_after_save, after_delete=_invoice_after_delete, delete_children=True,
        links=[*extra_links, ("Print", "fas fa-print", lambda o: reverse("pos:invoice_print", args=[o.pk]))],
        list_columns=[("No", "invoice_no"), ("Date", "invoice_date"),
                      ("Client" if party == "customer" else "Supplier", party_name),
                      ("Total", "net_amount"), ("Paid", "total_pay"), ("Due", "total_due")],
        search=["invoice_no__icontains", "customer__client_name__icontains", "customer__client_id__icontains",
                "supplier_id__icontains", "reference_no__icontains"],
        order=["-invoice_date", "-invoice_no"], icon=icon, group=POS, blank_open=True, note=note,
    )


def _sale_clean(form, sets, obj, rows):
    errs = []
    cd = form.cleaned_data
    c = cd.get("customer")
    ref = (cd.get("reference_no") or "").strip()
    if ref:
        app = M.Invoice.objects.filter(tran_type="AP", invoice_no=ref).first()
        if not app:
            errs.append(f"Application {ref} not found.")
        elif c and app.customer_id != c.pk:
            errs.append(f"Application {ref} is of another client.")
    net = sum(dec(r.get("quantity")) * dec(r.get("rate")) * (1 - dec(r.get("discount_rate")) / 100) for r in rows)
    if dec(cd.get("total_pay")) > net + Decimal("0.005"):
        errs.append("Paid now can not be more than the total.")
    if _pay_kind(cd.get("payment_type")) == "D" and c:
        bal = ST.deposit_balance(c.client_id, exclude_invoice=obj.pk if obj else None)
        if dec(cd.get("total_pay")) > bal:
            errs.append(f"The client's deposit balance is {bal:,.2f}: not enough to pay {dec(cd.get('total_pay')):,.2f}.")
    return errs


def _plan_errors(sets):
    plans = [p for p in (_rows(sets["plan"]) if "plan" in sets else [])]
    if not plans:
        return ["Give the EMI plan: no. of installments and weekly / monthly (the amount is worked out)."]
    errs = []
    for p in plans:
        if int(p.get("installments") or 0) <= 0:
            errs.append("EMI plan: no. of installments must be more than 0.")
        if dec(p.get("repay_amount")) < 0:
            errs.append("EMI plan: the installment amount can not be less than 0.")
    return errs


def _emi_sale_clean(form, sets, obj, rows):
    errs = _sale_clean(form, sets, obj, rows)
    errs += _plan_errors(sets)
    net = sum(dec(r.get("quantity")) * dec(r.get("rate")) * (1 - dec(r.get("discount_rate")) / 100) for r in rows)
    if not errs and net - dec(form.cleaned_data.get("total_pay")) <= 0:
        errs.append("Nothing is left for installments (the down payment covers the total): use Cash Sale.")
    return errs


def _emi_setup_clean(form, sets, obj):
    return _plan_errors(sets)


def _plan_child():
    return Child(
        model=M.EmiPlan, prefix="plan", title="EMI plan (installments)", parent_key="id", link="invoice_id",
        fields=["installments", "frequency", "from_date", "repay_amount"],
        labels={"installments": "No. of Installments", "frequency": "Frequency", "from_date": "First Installment On",
                "repay_amount": "Installment Amount"},
        choices={"frequency": M.FREQUENCY}, defaults={"frequency": "M"},
        calc={"total": ("Total Repay", "v('repay_amount')*v('installments')")},
        required=["installments"], auto_id="plan_no", display=["repay_amount"],
        store={"total_repay": lambda r: dec(r.repay_amount) * int(r.installments or 0)},
        note="Give the no. of installments and the frequency: the installment amount ((total - down payment) / "
             "installments, rounded up), the first date (sale date + 1 day / 7 days / 1 month) and the schedule are "
             "made by themselves.")


def _schedule_child():
    return Child(
        model=M.EmiSchedule, prefix="schedule", title="EMI schedule", parent_key="id", link="invoice_id",
        fields=["inst_no", "due_date", "amount", "paid_amount", "paid_date", "status"],
        labels={"inst_no": "Inst. No", "due_date": "Due Date", "amount": "Amount", "paid_amount": "Paid",
                "paid_date": "Paid On", "status": "Status"},
        readonly=True, order=["inst_no"], totals=["amount", "paid_amount"],
        note="Made from the plan when saved; installments received are set against it in date order.")


def _build_schedule(obj, request=None, is_new=False):
    """EMI setup saved: the schedule again from the plan(s), with what was received set against it"""
    EMI.build(obj)


def _returnable(src_type, back_type, ref, exclude=None):
    """the lines of a sale / purchase that can still come back: {product id: (product, qty left, first line)}"""
    src = M.Invoice.objects.filter(tran_type=src_type, invoice_no=ref).first() if ref else None
    if src is None:
        return None, {}
    got, first = {}, {}
    for ln in src.lines.select_related("product").order_by("id"):
        got[ln.product_id] = got.get(ln.product_id, Decimal(0)) + dec(ln.quantity)
        first.setdefault(ln.product_id, ln)
    back = {}
    for ln in M.InvoiceLine.objects.filter(invoice__tran_type=back_type, invoice__reference_no=ref).exclude(invoice_id=exclude):
        back[ln.product_id] = back.get(ln.product_id, Decimal(0)) + dec(ln.quantity)
    return src, {pid: (first[pid].product, q - back.get(pid, Decimal(0)), first[pid])
                 for pid, q in got.items() if q - back.get(pid, Decimal(0)) > 0}


def _return_fill(src_type, back_type):
    """Sales / Purchase Return: picking the invoice brings its client (supplier) and every item that can still be
    returned, at the price it was sold (bought) for. Lines not returned are cleared (x) or their quantity lowered."""
    def fill(value, request):
        src, left = _returnable(src_type, back_type, str(value or "").strip())
        if src is None:
            return {"error": "Invoice not found"}
        master = {}
        if src_type == "SL" and src.customer_id:
            master["customer"] = [src.customer_id, f"{src.customer.client_name} ({src.customer_id})"]
        if src_type == "PH" and src.supplier_id:
            master["supplier_id"] = src.supplier_id
        if src.center_code and src.center_code != "0":
            master["center_code"] = src.center_code
        rows = []
        for pid, (p, q, ln) in left.items():
            row = {"product": [p.pk, str(p)], "unit": ln.unit or p.unit, "quantity": q, "rate": ln.rate,
                   "discount_rate": ln.discount_rate}
            spp = dec(ln.sft_per_pc) or SH.sft_per_pc(p)
            if spp > 0:                          # Tiles: back as ctn + pcs at the sft rate of the sale
                per = int(ln.pcs_per_ctn or p.pcs_per_ctn or 0)
                c, l = SH.ctn_pcs(q, per)
                row.update({"ctn": c, "pcs": l, "pcs_per_ctn": per, "sft_per_pc": spp,
                            "sft_rate": dec(ln.sft_rate) or (dec(ln.rate) / spp).quantize(Decimal("0.01"))})
            else:
                row.update({"ctn": 0, "pcs": q, "pcs_per_ctn": 0, "sft_per_pc": 0, "sft_rate": ln.rate})
            rows.append(row)
        who = src.customer.client_name if src.customer_id else (src.supplier_id or "")
        if not rows:
            return {"master": master, "error": f"{src.invoice_no} ({who}): every item has been returned already."}
        return {"master": master, "children": {"lines": rows}, "replace": True,
                "info": f"{src.invoice_no} of {src.invoice_date:%d-%m-%Y}, {who}: {len(rows)} item(s) can come back. "
                        f"Clear (✕) the lines not returned, or lower the quantity."}
    return fill


def _return_cost(r):
    """a returned line costs what the sale line cost (so the profit of the sale is taken back exactly)"""
    ref = getattr(r.invoice, "reference_no", "") if r.invoice_id else ""
    if ref and r.product_id:
        ln = M.InvoiceLine.objects.filter(invoice__tran_type="SL", invoice__invoice_no=ref, product_id=r.product_id) \
            .exclude(cost_rate=0).values_list("cost_rate", flat=True).first()
        if ln:
            return ln
    return r.cost_rate or (r.product.purchase_price if r.product_id else 0)


def _drop_empty_line(row):
    """a return line left at quantity 0 is not kept"""
    if dec(row.quantity) <= 0:
        row.delete()


def _return_clean(form, sets, obj, rows):
    errs = []
    cd = form.cleaned_data
    ref = (cd.get("reference_no") or "").strip()
    sale = M.Invoice.objects.filter(tran_type="SL", invoice_no=ref).first() if ref else None
    if not sale:
        return ["Give the sales invoice no. of the products returned (Reference No)."]
    if cd.get("customer") and sale.customer_id != cd["customer"].pk:
        errs.append(f"Sale {ref} is of another client.")
    sold = {}
    for ln in sale.lines.all():
        sold[ln.product_id] = sold.get(ln.product_id, Decimal(0)) + dec(ln.quantity)
    back = {}
    for ln in M.InvoiceLine.objects.filter(invoice__tran_type="RT", invoice__reference_no=ref).exclude(
            invoice_id=obj.pk if obj else None):
        back[ln.product_id] = back.get(ln.product_id, Decimal(0)) + dec(ln.quantity)
    for r in rows:
        p = r.get("product")
        if p is None:
            continue
        left = sold.get(p.pk, Decimal(0)) - back.get(p.pk, Decimal(0))
        if p.pk not in sold:
            errs.append(f"{p.product_name} is not on sale {ref}.")
        elif dec(r.get("quantity")) > left:
            errs.append(f"{p.product_name}: only {left:g} can be returned from sale {ref}.")
    return errs


register(
    _invoice_screen("pos_application", "Application Form", "FRM_APP_INFO.fmx", "AP",
                    extra_master=["reference_no"], labels={"reference_no": "Form / Reference No"},
                    note="A client's application for products (EMI). It moves no stock and no money; the EMI sale "
                         "can name it as its reference.", icon="fas fa-file-signature"),
    _invoice_screen("pos_cash_sale", "Cash Sales Entry Form", "FRM_SALSE_INFO.fmx", "SL", sales_type="NOR",
                    check_stock=True, extra_master=["reference_no", "payment_type", "payment_ref", "total_pay"],
                    labels={"reference_no": "Application No"}, lov={"reference_no": "application"},
                    line_fields=("serial_no", "service_end"), clean=_sale_clean, icon="fas fa-cash-register"),
    _invoice_screen("pos_emi_sale", "EMI Sales Entry Form", "FRM_SALSE_INFO_EMI.fmx", "SL", sales_type="EMI",
                    check_stock=True, extra_master=["reference_no", "payment_type", "payment_ref", "total_pay"],
                    labels={"reference_no": "Application No", "total_pay": "Down Payment"},
                    lov={"reference_no": "application"}, line_fields=("serial_no",),
                    extra_children=[_plan_child(), _schedule_child()], clean=_emi_sale_clean,
                    icon="fas fa-calendar-check",
                    extra_links=[("EMI Setup", "fas fa-sliders-h",
                                  lambda o: reverse("engine:screen_edit", args=["pos_emi_setup", o.pk]), False)],
                    note="Down payment in cash or from the client's deposit; the rest is paid by installments "
                         "(Customer EMI Receive)."),
    _invoice_screen("pos_return", "Sales Return Entry", "FRM_RETURN_INFO.fmx", "RT",
                    extra_master=["reference_no", "total_pay"],
                    labels={"reference_no": "Sales Invoice No", "total_pay": "Cash Refund"},
                    lov={"reference_no": "sale"}, clean=_return_clean, icon="fas fa-undo-alt",
                    note="The products come back to stock; the amount is credited to the client's account "
                         "(less the cash refund)."),
    _invoice_screen("pos_purchase", "Product Purchase Form", "FRM_PURCHASE_INFO.fmx", "PH", party="supplier",
                    price="purchase_price", extra_master=["reference_no", "total_pay"],
                    labels={"reference_no": "Supplier Bill No", "total_pay": "Paid Now"},
                    line_fields=("serial_no",),          # serial no(s) of the units, comma separated
                    icon="fas fa-truck-loading",
                    note="Due bills are paid later with Transaction Entry (Purchase Bill)."),
    _invoice_screen("pos_damage", "Product Damage Form", "FRM_DAMAGE_INFO.fmx", "DM", party="supplier",
                    check_stock=True, extra_master=["reference_no"], labels={"reference_no": "Reference No"},
                    party_required=False, icon="fas fa-heart-broken", note="Damaged products go out of stock at their purchase price."),
)
# a purchase line costs what it was bought for
S.get("pos_purchase").children[0].store["cost_rate"] = lambda r: r.rate
S.get("pos_emi_sale").script = "pos/_emi_plan_js.html"      # installment amount / first date filled as you type


# --------------------------------------------------------------------------- purchase return (stock back to a supplier)

def _purchase_return_clean(form, sets, obj, rows):
    errs = []
    cd = form.cleaned_data
    ref = (cd.get("reference_no") or "").strip()
    pur = M.Invoice.objects.filter(tran_type="PH", invoice_no=ref).first() if ref else None
    if ref and not pur:
        return [f"Purchase {ref} not found."]
    if pur:
        if cd.get("supplier_id") and pur.supplier_id != cd["supplier_id"]:
            errs.append(f"Purchase {ref} is of another supplier.")
        bought, back = {}, {}
        for ln in pur.lines.all():
            bought[ln.product_id] = bought.get(ln.product_id, Decimal(0)) + dec(ln.quantity)
        for ln in M.InvoiceLine.objects.filter(invoice__tran_type="PR", invoice__reference_no=ref).exclude(
                invoice_id=obj.pk if obj else None):
            back[ln.product_id] = back.get(ln.product_id, Decimal(0)) + dec(ln.quantity)
        for r in rows:
            p = r.get("product")
            if p is None:
                continue
            if p.pk not in bought:
                errs.append(f"{p.product_name} is not on purchase {ref}.")
            elif dec(r.get("quantity")) > bought[p.pk] - back.get(p.pk, Decimal(0)):
                errs.append(f"{p.product_name}: only {bought[p.pk] - back.get(p.pk, Decimal(0)):g} can be returned from purchase {ref}.")
    net = sum(dec(r.get("quantity")) * dec(r.get("rate")) * (1 - dec(r.get("discount_rate")) / 100) for r in rows)
    if dec(cd.get("total_pay")) > net + Decimal("0.005"):
        errs.append("Refund received can not be more than the return total.")
    return errs


def _purchase_return_after_save(obj, request, is_new):
    _invoice_after_save(obj, request, is_new)
    for pur in M.Invoice.objects.filter(tran_type="PH", invoice_no=obj.reference_no) if obj.reference_no else []:
        refresh_invoice(pur)


register(_invoice_screen(
    "pos_purchase_return", "Purchase Return", "", "PR", party="supplier", price="purchase_price", check_stock=True,
    extra_master=["reference_no", "total_pay", "payment_type", "payment_ref"],
    labels={"reference_no": "Purchase No", "total_pay": "Refund Received", "payment_type": "Refund By"},
    lov={"reference_no": "purchase", "payment_type": "payment_in"}, clean=_purchase_return_clean,
    icon="fas fa-dolly", note="Products sent back to the supplier go out of stock; the supplier's balance goes down "
                              "(less any refund received). With a Purchase No, that purchase's due goes down too."))
S.get("pos_purchase_return").children[0].store["cost_rate"] = lambda r: r.rate
S.get("pos_purchase_return").after_save = _purchase_return_after_save

# picking the invoice on a return brings its items; zero lines dropped; a sales return costs what the sale cost
for _k, _src, _back in (("pos_return", "SL", "RT"), ("pos_purchase_return", "PH", "PR")):
    _scr = S.get(_k)
    _scr.fill = {**_scr.fill, "reference_no": _return_fill(_src, _back)}
    _scr.children[0].on_save = _drop_empty_line
S.get("pos_return").children[0].store["cost_rate"] = _return_cost
S.get("pos_return").note = ("Pick the Sales Invoice No: its client and the items that can still be returned come in, "
                            "at the sold price. Clear (✕) the lines not returned or lower the quantity. The items go "
                            "back into stock; the client's account is credited (less any cash refund).")
S.get("pos_purchase_return").note = ("Pick the Purchase No: its supplier and the items that can still go back come in, "
                                     "at the purchase price. Clear (✕) the lines not returned or lower the quantity. The "
                                     "items go out of stock; the supplier's balance goes down (less any refund received).")


# --------------------------------------------------------------------------- EMI setup (plan of a saved EMI sale)

register(Screen(
    key="pos_emi_setup", title="Customer EMI Setup", oracle="FRM_EMI_INFO.fmx", model=M.Invoice,
    base_filter={"tran_type": "SL", "sales_type": "EMI"}, menu_new=False,
    fields=["invoice_date", "customer"], display=["invoice_date", "customer"],
    labels={"invoice_date": "Sale Date", "customer": "Client"},
    badge="invoice_no", badge_label="Sale",
    readonly=[("Total", lambda o: f"{o.net_amount:,.2f}"), ("Down payment", lambda o: f"{o.total_pay:,.2f}"),
              ("Due", lambda o: f"{o.total_due:,.2f}")],
    children=[_plan_child(), _schedule_child()], after_save=_build_schedule, clean=_emi_setup_clean,
    script="pos/_emi_plan_js.html",
    links=[("EMI Sale", "fas fa-calendar-check", lambda o: reverse("engine:screen_edit", args=["pos_emi_sale", o.pk]), False),
           ("Print", "fas fa-print", lambda o: reverse("pos:invoice_print", args=[o.pk]))],
    list_columns=[("Sale", "invoice_no"), ("Date", "invoice_date"), ("Client", "customer__client_name"),
                  ("Total", "net_amount"), ("Due", "total_due"), ("Plans", lambda o: o.emi_plans.count())],
    search=["invoice_no__icontains", "customer__client_name__icontains", "customer__client_id__icontains"],
    order=["-invoice_date", "-invoice_no"], icon="fas fa-sliders-h", group=POS,
    note="Pick an EMI sale and set or change its installment plan.",
))


# --------------------------------------------------------------------------- EMI receive

def _next_memo(model):
    """a memo no. left empty: the next number (1, 2, 3 ...) after the highest one used"""
    best = 0
    for v in model.objects.exclude(memo_no=None).values_list("memo_no", flat=True):
        v = str(v).strip()
        if v.isdigit():
            best = max(best, int(v))
    return str(best + 1)


def _emi_receive_clean(form, sets, obj):
    cd = form.cleaned_data
    errs = []
    c, inv = cd.get("customer"), cd.get("invoice")
    if inv and c and inv.customer_id != c.pk:
        errs.append(f"Sale {inv.invoice_no} is of another client.")
    if inv and inv.tran_type != "SL":
        errs.append(f"{inv.invoice_no} is not a sale.")
    elif inv and inv.sales_type == "EMI" and not inv.emi_plans.exists():
        errs.append("Repay details not set (Customer EMI Setup).")
    memo = (cd.get("memo_no") or "").strip()
    center = cd.get("center_code") or _my_center() or (c.center_code if c else "")
    if c and _pay_kind(cd.get("payment_type")) == "D":
        bal = ST.deposit_balance(c.client_id, exclude_pk=None) + sum(
            -d.amount for d in M.Deposit.objects.filter(source="EMI", memo_no=memo).exclude(memo_no=""))
        if dec(cd.get("amount")) + dec(cd.get("penalty")) > bal:
            errs.append(f"The client's deposit balance is {bal:,.2f}: not enough.")
    if memo and M.EmiReceive.objects.filter(memo_no=memo).exclude(pk=obj.pk if obj else None).exists():
        errs.append(f"Memo No {memo} is used already.")
    if memo and SS.memo_check() and not ST.memo_issued(center, memo):
        errs.append(f"Given memo number {memo} does not exist in the memo books issued to branch {center}.")
    if dec(cd.get("amount")) <= 0 and dec(cd.get("penalty")) <= 0:
        errs.append("Give the amount received.")
    return errs


def _emi_receive_warn(form, sets, obj):
    cd = form.cleaned_data
    inv = cd.get("invoice")
    if not inv:
        return []
    due = dec(inv.net_amount) - dec(inv.total_pay) - ST.emi_received(inv.pk, exclude=obj.pk if obj else None)
    if dec(cd.get("amount")) > due:
        return [f"Amount {dec(cd.get('amount')):,.2f} is more than the due {due:,.2f} of {inv.invoice_no}."]
    return []


def _emi_receive_after_save(obj, request, is_new):
    # paid from the deposit: the deposit goes down by what was paid (DEPINFO -amount)
    M.Deposit.objects.filter(source="EMI", memo_no=obj.memo_no).delete()
    if _pay_kind(obj.payment_type) == "D":
        M.Deposit.objects.create(customer=obj.customer, center_code=obj.center_code or obj.customer.center_code or "",
                                 deposit_date=obj.entry_date, memo_no=obj.memo_no,
                                 amount=-(dec(obj.amount) + dec(obj.penalty)), entered_by=obj.entered_by,
                                 narration=f"Installment {obj.invoice.invoice_no} from deposit", source="EMI")
    if not obj.center_code:
        obj.center_code = _my_center() or obj.customer.center_code or ""
        M.EmiReceive.objects.filter(pk=obj.pk).update(center_code=obj.center_code)
    A.post_emi_receive(request, obj)
    refresh_invoice(obj.invoice)
    EMI.allocate(obj.invoice)


def _emi_receive_after_delete(obj):
    from django.db import transaction
    M.Deposit.objects.filter(source="EMI", memo_no=obj.memo_no).delete()
    A.cancel(_request(), obj, f"Installment memo {obj.memo_no} deleted")
    pk = obj.invoice_id
    transaction.on_commit(lambda: [(refresh_invoice(i), EMI.allocate(i)) for i in M.Invoice.objects.filter(pk=pk)])


def _receive_sales(form):
    """the Sale list of Payment Receive: sales with something due (and the one already on the record), each
    marked with its client so the list shows only the chosen client's sales"""
    from django.db.models import Q
    from core import branch as B
    cur = getattr(form.instance, "invoice_id", None)
    qs = B.scope(M.Invoice.objects.filter(tran_type="SL")).filter(Q(total_due__gt=0) | Q(pk=cur)) \
        .select_related("customer").order_by("-invoice_date", "-invoice_no")
    form.fields["invoice"].label_from_instance = lambda i: (
        f"{i.invoice_no}  {i.invoice_date:%d-%m-%Y}  {'EMI' if i.sales_type == 'EMI' else 'Cash'}  due {i.total_due:,.2f}")
    return qs, {str(pk): str(c or "") for pk, c in qs.values_list("pk", "customer_id")}


def _emi_customer_fill(value, request):
    from sales.models import Clients
    c = Clients.objects.filter(pk=value).first()
    if not c:
        return {"error": "Client not found"}
    sales = M.Invoice.objects.filter(customer=c, tran_type="SL", total_due__gt=0)
    first = sales.order_by("-sales_type", "invoice_date").first()        # EMI sales first, then sales with due
    info = ", ".join(f"{s.invoice_no} due {s.total_due:,.2f}" for s in sales[:5]) or "no running EMI sale"
    out = {"master": {} if _my_center() else {"center_code": c.center_code or ""}, "info": f"{c.client_name}: {info}"}
    if first:
        out["master"]["invoice"] = first.pk
        nxt = first.schedule.exclude(status="P").order_by("inst_no").first()
        if nxt:
            out["master"]["amount"] = nxt.amount - nxt.paid_amount
            out["info"] += f" - next: installment {nxt.inst_no} due {nxt.due_date:%d-%m-%Y}"
    return out


register(Screen(
    key="pos_emi_receive", title="Customer Payment Receive (EMI / due)", oracle="FRM_INSTRCV_INFO.fmx", model=M.EmiReceive,
    fields=["entry_date", "customer", "invoice", "center_code", "memo_no", "amount", "penalty", "payment_type",
            "payment_ref", "entered_by"],
    labels={"entry_date": "Date", "customer": "Client", "invoice": "Sale (EMI or with due)", "center_code": "Branch",
            "memo_no": "Memo No", "amount": "Amount Received", "penalty": "Penal Charges", "entered_by": "Received By",
            "payment_type": "Payment Type", "payment_ref": "Trx ID / Ref No"},
    lov={"center_code": "center", "entered_by": "employee", "payment_type": "payment"},
    required=["entry_date", "customer", "invoice"],
    numbers={"day_serial": lambda o: next_number(M.EmiReceive, "day_serial", entry_date=o.entry_date),
             "memo_no": lambda o: _next_memo(M.EmiReceive)},
    badge="memo_no", badge_label="Memo",
    initial=lambda r: {"entry_date": datetime.date.today(), "entered_by": _my_employee(), "payment_type": "C"},
    fill={"customer": _emi_customer_fill}, follow={"invoice": ("customer", _receive_sales)},
    clean=_emi_receive_clean, warn=_emi_receive_warn,
    after_save=_emi_receive_after_save, after_delete=_emi_receive_after_delete,
    readonly=[("Accounts voucher", lambda o: f"{o.voucher_batch} ({o.voucher_date:%d-%m-%Y})" if o.voucher_batch else "-")],
    links=[("Receipt", "fas fa-print", lambda o: reverse("pos:receipt_print", args=["emi", o.pk]))],
    list_columns=[("Memo", "memo_no"), ("Date", "entry_date"), ("Client", "customer__client_name"),
                  ("Sale", "invoice__invoice_no"), ("Amount", "amount"), ("Penalty", "penalty")],
    search=["memo_no__icontains", "customer__client_name__icontains", "customer__client_id__icontains",
            "invoice__invoice_no__icontains"],
    order=["-entry_date", "-day_serial"], icon="fas fa-hand-holding-usd", group=POS, blank_open=True,
))


# --------------------------------------------------------------------------- deposit entry

def _deposit_clean(form, sets, obj):
    cd = form.cleaned_data
    errs = []
    if cd.get("deposit_date") and cd["deposit_date"] > datetime.date.today():
        errs.append("Deposit date can not be greater than the current date.")
    memo = (cd.get("memo_no") or "").strip()
    if memo and M.Deposit.objects.filter(memo_no=memo, source="DEP").exclude(pk=obj.pk if obj else None).exists():
        errs.append("Given memo number already exists.")
    if dec(cd.get("amount")) <= 0:
        errs.append("Give the deposit amount.")
    return errs


def _deposit_after_save(obj, request, is_new):
    if not obj.center_code:
        obj.center_code = _my_center() or obj.customer.center_code or ""
        M.Deposit.objects.filter(pk=obj.pk).update(center_code=obj.center_code)
    A.post_deposit(request, obj)


register(Screen(
    key="pos_deposit", title="Deposit Entry", oracle="FRM_DEP_INFO.fmx", model=M.Deposit,
    base_filter={"source": "DEP"},
    fields=["deposit_date", "customer", "center_code", "memo_no", "amount", "payment_type", "payment_ref",
            "entered_by", "narration"],
    labels={"payment_type": "Payment Type", "payment_ref": "Trx ID / Ref No",
            "deposit_date": "Deposit Date", "customer": "Client", "center_code": "Branch", "memo_no": "Memo No",
            "amount": "Deposit Amount", "entered_by": "Received By", "narration": "Narration"},
    lov={"center_code": "center", "entered_by": "employee", "payment_type": "payment_in"},
    required=["deposit_date", "customer", "memo_no", "amount"],
    numbers={"day_serial": lambda o: next_number(M.Deposit, "day_serial", deposit_date=o.deposit_date)},
    badge="memo_no", badge_label="Memo",
    initial=lambda r: {"deposit_date": datetime.date.today(), "entered_by": _my_employee(), "payment_type": "C"},
    fill={"customer": _customer_fill}, clean=_deposit_clean, after_save=_deposit_after_save,
    after_delete=lambda o: A.cancel(_request(), o, f"Deposit memo {o.memo_no} deleted"),
    readonly=[("Deposit balance", lambda o: f"{ST.deposit_balance(o.customer_id):,.2f}"),
              ("Accounts voucher", lambda o: f"{o.voucher_batch} ({o.voucher_date:%d-%m-%Y})" if o.voucher_batch else "-")],
    links=[("Receipt", "fas fa-print", lambda o: reverse("pos:receipt_print", args=["deposit", o.pk]))],
    list_columns=[("Memo", "memo_no"), ("Date", "deposit_date"), ("Client", "customer__client_name"),
                  ("Branch", "center_code"), ("Amount", "amount")],
    search=["memo_no__icontains", "customer__client_name__icontains", "customer__client_id__icontains"],
    order=["-deposit_date", "-day_serial"], icon="fas fa-piggy-bank", group=POS, blank_open=True,
))


# --------------------------------------------------------------------------- books: purchase / issue / damage

def _book_clean(tran_type):
    def clean(form, sets, obj):
        errs = []
        cd = form.cleaned_data
        rows = _rows(sets["lines"])
        if not rows:
            errs.append("Give at least one book line.")
        if tran_type == "IS" and not cd.get("center_code"):
            errs.append("Give the branch the books are issued to.")
        want = {}
        for r in rows:
            b = r.get("book")
            if int(r.get("quantity") or 0) <= 0:
                errs.append("Quantity must be more than 0.")
            if b and tran_type == "IS" and b.book_type == "M" and (r.get("from_leaf") is None or r.get("to_leaf") is None):
                errs.append(f"{b.book_name}: give the leaf numbers (from / to) of the memo books issued.")
            if r.get("from_leaf") is not None and r.get("to_leaf") is not None and r["to_leaf"] < r["from_leaf"]:
                errs.append("Leaf no.: 'to' can not be less than 'from'.")
            if b:
                want[b] = want.get(b, 0) + int(r.get("quantity") or 0)
        if tran_type in ("IS", "DM"):
            for b, q in want.items():
                have = ST.book_stock(b.pk, exclude_tran=obj.pk if obj else None)
                if have <= 0:
                    errs.append(f"{b.book_name}: out of stock, please purchase.")
                elif q > have:
                    errs.append(f"{b.book_name}: quantity {q} can not be greater than the stock {have}.")
        return errs
    return clean


def _book_screen(key, title, oracle, tran_type, icon):
    fields = ["tran_date", "center_code", "entered_by", "remarks"]
    return Screen(
        key=key, title=title, oracle=oracle, model=M.BookTran, base_filter={"tran_type": tran_type},
        fields=fields, labels={"tran_date": "Date", "center_code": "Branch", "entered_by": "Entered By",
                               "remarks": "Remarks"},
        lov={"center_code": "center", "entered_by": "employee"}, required=["tran_date"],
        numbers={"tran_no": lambda o, t=tran_type: _type_number(M.BookTran, "tran_no", t, "tran_type", t)},
        badge="tran_no", badge_label="No",
        initial=lambda r: {"tran_date": datetime.date.today(), "entered_by": _my_employee()},
        children=[Child(
            model=M.BookTranLine, prefix="lines", title="Books", parent_key="id", link="tran_id",
            fields=["book", "quantity", "unit", "price", "from_leaf", "to_leaf", "remarks"],
            labels={"book": "Book", "quantity": "Quantity", "unit": "Unit", "price": "Price",
                    "from_leaf": "From Leaf No", "to_leaf": "To Leaf No", "remarks": "Remarks"},
            lov={"unit": "unit"}, defaults={"unit": "Pcs"}, required=["book", "quantity"],
            calc={"amount": ("Amount", "v('quantity')*v('price')")}, totals=["quantity", "amount"])],
        clean=_book_clean(tran_type), delete_children=True,
        list_columns=[("No", "tran_no"), ("Date", "tran_date"), ("Branch", "center_code"),
                      ("Books", lambda o: o.lines.count())],
        search=["tran_no__icontains", "center_code__icontains"], order=["-tran_date", "-tran_no"],
        icon=icon, group=POS, blank_open=True,
    )


register(
    _book_screen("pos_book_purchase", "Book Purchase", "FRM_BOOK_PUR.fmx", "PH", "fas fa-book-medical"),
    _book_screen("pos_book_issue", "Book Issue Entry", "FRM_BOOK_ISS.fmx", "IS", "fas fa-book-reader"),
    _book_screen("pos_book_damage", "Book Damage Entry", "FRM_BOOK_DAM.fmx", "DM", "fas fa-book-dead"),
)


# --------------------------------------------------------------------------- transaction entry (GEN / BIL / DEP)

def _purchase_due(inv, exclude=None):
    """what is still owed on a purchase: bill - paid at purchase - bills paid since - purchases returned"""
    paid_now = dec(inv.total_pay)
    later = ST.bills_paid(inv.pk, exclude=exclude)
    ret = ST.purchase_returned(inv.invoice_no)
    return dec(inv.net_amount) - paid_now - later - ret, paid_now, later, ret


def _supplier_names():
    from hr.models import Supplier
    return {str(i): n for i, n in Supplier.objects.values_list("st_supplier_id", "supp_name")}


def _bill_purchases(form):
    """Supplier Bill Payment: the purchases with something still owed (and the one already on the record), each
    labelled with its supplier and due; shown only while Tran Type is Purchase Bill"""
    from django.db.models import Q
    from core import branch as B
    cur = getattr(form.instance, "purchase_id", None)
    qs = B.scope(M.Invoice.objects.filter(tran_type="PH")).filter(Q(total_due__gt=0) | Q(pk=cur)) \
        .order_by("-invoice_date", "-invoice_no")
    sup = _supplier_names()
    form.fields["purchase"].label_from_instance = lambda i: (
        f"{i.invoice_no}  {i.invoice_date:%d-%m-%Y}  {sup.get(i.supplier_id, i.supplier_id) or ''}  due {i.total_due:,.2f}")
    return qs, {str(pk): "BIL" for pk in qs.values_list("pk", flat=True)}


def _bill_purchase_fill(value, request):
    """picking the purchase shows its due (bill - paid at purchase - bills paid - returned)"""
    inv = M.Invoice.objects.filter(pk=value, tran_type="PH").first() if str(value).isdigit() else None
    if inv is None:
        return {}
    due = _purchase_due(inv)[0]
    if due <= 0:
        return {"error": f"{inv.invoice_no}: nothing due (fully paid)."}
    return {"info": f"Due: {due:,.2f}", "alert": True}


def _cash_clean(form, sets, obj):
    cd = form.cleaned_data
    t = cd.get("tran_type")
    errs = []
    rows = _rows(sets["lines"])
    if t == "GEN":
        if not rows:
            errs.append("Give the ledger lines (transaction heads and amounts).")
        for r in rows:
            if not r.get("gl_code") or dec(r.get("amount")) <= 0:
                errs.append("Each line needs a ledger and an amount more than 0.")
    elif t == "BIL":
        inv = cd.get("purchase")
        if not inv:
            errs.append("Please give the purchase (supplier bill) paid.")
        elif dec(cd.get("amount")) <= 0:
            errs.append("Give the amount paid.")
        else:
            due = _purchase_due(inv, exclude=obj.pk if obj else None)[0]
            if due <= 0:
                errs.append(f"Purchase {inv.invoice_no} has nothing due: it is fully paid.")
            elif dec(cd["amount"]) > due:
                errs.append(f"Amount {dec(cd['amount']):,.2f} is more than the due {due:,.2f} of purchase {inv.invoice_no}: "
                            f"a supplier bill can not be over-paid.")
    elif t == "DEP":
        c = cd.get("customer")
        if not c:
            errs.append("Please give the deposit closure client.")
        elif dec(cd.get("amount")) <= 0:
            errs.append("Give the amount paid back.")
        else:
            bal = ST.deposit_balance(c.client_id, exclude_cash_tran=obj.pk if obj else None)
            if dec(cd["amount"]) > bal:
                errs.append(f"The client's deposit balance is only {bal:,.2f}.")
    if t != "GEN" and rows:
        errs.append("Ledger lines are only for General transactions.")
    return errs


def _cash_after_save(obj, request, is_new):
    M.Deposit.objects.filter(cash_tran=obj).delete()
    if obj.tran_type == "DEP":
        M.Deposit.objects.create(customer=obj.customer, center_code=obj.center_code or obj.customer.center_code or "",
                                 deposit_date=obj.tran_date, memo_no=f"DEP{obj.tran_no}", amount=-dec(obj.amount),
                                 entered_by=obj.entered_by, narration="Deposit closure", source="CLOS", cash_tran=obj)
    A.post_cash_tran(request, obj)
    if obj.purchase_id:
        refresh_invoice(obj.purchase)


def _cash_after_delete(obj):
    A.cancel(_request(), obj, f"Transaction {obj.tran_no} deleted")
    if obj.purchase_id:
        from django.db import transaction
        pk = obj.purchase_id
        transaction.on_commit(lambda: [refresh_invoice(i) for i in M.Invoice.objects.filter(pk=pk)])


register(Screen(
    key="pos_transaction", title="Transaction Entry Form", oracle="FRM_TRAN_INFO.fmx", model=M.CashTran,
    fields=["tran_date", "tran_type", "center_code", "purchase", "customer", "amount", "narration", "entered_by"],
    labels={"tran_date": "Date", "tran_type": "Tran Type", "center_code": "Branch", "purchase": "Purchase (supplier bill)",
            "customer": "Client (deposit closure)", "amount": "Amount (bill / closure)", "narration": "Narration",
            "entered_by": "Entered By"},
    lov={"entered_by": "employee", "center_code": "center"}, choices={"tran_type": M.CASH_TRAN_TYPES},
    required=["tran_date", "tran_type"], key_field="tran_no", key_label="Transaction",
    initial=lambda r: {"tran_date": datetime.date.today(), "entered_by": _my_employee(),
                       "tran_type": r.GET.get("type") if r.GET.get("type") in dict(M.CASH_TRAN_TYPES) else "GEN"},
    children=[Child(
        model=M.CashTranLine, prefix="lines", title="Ledger lines (General)", parent_key="id", link="tran_id",
        fields=["gl_code", "receive_payment", "amount", "narration"],
        labels={"gl_code": "Transaction Head (ledger)", "receive_payment": "Receive / Payment", "amount": "Amount",
                "narration": "Narration"},
        lov={"gl_code": "gl"}, choices={"receive_payment": [("R", "Receive"), ("P", "Payment")]},
        defaults={"receive_payment": "P"}, totals=["amount"])],
    clean=_cash_clean, after_save=_cash_after_save, after_delete=_cash_after_delete, delete_children=True,
    fill={"purchase": _bill_purchase_fill}, follow={"purchase": ("tran_type", _bill_purchases)},
    readonly=[("Accounts voucher", lambda o: f"{o.voucher_batch} ({o.voucher_date:%d-%m-%Y})" if o.voucher_batch else "-")],
    list_columns=[("No", "tran_no"), ("Date", "tran_date"), ("Type", lambda o: o.get_tran_type_display()),
                  ("Narration", "narration"), ("Amount", lambda o: o.amount if o.tran_type != "GEN" else
                                                sum(dec(x.amount) for x in o.lines.all()))],
    search=["narration__icontains", "customer__client_name__icontains", "purchase__invoice_no__icontains"],
    order=["-tran_date", "-tran_no"], icon="fas fa-exchange-alt", group=POS, blank_open=True,
    script="pos/_cash_tran_js.html",
    note="General: receipts / payments on ledgers (cash). Purchase Bill: pay a supplier's due bill. "
         "Deposit Closure: pay a client's deposit back.",
))


# purchases with a due amount in the bill list, EMI sales in the installment list (ForeignKey lists)
def _limit_fk_lists():
    from engine import screens as E
    old = E._apply

    def _apply(form, spec_lov, spec_choices, labels, required, instance=None):
        old(form, spec_lov, spec_choices, labels, required, instance)
        model = getattr(getattr(form, "_meta", None), "model", None)
        if model is M.CashTran and "purchase" in form.fields:
            keep = Q(tran_type="PH", total_due__gt=0)
            if instance is not None and instance.purchase_id:
                keep |= Q(pk=instance.purchase_id)
            form.fields["purchase"].queryset = M.Invoice.objects.filter(keep).order_by("-invoice_date")
        if model is M.EmiReceive and "invoice" in form.fields:
            keep = Q(tran_type="SL", total_due__gt=0)          # EMI sales and cash sales with money due
            if instance is not None and instance.invoice_id:
                keep |= Q(pk=instance.invoice_id)
            form.fields["invoice"].queryset = M.Invoice.objects.filter(keep).select_related("customer").order_by("-invoice_date")
            form.fields["invoice"].label_from_instance = lambda i: f"{i.invoice_no} - {i.customer.client_name if i.customer_id else ''} (due {i.total_due:,.2f})"
        # every list of center-owned records (sales, customers ...) only of the user's branch
        from django import forms as djf

        from core import branch as B
        for f in form.fields.values():
            if isinstance(f, djf.ModelChoiceField) and B.scope_field(f.queryset.model):
                keep = f.queryset.filter(pk=getattr(instance, f"{_fk_name(form, f)}_id", None)) if instance is not None else None
                f.queryset = B.scope(f.queryset) | keep if keep is not None else B.scope(f.queryset)
        if model in (M.InvoiceLine,) and "product" in form.fields:
            form.fields["product"].queryset = M.Product.objects.select_related("group").filter(active=True) | (
                M.Product.objects.filter(pk=instance.product_id) if instance is not None and instance.product_id else M.Product.objects.none())
    E._apply = _apply


_limit_fk_lists()


def _fk_name(form, field):
    for name, f in form.fields.items():
        if f is field:
            return name
    return ""


def _branch_scope():
    from core import branch as B
    S.SCOPE = B.scope


_branch_scope()


# --------------------------------------------------------------------------- employees, designations, suppliers
# (Oracle Setup Forms: Employees Entry, Employee Designation, Supplier Entry Form) - the POS's own tables

def _build_people():
    from hr import models as H

    S.LOVS["designation"] = lambda: [(d.desig_code, d.desig_name) for d in H.Designation.objects.all()]

    def emp_id(o):
        return (H.Employee.objects.aggregate(m=Max("emp_id"))["m"] or 0) + 1

    def emp_display(o):
        best = 0
        for v in H.Employee.objects.filter(emp_display_id__startswith="EMP-").values_list("emp_display_id", flat=True):
            if v[4:].isdigit():
                best = max(best, int(v[4:]))
        return f"EMP-{best + 1:04d}"

    register(Screen(
        key="pos_designation", title="Employee Designation", oracle="designation.fmx", model=H.Designation,
        mode="grid", fields=["desig_name"], labels={"desig_name": "Designation"}, required=["desig_name"],
        numbers={"desig_code": lambda o: S.next_code(H.Designation, "desig_code")},
        grid_readonly=[("Code", lambda o: o.desig_code)], grid_extra=5, order=["desig_name"],
        icon="fas fa-id-badge", group=SETUP,
    ))
    register(Screen(
        key="pos_employee", title="Employees Entry", oracle="FRM_EMP_INFO.fmx", model=H.Employee,
        fields=["ename", "desig_code", "center_code", "father_name", "mother_name", "gender", "birth_date",
                "religion", "marital_status", "education", "nationality", "nid", "phone1", "mobile", "email",
                "present_address", "permanent_address", "join_date", "salary", "active", "remarks"],
        labels={"ename": "Employee Name", "desig_code": "Designation", "center_code": "Branch",
                "father_name": "Father's Name", "mother_name": "Mother's Name", "birth_date": "Birth Date",
                "marital_status": "Marital Status", "nid": "NID No", "phone1": "Phone", "present_address": "Present Address",
                "permanent_address": "Permanent Address", "join_date": "Joining Date", "active": "Status"},
        lov={"desig_code": "designation", "center_code": "center"},
        choices={"religion": ["Islam", "Hinduism", "Buddhism", "Christianity", "Other"],
                 "marital_status": ["Single", "Married", "Divorced", "Widowed"]},
        required=["ename"], numbers={"emp_id": emp_id, "emp_display_id": emp_display},
        badge="emp_display_id", badge_label="Employee ID",
        initial=lambda r: {"join_date": datetime.date.today(), "active": "Y", "nationality": "Bangladeshi"},
        sections=[("Employee", ["ename", "desig_code", "center_code", "join_date", "salary", "active"]),
                  ("Personal", ["father_name", "mother_name", "gender", "birth_date", "religion", "marital_status",
                                "education", "nationality", "nid"]),
                  ("Contact", ["phone1", "mobile", "email", "present_address", "permanent_address", "remarks"])],
        list_columns=[("Employee ID", "emp_display_id"), ("Name", "ename"),
                      ("Designation", lambda o: H.designation_name(o)), ("Mobile", "mobile"),
                      ("User", lambda o: o.user.username if o.user_id else ""), ("Status", "active")],
        search=["ename__icontains", "emp_display_id__icontains", "mobile__icontains", "nid__icontains"],
        order=["ename"], icon="fas fa-user-tie", group=SETUP,
        note="Employee IDs (EMP-0001 ...) are given on save. Link a user to the employee in Administration › Users.",
    ))
    register(Screen(
        key="pos_supplier", title="Supplier Entry Form", oracle="supplier.fmx", model=H.Supplier,
        fields=["supp_name", "supp_address", "supp_phone", "supp_email", "supp_web", "key_person", "key_per_mob",
                "country", "active"],
        labels={"supp_name": "Supplier Name", "supp_address": "Address", "supp_phone": "Phone", "supp_email": "E-mail",
                "supp_web": "Web", "key_person": "Key Person", "key_per_mob": "Key Person Mobile", "active": "Status"},
        required=["supp_name"], key_field="st_supplier_id", key_label="Supplier ID",
        new_key=lambda o: (H.Supplier.objects.aggregate(m=Max("st_supplier_id"))["m"] or 0) + 1,
        initial=lambda r: {"active": "Y", "country": "Bangladesh"},
        children=[Child(
            model=H.SupplierContact, prefix="contacts", title="Contact persons", parent_key="id", link="supplier_id",
            fields=["name", "address", "phone", "email", "remarks"],
            labels={"name": "Name", "address": "Address", "phone": "Phone", "email": "E-mail", "remarks": "Remarks"},
            required=["name"])],
        delete_children=True,
        list_columns=[("Supplier ID", "st_supplier_id"), ("Name", "supp_name"), ("Phone", "supp_phone"),
                      ("Key Person", "key_person"), ("Status", "active")],
        search=["supp_name__icontains", "supp_phone__icontains", "key_person__icontains"],
        order=["supp_name"], icon="fas fa-truck", group=SETUP,
        note="The supplier gets a supplier account in Accounts with its first purchase (or Party Accounts).",
    ))


_build_people()


# --------------------------------------------------------------------------- payment types

register(Screen(
    key="pos_payment_type", title="Payment Types", oracle="", model=M.PaymentType, mode="grid",
    fields=["code", "name", "kind", "gl_code", "needs_ref", "ref_label", "color", "sort", "active"],
    labels={"code": "Code", "name": "Name", "kind": "Kind", "gl_code": "Ledger (Accounts)", "needs_ref": "Ask Ref No",
            "ref_label": "Ref No Label", "color": "Colour", "sort": "Order", "active": "Active"},
    lov={"gl_code": "gl"}, choices={"kind": M.PAYMENT_KINDS}, required=["code", "name", "kind"],
    grid_extra=2, order=["sort", "name"], icon="fas fa-credit-card", group=SETUP,
    note="Each payment type posts the money received to its ledger. Cash: the cash ledger of Accounts Settings "
         "(ledger may stay empty). Deposit: the customer's deposit. bKash, Nagad, Card, Bank: their own ledger. "
         "The colour is the button colour on POS Sale (e.g. #C2185B).",
))


# --------------------------------------------------------------------------- salary and advance salary

def advance_due(emp_id, exclude_adv=None, exclude_sheet=None):
    """advance salary not yet taken back from salaries"""
    from django.db.models import Sum
    given = M.SalaryAdvance.objects.filter(emp_id=emp_id)
    if exclude_adv:
        given = given.exclude(pk=exclude_adv)
    back = M.SalaryLine.objects.filter(emp_id=emp_id)
    if exclude_sheet:
        back = back.exclude(sheet_id=exclude_sheet)
    return dec(given.aggregate(s=Sum("amount"))["s"]) - dec(back.aggregate(s=Sum("advance_adjust"))["s"])


def _salary_fill(value, request):
    from hr.models import Employee, label
    e = Employee.objects.filter(emp_id=value).first() if str(value).isdigit() else None
    if not e:
        return {}
    due = advance_due(e.emp_id)
    return {"basic": e.salary, "advance_adjust": min(due, dec(e.salary)) if due > 0 else 0,
            "info": f"{label(e)}: salary {dec(e.salary):,.2f}" + (f", advance due {due:,.2f}" if due else "")}


def _adv_clean(form, sets, obj):
    cd = form.cleaned_data
    errs = []
    if dec(cd.get("amount")) <= 0:
        errs.append("Give the advance amount.")
    if obj and obj.pk and cd.get("emp_id") and advance_due(cd["emp_id"], exclude_adv=obj.pk) + dec(cd.get("amount")) < 0:
        errs.append("More advance is already taken back from salaries than this amount.")
    return errs


def _adv_after_delete(obj):
    if advance_due(obj.emp_id, exclude_adv=obj.pk) < 0:
        raise ValueError("This advance is already taken back from a salary: change that salary first.")
    A.cancel(_request(), obj, f"Salary advance {obj.adv_no} deleted")


register(Screen(
    key="pos_salary_advance", title="Advance Salary", oracle="", model=M.SalaryAdvance,
    fields=["adv_date", "emp_id", "amount", "payment_type", "payment_ref", "narration"],
    labels={"adv_date": "Date", "emp_id": "Employee", "amount": "Advance Amount", "payment_type": "Paid By",
            "payment_ref": "Trx ID / Ref No", "narration": "Narration"},
    lov={"emp_id": "employee", "payment_type": "payment_in"}, required=["adv_date", "emp_id", "amount"],
    key_field="adv_no", key_label="Advance No",
    initial=lambda r: {"adv_date": datetime.date.today(), "payment_type": "C"},
    clean=_adv_clean, after_save=lambda o, r, n: A.post_salary_advance(r, o), after_delete=_adv_after_delete,
    readonly=[("Advance not taken back", lambda o: f"{advance_due(o.emp_id):,.2f}"),
              ("Accounts voucher", lambda o: f"{o.voucher_batch} ({o.voucher_date:%d-%m-%Y})" if o.voucher_batch else "-")],
    list_columns=[("No", "adv_no"), ("Date", "adv_date"), ("Employee", lambda o: A._emp_name(o.emp_id)),
                  ("Amount", "amount"), ("Paid By", lambda o: A.payment_name(o.payment_type))],
    search=["emp_id__icontains", "narration__icontains"], order=["-adv_date", "-adv_no"],
    icon="fas fa-hand-holding-usd", group="Accounts › Salary", blank_open=True,
    note="Posts to Salary Advance (debit) and cash / the payment type (credit). It is taken back from a later "
         "salary (Salary Payment, column Advance Taken Back).",
))


def _month_start(o):
    d = o.salary_month
    return d.replace(day=1) if d else d


def _salary_clean(form, sets, obj):
    cd = form.cleaned_data
    errs = []
    rows = _rows(sets["lines"])
    if not rows:
        errs.append("Give the employees of this salary (or save and press Add all employees).")
    month = cd.get("salary_month").replace(day=1) if cd.get("salary_month") else None
    seen = set()
    for r in rows:
        emp = r.get("emp_id")
        if not emp:
            continue
        if emp in seen:
            errs.append(f"{A._emp_name(emp)} is twice on this sheet.")
        seen.add(emp)
        net = dec(r.get("basic")) + dec(r.get("allowance")) - dec(r.get("deduction")) - dec(r.get("advance_adjust"))
        if net < 0:
            errs.append(f"{A._emp_name(emp)}: net pay can not be less than 0.")
        due = advance_due(emp, exclude_sheet=obj.pk if obj else None)
        if dec(r.get("advance_adjust")) > max(due, Decimal(0)):
            errs.append(f"{A._emp_name(emp)}: advance taken back {dec(r.get('advance_adjust')):,.2f} is more than the "
                        f"advance due {due:,.2f}.")
        if month and M.SalaryLine.objects.filter(emp_id=emp, sheet__salary_month=month).exclude(
                sheet_id=obj.pk if obj else None).exists():
            errs.append(f"{A._emp_name(emp)}: salary of {month:%B %Y} is already on another sheet.")
    return errs


def _salary_after_save(obj, request, is_new):
    A.post_salary(request, obj)


def _salary_add_all(obj, request):
    from hr.models import Employee
    have = set(obj.lines.values_list("emp_id", flat=True))
    month_paid = set(M.SalaryLine.objects.filter(sheet__salary_month=obj.salary_month).values_list("emp_id", flat=True))
    n = 0
    emps = Employee.objects.filter(active="Y")
    if obj.center_code:                      # the employees of the sheet's branch
        emps = emps.filter(center_code=obj.center_code)
    for e in emps.order_by("ename"):
        eid = str(e.emp_id)
        if eid in have or eid in month_paid:
            continue
        due = max(advance_due(eid), Decimal(0))
        adj = min(due, dec(e.salary))
        M.SalaryLine.objects.create(sheet=obj, emp_id=eid, basic=e.salary, advance_adjust=adj,
                                    net_pay=dec(e.salary) - adj)
        n += 1
    A.post_salary(request, obj)
    return f"{n} employee(s) added; the accounts voucher is made again."


register(Screen(
    key="pos_salary", title="Salary Payment", oracle="", model=M.SalarySheet,
    fields=["salary_month", "pay_date", "payment_type", "payment_ref", "narration"],
    labels={"salary_month": "Salary Month (any day of it)", "pay_date": "Pay Date", "payment_type": "Paid By",
            "payment_ref": "Trx ID / Ref No", "narration": "Narration"},
    lov={"payment_type": "payment_in"}, required=["salary_month", "pay_date"],
    key_field="sheet_no", key_label="Sheet No",
    store={"salary_month": _month_start},
    initial=lambda r: {"salary_month": datetime.date.today().replace(day=1), "pay_date": datetime.date.today(),
                       "payment_type": "C"},
    children=[Child(
        model=M.SalaryLine, prefix="lines", title="Employees", parent_key="id", link="sheet_id",
        fields=["emp_id", "basic", "allowance", "deduction", "advance_adjust", "remarks"],
        labels={"emp_id": "Employee", "basic": "Salary", "allowance": "Bonus / Allowance", "deduction": "Deduction",
                "advance_adjust": "Advance Taken Back", "remarks": "Remarks"},
        lov={"emp_id": "employee"}, required=["emp_id", "basic"],
        calc={"net": ("Net Pay", "v('basic')+v('allowance')-v('deduction')-v('advance_adjust')")},
        totals=["basic", "allowance", "deduction", "advance_adjust", "net"],
        store={"net_pay": lambda r: dec(r.basic) + dec(r.allowance) - dec(r.deduction) - dec(r.advance_adjust)},
        fill={"emp_id": _salary_fill},
        note="Picking an employee fills the salary (Employees Entry) and the advance still due.")],
    clean=_salary_clean, after_save=_salary_after_save, delete_children=True,
    after_delete=lambda o: A.cancel(_request(), o, f"Salary sheet {o.sheet_no} deleted"),
    actions=[("add_all", "Add all employees", "fas fa-users", "Add every active employee not yet paid for this month?",
              _salary_add_all)],
    links=[("Salary sheet", "fas fa-print", lambda o: reverse("pos:report", args=["salary_sheet"]) + f"?run=1&sheet={o.sheet_no}")],
    readonly=[("Total paid", lambda o: f"{sum(dec(x.net_pay) for x in o.lines.all()):,.2f}"),
              ("Accounts voucher", lambda o: f"{o.voucher_batch} ({o.voucher_date:%d-%m-%Y})" if o.voucher_batch else "-")],
    list_columns=[("Sheet", "sheet_no"), ("Month", lambda o: f"{o.salary_month:%B %Y}"), ("Pay Date", "pay_date"),
                  ("Employees", lambda o: o.lines.count()),
                  ("Net Paid", lambda o: sum(dec(x.net_pay) for x in o.lines.all()))],
    search=["narration__icontains", "lines__emp_id__icontains"], order=["-salary_month", "-sheet_no"],
    icon="fas fa-money-check-alt", group="Accounts › Salary", blank_open=True,
    note="Salary + bonus − deduction goes to Salary Expense; the advance taken back clears the employee's advance; "
         "the net pay is paid in cash or by the payment type.",
))


for _k in ("pos_salary_advance", "pos_salary"):
    S.get(_k).store = {**S.get(_k).store, "center_code": lambda o: o.center_code or _my_center(),
                       "entered_by": lambda o: o.entered_by or _my_employee()}


# --------------------------------------------------------------------------- invoice format per customer

register(Screen(
    key="pos_customer_format", title="Customer Invoice Format", oracle="", model=M.CustomerInvoiceFormat, mode="grid",
    fields=["customer", "fmt", "note"], labels={"customer": "Customer", "fmt": "Invoice Format", "note": "Note"},
    required=["customer", "fmt"], grid_extra=5,
    grid_filters=[("q", "Search", ["customer__client_name__icontains", "customer__client_id__icontains"], "search")],
    order=["customer__client_name"], icon="fas fa-user-tag", group=SETUP,
    note="Customers that need another invoice layout. Everyone else gets the default of the sale type "
         "(Administration > Settings > Sales & Print Settings).",
))


# --------------------------------------------------------------------------- stock transfer between branches

def _transfer_clean(form, sets, obj):
    cd = form.cleaned_data
    errs, rows = _check_lines(form, sets, obj, "TO", True)
    to = cd.get("to_center")
    frm = (obj.center_code if obj is not None and obj.pk else "") or _my_center()
    if not frm:
        errs.append("Your user has no branch: an administrator picks the sending branch at the top of the page.")
    if not to:
        errs.append("Give the branch that receives the stock.")
    elif to == frm:
        errs.append("The receiving branch must be another branch.")
    return errs


def _transfer_in(obj):
    return M.Invoice.objects.filter(tran_type="TI", reference_no=obj.invoice_no).first()


def _transfer_after_save(obj, request, is_new):
    refresh_invoice(obj)
    apply_costing(obj)
    A.post_invoice(request, obj)
    ti = _transfer_in(obj)
    if ti is None:
        ti = M.Invoice(tran_type="TI", invoice_no=_type_number(M.Invoice, "invoice_no", "TI", "tran_type", "TI"),
                       reference_no=obj.invoice_no)
    ti.invoice_date, ti.center_code, ti.to_center = obj.invoice_date, obj.to_center, obj.center_code
    ti.entered_by, ti.remarks = obj.entered_by, f"Stock from branch {obj.center_code} ({obj.invoice_no})"
    ti.save()
    ti.lines.all().delete()
    for ln in obj.lines.all():
        M.InvoiceLine.objects.create(invoice=ti, product=ln.product, unit=ln.unit, quantity=ln.quantity, rate=ln.rate,
                                     discount_rate=0, total_price=ln.total_price, total_discount=0,
                                     net_price=ln.total_price, cost_rate=ln.cost_rate)
    refresh_invoice(ti)
    for ln in ti.lines.all():
        if ST.product_stock(ln.product_id, center=ti.center_code) < 0:
            raise ValueError(f"{ln.product.product_name}: branch {ti.center_code} has already sold part of this stock; "
                             "the quantity can not be made smaller.")
    A.post_invoice(request, ti)
    M.Invoice.objects.filter(pk=obj.pk).update(reference_no=ti.invoice_no)


def _transfer_after_delete(obj):
    req = _request()
    ti = _transfer_in(obj)
    if ti is not None:
        for ln in ti.lines.all():
            if ST.product_stock(ln.product_id, exclude_invoice=ti.pk, center=ti.center_code) < 0:
                raise ValueError(f"{ln.product.product_name}: branch {ti.center_code} has already sold this stock; "
                                 "the transfer can not be deleted.")
        A.cancel(req, ti, f"Stock transfer {obj.invoice_no} deleted")
        ti.delete()
    A.cancel(req, obj, f"Stock transfer {obj.invoice_no} deleted")


register(Screen(
    key="pos_transfer", title="Stock Transfer", oracle="", model=M.Invoice, base_filter={"tran_type": "TO"},
    fields=["invoice_date", "to_center", "remarks"],
    labels={"invoice_date": "Date", "to_center": "Send To Branch", "remarks": "Remarks"},
    lov={"to_center": "center"}, required=["invoice_date", "to_center"], badge="invoice_no", badge_label="No",
    numbers={"invoice_no": lambda o: _type_number(M.Invoice, "invoice_no", "TO", "tran_type", "TO")},
    store={"tran_type": lambda o: "TO", "center_code": lambda o: o.center_code or _my_center(),
           "entered_by": lambda o: o.entered_by or _my_employee()},
    initial=lambda r: {"invoice_date": datetime.date.today()},
    children=[_lines("TO", "purchase_price")],
    clean=_transfer_clean, after_save=_transfer_after_save, after_delete=_transfer_after_delete, delete_children=True,
    readonly=[("Received as", lambda o: o.reference_no or "-"),
              ("Accounts voucher", lambda o: f"{o.voucher_batch} ({o.voucher_date:%d-%m-%Y})" if o.voucher_batch else "-")],
    links=[("Print", "fas fa-print", lambda o: reverse("pos:invoice_print", args=[o.pk]))],
    list_columns=[("No", "invoice_no"), ("Date", "invoice_date"), ("From", "center_code"), ("To", "to_center"),
                  ("Quantity", "total_quantity"), ("Value", "net_amount")],
    search=["invoice_no__icontains", "to_center__icontains"], order=["-invoice_date", "-invoice_no"],
    icon="fas fa-truck-moving", group=POS, blank_open=True,
    note="Sends stock from this branch to another branch: it leaves this branch's stock and comes into the other "
         "branch's stock (Stock Received there). Accounts: stock value through the Inter Branch ledger.",
))


def _received_clean(form, sets, obj):
    return ["Stock received is made by the sending branch's Stock Transfer: change or delete it there."]


register(Screen(
    key="pos_transfer_in", title="Stock Received", oracle="", model=M.Invoice, base_filter={"tran_type": "TI"},
    fields=["invoice_date", "to_center", "reference_no", "remarks"],
    labels={"invoice_date": "Date", "to_center": "From Branch", "reference_no": "Transfer No", "remarks": "Remarks"},
    badge="invoice_no", badge_label="No", menu_new=False,
    children=[Child(model=M.InvoiceLine, prefix="lines", title="Products", parent_key="id", link="invoice_id",
                    fields=["product", "unit", "quantity", "rate"], readonly=True, totals=["quantity"])],
    clean=_received_clean,
    list_columns=[("No", "invoice_no"), ("Date", "invoice_date"), ("From", "to_center"), ("Transfer No", "reference_no"),
                  ("Quantity", "total_quantity"), ("Value", "net_amount")],
    search=["invoice_no__icontains", "reference_no__icontains"], order=["-invoice_date", "-invoice_no"],
    icon="fas fa-dolly", group=POS,
    note="Stock sent to this branch by another branch (made by their Stock Transfer).",
))


# --------------------------------------------------------------------------- center and entered by from the login
# The logged-in user's employee (Employees Entry) gives the Center and the Entered By of every entry: they are not
# shown on the entry screens and are filled on save (a record keeps the values it was first saved with).
# Book Issue keeps its Center: the center the books go to.
WHO_FIELDS = ("entered_by", "client_entered_by")


def _login_defaults():
    keep_center = {"pos_center", "pos_employee", "pos_book_issue"}
    for s in S.REGISTRY.values():
        if not s.key.startswith("pos_") or s.key in ("pos_center", "pos_employee"):
            continue
        hide = [f for f in WHO_FIELDS if f in s.fields]
        if "center_code" in s.fields and s.key not in keep_center:
            hide.append("center_code")
        if not hide:
            continue
        s.fields = [f for f in s.fields if f not in hide]
        s.required = [f for f in s.required if f not in hide]
        s.sections = [(title, [f for f in fl if f not in hide]) for title, fl in s.sections] if s.sections else s.sections
        first = {}
        for f in hide:
            fn = (lambda o, f=f: getattr(o, f) or _my_center()) if f == "center_code" else \
                 (lambda o, f=f: getattr(o, f) or _my_employee())
            first[f] = fn
        s.numbers = {**first, **s.numbers}          # before numbers that need them (client serial in its center)
        s.store = {**s.store, **first}
        if "center_code" in hide:
            old_clean = s.clean

            def clean(form, sets, obj, old_clean=old_clean):
                errs = list(old_clean(form, sets, obj) or []) if old_clean else []
                if not (obj is not None and obj.pk and obj.center_code) and not _my_center():
                    errs.append("Your user has no branch: link it to an employee with a branch (Employees Entry). "
                                "An administrator picks the branch at the top of the page.")
                return errs
            s.clean = clean
    # Book Issue: its Center opens with the user's center
    bi = S.get("pos_book_issue")
    old = bi.initial
    bi.initial = lambda r, old=old: {**(old(r) if old else {}), "center_code": _my_center()}


_login_defaults()


# =====================================================================================================
# Shop type Tiles (Application Settings): product size / carton / sft prices; invoice lines in Ctn + Pcs + rate
# per sft. Quantity (pieces) and rate per piece are worked out, so stock, costing and Accounts are unchanged.
# The General and Tiles versions of each page are kept side by side; pos/shop.py apply() puts the right one up.
# =====================================================================================================
import dataclasses

from . import shop as SH

_prod = S.get("pos_product")
_PRODUCT_GENERAL = list(_prod.fields)
_PRODUCT_TILES = ["barcode", "product_name", "group", "brand", "model_no", "size_l", "size_w", "size_unit", "pcs_per_ctn",
                  "grade", "purchase_sft_rate", "sft_rate", "unit", "purchase_price", "sales_price", "stock_alert",
                  "active"]
_prod.labels.update({"size_l": "Size: Length", "size_w": "Size: Width", "size_unit": "Size in",
                     "pcs_per_ctn": "Pcs per Carton", "grade": "Grade", "sft_rate": "Sales Rate per Sft",
                     "purchase_sft_rate": "Purchase Rate per Sft"})
_prod.choices["size_unit"] = [("IN", "Inch"), ("MM", "mm")]
_prod.store.update({
    # a tile priced per sft: the price per piece follows (a product without a size keeps its own prices)
    "sales_price": lambda o: SH.piece_price(o, o.sft_rate) if SH.is_tile(o) and dec(o.sft_rate) > 0 else o.sales_price,
    "purchase_price": lambda o: SH.piece_price(o, o.purchase_sft_rate)
    if SH.is_tile(o) and dec(o.purchase_sft_rate) > 0 else o.purchase_price,
})
_PRODUCT_RO_GENERAL = list(_prod.readonly)
_PRODUCT_RO_TILES = [("Sft per piece / carton", lambda o: f"{SH.sft_per_pc(o):.4f} / {SH.sft_per_pc(o) * (o.pcs_per_ctn or 0):.2f}"
                      if SH.is_tile(o) else "- (no size: sold by quantity)"),
                     ("Stock now", lambda o: SH.stock_text(ST.product_stock(o.pk), o))]
_PRODUCT_LIST_GENERAL = list(_prod.list_columns)
_PRODUCT_LIST_TILES = [("Product ID", "product_code"), ("Barcode", "barcode"), ("Product", "product_name"),
                       ("Brand", lambda o: o.brand.brand_name if o.brand_id else ""),
                       ("Size", SH.size_text), ("Grade", "grade"), ("Rate/Sft", "sft_rate"),
                       ("Stock", lambda o: SH.stock_text(ST.product_stock(o.pk), o)),
                       ("Active", lambda o: "Yes" if o.active else "No")]
_PRODUCT_NOTE_GENERAL = _prod.note
_PRODUCT_NOTE_TILES = ("Tiles: give the size of one piece (L × W, inch or mm), the pieces in a carton and the rates per "
                       "sft; the prices per piece are worked out. A product without a size (sanitary, adhesive …) "
                       "is sold by quantity at its Sales Price.")


def _tile_product_fill(price):
    sft_field = "purchase_sft_rate" if price == "purchase_price" else "sft_rate"

    def fill(value, request):
        p = M.Product.objects.filter(pk=value).first() if str(value).isdigit() else None
        if not p:
            return {}
        stock = ST.product_stock(p.pk, center=_my_center())
        tile = SH.is_tile(p)
        out = {"unit": p.unit, "pcs_per_ctn": p.pcs_per_ctn if tile else 0, "sft_per_pc": SH.sft_per_pc(p),
               "sft_rate": getattr(p, sft_field) if tile else getattr(p, price),
               "info": f"{p.product_name}" + (f" {SH.size_text(p)}, {p.pcs_per_ctn} pcs/ctn" if tile else "")
                       + f": stock {SH.stock_text(stock, p)}"}
        if p.stock_alert and stock <= p.stock_alert:
            out["info"] += f" (alert level {p.stock_alert:g})"
        return out
    return fill


def _tile_scan(price):
    sft_field = "purchase_sft_rate" if price == "purchase_price" else "sft_rate"

    def scan(code, request):
        p = find_product(code)
        if not p:
            return {"error": "no active product with this barcode / ID"}
        stock = ST.product_stock(p.pk, center=_my_center())
        tile = SH.is_tile(p) and int(p.pcs_per_ctn or 0) > 0
        return {"key": "product", "inc": "ctn" if tile else "pcs",
                "row": {"product": [p.pk, str(p)], "unit": p.unit, "pcs_per_ctn": p.pcs_per_ctn if SH.is_tile(p) else 0,
                        "sft_per_pc": SH.sft_per_pc(p),
                        "sft_rate": getattr(p, sft_field) if SH.is_tile(p) else getattr(p, price),
                        "ctn" if tile else "pcs": 1},
                "info": f"{p.product_name} (stock {SH.stock_text(stock, p)})"}
    return scan


def _tile_line_store(base):
    """tile line -> quantity (pcs), sft, rate per piece; then the usual totals (base store)"""
    def vals(r):
        p = r.product if r.product_id else None
        if p is not None and SH.is_tile(p):
            return SH.line_values(p, r.ctn, r.pcs, r.sft_rate)
        q = dec(r.pcs) + dec(r.ctn) * int(r.pcs_per_ctn or 0)
        return {"quantity": q, "sft": Decimal(0), "rate": dec(r.sft_rate), "pcs_per_ctn": 0, "sft_per_pc": Decimal(0)}

    out = {
        "ctn": lambda r: dec(r.ctn), "pcs": lambda r: dec(r.pcs), "sft_rate": lambda r: dec(r.sft_rate),
        "discount_rate": lambda r: dec(r.discount_rate),
        "pcs_per_ctn": lambda r: vals(r)["pcs_per_ctn"], "sft_per_pc": lambda r: vals(r)["sft_per_pc"],
        "quantity": lambda r: vals(r)["quantity"], "sft": lambda r: vals(r)["sft"], "rate": lambda r: vals(r)["rate"],
        "total_price": lambda r: vals(r).get("amount", (dec(r.quantity) * dec(r.rate)).quantize(Decimal("0.01"))),
    }
    for k, fn in base.items():
        if k not in out:
            out[k] = fn
    disc = lambda r: (dec(r.total_price) * dec(r.discount_rate) / 100).quantize(Decimal("0.01"))
    out["total_discount"] = disc
    out["net_price"] = lambda r: dec(r.total_price) - disc(r)
    return out


TILE_QTY = "(v('ctn')*v('pcs_per_ctn')+v('pcs'))"
TILE_CALC = {"sft": ("Total Sft", f"{TILE_QTY}*v('sft_per_pc')"),
             "amount": ("Amount", f"(v('sft_per_pc')>0 ? Math.round({TILE_QTY}*v('sft_per_pc')*100)/100 : {TILE_QTY})*v('sft_rate')"),
             "net": ("Net", f"(v('sft_per_pc')>0 ? Math.round({TILE_QTY}*v('sft_per_pc')*100)/100 : {TILE_QTY})*v('sft_rate')*(1-v('discount_rate')/100)")}


def _tile_child(c, price):
    extra = [f for f in c.fields if f not in ("product", "unit", "quantity", "rate", "discount_rate")]
    hide = ["quantity", "rate", "unit", "pcs_per_ctn", "sft_per_pc", "sft"]
    return dataclasses.replace(
        c, fields=["product", "ctn", "pcs", "sft_rate", "discount_rate", *extra, *hide],
        labels={**c.labels, "ctn": "Ctn", "pcs": "Pcs", "sft_rate": "Rate / Sft"},
        hide=list(dict.fromkeys([*c.hide, *hide])), calc=TILE_CALC, totals=["sft", "amount", "net"],
        required=["product"], store=_tile_line_store(c.store),
        fill={**c.fill, "product": _tile_product_fill(price)}, scan=_tile_scan(price) if c.scan else None)


_PRICE_OF = {"pos_purchase": "purchase_price", "pos_purchase_return": "purchase_price"}
_LINE_VERSIONS = {}           # screen key -> (index of the lines child, general child, tiles child)
for _key, _s in list(S.REGISTRY.items()):
    for _i, _c in enumerate(_s.children):
        if _c.model is M.InvoiceLine and _c.prefix == "lines" and not _c.readonly:
            _LINE_VERSIONS[_key] = (_i, _c, _tile_child(_c, _PRICE_OF.get(_key, "sales_price")))


def apply_shop_type(tiles):
    """put up the General or the Tiles version of the product page and of every invoice page's lines"""
    _prod.fields = list(_PRODUCT_TILES if tiles else _PRODUCT_GENERAL)
    _prod.readonly = list(_PRODUCT_RO_TILES if tiles else _PRODUCT_RO_GENERAL)
    _prod.list_columns = list(_PRODUCT_LIST_TILES if tiles else _PRODUCT_LIST_GENERAL)
    _prod.note = _PRODUCT_NOTE_TILES if tiles else _PRODUCT_NOTE_GENERAL
    for key, (i, general, tile) in _LINE_VERSIONS.items():
        S.REGISTRY[key].children[i] = tile if tiles else general
