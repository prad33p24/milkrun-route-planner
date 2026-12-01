"""Validation summary printed on every run."""
from __future__ import annotations

import pandas as pd

from .formatting import inr_group, pct


def validation_summary(df: pd.DataFrame, cfg: dict, notes: dict, rows_in_file: int,
                       unresolved: list[str] | None = None) -> str:
    u = cfg.get("units_label") or "units"
    total = df["net_volume"].sum()
    gross = df["volume"].sum()
    um = df.loc[df["unmapped"], "net_volume"].sum()
    lines = [
        f"Project: {cfg.get('project', '')}",
        f"Rows read:          {inr_group(len(df))}"
        + (f"  ({inr_group(rows_in_file)} in file, {notes['blank_rows_dropped']} blank rows dropped)"
           if notes.get("blank_rows_dropped") else ""),
        f"Total net volume:   {inr_group(total)} {u}"
        + (f"  (gross {inr_group(gross)}, {inr_group(notes['negative_rows'])} return rows netted)"
           if notes.get("negative_rows") else ""),
        f"Distinct sources:   {df['source'].nunique()}",
        f"Distinct DCs:       {df['dc'].nunique()} (after merges; {inr_group(notes['rows_merged'])} rows merged)",
        f"Unmapped:           {inr_group(um)} {u} ({pct(um / total if total else 0)})",
    ]
    if notes.get("non_numeric_volume") or notes.get("blank_volume"):
        lines.append(f"Volume not a number: {notes['non_numeric_volume']} rows, blank: {notes['blank_volume']} rows (counted as 0)")
    if (df["destination"] == "").any():
        lines.append(f"Rows with no destination: {int((df['destination'] == '').sum())}")
    if unresolved is None:
        lines.append("Locations:          not resolved yet")
    elif unresolved:
        lines.append(f"Unresolved locations ({len(unresolved)}): " + ", ".join(unresolved[:20])
                     + (" ..." if len(unresolved) > 20 else ""))
    else:
        lines.append("Locations:          all resolved")
    return "\n".join(lines)


# ── Acceptance checks ────────────────────────────────────────────────────
# Each check in config.yaml: {name, metric, filter, expected, tolerance}.
# Shares are fractions (0.520 = 52.0%). Metrics:
#   rows, total, dc_count, source_count, dc_volume, dc_share, source_volume, source_share,
#   state_volume, state_share, matrix (filter state + dc), unmapped, unmapped_share

def _as_list(v):
    return v if isinstance(v, list) else [v]


def metric_value(metric: str, flt: dict, df: pd.DataFrame, tables: dict) -> float:
    total = tables["total"]
    dc = tables["by_dc"]
    src = tables["by_source"]
    st = tables["by_state"]

    def pick_dc():
        names = _as_list(flt.get("dc"))
        return dc[dc["dc"].isin(names) | dc["dc_name"].isin(names)]["value"].sum()

    def pick(t, col, key):
        return t[t[col].isin(_as_list(flt.get(key)))]["value"].sum()

    if metric == "rows":
        return float(len(df))
    if metric == "total":
        return total
    if metric == "dc_count":
        return float(df["dc"].nunique())
    if metric == "source_count":
        return float(df["source"].nunique())
    if metric == "dc_volume":
        return pick_dc()
    if metric == "dc_share":
        return pick_dc() / total
    if metric == "source_volume":
        return pick(src, "source", "source")
    if metric == "source_share":
        return pick(src, "source", "source") / total
    if metric == "state_volume":
        return pick(st, "state", "state")
    if metric == "state_share":
        return pick(st, "state", "state") / total
    if metric == "matrix":
        m = tables["matrix"]
        r, c = flt.get("state"), flt.get("dc")
        if r not in m.index:
            return 0.0
        cols = [c] if c in m.columns else [x for x in m.columns if x in set(df.loc[df["dc"] == c, "dc_name"])]
        return float(m.loc[r, cols].sum()) if cols else 0.0
    if metric == "unmapped":
        return float(tables["unmapped"]["value"].sum())
    if metric == "unmapped_share":
        return float(tables["unmapped"]["value"].sum()) / total
    raise ValueError(f"Unknown check metric {metric!r}")


def run_acceptance(cfg: dict, df: pd.DataFrame, tables: dict) -> pd.DataFrame:
    rows = []
    for chk in cfg.get("acceptance_checks") or []:
        name = chk.get("name", chk.get("metric"))
        try:
            got = metric_value(chk["metric"], chk.get("filter") or {}, df, tables)
        except Exception as e:  # report, don't crash
            rows.append({"check": name, "expected": chk.get("expected"), "actual": None,
                         "tolerance": chk.get("tolerance", 0), "result": f"ERROR: {e}"})
            continue
        exp = float(chk["expected"])
        tol = float(chk.get("tolerance", 0.5 if abs(exp) >= 1 else 0.0005))
        ok = abs(got - exp) <= tol
        rows.append({"check": name, "expected": exp, "actual": got, "tolerance": tol,
                     "result": "PASS" if ok else "FAIL"})
    return pd.DataFrame(rows, columns=["check", "expected", "actual", "tolerance", "result"])


def format_acceptance(res: pd.DataFrame) -> str:
    if res.empty:
        return "Acceptance checks: none configured"
    out = ["Acceptance checks:"]
    for r in res.itertuples():
        is_share = r.expected is not None and abs(r.expected) < 1 and r.expected != 0
        f = (lambda v: pct(v)) if is_share else (lambda v: inr_group(v))
        act = "-" if r.actual is None else f(r.actual)
        out.append(f"  [{r.result}] {r.check}: expected {f(r.expected)}, got {act}")
    fails = res[res.result != "PASS"]
    out.append(f"  {len(res) - len(fails)}/{len(res)} passed" + ("" if fails.empty else
               "  <-- FAILED: " + "; ".join(fails.check)))
    return "\n".join(out)
