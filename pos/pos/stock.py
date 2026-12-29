"""Stock, worked out from the invoices as Oracle FUN_PRODUCT_STOCK / FUN_BOOK_STOCK did:
products: opening stock (OS) + purchase (PH) + sales return (RT) - sales (SL) - damage (DM) - purchase return (PR)
          (applications AP do not count)
books:    purchase (PH) - issue (IS) - damage (DM)
"""
from decimal import Decimal

from django.db.models import Case, DecimalField, F, IntegerField, Sum, When

SIGN = {"OS": 1, "PH": 1, "RT": 1, "SL": -1, "DM": -1, "PR": -1, "TI": 1, "TO": -1}
BOOK_SIGN = {"PH": 1, "IS": -1, "DM": -1}


def _center(center):
    """stock is kept per center (branch): None = the center the user works in / looks at"""
    if center is None:
        from core.branch import view_center
        center = view_center()
    return center


def product_stock(product_id, exclude_invoice=None, upto=None, center=None):
    """stock of a product in a center ('' = all centers together)"""
    from .models import InvoiceLine
    qs = InvoiceLine.objects.filter(product_id=product_id, invoice__tran_type__in=list(SIGN))
    center = _center(center)
    if center:
        qs = qs.filter(invoice__center_code=center)
    if exclude_invoice:
        qs = qs.exclude(invoice_id=exclude_invoice)
    if upto:
        qs = qs.filter(invoice__invoice_date__lte=upto)
    expr = Case(*[When(invoice__tran_type=t, then=F("quantity") * s) for t, s in SIGN.items()],
                default=0, output_field=DecimalField(max_digits=16, decimal_places=2))
    return qs.aggregate(s=Sum(expr))["s"] or Decimal(0)


def stock_map(product_ids=None, center=None):
    """{product id: stock} for many products at once (in a center, '' = all)"""
    from .models import InvoiceLine
    qs = InvoiceLine.objects.filter(invoice__tran_type__in=list(SIGN))
    center = _center(center)
    if center:
        qs = qs.filter(invoice__center_code=center)
    if product_ids is not None:
        qs = qs.filter(product_id__in=list(product_ids))
    expr = Case(*[When(invoice__tran_type=t, then=F("quantity") * s) for t, s in SIGN.items()],
                default=0, output_field=DecimalField(max_digits=16, decimal_places=2))
    return dict(qs.values_list("product_id").annotate(s=Sum(expr)).values_list("product_id", "s"))


def book_stock(book_id, exclude_tran=None):
    from .models import BookTranLine
    qs = BookTranLine.objects.filter(book_id=book_id)
    if exclude_tran:
        qs = qs.exclude(tran_id=exclude_tran)
    expr = Case(*[When(tran__tran_type=t, then=F("quantity") * s) for t, s in BOOK_SIGN.items()],
                default=0, output_field=IntegerField())
    return qs.aggregate(s=Sum(expr))["s"] or 0


def memo_issued(center_code, memo_no):
    """is the memo no. a leaf of a memo book issued to this center? (FRM_INSTRCV_INFO check)"""
    from .models import BookTranLine
    try:
        n = int(str(memo_no).strip())
    except ValueError:
        return False
    return BookTranLine.objects.filter(tran__tran_type="IS", tran__center_code=center_code, book__book_type="M",
                                       from_leaf__lte=n, to_leaf__gte=n).exists()


def emi_received(invoice_id, exclude=None):
    from .models import EmiReceive
    qs = EmiReceive.objects.filter(invoice_id=invoice_id)
    if exclude:
        qs = qs.exclude(pk=exclude)
    return qs.aggregate(s=Sum("amount"))["s"] or Decimal(0)


def purchase_returned(invoice_no, exclude=None):
    """value of the purchase returns (PR) made against a purchase (Reference No = its number)"""
    from .models import Invoice
    qs = Invoice.objects.filter(tran_type="PR", reference_no=invoice_no)
    if exclude:
        qs = qs.exclude(pk=exclude)
    return qs.aggregate(s=Sum("net_amount"))["s"] or Decimal(0)


def bills_paid(invoice_id, exclude=None):
    from .models import CashTran
    qs = CashTran.objects.filter(purchase_id=invoice_id, tran_type="BIL")
    if exclude:
        qs = qs.exclude(pk=exclude)
    return qs.aggregate(s=Sum("amount"))["s"] or Decimal(0)


def deposit_balance(customer_id, exclude_invoice=None, exclude_cash_tran=None, exclude_pk=None):
    from .models import Deposit
    qs = Deposit.objects.filter(customer_id=customer_id)
    if exclude_invoice:
        qs = qs.exclude(invoice_id=exclude_invoice)
    if exclude_cash_tran:
        qs = qs.exclude(cash_tran_id=exclude_cash_tran)
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return qs.aggregate(s=Sum("amount"))["s"] or Decimal(0)


def sales_returned(invoice_no, exclude=None):
    """what the sales returns (RT) made against a sale take off its due: their value less any cash refunded"""
    from django.db.models import F
    from .models import Invoice
    qs = Invoice.objects.filter(tran_type="RT", reference_no=invoice_no)
    if exclude:
        qs = qs.exclude(pk=exclude)
    return qs.aggregate(s=Sum(F("net_amount") - F("total_pay")))["s"] or Decimal(0)
