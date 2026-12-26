from django.contrib import admin

# Register your models here.

from finance.models import *

admin.site.register(Application_Settings)
admin.site.register(Accounts_Balance)
admin.site.register(Cash_And_Bank_Ledger)
admin.site.register(Profit_Calculation)