"""POS -> Accounts. Every POS record that moves money or stock is posted as one accounts voucher (finance
transaction batch) with the finance posting function (fn_finance_post_tran). Editing the record cancels its old
voucher and posts a new one; deleting it cancels the voucher.

Ledgers (Administration > Settings > Accounts Settings > POS ledgers, AppSetting POS_GL_*):
  cash      the cash ledger of Accounts Settings (finance_application_settings.cash_gl_code)
  sales     product sales (income)            inventory  stock in hand (asset)
  cogs      cost of goods sold (expense)      deposit    customer deposits (liability)
  damage    damaged products (expense)        penalty    late installment charges (income)
Customers and suppliers are posted to their party accounts (Accounts > Party Accounts), opened by themselves.

Vouchers (D = debit, C = credit):
  Opening stock OS D inventory          C opening stock balance (capital)        (Data Import)
  Purchase PH      D inventory          C supplier account     (+ paid now: D supplier, C cash)
  Sale SL          D customer account   C sales                (+ cost: D cogs, C inventory)
                   paid now in cash:    D cash, C customer      paid from deposit: D deposit, C customer
  Sales return RT  D sales              C customer account     (+ cost back: D inventory, C cogs; refund: D customer, C cash)
  Damage DM        D damage             C inventory (at cost)
  Purchase return  D supplier account   C inventory            (+ refund received: D cash / payment type, C supplier)
  EMI receive      D cash               C customer account (+ penalty: C penalty)
  Deposit          D cash               C deposit
  Transaction GEN  receive: D cash, C ledger      payment: D ledger, C cash
              BIL  D supplier account   C cash
              DEP  D deposit            C cash
  Salary advance   D salary advance     C cash / payment type
  Salary           D salary expense     C salary advance (taken back), C cash / payment type (net paid)
Applications (AP) and EMI plans post nothing.
"""
import datetime
from decimal import Decimal

from django.db import transaction

GL_FIELDS = [
    # (key, label, default code, (parent, name, kind) made by setup_pos_accounts when missing)
    ("POS_GL_SALES", "Product sales (income)", "31000003", ("31000000", "Product Sales", "income")),
    ("POS_GL_INVENTORY", "Stock in hand (asset)", "13100001", ("13100000", "Inventory/Stock In Hand", "asset")),
    ("POS_GL_COGS", "Cost of goods sold (expense)", "41000004", ("41000000", "Cost of Goods Sold", "expense")),
    ("POS_GL_DEPOSIT", "Customer deposits (liability)", "22000010", ("22000000", "Customer Deposits", "liability")),
    ("POS_GL_DAMAGE", "Damaged products (expense)", "41000003", ("41000000", "Rejected/Damage", "expense")),
    ("POS_GL_PENALTY", "Installment penalty (income)", "39000001", ("39000000", "Others Income", "income")),
    ("POS_GL_SALARY", "Salary expense", "42000009", ("42000000", "Salary Exp.", "expense")),
    ("POS_GL_SALARY_ADVANCE", "Salary advance (asset)", "11500002", ("11500000", "Salary Advance", "asset")),
    # opening stock brought in (Data Import): set it to your capital / owner's equity ledger if you keep one
    ("POS_GL_OPENING", "Opening stock balance (capital)", "22000011", ("22000000", "Opening Stock Balance", "liability")),
]
# payment types made by setup_pos_accounts: (code, name, kind, ledger, (parent, ledger name) when missing,
# needs ref, ref label, colour, sort)
PAYMENT_DEFAULTS = [
    ("C", "Cash", "C", "", None, False, "", "#1E7B4F", 1),
    ("B", "bKash", "M", "11200010", ("11200000", "bKash Account"), True, "bKash Trx ID", "#C2185B", 2),
    ("N", "Nagad", "M", "11200011", ("11200000", "Nagad Account"), True, "Nagad Trx ID", "#D9480F", 3),
    ("R", "Card", "R", "11200012", ("11200000", "Card Collection"), True, "Card / slip no", "#2457C5", 4),
    ("K", "Bank", "B", "11200001", ("11200000", "Bank Account"), True, "Cheque / ref no", "#6741A3", 5),
    ("D", "Deposit", "D", "", None, False, "", "#0F7C86", 6),
]
SCREEN = "POS"          # finance tran_source_table: the accounts pages do not cancel these vouchers


def ledgers():
    from core import site_settings
    from finance.models import Application_Settings
    vals = site_settings.get_many([(k, l, d, "text") for k, l, d, _ in GL_FIELDS])
    out = {k[7:].lower(): v.strip() for k, v in vals.items()}
    out["cash"] = Application_Settings.objects.values_list("cash_gl_code", flat=True).first() or ""
    # stock moved between branches goes through the inter branch ledger of Accounts Settings
    out["interbranch"] = Application_Settings.objects.values_list("inter_branch_ledger", flat=True).first() or ""
    return out


def _money_ledger(code, g):
    """cash / bank / mobile ledger of a payment type for money paid out or refunded (a deposit is not money: cash)"""
    try:
        _, gl, kind = payment(code)
        return g["cash"] if kind == "D" else gl
    except ValueError:
        return g["cash"]


def payment(code):
    """(PaymentType or None, ledger code, kind) of a payment type code; unknown codes are Cash"""
    from .models import PaymentType
    g = ledgers()
    pt = PaymentType.objects.filter(code=code or "C").first()
    kind = pt.kind if pt else "C"
    if kind == "C":
        gl = (pt.gl_code if pt and pt.gl_code else "") or g["cash"]
    elif kind == "D":
        gl = g["deposit"]
    else:
        gl = pt.gl_code if pt else ""
    if not gl:
        raise ValueError(f"Payment type {pt.name if pt else code} has no ledger: Administration > Setup > POS > Payment Types.")
    return pt, gl, kind


def payment_name(code):
    from .models import PaymentType
    return PaymentType.objects.filter(code=code or "C").values_list("name", flat=True).first() or "Cash"


def _d(v):
    return Decimal(str(v or 0)).quantize(Decimal("0.01"))


def _user(request):
    from appauth.manage_session import fill_session
    fill_session(request)
    return request.session["app_user_id"], request.session["branch_code"]


# ------------------------------------------------------------------ party accounts

PARTY = {
    # kind: (client id prefix, transaction screen that opens the account, account type)
    "customer": ("", "CLIENT_ENTRY", None),
    "supplier": ("S", "SUPPLIER_ENTRY", None),
}


def party_account(request, kind, client_id, name="", address="", phone=""):
    """account number of a customer (client id) / supplier (S<no>); opened when it has none"""
    from finance.models import Accounts_Balance
    from finance.utils import fn_open_account_transaction_screen
    cid = (PARTY[kind][0] + str(client_id))[:15]
    acc = Accounts_Balance.objects.filter(client_id=cid, is_account_active=True).values_list("account_number", flat=True).first()
    if acc:
        return acc
    if kind == "supplier" and not name:
        try:
            from hr.models import Supplier
            s = Supplier.objects.filter(st_supplier_id=client_id).first()
            if s:
                name, address, phone = s.supp_name, s.supp_address, (s.key_per_mob or s.supp_phone)
        except Exception:
            pass
    user, branch = _user(request)
    ok, err = fn_open_account_transaction_screen(PARTY[kind][1], branch, "0", user, cid, (name or cid)[:200],
                                                 (address or "")[:200], (phone or "")[:15], datetime.date.today())
    if not ok:
        raise ValueError(f"Could not open the {kind} account of {cid}: {err}")
    acc = Accounts_Balance.objects.filter(client_id=cid, is_account_active=True).values_list("account_number", flat=True).first()
    if not acc:
        raise ValueError(f"No {kind} account for {cid}: check Administration > Setup > Accounts > Client Types "
                         f"({PARTY[kind][1]}) and Client Account Mapping.")
    return acc


# ------------------------------------------------------------------ vouchers

def _contra_ledgers(legs):
    """the other side's ledger of each voucher line (cash & bank and ledger reports name it, e.g. "Suppliers"):
    the POS adds lines in pairs (debit + credit), so a line's partner is the other line of its pair, else the
    first line on the other side"""
    from finance.models import Accounts_Balance
    acs = {r for k, r, *_ in legs if k == "ac"}
    ledger = dict(Accounts_Balance.objects.filter(account_number__in=acs).values_list("account_number", "account_ledger_code"))

    def gl(leg):
        k, r = leg[0], leg[1]
        return r if k == "gl" else (ledger.get(r) or "0")
    out = []
    for i, leg in enumerate(legs):
        j = i ^ 1
        if j < len(legs) and legs[j][2] != leg[2]:
            out.append(gl(legs[j]))
        else:
            other = next((x for x in legs if x[2] != leg[2]), None)
            out.append(gl(other) if other else "0")
    return out


def post(request, tran_date, narration, legs, tran_type="POS", document="", branch=None):
    """legs: [("gl", ledger code, "D"/"C", amount, text) or ("ac", account number, "D"/"C", amount, text)].
    Returns the batch number. Raises ValueError (the save is rolled back) when the accounts refuse it."""
    from finance.models import Transaction_Table
    from finance.utils import fn_transfer_tran_posting
    legs = [(k, r, dc, _d(a), t) for k, r, dc, a, t in legs if _d(a) != 0]
    if not legs:
        return None
    for k, r, dc, a, t in legs:
        if not r:
            raise ValueError("A POS ledger is not set: Administration > Settings > Accounts Settings > POS ledgers.")
        if a < 0:
            raise ValueError("Negative amounts cannot be posted.")
    dr = sum(a for _, _, dc, a, _ in legs if dc == "D")
    cr = sum(a for _, _, dc, a, _ in legs if dc == "C")
    if dr != cr:
        raise ValueError(f"Voucher not balanced (debit {dr}, credit {cr}).")
    user, session_branch = _user(request)
    branch = branch or session_branch
    contra = _contra_ledgers(legs)
    details = [{"account_number": r if k == "ac" else "0", "account_phone": None, "tran_gl_code": r if k == "gl" else "0",
                "contra_gl_code": contra[i], "tran_debit_credit": dc, "tran_amount": a,
                "tran_document_number": document or None, "transaction_narration": (t or narration)[:200]}
               for i, (k, r, dc, a, t) in enumerate(legs)]
    master = {"branch_code": branch, "center_code": "0", "app_user_id": user, "tran_type": tran_type[:13],
              "tran_date": tran_date, "master_narration": narration[:200], "transaction_screen": SCREEN}
    with transaction.atomic():
        # the user's own unposted lines of an accounts page are kept aside while the POS voucher posts
        kept = list(Transaction_Table.objects.filter(app_user_id=user))
        Transaction_Table.objects.filter(app_user_id=user).delete()
        ok, err, batch = fn_transfer_tran_posting(master, details)
        if not ok:
            raise ValueError(f"Accounts: {err}")
        for row in kept:
            row.pk = None
        Transaction_Table.objects.bulk_create(kept)
    return int(batch)


def cancel(request, obj, reason=""):
    """cancel the voucher of a POS record (obj.voucher_batch / obj.voucher_date)"""
    from finance.utils import fn_cancel_tran_batch
    if not getattr(obj, "voucher_batch", None):
        return
    user, _ = _user(request)
    branch = voucher_branch(obj)
    ok, err = fn_cancel_tran_batch(branch, user, obj.voucher_date, obj.voucher_batch,
                                   (reason or f"POS {obj} changed / deleted")[:200])
    if not ok:
        raise ValueError(f"Accounts: the old voucher {obj.voucher_batch} of {obj.voucher_date:%d-%m-%Y} "
                         f"cannot be cancelled ({err}).")
    obj.voucher_batch = None
    obj.voucher_date = None


def voucher_branch(obj):
    """accounts branch of the record's voucher: found from the voucher itself (the record's center may have
    changed since it was posted, and old vouchers are under head office), else the center's branch"""
    from core import branch as B
    from finance.models import Transaction_Master
    found = list(Transaction_Master.objects.filter(transaction_date=obj.voucher_date, batch_number=obj.voucher_batch,
                                                   cancel_by__isnull=True).values_list("branch_code", flat=True)[:5])
    mine = B.branch_code(getattr(obj, "center_code", ""))
    if mine in found or not found:
        return mine
    return found[0]


def repost(request, obj, tran_date, narration, legs, tran_type="POS", document=""):
    """cancel the record's old voucher (if any), post the new one under the record's center (its branch)
    and keep its number on the record"""
    from core import branch as B
    cancel(request, obj)
    batch = post(request, tran_date, narration, legs, tran_type, document,
                 branch=B.branch_code(getattr(obj, "center_code", "")))
    type(obj).objects.filter(pk=obj.pk).update(voucher_batch=batch, voucher_date=tran_date if batch else None)
    obj.voucher_batch, obj.voucher_date = batch, (tran_date if batch else None)
    return batch


# ------------------------------------------------------------------ the POS records

def invoice_legs(request, inv):
    """the voucher legs of a purchase / sale / return / damage"""
    g = ledgers()
    lines = list(inv.lines.all())
    net = _d(inv.net_amount)
    cost = sum(_d(ln.cost_rate) * _d(ln.quantity) for ln in lines)
    pay = _d(inv.total_pay)
    no = inv.invoice_no
    legs = []
    if inv.tran_type == "OS":                 # opening stock (Data Import): stock in hand against the opening balance
        legs += [("gl", g["inventory"], "D", net, f"Opening stock {no}"),
                 ("gl", g["opening"] or g["inventory"], "C", net, f"Opening stock {no}")]
    elif inv.tran_type == "PH":
        sup = party_account(request, "supplier", inv.supplier_id)
        legs += [("gl", g["inventory"], "D", net, f"Purchase {no}"), ("ac", sup, "C", net, f"Purchase {no}")]
        if pay:
            legs += [("ac", sup, "D", pay, f"Paid for purchase {no}"),
                     ("gl", _money_ledger(inv.payment_type, g), "C", pay, f"Paid for purchase {no}")]
    elif inv.tran_type == "SL":
        c = inv.customer
        cus = party_account(request, "customer", c.client_id, c.client_name, c.client_present_address, c.client_phone)
        legs += [("ac", cus, "D", net, f"Sale {no}"), ("gl", g["sales"], "C", net, f"Sale {no}")]
        if cost and g["cogs"]:
            legs += [("gl", g["cogs"], "D", cost, f"Cost of sale {no}"), ("gl", g["inventory"], "C", cost, f"Cost of sale {no}")]
        if pay:
            pt, src, kind = payment(inv.payment_type)
            how = f" by {pt.name}" if pt else ""
            ref = f" ({inv.payment_ref})" if inv.payment_ref else ""
            legs += [("gl", src, "D", pay, f"Paid for sale {no}{how}{ref}"),
                     ("ac", cus, "C", pay, f"Paid for sale {no}{how}")]
    elif inv.tran_type == "RT":
        c = inv.customer
        cus = party_account(request, "customer", c.client_id, c.client_name, c.client_present_address, c.client_phone)
        legs += [("gl", g["sales"], "D", net, f"Sales return {no}"), ("ac", cus, "C", net, f"Sales return {no}")]
        if cost and g["cogs"]:
            legs += [("gl", g["inventory"], "D", cost, f"Stock back {no}"), ("gl", g["cogs"], "C", cost, f"Stock back {no}")]
        if pay:
            legs += [("ac", cus, "D", pay, f"Refund {no}"), ("gl", _money_ledger(inv.payment_type, g), "C", pay, f"Refund {no}")]
    elif inv.tran_type == "PR":
        sup = party_account(request, "supplier", inv.supplier_id)
        legs += [("ac", sup, "D", net, f"Purchase return {no}"), ("gl", g["inventory"], "C", net, f"Purchase return {no}")]
        if pay:
            pt, src, kind = payment(inv.payment_type)
            legs += [("gl", src, "D", pay, f"Refund for purchase return {no}" + (f" by {pt.name}" if pt else "")
                      + (f" ({inv.payment_ref})" if inv.payment_ref else "")),
                     ("ac", sup, "C", pay, f"Refund for purchase return {no}")]
    elif inv.tran_type == "DM":
        legs += [("gl", g["damage"], "D", cost, f"Damage {no}"), ("gl", g["inventory"], "C", cost, f"Damage {no}")]
    elif inv.tran_type in ("TO", "TI"):
        if cost and not g["interbranch"]:
            raise ValueError("Set the Inter Branch ledger in Accounts Settings (stock transfer between branches).")
        if inv.tran_type == "TO":
            legs += [("gl", g["interbranch"], "D", cost, f"Stock sent {no} to branch {inv.to_center}"),
                     ("gl", g["inventory"], "C", cost, f"Stock sent {no} to branch {inv.to_center}")]
        else:
            legs += [("gl", g["inventory"], "D", cost, f"Stock received {no}"),
                     ("gl", g["interbranch"], "C", cost, f"Stock received {no}")]
    return legs


def post_invoice(request, inv):
    if inv.tran_type == "AP":
        return None
    names = dict([("OS", "Opening stock"), ("PH", "Purchase"), ("SL", "Sale"), ("RT", "Sales return"), ("DM", "Damage"), ("PR", "Purchase return"),
                  ("TO", "Stock transfer out"), ("TI", "Stock transfer in")])
    who = inv.customer.client_name if inv.customer_id else (inv.supplier_id and f"supplier {inv.supplier_id}") or ""
    return repost(request, inv, inv.invoice_date, f"{names[inv.tran_type]} {inv.invoice_no} {who}".strip(),
                  invoice_legs(request, inv), tran_type=f"POS{inv.tran_type}",
                  document=(inv.payment_ref or inv.invoice_no)[:30])


def post_emi_receive(request, r):
    g = ledgers()
    c = r.customer
    cus = party_account(request, "customer", c.client_id, c.client_name, c.client_present_address, c.client_phone)
    amt, pen = _d(r.amount), _d(r.penalty)
    pt, src, kind = payment(r.payment_type)
    how = f" by {pt.name}" if pt else ""
    legs = [("gl", src, "D", amt + pen, f"Installment {r.invoice.invoice_no} memo {r.memo_no}{how}"
             + (f" ({r.payment_ref})" if r.payment_ref else "")),
            ("ac", cus, "C", amt, f"Installment {r.invoice.invoice_no}"),
            ("gl", g["penalty"], "C", pen, f"Penalty {r.invoice.invoice_no}")]
    return repost(request, r, r.entry_date, f"Installment {r.invoice.invoice_no} {c.client_name}", legs,
                  tran_type="POSEMI", document=(r.payment_ref or r.memo_no)[:30])


def post_deposit(request, d):
    g = ledgers()
    amt = _d(d.amount)
    if amt > 0:
        pt, src, kind = payment(d.payment_type)
        if kind == "D":
            raise ValueError("A deposit can not be paid from the deposit: choose Cash, bKash, Nagad, Card or Bank.")
        how = f" by {pt.name}" if pt else ""
        legs = [("gl", src, "D", amt, f"Deposit memo {d.memo_no}{how}" + (f" ({d.payment_ref})" if d.payment_ref else "")),
                ("gl", g["deposit"], "C", amt, f"Deposit {d.customer_id}")]
    else:
        legs = [("gl", g["deposit"], "D", -amt, f"Deposit paid back {d.customer_id}"), ("gl", g["cash"], "C", -amt, "Deposit paid back")]
    return repost(request, d, d.deposit_date, f"Deposit {d.customer.client_name} ({d.customer_id})", legs,
                  tran_type="POSDEP", document=d.memo_no)


def post_cash_tran(request, t):
    g = ledgers()
    legs = []
    if t.tran_type == "GEN":
        for ln in t.lines.all():
            a = _d(ln.amount)
            if ln.receive_payment == "R":
                legs += [("gl", g["cash"], "D", a, ln.narration or t.narration), ("gl", ln.gl_code, "C", a, ln.narration or t.narration)]
            else:
                legs += [("gl", ln.gl_code, "D", a, ln.narration or t.narration), ("gl", g["cash"], "C", a, ln.narration or t.narration)]
    elif t.tran_type == "BIL":
        sup = party_account(request, "supplier", t.purchase.supplier_id)
        legs += [("ac", sup, "D", t.amount, f"Bill {t.purchase.invoice_no} paid"), ("gl", g["cash"], "C", t.amount, f"Bill {t.purchase.invoice_no} paid")]
    elif t.tran_type == "DEP":
        legs += [("gl", g["deposit"], "D", t.amount, f"Deposit closure {t.customer_id}"), ("gl", g["cash"], "C", t.amount, "Deposit closure")]
    return repost(request, t, t.tran_date, t.narration or dict(t._meta.get_field("tran_type").choices)[t.tran_type],
                  legs, tran_type=f"POS{t.tran_type}", document=str(t.tran_no))


def post_salary_advance(request, a):
    g = ledgers()
    pt, src, kind = payment(a.payment_type)
    if kind == "D":
        raise ValueError("Salary advance can not be paid from a customer deposit.")
    name = _emp_name(a.emp_id)
    legs = [("gl", g["salary_advance"], "D", a.amount, f"Salary advance {name}"),
            ("gl", src, "C", a.amount, f"Salary advance {name}" + (f" by {pt.name}" if pt else "")
             + (f" ({a.payment_ref})" if a.payment_ref else ""))]
    return repost(request, a, a.adv_date, a.narration or f"Salary advance {name}", legs, tran_type="POSADV",
                  document=(a.payment_ref or str(a.adv_no))[:30])


def post_salary(request, s):
    """D salary expense (salary + allowance - deduction), C salary advance (advance taken back), C cash (net paid)"""
    g = ledgers()
    pt, src, kind = payment(s.payment_type)
    if kind == "D":
        raise ValueError("Salary can not be paid from a customer deposit.")
    exp = adv = net = Decimal(0)
    for ln in s.lines.all():
        exp += _d(ln.basic) + _d(ln.allowance) - _d(ln.deduction)
        adv += _d(ln.advance_adjust)
        net += _d(ln.net_pay)
    month = f"{s.salary_month:%B %Y}"
    legs = [("gl", g["salary"], "D", exp, f"Salary {month}"),
            ("gl", g["salary_advance"], "C", adv, f"Advance taken back from salary {month}"),
            ("gl", src, "C", net, f"Salary paid {month}" + (f" by {pt.name}" if pt else "")
             + (f" ({s.payment_ref})" if s.payment_ref else ""))]
    return repost(request, s, s.pay_date, s.narration or f"Salary {month}", legs, tran_type="POSSAL",
                  document=(s.payment_ref or f"SAL{s.sheet_no}")[:30])


def _emp_name(emp_id):
    try:
        from hr.models import Employee, label
        e = Employee.objects.filter(emp_id=emp_id).first()
        return label(e) if e else str(emp_id)
    except Exception:
        return str(emp_id)


# ------------------------------------------------------------------ ledgers for the POS (setup_pos_accounts)

def ensure_ledgers(app_user="SYSTEM"):
    """make the POS ledgers that are missing (only under an existing parent ledger); returns texts"""
    from finance.models import General_Ledger
    out = []
    current = ledgers()
    for key, label, code, (parent, name, kind) in GL_FIELDS:
        use = current.get(key[7:].lower()) or code
        if General_Ledger.objects.filter(gl_code=use).exists():
            out.append(f"{label}: {use} ok")
            continue
        p = General_Ledger.objects.filter(gl_code=parent).first()
        if p is None:
            out.append(f"{label}: ledger {use} missing and parent {parent} not found - set it in Accounts Settings")
            continue
        General_Ledger.objects.create(
            gl_code=use, gl_name=name, reporting_gl_code=use, parent_code=p, is_leaf_node=True,
            income_gl=kind == "income", expense_gl=kind == "expense", assets_gl=kind == "asset",
            liabilities_gl=kind == "liability", debit_allowed=True, credit_allowed=True, gl_comments="POS",
            app_user_id=app_user)
        out.append(f"{label}: ledger {use} {name} made")
    out += ensure_payment_types(app_user)
    return out


def _leaf(code, name, parent_code, kind, app_user):
    from finance.models import General_Ledger
    if General_Ledger.objects.filter(gl_code=code).exists():
        return True
    p = General_Ledger.objects.filter(gl_code=parent_code).first()
    if p is None:
        return False
    General_Ledger.objects.create(
        gl_code=code, gl_name=name, reporting_gl_code=code, parent_code=p, is_leaf_node=True,
        income_gl=False, expense_gl=False, assets_gl=kind == "asset", liabilities_gl=kind == "liability",
        debit_allowed=True, credit_allowed=True, gl_comments="POS", app_user_id=app_user)
    return True


def ensure_payment_types(app_user="SYSTEM"):
    """the default payment types and their ledgers (asset ledgers under Bank Accounts, also in Cash & Bank
    Ledgers so the Cash & Bank report shows them); a payment type that exists keeps its settings"""
    from finance.models import Cash_And_Bank_Ledger, General_Ledger

    from .models import PaymentType
    out = []
    for code, name, kind, gl, make, ref, ref_label, color, sort in PAYMENT_DEFAULTS:
        pt = PaymentType.objects.filter(code=code).first()
        if pt is None:
            if gl and make and not _leaf(gl, make[1], make[0], "asset", app_user):
                out.append(f"Payment type {name}: parent ledger {make[0]} not found - set its ledger by hand")
                gl = ""
            PaymentType.objects.create(code=code, name=name, kind=kind, gl_code=gl, needs_ref=ref,
                                       ref_label=ref_label, color=color, sort=sort)
            out.append(f"Payment type {name} made" + (f" (ledger {gl})" if gl else ""))
        else:
            gl = pt.gl_code
        if gl and kind in ("M", "R", "B"):
            led = General_Ledger.objects.filter(gl_code=gl).first()
            from appauth.manage_session import head_office
            br = head_office()
            if led and br and not Cash_And_Bank_Ledger.objects.filter(gl_code=led, branch_code=br).exists():
                Cash_And_Bank_Ledger.objects.create(gl_code=led, branch_code=br, app_user_id=app_user)
    return out
