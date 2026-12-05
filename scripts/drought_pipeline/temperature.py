"""Monthly mean air temperature (2 m): ERA5-Land from the Copernicus Climate Data Store,
or local GeoTIFFs, in °C.

ERA5-Land needs a free CDS account. cdsapi reads the key from the environment variables
CDSAPI_URL and CDSAPI_KEY (e.g. set as conda env config vars) or from ~/.cdsapirc.
One request covers all years and months; it is cached, then split into one GeoTIFF per
month like the other sources.
"""

import zipfile
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

from .cache import touch
from .config import resolve
from .monthly import bbox_tag, month_path, year_months

MARGIN_DEG = 0.2          # ERA5-Land cells are 0.1 deg; pad so the edges interpolate


def _request(tcfg, region, years, months, target):
    import cdsapi                                  # only needed for this source
    area = [round(region["north"] + MARGIN_DEG, 2), round(region["west"] - MARGIN_DEG, 2),
            round(region["south"] - MARGIN_DEG, 2), round(region["east"] + MARGIN_DEG, 2)]
    print(f"      temperature: requesting ERA5-Land ({len(years)} years x {len(months)} "
          f"months) from the CDS - this can take a few minutes")
    cdsapi.Client().retrieve(tcfg["dataset"], {
        "product_type": ["monthly_averaged_reanalysis"],
        "variable": [tcfg["variable"]],
        "year": [str(y) for y in years],
        "month": [f"{m:02d}" for m in months],
        "time": ["00:00"],
        "area": area,
        "data_format": "netcdf",
        "download_format": "unarchived",
    }, str(target))


def _netcdf_file(path):
    """The CDS sometimes wraps NetCDF in a zip; return the .nc inside if so."""
    path = Path(path)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.endswith(".nc")]
            if not names:
                raise RuntimeError(f"{path} is a zip without a NetCDF file")
            out = path.with_name(path.stem + "_unzipped.nc")
            out.write_bytes(z.read(names[0]))
            return out
    return path


def _split_to_months(nc_path, cache, tag, variable_short="t2m"):
    import xarray as xr
    written = {}
    with xr.open_dataset(_netcdf_file(nc_path)) as ds:
        var = variable_short if variable_short in ds else list(ds.data_vars)[0]
        da = ds[var]
        tdim = "valid_time" if "valid_time" in da.dims else "time"
        lat, lon = da["latitude"].values, da["longitude"].values
        if lat[0] < lat[-1]:                       # make rows run north to south
            da = da.isel(latitude=slice(None, None, -1))
            lat = lat[::-1]
        res = float(abs(lon[1] - lon[0]))
        transform = from_origin(float(lon.min()) - res / 2, float(lat.max()) + res / 2,
                                res, res)
        for i, t in enumerate(da[tdim].values):
            ts = np.datetime64(t, "M").astype(object)
            arr = da.isel({tdim: i}).values.astype("float32")
            if arr.ndim == 3:                      # an extra expver/number dimension
                arr = np.nanmean(arr, axis=0)
            arr = arr - 273.15                     # kelvin -> °C
            out = month_path(cache, "era5land_t2m", ts.year, ts.month, tag)
            with rasterio.open(out, "w", driver="GTiff", height=arr.shape[0],
                               width=arr.shape[1], count=1, dtype="float32",
                               crs="EPSG:4326", transform=transform, nodata=np.nan,
                               compress="deflate") as dst:
                dst.write(arr, 1)
            written[(ts.year, ts.month)] = out
    return written


def temperature_paths(cfg, region, years, months, refresh=False):
    """{(year, month): path or None} plus the list of sources used."""
    tcfg = cfg["temperature"]
    wanted = year_months(years, months)
    if tcfg["source"] == "local":
        folder = resolve(cfg, tcfg["local_dir"])
        paths = {ym: month_path(folder, "temp", *ym) for ym in wanted}
        paths = {ym: (p if p.exists() else None) for ym, p in paths.items()}
        return paths, [str(p) for p in paths.values() if p]
    if tcfg["source"] != "era5_land":
        raise ValueError(f"unknown temperature.source {tcfg['source']!r}")
    cache = resolve(cfg, tcfg["cache_dir"])
    cache.mkdir(parents=True, exist_ok=True)
    tag = bbox_tag(region, MARGIN_DEG)
    have = {ym: month_path(cache, "era5land_t2m", *ym, tag) for ym in wanted}
    todo = [ym for ym, p in have.items() if refresh or not p.exists()]
    if todo:
        yrs = sorted({y for y, _ in todo})
        mos = sorted({m for _, m in todo})
        nc = cache / f"era5land_{tag}_{yrs[0]}-{yrs[-1]}_{'-'.join(map(str, mos))}.nc"
        if refresh or not nc.exists():
            part = nc.with_suffix(".part.nc")
            try:
                _request(tcfg, region, yrs, mos, part)
                part.replace(nc)
            finally:
                part.unlink(missing_ok=True)
        _split_to_months(nc, cache, tag)
    paths = {ym: (p if p.exists() else None) for ym, p in have.items()}
    for p in paths.values():
        touch(p)
    missing = [ym for ym, p in paths.items() if p is None]
    if missing:
        print(f"      temperature: not available yet: "
              f"{', '.join(f'{y}-{m:02d}' for y, m in missing)}")
    return paths, [f"CDS:{tcfg['dataset']}:{tcfg['variable']}"]
