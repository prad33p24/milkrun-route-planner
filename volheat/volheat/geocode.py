"""Location -> lat, lon, state, using the shared pincode master.

Order (first that works wins):
  1. lat/lon given in locations.csv
  2. pincode -> pincode master (mean lat/lon if a pincode has several rows)
  3. city, then district -> master: exact match first, then fuzzy (rapidfuzz >= 90),
     only within the stated state
  4. otherwise unresolved -> output/unresolved_locations.csv (maps are not drawn; never guess)

Results are cached in output/geocode_cache.csv. Re-runs read the cache first, so a
row can be checked and hand-edited there (edit lat/lon, keep method = "cache").
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process

from .settings import load_settings, resolve_path

LOC_COLUMNS = ["location_id", "location_name", "type", "pincode", "city", "state", "lat", "lon"]
CACHE_COLUMNS = ["location_id", "location_name", "type", "pincode", "city", "state_given",
                 "lat", "lon", "state", "method", "note"]


def norm_state(s) -> str:
    s = str(s or "").lower().replace("&", "and")
    s = re.sub(r"[^a-z ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_place(s) -> str:
    s = str(s or "").lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


@lru_cache(maxsize=2)
def _master(path: str, cols: tuple) -> tuple[pd.DataFrame, int]:
    c = dict(cols)
    m = pd.read_csv(path, dtype=str, keep_default_na=False)
    need = ["pincode", "lat", "lon", "state"]
    missing = [c[k] for k in need if c.get(k) not in m.columns]
    if missing:
        raise ValueError(f"Pincode master {path} is missing columns {missing}; columns are {list(m.columns)}")
    out = pd.DataFrame({
        "pincode": m[c["pincode"]].str.strip(),
        "lat": pd.to_numeric(m[c["lat"]], errors="coerce"),
        "lon": pd.to_numeric(m[c["lon"]], errors="coerce"),
        "city": m[c["city"]] if c.get("city") in m else "",
        "district": m[c["district"]] if c.get("district") in m else "",
        "state": m[c["state"]],
    })
    out = out[(out.lat.notna()) & (out.lon.notna()) & (out.lat != 0) & (out.lon != 0)]
    dup = out["pincode"].duplicated(keep=False)
    averaged = int(out.loc[dup, "pincode"].nunique())
    agg = out.groupby("pincode").agg(lat=("lat", "mean"), lon=("lon", "mean"),
                                    city=("city", "first"), district=("district", "first"),
                                    state=("state", "first")).reset_index()
    agg["state_n"] = agg["state"].map(norm_state)
    agg["city_n"] = agg["city"].map(norm_place)
    agg["district_n"] = agg["district"].map(norm_place)
    return agg, averaged


def load_master():
    st = load_settings()
    pm = st["pincode_master"]
    path = resolve_path(pm["file"])
    if not path.exists():
        raise FileNotFoundError(f"Pincode master not found: {path}")
    return _master(str(path), tuple(sorted(pm["columns"].items())))


class StateLookup:
    """Point-in-polygon state from the boundary file (for master rows with no real state)."""

    def __init__(self, boundary_path: Path | None):
        self.gdf = None
        if boundary_path and boundary_path.exists():
            import geopandas as gpd
            self.gdf = gpd.read_file(boundary_path)
            self.names = {norm_state(s): s for s in self.gdf["state"]}

    def known(self, state: str) -> bool:
        return self.gdf is None or norm_state(state) in self.names

    def at(self, lat, lon) -> str:
        if self.gdf is None:
            return ""
        from shapely.geometry import Point
        hit = self.gdf[self.gdf.contains(Point(lon, lat))]
        return hit["state"].iat[0] if len(hit) else ""


def _clean_locations(locs: pd.DataFrame) -> pd.DataFrame:
    for c in LOC_COLUMNS:
        if c not in locs:
            locs[c] = ""
    locs = locs[LOC_COLUMNS].copy()
    for c in ("location_id", "location_name", "type", "pincode", "city", "state"):
        locs[c] = locs[c].astype("string").fillna("").str.strip()
    locs["pincode"] = locs["pincode"].str.replace(r"\.0$", "", regex=True)
    locs["type"] = locs["type"].str.lower()
    locs["lat"] = pd.to_numeric(locs["lat"], errors="coerce")
    locs["lon"] = pd.to_numeric(locs["lon"], errors="coerce")
    return locs


def read_locations(project_dir: Path) -> pd.DataFrame:
    p = project_dir / "locations.csv"
    if not p.exists():
        return _clean_locations(pd.DataFrame(columns=LOC_COLUMNS))
    return _clean_locations(pd.read_csv(p, dtype=str, keep_default_na=False))


def _match_name(name: str, state_n: str, master: pd.DataFrame):
    """Exact then fuzzy match of a city/district name within one state."""
    pool = master[master.state_n == state_n] if state_n else master.iloc[0:0]
    if not name or pool.empty:
        return None
    n = norm_place(name)
    for col in ("city_n", "district_n"):
        hit = pool[pool[col] == n]
        if len(hit):
            return hit.lat.mean(), hit.lon.mean(), hit.state.iat[0], f"{col[:-2]} exact"
    for col in ("city_n", "district_n"):
        choices = pool[col].unique().tolist()
        best = process.extractOne(n, choices, scorer=fuzz.ratio, score_cutoff=90)
        if best:
            hit = pool[pool[col] == best[0]]
            return hit.lat.mean(), hit.lon.mean(), hit.state.iat[0], f"{col[:-2]} fuzzy {best[1]:.0f}: {best[0]}"
    return None


def resolve(locs: pd.DataFrame, out_dir: Path, boundary_path: Path | None) -> dict:
    """Resolve every row of locations.csv. Returns resolved table, unresolved rows,
    state mismatches and a note on averaged pincodes."""
    master, averaged = load_master()
    states = StateLookup(boundary_path)
    by_pin = master.set_index("pincode")
    cache_path = out_dir / "geocode_cache.csv"
    cache = {}
    if cache_path.exists():
        c = pd.read_csv(cache_path, dtype=str, keep_default_na=False)
        for _, r in c.iterrows():
            cache[(r.location_id, r.type, r.pincode, r.city, r.state_given)] = r

    rows = []
    for _, r in locs.iterrows():
        key = (r.location_id, r.type, r.pincode, r.city, r.state)
        base = {"location_id": r.location_id, "location_name": r.location_name, "type": r.type,
                "pincode": r.pincode, "city": r.city, "state_given": r.state}
        c = cache.get(key)
        if c is not None and str(c.lat) not in ("", "nan") and str(c.lon) not in ("", "nan"):
            rows.append({**base, "lat": float(c.lat), "lon": float(c.lon), "state": c.state,
                         "method": "cache", "note": c.note})
            continue
        res = None
        if pd.notna(r.lat) and pd.notna(r.lon):
            st = states.at(r.lat, r.lon) or r.state
            res = (r.lat, r.lon, st, "lat/lon given", "")
        elif r.pincode and r.pincode in by_pin.index:
            m = by_pin.loc[r.pincode]
            st, note = m.state, ""
            if not states.known(st):
                found = states.at(m.lat, m.lon)
                note = f"master state {st!r} replaced by boundary state {found!r}"
                st = found or st
            res = (m.lat, m.lon, st, "pincode", note)
        else:
            hit = _match_name(r.city, norm_state(r.state), master)
            if hit:
                res = (hit[0], hit[1], hit[2], hit[3],
                       "pincode not in master" if r.pincode else "")
        if res:
            rows.append({**base, "lat": float(res[0]), "lon": float(res[1]), "state": res[2],
                         "method": res[3], "note": res[4]})
        else:
            why = ("pincode not in master and no city match in the stated state" if r.pincode
                   else "no pincode; city not found in the stated state" if r.city else "no pincode, city or lat/lon")
            rows.append({**base, "lat": None, "lon": None, "state": "", "method": "unresolved", "note": why})

    table = pd.DataFrame(rows, columns=CACHE_COLUMNS)
    out_dir.mkdir(parents=True, exist_ok=True)
    table[table.method != "unresolved"].to_csv(cache_path, index=False)
    unresolved = table[table.method == "unresolved"]
    mism = table[(table.method != "unresolved") & (table.state_given != "") &
                 (table.state_given.map(norm_state) != table.state.map(norm_state))]
    return {"table": table, "unresolved": unresolved, "mismatches": mism, "averaged": averaged}


def attach(df: pd.DataFrame, locs_resolved: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, list[dict]]:
    """Add source/DC coordinates and source_state to the clean data.

    A data value matches locations.csv by location_id, else by location_name. A merged DC
    (merge_locations) may be listed under the merge name or any of its member codes.
    Returns the data and a list of data values with no usable location."""
    t = locs_resolved
    missing = []

    def lookup(kind: str, values, aliases: dict | None = None):
        sub = t[t.type == kind]
        by_id = {r.location_id: r for r in sub.itertuples()}
        by_name = {r.location_name: r for r in sub.itertuples() if r.location_name}
        out = {}
        for v in values:
            cands = [v] + list((aliases or {}).get(v, []))
            hit = next((by_id.get(c) or by_name.get(c) for c in cands if (by_id.get(c) or by_name.get(c))), None)
            if hit is None or hit.method == "unresolved":
                out[v] = (None, None, getattr(hit, "state_given", "") if hit is not None else "")
                if v != "":
                    missing.append({"type": kind, "value": v,
                                    "reason": "not in locations.csv" if hit is None else hit.note})
            else:
                # the state you gave wins; disagreements are reported as mismatches
                out[v] = (hit.lat, hit.lon, hit.state_given or hit.state)
        return out

    merges = {k: [str(m) for m in v] for k, v in (cfg.get("merge_locations") or {}).items()}
    dcs = lookup("dc", df["dc"].unique(), merges)
    mapped_sources = df.loc[~df["unmapped"], "source"].unique()
    srcs = lookup("source", mapped_sources)
    df = df.copy()
    df["dc_lat"] = df["dc"].map(lambda v: dcs[v][0])
    df["dc_lon"] = df["dc"].map(lambda v: dcs[v][1])
    df["src_lat"] = df["source"].map(lambda v: srcs.get(v, (None,))[0])
    df["src_lon"] = df["source"].map(lambda v: srcs.get(v, (None, None))[1])
    st = df["source"].map(lambda v: srcs.get(v, (None, None, ""))[2] or "")
    df["source_state"] = st.where(st != "", "Unresolved")
    df.loc[df["unmapped"], "source_state"] = "Unmapped"
    return df, missing
