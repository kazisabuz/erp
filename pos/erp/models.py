"""Tables of the spinning mills ERP, read live through the "erp" connection (pos_web/db_router.py).
managed = False: the POS never creates, changes or migrates them - they are kept in the ERP.
Only the columns the POS uses are listed."""
from django.db import models


class Employee(models.Model):
    """HRM > Employee Information (hrm_employee)"""
    emp_id = models.BigIntegerField(unique=True)
    emp_display_id = models.CharField(max_length=30, null=True, blank=True)      # e.g. MCTL-0012
    ename = models.CharField(max_length=100, blank=True, default="")
    barcode_no = models.CharField(max_length=30, blank=True, default="")
    phone1 = models.CharField(max_length=30, blank=True, default="")
    active = models.CharField(max_length=1, blank=True, default="")
    desig_code = models.CharField(max_length=10, blank=True, default="")
    curr_desig_code = models.CharField(max_length=10, blank=True, default="")
    join_date = models.DateField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "hrm_employee"
        ordering = ["ename"]

    def __str__(self):
        return label(self)


class Designation(models.Model):
    desig_code = models.CharField(max_length=10, unique=True)
    desig_name = models.CharField(max_length=30, blank=True, default="")

    class Meta:
        managed = False
        db_table = "hrm_desig"


class UserEmployee(models.Model):
    """ERP Administration > Users: which employee an ERP user is (user_id = ERP auth_user.id)"""
    user_id = models.BigIntegerField(unique=True)
    emp_id = models.BigIntegerField(unique=True)

    class Meta:
        managed = False
        db_table = "hrm_user_employee"


class Supplier(models.Model):
    """ERP Master Data > Supplier (st_supplier, the one supplier list of the ERP)"""
    st_supplier_id = models.BigIntegerField(unique=True)
    supp_name = models.CharField(max_length=150, blank=True, default="")
    supp_address = models.CharField(max_length=200, blank=True, default="")
    supp_phone = models.CharField(max_length=100, blank=True, default="")
    supp_email = models.CharField(max_length=100, blank=True, default="")
    key_person = models.CharField(max_length=100, blank=True, default="")
    key_per_mob = models.CharField(max_length=100, blank=True, default="")
    country = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        managed = False
        db_table = "st_supplier"
        ordering = ["supp_name"]

    def __str__(self):
        return f"{self.supp_name} ({self.st_supplier_id})"


def label(e):
    """Name (Employee ID), as in the ERP"""
    if e is None:
        return ""
    return f"{(e.ename or '').strip()} ({e.emp_display_id or e.barcode_no or e.emp_id})"


def designation_name(e):
    code = (e.curr_desig_code or e.desig_code or "").strip() if e else ""
    if not code:
        return ""
    return Designation.objects.filter(desig_code=code).values_list("desig_name", flat=True).first() or ""
