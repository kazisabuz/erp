"""POS core tables: roles & rights, settings, pictures, and the link of a POS user to the ERP."""
from django.conf import settings
from django.db import models


class ErpLink(models.Model):
    """a POS user that logs in with an ERP user: its ERP user id and employee (erp/auth.py)"""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="erp_link")
    erp_user_id = models.BigIntegerField(unique=True)
    emp_id = models.BigIntegerField(null=True, blank=True)

    class Meta:
        db_table = "core_erp_link"


class RoleRight(models.Model):
    """what a role (auth group) may do on one menu item: key = screen:<key> | report:<key> | page:<name>"""
    group = models.ForeignKey("auth.Group", on_delete=models.CASCADE, related_name="rights")
    key = models.CharField(max_length=120)
    can_view = models.BooleanField(default=False)
    can_add = models.BooleanField(default=False)
    can_edit = models.BooleanField(default=False)
    can_delete = models.BooleanField(default=False)

    class Meta:
        db_table = "core_role_right"
        unique_together = [("group", "key")]


class AppSetting(models.Model):
    key = models.CharField(max_length=50, unique=True)
    value = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "core_app_setting"


class AppImage(models.Model):
    key = models.CharField(max_length=50, unique=True)
    data = models.BinaryField()
    content_type = models.CharField(max_length=50, blank=True, default="")
    name = models.CharField(max_length=150, blank=True, default="")

    class Meta:
        db_table = "core_app_image"


# audit columns (created_on, created_by, ip_address) on every model above - see core/audit.py
from core.audit import add_audit_fields  # noqa: E402
add_audit_fields(__name__)
