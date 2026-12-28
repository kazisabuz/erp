"""Shop type (Administration > Settings > Application Settings): General or Tiles.

Tiles: a product has a size (L x W, inch or mm), pieces per carton, grade and prices per sft. Stock, quantities
and costing stay in PIECES as for every product, so stock, profit and Accounts work as before:
    quantity (pcs) = ctn x pcs per carton + loose pcs
    sft            = quantity x sft per piece        (sft per piece = L x W / 144 inch, / 92,903.04 mm)
    amount         = sft x rate per sft;  rate per piece = rate per sft x sft per piece
"""
import math
from decimal import ROUND_HALF_UP, Decimal

from core import site_settings

GENERAL, TILES = "GENERAL", "TILES"
SHOP_TYPES = [(GENERAL, "General"), (TILES, "Tiles")]
APP_FIELDS = [("POS_SHOP_TYPE", "Shop type", GENERAL, "text"),
              ("POS_TILE_WASTAGE", "Default wastage % (room size on POS Sale)", "5", "text")]
TWO = Decimal("0.01")


def _d(v):
    try:
        return Decimal(str(v if v not in (None, "") else 0))
    except Exception:
        return Decimal(0)


def settings():
    v = site_settings.get_many(APP_FIELDS)
    st = v["POS_SHOP_TYPE"] if v["POS_SHOP_TYPE"] in dict(SHOP_TYPES) else GENERAL
    w = _d(v["POS_TILE_WASTAGE"])
    return {"shop_type": st, "wastage": w if 0 <= w <= 50 else Decimal(5)}


def is_tiles():
    try:
        return settings()["shop_type"] == TILES
    except Exception:                 # before migrate
        return False


def save(post):
    if post.get("POS_SHOP_TYPE") in dict(SHOP_TYPES):
        site_settings.save("POS_SHOP_TYPE", post["POS_SHOP_TYPE"])
    w = (post.get("POS_TILE_WASTAGE") or "").strip()
    if w and 0 <= _d(w) <= 50:
        site_settings.save("POS_TILE_WASTAGE", str(_d(w)))


# ------------------------------------------------------------------ a tile product
def sft_per_pc(p):
    l, w = _d(getattr(p, "size_l", 0)), _d(getattr(p, "size_w", 0))
    if l <= 0 or w <= 0:
        return Decimal(0)
    div = Decimal("92903.04") if getattr(p, "size_unit", "IN") == "MM" else Decimal(144)
    return (l * w / div).quantize(Decimal("0.0001"), ROUND_HALF_UP)


def is_tile(p):
    """a product sold as a tile: shop type Tiles and the product has a size"""
    return p is not None and sft_per_pc(p) > 0


def size_text(p):
    if not is_tile(p):
        return ""
    f = lambda x: f"{_d(x):g}"
    return f"{f(p.size_l)}×{f(p.size_w)}" + (" mm" if p.size_unit == "MM" else "")


def piece_price(p, sft_rate):
    return (_d(sft_rate) * sft_per_pc(p)).quantize(TWO, ROUND_HALF_UP)


def ctn_pcs(qty, per_ctn):
    """pieces -> (cartons, loose pieces)"""
    qty, per = _d(qty), int(per_ctn or 0)
    if per <= 0:
        return Decimal(0), qty
    c = (qty / per).to_integral_value(rounding="ROUND_FLOOR")
    return c, qty - c * per


def stock_text(qty, p):
    """'8 ctn 2 pcs (130.00 sft)' for a tile, else '34 Pcs'"""
    if not is_tile(p):
        return f"{_d(qty):g} {getattr(p, 'unit', '')}".strip()
    c, l = ctn_pcs(qty, p.pcs_per_ctn)
    sft = (_d(qty) * sft_per_pc(p)).quantize(TWO)
    head = f"{c:g} ctn {l:g} pcs" if int(p.pcs_per_ctn or 0) > 0 else f"{_d(qty):g} pcs"
    return f"{head} ({sft:,.2f} sft)"


def pieces_for_sft(p, sft, wastage=0):
    """pieces needed for an area (sft) plus wastage %, rounded up to whole pieces"""
    per = sft_per_pc(p)
    if per <= 0:
        return Decimal(0)
    need = _d(sft) * (1 + _d(wastage) / 100)
    return Decimal(math.ceil(float(need / per) - 1e-9))


# ------------------------------------------------------------------ an invoice line in tiles mode
def line_values(product, ctn, pcs, sft_rate):
    """quantity (pcs), sft, rate per piece and amount of a tile line"""
    per = int(getattr(product, "pcs_per_ctn", 0) or 0)
    qty = _d(ctn) * per + _d(pcs)
    spp = sft_per_pc(product)
    sft = (qty * spp).quantize(TWO, ROUND_HALF_UP)
    amount = (sft * _d(sft_rate)).quantize(TWO, ROUND_HALF_UP)
    rate = (amount / qty).quantize(TWO, ROUND_HALF_UP) if qty else piece_price(product, sft_rate)
    return {"quantity": qty, "sft": sft, "rate": rate, "amount": amount, "pcs_per_ctn": per, "sft_per_pc": spp}
