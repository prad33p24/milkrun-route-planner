"""Global settings in ~/.volheat/settings.yaml (set once, not per project)."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

SETTINGS_PATH = Path(os.environ.get("VOLHEAT_SETTINGS", Path.home() / ".volheat" / "settings.yaml"))
TOOL_ROOT = Path(__file__).resolve().parent.parent   # the volheat/ folder in the repo

# Default: the same pincode master every GAMANA tool uses (19,381 pincodes),
# kept at data/pincodes.csv. settings.yaml can point elsewhere.
DEFAULTS = {
    "pincode_master": {
        "file": "data/pincodes.csv",
        "columns": {"pincode": "pincode", "lat": "latitude", "lon": "longitude",
                    "city": "city", "district": "district", "state": "state"},
    },
    "boundary_file": "data/india_states.geojson",
    "fonts": {"label": "Pilat Demi", "body": "Pilat Light", "fallback": "Arial"},
}


def load_settings() -> dict:
    data = {}
    if SETTINGS_PATH.exists():
        data = yaml.safe_load(SETTINGS_PATH.read_text()) or {}
    out = {**DEFAULTS, **data}
    out["fonts"] = {**DEFAULTS["fonts"], **(data.get("fonts") or {})}
    pm = {**DEFAULTS["pincode_master"], **(data.get("pincode_master") or {})}
    pm["columns"] = {**DEFAULTS["pincode_master"]["columns"], **(pm.get("columns") or {})}
    out["pincode_master"] = pm
    return out


def resolve_path(p: str | Path) -> Path:
    """Relative paths in settings are relative to the volheat tool folder."""
    p = Path(p).expanduser()
    return p if p.is_absolute() else TOOL_ROOT / p
