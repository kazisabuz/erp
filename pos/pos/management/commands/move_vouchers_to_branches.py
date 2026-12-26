"""Move the accounts vouchers of POS entries to the branch of their center (after turning on branch-wise books).

Entries saved before had their vouchers under head office (100). This cancels each such voucher and posts it again
under the entry's center branch (100 + center no.). Entries with no center stay at head office.

    python manage.py move_vouchers_to_branches            # shows what would move
    python manage.py move_vouchers_to_branches --apply    # moves them
"""
from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test import RequestFactory


class Command(BaseCommand):
    help = "Post old POS vouchers again under the branch of their center"

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="really move them (without it: only list)")
        parser.add_argument("--user", default="", help="administrator user name the vouchers are posted as")

    def handle(self, *args, **opts):
        from core import branch as B
        from pos import accounting as A
        from pos import models as M

        User = get_user_model()
        admin = (User.objects.filter(username=opts["user"], is_superuser=True).first() if opts["user"]
                 else User.objects.filter(is_superuser=True, is_active=True).order_by("pk").first())
        if admin is None:
            raise CommandError("No administrator user found (give --user).")
        req = RequestFactory().get("/")
        req.user = admin
        req.session = SessionStore()
        B.ensure_all_branches(admin.username[:20])

        kinds = [
            (M.Invoice.objects.exclude(tran_type="AP"), A.post_invoice, "invoice_no"),
            (M.EmiReceive.objects.all(), A.post_emi_receive, "pk"),
            (M.Deposit.objects.filter(source="DEP"), A.post_deposit, "pk"),
            (M.CashTran.objects.all(), A.post_cash_tran, "tran_no"),
            (M.SalaryAdvance.objects.all(), A.post_salary_advance, "adv_no"),
            (M.SalarySheet.objects.all(), A.post_salary, "sheet_no"),
        ]
        moved = left = 0
        for qs, fn, label in kinds:
            for obj in qs.exclude(voucher_batch=None).exclude(center_code="").order_by("pk"):
                want = B.branch_code(obj.center_code)
                have = A.voucher_branch(obj)
                if have == want:
                    continue
                name = f"{obj._meta.verbose_name} {getattr(obj, label)} (center {obj.center_code})"
                if not opts["apply"]:
                    self.stdout.write(f"  would move {name}: branch {have} -> {want}")
                    left += 1
                    continue
                try:
                    with transaction.atomic():
                        fn(req, obj)
                    moved += 1
                    self.stdout.write(f"  moved {name}: branch {have} -> {want}")
                except Exception as e:
                    left += 1
                    self.stdout.write(self.style.WARNING(f"  not moved {name}: {e}"))
        if opts["apply"]:
            self.stdout.write(self.style.SUCCESS(f"{moved} voucher(s) moved, {left} not moved."))
        else:
            self.stdout.write(f"{left} voucher(s) to move. Run again with --apply to move them.")
