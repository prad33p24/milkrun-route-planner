"""Command line: `volheat new <name>`, `volheat run <name> [flags]`."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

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


def cmd_run(args) -> int:
    d = projects_root(args) / args.name
    try:
        df, cfg, notes, rows_in_file = load.load_project(d)
    except load.ConfigError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    print(validation_summary(df, cfg, notes, rows_in_file))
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
    r.set_defaults(func=cmd_run)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
