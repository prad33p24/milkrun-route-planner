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


# ── Slide sizes (points) ─────────────────────────────────────────────────
SIZES_PT = {"half": (330, 254), "full": (680, 254)}


def figsize(size: str) -> tuple[float, float]:
    w, h = SIZES_PT.get(size, SIZES_PT["half"])
    return w / 72, h / 72


# ── Fonts: Pilat Demi (labels) / Pilat Light (body), fallback Arial ──────
_FONT_STATE = {}


def fonts(settings: dict | None = None) -> dict:
    """Return {'label': family, 'body': family}; warns once if a font is missing."""
    if _FONT_STATE:
        return _FONT_STATE
    from matplotlib import font_manager
    f = (settings or {}).get("fonts") or {}
    want = {"label": f.get("label", "Pilat Demi"), "body": f.get("body", "Pilat Light")}
    fallback = f.get("fallback", "Arial")
    have = {x.name for x in font_manager.fontManager.ttflist}
    missing = []
    for k, name in want.items():
        if name in have:
            _FONT_STATE[k] = name
        elif fallback in have:
            _FONT_STATE[k] = fallback
            missing.append(name)
        else:
            _FONT_STATE[k] = "DejaVu Sans"
            missing.append(name)
    if missing:
        used = _FONT_STATE["label"]
        print(f"Warning: font(s) {', '.join(sorted(set(missing)))} not installed - using {used}.")
    return _FONT_STATE


def heat_cmap():
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list("volheat", list(HEAT_SCALE))


# Excel number format with Indian grouping (12,34,567)
XL_INR = '[>=10000000]##\\,##\\,##\\,##0;[>=100000]##\\,##\\,##0;##,##0'
XL_PCT = '0.0%'
