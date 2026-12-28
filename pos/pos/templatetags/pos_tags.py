from django import template

register = template.Library()


@register.filter
def get_item(d, key):
    try:
        return d.get(key)
    except AttributeError:
        return None


@register.simple_tag
def emi_defaults_json():
    """EMI plan defaults for the page script (Sales & Print Settings > EMI)"""
    import json
    from pos.sales_settings import emi_defaults
    from django.utils.safestring import mark_safe
    return mark_safe(json.dumps(emi_defaults()))   # numbers and D/W/M only: safe in a script


@register.simple_tag
def emi_returned(obj):
    """what sales returns took off this sale (EMI plan page script)"""
    try:
        from pos.emi import returned
        return f"{returned(obj):.2f}"
    except Exception:
        return "0"
