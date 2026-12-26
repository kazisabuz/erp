"""python manage.py install_finance_sql [--starter]

Installs the PostgreSQL functions of the accounts (posting, balances, reports: finance/sql/finance_functions.sql)
into the POS database. Run it after `migrate`, and again after an update (CREATE OR REPLACE: safe to repeat).

--starter  also loads the starter setup (finance/sql/finance_starter.sql: chart of accounts, account / client /
           transaction types, cash & bank ledgers, main ledgers) - only when the chart of accounts is empty.
"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


class Command(BaseCommand):
    help = "Install the accounts PostgreSQL functions (and, with --starter, the starter setup)"

    def add_arguments(self, parser):
        parser.add_argument("--starter", action="store_true", help="load the starter chart of accounts / setup")

    def handle(self, *args, **opts):
        if connection.vendor != "postgresql":
            raise CommandError("The accounts functions need PostgreSQL.")
        with connection.cursor() as c:
            c.execute("SELECT to_regclass('finance_general_ledger'), to_regclass('appauth_report_parameter')")
            if None in c.fetchone():
                raise CommandError("Tables missing: run  python manage.py migrate  first.")
        sql = (SQL_DIR / "finance_functions.sql").read_text(encoding="utf-8")
        with transaction.atomic(), connection.cursor() as c:
            c.execute(sql)
            c.execute("SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
                      "WHERE n.nspname = current_schema() AND (p.proname LIKE 'fn_finance%%' OR p.proname LIKE 'fn_run_%%' "
                      "OR p.proname = 'fn_get_inventory_number')")
            n = c.fetchone()[0]
        self.stdout.write(self.style.SUCCESS(f"Accounts functions installed ({n} in the database)."))

        if opts["starter"]:
            with connection.cursor() as c:
                c.execute("SELECT count(*) FROM finance_general_ledger")
                if c.fetchone()[0]:
                    self.stdout.write(self.style.WARNING(
                        "Starter setup skipped: the chart of accounts already has ledgers."))
                    return
            with transaction.atomic(), connection.cursor() as c:
                c.execute((SQL_DIR / "finance_starter.sql").read_text(encoding="utf-8"))
                c.execute("SELECT count(*) FROM finance_general_ledger")
                n = c.fetchone()[0]
            self.stdout.write(self.style.SUCCESS(
                f"Starter setup loaded ({n} ledgers). Check Administration > Settings > Accounts Settings."))
