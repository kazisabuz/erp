"""python manage.py setup_pos_accounts

Makes the ledgers the POS posts to (product sales, cost of goods sold, customer deposits ...) when they are missing
from the chart of accounts, and checks the client types the POS opens party accounts with (CLIENT_ENTRY for
customers, SUPPLIER_ENTRY for suppliers). Safe to run again. Change the ledgers in Administration > Settings >
Accounts Settings > POS ledgers.
"""
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Make the POS ledgers that are missing and check the accounts setup the POS needs"

    def handle(self, *args, **opts):
        from finance.models import Application_Settings, Client_Account_Mapping, Client_Type

        from django.db import connection

        from pos import accounting as A
        from django.core.management import call_command as _cc
        _cc("install_finance_sql", stdout=self.stdout)     # the accounts SQL functions (fixes included)
        _cc("install_pos_sql", stdout=self.stdout)         # the POS report functions (party statements)
        # company / software names now live in the database: take them once from .env when not saved yet
        import os

        from core import site_settings as SS
        from core.models import AppSetting
        for key, env_name in (("COMPANY_NAME", "COMPANY_NAME"), ("APP_TITLE", "APPLICATION_TITLE"),
                              ("APP_SHORT_TITLE", "APPLICATION_SHORT_TITLE")):
            val = (os.environ.get(env_name) or "").strip()
            if val and not AppSetting.objects.filter(key=key).exists():
                SS.save(key, val)
                self.stdout.write(f"  {key} = {val} (from .env, now kept in the database)")
        # older POS vouchers were saved without the other side's ledger (contra): fill it from the voucher's pair
        with connection.cursor() as c:
            c.execute("""
                WITH r AS (
                  SELECT id, branch_code, transaction_date, batch_number, tran_gl_code, tran_debit_credit,
                         ROW_NUMBER() OVER (PARTITION BY branch_code, transaction_date, batch_number ORDER BY id) - 1 AS rn
                    FROM finance_transaction_details
                   WHERE tran_type LIKE 'POS%%'
                     AND batch_number IN (SELECT batch_number FROM finance_transaction_details
                                           WHERE tran_type LIKE 'POS%%' AND COALESCE(contra_gl_code, '0') = '0'))
                UPDATE finance_transaction_details d SET contra_gl_code = p.tran_gl_code
                  FROM r me JOIN r p ON p.branch_code = me.branch_code AND p.transaction_date = me.transaction_date
                                    AND p.batch_number = me.batch_number AND p.rn = (me.rn # 1)
                                    AND p.tran_debit_credit <> me.tran_debit_credit
                 WHERE d.id = me.id AND COALESCE(d.contra_gl_code, '0') = '0'""")
            if c.rowcount:
                self.stdout.write(f"  other-side ledger filled on {c.rowcount} old POS voucher lines")
        # the accounts posting functions do not fill center_code: give every finance table a default '0'
        with connection.cursor() as c:
            c.execute("""SELECT table_name FROM information_schema.columns
                         WHERE table_schema = current_schema() AND table_name LIKE 'finance%%'
                           AND column_name = 'center_code' AND is_nullable = 'NO' AND column_default IS NULL""")
            for (tbl,) in c.fetchall():
                c.execute(f'ALTER TABLE "{tbl}" ALTER COLUMN center_code SET DEFAULT \'0\'')
                self.stdout.write(f"  center_code default '0' set on {tbl}")
        for line in A.ensure_ledgers():
            self.stdout.write("  " + line)
        # one branch list (Branch Entry = accounts branches, same codes): core/branch.py
        from django.core.management import call_command

        from core import branch as B
        for line in B.renumber(apply=True):            # old numbers 1, 2 ... -> 101, 102 ... everywhere
            self.stdout.write("  branch code " + line)
        for code, name, br in B.ensure_all_branches():
            self.stdout.write(f"  branch {code} {name}" + ("" if str(br) == str(code) else f" (accounts branch {br})"))
        call_command("move_vouchers_to_branches", apply=True, stdout=self.stdout)   # old vouchers to their branch
        if not Application_Settings.objects.exists():
            self.stdout.write(self.style.WARNING("Accounts Settings (main ledgers, cash ledger) are not saved yet: "
                                                 "Administration > Settings > Accounts Settings."))
        for screen, what in (("CLIENT_ENTRY", "customers"), ("SUPPLIER_ENTRY", "suppliers")):
            types = list(Client_Type.objects.filter(transaction_screen=screen, is_active=True))
            if not types:
                self.stdout.write(self.style.WARNING(
                    f"No client type with screen {screen}: the {what} get no accounts "
                    "(Administration > Setup > Accounts > Client Types)."))
            elif not Client_Account_Mapping.objects.filter(client_type_code__in=types).exists():
                self.stdout.write(self.style.WARNING(
                    f"Client type {types[0].client_type_code} ({what}) has no account type in Client Account Mapping."))
        self.stdout.write(self.style.SUCCESS("POS accounts checked."))
