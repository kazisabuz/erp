"""Dashboard, 'coming soon' and the POS users page (users, passwords, employee, roles)."""
import datetime

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render

from core import rights as R

User = get_user_model()


@login_required
def dashboard(request):
    from hr.models import Employee, Supplier
    from pos.models import EmiReceive, Invoice
    today = datetime.date.today()
    stats = {"emps": Employee.objects.filter(active="Y").count(), "supps": Supplier.objects.filter(active="Y").count()}
    try:
        from sales.models import Clients
        from core.branch import scope            # a normal user: only their branch
        stats["clients"] = scope(Clients.objects.filter(client_id__startswith="C")).count()
        sales = scope(Invoice.objects.filter(tran_type="SL", invoice_date=today))
        stats["sales_today"] = sales.aggregate(s=Sum("net_amount"))["s"] or 0
        stats["sales_count"] = sales.count()
        stats["emi_today"] = scope(EmiReceive.objects.filter(entry_date=today)).aggregate(s=Sum("amount"))["s"] or 0
        stats["emi_due"] = scope(Invoice.objects.filter(tran_type="SL", payment_status="I")).aggregate(s=Sum("total_due"))["s"] or 0
    except Exception:                   # tables not made yet (before migrate)
        pass
    return render(request, "dashboard.html", stats)


@login_required
def coming_soon(request):
    return render(request, "coming_soon.html", {"title": request.GET.get("t", "Coming soon"), "oracle": request.GET.get("f", "")})


def employee_labels():
    """{POS user id: 'Name (Employee ID)'} of users linked to an employee"""
    from hr.models import Employee, label
    return {e.user_id: label(e) for e in Employee.objects.exclude(user=None)}


def user_centers():
    """{POS user id: 'Center name (code)'}: the center of the user's employee"""
    from hr.models import Employee
    from pos.models import Center
    names = dict(Center.objects.values_list("center_code", "center_name"))
    return {u: (f"{names.get(c, '')} ({c})" if c else "") for u, c in
            Employee.objects.exclude(user=None).values_list("user_id", "center_code")}


def _can_manage(user):
    return user.is_superuser or R.checking(user) or user.has_perm("auth.change_user")


@login_required
def users(request):
    """POS users: user name + password, the employee they are, their roles"""
    if not _can_manage(request.user):
        messages.error(request, "You have no right to manage users.")
        return redirect("dashboard")
    q = request.GET.get("q", "").strip()
    qs = User.objects.prefetch_related("groups").order_by("username")
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(employee__ename__icontains=q))
    page = Paginator(qs, 40).get_page(request.GET.get("page"))
    labels = employee_labels()
    centers = user_centers()
    rows = [{"u": u, "emp": labels.get(u.pk, ""), "center": centers.get(u.pk, ""),
             "groups": ", ".join(g.name for g in u.groups.all()),
             "nopass": not u.has_usable_password()} for u in page.object_list]
    return render(request, "users/users.html", {"rows": rows, "page": page, "q": q})


@login_required
def user_edit(request, pk=None):
    """new user / change a user: user name, password (set or change), employee, active, roles"""
    from hr.models import Employee, label
    if not _can_manage(request.user):
        messages.error(request, "You have no right to manage users.")
        return redirect("dashboard")
    u = get_object_or_404(User, pk=pk) if pk else None
    errors = []
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        pw1, pw2 = request.POST.get("password1", ""), request.POST.get("password2", "")
        emp_id = request.POST.get("employee", "").strip()
        if not username:
            errors.append("Give the user name.")
        elif User.objects.filter(username__iexact=username).exclude(pk=u.pk if u else None).exists():
            errors.append(f"User name {username} is already used.")
        if u is None and not pw1:
            errors.append("Give a password for the new user.")
        if pw1 or pw2:
            if pw1 != pw2:
                errors.append("The two passwords are not the same.")
            else:
                try:
                    validate_password(pw1, user=u)
                except ValidationError as e:
                    errors += list(e.messages)
        emp = Employee.objects.filter(emp_id=emp_id).first() if emp_id else None
        if emp and emp.user_id and (u is None or emp.user_id != u.pk):
            errors.append(f"{label(emp)} is already the employee of user {emp.user.username}.")
        if u is not None and u.pk == request.user.pk and request.POST.get("is_active") != "1":
            errors.append("You can not block yourself.")
        if not errors:
            with transaction.atomic():
                u = u or User(username=username)
                u.username = username
                u.first_name = (emp.ename if emp else request.POST.get("full_name", "").strip())[:150]
                u.email = request.POST.get("email", "").strip()[:254]
                u.is_active = request.POST.get("is_active") == "1"
                if request.user.is_superuser:
                    u.is_superuser = u.is_staff = request.POST.get("is_superuser") == "1"
                if pw1:
                    u.set_password(pw1)
                u.save()
                u.groups.set(Group.objects.filter(pk__in=request.POST.getlist("groups")))
                Employee.objects.filter(user=u).exclude(pk=emp.pk if emp else None).update(user=None)
                if emp:
                    Employee.objects.filter(pk=emp.pk).update(user=u)
            messages.success(request, f"User {u.username} saved.")
            return redirect("users")
    cur = Employee.objects.filter(user=u).first() if u else None
    from pos.models import Center
    cnames = dict(Center.objects.values_list("center_code", "center_name"))
    emps = [(str(e.emp_id), label(e), f"{cnames.get(e.center_code, '')} ({e.center_code})" if e.center_code else "")
            for e in Employee.objects.filter(Q(active="Y") & (Q(user=None) | Q(user=u) if u else Q(user=None)))]
    return render(request, "users/user_edit.html", {
        "u": u, "errors": errors, "emps": emps, "post": request.POST if request.method == "POST" else None,
        "cur_emp": str(cur.emp_id) if cur else "", "groups": Group.objects.order_by("name"),
        "mine": set(u.groups.values_list("pk", flat=True)) if u else set(),
        "can_super": request.user.is_superuser})


@login_required
def switch_branch(request):
    """administrator: look at / enter for one branch (center), or all branches"""
    from django.http import HttpResponseForbidden
    from django.utils.http import url_has_allowed_host_and_scheme

    from core import branch as B
    if request.method != "POST":
        return redirect("dashboard")
    if not B.is_admin(request.user):
        return HttpResponseForbidden("Only an administrator can change the branch.")
    code = request.POST.get("center", "").strip()
    if code and code not in dict(B.branch_choices(request)):
        code = ""
    request.session["pos_center"] = code
    request.session.pop("branch_code", None)          # the accounts pages follow the branch
    nxt = request.POST.get("next") or "/"
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        nxt = "/"
    return redirect(nxt)
