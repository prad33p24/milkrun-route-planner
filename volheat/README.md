# volheat — volume heat maps for logistics network studies

Turns shipment / PO-level volume data into presentation-ready maps and tables:

- **Where does volume land?** DC bubble map
- **Where does it come from?** Source bubble map + density map
- **Who ships to whom?** Source → DC flow map + origin-state × DC matrix

The code never changes per project. Each project is one folder with a `config.yaml`, a volume file
and a `locations.csv`.

---

## 5-minute quick start

You need Python 3.11 or newer.

```bash
git clone https://github.com/prad33p24/milkrun-route-planner.git
cd milkrun-route-planner/volheat
pip install -e ".[maps,pptx]"
```

Try the made-up example:

```bash
volheat run example_inbound
```

It prints a validation summary and the acceptance checks, then writes everything to
`projects/example_inbound/output/run_<date>_<time>/`:

| File | What |
|---|---|
| `dc_volume_map.png / .svg / .html` | One bubble per DC; bubble **area** ∝ volume; labelled with name and volume |
| `source_volume_map.*` | Same for sources: top N plus a "+ N others" note |
| `density_map.*` | Hex-bin surface showing where supply is concentrated |
| `flow_map.*` | Source → DC lines; width and shade ∝ volume; flows under `min_flow_share` are not drawn |
| `matrix_heatmap.*` | Origin state × DC; sorted by total; blanks for zero; row and column totals |
| `summary.xlsx` | Every table behind the charts (by DC, source, state, vendor, matrix, flows, unmapped, checks, locations) |

PNGs are 300 dpi. The HTML files are interactive: hover shows the name, volume, % of total and the
top 3 partners. They work offline.

---

## New project checklist

1. **Create the folder.**
   ```bash
   volheat new my_project
   ```
   This creates `projects/my_project/config.yaml` and `projects/my_project/locations.csv`.
2. **Copy your volume file** (`.csv`, `.xlsx` or `.xlsb`) into that folder.
3. **Fill `config.yaml`:** file name, sheet, header row (the Excel row number of the headers), and
   which column is volume, source and destination. Then add merges, unmapped labels, highlights and
   acceptance checks. See the example project.
4. **Fill `locations.csv`:** one row per DC and one per source.
   ```
   location_id,location_name,type,pincode,city,state,lat,lon
   D025,Gurugram DC,dc,122001,Gurugram,Haryana,,
   Noida,Noida,source,201301,Noida,Uttar Pradesh,,
   ```
   - `location_id` must match the value in the data exactly: the DC code, or the source text.
   - For merged DCs, list the merge name or any member code.
   - `type` is `dc` or `source`.
   - A pincode is enough. Fill lat/lon only to force a position.
5. **Run it.**
   ```bash
   volheat run my_project
   ```
6. **Fix `output/unresolved_locations.csv`** if the run lists any. Maps are not drawn until every
   location resolves; the tool never guesses. Also check any `CHECK STATE` lines.
7. **Re-run.** Lookups are cached in `output/geocode_cache.csv`. You can hand-edit lat/lon there.

---

## Options

```
volheat run <name> [flags]
  --measure cbm|units|lines|shipments   cbm = the configured volume column, net of returns
  --level   state|source|vendor         rows of the matrix (default state)
  --view    dc_map|source_map|density|flow|matrix|all
  --month   Apr-25..Mar-26  or  Apr-25,May-25
  --by-month                            one small multiple per month (maps)
  --dc "<name>"                         only flows into one DC
  --source "<name>"                     only flows from one source
  --top <n>                             top N on the source map
  --highlight "<name>,<name>"           shown in pink (replaces the config list)
  --size half|full                      half-slide 330x254 pt, full-slide 680x254 pt
  --caption "Net inbound CBM, FY25-26"  optional small caption (off by default)
  --run-name <folder>                   output sub-folder (default run_<date>_<time>)
  --pptx deck.pptx --slide 4 --box x,y,w,h
                                        insert the chosen chart (one --view) into a slide,
                                        fitted in the box (points), aspect ratio kept;
                                        saved as deck_volheat.pptx
```

- Acceptance checks run on the full, unfiltered CBM data. If any check fails, the run exits with
  code 1 and names the failing checks. Filtered views skip the checks.
- Check metrics: `rows`, `total`, `dc_count`, `source_count`, `dc_volume`, `dc_share`,
  `source_volume`, `source_share`, `state_volume`, `state_share`, `matrix` (filter state + dc),
  `unmapped`, `unmapped_share`. Shares are fractions (0.520 = 52.0%).
- `--measure shipments` counts distinct `columns.shipment_id` when that column is configured;
  otherwise it counts lines.

---

## Rules built in

- **Net volume:** volume × −1 where the sign column is in `negative_values`, otherwise × 1.
- **Merges:** `merge_locations` is applied before any totals. It matches DC codes or DC names.
- **Unmapped sources:** stay in the totals, are left off the maps, and are reported as
  "Unmapped: X (Y%)". Labels such as `NA` stay text; they are never read as empty.
- **Location lookup order:**
  1. lat/lon in `locations.csv`;
  2. pincode in the master (mean lat/lon if a pincode appears more than once);
  3. city, then district, within the stated state: exact match, then fuzzy (≥ 90);
  4. unresolved: reported, and maps are not drawn.
- **State:** the state you give in `locations.csv` is used. If the lookup disagrees, the run prints
  `CHECK STATE` and writes a "State mismatches" sheet.
- **Look:**
  - navy `#1E1450`, pink `#FF2261` for highlights, green `#00E68C` for secondary marks, grey
    `#B8BAD0`, light background `#F3F3F8`;
  - the heat scale runs from `#F3F3F8` to `#1E1450` (single hue);
  - no titles inside images; no legends on labelled bubbles; the matrix gets a slim colour bar.
- **Numbers:** Indian grouping (2,22,467). Volume has no decimals; percentages have one decimal.

---

## Data files

- **Pincode master:** `data/pincodes.csv`. It's the same 19,381-pincode master the other GAMANA
  tools use. 14 pincodes there have the state "North Eastern"; for those, volheat takes the state
  from the boundary file and logs it.
- **State boundaries:** `data/india_states.geojson`. It shows India's official external boundary and
  is simplified from [DataMeet India maps](https://github.com/datameet/maps) (States/Admin2),
  © DataMeet community, CC BY 4.0.
- **Override either file** with `~/.volheat/settings.yaml`. Relative paths there are relative to this
  folder.
  ```yaml
  pincode_master:
    file: "data/pincodes.csv"
    columns: {pincode: pincode, lat: latitude, lon: longitude, city: city, district: district, state: state}
  boundary_file: "data/india_states.geojson"
  fonts: {label: "Pilat Demi", body: "Pilat Light", fallback: "Arial"}
  ```
- **Fonts:** Pilat Demi for labels and Pilat Light for body text, when installed. Otherwise Arial
  (or DejaVu Sans), with a one-time warning.

## Client data stays local

This repo is public. Only `projects/example_inbound` (made-up data) is committed. Every other
project folder, and all outputs, are git-ignored and stay on your computer.

## Tests

```bash
pip install -e ".[maps,pptx,dev]"
python -m pytest -q
```
