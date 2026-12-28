"""EMI schedule: the installments of an EMI sale with their due dates (pos_emi_schedule).

build(invoice)    makes the rows again from the sale's plan(s): Daily = every day, Weekly = every 7 days,
                  Monthly = the same day of each month (31 Jan -> 28/29 Feb -> 31 Mar). Then allocate().
allocate(invoice) spreads the installments received (EmiReceive, by date) over the rows in due-date order and
                  sets paid amount, paid date and status (Due / Partly paid / Paid).
"""
import calendar
import datetime
from decimal import Decimal

STEP_DAYS = {"D": 1, "W": 7}


def add_months(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1]))


def nth_date(start, freq, k):
    """due date of installment k (0 = the first) starting at start"""
    if freq == "M":
        return add_months(start, k)
    return start + datetime.timedelta(days=STEP_DAYS.get(freq, 7) * k)


def first_date(sale_date, freq):
    """first installment: one step after the sale date (Oracle: + 7 days weekly, + 30 days monthly)"""
    return nth_date(sale_date, freq, 1)


def returned(invoice):
    """what sales returns against this sale took off it (their value less cash refunded)"""
    from .stock import sales_returned
    return Decimal(sales_returned(invoice.invoice_no) or 0) if getattr(invoice, "invoice_no", None) else Decimal(0)


def financed(invoice):
    """what the installments pay: the sale total less the down payment and less the products returned"""
    return max(Decimal(invoice.net_amount or 0) - Decimal(invoice.total_pay or 0) - returned(invoice), Decimal(0))


def round_up(x, step):
    step = Decimal(step or 1)
    return (Decimal(x) / step).to_integral_value(rounding="ROUND_CEILING") * step


def fill_plans(invoice):
    """a plan line with no installment amount gets one: (sale total - down payment - the other lines' fixed
    amounts) / its installments, rounded up (Sales & Print Settings > EMI); first date and last date filled too"""
    from .sales_settings import emi_defaults
    plans = list(invoice.emi_plans.order_by("plan_no"))
    auto = plans                       # the installment amount is always worked out (a display field)
    if auto:
        fixed = sum(Decimal(p.repay_amount) * int(p.installments or 0) for p in plans if p not in auto)
        n = sum(int(p.installments or 0) for p in auto)
        per = round_up(max(financed(invoice) - fixed, Decimal(0)) / n, emi_defaults()["round"]) if n else Decimal(0)
        for p in auto:
            p.repay_amount = per
    for p in plans:
        p.from_date = p.from_date or first_date(invoice.invoice_date, p.frequency)
        p.expiry_date = nth_date(p.from_date, p.frequency, max(int(p.installments or 1) - 1, 0))
    return plans


def build(invoice):
    from .models import EmiPlan, EmiSchedule
    plans = fill_plans(invoice)
    EmiSchedule.objects.filter(invoice=invoice).delete()
    rows, no = [], 0
    for plan in plans:
        for k in range(int(plan.installments or 0)):
            no += 1
            rows.append(EmiSchedule(invoice=invoice, plan=plan, inst_no=no,
                                    due_date=nth_date(plan.from_date, plan.frequency, k), amount=plan.repay_amount))
    # rounding up leaves the total a little over: the last installment is that much less
    over = sum(Decimal(r.amount) for r in rows) - financed(invoice)
    if rows and Decimal(0) < over < Decimal(rows[-1].amount):
        rows[-1].amount = Decimal(rows[-1].amount) - over
    for p in plans:
        tot = sum(Decimal(r.amount) for r in rows if r.plan is p)
        EmiPlan.objects.filter(pk=p.pk).update(repay_amount=p.repay_amount, from_date=p.from_date,
                                               expiry_date=p.expiry_date, total_repay=tot)
    EmiSchedule.objects.bulk_create(rows)
    allocate(invoice)
    return len(rows)


def revise(invoice):
    """after a sales return: installments already paid stay as they are; what is still to pay (sale total - down
    payment - returns - paid installments) is spread again over the installments not paid yet, rounded up like
    a new plan, the last one taking the rounding. Nothing left to pay: unpaid installments are taken off."""
    from .models import EmiPlan, EmiSchedule
    from .sales_settings import emi_defaults
    allocate(invoice)
    rows = list(EmiSchedule.objects.filter(invoice=invoice).order_by("inst_no"))
    if not rows:
        return 0
    done = [r for r in rows if r.status == "P"]
    open_ = [r for r in rows if r.status != "P"]
    if not open_:
        return 0
    left = financed(invoice) - sum(Decimal(r.amount) for r in done)
    if left <= 0:
        for r in open_:
            if Decimal(r.paid_amount or 0) > 0:
                EmiSchedule.objects.filter(pk=r.pk).update(amount=r.paid_amount)
            else:
                r.delete()
    else:
        per = round_up(left / len(open_), emi_defaults()["round"])
        amounts = [per] * len(open_)
        over = per * len(open_) - left
        i = len(amounts) - 1
        while over > 0 and i >= 0:                 # the last installment(s) take the rounding
            cut = min(over, amounts[i])
            amounts[i] -= cut
            over -= cut
            i -= 1
        for r, a in zip(open_, amounts):
            if a <= 0 and Decimal(r.paid_amount or 0) <= 0:
                r.delete()
            else:
                EmiSchedule.objects.filter(pk=r.pk).update(amount=a)
    allocate(invoice)
    for plan in EmiPlan.objects.filter(invoice=invoice):
        amts = list(EmiSchedule.objects.filter(invoice=invoice, plan=plan).order_by("inst_no").values_list("amount", flat=True))
        later = [a for a in amts[len([r for r in done if r.plan_id == plan.pk]):]]
        EmiPlan.objects.filter(pk=plan.pk).update(total_repay=sum(amts, Decimal(0)), installments=len(amts),
                                                  repay_amount=later[0] if later else plan.repay_amount)
    return len(open_)


def allocate(invoice):
    from .models import EmiReceive, EmiSchedule
    pays = list(EmiReceive.objects.filter(invoice=invoice).order_by("entry_date", "day_serial", "pk")
                .values_list("entry_date", "amount"))
    pi, left, last_date = 0, Decimal(0), None
    for row in EmiSchedule.objects.filter(invoice=invoice).order_by("inst_no"):
        need, got, done_on = Decimal(row.amount), Decimal(0), None
        while got < need:
            if left <= 0:
                if pi >= len(pays):
                    break
                last_date, left = pays[pi][0], Decimal(pays[pi][1] or 0)
                pi += 1
                continue
            take = min(left, need - got)
            got += take
            left -= take
            if got >= need:
                done_on = last_date
        status = "P" if got >= need and need > 0 else ("A" if got > 0 else "D")
        if (row.paid_amount, row.paid_date, row.status) != (got, done_on, status):
            EmiSchedule.objects.filter(pk=row.pk).update(paid_amount=got, paid_date=done_on, status=status)


def due_as_on(invoice_ids=None, ason=None):
    """{invoice id: (installments due by ason not paid, amount due by ason)}"""
    from django.db.models import Count, F, Sum
    from .models import EmiSchedule
    qs = EmiSchedule.objects.filter(due_date__lte=ason or datetime.date.today()).exclude(status="P")
    if invoice_ids is not None:
        qs = qs.filter(invoice_id__in=list(invoice_ids))
    return {i: (n, a or Decimal(0)) for i, n, a in qs.values_list("invoice_id").annotate(
        n=Count("pk"), a=Sum(F("amount") - F("paid_amount"))).values_list("invoice_id", "n", "a")}
