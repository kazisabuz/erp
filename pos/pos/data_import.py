"""Administration > Setup > 7. Data Import (Excel): a new client's products and opening stock from one Excel file.

1. Download the template (an .xlsx with an Instructions sheet, a Products sheet and an Opening Stock sheet).
2. The client fills it in; Upload it here: every row is checked and shown (new / update / error) before anything
   is saved.
3. Import: product groups and brands that are missing are made, products are added (or updated), and the
   opening stock of each branch is saved as one Opening Stock record (OS000001 ...), which
     - adds the stock (pos/stock.py SIGN["OS"] = +1),
     - is the first FIFO / average cost layer of each product (pos/sql/pos_functions.sql),
     - posts one Accounts voucher: Dr Stock in hand, Cr Opening stock balance (pos/accounting.py).
   All of it is one transaction: an error saves nothing.
An Opening Stock record can be deleted here (stock and its voucher go back), e.g. to import it again.
"""
import datetime
import io
import json
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core import branch as B
from core import rights as R
from engine import screens as S

from . import accounting as A
from . import models as M
from . import shop as SH

RIGHT = "page:data_import"
SESSION = "pos_import"
MAX_ROWS = 20000

PRODUCT_COLS = [
    # (key, header, required, note)
    ("code", "Product Code", False, "Leave empty: numbered by itself. Give it to keep the client's old codes."),
    ("barcode", "Barcode", False, "Leave empty: the product code is used as barcode."),
    ("name", "Product Name", True, "Required."),
    ("group", "Group", True, "Required. A new group name is made by itself."),
    ("brand", "Brand", False, "A new brand name is made by itself."),
    ("model", "Model No", False, ""),
    ("unit", "Unit", False, "Pcs, Kg, Ltr, Box, Bag ... Empty: Pcs."),
    ("purchase_price", "Purchase Price", False, "Per unit. Also the opening stock cost when the Opening Stock sheet has no cost."),
    ("sales_price", "Sales Price", False, "Per unit."),
    ("alert", "Alert Qty", False, "Low-stock warning level."),
    ("active", "Active", False, "Y or N. Empty: Y."),
]
TILE_COLS = [
    ("size_l", "Size Length", False, "Tiles: length of one piece."),
    ("size_w", "Size Width", False, "Tiles: width of one piece."),
    ("size_unit", "Size Unit", False, "IN (inch) or MM. Empty: IN."),
    ("pcs_per_ctn", "Pcs per Carton", False, "Tiles: pieces in one carton."),
    ("grade", "Grade", False, "A, B, Commercial ..."),
    ("purchase_sft_rate", "Purchase Rate per Sft", False, "Tiles: the purchase price per piece is worked out."),
    ("sft_rate", "Sales Rate per Sft", False, "Tiles: the sales price per piece is worked out."),
]
STOCK_COLS = [
    ("product", "Product", True, "Required: the product's Product Code, Barcode or exact Product Name."),
    ("branch", "Branch Code", False, "e.g. 101. Empty: the branch you work in."),
    ("qty", "Quantity", False, "Stock in units (pieces for tiles). Tiles may give Ctn and Pcs instead."),
    ("ctn", "Ctn", False, "Tiles: cartons."),
    ("pcs", "Pcs", False, "Tiles: loose pieces."),
    ("cost", "Cost Rate", False, "Cost per unit. Empty: the product's Purchase Price."),
    ("serial", "Serial No", False, "Optional (serial-number costing): one serial per row with Quantity 1."),
]


def _need(request, action):
    if not R.allowed(request.user, RIGHT, action):
        raise PermissionDenied


def _product_cols():
    return PRODUCT_COLS + (TILE_COLS if SH.is_tiles() else [])


def _d(v):
    if v in (None, ""):
        return None
    try:
        return Decimal(str(v).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return "bad"


def _active(v):
    v = str(v or "").strip().upper()
    if v in ("Y", "YES", "ACTIVE", "1", "TRUE", "A"):
        return True
    if v in ("N", "NO", "INACTIVE", "0", "FALSE", "I"):
        return False
    return None


def _s(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():     # Excel keeps 8941100512345 as a number
        v = int(v)
    return str(v).strip()


# =============================================================== the template
def template(request):
    _need(request, "view")
    try:
        from openpyxl import Workbook
        from openpyxl.comments import Comment
        from openpyxl.styles import Alignment, Font, PatternFill
    except ImportError:
        messages.error(request, "The Excel package is missing on the server: run  pip install openpyxl  and restart.")
        return redirect("pos:data_import")
    wb = Workbook()
    head = PatternFill("solid", fgColor="064E3B")
    req = PatternFill("solid", fgColor="B45309")
    white = Font(bold=True, color="FFFFFF")

    ins = wb.active
    ins.title = "Instructions"
    tiles = SH.is_tiles()
    lines = [
        ("KAHS POS - products and opening stock", True),
        ("How to fill this file / ফাইলটি যেভাবে পূরণ করবেন", True),
        ("1. Sheet 'Products': one row per product. Orange headings are required. Do not rename or move the headings.", False),
        ("   'Products' শিটে প্রতি সারিতে একটি পণ্য। কমলা রঙের কলাম অবশ্যই পূরণ করবেন। হেডিং বদলাবেন না।", False),
        ("2. Sheet 'Opening Stock': one row per product and branch with the stock in hand on the opening date.", False),
        ("   'Opening Stock' শিটে প্রতি পণ্য ও শাখার জন্য এক সারি: শুরুর তারিখের মজুদ ও ক্রয়মূল্য।", False),
        ("3. Product in 'Opening Stock' = its Product Code, Barcode or the exact Product Name from 'Products'.", False),
        ("4. Numbers only in number columns (no 'Tk', no text). Prices per unit" + (" (per piece for tiles; or give the rates per sft)." if tiles else "."), False),
        ("5. Group and Brand names that do not exist yet are made by themselves (same spelling = same group).", False),
        ("6. A product already in the POS (same Product Code or Barcode) is updated if you tick 'Update existing products', else left as it is.", False),
        ("7. Upload: Administration > Setup > 7. Data Import. Every row is checked and shown before anything is saved.", False),
        ("8. Opening stock adds stock and posts one voucher per branch: Dr Stock in hand, Cr Opening stock balance.", False),
        ("", False),
        ("Example rows (do not copy into the sheets):", True),
    ]
    for text, bold in lines:
        ins.append([text])
        if bold:
            ins.cell(row=ins.max_row, column=1).font = Font(bold=True, size=13 if ins.max_row == 1 else 11)
    ins.append(["Products:", "Product Code", "Barcode", "Product Name", "Group", "Brand", "Unit", "Purchase Price", "Sales Price"])
    ins.append(["", "", "8941100512345", "LED Bulb 18W", "Electric", "Walton", "Pcs", 180, 250])
    if tiles:
        ins.append(["Tiles:", "", "", "Floor Matt 24x24", "Floor Tiles", "RAK", "Pcs", "", "",
                    "Size 24 x 24 IN, 4 pcs per carton, purchase 70 / sales 80 per sft"])
    ins.append(["Opening Stock:", "Product", "Branch Code", "Quantity", "", "", "", "Cost Rate"])
    ins.append(["", "8941100512345", "101", 120, "", "", "", 180])
    ins.column_dimensions["A"].width = 16
    for col in "BCDEFGHIJ":
        ins.column_dimensions[col].width = 18
    for r in range(1, 15):
        ins.cell(row=r, column=1).alignment = Alignment(wrap_text=False)

    def sheet(title, cols):
        ws = wb.create_sheet(title)
        for i, (key, label, required, note) in enumerate(cols, start=1):
            c = ws.cell(row=1, column=i, value=label)
            c.fill, c.font = (req if required else head), white
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            if note:
                c.comment = Comment(note, "KAHS POS")
            ws.column_dimensions[c.column_letter].width = max(14, len(label) + 4)
        ws.row_dimensions[1].height = 32
        ws.freeze_panes = "A2"
        return ws
    ws = sheet("Products", _product_cols())
    ws.column_dimensions["C"].width = 40
    sheet("Opening Stock", STOCK_COLS).column_dimensions["A"].width = 28

    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = 'attachment; filename="pos_import_template.xlsx"'
    return resp


# =============================================================== reading and checking
def _read(upload):
    """{sheet key: [row dicts]} from the uploaded .xlsx (headings matched by name, any order)"""
    from openpyxl import load_workbook
    wb = load_workbook(upload, read_only=True, data_only=True)
    out = {}
    for key, title, cols in (("products", "Products", _product_cols()), ("stock", "Opening Stock", STOCK_COLS)):
        ws = next((wb[n] for n in wb.sheetnames if n.strip().lower() == title.lower()), None)
        if ws is None:
            out[key] = []
            continue
        rows = ws.iter_rows(values_only=True)
        header = next(rows, None) or []
        names = {label.lower(): k for k, label, *_ in cols}
        idx = {}
        for i, h in enumerate(header):
            k = names.get(_s(h).rstrip("*").strip().lower())
            if k:
                idx[k] = i
        data = []
        for n, row in enumerate(rows, start=2):
            if n > MAX_ROWS + 1:
                break
            rec = {k: "" for k, *_ in cols}
            rec.update({k: _s(row[i]) if i < len(row) else "" for k, i in idx.items()})
            if any(rec.values()):
                rec["row_no"] = n
                data.append(rec)
        out[key] = data
    return out


def _check(data, update, request):
    """the rows with a status (new / update / skip / error) and messages; nothing is saved"""
    tiles = SH.is_tiles()
    by_code = {p.product_code.lower(): p for p in M.Product.objects.all()}
    by_bar = {p.barcode.lower(): p for p in M.Product.objects.exclude(barcode=None).exclude(barcode="")}
    by_name = {}
    for p in M.Product.objects.all():
        by_name.setdefault(p.product_name.strip().lower(), []).append(p)
    groups = {g.group_name.strip().lower() for g in M.ProductGroup.objects.all()}
    brands = {b.brand_name.strip().lower() for b in M.Brand.objects.all()}
    new_groups, new_brands = set(), set()
    seen_code, seen_bar, file_keys = {}, {}, {}
    prows = []
    for r in data["products"]:
        errs, warn = [], []
        name, grp = r.get("name", ""), r.get("group", "")
        if not name:
            errs.append("Product Name is empty")
        if not grp:
            errs.append("Group is empty")
        elif grp.lower() not in groups:
            new_groups.add(grp)
        if r.get("brand") and r["brand"].lower() not in brands:
            new_brands.add(r["brand"])
        for k in ("purchase_price", "sales_price", "alert", "size_l", "size_w", "pcs_per_ctn", "purchase_sft_rate", "sft_rate"):
            v = _d(r.get(k))
            if v == "bad":
                errs.append(f"{dict((c[0], c[1]) for c in _product_cols()).get(k, k)} is not a number: {r.get(k)}")
            elif v is not None and v < 0:
                errs.append(f"{k.replace('_', ' ')} can not be less than 0")
        if r.get("active") and _active(r["active"]) is None:
            errs.append(f"Active must be Y or N (not '{r['active']}')")
        if tiles and r.get("size_unit") and r["size_unit"].upper() not in ("IN", "MM"):
            errs.append("Size Unit must be IN or MM")
        code, bar = r.get("code", "").lower(), r.get("barcode", "").lower()
        if code and code in seen_code:
            errs.append(f"Product Code {r['code']} is also on row {seen_code[code]}")
        if bar and bar in seen_bar:
            errs.append(f"Barcode {r['barcode']} is also on row {seen_bar[bar]}")
        seen_code.setdefault(code, r["row_no"]) if code else None
        seen_bar.setdefault(bar, r["row_no"]) if bar else None
        existing = by_code.get(code) if code else None
        existing = existing or (by_bar.get(bar) if bar else None)
        if existing is None and not code and not bar and name:
            same = by_name.get(name.lower(), [])
            existing = same[0] if len(same) == 1 and same[0].group.group_name.lower() == grp.lower() else None
        if bar and existing is None and bar in by_bar:
            errs.append(f"Barcode {r['barcode']} belongs to product {by_bar[bar].product_code}")
        if bar and existing is not None and bar in by_bar and by_bar[bar].pk != existing.pk:
            errs.append(f"Barcode {r['barcode']} belongs to another product ({by_bar[bar].product_code})")
        status = "error" if errs else ("update" if existing and update else "skip" if existing else "new")
        if existing and not update and not errs:
            warn.append(f"already in the POS as {existing.product_code}: kept as it is")
        r.update({"show_buy": r.get("purchase_price") or (r.get("purchase_sft_rate") and f"{r['purchase_sft_rate']}/sft") or "",
                  "show_sell": r.get("sales_price") or (r.get("sft_rate") and f"{r['sft_rate']}/sft") or ""})
        r.update({"status": status, "errors": errs, "warn": warn, "pid": existing.pk if existing else None,
                  "existing": existing.product_code if existing else ""})
        prows.append(r)
        for k in (code, bar, name.lower()):
            if k:
                file_keys.setdefault(k, r)

    # opening stock rows
    centers = {c.center_code: c for c in M.Center.objects.all()} if hasattr(M, "Center") else {}
    my = B.entry_center(request) or ""
    srows, opened = [], {}
    for r in data["stock"]:
        errs, warn = [], []
        key = r.get("product", "").lower()
        prod = by_code.get(key) or by_bar.get(key)
        frow = file_keys.get(key)
        if prod is None and frow is None:
            same = by_name.get(key, [])
            prod = same[0] if len(same) == 1 else None
            if len(same) > 1:
                errs.append(f"{len(same)} products are named '{r['product']}': use the Product Code or Barcode")
        if not key:
            errs.append("Product is empty")
        elif prod is None and frow is None and not errs:
            errs.append(f"Product '{r['product']}' is not in the POS nor on the Products sheet")
        elif frow is not None and frow["status"] == "error":
            errs.append(f"its product row {frow['row_no']} on the Products sheet has errors")
        br = r.get("branch", "") or my
        if not br:
            errs.append("Branch Code is empty (you have no branch: give it)")
        elif centers and br not in centers:
            errs.append(f"Branch Code '{br}' does not exist: give a code from Branch Entry (e.g. {', '.join(sorted(centers)[:3])}) or leave it empty")
        elif not B.is_admin(request.user) and br != my:
            errs.append(f"you can only bring stock into your own branch {my}")
        vals = {k: _d(r.get(k)) for k in ("qty", "ctn", "pcs", "cost")}
        label = {"qty": "Quantity", "ctn": "Ctn", "pcs": "Pcs", "cost": "Cost Rate"}
        if vals["qty"] not in (None, "bad"):
            if vals["ctn"] == "bad" or vals["pcs"] == "bad":
                warn.append("Ctn / Pcs ignored (Quantity is given)")
            vals["ctn"] = vals["pcs"] = None
        for k, v in vals.items():
            if v == "bad":
                errs.append(f"{label[k]} is not a number: '{r.get(k)}'")
            elif v is not None and v < 0:
                errs.append(f"{label[k]} can not be less than 0")
        if r.get("serial") and vals["qty"] not in (None, "bad") and vals["qty"] != 1:
            errs.append("Serial No is for one piece: give one row per serial with Quantity 1, or leave Serial No empty")
        if not errs:
            per = 0
            if prod is not None and SH.is_tile(prod):
                per = int(prod.pcs_per_ctn or 0)
            elif frow is not None:
                per = int(_d(frow.get("pcs_per_ctn")) or 0)
            qty = vals["qty"] if vals["qty"] is not None else (vals["ctn"] or 0) * per + (vals["pcs"] or 0)
            if vals["qty"] is None and vals["ctn"] and not per:
                errs.append("Ctn given but the product has no Pcs per Carton")
            if not qty:
                errs.append("Quantity is 0 or empty")
            r["qty_pcs"] = str(qty)
        if not errs:
            opened.setdefault(br, 0)
            opened[br] += 1
        r.update({"status": "error" if errs else "ok", "errors": errs, "warn": warn, "branch_code": br,
                  "qty_pcs": r.get("qty_pcs", ""),
                  "pid": prod.pk if prod is not None else None, "frow": frow["row_no"] if frow is not None else None})
        srows.append(r)
    already = {br: list(M.Invoice.objects.filter(tran_type="OS", center_code=br).values_list("invoice_no", flat=True))
               for br in opened}
    return {"products": prows, "stock": srows, "new_groups": sorted(new_groups), "new_brands": sorted(new_brands),
            "branches": opened, "already": {k: v for k, v in already.items() if v},
            "counts": {s: sum(1 for r in prows if r["status"] == s) for s in ("new", "update", "skip", "error")},
            "stock_errors": sum(1 for r in srows if r["status"] == "error")}


# =============================================================== the page
@login_required
def page(request):
    _need(request, "view")
    ctx = {"tiles": SH.is_tiles(), "product_cols": _product_cols(), "stock_cols": STOCK_COLS,
           "today": datetime.date.today().isoformat(), "my_branch": B.entry_center(request) or "",
           "can_edit": R.allowed(request.user, RIGHT, "edit"),
           "openings": B.scope(M.Invoice.objects.filter(tran_type="OS")).order_by("-invoice_date", "-invoice_no")[:50]}
    if request.method == "POST":
        _need(request, "edit")
        f = request.FILES.get("file")
        if not f or not f.name.lower().endswith((".xlsx", ".xlsm")):
            messages.error(request, "Choose the filled Excel file (.xlsx).")
            return redirect("pos:data_import")
        try:
            data = _read(f)
        except ImportError:
            messages.error(request, "The Excel package is missing on the server: run  pip install openpyxl  and restart.")
            return redirect("pos:data_import")
        except Exception as e:
            messages.error(request, f"The file could not be read as Excel: {e}")
            return redirect("pos:data_import")
        if not data["products"] and not data["stock"]:
            messages.error(request, "No rows found: fill the 'Products' and / or 'Opening Stock' sheets of the template.")
            return redirect("pos:data_import")
        update = bool(request.POST.get("update"))
        try:
            date = datetime.date.fromisoformat(request.POST.get("date") or ctx["today"])
        except ValueError:
            date = datetime.date.today()
        chk = _check(data, update, request)
        request.session[SESSION] = json.dumps({"data": data, "update": update, "date": date.isoformat(),
                                               "file": f.name}, default=str)
        ctx.update({"check": chk, "file": f.name, "update": update, "date": date.isoformat()})
    return render(request, "pos/data_import.html", ctx)


@login_required
@require_POST
def run(request):
    """save what was checked: groups, brands, products, then one Opening Stock record per branch"""
    _need(request, "edit")
    raw = request.session.get(SESSION)
    if not raw:
        messages.error(request, "Upload the file again (the checked rows were not found).")
        return redirect("pos:data_import")
    st = json.loads(raw)
    data, update, date = st["data"], st["update"], datetime.date.fromisoformat(st["date"])
    chk = _check(data, update, request)
    if chk["counts"]["error"] or chk["stock_errors"]:
        messages.error(request, "Some rows have errors: correct the file and upload it again. Nothing was saved.")
        return redirect("pos:data_import")
    if chk["already"] and not request.POST.get("again"):
        messages.error(request, "Opening stock was already brought in for branch "
                       + ", ".join(chk["already"]) + ": tick 'Add to it' to bring more, or delete the old record first.")
        return redirect("pos:data_import")
    user = request.user.username[:20]
    made = {"groups": 0, "brands": 0, "new": 0, "update": 0, "stock": []}
    try:
        with transaction.atomic():
            grp = {g.group_name.strip().lower(): g for g in M.ProductGroup.objects.all()}
            brd = {b.brand_name.strip().lower(): b for b in M.Brand.objects.all()}
            for name in chk["new_groups"]:
                grp[name.lower()] = M.ProductGroup.objects.create(group_code=int(S.next_code(M.ProductGroup, "group_code")),
                                                                  group_name=name[:100])
                made["groups"] += 1
            for name in chk["new_brands"]:
                brd[name.lower()] = M.Brand.objects.create(brand_code=int(S.next_code(M.Brand, "brand_code")), brand_name=name[:100])
                made["brands"] += 1
            row_product = {}
            for r in chk["products"]:
                if r["status"] == "skip":
                    row_product[r["row_no"]] = M.Product.objects.get(pk=r["pid"])
                    continue
                p = M.Product.objects.get(pk=r["pid"]) if r["status"] == "update" else M.Product()
                if not p.pk:
                    p.product_code = r.get("code") or S.next_code(M.Product, "product_code")
                p.product_name = r["name"][:150]
                p.group = grp[r["group"].strip().lower()]
                if r.get("brand"):
                    p.brand = brd[r["brand"].strip().lower()]
                for k, field in (("model", "model_no"), ("unit", "unit")):
                    if r.get(k):
                        setattr(p, field, r[k][:100 if k == "model" else 10])
                for k, field in (("purchase_price", "purchase_price"), ("sales_price", "sales_price"), ("alert", "stock_alert"),
                                 ("size_l", "size_l"), ("size_w", "size_w"), ("purchase_sft_rate", "purchase_sft_rate"),
                                 ("sft_rate", "sft_rate")):
                    v = _d(r.get(k))
                    if v is not None:
                        setattr(p, field, v)
                if _d(r.get("pcs_per_ctn")) is not None:
                    p.pcs_per_ctn = int(_d(r["pcs_per_ctn"]))
                if r.get("size_unit"):
                    p.size_unit = r["size_unit"].upper()
                if r.get("grade"):
                    p.grade = r["grade"][:20]
                if r.get("active"):
                    p.active = _active(r["active"])
                if not p.unit:
                    p.unit = "Pcs"
                p.barcode = (r.get("barcode") or p.barcode or "").strip() or p.product_code
                if SH.is_tile(p):                      # tiles priced per sft: the price per piece follows
                    if p.sft_rate:
                        p.sales_price = SH.piece_price(p, p.sft_rate)
                    if p.purchase_sft_rate:
                        p.purchase_price = SH.piece_price(p, p.purchase_sft_rate)
                p.save()
                made["new" if r["status"] == "new" else "update"] += 1
                row_product[r["row_no"]] = p

            # opening stock: one record per branch
            by_branch = {}
            for r in chk["stock"]:
                p = row_product.get(r["frow"]) if r["frow"] else M.Product.objects.get(pk=r["pid"])
                by_branch.setdefault(r["branch_code"], []).append((p, Decimal(r["qty_pcs"]), _d(r.get("cost")), r.get("serial", "")))
            for br, rows in by_branch.items():
                inv = M.Invoice.objects.create(
                    invoice_no=_os_number(), tran_type="OS", invoice_date=date, center_code=br, entered_by=user,
                    remarks=f"Opening stock from {st.get('file', 'Excel')}"[:300], payment_type="C")
                tq = tv = Decimal(0)
                for p, q, cost, serial in rows:
                    rate = cost if cost is not None else Decimal(p.purchase_price or 0)
                    total = (q * rate).quantize(Decimal("0.01"))
                    extra = {}
                    if SH.is_tile(p):
                        c, l = SH.ctn_pcs(q, p.pcs_per_ctn)
                        spp = SH.sft_per_pc(p)
                        extra = {"ctn": c, "pcs": l, "pcs_per_ctn": p.pcs_per_ctn, "sft_per_pc": spp,
                                 "sft": (q * spp).quantize(Decimal("0.01")),
                                 "sft_rate": (rate / spp).quantize(Decimal("0.01")) if spp else 0}
                    M.InvoiceLine.objects.create(invoice=inv, product=p, unit=p.unit, quantity=q, rate=rate, total_price=total,
                                                 net_price=total, cost_rate=rate, serial_no=serial[:50], **extra)
                    tq += q
                    tv += total
                M.Invoice.objects.filter(pk=inv.pk).update(total_quantity=tq, total_price=tv, net_amount=tv)
                inv.refresh_from_db()
                if tv:
                    A.post_invoice(request, inv)
                made["stock"].append((br, inv.invoice_no, len(rows), tv))
    except Exception as e:
        messages.error(request, f"Import stopped, nothing was saved: {e}")
        return redirect("pos:data_import")
    request.session.pop(SESSION, None)
    parts = [f"{made['new']} products added", f"{made['update']} updated"]
    if made["groups"] or made["brands"]:
        parts.append(f"{made['groups']} groups and {made['brands']} brands made")
    for br, no, n, tv in made["stock"]:
        parts.append(f"opening stock {no} for branch {br}: {n} lines, value {tv:,.2f} (stock added, voucher posted)")
    messages.success(request, "Import done: " + "; ".join(parts) + ".")
    return redirect("pos:data_import")


def _os_number():
    best = 0
    for v in M.Invoice.objects.filter(tran_type="OS").values_list("invoice_no", flat=True):
        tail = (v or "")[2:]
        if tail.isdigit():
            best = max(best, int(tail))
    return f"OS{best + 1:06d}"


@login_required
@require_POST
def delete_opening(request, pk):
    """take an Opening Stock record back: its stock goes, its voucher is cancelled"""
    _need(request, "edit")
    inv = M.Invoice.objects.filter(pk=pk, tran_type="OS").first()
    if inv is None or not B.can_see(inv.center_code, request):
        messages.error(request, "Opening stock record not found.")
        return redirect("pos:data_import")
    try:
        with transaction.atomic():
            A.cancel(request, inv, f"POS {inv.invoice_no} deleted")
            no = inv.invoice_no
            inv.delete()
    except Exception as e:
        messages.error(request, f"Could not delete {inv.invoice_no}: {e}")
        return redirect("pos:data_import")
    messages.success(request, f"{no} deleted: its stock and Accounts voucher are taken back.")
    return redirect("pos:data_import")
