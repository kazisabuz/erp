"""The POS's own employees, designations and suppliers (Oracle FRM_EMP_INFO, designation, supplier forms).
A POS user can be linked to an employee (Employee.user): that employee is the "entered by" of the user's work
and the created_by of the audit columns."""
from django.conf import settings
from django.db import models

ACTIVE = [("Y", "Active"), ("N", "Inactive")]


class Designation(models.Model):
    """DESIGNATION"""
    desig_code = models.CharField(max_length=10, unique=True)
    desig_name = models.CharField(max_length=60)

    class Meta:
        db_table = "pos_designation"
        ordering = ["desig_name"]

    def __str__(self):
        return self.desig_name


class Employee(models.Model):
    """EMP"""
    emp_id = models.BigIntegerField(unique=True)
    emp_display_id = models.CharField(max_length=30, unique=True, null=True, blank=True)   # EMP-0001
    ename = models.CharField(max_length=100)
    desig_code = models.CharField(max_length=10, blank=True, default="")
    center_code = models.CharField(max_length=10, blank=True, default="")
    father_name = models.CharField(max_length=100, blank=True, default="")
    mother_name = models.CharField(max_length=100, blank=True, default="")
    gender = models.CharField(max_length=1, blank=True, default="", choices=[("M", "Male"), ("F", "Female"), ("O", "Other")])
    birth_date = models.DateField(null=True, blank=True)
    religion = models.CharField(max_length=30, blank=True, default="")
    marital_status = models.CharField(max_length=20, blank=True, default="")
    education = models.CharField(max_length=60, blank=True, default="")
    nationality = models.CharField(max_length=40, blank=True, default="Bangladeshi")
    nid = models.CharField(max_length=30, blank=True, default="")
    phone1 = models.CharField(max_length=30, blank=True, default="")
    mobile = models.CharField(max_length=30, blank=True, default="")
    email = models.CharField(max_length=100, blank=True, default="")
    present_address = models.CharField(max_length=250, blank=True, default="")
    permanent_address = models.CharField(max_length=250, blank=True, default="")
    join_date = models.DateField(null=True, blank=True)
    salary = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    barcode_no = models.CharField(max_length=30, blank=True, default="")
    active = models.CharField(max_length=1, choices=ACTIVE, default="Y")
    remarks = models.CharField(max_length=250, blank=True, default="")
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="employee")

    class Meta:
        db_table = "pos_employee"
        ordering = ["ename"]

    def __str__(self):
        return label(self)

    @property
    def curr_desig_code(self):
        return self.desig_code


class Supplier(models.Model):
    """ST_SUPPLIER"""
    st_supplier_id = models.BigIntegerField(unique=True)
    supp_name = models.CharField(max_length=150)
    supp_address = models.CharField(max_length=250, blank=True, default="")
    supp_phone = models.CharField(max_length=100, blank=True, default="")
    supp_email = models.CharField(max_length=100, blank=True, default="")
    supp_web = models.CharField(max_length=100, blank=True, default="")
    key_person = models.CharField(max_length=100, blank=True, default="")
    key_per_mob = models.CharField(max_length=100, blank=True, default="")
    country = models.CharField(max_length=60, blank=True, default="Bangladesh")
    active = models.CharField(max_length=1, choices=ACTIVE, default="Y")

    class Meta:
        db_table = "pos_supplier"
        ordering = ["supp_name"]

    def __str__(self):
        return f"{self.supp_name} ({self.st_supplier_id})"


class SupplierContact(models.Model):
    """SUPCONPER: contact persons of a supplier"""
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name="contacts")
    name = models.CharField(max_length=100)
    address = models.CharField(max_length=200, blank=True, default="")
    phone = models.CharField(max_length=50, blank=True, default="")
    email = models.CharField(max_length=100, blank=True, default="")
    remarks = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "pos_supplier_contact"


def label(e):
    """Name (Employee ID)"""
    if e is None:
        return ""
    return f"{(e.ename or '').strip()} ({e.emp_display_id or e.barcode_no or e.emp_id})"


def designation_name(e):
    code = (e.desig_code or "").strip() if e else ""
    if not code:
        return ""
    return Designation.objects.filter(desig_code=code).values_list("desig_name", flat=True).first() or ""


def user_center(user):
    """the center of the employee linked to a POS user ('' when none): the default center of the user's entries"""
    e = employee_of(user)
    return e.center_code if e else ""


def employee_of(user):
    """the employee linked to a POS user (or None)"""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return Employee.objects.filter(user=user).first()


from core.audit import add_audit_fields  # noqa: E402
add_audit_fields(__name__)
