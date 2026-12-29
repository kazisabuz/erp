"""The POS menu. A target is "url:<url name>|<argument>" (reverse), a plain path, or None (= not made yet:
"coming soon" page with the Oracle form name). The Oracle POS menu is added here when its forms are converted.
Every item gets a right key (core/rights.py) for Roles & Rights."""

# ---- the POS: the Oracle POS menu (MENU.mmb: Entry Forms, Report); its Setup Forms are in Administration > Setup
def _s(key):
    return f"url:engine:screen_list|{key}"


def _r(key):
    return f"url:pos:report|{key}"


# ---- the menu by work: Sales -> Purchase -> Inventory -> Cash -> Accounts -> HR & Payroll.
# Moving an item does not change its right key (the key comes from its page), so Roles & Rights stay as they are.

SALES = [
    ("POS Sale (scan & sell)", "url:pos:quick_sale", ""),
    ("Sales Invoices (list & print)", "url:pos:sales_list", ""),
    ("Cash Sale", _s("pos_cash_sale"), "FRM_SALSE_INFO"),
    ("EMI Sale", [
        ("Application Form", _s("pos_application"), "FRM_APP_INFO"),
        ("EMI Sale", _s("pos_emi_sale"), "FRM_SALSE_INFO_EMI"),
        ("EMI Setup (installment plan)", _s("pos_emi_setup"), "FRM_EMI_INFO"),
    ], ""),
    ("Sales Return", _s("pos_return"), "FRM_RETURN_INFO"),
    ("Customers", [
        ("Customer List / Edit", "url:engine:screen_list|pos_client", "FRM_CLIENT_INFO_EDIT"),
        ("Payment Receive (EMI / due)", _s("pos_emi_receive"), "FRM_INSTRCV_INFO"),
        ("Customer Deposit", _s("pos_deposit"), "FRM_DEP_INFO"),
    ], ""),
    ("Sales Reports", [
        ("Product Profit / Loss", _r("product_profit"), ""),
        ("Product Sales Report", _r("product_sales"), "RPT_SALES"),
        ("Product Return Report", _r("product_return"), "RPT_RETURN"),
        ("Products Application Report", _r("product_application"), "RPT_APPLICATION"),
        ("Customer Due Report", _r("customer_due"), ""),
        ("Customer Account Statement", _r("customer_statement"), ""),
        ("Customer Pass Book", _r("pass_book"), "RPT_CUST_PASBOOK"),
        ("Customer Installment Report", _r("customer_installment"), "RPT_INST_RCV"),
        ("Installment Due Report", _r("installment_due"), "RPT_INST_DUE"),
        ("Customer Deposit Report", _r("customer_deposit"), "RPT_DEPOSIT"),
        ("Customer Account Report", _r("customer_account"), "RPT_CUST_REG"),
        ("Clients Report", _r("clients"), "RPT_CLIENTS"),
    ], ""),
]

PURCHASE = [
    ("Product Purchase", _s("pos_purchase"), "FRM_PURCHASE_INFO"),
    ("Purchase Return", _s("pos_purchase_return"), ""),
    ("Supplier Bill Payment", "url:engine:screen_new|pos_transaction?type=BIL", "FRM_TRAN_INFO"),
    ("Purchase Reports", [
        ("Product Purchase Report", _r("product_purchase"), "RPT_PURCHASE"),
        ("Purchase Return Report", _r("purchase_return"), ""),
        ("Supplier Account Statement", _r("supplier_statement"), ""),
    ], ""),
]

INVENTORY = [
    ("Product Stock Report", _r("product_stock"), "RPT_PRODUCT_STOCK"),
    ("Product Damage", _s("pos_damage"), "FRM_DAMAGE_INFO"),
    ("Stock Transfer (to another branch)", _s("pos_transfer"), ""),
    ("Stock Received", "url:engine:screen_list|pos_transfer_in", ""),
    ("Product Damage Report", _r("product_damage"), "RPT_DAMAGE"),
    ("Memo Books", [
        ("Book Purchase", _s("pos_book_purchase"), "FRM_BOOK_PUR"),
        ("Book Issue", _s("pos_book_issue"), "FRM_BOOK_ISS"),
        ("Book Damage", _s("pos_book_damage"), "FRM_BOOK_DAM"),
        ("Book Stock Report", _r("book_stock"), "FRM_PARA_BKSTOCKDTL"),
        ("Book Purchase Report", _r("book_purchase"), "RPT_BOOK_PURDTL"),
        ("Book Issue Report", _r("book_issue"), "RPT_BOOK_ISSDTL"),
        ("Book Damage Report", _r("book_damage"), "RPT_BOOK_DAMDTL"),
    ], ""),
]

CASH = [
    ("Daily Cash Book", _r("cash_book"), "RPT_CASHBOOK"),
    ("Cash Transaction (income / expense)", "url:engine:screen_new|pos_transaction?type=GEN", ""),
    ("Deposit Paid Back (closure)", "url:engine:screen_new|pos_transaction?type=DEP", ""),
    ("Transaction List", _s("pos_transaction"), ""),
]

# Accounts = the finance app taken from simplesales (finance-*.html pages); its setup pages are in
# Administration > Setup > Accounts. Each item's right is page:<url name> (core/rights.py finance_key).
ACCOUNTS = [
    ("Vouchers", [
        ("Journal Voucher", "url:finance-journal-voucher-createlist", ""),
        ("Ledger Transaction (cash / bank)", "url:finance-ledger-transaction", ""),
        ("Account Transaction (party)", "url:finance-account-transaction", ""),
        ("Deposit Receive", "url:finance-depositreceive-createlist", ""),
        ("Deposit Payment", "url:finance-depositpayment-createlist", ""),
    ], ""),
    ("Teller Cash", [
        ("Teller Cash Transfer", "url:finance-telbaltrf-view", ""),
        ("Accept Teller Transfer", "url:finance-telbaltrf-authlist", ""),
        ("Teller Balance", "url:finance-report-teller-balance", ""),
    ], ""),
    ("Authorize & Query", [
        ("Transactions to Authorize", "url:finance-transaction-authlist", ""),
        ("Transaction List", "url:finance-transaction-list", ""),
        ("Voucher List", "url:finance-transaction-voucherlist", ""),
        ("Transaction Query / Cancel", "url:finance-transaction-query", ""),
    ], ""),
    ("Party Accounts", [
        ("Party Accounts", "url:party_accounts", ""),
        ("Account Balances", "url:finance-accounts-balance", ""),
        ("Account Statement", "url:finance-accounts-statement", ""),
        ("Account Balance Report", "url:finance-report-account-balance", ""),
        ("Account Receipt & Payment", "url:finance-report-account-recpay", ""),
    ], ""),
    ("Financial Reports", [
        ("Trial Balance", "url:finance-report-trialbalance", ""),
        ("Profit & Loss", "url:finance-report-profitloss", ""),
        ("Income & Expenses", "url:finance-report-incomeexpenses", ""),
        ("Balance Sheet (assets & liabilities)", "url:finance-report-assetliabilities", ""),
        ("Receipt & Payment", "url:finance-report-receiptpayment", ""),
        ("Receipt & Payment (two columns)", "url:finance-report-receiptpayment-two", ""),
    ], ""),
    ("Cash & Ledger Reports", [
        ("Cash & Bank Book", "url:finance-report-cashnbank", ""),
        ("Ledger Statement", "url:finance-report-ledgerstatements", ""),
        ("Cash Transaction Details", "url:finance-report-cashtrandetails", ""),
        ("Back-date Transactions", "url:finance-report-backdate-transaction", ""),
    ], ""),
]

HR = [
    ("Employees", "url:engine:screen_list|pos_employee", ""),
    ("Advance Salary", _s("pos_salary_advance"), ""),
    ("Salary Payment", _s("pos_salary"), ""),
    ("Salary Sheet", _r("salary_sheet"), ""),
    ("Advance Salary Statement", _r("salary_advance"), ""),
]


MENU = [
    ("Sales", "fas fa-cash-register", SALES),
    ("Purchase", "fas fa-truck-loading", PURCHASE),
    ("Inventory", "fas fa-boxes", INVENTORY),
    ("Cash", "fas fa-money-bill-wave", CASH),
    ("Accounts", "fas fa-book", ACCOUNTS),
    ("HR & Payroll", "fas fa-user-tie", HR),
]

# every setup page is here, under Administration - not in the modules
SETUP = [
    # in the order they are needed: a page comes after the pages it picks from
    ("1. Branches & Employees", [
        ("Branch Entry", "url:engine:screen_list|pos_center", "FRM_CENTER_INFO"),
        ("Employee Designation", "url:engine:screen_grid|pos_designation", "designation"),
        ("Employees Entry", "url:engine:screen_list|pos_employee", "FRM_EMP_INFO"),
    ], ""),
    ("2. Accounts", [
        ("Chart of Accounts (Ledgers)", "url:finance-ledger-create", "FRM_GL_HEAD"),
        ("Cash & Bank Ledgers", "url:finance-cashnbankledger-createlist", ""),
        ("Account Types", "url:finance-accounttype-createlist", ""),
        ("Client Types", "url:finance-clienttype-createlist", ""),
        ("Client Account Mapping", "url:finance-clientacmap-createlist", ""),
        ("Transaction Types", "url:finance-trantype-createlist", ""),
        ("Transaction Type Ledgers", "url:finance-trantypeledger-createlist", ""),
        ("Charges", "url:finance-charges-createlist", ""),
    ], ""),
    ("3. Products", [
        ("Product Group", "url:engine:screen_grid|pos_product_group", ""),
        ("Brand", "url:engine:screen_grid|pos_brand", ""),
        ("Product Entry", "url:engine:screen_list|pos_product", "FRM_PROD_INFO"),
    ], ""),
    ("4. Suppliers", [
        ("Supplier Entry", "url:engine:screen_list|pos_supplier", "supplier"),
    ], ""),
    ("5. Customers & Sales", [
        ("Payment Types", "url:engine:screen_grid|pos_payment_type", ""),
        ("New Customer", "url:engine:screen_new|pos_client", "FRM_CLIENT_INFO"),
        ("Customer Invoice Format", "url:engine:screen_grid|pos_customer_format", ""),
    ], ""),
    ("6. Memo Books", [
        ("Book Entry", "url:engine:screen_grid|pos_book", "FRM_BOOK_INFO"),
    ], ""),
    ("7. Data Import", [
        ("Products & Opening Stock (Excel)", "url:pos:data_import", ""),
    ], ""),
]

ADMINISTRATION = [
    ("Setup", "fas fa-sliders-h", SETUP),
    ("Users", "fas fa-user-shield", [
        ("Users", "url:users", ""),
        ("Roles & Rights", "url:rights_roles", ""),
    ]),
    ("Settings", "fas fa-cog", [
        ("Application Settings", "url:app_settings", ""),
        ("Company & Accounts Settings", "url:accounts_settings", ""),
        ("Sales & Print Settings", "url:pos:sales_settings", ""),
        ("Login Page", "url:login_setting", ""),
    ]),
]


def _resolve(target, label, oracle):
    from urllib.parse import urlencode

    from django.urls import NoReverseMatch, reverse
    if target is None:
        return reverse("coming_soon") + "?" + urlencode({"t": label, "f": oracle}), True
    if target.startswith("url:"):
        name, _, arg = target[4:].partition("|")
        arg, _, query = arg.partition("?")          # e.g. screen_new|pos_transaction?type=BIL
        try:
            return reverse(name, args=[arg] if arg else None) + (f"?{query}" if query else ""), False
        except NoReverseMatch:
            return reverse("coming_soon") + "?" + urlencode({"t": label, "f": oracle}), True
    return target, False


def build(items):
    out = []
    for label, target, oracle in items:
        if isinstance(target, list):
            out.append({"label": label, "children": build(target)})
        else:
            url, soon = _resolve(target, label, oracle)
            from core.rights import key_for_target
            out.append({"label": label, "url": url, "soon": soon, "oracle": oracle, "key": key_for_target(target)})
    return out


_CACHE = {}


def _cached(name, sections):
    """the menu is the same for every page: built once (URLs, right keys), a fresh copy per request
    (the copy gets the 'you are here' marks)"""
    import copy
    if name not in _CACHE:
        _CACHE[name] = [{"label": label, "icon": icon, "children": build(items)} for label, icon, items in sections]
    return copy.deepcopy(_CACHE[name])


def menu_tree():
    return _cached("menu", MENU)


def admin_menu_tree():
    return _cached("admin", ADMINISTRATION)


def finance_pages():
    """URL names of the finance pages in the menus (each is a right key page:<name>)"""
    if "fin" not in _CACHE:
        names = set()

        def walk(items):
            for _label, target, _o in items:
                if isinstance(target, list):
                    walk(target)
                elif isinstance(target, str) and target.startswith("url:finance-"):
                    names.add(target[4:].partition("|")[0])
        for _l, _i, items in MENU + ADMINISTRATION:
            walk(items)
        _CACHE["fin"] = names
    return _CACHE["fin"]
