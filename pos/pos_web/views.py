"""Dashboard, 'coming soon', the ERP lists (employees, suppliers) and the POS users page."""
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from core import rights as R
from core.models import ErpLink

User = get_user_model()


@login_required
def dashboard(request):
    ok, err = True, ""
    try:
        from erp.models import Employee, Supplier
        emps, supps = Employee.objects.filter(active="Y").count(), Supplier.objects.count()
    except Exception as e:                 # ERP database not reachable
        ok, err, emps, supps = False, str(e).splitlines()[0][:200], None, None
    return render(request, "dashboard.html", {"erp_ok": ok, "erp_err": err, "emps": emps, "supps": supps})


@login_required
def coming_soon(request):
    return render(request, "coming_soon.html", {"title": request.GET.get("t", "Coming soon"), "oracle": request.GET.get("f", "")})


def _erp_list(request, qs, search, per=50):
    q = request.GET.get("q", "").strip()
    if q:
        cond = Q()
        for f in search:
            cond |= Q(**{f"{f}__icontains": q})
        qs = qs.filter(cond)
    return q, Paginator(qs, per).get_page(request.GET.get("page"))


@login_required
def erp_employees(request):
    """ERP HRM > Employee Information (read only)"""
    from erp.models import Employee, designation_name
    try:
        qs = Employee.objects.all()
        if not request.GET.get("all"):
            qs = qs.filter(active="Y")
        q, page = _erp_list(request, qs, ["ename", "emp_display_id", "barcode_no", "phone1"])
        rows = [{"e": e, "desig": designation_name(e)} for e in page.object_list]
    except Exception as e:
        messages.error(request, f"The ERP database cannot be reached: {str(e).splitlines()[0][:200]}")
        q, page, rows = "", None, []
    return render(request, "erp_list.html", {"kind": "employees", "title": "Employees (from ERP)", "q": q, "page": page,
                                             "rows": rows, "all": request.GET.get("all", "")})


@login_required
def erp_suppliers(request):
    """ERP Master Data > Supplier (read only)"""
    from erp.models import Supplier
    try:
        q, page = _erp_list(request, Supplier.objects.all(), ["supp_name", "supp_phone", "key_person", "supp_email"])
        rows = [{"s": s} for s in page.object_list]
    except Exception as e:
        messages.error(request, f"The ERP database cannot be reached: {str(e).splitlines()[0][:200]}")
        q, page, rows = "", None, []
    return render(request, "erp_list.html", {"kind": "suppliers", "title": "Suppliers (from ERP)", "q": q, "page": page,
                                             "rows": rows})


def employee_labels():
    """{POS user id: 'Name (Employee ID)'} of users linked to an ERP employee"""
    links = dict(ErpLink.objects.exclude(emp_id=None).values_list("user_id", "emp_id"))
    if not links:
        return {}
    try:
        from erp.models import Employee, label
        emps = {e.emp_id: e for e in Employee.objects.filter(emp_id__in=set(links.values()))}
    except Exception:
        return {}
    return {u: label(emps.get(e)) for u, e in links.items() if emps.get(e)}


def _can_manage(user):
    return user.is_superuser or R.checking(user) or user.has_perm("auth.change_user")


@login_required
def users(request):
    """POS users = ERP users who have logged in here (+ local POS superusers). Logins and passwords are made in
    the ERP (Administration > Users); here they get their POS roles."""
    if not _can_manage(request.user):
        messages.error(request, "You have no right to manage users.")
        return redirect("dashboard")
    q = request.GET.get("q", "").strip()
    qs = User.objects.prefetch_related("groups").order_by("username")
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(first_name__icontains=q))
    page = Paginator(qs, 40).get_page(request.GET.get("page"))
    labels = employee_labels()
    erp_ids = set(ErpLink.objects.values_list("user_id", flat=True))
    rows = [{"u": u, "emp": labels.get(u.pk, ""), "erp": u.pk in erp_ids, "groups": ", ".join(g.name for g in u.groups.all())}
            for u in page.object_list]
    return render(request, "users/users.html", {"rows": rows, "page": page, "q": q})


@login_required
def user_roles(request, pk):
    if not _can_manage(request.user):
        messages.error(request, "You have no right to manage users.")
        return redirect("dashboard")
    u = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        u.groups.set(Group.objects.filter(pk__in=request.POST.getlist("groups")))
        if not ErpLink.objects.filter(user=u).exists() or not u.is_superuser:
            u.is_active = request.POST.get("is_active") == "1"
            u.save(update_fields=["is_active"])
        messages.success(request, f"Roles of {u.username} saved.")
        return redirect("users")
    return render(request, "users/user_roles.html", {"u": u, "emp": employee_labels().get(u.pk, ""),
                                                     "erp": ErpLink.objects.filter(user=u).exists(),
                                                     "groups": Group.objects.order_by("name"),
                                                     "mine": set(u.groups.values_list("pk", flat=True))})
