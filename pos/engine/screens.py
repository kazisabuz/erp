"""
Generic Oracle-Forms-style screens.

Most remaining input screens of sms_menu2.mmb are "a master block + detail blocks" or "a grid of rows".
Instead of a hand-written view + form + template for every screen, each one is described once in
pos/screen_defs.py (or another app's screen_defs.py) with a Screen(...) and served by engine/screen_views.py.

Three kinds:
  mode="master"  one record of `model` + detail blocks (Child) linked by a key value
  mode="grid"    an editable list of rows (PI Audit, L/C Audit, PI Status)
  mode="group"   rows of one table that share header values (Challan Entry: LC_DEL rows of one challan)

Details are linked by VALUE, not only by Django FK, because many Oracle detail tables have no
foreign key (e.g. MCN_BK_DTL.TRAN_MST_MST_ID -> MCN_BK_MST.TRAN_MST_ID). Child.link is the attribute
on the detail row (for an FK use its attname, e.g. "bill_id"), Child.parent_key the master field it holds.
"""
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Callable, Optional

from django import forms
from django.db import models as dj
from django.db.models import Max

DATE = forms.DateInput(attrs={"autocomplete": "off"}, format="%Y-%m-%d")   # flatpickr date picker

# --------------------------------------------------------------------------- LOVs (lists of values)
# Employees and suppliers: hr/models.py. POS lists are added by pos/screen_defs.py:
#   LOVS["item"] = lambda: [(str(i.pk), f"{i.name} ({i.code})") for i in Item.objects.order_by("name")]


def _hrm_employees():
    """employees (Administration > Setup > POS > Employees Entry), active ones"""
    from hr.models import Employee
    return Employee.objects.filter(active="Y").order_by("ename").values_list("emp_id", "ename", "emp_display_id", "barcode_no")


def _lov_employee():
    """Name (Employee ID)"""
    return [(str(i), f"{(n or '').strip()} ({d or b or i})") for i, n, d, b in _hrm_employees()]


def _lov_employee_name():
    names = sorted({(n or "").strip() for _, n, _, _ in _hrm_employees()} - {""})
    return [(n, n) for n in names]


def _lov_supplier():
    """suppliers (Administration > Setup > POS > Supplier Entry Form), active ones"""
    from hr.models import Supplier
    return [(str(s.st_supplier_id), f"{(s.supp_name or '').strip()} ({s.st_supplier_id})")
            for s in Supplier.objects.filter(active="Y").order_by("supp_name")]


LOVS = {"employee": _lov_employee, "employee_name": _lov_employee_name, "supplier": _lov_supplier}

# FK target model -> LOV, so ForeignKey fields get the same "Name (code)" lists
FK_LOV = {}
CURRENCIES = ["TAKA", "USD"]


# item lists that belong to a group list: LOV -> (group LOV, fn() -> {item value: group value}).
# A row (or form) that has both fields shows only the items of the chosen group (see initLov in base.html).
LOV_PARENT = {}


class GroupSelect(forms.Select):
    """<select> whose options carry data-group, so the item list can follow the group field."""
    def __init__(self, groups, parent, attrs=None, choices=()):
        super().__init__(attrs, choices)
        self.groups, self.attrs["data-parent"] = groups, parent

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        o = super().create_option(name, value, label, selected, index, subindex, attrs)
        g = self.groups.get(str(value))
        if g not in (None, ""):
            o["attrs"]["data-group"] = g
        return o


def _link_groups(form, lovs):
    """Item field + its group field on the same form/row: the item list follows the group."""
    by_kind = {k: n for n, k in lovs.items() if n in form.fields}
    for name, kind in lovs.items():
        if name not in form.fields or kind not in LOV_PARENT:
            continue
        parent_kind, groups = LOV_PARENT[kind]
        parent = by_kind.get(parent_kind) or (parent_kind if parent_kind in form.fields else None)
        if not parent:
            continue
        f = form.fields[name]
        w = GroupSelect(groups(), parent, attrs=dict(f.widget.attrs), choices=f.choices)
        f.widget = w


def lov_choices(kind, current=None):
    out = [("", "")] + list(LOVS[kind]())
    if current not in (None, "") and str(current) not in {str(v) for v, _ in out}:
        out.append((str(current), str(current)))
    return out


# --------------------------------------------------------------------------- screen description

@dataclass
class Child:
    model: type
    prefix: str
    title: str
    parent_key: str                       # field on the master whose value the rows carry
    link: str                             # attribute on the row holding that value (FK attname or plain column)
    fields: list
    labels: dict = field(default_factory=dict)
    lov: dict = field(default_factory=dict)          # field -> LOV name
    choices: dict = field(default_factory=dict)      # field -> list of values or (value, label)
    calc: dict = field(default_factory=dict)         # column -> (label, JS expression using v('field'))
    store: dict = field(default_factory=dict)        # field -> python fn(row) computed on save
    totals: list = field(default_factory=list)       # fields / calc columns summed in the footer
    defaults: dict = field(default_factory=dict)     # field -> value for new rows
    auto_id: Optional[str] = None                    # id column given MAX+1 on new rows
    drill: Optional[str] = None                      # screen key that opens one row (next level)
    extra: int = 1
    required: list = field(default_factory=list)     # a row with any value must have these
    order: list = field(default_factory=list)
    note: str = ""
    on_save: Optional[Callable] = None               # fn(row) after a row is saved
    on_delete: Optional[Callable] = None             # fn(row) before a row is deleted
    # live conversions while typing (Oracle KEY-NEXT-ITEM :LBS_QTY := ROUND(:KG_QTY*2.2046,3)):
    # [(from field, to field, "*" or "/", factor, decimals)]
    convert: list = field(default_factory=list)
    readonly: bool = False                           # lines are shown, not changed (e.g. approval screens)
    display: list = field(default_factory=list)      # columns shown but not changed (the rest stay editable)
    hide: list = field(default_factory=list)         # kept on the line but not shown (Oracle items not on a canvas)
    # a value picked on a line brings other values of the same line (Oracle POST-CHANGE on a detail item, e.g.
    # product -> rate, stock): field -> fn(value, request) -> {field: value, "info": text}
    fill: dict = field(default_factory=dict)
    # barcode scan box above the lines: fn(code, request) -> {"key": field matched to find the line, "inc": field
    # raised by 1 when the line is already there, "row": {field: value or [value, label]}, "info": text}
    scan: Optional[Callable] = None
    scan_label: str = "Scan barcode"

    @property
    def convert_json(self):
        import json
        return json.dumps([{"f": a, "t": b, "op": op, "k": k, "d": d} for a, b, op, k, d in self.convert])


@dataclass
class Screen:
    key: str
    title: str
    oracle: str
    model: type
    mode: str = "master"
    fields: list = field(default_factory=list)       # editable master fields (master) / row fields (grid, group)
    labels: dict = field(default_factory=dict)
    lov: dict = field(default_factory=dict)
    choices: dict = field(default_factory=dict)
    required: list = field(default_factory=list)
    readonly: list = field(default_factory=list)     # (label, fn(obj)) shown as display fields
    key_field: Optional[str] = None                  # generated number shown read-only (e.g. INV_CODE)
    key_label: str = ""
    new_key: Optional[Callable] = None               # fn(obj) -> value; default MAX(key_field)+1
    numbers: dict = field(default_factory=dict)      # field -> fn(obj) generated on insert (e.g. invoice no)
    children: list = field(default_factory=list)
    list_columns: list = field(default_factory=list) # (label, "field__path" or fn(obj))
    search: list = field(default_factory=list)       # lookups for the list search box
    order: list = field(default_factory=list)
    calc: dict = field(default_factory=dict)         # master display -> (label, JS expression using m('field'))
    store: dict = field(default_factory=dict)        # master field -> fn(obj) computed on save
    fill: dict = field(default_factory=dict)         # master field -> fn(value, request) -> {"master":{}, "children":{}}
    clean: Optional[Callable] = None                 # fn(form, formsets, obj) -> list of error texts (blocks the save)
    warn: Optional[Callable] = None                  # fn(form, formsets, obj) -> list of warnings (ABC_MESSAGE without RAISE)
    after_save: Optional[Callable] = None            # fn(obj, request, is_new)
    # buttons of a saved record (Oracle WHEN-BUTTON-PRESSED): [(name, label, icon, confirm text, fn(obj, request) -> message)]
    actions: list = field(default_factory=list)
    after_delete: Optional[Callable] = None          # fn(obj) before the record is deleted
    initial: Optional[Callable] = None               # fn(request) -> initial values of a new record
    group_fields: list = field(default_factory=list) # group mode: header fields shared by the rows
    group_keys: list = field(default_factory=list)   # group mode: header fields that identify the group
    line_required: list = field(default_factory=list)
    line_calc: dict = field(default_factory=dict)
    line_totals: list = field(default_factory=list)
    line_store: dict = field(default_factory=dict)
    group_defaults: Optional[Callable] = None        # group mode: fn() -> initial header values for a new group

    def group_initial(self):
        return self.group_defaults() if self.group_defaults else {}
    grid_filters: list = field(default_factory=list) # grid mode: (name, label, lookup, kind)
    grid_extra: int = 0
    grid_readonly: list = field(default_factory=list)  # grid mode: (label, fn(obj)) columns
    parent: Optional[tuple] = None                   # (screen key, parent key field, this model's link field)
    columns: int = 2
    note: str = ""
    menu_new: bool = True
    # modern card layout (master screens): [{"title", "icon", "help", "fields": [(field, width 1..12), ...]}]
    layout: list = field(default_factory=list)
    icon: str = ""                                   # Font Awesome class for the page header
    summary: Optional[Callable] = None               # fn(obj) -> [(label, value)] for the side panel
    group: str = ""                                  # breadcrumb, e.g. "Master Data"
    heading: Optional[Callable] = None               # fn(obj) -> page title of a saved record
    delete_children: bool = False                    # True: delete rows with the master; False: Oracle rule
    display: list = field(default_factory=list)      # fields shown read-only (Oracle display items), filled on save
    key_hidden: bool = False                         # the key is an internal id (Oracle kept it hidden)
    badge: str = ""                                  # field shown as the record's number in the header
    badge_label: str = ""
    base_filter: dict = field(default_factory=dict)  # rows of this screen only (e.g. {"tran_type": "RC"}); set on insert
    list_q: Any = None                               # extra condition (a Q) for the records this screen works on
    app: str = "pos"                                 # breadcrumb module
    sections: list = field(default_factory=list)     # [(title, [fields])]: master fields in cards (HRM layout)
    blank_open: bool = False                         # entry screen: opens empty; saved records only by Find / search
    # links of a saved record in the header (e.g. Print invoice): [(label, icon, fn(obj) -> url[, new tab])]
    links: list = field(default_factory=list)
    script: str = ""                                 # a template with this screen's own page script (e.g. EMI plan fill)
    # a list that follows another field of the form: field -> (parent field, fn(form) -> (queryset or None,
    # {option value: parent value})). Picking the parent shows only its options (e.g. the client's sales).
    follow: dict = field(default_factory=dict)

    def queryset(self):
        qs = self.model.objects.filter(**self.base_filter) if self.base_filter else self.model.objects.all()
        qs = qs.filter(self.list_q() if callable(self.list_q) else self.list_q) if self.list_q is not None else qs
        return SCOPE(qs) if SCOPE else qs

    @property
    def list_url_name(self):
        return "engine:screen_list"


REGISTRY = {}
# fn(queryset) -> the records the logged-in user may see (set by the project, e.g. branch-wise: core/branch.py)
SCOPE = None


AUDIT_FIELDS = ("created_on", "created_by", "ip_address")      # core/audit.py: filled on save, never on a form


def _no_audit(names):
    return [n for n in names if not (isinstance(n, str) and n in AUDIT_FIELDS)]


def register(*screens):
    for s in screens:
        # a screen never shows the audit columns as input fields (they are not editable)
        s.fields, s.group_fields, s.required = _no_audit(s.fields), _no_audit(s.group_fields), _no_audit(s.required)
        for c in s.children:
            c.fields, c.required = _no_audit(c.fields), _no_audit(c.required)
        REGISTRY[s.key] = s
    return screens


def get(key):
    return REGISTRY.get(key)


# --------------------------------------------------------------------------- forms

def _style(f, name, lov=None):
    w = f.widget
    if isinstance(w, (forms.Select, forms.SelectMultiple)):
        w.attrs.setdefault("class", "custom-select custom-select-sm")
    elif isinstance(w, forms.CheckboxInput):
        w.attrs.setdefault("class", "")
    else:
        w.attrs.setdefault("class", "form-control form-control-sm")
    w.attrs["class"] += f" f-{name}"
    if isinstance(f, (forms.DecimalField, forms.IntegerField, forms.FloatField)):
        w.attrs["class"] += " text-right"
        w.attrs.setdefault("step", "any")
    if isinstance(f, forms.DateField):
        w.attrs["class"] += " datefield"
        w.attrs["autocomplete"] = "off"
    if lov:
        w.attrs["data-lov"] = "1"


def _choice_field(form, name, label, required, choices):
    """A list field. On a number column an empty choice is saved as NULL (not '') and the value as a number."""
    try:
        mf = form._meta.model._meta.get_field(name)
    except Exception:
        mf = None

    def to_int(v):
        return int(Decimal(str(v)))

    if isinstance(mf, (dj.IntegerField, dj.BigIntegerField, dj.SmallIntegerField)) and not mf.is_relation:
        return forms.TypedChoiceField(label=label, required=required, choices=choices, coerce=to_int, empty_value=None)
    if isinstance(mf, (dj.DecimalField, dj.FloatField)):
        return forms.TypedChoiceField(label=label, required=required, choices=choices,
                                      coerce=lambda v: Decimal(str(v)), empty_value=None)
    return forms.ChoiceField(label=label, required=required, choices=choices)


def _num_key(v):
    """3.000000 / 3 / '3' -> '3' so a saved number finds its option in the list."""
    try:
        d = Decimal(str(v))
        return str(int(d)) if d == d.to_integral_value() else str(d)
    except Exception:
        return v


def _apply(form, spec_lov, spec_choices, labels, required, instance=None):
    for name, f in list(form.fields.items()):
        current = getattr(instance, name, None) if instance is not None else None
        if name in labels:
            f.label = labels[name]
        lov = spec_lov.get(name)
        if lov:
            if isinstance(current, (Decimal, int)) and not isinstance(current, bool):
                current = _num_key(current)
                if instance is not None and getattr(instance, name, None) is not None:
                    form.initial[name] = current
            form.fields[name] = f = _choice_field(form, name, f.label, f.required, lov_choices(lov, current))
        elif name in spec_choices:
            vals = [(c, c) if not isinstance(c, (tuple, list)) else tuple(c) for c in spec_choices[name]]
            vals = [("", "")] + [v for v in vals if v[0] != ""]
            if current not in (None, "") and str(current) not in {str(v) for v, _ in vals}:
                vals.append((str(current), str(current)))
            form.fields[name] = f = _choice_field(form, name, f.label, f.required, vals)
        elif isinstance(f, forms.ModelChoiceField):
            tgt = f.queryset.model.__name__
            if tgt in FK_LOV:
                lov = FK_LOV[tgt]
                rel = form._meta.model._meta.get_field(name)
                to = rel.target_field.attname
                labels_map = dict(LOVS[lov]())          # built once per form, not once per option
                f.label_from_instance = lambda o, m=labels_map, t=to: m.get(getattr(o, t), str(o))
                order = {"buyer": "buyer_name", "bank": "bank_name", "count": "count_name", "employee": "emp_name"}[lov]
                f.queryset = f.queryset.order_by(order)
        if name in required:
            f.required = True
        _style(f, name, lov or isinstance(f, forms.ModelChoiceField))
    _link_groups(form, spec_lov)


# Oracle DATE items typed as a time of day (HH:MI) and stored as date + time, e.g. ATTENDANCE.IN_TIME with
# ATTENDANCE_DATE (the forms built IN_TIME from the attendance date and the typed time): model -> {field: date
# field on the same row, or None = a fixed day (shift times)}
TIME_ON = {}


def _time_on_init(form, model, names):
    from django.utils import timezone
    for n, _d in TIME_ON.get(model, {}).items():
        if n in names and n in form.fields:
            old = form.fields[n]
            form.fields[n] = forms.TimeField(required=old.required, label=old.label,
                                             widget=forms.TimeInput(attrs={"type": "time", "class": "form-control"}, format="%H:%M"))
            v = form.initial.get(n)
            if v is not None and hasattr(v, "hour"):
                form.initial[n] = (timezone.localtime(v) if timezone.is_aware(v) else v).time() if hasattr(v, "date") else v


def _time_on_clean(form, model, data):
    import datetime as _dt
    from django.utils import timezone
    for n, dfield in TIME_ON.get(model, {}).items():
        t = data.get(n)
        if not isinstance(t, _dt.time):
            continue
        day = data.get(dfield) if dfield else None
        day = day or (getattr(form.instance, dfield, None) if dfield else None) or (_dt.date(2000, 1, 1) if not dfield else None)
        if day is None:
            form.add_error(dfield, "Give the date first")
            continue
        data[n] = timezone.make_aware(_dt.datetime.combine(day, t))
    return data


def _date_widgets(model, names):
    from django.db import models as m
    out = {}
    for n in names:
        try:
            f = model._meta.get_field(n)
            if isinstance(f, m.DateTimeField):
                if n not in TIME_ON.get(model, {}):
                    out[n] = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")
                continue
            if isinstance(f, m.DateField):
                out[n] = DATE
            elif isinstance(f, m.TimeField):          # shift times (Oracle DATE items shown as hh:mi)
                out[n] = forms.TimeInput(attrs={"type": "time"}, format="%H:%M")
        except Exception:
            pass
    return out


def master_form_class(screen):
    names = screen.fields

    class F(forms.ModelForm):
        class Meta:
            model = screen.model
            fields = names
            widgets = {**_date_widgets(screen.model, names)}

        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            for n in names:
                fld, mf = self.fields.get(n), self._meta.model._meta.get_field(n)
                if fld is None:
                    continue
                if isinstance(fld.widget, forms.Textarea):
                    fld.widget.attrs["rows"] = 2
                elif isinstance(mf, dj.CharField) and (mf.max_length or 0) >= 300 \
                        and n not in screen.lov and n not in screen.choices:
                    fld.widget = forms.Textarea(attrs={"rows": 2})
            _apply(self, screen.lov, screen.choices, screen.labels, screen.required, self.instance)
            for n, (parent, fn) in screen.follow.items():
                fld = self.fields.get(n)
                if fld is None:
                    continue
                qs, groups = fn(self)
                if qs is not None and hasattr(fld, "queryset"):
                    fld.queryset = qs
                fld.widget = GroupSelect(groups, parent, attrs=dict(fld.widget.attrs), choices=fld.choices)
            # a number with a default (down payment, paid now, discount ...) may be left empty: it is then 0
            self._num_defaults = {}
            for n in names:
                fld, mf = self.fields.get(n), self._meta.model._meta.get_field(n)
                if fld is None or n in screen.required or not isinstance(
                        mf, (dj.DecimalField, dj.IntegerField, dj.FloatField)) or not mf.has_default():
                    continue
                fld.required = False
                self._num_defaults[n] = mf.get_default()

            _time_on_init(self, screen.model, names)
            for n in screen.display:              # display item: shown, never typed; the number is given on save
                fld = self.fields.get(n)
                if fld is not None:
                    fld.disabled, fld.required = True, False
                    fld.widget.attrs["class"] = fld.widget.attrs.get("class", "") + " display-field font-weight-bold"
                    fld.widget.attrs["tabindex"] = "-1"
                    fld.widget.attrs["placeholder"] = "Given on save"

        def clean(self):
            data = _time_on_clean(self, screen.model, super().clean())
            for n, d in getattr(self, "_num_defaults", {}).items():
                if n in data and data[n] is None:
                    data[n] = d
            for n, v in list(data.items()):
                fld = self._meta.model._meta.get_field(n) if n in names else None
                if fld is not None and getattr(fld, "max_length", None) and isinstance(v, str) and not fld.is_relation:
                    data[n] = v.strip()
            return data
    F.__name__ = f"{screen.model.__name__}ScreenForm"
    return F


def _row_form_class(model, names, lov, choices, labels):
    class R(forms.ModelForm):
        class Meta:
            pass
        Meta.model = model
        Meta.fields = names
        Meta.widgets = _date_widgets(model, names)

        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            _apply(self, lov, choices, labels, [], self.instance)
            _time_on_init(self, model, names)
            for f in self.fields.values():
                f.required = False

        def clean(self):
            return _time_on_clean(self, model, super().clean())
    return R


def child_formset(child, data=None, parent_value=None, new=False):
    form = _row_form_class(child.model, child.fields, child.lov, child.choices, child.labels)
    qs = child.model.objects.none() if (new or parent_value in (None, "")) \
        else child.model.objects.filter(**{child.link: parent_value}).order_by(*(child.order or ["pk"]))
    # one empty line to start; a record that already has lines shows no empty ones ('Add line' adds more)
    extra = 0 if (data is None and qs.exists()) else (child.extra and 1)
    if child.readonly:
        extra = 0
    FS = forms.modelformset_factory(child.model, form=form, extra=extra, can_delete=not child.readonly)
    fs = FS(data, queryset=qs, prefix=child.prefix)
    for f in [*fs.forms, fs.empty_form]:
        for n in child.hide:                          # not on the Oracle canvas: a hidden input, value kept
            if n in f.fields:
                f.fields[n].widget = forms.HiddenInput(attrs={"class": f"f-{n}"})
        for n, fld in f.fields.items():
            if n in child.hide:
                continue
            if child.readonly or n in child.display:
                fld.disabled, fld.required = True, False
                fld.widget.attrs["tabindex"] = "-1"
                fld.widget.attrs["class"] = fld.widget.attrs.get("class", "") + " display-field"
    return fs


def grid_formset(screen, data=None, queryset=None):
    form = _row_form_class(screen.model, screen.fields, screen.lov, screen.choices, screen.labels)
    FS = forms.modelformset_factory(screen.model, form=form, extra=min(screen.grid_extra, 1), can_delete=bool(screen.grid_extra))
    return FS(data, queryset=queryset, prefix="rows")


def group_forms(screen, data=None, header_initial=None, queryset=None):
    hf = forms.models.fields_for_model(screen.model, fields=screen.group_fields,
                                       widgets=_date_widgets(screen.model, screen.group_fields))
    H = type("GroupHeader", (forms.Form,), dict(hf))
    H._meta = type("Meta", (), {"model": screen.model})       # _apply looks up model fields through _meta
    header = H(data, initial=header_initial or {})             # no prefix: ids are id_<field> like master forms
    _apply(header, screen.lov, screen.choices, screen.labels, screen.required)
    lines = grid_formset_lines(screen, data, queryset)
    return header, lines


def grid_formset_lines(screen, data, queryset):
    form = _row_form_class(screen.model, screen.fields, screen.lov, screen.choices, screen.labels)
    qs = queryset if queryset is not None else screen.model.objects.none()
    extra = 0 if (data is None and qs.exists()) else 1
    FS = forms.modelformset_factory(screen.model, form=form, extra=extra, can_delete=True)
    return FS(data, queryset=qs, prefix="lines")


# --------------------------------------------------------------------------- helpers used by definitions

def next_number(model, fieldname, **filters):
    """NVL(MAX(col),0)+1 (as the Oracle PRE-INSERT triggers did). A text column (codes such as '1001') takes
    the highest number among its values, since MAX on text is not the highest number ('9' > '10')."""
    try:
        kind = model._meta.get_field(fieldname).get_internal_type()
    except Exception:
        kind = ""
    if kind in ("CharField", "TextField"):
        best = 0
        for v in model.objects.filter(**filters).values_list(fieldname, flat=True):
            v = str(v if v is not None else "").strip()
            if v.isdigit():
                best = max(best, int(v))
        return str(best + 1)
    v = model.objects.filter(**filters).aggregate(m=Max(fieldname))["m"]
    try:
        return int(v or 0) + 1
    except (TypeError, ValueError):
        return 1


def next_code(model, fieldname):
    """PRE-INSERT: NVL(MAX(TO_NUMBER(code)),0)+1 for a text code column."""
    best = 0
    for v in model.objects.values_list(fieldname, flat=True):
        v = str(v if v is not None else "").strip()      # text or number columns
        if v.isdigit():
            best = max(best, int(v))
    return str(best + 1)


def dec(v):
    try:
        return Decimal(str(v or 0))
    except Exception:
        return Decimal(0)


def row_has_data(form):
    cd = getattr(form, "cleaned_data", None) or {}
    return any(v not in (None, "", False) for k, v in cd.items() if k not in ("id", "DELETE"))


def resolve(obj, path):
    if callable(path):
        return path(obj)
    cur = obj
    for part in path.split("__"):
        cur = getattr(cur, part, None) if cur is not None else None
    return cur
