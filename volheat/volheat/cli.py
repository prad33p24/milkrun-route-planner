"""Command line: `volheat new <name>`, `volheat run <name> [flags]`."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import load
from .checks import validation_summary

CONFIG_TEMPLATE = """\
project: "{name}"
input: {{file: "", sheet: "", header_row: 1}}   # header_row = Excel row number of the headers
columns:
  volume: ""             # CBM, units, kg, trips
  source: ""
  destination: ""
  destination_name: ""   # optional
  month: ""              # optional
  vendor: ""             # optional
  quantity: ""           # optional
  # sign: {{column: "", negative_values: ["H"]}}   # optional, for returns
merge_locations: {{}}     # e.g. {{"Gurugram DC": ["D025", "D058"]}}
unmapped_sources: []     # labels kept in totals but left off maps
highlight: []            # shown in the accent colour
units_label: "CBM"
min_flow_share: 0.005    # flows below 0.5% of total are not drawn
top_n: 15
acceptance_checks: []    # list of {{name, metric, filter, expected, tolerance}}
"""

LOCATIONS_HEADER = "location_id,location_name,type,pincode,city,state,lat,lon\n"


def projects_root(args) -> Path:
    return Path(args.projects_dir).resolve()


def cmd_new(args) -> int:
    d = projects_root(args) / args.name
    if d.exists():
        print(f"{d} already exists - nothing changed.")
        return 1
    d.mkdir(parents=True)
    (d / "config.yaml").write_text(CONFIG_TEMPLATE.format(name=args.name))
    (d / "locations.csv").write_text(LOCATIONS_HEADER)
    print(f"Created {d}\n  config.yaml   - fill the column mapping\n  locations.csv - one row per DC and per source")
    return 0


def _month_key(series: pd.Series) -> pd.Series:
    """Month labels -> sortable dates ('Apr-25', '2025-04', dates...)."""
    d = pd.to_datetime(series, format="%b-%y", errors="coerce")
    rest = d.isna() & (series != "")
    if rest.any():
        d[rest] = pd.to_datetime(series[rest], errors="coerce", dayfirst=True)
    return d.dt.to_period("M")


def _filter_months(df: pd.DataFrame, spec: str) -> pd.DataFrame:
    if "month" not in df:
        raise SystemExit("ERROR: --month needs columns.month in config.yaml")
    key = _month_key(df["month"])
    if ".." in spec:
        a, b = (_month_key(pd.Series([x.strip()])).iat[0] for x in spec.split("..", 1))
        if pd.isna(a) or pd.isna(b):
            raise SystemExit(f"ERROR: could not read month range {spec!r} (use e.g. Apr-25..Mar-26)")
        return df[(key >= a) & (key <= b)]
    wanted = [x.strip() for x in spec.split(",") if x.strip()]
    keys = set(_month_key(pd.Series(wanted)).dropna())
    return df[key.isin(keys) | df["month"].isin(wanted)]


def _parse_box(s: str) -> tuple[float, float, float, float]:
    try:
        x, y, w, h = (float(v) for v in s.split(","))
    except ValueError:
        raise SystemExit("ERROR: --box must be x,y,w,h in points, e.g. 40,90,330,254")
    return x, y, w, h


def cmd_run(args) -> int:
    from . import aggregate, geocode
    from .checks import format_acceptance, run_acceptance
    from .settings import load_settings, resolve_path

    d = projects_root(args) / args.name
    try:
        df, cfg, notes, rows_in_file = load.load_project(d)
    except load.ConfigError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    settings = load_settings()
    if args.top:
        cfg["top_n"] = args.top
    highlight = [h.strip() for h in args.highlight.split(",")] if args.highlight else list(cfg["highlight"])
    cfg["highlight"] = highlight
    units = cfg.get("units_label") or args.measure
    if args.measure != "cbm":
        units = {"units": "units", "lines": "lines", "shipments": "shipments"}[args.measure]

    # Locations (before filters, so the summary reports every unresolved location)
    out_root = d / "output"
    boundary = resolve_path(settings.get("boundary_file") or "data/india_states.geojson")
    locs = geocode.read_locations(d)
    res = geocode.resolve(locs, out_root, boundary if boundary.exists() else None) if len(locs) else None
    resolved = res["table"] if res else geocode._clean_locations(pd.DataFrame(columns=geocode.LOC_COLUMNS)).assign(
        state_given="", state="", method="", note="")
    df, missing = geocode.attach(df, resolved, cfg)
    unresolved = pd.DataFrame(missing, columns=["type", "value", "reason"])
    if res is not None and len(res["unresolved"]):
        extra = res["unresolved"].assign(value=res["unresolved"]["location_id"], reason=res["unresolved"]["note"])
        unresolved = pd.concat([unresolved, extra[["type", "value", "reason"]]]).drop_duplicates(["type", "value"])
    out_root.mkdir(parents=True, exist_ok=True)
    unresolved.to_csv(out_root / "unresolved_locations.csv", index=False)

    try:
        df = aggregate.add_value(df, args.measure, cfg)
    except aggregate.MeasureError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    # Filters (views of the data; checks only run on the full, unfiltered CBM view)
    filtered = bool(args.month or args.dc or args.source)
    view_df = df
    if args.month:
        view_df = _filter_months(view_df, args.month)
    if args.dc:
        view_df = view_df[(view_df["dc"] == args.dc) | (view_df["dc_name"] == args.dc)]
    if args.source:
        view_df = view_df[view_df["source"] == args.source]
    if view_df.empty:
        print("ERROR: the filters leave no rows.", file=sys.stderr)
        return 2

    rows_key = {"state": "source_state", "source": "source", "vendor": "vendor", "dc": "source_state"}[args.level]
    if rows_key == "vendor" and "vendor" not in view_df:
        print("ERROR: --level vendor needs columns.vendor in config.yaml", file=sys.stderr)
        return 2
    tables = aggregate.build_tables(view_df, cfg, args.measure, rows_key)

    run_name = args.run_name or datetime.now().strftime("run_%Y%m%d_%H%M")
    out = out_root / run_name
    out.mkdir(parents=True, exist_ok=True)

    checks = pd.DataFrame()
    if not filtered and args.measure == "cbm":
        # checks always use the state x DC matrix, whatever --level shows
        check_tables = {**tables, "matrix": aggregate.matrix(df, args.measure, "source_state")}
        checks = run_acceptance(cfg, df, check_tables)

    # summary.xlsx
    run_info = pd.DataFrame({"setting": ["project", "run", "measure", "level", "month", "dc", "source",
                                         "top", "highlight", "rows in view", "total in view"],
                             "value": [cfg.get("project"), run_name, args.measure, args.level, args.month or "all",
                                       args.dc or "all", args.source or "all", cfg["top_n"], ", ".join(highlight),
                                       len(view_df), tables["total"]]})
    extras = {"Locations": resolved, "Unresolved": unresolved, "Checks": checks, "Run info": run_info}
    if res is not None and len(res["mismatches"]):
        extras["State mismatches"] = res["mismatches"]
    aggregate.write_summary(out / "summary.xlsx", tables, extras)

    # Validation summary
    unresolved_names = [f"{r.value} ({r.type})" for r in unresolved.itertuples()]
    print(validation_summary(df, cfg, notes, rows_in_file, unresolved_names if len(locs) else None))
    if res is not None:
        if res["averaged"]:
            print(f"Pincodes averaged (several rows in master): {res['averaged']}")
        notes_ = res["table"][res["table"]["note"].astype(str).str.contains("replaced by boundary", na=False)]
        for r in notes_.itertuples():
            print(f"Note: {r.location_id}: {r.note}")
        for r in res["mismatches"].itertuples():
            print(f"CHECK STATE: {r.location_id} - you gave {r.state_given!r}, pincode/city says {r.state!r} "
                  f"(your state is used; confirm or fix locations.csv)")
    if filtered:
        print(f"View: {len(view_df):,} rows after filters - acceptance checks skipped (they apply to the full data)")
    elif args.measure == "cbm":
        print(format_acceptance(checks))

    # Charts
    views = ["dc_map", "source_map", "density", "flow", "matrix"] if args.view == "all" else [args.view]
    caption = args.caption
    opts = {"size": args.size, "highlight": highlight, "top": cfg["top_n"], "caption": caption}
    made = []
    if "matrix" in views:
        from .render_matrix import render_matrix_html, render_matrix_static
        base = out / "matrix_heatmap"
        made += render_matrix_static(tables["matrix"], base, args.size, set(highlight), caption, settings)
        made.append(render_matrix_html(tables["matrix"], view_df, base, units, rows_key))
    map_views = [v for v in views if v != "matrix"]
    if map_views:
        if len(unresolved):
            print(f"\nMAPS NOT DRAWN: {len(unresolved)} location(s) unresolved - see "
                  f"{out_root / 'unresolved_locations.csv'}")
            for r in unresolved.head(30).itertuples():
                print(f"  - {r.type}: {r.value!r}: {r.reason}")
        elif not boundary.exists():
            print(f"\nMAPS NOT DRAWN: boundary file not found: {boundary}")
        elif not len(locs):
            print("\nMAPS NOT DRAWN: locations.csv is empty")
        else:
            from .render_map import load_boundary, render_html, render_static
            gdf = load_boundary(boundary)
            names = {"dc_map": "dc_volume_map", "source_map": "source_volume_map",
                     "density": "density_map", "flow": "flow_map"}
            if args.by_month:
                if "month" not in view_df:
                    print("ERROR: --by-month needs columns.month", file=sys.stderr)
                    return 2
                key = _month_key(view_df["month"])
                panels = [(str(p.strftime("%b-%y")), view_df[key == p]) for p in sorted(key.dropna().unique())]
            else:
                panels = [("", view_df)]
            for v in map_views:
                base = out / (names[v] + ("_by_month" if args.by_month else ""))
                made += render_static(v, panels, gdf, cfg, opts, base, settings)
                if not args.by_month:
                    made.append(render_html(v, view_df, gdf, cfg, opts, base, units))

    if args.pptx:
        from .render_pptx import insert_image
        pngs = [p for p in made if p.suffix == ".png"]
        if len(views) != 1 or not pngs:
            print("ERROR: --pptx needs one chart: pick it with --view (not 'all')", file=sys.stderr)
            return 2
        deck = insert_image(Path(args.pptx), args.slide, _parse_box(args.box), pngs[0])
        print(f"Inserted {pngs[0].name} into slide {args.slide}: {deck}")

    print(f"\nOutput: {out}")
    for p in [out / "summary.xlsx", *made]:
        print(f"  {p.name}")
    if not checks.empty and (checks["result"] != "PASS").any():
        print("\nRUN FAILED: acceptance check(s) did not pass - " +
              "; ".join(checks.loc[checks["result"] != "PASS", "check"]), file=sys.stderr)
        return 1
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="volheat")
    p.add_argument("--projects-dir", default="projects", help="folder holding project folders (default ./projects)")
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="create a project folder")
    n.add_argument("name")
    n.set_defaults(func=cmd_new)
    r = sub.add_parser("run", help="load, check and render a project")
    r.add_argument("name")
    r.add_argument("--measure", choices=["cbm", "units", "lines", "shipments"], default="cbm",
                   help="cbm = the configured volume column (net of returns)")
    r.add_argument("--level", choices=["dc", "source", "state", "vendor"], default="state",
                   help="rows of the matrix heat map (default state)")
    r.add_argument("--view", choices=["dc_map", "source_map", "density", "flow", "matrix", "all"], default="all")
    r.add_argument("--month", help="Apr-25..Mar-26, or a list: Apr-25,May-25")
    r.add_argument("--by-month", action="store_true", help="one small multiple per month (maps)")
    r.add_argument("--dc", help="only flows into this DC")
    r.add_argument("--source", help="only flows from this source")
    r.add_argument("--top", type=int, help="top N sources on the source map (default from config)")
    r.add_argument("--highlight", help='comma list, replaces config highlight: "Gurugram DC,Bhiwandi DC"')
    r.add_argument("--size", choices=["half", "full"], default="half", help="half 330x254 pt, full 680x254 pt")
    r.add_argument("--caption", help='optional small caption, e.g. "Net inbound CBM, FY25-26"')
    r.add_argument("--run-name", help="output sub-folder name (default run_<date>_<time>)")
    r.add_argument("--pptx", help="deck to insert the chart into (needs --view, --slide, --box)")
    r.add_argument("--slide", type=int, default=1, help="slide number, from 1")
    r.add_argument("--box", default="40,90,330,254", help="x,y,w,h in points")
    r.set_defaults(func=cmd_run)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
