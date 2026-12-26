from django.contrib import admin

from .models import Branch, User_Settings


@admin.register(User_Settings)
class UserSettingsAdmin(admin.ModelAdmin):
    """posting limits and cash ledger of each user (made on the user's first accounts page)"""
    list_display = ("app_user_id", "employee_name", "employee_id", "branch_code", "cash_gl_code",
                    "daily_debit_limit", "daily_credit_limit", "voucher_posting_limit", "back_date_posting")
    search_fields = ("app_user_id", "employee_name", "employee_id")
    fields = ("app_user_id", "employee_name", "employee_id", "branch_code", "cash_gl_code", "daily_debit_limit",
              "daily_credit_limit", "voucher_posting_limit", "back_date_posting", "feature_date_posting", "is_active")
    readonly_fields = ("app_user_id", "employee_name", "employee_id", "branch_code")


admin.site.register(Branch)
