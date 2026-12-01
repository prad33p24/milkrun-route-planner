# GAMANA — notes for Claude

GAMANA is a suite of free, browser-only supply-chain tools, hosted on GitHub Pages at
https://prad33p24.github.io/milkrun-route-planner/ (repo `prad33p24/milkrun-route-planner`, **public**).
Owner: Pradeep (logistics background, not a developer) — explain in plain language, step by step.

## Rules

- Everything runs in the browser: plain HTML + JS, no backend, no build step (except Loading Simulation).
  Libraries only from CDNs (Leaflet for maps, SheetJS for Excel, etc.).
- **Public repo**: never commit company names, customer data, or real company files. Data the user
  uploads stays in their browser.
- **Push to `main` = live site** within ~1 min. Only push when Pradeep asks.
- Keep the shared look of the suite (hub cards in `index.html`, each tool has its own accent colour).
- Distances: haversine × 1.3 road factor (same as the Agentic Solution project).

## Tools

| File | Tool |
|---|---|
| `index.html` | Hub page linking all tools (one card per tool) |
| `milkrun-planner.html` | Milkrun Route Planner. **Min Pincodes per Cluster is a hard minimum** — clusters below it are excluded and produce no route output ("minimum means minimum, no compromise"). **Repeated destination pincodes are separate drops**, not duplicates: each repeat is placed 5 km **road distance** from the others (`repeatDropOffset`). **All drops of one pincode always stay in the same cluster** (clustering moves whole pincode groups; `keepPincodesTogether` is the safety net). Same rules in `kmeans.html` and `hybrid.html` (there via `keepPincodesTogether` after clustering). **Settings all default to 0 = not applied** (no min, no cap, no weight floor, no grid, no time). **Anchor customers** = 3–5 shipments/week: marked via the Anchor Pincodes box, else the template's 7th column *Customer Type (Anchor/Regular)*, else auto-Anchor when Shipments/Year ≥ 156. Shown per drop and as anchor count per cluster (screen + Excel). **Min Anchor Customers per Route** (default 0 = off, `enforceMinAnchors`): a short route first borrows the closest spare anchor pincode from a nearby route (donor keeps its own minimum and Min Pincodes), else merges with the nearest route that has anchors; nearby = grid-adjacent when a grid is set; respects Max Pincodes + Deviation. Routes still short are kept and flagged "below anchor minimum" (not excluded) **Min Weight/Trip** applies only to routes >500 km (route km to the last drop): boxes >500–1000, >1000–1500, >1500 km; up to 500 km = no weight floor |
| `kmeans.html`, `hybrid.html` | Route planner variants |
| `milkrun-calc.html` | Milkrun Calculation |
| `district-mapper.html` | Cluster Grid (fixed-grid pincode binning) |
| `centroid-mapper.html` | Centroid Mapper — **one input file, 4 columns** (origin & destination in the same file) |
| `distance-calculator.html` | Distance Calculator — origin & destination pincodes. Has its own hub card in `index.html` |
| `loading-simulation/` | Loading Simulation — **built output** served by the site (don't edit by hand) |
| `volume-heatmap.html` | **Volume Heat Map** (browser version of volheat): upload volume file (.xlsb/.xlsx/.csv, sheet + header row), map columns, load/save settings as the same config.yaml (js-yaml), upload locations.csv (template pre-filled with DCs & sources), then DC / source bubble maps, density, flows and state × DC matrix with Plotly on the India boundary; PNG at 300 dpi for the slide size, SVG, HTML, summary.xlsx; same acceptance checks and rules as volheat. Loads `volheat/data/pincodes_min.json` (compact master) and `volheat/data/india_states.geojson`. Hub card colour #FF2261 |
| `volheat/` | **volheat** — Python command-line tool (not a web page): volume heat maps (DC / source bubble maps, density, flows, state × DC matrix) from PO/shipment data. Uses the shared pincode master copied to `volheat/data/pincodes.csv`. State boundaries `volheat/data/india_states.geojson` (DataMeet, India's official boundary, CC BY 4.0). Only the made-up `projects/example_inbound` is committed; client project folders are git-ignored (public repo). Outputs: bubble/density/flow maps + matrix as PNG/SVG/HTML, summary.xlsx, acceptance checks (run exits 1 on a failed check), optional pptx insert. Tests: `cd volheat && python -m pytest -q`. Usage in `volheat/README.md` |
| `loading-simulation-src/` | Loading Simulation **source** (React + TypeScript + Three.js, Vite) |

## Loading Simulation (summary of agreed behaviour)

3D container loading (TypeScript port of py3dbp). Height always vertical; full-support stacking only;
highest-quantity cargo group loads first; per cargo type it simulates both floor orientations and keeps
the better one; colours by cargo name; container borders. PDF export: top / side / bottom / 3D views,
CFT, weight, box counts, and "cm used / cm left" ticks (not %). Vite `base` is
`/milkrun-route-planner/loading-simulation/`. To change it: edit `loading-simulation-src/frontend/src/`, then
```bash
cd loading-simulation-src/frontend && npm ci && npm run build
rm -rf ../../loading-simulation && cp -r dist ../../loading-simulation
```
and commit both folders together. Engine: `src/engine/` (binPacker, pack, orientationAnalysis, pdfExport).

## Local-only files (not committed, laptop only)

`PINCODE_Master_V1_Jun26.xlsx`, `india_pincodes_master.csv`, `Milkrun Routing*.csv`, `milkrun_tool.html`,
`venv/` — working files; don't commit them.
