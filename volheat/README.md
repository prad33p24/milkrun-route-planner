# volheat — volume heat maps for logistics network studies

Turns shipment / PO-level volume data into presentation-ready heat maps:
where volume lands (by DC), where it comes from (by source), and who ships to whom.
The code never changes per project: each project is a folder with a `config.yaml`,
a volume file and a `locations.csv`.

**Status:** step 1 of 8 done — project scaffold, loader, cleaning and validation summary.
Aggregations, checks, maps and the full quick start follow.

## Install (once)
```bash
cd volheat
pip install -e .
```

## Try it
```bash
volheat run example_inbound          # made-up data, committed for testing
volheat new my_project               # creates projects/my_project/
```

## Pincode master
Uses the same pincode master as the other GAMANA tools: `data/pincodes.csv`
(19,381 pincodes with latitude, longitude, city, district, state). To use another file, create
`~/.volheat/settings.yaml` with `pincode_master: {file: ..., columns: {...}}`.

## Client data stays local
This repo is public. Only `projects/example_inbound` is committed; every other project folder
(config, data, locations, outputs) is git-ignored and stays on your computer.
