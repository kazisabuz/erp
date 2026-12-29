"""Open every page of the project as an administrator and list the ones that fail.

    python manage.py check_pages            # every menu item, every entry page (list / new / last record), every report
    python manage.py check_pages --run      # reports are also run (with their default dates)

Only pages are opened (GET): nothing is saved, changed or deleted. Run it after each update; a page that gives an
error shows its address and the error, so it can be fixed before users meet it.
"""
import traceback

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.test import Client
from django.urls import reverse


class Command(BaseCommand):
    help = "Open every page as an administrator and list the pages that give an error"

    def add_arguments(self, parser):
        parser.add_argument("--run", action="store_true", help="also run every report with its default dates")
        parser.add_argument("--user", help="the administrator to open the pages as (default: the first superuser)")

    def handle(self, *args, **o):
        from django.conf import settings
        User = get_user_model()
        user = User.objects.filter(username=o["user"]).first() if o.get("user") else \
            User.objects.filter(is_superuser=True, is_active=True).order_by("id").first()
        if user is None:
            self.stderr.write("No active superuser found: give one with --user NAME")
            return
        host = (settings.ALLOWED_HOSTS or ["localhost"])[0].replace("*", "localhost").lstrip(".")
        c = Client(raise_request_exception=True, SERVER_NAME=host, HTTP_HOST=host)
        c.force_login(user)
        urls = []                                       # (where it comes from, address)

        # 1. every item of the menus
        from pos_web import menu as MN

        def walk(items, trail):
            for it in items:
                if it.get("children") is not None:
                    walk(it["children"], trail + [it["label"]])
                elif it.get("url") and not it.get("soon"):
                    urls.append((" > ".join(trail + [it["label"]]), it["url"]))
        for tree in (MN.menu_tree(), MN.admin_menu_tree()):
            for sec in tree:
                walk(sec.get("children") or [sec], [sec.get("label", "")])

        # 2. every entry page: its list, a new record, and its latest record
        from engine import screens as S
        for key, s in sorted(S.REGISTRY.items()):
            try:
                if s.mode == "grid":
                    urls.append((f"screen {key} (grid)", reverse("engine:screen_grid", args=[key])))
                    continue
                urls.append((f"screen {key} (list)", reverse("engine:screen_list", args=[key])))
                if getattr(s, "menu_new", True):
                    urls.append((f"screen {key} (new)", reverse("engine:screen_new", args=[key])))
                qs = s.queryset() if callable(getattr(s, "queryset", None)) else s.model.objects.all()
                last = qs.order_by("-pk").first()
                if last is not None:
                    urls.append((f"screen {key} (record {last.pk})", reverse("engine:screen_edit", args=[key, last.pk])))
            except Exception as e:
                urls.append((f"screen {key}: could not list ({e})", None))

        # 3. every report page (opened; with --run also run)
        try:
            from pos import reports as RP
            for key in RP.REPORTS:
                u = reverse("pos:report", args=[key])
                urls.append((f"report {key}", u))
                if o["run"]:
                    urls.append((f"report {key} (run)", u + "?run=1"))
        except Exception as e:
            urls.append((f"reports: could not list ({e})", None))

        seen, ok, bad = set(), 0, []
        for where, url in urls:
            if url is None:
                bad.append((where, "", "could not be listed"))
                continue
            if url in seen:
                continue
            seen.add(url)
            try:
                r = c.get(url)
                if r.status_code >= 400 and r.status_code not in (403,):
                    bad.append((where, url, f"HTTP {r.status_code}"))
                elif r.status_code in (301, 302) and "login" in (r.get("Location") or ""):
                    bad.append((where, url, "sent to the login page (the check user is not signed in there)"))
                else:
                    ok += 1
            except Exception as e:
                tb = traceback.extract_tb(e.__traceback__)
                own = [f for f in tb if "site-packages" not in f.filename]
                at = f"{own[-1].filename.split('pos')[-1]}:{own[-1].lineno}" if own else ""
                bad.append((where, url, f"{type(e).__name__}: {str(e)[:300]} {at}"))
        self.stdout.write(f"{ok} pages open fine, {len(bad)} with errors (of {len(seen)} addresses)")
        for where, url, err in bad:
            self.stdout.write(self.style.ERROR(f"\n  {where}\n    {url}\n    {err}"))
        if not bad:
            self.stdout.write(self.style.SUCCESS("All pages open."))
