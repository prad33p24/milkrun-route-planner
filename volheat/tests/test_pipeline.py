"""End-to-end tests on the made-up example project (copied to a temp folder)."""
import shutil
from pathlib import Path

import pandas as pd
import pytest

from volheat import cli, geocode
from volheat.formatting import inr_group

EXAMPLE = Path(__file__).resolve().parent.parent / "projects" / "example_inbound"


@pytest.fixture
def projects(tmp_path):
    root = tmp_path / "projects"
    shutil.copytree(EXAMPLE, root / "ex", ignore=shutil.ignore_patterns("output"))
    return root


def run(projects, *flags):
    return cli.main(["--projects-dir", str(projects), "run", "ex", "--run-name", "t", *flags])


def test_full_run_writes_everything_and_checks_pass(projects):
    assert run(projects) == 0
    out = projects / "ex" / "output" / "t"
    for name in ("dc_volume_map", "source_volume_map", "density_map", "flow_map", "matrix_heatmap"):
        for ext in (".png", ".svg", ".html"):
            assert (out / (name + ext)).stat().st_size > 1000, name + ext
    sheets = pd.ExcelFile(out / "summary.xlsx").sheet_names
    for s in ("By DC", "By Source", "By State", "Matrix", "Flows", "Unmapped", "Checks"):
        assert s in sheets


def test_lookup_methods(projects):
    r = geocode.resolve(geocode.read_locations(projects / "ex"), projects / "ex" / "output", None)
    m = dict(zip(r["table"].location_id, r["table"].method))
    assert m["D1"] == "pincode"
    assert m["D3"] == "lat/lon given"
    assert m["Pune"] == "city exact"
    assert m["Ahmedabad"].startswith("city fuzzy")          # "Ahmedabd" typo
    assert r["unresolved"].empty


def test_failing_check_returns_1(projects):
    cfg = projects / "ex" / "config.yaml"
    cfg.write_text(cfg.read_text().replace("expected: 200}", "expected: 999}"))
    assert run(projects, "--view", "matrix") == 1


def test_unresolved_location_skips_maps(projects):
    loc = projects / "ex" / "locations.csv"
    loc.write_text("\n".join(l for l in loc.read_text().splitlines() if not l.startswith("Pune,")) + "\n")
    assert run(projects, "--view", "dc_map") == 0
    out = projects / "ex" / "output"
    assert not (out / "t" / "dc_volume_map.png").exists()
    u = pd.read_csv(out / "unresolved_locations.csv")
    assert list(u["value"]) == ["Pune"]


@pytest.mark.parametrize("flags", [
    ["--level", "source", "--view", "matrix"],
    ["--level", "vendor", "--view", "matrix"],
    ["--measure", "lines", "--dc", "West DC", "--view", "matrix"],
    ["--month", "Apr-25..May-25", "--view", "flow"],
    ["--by-month", "--view", "dc_map"],
])
def test_views_and_filters(projects, flags):
    assert run(projects, *flags) == 0


def test_matrix_blank_for_zero_and_sorted(projects):
    run(projects, "--view", "matrix")
    m = pd.read_excel(projects / "ex" / "output" / "t" / "summary.xlsx", sheet_name="Matrix", index_col=0)
    body = m.drop(index=["Total", "Unmapped"], errors="ignore")["Total"]
    assert list(body) == sorted(body, reverse=True)
    assert inr_group(m.loc["Total", "Total"]) == "3,586"
