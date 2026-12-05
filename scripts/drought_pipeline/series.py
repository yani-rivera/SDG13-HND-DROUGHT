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

from . import chart, imagery, web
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


def _with_locator_credit(text, ctx):
    loc = ctx.get("locator") if ctx else None
    if not loc:
        return text
    from .locator import credit_line
    return f"{text} {credit_line(loc['lc'])}"


def _credits(cfg, key, ctx=None):
    return _with_locator_credit(f"{cfg[key]['credit']} Relief: {cfg['dem']['credit']}", ctx)


def _valley_view(ctx, grid=None, hill=None):
    g = ctx.get("grid", grid)
    return {"id": "valley", "label": "Valley", "grid": g,
            "hill": ctx.get("hill", hill), "places": _places_xy(g, ctx["places"])}


def _region_view(ctx, box):
    return {"id": "region", "label": "Region", "grid": ctx["rgrid"], "hill": ctx["rhill"],
            "places": _places_xy(ctx["rgrid"], ctx["rplaces"]), "box": box}


def _climate_box(values, valley, year, used, lo, hi, key, cmap, norm, exclude=()):
    """Box chart: per month, the valley mean of each normal year (box) and this year (dot)."""
    labels, boxes, points, pcols = [], [], [], []
    for m in used:
        yrs = [float(np.nanmean(values[(y, m)][valley])) for y in range(lo, hi + 1)
               if (y, m) in values and y not in exclude]
        t = float(np.nanmean(values[(year, m)][valley]))
        n = float(np.mean(yrs)) if yrs else float("nan")
        labels.append(calendar.month_abbr[m])
        boxes.append(web.box_stats(yrs, whiskers=(0, 100)))
        points.append(t)
        pcols.append(cmap(norm(100 * t / n if key == "rain" else t - n)))
    what = "rain" if key == "rain" else "temperature"
    return {"type": "box", "title": f"Monthly {what} in the valley: {year} vs {lo}–{hi}",
            "ylabel": "Rain (mm)" if key == "rain" else "Temperature (°C)",
            "labels": labels, "boxes": boxes, "points": points, "point_colors": pcols,
            "names": [str(year), f"{lo}–{hi}"],
            "note": "Box: the middle half of the normal years; whiskers: the lowest and highest "
                    "year; dot: " + str(year) + "."}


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
             "credits": _credits(cfg, "ndvi", ctx)}
    aid = area["area_id"]
    outs = render_poster(grid, change, cmap, norm, hill, texts, cfg["render"],
                         run_dir / f"ndvi_{aid}", places=_places_xy(grid, ctx["places"]),
                         locator=ctx.get("locator"),
                         chart=lambda ax: chart.histogram(ax, change[floor], cmap, norm,
                                                          cfg["render"]["title_color"],
                                                          "NDVI change"))
    web.add_layer(ctx, cfg, _valley_view(ctx), {
        "id": "ndvi", "label": "Vegetation", "subtitle": texts["subtitle"],
        "data": change, "cmap": cmap, "norm": norm,
        "legend": {"label": texts["scale_label"], "fmt": "{:+.2f}"},
        "reads": [{"tpl": "NDVI change: {v}", "data": change, "dec": 2, "sign": True},
                  {"tpl": f"NDVI {year}: {{v}}", "data": target, "dec": 2},
                  {"tpl": "normal: {v}", "data": normal, "dec": 2}],
        "summary": f"Median change on the valley floor: {np.nanmedian(change[floor]):+.2f}.",
        "credits": texts["credits"], "chart": _ndvi_years_chart(info, elev, area, year, cmap, norm,
                                                                months)})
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


def _ndvi_years_chart(info, elev, area, year, cmap, norm, months):
    by_year = info.get("by_year") or {}
    if not by_year:
        return None
    floor = _floor_mask(elev, area)
    years = sorted(by_year)
    boxes = [web.box_stats(by_year[y][floor & np.isfinite(by_year[y])]) for y in years]
    meds = [b[2] if b else np.nan for b in boxes]
    normal_med = np.nanmedian([m for y, m in zip(years, meds) if y != year]) if len(years) > 1 else np.nan
    colors = [cmap(norm(m - normal_med)) if y == year and np.isfinite(m) else "#9aa7ad"
              for y, m in zip(years, meds)]
    return {"type": "box", "title": f"Vegetation on the valley floor, year by year ({months_label(months)})",
            "ylabel": "NDVI", "labels": [str(y) for y in years], "boxes": boxes, "colors": colors,
            "names": ["", "valley floor"],
            "note": "Box: the middle half of the valley floor; whiskers: 5–95%; line: median. "
                    f"{year} is coloured by its change from the other years."}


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
             "scale_label": scale_label, "fmt": fmt, "credits": _credits(cfg, key, ctx)}
    rid = region["area_id"]
    tc, bg = cfg["render"]["title_color"], cfg["render"]["background"]
    outs = render_poster(grid, shown, cmap, norm, hill, texts, cfg["render"],
                         run_dir / f"{key}_{rid}", places=_places_xy(grid, ctx["rplaces"]),
                         box=vbox, locator=ctx.get("locator"),
                         chart=lambda ax: chart.monthly(ax, rows, key, cmap, norm, tc, bg, year,
                                                        _normal_label(lo, hi)))
    if key == "rain":
        reads = [{"tpl": "Rain: {v}% of normal", "data": pct, "dec": 0},
                 {"tpl": "{v} mm", "data": target, "dec": 0}]
        summ = f"Valley floor: {summary['valley_pct_of_normal']:,.0f}% of the normal rain."
    else:
        reads = [{"tpl": "Temperature: {v} °C from normal", "data": diff, "dec": 1, "sign": True},
                 {"tpl": "mean {v} °C", "data": target, "dec": 1}]
        summ = f"Valley floor: {summary['valley_diff_c']:+.1f} °C from normal."
    web.add_layer(ctx, cfg, _region_view(ctx, vbox), {
        "id": key, "label": what, "subtitle": texts["subtitle"],
        "data": shown, "cmap": cmap, "norm": norm,
        "legend": {"label": scale_label, "fmt": fmt}, "reads": reads, "summary": summ,
        "credits": texts["credits"],
        "chart": _climate_box(values, valley, year, used, lo, hi, key, cmap, norm)})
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
             "credits": _with_locator_credit(_image_credits(cfg), ctx), "note": how}
    rcfg = {**cfg["render"], "figure_width_in": tcfg.get("figure_width_in",
                                                         cfg["render"]["figure_width_in"])}
    outs += render_poster(grid, imagery.to_rgba(comp, ("red", "green", "blue"), tcfg),
                          None, None, None, texts, rcfg, run_dir / f"image_{aid}",
                          places=places, locator=ctx.get("locator"))

    vw = _valley_view(ctx, grid)
    web.add_layer(ctx, cfg, vw, {
        "id": "image", "label": tcfg["label"], "subtitle": texts["subtitle"],
        "rgba": imagery.to_rgba(comp, ("red", "green", "blue"), tcfg), "summary": how,
        "credits": texts["credits"]})
    fcfg = icfg["false_color"]
    web.add_layer(ctx, cfg, vw, {
        "id": "falsecolor", "label": fcfg["label"],
        "subtitle": f"{area['subtitle']} · {fcfg['label']}, {when}",
        "rgba": imagery.to_rgba(comp, ("nir", "red", "green"), fcfg),
        "key": [[k["color"], k["label"]] for k in fcfg["key"]], "summary": how,
        "credits": texts["credits"]})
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
