"""Install (or update) the POS report functions in PostgreSQL: pos/sql/pos_functions.sql"""
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Install the POS PostgreSQL report functions"

    def handle(self, *args, **opts):
        from pos.reports import install_sql
        install_sql()
        self.stdout.write("  POS report functions installed (customer and supplier statements).")
