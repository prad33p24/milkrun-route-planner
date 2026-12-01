"""Group-bys, shares, cumulative %, top-N + "Other", matrix and flows.

All tables carry a `value` column in the chosen measure and `share` of the grand
total (unmapped sources included in the total, as agreed).
"""
from __future__ import annotations

import pandas as pd

MEASURES = ("cbm", "units", "lines", "shipments")


class MeasureError(Exception):
    pass


def add_value(df: pd.DataFrame, measure: str, cfg: dict) -> pd.DataFrame:
    """Add a `value` column for the measure. cbm = net volume (the configured volume column)."""
    df = df.copy()
    if measure == "cbm":
        df["value"] = df["net_volume"]
    elif measure == "units":
        if "quantity" not in df:
            raise MeasureError("--measure units needs columns.quantity in config.yaml")
        df["value"] = df["quantity"].where(~df["is_return"], -df["quantity"]) if "is_return" in df else df["quantity"]
    elif measure in ("lines", "shipments"):
        df["value"] = 1.0
    else:
        raise MeasureError(f"Unknown measure {measure!r}; use one of {', '.join(MEASURES)}")
    return df


def _count_distinct(df: pd.DataFrame, keys: list[str], measure: str) -> pd.Series:
    if measure == "shipments" and "shipment_id" in df:
        return df.groupby(keys)["shipment_id"].nunique()
    return df.groupby(keys)["value"].sum()


def _rank(t: pd.DataFrame, total: float) -> pd.DataFrame:
    t = t.sort_values("value", ascending=False).reset_index(drop=True)
    t["share"] = t["value"] / total if total else 0.0
    t["cum_share"] = t["share"].cumsum()
    t.insert(0, "rank", range(1, len(t) + 1))
    return t


def by_dc(df, measure, total, highlight):
    s = _count_distinct(df, ["dc"], measure)
    names = df.groupby("dc")["dc_name"].first()
    t = pd.DataFrame({"dc": s.index, "dc_name": names.reindex(s.index).values, "value": s.values})
    t = _rank(t, total)
    t["highlight"] = t["dc"].isin(highlight) | t["dc_name"].isin(highlight)
    return t


def by_source(df, measure, total, highlight):
    s = _count_distinct(df, ["source"], measure)
    um = df.groupby("source")["unmapped"].first()
    st = df.groupby("source")["source_state"].first()
    t = pd.DataFrame({"source": s.index, "state": st.reindex(s.index).values,
                      "unmapped": um.reindex(s.index).values, "value": s.values})
    t = _rank(t, total)
    t["highlight"] = t["source"].isin(highlight)
    return t


def by_state(df, measure, total):
    s = _count_distinct(df, ["source_state"], measure)
    t = pd.DataFrame({"state": s.index, "value": s.values})
    return _rank(t, total)


def by_vendor(df, measure, total):
    if "vendor" not in df:
        return pd.DataFrame(columns=["rank", "vendor", "value", "share", "cum_share"])
    s = _count_distinct(df, ["vendor"], measure)
    return _rank(pd.DataFrame({"vendor": s.index, "value": s.values}), total)


def matrix(df, measure, rows="source_state"):
    """rows × DC table, rows and columns sorted by total (descending), with totals.

    'Unmapped' / 'Unresolved' rows are kept so totals reconcile, but placed last."""
    s = _count_distinct(df, [rows, "dc_name"], measure)
    m = s.unstack("dc_name", fill_value=0.0)
    special = [r for r in ("Unresolved", "Unmapped") if r in m.index]
    main = m.drop(index=special)
    main = main.loc[main.sum(axis=1).sort_values(ascending=False).index]
    m = pd.concat([main, m.loc[special]])
    m = m[m.sum(axis=0).sort_values(ascending=False).index]
    m["Total"] = m.sum(axis=1)
    m.loc["Total"] = m.sum(axis=0)
    m.index.name = rows
    return m


def flows(df, measure, total):
    s = _count_distinct(df[~df["unmapped"]], ["source", "dc", "dc_name"], measure)
    t = s.reset_index().rename(columns={s.name or 0: "value"})
    if "value" not in t:
        t = t.rename(columns={t.columns[-1]: "value"})
    t["share"] = t["value"] / total if total else 0.0
    return t.sort_values("value", ascending=False).reset_index(drop=True)


def unmapped(df, measure, total):
    u = df[df["unmapped"]]
    s = _count_distinct(u, ["source"], measure) if len(u) else pd.Series(dtype=float)
    t = pd.DataFrame({"source": [x if x != "" else "(blank)" for x in s.index], "value": s.values})
    t["share"] = t["value"] / total if total else 0.0
    return t.sort_values("value", ascending=False).reset_index(drop=True)


def top_n_other(t: pd.DataFrame, key: str, n: int) -> tuple[pd.DataFrame, int, float]:
    """First n rows plus how many were left out and their value."""
    head = t.head(n)
    rest = t.iloc[n:]
    return head, len(rest), float(rest["value"].sum())


def top_partners(df: pd.DataFrame, key: str, partner: str, k: int = 3) -> dict:
    """{key value: [(partner, value), ...]} top-k partners by value."""
    g = df.groupby([key, partner])["value"].sum().reset_index()
    out = {}
    for name, grp in g.groupby(key):
        grp = grp.sort_values("value", ascending=False).head(k)
        out[name] = list(zip(grp[partner], grp["value"]))
    return out


def build_tables(df: pd.DataFrame, cfg: dict, measure: str, matrix_rows: str = "source_state") -> dict:
    total = float(df["value"].sum()) if measure != "shipments" or "shipment_id" not in df else float(df["shipment_id"].nunique())
    hl = set(cfg.get("highlight") or [])
    return {
        "total": total,
        "by_dc": by_dc(df, measure, total, hl),
        "by_source": by_source(df, measure, total, hl),
        "by_state": by_state(df, measure, total),
        "by_vendor": by_vendor(df, measure, total),
        "matrix": matrix(df, measure, matrix_rows),
        "flows": flows(df, measure, total),
        "unmapped": unmapped(df, measure, total),
    }


def write_summary(path, tables: dict, extras: dict) -> None:
    """summary.xlsx: every table behind the charts, so each slide number can be traced."""
    from openpyxl.styles import Font, PatternFill

    from .formatting import NAVY, XL_INR, XL_PCT

    sheets = {
        "By DC": tables["by_dc"],
        "By Source": tables["by_source"],
        "By State": tables["by_state"],
        "By Vendor": tables["by_vendor"],
        "Matrix": tables["matrix"].reset_index(),
        "Flows": tables["flows"],
        "Unmapped": tables["unmapped"],
    }
    sheets.update(extras)
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, t in sheets.items():
            t.to_excel(xw, sheet_name=name[:31], index=False)
            ws = xw.sheets[name[:31]]
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor=NAVY.lstrip("#"))
            heads = [c.value for c in ws[1]]
            for j, h in enumerate(heads, start=1):
                h = str(h or "")
                fmt = XL_PCT if ("share" in h) else XL_INR if (h in ("value", "Total") or name == "Matrix" and j > 1) else None
                if fmt:
                    for row in ws.iter_rows(min_row=2, min_col=j, max_col=j):
                        for c in row:
                            if isinstance(c.value, (int, float)):
                                c.number_format = fmt
                ws.column_dimensions[ws.cell(1, j).column_letter].width = max(10, min(40, len(h) + 4))
