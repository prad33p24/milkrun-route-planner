"""Loader tests on a small made-up workbook (no client data)."""
from pathlib import Path

import pandas as pd
import pytest
import yaml

from volheat import load


def make_project(tmp_path: Path, rows, extra_cfg=None) -> Path:
    d = tmp_path / "p"
    d.mkdir()
    header = ["Vol", "Src", "DC Code", "DC Name", "Mon", "D/C"]
    with pd.ExcelWriter(d / "data.xlsx") as xw:
        # 3 title rows, headers on Excel row 4
        pd.DataFrame([["Report"], [""], [""]]).to_excel(xw, sheet_name="PO", index=False, header=False)
        pd.DataFrame(rows, columns=header).to_excel(xw, sheet_name="PO", index=False, startrow=3)
    cfg = {
        "project": "t",
        "input": {"file": "data.xlsx", "sheet": "PO", "header_row": 4},
        "columns": {"volume": "Vol", "source": "Src", "destination": "DC Code",
                    "destination_name": "DC Name", "month": "Mon",
                    "sign": {"column": "D/C", "negative_values": ["H"]}},
        "merge_locations": {"North DC": ["D1", "D2"]},
        "unmapped_sources": ["NA", "Pending"],
        "units_label": "CBM",
    }
    cfg.update(extra_cfg or {})
    (d / "config.yaml").write_text(yaml.safe_dump(cfg))
    return d


ROWS = [
    [100, "Noida", "D1", "Gurgaon A", "Apr-25", "S"],
    [50, "Noida", "D2", "Gurgaon B", "Apr-25", "S"],
    [20, "Pune", "D3", "Bhiwandi", "May-25", "S"],
    [5, "Pune", "D3", "Bhiwandi", "May-25", "H"],      # return -> -5
    [None, None, None, None, None, None],              # blank row (dropped)
    [30, "NA", "D3", "Bhiwandi", "May-25", "S"],       # unmapped source "NA" must stay text
]


def test_load_clean_merge_sign_unmapped(tmp_path):
    df, cfg, notes, n_file = load.load_project(make_project(tmp_path, ROWS))
    assert n_file == 6 and len(df) == 5 and notes["blank_rows_dropped"] == 1
    assert df["net_volume"].sum() == pytest.approx(195)          # 100+50+20-5+30
    assert notes["negative_rows"] == 1
    assert sorted(df["dc"].unique()) == ["D3", "North DC"]        # D1+D2 merged
    assert df.loc[df["dc"] == "D3", "dc_name"].iat[0] == "Bhiwandi"
    assert df.loc[df["unmapped"], "net_volume"].sum() == 30      # kept in totals


def test_missing_column_names_available_ones(tmp_path):
    d = make_project(tmp_path, ROWS, {"columns": {"volume": "CBM", "source": "Src", "destination": "DC Code"}})
    with pytest.raises(load.ConfigError, match="Available columns"):
        load.load_project(d)


def test_example_project_csv_header_row():
    """The bundled example: CSV with 3 lines above the headers (one blank)."""
    d = Path(__file__).resolve().parent.parent / "projects" / "example_inbound"
    df, cfg, notes, n = load.load_project(d)
    assert len(df) == 200
    assert sorted(df["dc"].unique()) == ["D3", "D4", "North DC"]
    assert df.loc[df["unmapped"], "source"].isin(["NA", ""]).all()
