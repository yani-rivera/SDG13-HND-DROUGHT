"""The maps of the series. Each returns (outputs, provenance_record).

  ndvi         vegetation change: target-year season NDVI minus the normal, valley grid
  rain         season rain as % of normal, region grid, monthly lollipops for the valley
  temperature  season mean temperature minus the normal (°C), region grid, monthly lollipops
  image        satellite view of the valley in the target-year season: true colour, plus a
               smaller false-colour companion; same Sentinel-2 scenes as ndvi
"""

import calendar

import numpy as np
from matplotlib import colormaps
from matplotlib.colors import TwoSlopeNorm

from . import chart, imagery
from .grid import area_grid, area_mask, lonlat_to_grid
from .monthly import load_on_grid, monthly_series, season
from .ndvi import ndvi_season
from .sentinel2 import selection_settings
from .outputs import write_csv, write_geotiff
from .rain import rain_paths
from .render import render_poster
from .temperature import temperature_paths


def months_label(months):
    ab = [calendar.month_abbr[m] for m in months]
    contiguous = list(months) == list(range(months[0], months[0] + len(months)))
    return f"{ab[0]}–{ab[-1]}" if contiguous and len(ab) > 2 else ", ".join(ab)


def _places_xy(grid, places):
    out = []
    for p in places:
        x, y = lonlat_to_grid(grid, p["lon"], p["lat"])
        l, r, b, t = grid.extent
        if l <= x <= r and b <= y <= t:
            out.append((x, y, p["name"]))
    return out


def _floor_mask(elev, area):
    """Valley floor: at or below the catalog's floor_max_m (whole area if not set)."""
    if area.get("floor_max_m") is None:
        return np.ones(elev.shape, bool)
    return elev <= area["floor_max_m"]


def _credits(cfg, key):
    return f"{cfg[key]['credit']} Relief: {cfg['dem']['credit']}"


def _normal_label(lo, hi):
    return f"{lo}–{hi} normal"


# ---------- NDVI ----------

def make_ndvi(cfg, ctx, run_dir, refresh):
    area, grid, elev, hill = ctx["area"], ctx["grid"], ctx["elev"], ctx["hill"]
    p, mcfg = cfg["period"], cfg["render"]["ndvi"]
    year, months = int(p["target_year"]), [int(m) for m in p["months"]]
    target, normal, info = ndvi_season(cfg, area, grid, year, months, refresh)
    change = target - normal
    floor = _floor_mask(elev, area) & np.isfinite(change)
    lim = float(mcfg["limit"])
    cmap, norm = colormaps[mcfg["colormap"]], TwoSlopeNorm(0.0, -lim, lim)
    lo, hi = info["normal_years_used"][0], info["normal_years_used"][-1]
    texts = {"title": area["title"],
             "subtitle": f"{area['subtitle']} · Vegetation (NDVI), {months_label(months)} "
                         f"{year} vs {lo}–{hi}",
             "scale_label": f"NDVI change ({year} minus normal)", "fmt": "{:+.2f}",
             "credits": _credits(cfg, "ndvi")}
    aid = area["area_id"]
    outs = render_poster(grid, change, cmap, norm, hill, texts, cfg["render"],
                         run_dir / f"ndvi_{aid}", places=_places_xy(grid, ctx["places"]),
                         chart=lambda ax: chart.histogram(ax, change[floor], cmap, norm,
                                                          cfg["render"]["title_color"],
                                                          "NDVI change"))
    outs.append(write_geotiff(run_dir / f"ndvi_{aid}.tif", grid,
                              [("ndvi_target", target), ("ndvi_normal", normal),
                               ("ndvi_change", change)]))
    stats = [["valley_floor", f"{np.nanmedian(change[floor]):.4f}",
              f"{np.nanmedian(target[floor]):.4f}", f"{np.nanmedian(normal[floor]):.4f}",
              int(floor.sum())],
             ["whole_area", f"{np.nanmedian(change):.4f}", f"{np.nanmedian(target):.4f}",
              f"{np.nanmedian(normal):.4f}", int(np.isfinite(change).sum())]]
    outs.append(write_csv(run_dir / f"ndvi_{aid}_summary.csv",
                          ["zone", "median_change", "median_target", "median_normal",
                           "n_pixels"], stats))
    rec = {"target_year": year, "months": months, "normal_years_used": info["normal_years_used"],
           "scene_selection": _selection(cfg),
           "median_change_valley_floor": round(float(np.nanmedian(change[floor])), 4),
           "sources": info["sources"]}
    return outs, rec


# ---------- rain and temperature ----------

def _climate_map(cfg, ctx, run_dir, refresh, key):
    region, grid, elev, hill = ctx["region"], ctx["rgrid"], ctx["relev"], ctx["rhill"]
    p, mcfg = cfg["period"], cfg["render"][key]
    year, months = int(p["target_year"]), [int(m) for m in p["months"]]
    lo, hi = cfg[key]["normal_years"]
    years = list(range(lo, hi + 1)) + [year]
    getter = rain_paths if key == "rain" else temperature_paths
    paths, sources = getter(cfg, region, years, months, refresh)
    values = load_on_grid(paths, grid, cfg[key].get("resampling", "bilinear"))
    how = "sum" if key == "rain" else "mean"
    target, normal, used, n_years = season(values, year, months, (lo, hi), how)
    vmask, vbox = area_mask(grid, ctx["area"])
    valley = vmask & _floor_mask(elev, ctx["area"])
    if not valley.any():
        valley = vmask
    rows = monthly_series(values, valley, year, used, (lo, hi))
    if key == "rain":
        with np.errstate(invalid="ignore", divide="ignore"):
            pct = 100 * target / normal
        span = float(mcfg["limit_pct"])
        shown, norm = pct, TwoSlopeNorm(100.0, max(0.0, 100 - span), 100 + span)
        scale_label, fmt = f"Rain, % of {lo}–{hi} normal", "{:,.0f}%"
        what = "Rain"
        bands = [("rain_target_mm", target), ("rain_normal_mm", normal),
                 ("rain_pct_of_normal", pct), ("rain_diff_mm", target - normal)]
        header = ["month", "target_mm", "normal_mm", "pct_of_normal"]
        table = [[r["month"], f"{r['target']:.1f}", f"{r['normal']:.1f}",
                  f"{100 * r['target'] / r['normal']:.1f}"] for r in rows]
        summary = {"valley_pct_of_normal": round(float(np.nanmean(pct[valley])), 1)}
    else:
        diff = target - normal
        lim = float(mcfg["limit_c"])
        shown, norm = diff, TwoSlopeNorm(0.0, -lim, lim)
        scale_label, fmt = f"Temperature difference from {lo}–{hi} (°C)", "{:+.1f}"
        what = "Temperature"
        bands = [("t2m_target_c", target), ("t2m_normal_c", normal), ("t2m_diff_c", diff)]
        header = ["month", "target_c", "normal_c", "diff_c"]
        table = [[r["month"], f"{r['target']:.2f}", f"{r['normal']:.2f}",
                  f"{r['target'] - r['normal']:+.2f}"] for r in rows]
        summary = {"valley_diff_c": round(float(np.nanmean(diff[valley])), 2)}
    cmap = colormaps[mcfg["colormap"]]
    texts = {"title": region["title"],
             "subtitle": f"{region['subtitle']} · {what}, {months_label(used)} {year} "
                         f"vs {lo}–{hi}",
             "scale_label": scale_label, "fmt": fmt, "credits": _credits(cfg, key)}
    rid = region["area_id"]
    tc, bg = cfg["render"]["title_color"], cfg["render"]["background"]
    outs = render_poster(grid, shown, cmap, norm, hill, texts, cfg["render"],
                         run_dir / f"{key}_{rid}", places=_places_xy(grid, ctx["rplaces"]),
                         box=vbox,
                         chart=lambda ax: chart.monthly(ax, rows, key, cmap, norm, tc, bg, year,
                                                        _normal_label(lo, hi)))
    outs.append(write_geotiff(run_dir / f"{key}_{rid}.tif", grid, bands))
    outs.append(write_csv(run_dir / f"{key}_{ctx['area']['area_id']}_monthly.csv", header, table))
    missing = [m for m in months if m not in used]
    rec = {"target_year": year, "months_requested": months, "months_used": used,
           "months_missing": missing, "normal_years": [lo, hi], "normal_years_complete": n_years,
           "resampling": cfg[key].get("resampling", "bilinear"), **summary,
           "sources": sources if len(sources) <= 12 else sources[:3] + [
               f"... {len(sources)} files in total, pattern {cfg[key].get('url_template', '')}"]}
    return outs, rec


def make_rain(cfg, ctx, run_dir, refresh):
    return _climate_map(cfg, ctx, run_dir, refresh, "rain")


def make_temperature(cfg, ctx, run_dir, refresh):
    return _climate_map(cfg, ctx, run_dir, refresh, "temperature")


def _selection(cfg):
    n = cfg["ndvi"]
    return {"max_items_per_year": int(n["max_items_per_year"]),
            "max_cloud_pct": n["max_cloud_pct"], **selection_settings(n)}


# ---------- satellite images ----------

def _image_credits(cfg):
    return cfg["imagery"]["credit"]


def make_image(cfg, ctx, run_dir, refresh):
    area, icfg = ctx["area"], cfg["imagery"]
    p = cfg["period"]
    year, months = int(p["target_year"]), [int(m) for m in p["months"]]
    grid = area_grid(area, icfg["resolution_m"])
    comp, scenes, sources = imagery.season_composite(cfg, area, grid, year, months, refresh)
    clear = imagery.clear_share(comp)
    n = len(scenes)
    when = f"{months_label(months)} {year}"
    places = _places_xy(grid, ctx["places"])
    aid = area["area_id"]
    how = (f"Cloud-free median of {n} Sentinel-2 scene{'s' if n != 1 else ''}, {when}, "
           f"{icfg['resolution_m']:g} m. The same scenes as the vegetation map.")
    outs = []

    tcfg = icfg["true_color"]
    texts = {"title": area["title"],
             "subtitle": f"{area['subtitle']} · {tcfg['label']}, {when}",
             "credits": _image_credits(cfg), "note": how}
    rcfg = {**cfg["render"], "figure_width_in": tcfg.get("figure_width_in",
                                                         cfg["render"]["figure_width_in"])}
    outs += render_poster(grid, imagery.to_rgba(comp, ("red", "green", "blue"), tcfg),
                          None, None, None, texts, rcfg, run_dir / f"image_{aid}",
                          places=places)

    fcfg = icfg["false_color"]
    texts = {"title": area["title"],
             "subtitle": f"{area['subtitle']} · {fcfg['label']}, {when}",
             "scale_label": fcfg.get("key_heading", ""), "credits": _image_credits(cfg)}
    rcfg = {**cfg["render"], "figure_width_in": fcfg.get("figure_width_in", 6)}
    outs += render_poster(grid, imagery.to_rgba(comp, ("nir", "red", "green"), fcfg),
                          None, None, None, texts, rcfg, run_dir / f"falsecolor_{aid}",
                          places=places, key=[(k["color"], k["label"]) for k in fcfg["key"]])

    outs.append(write_geotiff(run_dir / f"image_{aid}.tif", grid,
                              [(f"{b}_reflectance", comp[i])
                               for i, b in enumerate(imagery.BAND_NAMES)]))
    outs.append(write_csv(run_dir / f"image_{aid}_scenes.csv", imagery.SCENE_FIELDS,
                          [[r.get(f, "") for f in imagery.SCENE_FIELDS] for r in scenes]))
    rec = {"target_year": year, "months": months, "resolution_m": icfg["resolution_m"],
           "scene_selection": _selection(cfg),
           "scenes_per_tile_used": imagery.tiles_of_rows(scenes),
           "n_scenes": n, "clear_share": round(clear, 4),
           "true_color": {k: v for k, v in tcfg.items() if k != "label"},
           "false_color": {k: v for k, v in fcfg.items() if k not in ("label", "key")},
           "sources": sources}
    print(f"      clear (cloud-free) share of the valley: {clear:.1%}; the rest stays a grey gap")
    if clear < 0.9:
        print("      to fill the gaps, raise ndvi.max_items_per_year (e.g. 20) or "
              "ndvi.max_cloud_pct; both maps keep using the same scenes")
    return outs, rec


MAKERS = {"ndvi": make_ndvi, "rain": make_rain, "temperature": make_temperature,
          "image": make_image}
