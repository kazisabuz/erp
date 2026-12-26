"""sales (trimmed from simplesales): only what the accounts (finance) app needs now:
customers (Clients, Clients_Group) and the stock value history the balance sheet reads
(sales_products_inventory_hist; filled later by the POS sales/stock screens).
Table names stay sales_* because the finance SQL functions use them."""
from django.db import models

from appauth.models import BLOOD_GROUP, GENDER_LIST, RELIGION_LIST, MARITAL_STATUS, EDU_LIST, Loc_District

CLIENT_STATUS_LIST = (
    ('A', 'Active'),
    ('C', 'Closed'),
)


class Clients_Group(models.Model):
    group_id = models.CharField(max_length=20, blank=True, primary_key=True)
    group_name = models.CharField(max_length=200, null=False)
    is_active = models.BooleanField(blank=True, default=True)
    is_deleted = models.BooleanField(blank=True, default=False)
    app_user_id = models.CharField(max_length=20, null=False)
    app_data_time = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return str(self.group_name)


class Clients(models.Model):
    client_id = models.CharField(max_length=20, primary_key=True, blank=True)
    branch_code = models.IntegerField(blank=True)
    center_code = models.CharField(max_length=20, default='0', blank=True)
    client_name = models.CharField(max_length=200)
    client_type = models.CharField(max_length=20, default='')
    client_referred_by = models.CharField(
        max_length=200, null=True, blank=True)
    client_father_name = models.CharField(max_length=200, blank=True)
    client_mother_name = models.CharField(max_length=200, blank=True)
    client_blood_group = models.CharField(
        max_length=5, default='', choices=BLOOD_GROUP, blank=True)
    client_sex = models.CharField(
        max_length=5, null=True, choices=GENDER_LIST, default='', blank=True)
    client_religion = models.CharField(
        max_length=5, default='', choices=RELIGION_LIST, blank=True)
    client_marital_status = models.CharField(
        max_length=5, null=True, default='', choices=MARITAL_STATUS, blank=True)
    client_national_id = models.CharField(
        max_length=200, null=True, blank=True)
    client_present_address = models.TextField(null=True, blank=True)
    client_permanent_address = models.TextField(null=True, blank=True)
    client_phone = models.CharField(max_length=15, null=True)
    client_email = models.CharField(max_length=30, null=True, blank=True)
    client_joining_date = models.DateField(null=True, blank=True)
    closing_date = models.DateField(null=True, blank=True)
    client_education = models.CharField(
        max_length=50, null=True, choices=EDU_LIST, default='', blank=True)
    client_date_of_birth = models.DateField(null=True, blank=True)
    client_status = models.CharField(
        max_length=5, null=True, choices=CLIENT_STATUS_LIST, default='A', blank=True)
    group_id = models.ForeignKey(Clients_Group, on_delete=models.CASCADE,
                                           null=True, blank=True, db_column='group_id', related_name='cli_group_id')
    client_birth_place = models.ForeignKey(Loc_District, on_delete=models.CASCADE,
                                           null=True, blank=True, db_column='district_id', related_name='cli_district_id')
    client_monthly_income = models.IntegerField(null=True, blank=True)
    client_annual_income = models.IntegerField(null=True, blank=True)
    client_admit_fee = models.DecimalField(
        null=True, blank=True, max_digits=22, decimal_places=2, default=0.00)
    client_admit_fee_batch = models.IntegerField(null=True, blank=True)
    client_comments = models.CharField(max_length=300, null=True, blank=True)
    app_user_id = models.CharField(max_length=20, null=False)
    app_data_time = models.DateTimeField(auto_now_add=True)
    # POS (Oracle CLIENTS form) fields
    client_center_serial = models.CharField(max_length=6, null=True, blank=True)   # CLIENT_WISE_CLENT_CODE
    client_mobile = models.CharField(max_length=20, null=True, blank=True)
    client_occupation = models.CharField(max_length=100, null=True, blank=True)
    client_occupation_address = models.CharField(max_length=200, null=True, blank=True)
    client_nationality = models.CharField(max_length=50, null=True, blank=True, default="Bangladeshi")
    client_entered_by = models.CharField(max_length=20, null=True, blank=True)    # ERP employee

    def __str__(self):
        return f"{self.client_name} ({self.client_id})"

    @property
    def customer_code(self):
        """as printed on the Oracle reports: center code + serial in the center + customer id"""
        return f"{self.center_code or ''}{self.client_center_serial or ''}{self.client_id}"


class Products_Inventory_Hist(models.Model):
    branch_code = models.IntegerField(blank=True)
    product_id = models.CharField(max_length=20, null=False, blank=True)
    inv_balance_date = models.DateField(null=True, blank=True)
    product_total_stock = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    total_order_quantity = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    product_total_sales = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    total_stock_return = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    total_sales_return = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    product_total_damage = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    packet_in_quantity = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    packet_out_quantity = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    product_available_stock = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    product_store_balance = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    product_purchase_rate = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    total_purchase_amount = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    total_purchase_expences = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    total_purchase_balance = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    total_sales_amount = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    total_sales_balance = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    stock_return_amount = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    sales_return_amount = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    total_damage_amount = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    cost_of_good_sold = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    cost_of_good_sold_balance = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    total_discount_receive = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    total_discount_pay = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00)
    packet_in_amount = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    packet_out_amount = models.DecimalField(
        max_digits=22, decimal_places=2, default=0.00, null=True, blank=True)
    app_user_id = models.CharField(max_length=20, null=False)
    app_data_time = models.DateTimeField(auto_now_add=True)


from core.audit import add_audit_fields  # noqa: E402
add_audit_fields(__name__)
