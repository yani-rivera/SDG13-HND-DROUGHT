"""NDVI season composites: Sentinel-2 L2A from Microsoft Planetary Computer, or local files.

For each year, the scenes of the chosen months over the area are read onto the map grid
(only the window, at the grid resolution), clouds/shadows masked with the scene
classification (SCL), and combined into a per-pixel median NDVI. The normal is the median
of the yearly composites. Each yearly composite is cached as a GeoTIFF.

Sentinel-2 processing baseline 04.00 (from 25 Jan 2022) adds an offset of -1000 to the
reflectance values; it is removed here so all years are comparable. Scene search and band
reading are shared with the satellite images (sentinel2.py), so both use the same scenes.
"""

from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling

from .cache import touch
from .config import resolve
from .grid import to_grid
from .sentinel2 import (boa_offset, clear_mask, gdal_env, median_of_clear, read_on_grid,
                        search, selection_tag, tile_summary)


def _scene_ndvi(item, grid, ncfg):
    red = read_on_grid(item.assets["B04"].href, grid, Resampling.bilinear)
    nir = read_on_grid(item.assets["B08"].href, grid, Resampling.bilinear)
    clear = clear_mask(item, grid, ncfg)
    off = boa_offset(item)
    red, nir = red - off, nir - off
    valid = (red > 0) & (nir > 0) & clear
    with np.errstate(invalid="ignore", divide="ignore"):
        ndvi = (nir - red) / (nir + red)
    ndvi[~valid] = np.nan
    return ndvi


def _write(arr, grid, path):
    tmp = Path(path).with_suffix(".part.tif")
    try:
        with rasterio.open(tmp, "w", driver="GTiff", height=grid.height, width=grid.width,
                           count=1, dtype="float32", crs=grid.crs, transform=grid.transform,
                           nodata=np.nan, compress="deflate") as dst:
            dst.write(arr.astype("float32"), 1)
        Path(tmp).replace(path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _year_composite(cfg, area, grid, year, months, refresh):
    ncfg = cfg["ndvi"]
    cache = resolve(cfg, ncfg["cache_dir"])
    cache.mkdir(parents=True, exist_ok=True)
    out = cache / (f"ndvi_{area['area_id']}_{year}_m{'-'.join(map(str, months))}_"
                   f"{int(grid.cell_m)}m_{selection_tag(ncfg)}.tif")
    ids_file = out.with_name(out.stem + "_scenes.txt")
    if out.exists() and not refresh:
        ids = ids_file.read_text(encoding="utf-8").split() if ids_file.exists() else []
        touch(out)
        touch(ids_file)
        return to_grid(out, grid, "nearest"), [f"cache:{out.name}"] + ids
    items = search(ncfg, area, year, months)
    if not items:
        print(f"      ndvi {year}: no scenes under {ncfg['max_cloud_pct']} % cloud")
        return None, []
    print(f"      ndvi {year}: {len(items)} scene(s); per tile: "
          + tile_summary(items))
    with gdal_env():
        stack = np.stack([_scene_ndvi(it, grid, ncfg) for it in items])
    comp = median_of_clear(stack, axis=0)
    _write(comp, grid, out)
    ids_file.write_text("\n".join(it.id for it in items) + "\n", encoding="utf-8")
    touch(out)
    touch(ids_file)
    return comp, [it.id for it in items]


def ndvi_season(cfg, area, grid, target_year, months, refresh=False):
    """(target composite, normal composite, info) on the grid."""
    ncfg = cfg["ndvi"]
    lo, hi = ncfg["normal_years"]
    if ncfg["source"] == "local":
        folder = resolve(cfg, ncfg["local_dir"])
        def load(y):
            p = folder / f"ndvi_{y}.tif"
            return (to_grid(p, grid, "bilinear"), [str(p)]) if p.exists() else (None, [])
    elif ncfg["source"] == "planetary_computer":
        def load(y):
            return _year_composite(cfg, area, grid, y, months, refresh)
    else:
        raise ValueError(f"unknown ndvi.source {ncfg['source']!r}")
    target, src_t = load(target_year)
    if target is None:
        raise RuntimeError(f"no NDVI for {target_year}")
    normals, sources, years_used = [], list(src_t), []
    for y in range(lo, hi + 1):
        comp, src = load(y)
        if comp is not None:
            normals.append(comp)
            sources += src
            years_used.append(y)
    if not normals:
        raise RuntimeError(f"no NDVI for the normal years {lo}-{hi}")
    normal = median_of_clear(np.stack(normals), axis=0)
    by_year = dict(zip(years_used, normals))
    by_year[target_year] = target
    return target, normal, {"normal_years_used": years_used, "sources": sources,
                            "by_year": by_year}
