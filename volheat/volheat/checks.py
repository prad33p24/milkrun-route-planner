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
