"""Indian number formatting and the deck's visual constants."""
from __future__ import annotations

import math

NAVY = "#1E1450"
PINK = "#FF2261"
GREEN = "#00E68C"
GREY = "#B8BAD0"
LIGHT = "#F3F3F8"
HEAT_SCALE = (LIGHT, NAVY)  # single hue, light -> dark


def inr_group(n, dp: int = 0) -> str:
    """Indian digit grouping: 222467 -> '2,22,467', 2807228 -> '28,07,228'."""
    if n is None or (isinstance(n, float) and math.isnan(n)):
        return ""
    neg = n < 0
    s = f"{abs(n):.{dp}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    out = whole + (f".{frac}" if frac else "")
    return ("-" if neg else "") + out


def lakh(n, dp: int = 2) -> str:
    """222467 -> '2.22 lakh'."""
    return f"{n / 1e5:.{dp}f} lakh"


def pct(x, dp: int = 1) -> str:
    """0.52 -> '52.0%'."""
    return f"{x * 100:.{dp}f}%"
