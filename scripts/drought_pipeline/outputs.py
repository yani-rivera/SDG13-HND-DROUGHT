"""GIS-ready outputs: multi-band GeoTIFFs and CSV tables (utf-8-sig)."""

import csv
from pathlib import Path

import numpy as np
import rasterio


def write_geotiff(path, grid, bands):
    """bands: list of (name, array). Band names are stored as descriptions."""
    path = Path(path)
    with rasterio.open(path, "w", driver="GTiff", height=grid.height, width=grid.width,
                       count=len(bands), dtype="float32", crs=grid.crs,
                       transform=grid.transform, nodata=np.nan, compress="deflate") as dst:
        for i, (name, arr) in enumerate(bands, start=1):
            dst.write(np.asarray(arr, dtype="float32"), i)
            dst.set_band_description(i, name)
    return str(path)


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return str(path)
