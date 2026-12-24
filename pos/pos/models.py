"""POS tables. They are made from the Oracle POS tables when its forms are converted (each model keeps
ORACLE_TABLE = "<oracle name>" for the one-time data copy). Every model gets created_on / created_by /
ip_address automatically (core/audit.py)."""
from django.db import models  # noqa: F401


# audit columns on every model above - keep these two lines at the end of the file
from core.audit import add_audit_fields  # noqa: E402
add_audit_fields(__name__)
