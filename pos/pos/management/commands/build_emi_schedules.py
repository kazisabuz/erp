"""python manage.py build_emi_schedules  - make the EMI schedule of every EMI sale again from its plan(s) and set
the installments received against it (the screens do this by themselves on save; run once after this update)."""
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Make the EMI schedules of all EMI sales from their plans"

    def handle(self, *args, **opts):
        from pos import emi
        from pos.models import Invoice
        n = rows = 0
        for inv in Invoice.objects.filter(tran_type="SL", sales_type="EMI"):
            rows += emi.build(inv)
            n += 1
        self.stdout.write(self.style.SUCCESS(f"{n} EMI sale(s), {rows} installment line(s)."))
