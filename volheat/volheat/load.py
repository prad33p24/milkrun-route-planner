"""Read the volume file, apply the project's column mapping and clean it.

Nothing here knows about any one project: every column name, label and merge
comes from config.yaml.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml

REQUIRED = ("volume", "source", "destination")
OPTIONAL = ("destination_name", "month", "vendor", "quantity", "shipment_id")


class ConfigError(Exception):
    pass


def load_config(project_dir: Path) -> dict:
    path = project_dir / "config.yaml"
    if not path.exists():
        raise ConfigError(f"No config.yaml in {project_dir}")
    cfg = yaml.safe_load(path.read_text()) or {}
    cfg.setdefault("columns", {})
    cfg.setdefault("merge_locations", {})
    cfg.setdefault("unmapped_sources", [])
    cfg.setdefault("highlight", [])
    cfg.setdefault("units_label", "")
    cfg.setdefault("min_flow_share", 0.005)
    cfg.setdefault("top_n", 15)
    cfg.setdefault("acceptance_checks", [])
    for key in REQUIRED:
        if not cfg["columns"].get(key):
            raise ConfigError(f"config.yaml: columns.{key} is required")
    return cfg


def read_raw(project_dir: Path, cfg: dict) -> pd.DataFrame:
    """Read csv / xlsx / xlsb. header_row is the Excel row number (1-based) of the headers."""
    inp = cfg.get("input") or {}
    path = project_dir / str(inp.get("file", ""))
    if not path.is_file():
        raise ConfigError(f"Volume file not found: {path}")
    header = int(inp.get("header_row", 1)) - 1
    ext = path.suffix.lower()
    if ext in (".csv", ".txt"):
        df = pd.read_csv(path, header=header, dtype=object, keep_default_na=False, na_values=[],
                         skip_blank_lines=False)  # header_row counts every line, like Excel
    elif ext in (".xlsx", ".xlsm", ".xls", ".xlsb"):
        engine = "pyxlsb" if ext == ".xlsb" else None
        sheet = inp.get("sheet", 0)
        # keep_default_na=False: labels such as "NA" or "None" stay text, never become missing
        df = pd.read_excel(path, sheet_name=sheet, header=header, dtype=object, engine=engine,
                           keep_default_na=False, na_values=[])
    else:
        raise ConfigError(f"Unsupported file type: {ext}")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _text(s: pd.Series) -> pd.Series:
    return s.astype("string").fillna("").str.strip()


def clean(raw: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, dict]:
    """Map columns to standard names, compute net volume, apply merges.

    Returns the clean frame and a dict of cleaning notes for the summary.
    """
    cols = cfg["columns"]
    wanted = {k: cols[k] for k in (*REQUIRED, *OPTIONAL) if cols.get(k)}
    sign = cols.get("sign") or {}
    if sign.get("column"):
        wanted["_sign"] = sign["column"]
    missing = [v for v in wanted.values() if v not in raw.columns]
    if missing:
        raise ConfigError(
            "Columns not found in the input: " + ", ".join(repr(m) for m in missing)
            + "\nAvailable columns: " + ", ".join(repr(c) for c in raw.columns)
        )

    notes = {}
    df = pd.DataFrame({k: raw[v] for k, v in wanted.items()})

    # Drop rows that are completely empty in every mapped column (trailing blank rows).
    blank = df.apply(lambda s: s.isna() | (s.astype("string").str.strip() == "")).all(axis=1)
    notes["blank_rows_dropped"] = int(blank.sum())
    df = df[~blank].copy()

    vol_txt = df["volume"].astype("string").fillna("").str.strip()
    vol = pd.to_numeric(df["volume"], errors="coerce")
    notes["blank_volume"] = int((vol_txt == "").sum())
    notes["non_numeric_volume"] = int(vol.isna().sum()) - notes["blank_volume"]
    df["volume"] = vol.fillna(0.0)

    if "_sign" in df:
        neg = {str(v).strip() for v in sign.get("negative_values", [])}
        is_neg = _text(df["_sign"]).isin(neg)
        notes["negative_rows"] = int(is_neg.sum())
        df["is_return"] = is_neg
        df["net_volume"] = df["volume"].where(~is_neg, -df["volume"])
        df = df.drop(columns="_sign")
    else:
        notes["negative_rows"] = 0
        df["is_return"] = False
        df["net_volume"] = df["volume"]

    if "quantity" in df:
        df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce").fillna(0.0)
    for c in ("source", "destination", "destination_name", "month", "vendor", "shipment_id"):
        if c in df:
            df[c] = _text(df[c])

    # Merges happen before any aggregation. A listed value matches the destination
    # code or the destination name.
    df["dc"] = df["destination"]
    merged = 0
    for target, members in (cfg.get("merge_locations") or {}).items():
        members = {str(m).strip() for m in members}
        hit = df["destination"].isin(members)
        if "destination_name" in df:
            hit |= df["destination_name"].isin(members)
        merged += int(hit.sum())
        df.loc[hit, "dc"] = target
    notes["rows_merged"] = merged

    # Display name per DC: the merge target, else the most common destination_name, else the code.
    if "destination_name" in df:
        names = (df[df["dc"] == df["destination"]]
                 .groupby("dc")["destination_name"]
                 .agg(lambda s: s[s != ""].mode().iat[0] if (s != "").any() else ""))
        df["dc_name"] = df["dc"].map(names).fillna("")
        df.loc[df["dc_name"] == "", "dc_name"] = df["dc"]
    else:
        df["dc_name"] = df["dc"]

    unmapped = {str(u).strip() for u in cfg.get("unmapped_sources") or []}
    df["unmapped"] = df["source"].isin(unmapped)
    return df.reset_index(drop=True), notes


def load_project(project_dir: Path) -> tuple[pd.DataFrame, dict, dict, int]:
    cfg = load_config(project_dir)
    raw = read_raw(project_dir, cfg)
    df, notes = clean(raw, cfg)
    return df, cfg, notes, len(raw)
