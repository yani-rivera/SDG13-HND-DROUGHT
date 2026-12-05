"""Write synthetic test data (not real) so the whole series runs offline:

  data/test/dem.tif                       a valley between two ridges
  data/test/ndvi/ndvi_<year>.tif          greener normal years, browner target year
  data/test/rain/rain_<year>_<MM>.tif     ~5 km cells, a dry target year
  data/test/temperature/temp_<year>_<MM>.tif   ~9 km cells, a warm target year

Usage:  python tests/make_synthetic.py
"""

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parent.parent / "data" / "test"
W, S, E, N = -88.6, 13.9, -87.35, 15.1        # covers the region in catalogs/areas.csv
VALLEY_LON = -87.98
RNG = np.random.default_rng(42)


def write(path, arr, res):
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1],
                       count=1, dtype="float32", crs="EPSG:4326",
                       transform=from_origin(W, N, res, res), nodata=np.nan,
                       compress="deflate") as dst:
        dst.write(arr.astype("float32"), 1)


def lonlat(res):
    lons = np.arange(W + res / 2, E, res)
    lats = np.arange(N - res / 2, S, -res)
    return np.meshgrid(lons, lats)


def main():
    lon, lat = lonlat(0.0009)                                  # ~100 m
    dist = np.abs(lon - (VALLEY_LON + 0.03 * np.sin((lat - 14.5) * 8)))
    elev = 600 + 1500 * (1 - np.exp(-(dist / 0.12) ** 2)) + 60 * np.sin(lon * 90) * np.cos(lat * 70)
    write(ROOT / "dem.tif", elev, 0.0009)

    lon, lat = lonlat(0.0009)
    dist = np.abs(lon - VALLEY_LON)
    base = 0.55 + 0.2 * np.exp(-(dist / 0.05) ** 2)           # floor greener (irrigated)
    for y in list(range(2019, 2026)) + [2026]:
        drop = 0.18 * np.exp(-(dist / 0.06) ** 2) if y == 2026 else 0.0
        ndvi = base - drop + RNG.normal(0, 0.03, base.shape)
        write(ROOT / "ndvi" / f"ndvi_{y}.tif", np.clip(ndvi, -1, 1), 0.0009)

    lon, lat = lonlat(0.05)
    months = [5, 6, 7, 8, 9, 10]
    clim_r = {5: 120, 6: 220, 7: 150, 8: 160, 9: 240, 10: 180}
    for y in list(range(1991, 2021)) + [2026]:
        for m in months:
            if y == 2026 and m == 10:
                continue                                       # "not published yet"
            factor = 0.55 + 0.25 * (lat - S) / (N - S) if y == 2026 else RNG.normal(1, 0.12)
            rain = clim_r[m] * (1 + 0.3 * (lat - 14.5)) * factor
            write(ROOT / "rain" / f"rain_{y}_{m:02d}.tif", np.maximum(rain, 0), 0.05)

    lon, lat = lonlat(0.1)
    for y in list(range(1991, 2021)) + [2026]:
        for m in months:
            if y == 2026 and m == 10:
                continue
            t = 24 - 3 * (lat - 14.5) + RNG.normal(0, 0.3) + (1.4 if y == 2026 else 0)
            write(ROOT / "temperature" / f"temp_{y}_{m:02d}.tif", np.full(lon.shape, t) +
                  0.4 * np.sin(lon * 6), 0.1)
    print(f"synthetic test data written to {ROOT}")


if __name__ == "__main__":
    main()
