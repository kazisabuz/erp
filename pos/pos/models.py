"""POS tables, made from the Oracle forms on MENU.mmb (there was no dump: columns come from the form blocks).

Oracle table           -> model                    form(s)
CNTREINFO              -> Center                   FRM_CENTER_INFO
PRDGROUP               -> ProductGroup             FRM_PROD_INFO (master block)
IN_PRODUCT_INFO        -> Product                  FRM_PROD_INFO
CLIENTS                -> sales.Clients (+ fields)  FRM_CLIENT_INFO / FRM_CLIENT_INFO_EDIT  (the accounts' customers)
CONNPINFO              -> CustomerNominee          FRM_CLIENT_INFO (detail block)
IN_SALES_MASTER        -> Invoice                  FRM_APP_INFO (AP), FRM_SALSE_INFO / _EMI (SL), FRM_PURCHASE_INFO (PH),
                                                   FRM_RETURN_INFO (RT), FRM_DAMAGE_INFO (DM)
IN_SALES_DETAIL        -> InvoiceLine
INSTREPAY              -> EmiPlan                  FRM_EMI_INFO, FRM_SALSE_INFO_EMI
INSTRCV                -> EmiReceive               FRM_INSTRCV_INFO
DEPINFO                -> Deposit                  FRM_DEP_INFO (+ rows made by EMI sales / deposit closure)
BOOK_INFO              -> Book                     FRM_BOOK_INFO
BOKTRANMST/BOKTRANDTL  -> BookTran / BookTranLine  FRM_BOOK_PUR (PH), FRM_BOOK_ISS (IS), FRM_BOOK_DAM (DM)
TRANMAS/TRANDTL        -> CashTran / CashTranLine  FRM_TRAN_INFO (GEN, BIL, DEP)
GLHEAD                 -> finance General_Ledger   FRM_GL_HEAD (Transaction Head Entry = Chart of Accounts)
EMP, DESIGNATION, ST_SUPPLIER -> hr.Employee, hr.Designation, hr.Supplier;  SY_USRMAS -> POS users

Employees (entered by, sales person) and suppliers are kept as their ids (hr.Employee.emp_id, hr.Supplier.st_supplier_id).
voucher_batch / voucher_date: the accounts voucher the record was posted with (pos/accounting.py).
"""
from django.db import models

TRAN_TYPES = [("AP", "Application"), ("SL", "Sales"), ("PH", "Purchase"), ("RT", "Sales Return"), ("DM", "Damage"),
              ("PR", "Purchase Return"), ("TO", "Stock Transfer Out"), ("TI", "Stock Transfer In"),
              ("OS", "Opening Stock")]
SALES_TYPES = [("EMI", "EMI"), ("NOR", "Normal (cash)")]
PAYMENT_TYPES = [("C", "Cash"), ("D", "Deposit")]          # the first two payment types (PaymentType table)
PAYMENT_KINDS = [("C", "Cash"), ("M", "Mobile money"), ("R", "Card"), ("B", "Bank"), ("D", "Customer deposit")]
PAYMENT_STATUS = [("I", "Installments running"), ("P", "Paid")]
FREQUENCY = [("D", "Daily"), ("W", "Weekly"), ("M", "Monthly")]
UNITS = ["Pcs", "Kg", "Dozon", "Bori", "Ana"]
STATUS = [("A", "Active"), ("I", "Inactive")]
BOOK_TYPES = [("M", "Memo"), ("R", "Register")]
BOOK_TRAN_TYPES = [("PH", "Book Purchase"), ("IS", "Book Issue"), ("DM", "Book Damage")]
CASH_TRAN_TYPES = [("GEN", "General"), ("BIL", "Purchase Bill"), ("DEP", "Deposit Closure")]
WEEK_DAYS = ["Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]


class Center(models.Model):
    """CNTREINFO: a center (area office) of the customers; memo books are issued to centers"""
    center_code = models.CharField(max_length=10, unique=True)
    center_name = models.CharField(max_length=100)
    address = models.CharField(max_length=200, blank=True, default="")
    location = models.CharField(max_length=100, blank=True, default="")
    opened_on = models.DateField(null=True, blank=True)
    category = models.CharField(max_length=50, blank=True, default="")
    emp_id = models.CharField(max_length=20, blank=True, default="")          # in charge (hr.Employee)
    phone1 = models.CharField(max_length=30, blank=True, default="")
    phone2 = models.CharField(max_length=30, blank=True, default="")
    fax = models.CharField(max_length=30, blank=True, default="")
    email = models.CharField(max_length=100, blank=True, default="")
    weekly_holiday = models.CharField(max_length=10, blank=True, default="Friday")
    status = models.CharField(max_length=1, choices=STATUS, default="A")
    closure_date = models.DateField(null=True, blank=True)
    branch_code = models.IntegerField(unique=True, null=True, blank=True)    # its accounts branch (core/branch.py)

    class Meta:
        db_table = "pos_center"
        ordering = ["center_code"]

    def __str__(self):
        return f"{self.center_name} ({self.center_code})"


class PaymentType(models.Model):
    """how a customer pays (Cash, bKash, Nagad, Card, Bank, Deposit): each posts to its own ledger in Accounts.
    kind C = the cash ledger of Accounts Settings (gl_code may stay empty), D = the customer's deposit (the
    Customer Deposits POS ledger), M / R / B = gl_code (an asset ledger under Cash & Bank)."""
    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=50)
    kind = models.CharField(max_length=1, choices=PAYMENT_KINDS, default="C")
    gl_code = models.CharField(max_length=13, blank=True, default="")
    needs_ref = models.BooleanField(default=False)          # asks for the Trx ID / slip / cheque no.
    ref_label = models.CharField(max_length=40, blank=True, default="")
    color = models.CharField(max_length=10, blank=True, default="#1E7B4F")
    sort = models.IntegerField(default=10)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "pos_payment_type"
        ordering = ["sort", "name"]

    def __str__(self):
        return self.name


class ProductGroup(models.Model):
    """PRDGROUP"""
    group_code = models.IntegerField(unique=True)
    group_name = models.CharField(max_length=100)
    status = models.CharField(max_length=1, choices=STATUS, default="A")

    class Meta:
        db_table = "pos_product_group"
        ordering = ["group_name"]

    def __str__(self):
        return self.group_name


class Brand(models.Model):
    """a product brand (RAK, Walton, Akij ...): Inventory > Setup > Brand"""
    brand_code = models.IntegerField(unique=True)
    brand_name = models.CharField(max_length=100, unique=True)
    company = models.CharField(max_length=150, blank=True, default="")        # maker / importer
    country = models.CharField(max_length=60, blank=True, default="")         # country of origin
    phone = models.CharField(max_length=30, blank=True, default="")
    remarks = models.CharField(max_length=200, blank=True, default="")
    status = models.CharField(max_length=1, choices=STATUS, default="A")

    class Meta:
        db_table = "pos_brand"
        ordering = ["brand_name"]

    def __str__(self):
        return self.brand_name


class Product(models.Model):
    """IN_PRODUCT_INFO. Stock is not kept here: it is worked out from the invoices (Oracle FUN_PRODUCT_STOCK:
    purchase + return - sales - damage), see pos/stock.py"""
    product_code = models.CharField(max_length=20, unique=True)
    group = models.ForeignKey(ProductGroup, on_delete=models.PROTECT, related_name="products")
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, null=True, blank=True, related_name="products")
    product_name = models.CharField(max_length=150)
    barcode = models.CharField(max_length=50, null=True, blank=True, unique=True)    # scanned on POS Sale
    model_no = models.CharField(max_length=100, blank=True, default="")         # PRODUCT_MODER
    unit = models.CharField(max_length=10, default="Pcs")
    purchase_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)   # PURCES_PRICE
    sales_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    stock_alert = models.DecimalField(max_digits=12, decimal_places=2, default=0)     # alert quantity
    active = models.BooleanField(default=True)
    # tiles (Application Settings > Shop type = Tiles): stock and quantities stay in pieces, prices per sft
    size_l = models.DecimalField(max_digits=8, decimal_places=2, default=0)           # length of a piece
    size_w = models.DecimalField(max_digits=8, decimal_places=2, default=0)           # width of a piece
    size_unit = models.CharField(max_length=2, choices=[("IN", "Inch"), ("MM", "mm")], default="IN")
    pcs_per_ctn = models.IntegerField(default=0)                                        # pieces in a carton
    grade = models.CharField(max_length=20, blank=True, default="")
    sft_rate = models.DecimalField(max_digits=12, decimal_places=2, default=0)        # sales price per sft
    purchase_sft_rate = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        db_table = "pos_product"
        ordering = ["product_name"]

    def __str__(self):
        from .sales_settings import product_label      # the fields chosen in Sales & Print Settings
        return product_label(self)


class CustomerNominee(models.Model):
    """CONNPINFO: contact person / nominee of a customer"""
    customer = models.ForeignKey("sales.Clients", on_delete=models.CASCADE, related_name="nominees",
                                 db_column="client_id")
    serial = models.IntegerField(default=1)
    name = models.CharField(max_length=150)
    relationship = models.CharField(max_length=50, blank=True, default="")
    birth_date = models.DateField(null=True, blank=True)
    father_name = models.CharField(max_length=150, blank=True, default="")
    mother_name = models.CharField(max_length=150, blank=True, default="")
    spouse_name = models.CharField(max_length=150, blank=True, default="")
    nid = models.CharField(max_length=30, blank=True, default="")
    address = models.CharField(max_length=200, blank=True, default="")
    phone = models.CharField(max_length=30, blank=True, default="")
    mobile = models.CharField(max_length=30, blank=True, default="")
    email = models.CharField(max_length=100, blank=True, default="")
    remarks = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "pos_customer_nominee"
        ordering = ["customer_id", "serial"]


class Invoice(models.Model):
    """IN_SALES_MASTER: one table for applications (AP), sales (SL), purchases (PH), sales returns (RT) and
    damages (DM), as in Oracle. Numbers: <type> + 6 digits (SL000001)."""
    invoice_no = models.CharField(max_length=12, unique=True)
    tran_type = models.CharField(max_length=2, choices=TRAN_TYPES)
    invoice_date = models.DateField()
    sales_type = models.CharField(max_length=3, choices=SALES_TYPES, blank=True, default="")
    customer = models.ForeignKey("sales.Clients", on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="pos_invoices", db_column="customer_id")
    supplier_id = models.CharField(max_length=20, blank=True, default="")      # hr.Supplier (PH, DM)
    center_code = models.CharField(max_length=10, blank=True, default="")
    reference_no = models.CharField(max_length=30, blank=True, default="")     # application no / bill no / sale no
    to_center = models.CharField(max_length=10, blank=True, default="")        # stock transfer: the receiving center
    entered_by = models.CharField(max_length=20, blank=True, default="")       # hr.Employee (TRAN_ENTD_BY)
    payment_type = models.CharField(max_length=10, default="C")      # PaymentType.code
    payment_ref = models.CharField(max_length=50, blank=True, default="")   # Trx ID / slip / cheque no.
    total_quantity = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_price = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    discount_rate = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    total_discount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    net_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    total_pay = models.DecimalField(max_digits=16, decimal_places=2, default=0)    # paid now
    total_due = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    advance_balance = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    payment_status = models.CharField(max_length=1, choices=PAYMENT_STATUS, blank=True, default="")
    remarks = models.CharField(max_length=300, blank=True, default="")
    voucher_batch = models.IntegerField(null=True, blank=True)
    voucher_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "pos_invoice"
        ordering = ["-invoice_date", "-invoice_no"]
        indexes = [models.Index(fields=["tran_type", "invoice_date"])]

    def __str__(self):
        return f"{self.invoice_no} ({self.invoice_date:%d-%m-%Y})" if self.invoice_date else self.invoice_no


class InvoiceLine(models.Model):
    """IN_SALES_DETAIL"""
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="lines")
    serial_no = models.CharField(max_length=50, blank=True, default="")       # product serial
    unit = models.CharField(max_length=10, blank=True, default="Pcs")
    quantity = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    rate = models.DecimalField(max_digits=14, decimal_places=2, default=0)     # SALES_RATE
    total_price = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    discount_rate = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    total_discount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    net_price = models.DecimalField(max_digits=16, decimal_places=2, default=0)   # TOTAL_ACTUAL_PRICE
    cost_rate = models.DecimalField(max_digits=14, decimal_places=2, default=0)   # purchase price at the time
    service_type = models.CharField(max_length=30, blank=True, default="")      # warranty / service
    service_start = models.DateField(null=True, blank=True)
    service_end = models.DateField(null=True, blank=True)
    service_card_no = models.CharField(max_length=30, blank=True, default="")
    sales_person = models.CharField(max_length=20, blank=True, default="")      # hr.Employee
    # tiles: quantity (pieces) = ctn x pcs_per_ctn + pcs; amount = sft x sft_rate (pos/shop.py)
    ctn = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    pcs = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    pcs_per_ctn = models.IntegerField(default=0)
    sft_per_pc = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    sft = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sft_rate = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        db_table = "pos_invoice_line"
        ordering = ["invoice_id", "id"]


class EmiPlan(models.Model):
    """INSTREPAY: repayment plan of an EMI sale"""
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="emi_plans")
    plan_no = models.IntegerField(unique=True)                     # INSTREPAY_SL_NUM
    repay_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)   # one installment
    frequency = models.CharField(max_length=1, choices=FREQUENCY, default="M")
    from_date = models.DateField(null=True, blank=True)
    installments = models.IntegerField(default=1)
    total_repay = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    expiry_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "pos_emi_plan"
        ordering = ["invoice_id", "plan_no"]


class EmiSchedule(models.Model):
    """the installments of an EMI sale, one row per due date, made from its plan(s) (pos/emi.py). The money
    received (EmiReceive) is spread over them in date order: paid_amount / paid_date / status."""
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="schedule")
    plan = models.ForeignKey(EmiPlan, on_delete=models.CASCADE, related_name="schedule")
    inst_no = models.IntegerField()                       # 1, 2, 3 ... over the whole sale
    due_date = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    paid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    paid_date = models.DateField(null=True, blank=True)   # when it was fully paid
    status = models.CharField(max_length=1, default="D",
                              choices=[("D", "Due"), ("A", "Partly paid"), ("P", "Paid")])

    class Meta:
        db_table = "pos_emi_schedule"
        ordering = ["invoice_id", "inst_no"]
        indexes = [models.Index(fields=["due_date", "status"])]


class EmiReceive(models.Model):
    """INSTRCV: an installment received (memo no. = a leaf of a memo book issued to the center)"""
    customer = models.ForeignKey("sales.Clients", on_delete=models.PROTECT, related_name="pos_installments",
                                 db_column="customer_id")
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="installments")
    center_code = models.CharField(max_length=10, blank=True, default="")
    entry_date = models.DateField()
    day_serial = models.IntegerField(default=0)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)      # towards installment
    penalty = models.DecimalField(max_digits=14, decimal_places=2, default=0)     # penal charges
    memo_no = models.CharField(max_length=20, unique=True)
    payment_type = models.CharField(max_length=10, default="C")      # PaymentType.code
    payment_ref = models.CharField(max_length=50, blank=True, default="")
    entered_by = models.CharField(max_length=20, blank=True, default="")
    voucher_batch = models.IntegerField(null=True, blank=True)
    voucher_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "pos_emi_receive"
        ordering = ["-entry_date", "-day_serial"]


class Deposit(models.Model):
    """DEPINFO: customer deposits (+) and amounts taken from them (-: paid for an EMI sale, deposit closure)"""
    customer = models.ForeignKey("sales.Clients", on_delete=models.PROTECT, related_name="pos_deposits",
                                 db_column="customer_id")
    center_code = models.CharField(max_length=10, blank=True, default="")
    deposit_date = models.DateField()
    memo_no = models.CharField(max_length=20, blank=True, default="")
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    day_serial = models.IntegerField(default=0)
    payment_type = models.CharField(max_length=10, default="C")      # PaymentType.code (how it was paid in)
    payment_ref = models.CharField(max_length=50, blank=True, default="")
    entered_by = models.CharField(max_length=20, blank=True, default="")
    narration = models.CharField(max_length=200, blank=True, default="")
    source = models.CharField(max_length=4, blank=True, default="DEP")      # DEP entry / SALE / EMI / CLOS
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, null=True, blank=True, related_name="deposits")
    cash_tran = models.ForeignKey("CashTran", on_delete=models.CASCADE, null=True, blank=True, related_name="deposits")
    voucher_batch = models.IntegerField(null=True, blank=True)
    voucher_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "pos_deposit"
        ordering = ["-deposit_date", "-day_serial"]


class Book(models.Model):
    """BOOK_INFO: memo books (receipts for installments / deposits) and registers"""
    book_code = models.CharField(max_length=4, unique=True)
    book_name = models.CharField(max_length=100)
    book_type = models.CharField(max_length=1, choices=BOOK_TYPES, default="M")
    purpose = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "pos_book"
        ordering = ["book_code"]

    def __str__(self):
        return f"{self.book_name} ({self.book_code})"


class BookTran(models.Model):
    """BOKTRANMST: book purchase (PH), issue to a center (IS), damage (DM)"""
    tran_no = models.CharField(max_length=10, unique=True)
    tran_type = models.CharField(max_length=2, choices=BOOK_TRAN_TYPES)
    tran_date = models.DateField()
    center_code = models.CharField(max_length=10, blank=True, default="")
    entered_by = models.CharField(max_length=20, blank=True, default="")
    remarks = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "pos_book_tran"
        ordering = ["-tran_date", "-tran_no"]

    def __str__(self):
        return self.tran_no


class BookTranLine(models.Model):
    """BOKTRANDTL"""
    tran = models.ForeignKey(BookTran, on_delete=models.CASCADE, related_name="lines")
    book = models.ForeignKey(Book, on_delete=models.PROTECT, related_name="lines")
    price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    unit = models.CharField(max_length=10, blank=True, default="Pcs")
    quantity = models.IntegerField(default=0)
    from_leaf = models.IntegerField(null=True, blank=True)
    to_leaf = models.IntegerField(null=True, blank=True)
    remarks = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "pos_book_tran_line"
        ordering = ["tran_id", "id"]


class CashTran(models.Model):
    """TRANMAS: Transaction Entry form - GEN general receipts / payments on ledgers, BIL a supplier's purchase
    bill paid, DEP a customer's deposit paid back (closure)"""
    tran_no = models.IntegerField(unique=True)
    tran_date = models.DateField()
    tran_type = models.CharField(max_length=3, choices=CASH_TRAN_TYPES, default="GEN")
    customer = models.ForeignKey("sales.Clients", on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="pos_cash_trans", db_column="customer_id")      # DEP
    purchase = models.ForeignKey(Invoice, on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="bill_payments")                                 # BIL
    amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)                  # BIL / DEP
    center_code = models.CharField(max_length=10, blank=True, default="")
    narration = models.CharField(max_length=300, blank=True, default="")
    entered_by = models.CharField(max_length=20, blank=True, default="")
    voucher_batch = models.IntegerField(null=True, blank=True)
    voucher_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "pos_cash_tran"
        ordering = ["-tran_date", "-tran_no"]

    def __str__(self):
        return f"{self.tran_no}"


class CashTranLine(models.Model):
    """TRANDTL: one ledger (transaction head) line of a general transaction"""
    tran = models.ForeignKey(CashTran, on_delete=models.CASCADE, related_name="lines")
    gl_code = models.CharField(max_length=13)                           # finance ledger
    receive_payment = models.CharField(max_length=1, choices=[("R", "Receive"), ("P", "Payment")], default="P")
    amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    narration = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "pos_cash_tran_line"
        ordering = ["tran_id", "id"]


class SalaryAdvance(models.Model):
    """advance salary given to an employee (taken back from a later salary: SalaryLine.advance_adjust)"""
    adv_no = models.IntegerField(unique=True)
    adv_date = models.DateField()
    emp_id = models.CharField(max_length=20)                         # hr.Employee.emp_id
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    payment_type = models.CharField(max_length=10, default="C")
    payment_ref = models.CharField(max_length=50, blank=True, default="")
    narration = models.CharField(max_length=200, blank=True, default="")
    center_code = models.CharField(max_length=10, blank=True, default="")
    entered_by = models.CharField(max_length=20, blank=True, default="")
    voucher_batch = models.IntegerField(null=True, blank=True)
    voucher_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "pos_salary_advance"
        ordering = ["-adv_date", "-adv_no"]

    def __str__(self):
        return str(self.adv_no)


class SalarySheet(models.Model):
    """salary of a month, paid to the employees on its lines"""
    sheet_no = models.IntegerField(unique=True)
    salary_month = models.DateField()                                # the 1st of the month
    pay_date = models.DateField()
    payment_type = models.CharField(max_length=10, default="C")
    payment_ref = models.CharField(max_length=50, blank=True, default="")
    narration = models.CharField(max_length=200, blank=True, default="")
    center_code = models.CharField(max_length=10, blank=True, default="")
    entered_by = models.CharField(max_length=20, blank=True, default="")
    voucher_batch = models.IntegerField(null=True, blank=True)
    voucher_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "pos_salary_sheet"
        ordering = ["-salary_month", "-sheet_no"]

    def __str__(self):
        return f"{self.salary_month:%B %Y}" if self.salary_month else str(self.sheet_no)


class SalaryLine(models.Model):
    sheet = models.ForeignKey(SalarySheet, on_delete=models.CASCADE, related_name="lines")
    emp_id = models.CharField(max_length=20)
    basic = models.DecimalField(max_digits=14, decimal_places=2, default=0)        # salary of the month
    allowance = models.DecimalField(max_digits=14, decimal_places=2, default=0)    # bonus / overtime / other
    deduction = models.DecimalField(max_digits=14, decimal_places=2, default=0)    # absence / other cut
    advance_adjust = models.DecimalField(max_digits=14, decimal_places=2, default=0)   # advance taken back
    net_pay = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    remarks = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "pos_salary_line"
        ordering = ["sheet_id", "id"]



INVOICE_FORMATS = [("A4", "A4 invoice"), ("A4EMI", "A4 invoice + installment schedule"), ("A5", "A5 half page invoice"),
                   ("POS80", "80 mm receipt (thermal printer)"), ("CHALLAN", "Delivery challan (no prices)")]


class CustomerInvoiceFormat(models.Model):
    """the invoice layout a customer gets (else the default of the sale type: Sales & Print Settings)"""
    customer = models.OneToOneField("sales.Clients", on_delete=models.CASCADE, related_name="invoice_format",
                                    db_column="client_id")
    fmt = models.CharField(max_length=10, choices=INVOICE_FORMATS, default="A4")
    note = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        db_table = "pos_customer_invoice_format"

    def __str__(self):
        return f"{self.customer_id}: {self.fmt}"


from core.audit import add_audit_fields  # noqa: E402
add_audit_fields(__name__)
