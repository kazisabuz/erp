"""Login with the ERP's users and passwords.

ErpBackend checks the user name and password against the ERP's auth_user (read only). On success it keeps a
local copy of the user in the POS database (no password, only name / email / active / superuser) so that
sessions, roles and rights work here; core.ErpLink remembers the ERP user and the employee.
A user made with "manage.py createsuperuser" in the POS (local password) still logs in through ModelBackend,
e.g. while the ERP database cannot be reached.
ErpUserCheckMiddleware signs a user out here when the ERP blocks or deletes them (checked every 10 minutes);
such a user is blocked in the POS too and must be allowed again in POS > Users after the ERP allows them.
"""
import logging
import time

from django.contrib.auth import get_user_model, logout
from django.contrib.auth.hashers import check_password
from django.db import connections

log = logging.getLogger(__name__)
CHECK_EVERY = 600          # seconds


def erp_user(username=None, user_id=None):
    """(id, username, password, first_name, last_name, email, is_active, is_superuser) from the ERP, or None"""
    sql = ("SELECT id, username, password, first_name, last_name, email, is_active, is_superuser "
           "FROM auth_user WHERE " + ("username = %s" if username is not None else "id = %s"))
    with connections["erp"].cursor() as c:
        c.execute(sql, [username if username is not None else user_id])
        return c.fetchone()


def erp_employee_id(erp_user_id, username):
    """the ERP employee of a user: ERP Users link, else user name = Employee ID / card no"""
    from .models import Employee, UserEmployee
    link = UserEmployee.objects.filter(user_id=erp_user_id).values_list("emp_id", flat=True).first()
    if link:
        return link
    from django.db.models import Q
    return Employee.objects.filter(Q(emp_display_id__iexact=username) | Q(barcode_no=username)) \
        .values_list("emp_id", flat=True).first()


class ErpBackend:
    def authenticate(self, request, username=None, password=None, **kw):
        if not username or not password:
            return None
        try:
            row = erp_user(username=username)
        except Exception as e:                  # ERP database down: let the local login try
            log.warning("ERP login check failed: %s", e)
            return None
        if not row:
            return None
        uid, uname, encoded, first, last, email, active, superuser = row
        if not active or not check_password(password, encoded):
            return None
        return self._mirror(uid, uname, first, last, email, superuser)

    def _mirror(self, uid, uname, first, last, email, superuser):
        from core.models import ErpLink
        User = get_user_model()
        user = User.objects.filter(username=uname).first()
        if user is None:                         # first POS login: a local copy without password
            user = User(username=uname, is_active=True)
            user.set_unusable_password()
        elif not user.is_active:
            return None                          # blocked in the POS (Users > May use the POS)
        user.first_name, user.last_name, user.email = (first or "")[:150], (last or "")[:150], email or ""
        user.is_superuser = user.is_staff = bool(superuser)     # ERP superusers are POS superusers
        user.save()
        try:
            emp = erp_employee_id(uid, uname)
        except Exception:
            emp = None
        ErpLink.objects.update_or_create(user=user, defaults={"erp_user_id": uid, "emp_id": emp})
        return user

    def get_user(self, user_id):
        User = get_user_model()
        try:
            return User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None


class ErpUserCheckMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            last = request.session.get("erp_checked", 0)
            if time.time() - last > CHECK_EVERY:
                if not self._still_ok(user):
                    logout(request)
                else:
                    request.session["erp_checked"] = time.time()
        return self.get_response(request)

    @staticmethod
    def _still_ok(user):
        from core.models import ErpLink
        link = ErpLink.objects.filter(user=user).first()
        if link is None:
            return True                         # a local POS user
        try:
            row = erp_user(user_id=link.erp_user_id)
        except Exception:
            return True                         # ERP down: keep working
        ok = bool(row and row[6] and row[1] == user.username)
        if not ok and user.is_active:
            user.is_active = False
            user.save(update_fields=["is_active"])
        return ok
