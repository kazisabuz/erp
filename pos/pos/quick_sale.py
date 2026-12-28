"""POS Sale: the quick sale page (scan a barcode, take the money, print). It saves a normal cash sale (SL...,
sales type Normal) through the same steps as Cash Sales Entry: stock check, totals, Accounts voucher.

Walk-in customer: client C000000, made by itself. Money due is allowed only for a named customer.
A discount for the whole sale is spread over the lines as the same discount percent.
"""
import datetime
import json
from decimal import ROUND_HALF_UP, Decimal

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from core import site_settings

from . import accounting as A
from . import models as M
from core.branch import scope

from . import sales_settings as SS
from . import shop as SH

from . import stock as ST

WALK_IN = "C000000"
TWO = Decimal("0.01")


def _d(v):
    try:
        return Decimal(str(v or 0)).quantize(TWO, ROUND_HALF_UP)
    except Exception:
        return Decimal(0)


def walk_in_customer(request):
    from sales.models import Clients

    from .screen_defs import _app_user, _my_center
    c = Clients.objects.filter(client_id=WALK_IN).first()
    if c is None:
        c = Clients.objects.create(client_id=WALK_IN, branch_code=100, client_name="Walk-in Customer", client_type="CCL",
                                   client_phone="", center_code=_my_center(), client_center_serial="000000",
                                   client_joining_date=datetime.date.today(), app_user_id=_app_user())
    return c


def _product_json(p, stock):
    out = {"id": p.pk, "code": p.product_code, "barcode": p.barcode or "", "name": str(p.product_name),
           "model": p.model_no, "label": SS.product_label(p), "unit": p.unit, "rate": float(p.sales_price), "stock": float(stock)}
    if SH.is_tiles() and SH.is_tile(p):          # Tiles: sold in ctn + pcs at a rate per sft
        out.update({"tile": True, "ppc": int(p.pcs_per_ctn or 0), "spp": float(SH.sft_per_pc(p)),
                    "sft_rate": float(p.sft_rate or 0) or float(p.sales_price) / float(SH.sft_per_pc(p)),
                    "size": SH.size_text(p), "grade": p.grade, "stock_text": SH.stock_text(stock, p)})
    return out


@login_required
def page(request):
    from .screen_defs import _my_center, _my_employee
    from hr.models import Employee
    from .screen_defs import _type_number
    emp = Employee.objects.filter(emp_id=_my_employee()).first() if _my_employee() else None
    center = M.Center.objects.filter(center_code=_my_center()).first()
    pays = list(M.PaymentType.objects.filter(active=True)) or [M.PaymentType(code="C", name="Cash", kind="C", color="#1E7B4F")]
    return render(request, "pos/quick_sale.html", {
        "next_no": _type_number(M.Invoice, "invoice_no", "SL", "tran_type", "SL"), "today": datetime.date.today(),
        "center": center, "employee": emp, "hide": SS.quick_hidden(), "shop": SH.settings(),
        "pays": [{"code": p.code, "name": p.name, "kind": p.kind, "ref": p.needs_ref, "ref_label": p.ref_label or "Ref no",
                  "color": p.color or "#047857"} for p in pays],
        "last": scope(M.Invoice.objects.filter(tran_type="SL", sales_type="NOR")).order_by("-pk")
        .values_list("pk", flat=True).first(),
    })


@login_required
def find(request):
    """scan / search: exact barcode or product code first, else names containing the words (10 at most)"""
    q = request.GET.get("q", "").strip()
    if not q:
        return JsonResponse({"items": []})
    qs = M.Product.objects.filter(active=True)
    exact = list(qs.filter(Q(barcode=q) | Q(product_code=q))[:2])
    # else every word in the product fields chosen in Sales & Print Settings (name, model, ID ... joined)
    items = exact or list(SS.product_search(qs, q).order_by("product_name")[:10])
    from .screen_defs import _my_center
    stock = ST.stock_map([p.pk for p in items], center=_my_center())
    return JsonResponse({"items": [_product_json(p, stock.get(p.pk, 0)) for p in items], "exact": bool(exact)})


@login_required
def customers(request):
    from sales.models import Clients
    q = request.GET.get("q", "").strip()
    from core import branch as B
    qs = B.scope(Clients.objects.filter(client_id__startswith="C").exclude(client_id=WALK_IN))
    if q:
        qs = qs.filter(Q(client_name__icontains=q) | Q(client_mobile__icontains=q) | Q(client_phone__icontains=q)
                       | Q(client_id__icontains=q))
    out = []
    for c in qs.order_by("client_name")[:15]:
        out.append({"id": c.client_id, "name": c.client_name, "mobile": c.client_mobile or c.client_phone or "",
                    "deposit": float(ST.deposit_balance(c.client_id))})
    return JsonResponse({"items": out})


@login_required
@require_POST
def save(request):
    from sales.models import Clients

    from .screen_defs import _invoice_after_save, _my_center, _my_employee, _type_number
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except ValueError:
        return JsonResponse({"ok": False, "error": "Bad request."}, status=400)
    rows = data.get("lines") or []
    if not _my_center():
        return JsonResponse({"ok": False, "error": "Your user has no branch: link it to an employee with a branch, "
                                                  "or (administrator) pick the branch at the top."})
    if not rows:
        return JsonResponse({"ok": False, "error": "Scan at least one product."})
    tiles = SH.is_tiles()
    errors, lines, want = [], [], {}
    for r in rows:
        p = M.Product.objects.filter(pk=r.get("id"), active=True).first()
        tile = None
        if p is not None and tiles and SH.is_tile(p):     # Tiles: ctn + pcs at the product's rate per sft
            sr = _d(p.sft_rate) or (_d(p.sales_price) / SH.sft_per_pc(p)).quantize(TWO)
            tile = SH.line_values(p, r.get("ctn"), r.get("pcs"), sr)
            tile.update({"ctn": _d(r.get("ctn")), "pcs": _d(r.get("pcs")), "sft_rate": sr})
            qty = tile["quantity"]
        else:
            qty = _d(r.get("qty"))
        if p is None or qty <= 0:
            errors.append("A line has no product or no quantity.")
            continue
        lines.append((p, qty, tile["rate"] if tile else _d(p.sales_price), tile))
        want[p] = want.get(p, Decimal(0)) + qty
    for p, q in want.items():
        have = ST.product_stock(p.pk, center=_my_center())
        if q > have:
            errors.append(f"{p.product_name}: only {SH.stock_text(have, p) if tiles else f'{have:g}'} in stock.")
    sub = sum(tile["amount"] if tile else q * rate for _, q, rate, tile in lines)
    disc = _d(data.get("discount"))
    if disc < 0 or disc > sub:
        errors.append("Discount can not be more than the subtotal.")
    net = sub - disc
    paid = _d(data.get("paid"))
    pay_code = data.get("payment_type") or "C"
    pt = M.PaymentType.objects.filter(code=pay_code, active=True).first()
    if pt is None and pay_code != "C":
        errors.append("Unknown payment type.")
    kind = pt.kind if pt else "C"
    ref = (data.get("payment_ref") or "").strip()[:50]
    if pt and pt.needs_ref and not ref and paid > 0:
        errors.append(f"Give the {pt.ref_label or 'reference no'}.")
    cid = (data.get("customer") or "").strip()
    cust = scope(Clients.objects.filter(client_id=cid)).first() if cid and cid != WALK_IN else None
    if cid and cid != WALK_IN and cust is None:
        errors.append("Customer not found.")
    take = min(paid, net)                       # paid over the total = change given back
    if cust is None and take < net:
        errors.append("Walk-in customer: the full amount must be paid (choose a named customer to leave money due).")
    if kind == "D":
        if cust is None:
            errors.append("Payment from deposit needs a named customer.")
        elif take > ST.deposit_balance(cust.client_id):
            errors.append(f"Deposit balance is only {ST.deposit_balance(cust.client_id):,.2f}.")
    if errors:
        return JsonResponse({"ok": False, "error": " ".join(dict.fromkeys(errors))})
    rate_pct = (disc * 100 / sub) if sub else Decimal(0)
    try:
        with transaction.atomic():
            cust = cust or walk_in_customer(request)
            inv = M.Invoice.objects.create(
                invoice_no=_type_number(M.Invoice, "invoice_no", "SL", "tran_type", "SL"), tran_type="SL",
                sales_type="NOR", invoice_date=datetime.date.today(), customer=cust, center_code=_my_center(),
                entered_by=_my_employee(), payment_type=pt.code if pt else "C", payment_ref=ref, total_pay=take,
                remarks="POS Sale")
            left = disc
            for i, (p, qty, rate, tile) in enumerate(lines):
                total = tile["amount"] if tile else (qty * rate).quantize(TWO)
                d = left if i == len(lines) - 1 else (total * rate_pct / 100).quantize(TWO, ROUND_HALF_UP)
                d = min(d, total, left)
                left -= d
                M.InvoiceLine.objects.create(invoice=inv, product=p, unit=p.unit, quantity=qty, rate=rate,
                                             total_price=total, discount_rate=rate_pct.quantize(TWO), total_discount=d,
                                             net_price=total - d, cost_rate=p.purchase_price,
                                             sales_person=_my_employee(),
                                             **({k: tile[k] for k in ("ctn", "pcs", "sft", "sft_rate", "pcs_per_ctn",
                                                                      "sft_per_pc")} if tile else {}))
            _invoice_after_save(inv, request, True)
    except ValueError as e:
        return JsonResponse({"ok": False, "error": str(e)})
    return JsonResponse({"ok": True, "invoice_no": inv.invoice_no, "pk": inv.pk, "change": float(paid - take),
                         "receipt": SS.print_url(inv, quick=True),
                         "next_no": _type_number(M.Invoice, "invoice_no", "SL", "tran_type", "SL")})


def receipt_context(request, inv):
    """everything the receipt / invoice layouts show (Sales & Print Settings > Receipt layout)"""
    from django.utils import timezone
    rs = SS.receipt_settings()
    emp = None
    try:
        from hr.models import Employee
        emp = Employee.objects.filter(emp_id=inv.entered_by).first() if str(inv.entered_by or "").isdigit() else None
    except Exception:
        pass
    if rs["served_as"] == "id":
        served = emp.emp_display_id if emp else ""
    elif rs["served_as"] == "user":
        served = getattr(inv, "created_by", "") or ""
    else:
        served = emp.ename if emp else (getattr(inv, "created_by", "") or "")
    center = M.Center.objects.filter(center_code=inv.center_code).first()
    company = site_settings.company_info()
    address, phone = company["company_address"], company["company_mobile"]
    if rs["head_addr"] == "branch" and center:
        address, phone = center.address or address, center.phone1 or phone
    elif rs["head_addr"] == "none":
        address = ""
    when = getattr(inv, "created_on", None)
    when = timezone.localtime(when) if when else None
    kind = M.PaymentType.objects.filter(code=inv.payment_type or "C").values_list("kind", flat=True).first() or "C"
    paid = request.GET.get("paid")
    paid = _d(paid) if paid else None
    net = _d(inv.net_amount)
    vat = (net * rs["vat_rate"] / (100 + rs["vat_rate"])).quantize(TWO) if rs["vat_rate"] else Decimal(0)
    lines = list(inv.lines.select_related("product"))
    tiles = SH.is_tiles()
    for l in lines:                       # Tiles: carton / pieces / sft of each tile line (pos/shop.py)
        l.tile = tiles and Decimal(l.sft_per_pc or 0) > 0
        if l.tile:
            l.t_ctn, l.t_pcs = SH.ctn_pcs(l.quantity, l.pcs_per_ctn)
            l.t_size = SH.size_text(l.product)
    foot = [x for x in (rs["foot1"], rs["foot2"], rs["foot3"]) if x] or \
        [x for x in (company["invoice_line1"] or "Thank you", company["invoice_line2"], company["invoice_line3"]) if x]
    return {
        "inv": inv, "lines": lines, "tiles": tiles, "company": company, "address": address, "phone": phone, "rs": rs,
        "copies": range(rs["copies"]), "pay": A.payment_name(inv.payment_type), "pay_kind": kind,
        "served": served, "walk_in": inv.customer_id == WALK_IN, "when": when, "center": center, "vat": vat,
        "paid": paid, "change": (paid - _d(inv.total_pay)) if paid else None,
        "card_paid": _d(inv.total_pay) if kind != "C" else Decimal(0),
        "cash_paid": _d(inv.total_pay) if kind == "C" else Decimal(0), "foot": foot,
        "auto": request.GET.get("print") == "1"}


@login_required
def receipt(request, pk):
    """80 mm receipt; its layout is set in Sales & Print Settings > Receipt layout"""
    inv = get_object_or_404(scope(M.Invoice.objects.select_related("customer")), pk=pk)
    return render(request, "pos/quick_receipt.html", receipt_context(request, inv))
