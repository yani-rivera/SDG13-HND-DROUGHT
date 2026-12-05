"""Load the YAML config and the catalogs (areas and places).

Place names, boxes and points live only in catalogs/, never in code or config.
"""

import csv
import re
from pathlib import Path

import yaml

ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
COMPARED = ("ndvi", "rain", "temperature")   # maps compared against a normal
MAPS = COMPARED + ("image",)


def load_config(path):
    path = Path(path)
    with path.open(encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["_config_path"] = str(path.resolve())
    cfg["_project_root"] = str(path.resolve().parent.parent)
    check_config(cfg)
    return cfg


def check_config(cfg):
    """Fail early, before any download, on settings that would break later."""
    for key in ("area_id", "region_id"):
        if not ID_RE.match(str(cfg.get(key, ""))):
            raise ValueError(f"{key} {cfg.get(key)!r}: use only letters, digits, - and _")
    p = cfg["period"]
    months = p["months"]
    if not months or any(not (1 <= int(m) <= 12) for m in months):
        raise ValueError("period.months must be month numbers 1-12")
    for name in COMPARED:
        lo, hi = cfg[name]["normal_years"]
        if not lo <= hi:
            raise ValueError(f"{name}.normal_years must be [first, last]")
        if lo <= int(p["target_year"]) <= hi:
            raise ValueError(f"{name}.normal_years must not include the target year")
    bad = [m for m in cfg.get("maps", MAPS) if m not in MAPS]
    if bad:
        raise ValueError(f"maps: unknown {bad}; choose from {list(MAPS)}")
    n = cfg["ndvi"]
    if float(n.get("cloud_buffer_m", 60)) < 0:
        raise ValueError("ndvi.cloud_buffer_m must be 0 or more")
    if int(n["max_items_per_year"]) < 1:
        raise ValueError("ndvi.max_items_per_year must be at least 1")
    if "image" in cfg.get("maps", MAPS):
        check_imagery(cfg.get("imagery"))


def check_imagery(icfg):
    if not icfg:
        raise ValueError("maps lists image, but the config has no imagery: section")
    if float(icfg["resolution_m"]) < 10:
        raise ValueError("imagery.resolution_m: Sentinel-2 is 10 m at best")
    for view in ("true_color", "false_color"):
        v = icfg[view]
        lo, hi = v.get("stretch_percentiles", [2, 98])
        if not 0 <= lo < hi <= 100:
            raise ValueError(f"imagery.{view}.stretch_percentiles must be [low, high] in 0-100")
        if float(v.get("gamma", 1.0)) <= 0:
            raise ValueError(f"imagery.{view}.gamma must be above 0")


def resolve(cfg, relative):
    """Resolve a config path relative to the project root."""
    p = Path(relative)
    return p if p.is_absolute() else Path(cfg["_project_root"]) / p


def _float_or_none(v):
    v = (v or "").strip()
    return float(v) if v else None


def load_area(cfg, area_id):
    """Catalog row for an area, numeric fields cast and checked."""
    if not ID_RE.match(str(area_id)):
        raise ValueError(f"area_id {area_id!r}: use only letters, digits, - and _")
    catalog = resolve(cfg, cfg["areas_catalog"])
    with catalog.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row["area_id"] != area_id:
                continue
            for k in ("west", "south", "east", "north"):
                row[k] = float(row[k])
            row["utm_epsg"] = int(row["utm_epsg"])
            row["floor_max_m"] = _float_or_none(row.get("floor_max_m"))
            if not (-180 <= row["west"] < row["east"] <= 180
                    and -90 <= row["south"] < row["north"] <= 90):
                raise ValueError(f"area {area_id}: bounding box is not valid WGS84")
            if not (32601 <= row["utm_epsg"] <= 32660 or 32701 <= row["utm_epsg"] <= 32760):
                raise ValueError(f"area {area_id}: utm_epsg is not a WGS84 UTM zone")
            return row
    raise KeyError(f"area_id {area_id!r} not found in {catalog}")


def load_places(cfg, area_id):
    """Places to label on a map: rows whose area_ids list includes this area."""
    path = cfg.get("places_catalog")
    if not path:
        return []
    out = []
    with resolve(cfg, path).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if area_id in [a.strip() for a in row.get("area_ids", "").split(";")]:
                out.append({"name": row["name"], "lon": float(row["lon"]),
                            "lat": float(row["lat"])})
    return out


def cache_folders(cfg):
    """Cache folders of this pipeline, for the cache record (cache.py). `tag` = the settings
    tag that current satellite composites carry; None for data that has no such settings."""
    from .sentinel2 import selection_tag
    tag = selection_tag(cfg["ndvi"])
    out = [{"dataset": "relief", "dir": resolve(cfg, cfg["dem"]["cache_dir"]), "tag": None},
           {"dataset": "ndvi", "dir": resolve(cfg, cfg["ndvi"]["cache_dir"]), "tag": tag},
           {"dataset": "rain", "dir": resolve(cfg, cfg["rain"]["cache_dir"]), "tag": None},
           {"dataset": "temperature", "dir": resolve(cfg, cfg["temperature"]["cache_dir"]), "tag": None}]
    if cfg.get("imagery"):
        out.append({"dataset": "image", "dir": resolve(cfg, cfg["imagery"]["cache_dir"]), "tag": tag})
    return out


def manifest_path(cfg):
    return resolve(cfg, (cfg.get("cache") or {}).get("manifest", "data/raw/cache_manifest.csv"))
