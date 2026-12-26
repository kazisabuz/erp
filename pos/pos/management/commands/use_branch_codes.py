"""Old center numbers (1, 2 ...) become branch codes (101, 102 ...) in every table, so a branch has one code
everywhere (entries, customers, employees and the accounts).

    python manage.py use_branch_codes            # shows what would change
    python manage.py use_branch_codes --apply    # changes it
"""
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Give old center numbers their branch code"

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **opts):
        from core import branch as B
        lines = B.renumber(apply=opts["apply"])
        for line in lines or ["Nothing to change: every branch already uses its branch code."]:
            self.stdout.write("  " + line)
        if lines and not opts["apply"]:
            self.stdout.write("Run again with --apply to change them (take a database backup first).")
