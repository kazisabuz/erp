"""POS screens: each Oracle POS form becomes one Screen(...) here (engine/screens.py), e.g.

    from engine import screens as S
    from . import models as M

    S.register(S.Screen(key="pos_item", title="Items", model=M.Item, mode="grid",
                        fields=["item_code", "item_name", "unit", "sale_price"], required=["item_code", "item_name"],
                        group="POS · Setup", icon="fas fa-box"))

and gets a menu line in pos_web/menu.py:  ("Items", "url:engine:screen_grid|pos_item", "ITEM.fmx")
Employees and suppliers: lists "employee" and "supplier" (engine/screens.py, live from the ERP).
"""
