"""Site settings kept in the database (core_app_setting), with defaults here.
The login page takes every text, both colours and its logo from them:
Administration > Settings > Login Page (pos_web/settings_views.py)."""
import datetime as dt

LOGIN_FIELDS = [
    # (key, label, default, kind)
    ("LOGIN_WELCOME", "Welcome title (right side)", "Welcome to {app}", "text"),
    ("LOGIN_COMPANY", "Company line ({company} = company name)", "{company}", "text"),
    ("LOGIN_TAGLINE", "Small line under it", "POINT OF SALE · ACCOUNTS", "text"),
    ("LOGIN_HEADING", "Form heading", "Sign in", "text"),
    ("LOGIN_HINT", "Text under the heading", "Use your Employee ID and password", "text"),
    ("LOGIN_USER_LABEL", "User box label", "User ID", "text"),
    ("LOGIN_USER_PLACEHOLDER", "User box example", "e.g. MCTL-0012", "text"),
    ("LOGIN_PASS_LABEL", "Password box label", "Password", "text"),
    ("LOGIN_BUTTON", "Button text", "Login", "text"),
    ("LOGIN_FORGOT", "Help text beside the button", "Forgot password? Ask IT.", "text"),
    ("LOGIN_ERROR", "Wrong login message", "Wrong User ID or password. Please try again.", "text"),
    ("LOGIN_FOOTER", "Footer ({year} = this year, {company})", "© {year} {company}", "text"),
    ("LOGIN_TAB_TITLE", "Browser tab title", "Sign in | {app}", "text"),
    ("LOGIN_BG", "Main colour (right side, button)", "#065F46", "color"),
    ("LOGIN_ACCENT", "Accent colour (bar, small line, rings)", "#F59E0B", "color"),
    ("LOGIN_LOGO_WIDTH", "Logo width (px)", "160", "number"),
    # the software developer's card (bottom right); an empty name hides the card
    ("LOGIN_DEV_NAME", "Developed by (empty = no card)", "KAHS Technology", "text"),
    ("LOGIN_DEV_MOBILE", "Developer mobile", "01531954615", "text"),
    ("LOGIN_DEV_EMAIL", "Developer email", "info@kahstechnology.com", "text"),
    ("LOGIN_DEV_WEB", "Developer website", "", "text"),
]
LOGIN_LOGO = "LOGIN_LOGO"          # core_app_image key


def get_many(fields):
    """{key: value} with the defaults for keys not saved"""
    from .models import AppSetting
    vals = {k: d for k, _, d, _ in fields}
    try:
        for k, v in AppSetting.objects.filter(key__in=list(vals)).values_list("key", "value"):
            vals[k] = v
    except Exception:          # before migrate
        pass
    return vals


def login_settings():
    v = get_many(LOGIN_FIELDS)
    v = {k: fill(val) if isinstance(val, str) else val for k, val in v.items()}
    return {k.lower()[6:]: val for k, val in v.items()}     # LOGIN_WELCOME -> welcome


def save(key, value):
    from .models import AppSetting
    AppSetting.objects.update_or_create(key=key, defaults={"value": (value or "")[:200]})


def image(key):
    from .models import AppImage
    try:
        return AppImage.objects.filter(key=key).first()
    except Exception:
        return None


# company lines on the accounts reports and vouchers: Administration > Settings > Accounts Settings
COMPANY_FIELDS = [
    ("COMPANY_NAME", "Company name", "Your Company Ltd.", "text"),
    ("COMPANY_PROPRIETOR", "Proprietor / managing director", "", "text"),
    ("COMPANY_ADDRESS", "Address", "", "text"),
    ("COMPANY_MOBILE", "Phone / mobile", "", "text"),
    ("COMPANY_EMAIL", "E-mail", "", "text"),
    ("INVOICE_LINE1", "Voucher / invoice line 1", "", "text"),
    ("INVOICE_LINE2", "Voucher / invoice line 2", "", "text"),
    ("INVOICE_LINE3", "Voucher / invoice line 3", "", "text"),
]

# the software's own names: Administration > Settings > Application Settings
APP_NAME_FIELDS = [
    ("APP_TITLE", "Software name (browser tab, dashboard, footer)", "POS", "text"),
    ("APP_SHORT_TITLE", "Short name (top of the menu)", "POS", "text"),
    ("APP_FOOTER", "Page footer ({company}, {year}, {app}; empty = no footer)", "{company} © {year} · {app}", "text"),
]


def app_info():
    """the company and software names on every page, kept in the database (core_app_setting):
    company name: Company & Accounts Settings; software names, footer: Application Settings"""
    v = get_many(COMPANY_FIELDS + APP_NAME_FIELDS)
    company = v["COMPANY_NAME"] or "Your Company Ltd."
    app = v["APP_TITLE"] or "POS"
    footer = fill(v["APP_FOOTER"] or "", company, app)
    return {"company_name": company, "application_title": app,
            "application_short_title": v["APP_SHORT_TITLE"] or app, "app_footer": footer}


def fill(text, company=None, app=None):
    """{company}, {app} and {year} in a setting's text"""
    if company is None or app is None:
        v = get_many(COMPANY_FIELDS + APP_NAME_FIELDS)
        company = company or v["COMPANY_NAME"] or "Your Company Ltd."
        app = app or v["APP_TITLE"] or "POS"
    return (text or "").replace("{company}", company).replace("{app}", app).replace("{year}", str(dt.date.today().year))


def company_info():
    """{'company_name': ..., 'company_address': ..., 'proprietor_name': ..., 'invoice_line1': ...}"""
    v = get_many(COMPANY_FIELDS)
    return {
        "company_name": v["COMPANY_NAME"], "proprietor_name": v["COMPANY_PROPRIETOR"],
        "company_address": v["COMPANY_ADDRESS"], "company_mobile": v["COMPANY_MOBILE"],
        "company_email": v["COMPANY_EMAIL"], "invoice_line1": v["INVOICE_LINE1"],
        "invoice_line2": v["INVOICE_LINE2"], "invoice_line3": v["INVOICE_LINE3"],
    }
