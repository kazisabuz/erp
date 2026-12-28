"""Sales page and invoice print settings (Administration > Settings > Sales & Print Settings).

- Invoice formats: which print layout a sale uses. Order: the format given on the print link (?fmt=), the
  customer's own format (Customer Invoice Format), the default of the sale type (cash / EMI / POS Sale).
- Fields on the sales pages: optional fields of Cash Sales, EMI Sales and POS Sale can be hidden. A hidden field
  keeps its default (no reference, no discount ...).
"""
from core import site_settings

FORMATS = [
    ("A4", "A4 invoice"),
    ("A4EMI", "A4 invoice + installment schedule"),
    ("A5", "A5 half page invoice"),
    ("POS80", "80 mm receipt (thermal printer)"),
    ("CHALLAN", "Delivery challan (no prices)"),
]
FORMAT_NAMES = dict(FORMATS)

DEFAULTS = [
    # (setting key, label, default format)
    ("POS_FMT_NOR", "Cash sale", "A4"),
    ("POS_FMT_EMI", "EMI sale", "A4EMI"),
    ("POS_FMT_QUICK", "POS Sale (scan & sell)", "POS80"),
]

# optional fields: screen -> short code, {part: [(field, short code, label)]}
OPTIONAL = {
    "pos_cash_sale": ("c", "Cash Sales Entry Form", {
        "master": [("reference_no", "ref", "Reference No"), ("payment_ref", "tref", "Trx ID / Ref No"),
                   ("remarks", "rem", "Remarks")],
        "lines": [("unit", "unit", "Unit"), ("discount_rate", "disc", "Discount %"), ("serial_no", "sn", "Serial No"),
                  ("service_end", "war", "Warranty To")]}),
    "pos_emi_sale": ("e", "EMI Sales Entry Form", {
        "master": [("reference_no", "ref", "Application / Reference No"), ("payment_ref", "tref", "Trx ID / Ref No"),
                   ("total_pay", "pay", "Down payment"), ("remarks", "rem", "Remarks")],
        "lines": [("unit", "unit", "Unit"), ("discount_rate", "disc", "Discount %"), ("serial_no", "sn", "Serial No")]}),
}
QUICK = [("disc", "Discount box"), ("cust", "Customer search (off = every sale is a walk-in sale)")]
HIDE_KEY = "POS_SALE_HIDE"           # e.g. "c:ref,c.l:disc,q:cust"


def hidden_codes():
    raw = site_settings.get_many([(HIDE_KEY, "", "", "text")])[HIDE_KEY]
    return {c for c in raw.split(",") if c}


def save_hidden(codes):
    site_settings.save(HIDE_KEY, ",".join(sorted(codes)))


def quick_hidden():
    h = hidden_codes()
    return {code for code, _ in QUICK if f"q:{code}" in h}


_BASE = {}
_APPLIED = [None]


def apply(force=False):
    """take hidden fields off the sales screens (runs before each screen page: a change shows at once)"""
    from engine import screens as S

    from . import shop
    from .screen_defs import apply_shop_type
    tiles = shop.is_tiles()
    codes = ",".join(sorted(hidden_codes()))
    raw = codes + ("|TILES" if tiles else "")
    if raw == _APPLIED[0] and not force:
        return
    apply_shop_type(tiles)              # General or Tiles version of the product / invoice pages
    h = set(codes.split(",")) if codes else set()
    for key, (sc, _, parts) in OPTIONAL.items():
        s = S.REGISTRY.get(key)
        if s is None:
            continue
        lines = next((c for c in s.children if c.prefix == "lines"), None)
        if (key, tiles) not in _BASE:
            _BASE[(key, tiles)] = (list(s.fields), list(lines.fields) if lines else [], list(lines.totals) if lines else [])
        base_m, base_l, base_t = _BASE[(key, tiles)]
        off_m = {f for f, code, _ in parts["master"] if f"{sc}:{code}" in h}
        off_l = {f for f, code, _ in parts["lines"] if f"{sc}.l:{code}" in h}
        s.fields = [f for f in base_m if f not in off_m]
        if lines:
            lines.fields = [f for f in base_l if f not in off_l]
            lines.totals = [t for t in base_t if t not in off_l]
    _APPLIED[0] = raw


class SalesFieldsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/s/pos_"):
            try:
                apply()
            except Exception:            # before migrate
                pass
        return self.get_response(request)


# ------------------------------------------------------------------ which format prints

def default_format(kind):
    key = {"NOR": "POS_FMT_NOR", "EMI": "POS_FMT_EMI", "QUICK": "POS_FMT_QUICK"}.get(kind, "POS_FMT_NOR")
    vals = site_settings.get_many([(k, l, d, "text") for k, l, d in DEFAULTS])
    v = vals.get(key) or "A4"
    return v if v in FORMAT_NAMES else "A4"


def format_for(inv, quick=False):
    from .models import CustomerInvoiceFormat
    if inv.tran_type != "SL":
        return "A4"
    if inv.customer_id:
        f = CustomerInvoiceFormat.objects.filter(customer_id=inv.customer_id).values_list("fmt", flat=True).first()
        if f in FORMAT_NAMES:
            return f
    if inv.tran_type != "SL":
        return "A4"
    return default_format("QUICK" if quick else (inv.sales_type or "NOR"))


def print_url(inv, fmt=None, quick=False):
    from django.urls import reverse
    fmt = fmt or format_for(inv, quick)
    if fmt == "POS80":
        return reverse("pos:quick_receipt", args=[inv.pk])
    return reverse("pos:invoice_print", args=[inv.pk]) + f"?fmt={fmt}"


# ------------------------------------------------------------------ product search: which fields, in which order

PRODUCT_FIELDS = [
    # (code, label, model lookup)
    ("name", "Product name", "product_name"),
    ("model", "Model no", "model_no"),
    ("code", "Product ID", "product_code"),
    ("barcode", "Barcode", "barcode"),
    ("group", "Product group", "group__group_name"),
    ("brand", "Brand", "brand__brand_name"),
    ("unit", "Unit", "unit"),
    ("price", "Sales price", "sales_price"),
]
PRODUCT_LOOKUP = {c: f for c, _, f in PRODUCT_FIELDS}
PRODUCT_KEY = "POS_PRODUCT_SEARCH"
PRODUCT_DEFAULT = "name,model,code"
_PCACHE = {"val": None, "t": 0.0}


def product_fields():
    """the chosen product fields, in order (kept 30 seconds between reads)"""
    import time
    if _PCACHE["val"] is None or time.time() - _PCACHE["t"] > 30:
        try:
            raw = site_settings.get_many([(PRODUCT_KEY, "", PRODUCT_DEFAULT, "text")])[PRODUCT_KEY]
        except Exception:
            raw = PRODUCT_DEFAULT
        val = [c for c in (raw or PRODUCT_DEFAULT).split(",") if c in PRODUCT_LOOKUP] or PRODUCT_DEFAULT.split(",")
        _PCACHE.update(val=val, t=time.time())
    return _PCACHE["val"]


def save_product_fields(codes):
    codes = [c for c in codes if c in PRODUCT_LOOKUP] or PRODUCT_DEFAULT.split(",")
    site_settings.save(PRODUCT_KEY, ",".join(codes))
    _PCACHE.update(val=codes, t=0.0)


def _value(p, code):
    if code == "group":
        g = getattr(p, "group", None)
        return g.group_name if g else ""
    if code == "brand":
        b = getattr(p, "brand", None) if getattr(p, "brand_id", None) else None
        return b.brand_name if b else ""
    if code == "price":
        return f"{p.sales_price:,.2f}" if p.sales_price else ""
    return str(getattr(p, PRODUCT_LOOKUP[code]) or "")


def product_label(p):
    """the product as shown in lists and search results: the chosen fields joined with ' - '"""
    parts = [v for v in (_value(p, c) for c in product_fields()) if v]
    return " - ".join(parts) or p.product_name


def product_search(qs, text):
    """products whose chosen fields, joined together, hold every word of the text (any order)"""
    from django.db.models import CharField, Value
    from django.db.models.functions import Cast, Coalesce, Concat
    words = [w for w in (text or "").split() if w]
    if not words:
        return qs
    parts = []
    for c in product_fields():
        f = PRODUCT_LOOKUP[c]
        parts += [Coalesce(Cast(f, CharField()), Value("")), Value(" ")]
    qs = qs.annotate(_search=Concat(*parts, output_field=CharField()))
    for w in words:
        qs = qs.filter(_search__icontains=w)
    if "group" in product_fields():
        qs = qs.select_related("group")
    return qs


# ------------------------------------------------------------------ 80 mm receipt layout (every part can be set)

RECEIPT = [
    # (group, key, label, default, kind)   kind: bool | text | int | choice:a=A|b=B
    ("Paper", "RCPT_WIDTH", "Paper width", "80", "choice:80=80 mm|58=58 mm"),
    ("Paper", "RCPT_FONT", "Font size (px)", "12", "int"),
    ("Paper", "RCPT_COPIES", "Copies per print", "1", "int"),
    ("Header", "RCPT_HEAD_NAME", "Company name", "1", "bool"),
    ("Header", "RCPT_HEAD_ADDR", "Address", "company", "choice:company=Company address|branch=Branch address|none=No address"),
    ("Header", "RCPT_HEAD_PHONE", "Phone", "1", "bool"),
    ("Header", "RCPT_TITLE", "Title", "Sales Receipt", "text"),
    ("Details", "RCPT_SHOW_INVNO", "Invoice no", "1", "bool"),
    ("Details", "RCPT_SHOW_DATE", "Date", "1", "bool"),
    ("Details", "RCPT_SHOW_TIME", "Time", "1", "bool"),
    ("Details", "RCPT_SHOW_COUNTER", "Counter / branch", "1", "bool"),
    ("Details", "RCPT_COUNTER_LABEL", "Counter label", "Counter ID", "text"),
    ("Details", "RCPT_SHOW_SERVED", "Served by", "1", "bool"),
    ("Details", "RCPT_SERVED_AS", "Served by shows", "name", "choice:name=Employee name|user=User name|id=Employee ID"),
    ("Details", "RCPT_SHOW_CUST_ID", "Customer ID", "1", "bool"),
    ("Details", "RCPT_SHOW_CUST_NAME", "Customer name", "1", "bool"),
    ("Details", "RCPT_SHOW_CUST_PHONE", "Customer mobile", "0", "bool"),
    ("Items", "RCPT_ITEM_LAYOUT", "Item lines", "table", "choice:table=One line (SL, item, price, qty, total)|two=Two lines (item, then qty × price)"),
    ("Items", "RCPT_SHOW_SL", "SL No.", "1", "bool"),
    ("Items", "RCPT_SHOW_CODE", "Item code", "0", "bool"),
    ("Items", "RCPT_SHOW_MODEL", "Model no", "1", "bool"),
    ("Items", "RCPT_SHOW_UNIT", "Unit", "0", "bool"),
    ("Items", "RCPT_SHOW_ITEMDISC", "Line discount", "0", "bool"),
    ("Totals", "RCPT_SHOW_TOTAL", "Total (before discount)", "1", "bool"),
    ("Totals", "RCPT_SHOW_VAT", "VAT line", "1", "bool"),
    ("Totals", "RCPT_VAT_RATE", "VAT % (included in the price)", "0", "int"),
    ("Totals", "RCPT_SHOW_DISC", "Discount", "1", "bool"),
    ("Totals", "RCPT_SHOW_ADJ", "Less adjustment", "1", "bool"),
    ("Totals", "RCPT_NET_LABEL", "Net amount label", "Net Amount", "text"),
    ("Totals", "RCPT_CURRENCY", "Currency", "TK", "text"),
    ("Totals", "RCPT_NET_BOX", "Box around net amount", "1", "bool"),
    ("Payment", "RCPT_SHOW_PAYTYPE", "Pay type", "1", "bool"),
    ("Payment", "RCPT_SHOW_PAYSPLIT", "Paid by type / paid by cash", "1", "bool"),
    ("Payment", "RCPT_SHOW_REF", "Trx ID / card no", "1", "bool"),
    ("Payment", "RCPT_SHOW_CHANGE", "Change given", "1", "bool"),
    ("Payment", "RCPT_SHOW_DUE", "Due", "1", "bool"),
    ("Footer", "RCPT_FOOT1", "Footer line 1", "", "text"),
    ("Footer", "RCPT_FOOT2", "Footer line 2", "", "text"),
    ("Footer", "RCPT_FOOT3", "Footer line 3", "", "text"),
    ("Footer", "RCPT_SHOW_BARCODE", "Invoice no as barcode", "0", "bool"),
]


def receipt_settings():
    """{short key: value} of the receipt layout: 'width', 'show_time' (True/False) ..."""
    vals = site_settings.get_many([(k, l, d, "text") for _, k, l, d, _ in RECEIPT])
    out = {}
    for _, k, _, d, kind in RECEIPT:
        v = vals.get(k, d)
        name = k[5:].lower()
        if kind == "bool":
            out[name] = str(v) == "1"
        elif kind == "int":
            try:
                out[name] = int(v)
            except (TypeError, ValueError):
                out[name] = int(d)
        else:
            out[name] = v if v is not None else d
    out["font"] = min(max(out["font"], 8), 18)
    out["copies"] = min(max(out["copies"], 1), 5)
    return out


def receipt_form():
    """groups of fields for the settings page"""
    vals = site_settings.get_many([(k, l, d, "text") for _, k, l, d, _ in RECEIPT])
    groups = []
    for g, k, label, d, kind in RECEIPT:
        if not groups or groups[-1][0] != g:
            groups.append((g, []))
        f = {"key": k, "label": label, "kind": kind.split(":")[0], "value": vals.get(k, d)}
        if kind.startswith("choice:"):
            f["choices"] = [tuple(c.split("=", 1)) for c in kind[7:].split("|")]
        groups[-1][1].append(f)
    return groups


def save_receipt(post):
    for _, k, _, d, kind in RECEIPT:
        if kind == "bool":
            site_settings.save(k, "1" if post.get(k) else "0")
        elif k in post:
            site_settings.save(k, post.get(k, "").strip())


# ------------------------------------------------------------------ costing method (product cost & profit)

COST_METHODS = [("FIFO", "FIFO - first in, first out"), ("AVG", "Weighted average"),
                ("SERIAL", "Specific identification by serial no (others FIFO)")]
COST_KEY = "POS_COST_METHOD"


def cost_method():
    v = site_settings.get_many([(COST_KEY, "", "FIFO", "text")])[COST_KEY]
    return v if v in dict(COST_METHODS) else "FIFO"


# --------------------------------------------------------------- EMI: defaults of a new plan, installment rounding
EMI_FIELDS = [("POS_EMI_INSTALLMENTS", "Default no. of installments", "12", "text"),
              ("POS_EMI_FREQUENCY", "Default frequency", "M", "text"),
              ("POS_EMI_ROUND", "Round installment up to", "1", "text")]
EMI_ROUNDS = [("1", "1 Tk (whole taka)"), ("5", "5 Tk"), ("10", "10 Tk"), ("50", "50 Tk"), ("100", "100 Tk")]


def emi_defaults():
    v = site_settings.get_many(EMI_FIELDS)
    n = v["POS_EMI_INSTALLMENTS"]
    f = v["POS_EMI_FREQUENCY"]
    r = v["POS_EMI_ROUND"]
    return {"installments": int(n) if str(n).isdigit() and 0 < int(n) <= 360 else 12,
            "frequency": f if f in ("D", "W", "M") else "M",
            "round": int(r) if r in dict(EMI_ROUNDS) else 1}


def save_emi(post):
    n = (post.get("POS_EMI_INSTALLMENTS") or "").strip()
    if n.isdigit() and 0 < int(n) <= 360:
        site_settings.save("POS_EMI_INSTALLMENTS", n)
    if post.get("POS_EMI_FREQUENCY") in ("D", "W", "M"):
        site_settings.save("POS_EMI_FREQUENCY", post["POS_EMI_FREQUENCY"])
    if post.get("POS_EMI_ROUND") in dict(EMI_ROUNDS):
        site_settings.save("POS_EMI_ROUND", post["POS_EMI_ROUND"])


# --------------------------------------------------------------- memo numbers of payment receipts / deposits
MEMO_CHECK_KEY = "POS_MEMO_BOOK_CHECK"


def memo_check():
    """Y = a receipt's memo no. must be a leaf of a memo book issued to the branch (Memo Book Issue)"""
    return site_settings.get_many([(MEMO_CHECK_KEY, "", "N", "text")])[MEMO_CHECK_KEY] == "Y"


def save_memo_check(post):
    site_settings.save(MEMO_CHECK_KEY, "Y" if post.get(MEMO_CHECK_KEY) else "N")
