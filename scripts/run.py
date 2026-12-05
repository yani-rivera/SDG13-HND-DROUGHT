"""Run the drought series:  python scripts/run.py --config config/config.yaml

Makes the maps listed in the config (or --only ndvi,rain,temperature,image) for the target
year against the normal, each as a poster, a GeoTIFF and a CSV, plus provenance.json and an
interactive viewer (drought_<area>.html) with every map as a layer.
`image` is the satellite view of the valley (true colour + false-colour companion).
"""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

from drought_pipeline.config import (MAPS, check_imagery, load_area, load_config,  # noqa: E402
                                    load_places, resolve)
from drought_pipeline.dem import get_dem, hillshade                                      # noqa: E402
from drought_pipeline.grid import area_grid                                              # noqa: E402
from drought_pipeline.provenance import append_run_log, write_provenance                 # noqa: E402
from drought_pipeline.provenance import file_sha256                                      # noqa: E402
from drought_pipeline.series import MAKERS                                               # noqa: E402
from drought_pipeline import web                                                         # noqa: E402
from drought_pipeline import cache, locator as loc, tanaka_layer                         # noqa: E402
from drought_pipeline.config import cache_folders, manifest_path                         # noqa: E402


def _places(ctx):
    from drought_pipeline.series import _places_xy
    return _places_xy(ctx["grid"], ctx["places"])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=str(PROJECT_ROOT / "config" / "config.yaml"))
    ap.add_argument("--only", nargs="+", metavar="MAP",
                    help="maps to make, with spaces or commas: ndvi rain temperature image "
                         "(overrides maps:)")
    ap.add_argument("--refresh", action="store_true", help="download again, ignore caches")
    args = ap.parse_args()

    try:
        cfg = load_config(args.config)
        maps = ([m.strip().lower() for part in args.only for m in part.split(",") if m.strip()]
                if args.only else list(cfg.get("maps", MAPS)))
        bad = [m for m in maps if m not in MAPS]
        if bad:
            raise ValueError(f"--only: unknown {bad}; choose from {list(MAPS)}")
        if "image" in maps:
            check_imagery(cfg.get("imagery"))
        lcfg = loc.locator_config(cfg)
        tcfg = tanaka_layer.tanaka_config(cfg)
        from drought_pipeline import signature
        signature.configure(cfg)
        area = load_area(cfg, cfg["area_id"])
        region = load_area(cfg, cfg["region_id"])
    except (ValueError, KeyError, FileNotFoundError) as e:
        sys.exit(f"Config problem (nothing was processed): {e}")

    run_id = f"{area['area_id']}_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    run_dir = resolve(cfg, cfg["output"]["dir"]) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    rcfg = cfg["render"]
    ctx = {"area": area, "region": region,
           "places": load_places(cfg, area["area_id"]),
           "rplaces": load_places(cfg, region["area_id"])}

    crs = f"EPSG:{area['utm_epsg']}"
    if lcfg["_on"]:
        try:
            ctx["locator"] = {"bnd": loc.load_boundaries(lcfg, crs), "lc": lcfg}
        except (ValueError, OSError) as e:
            sys.exit(f"locator: {e}")

    print(f"[1/3] Relief ({cfg['dem']['source']})")
    dem_sources = []
    if "ndvi" in maps or tcfg["show"]:
        ctx["grid"] = area_grid(area, cfg["ndvi"]["resolution_m"])
        ctx["elev"], src, _ = get_dem(cfg, area, ctx["grid"], args.refresh)
        ctx["hill"] = hillshade(ctx["elev"], ctx["grid"].cell_m, rcfg["light_azimuth_deg"],
                               rcfg.get("light_altitude_deg", 45))
        dem_sources += src
    if {"rain", "temperature"} & set(maps):
        ctx["rgrid"] = area_grid(region, cfg["dem"]["region_resolution_m"])
        ctx["relev"], src, _ = get_dem(cfg, region, ctx["rgrid"], args.refresh)
        ctx["rhill"] = hillshade(ctx["relev"], ctx["rgrid"].cell_m, rcfg["light_azimuth_deg"],
                                rcfg.get("light_altitude_deg", 45))
        dem_sources += src

    web.start(ctx, cfg)
    print(f"[2/3] Maps: {', '.join(maps)}")
    outputs, records, failed = [], {}, []
    for name in maps:
        print(f"  - {name}")
        try:
            outs, rec = MAKERS[name](cfg, ctx, run_dir, args.refresh)
        except (RuntimeError, ImportError, OSError) as e:
            print(f"    could not make the {name} map: {e}")
            failed.append(name)
            continue
        outputs += outs
        records[name] = rec

    if tcfg["show"] and ctx.get("web"):
        print("  - tanaka (viewer layer)")
        try:
            rgba, tinfo = tanaka_layer.render_rgba(tcfg, ctx["grid"],
                                                   int(web.viewer_config(cfg)["max_px"]))
            og = tcfg["origin"]
            web.add_layer(ctx, cfg, {"id": "valley", "label": "Valley", "grid": ctx["grid"],
                                     "hill": ctx["hill"],
                                     "places": [(x, y, n) for x, y, n in _places(ctx)]}, {
                "id": "tanaka", "label": "Terrain (Tanaka)", "first": True, "prescaled": True,
                "subtitle": f"{area['subtitle']} · Illuminated contours", "rgba": rgba,
                "reads": [{"tpl": "Height above sea level: {v} m", "data": ctx["elev"], "dec": 0}],
                "summary": f"From {og['name']}.",
                "credits": f"Terrain: {og.get('credit') or og['name']} ({og['url']})."})
            records["tanaka"] = {"file": Path(tcfg["_path"]).name,
                                 "sha256": file_sha256(tcfg["_path"]),
                                 "origin": {k2: str(v) for k2, v in og.items() if v is not None},
                                 **tinfo, "sources": []}
        except (ValueError, OSError) as e:
            print(f"    could not add the Tanaka layer: {e}")
            failed.append("tanaka")

    if ctx.get("locator") and lcfg["standalone"]:
        from rasterio.warp import transform_bounds
        l, b, r, t = transform_bounds("EPSG:4326", crs, area["west"], area["south"],
                                      area["east"], area["north"])
        paths, info = loc.standalone(ctx["locator"]["bnd"], lcfg, (l, r, b, t), area, rcfg,
                                     run_dir / f"locator_{area['area_id']}")
        outputs += paths
        print(f"  - locator: {', '.join(info['highlight']) or 'no unit highlighted'}")
        records["locator"] = {
            "inset": bool(lcfg["show"]), "corner": lcfg["corner"] if lcfg["show"] else None,
            "standalone": True, "highlight_mode": lcfg.get("highlight"),
            "highlight_valley": info["highlight"], "boundaries_file": Path(lcfg["_path"]).name,
            "boundaries_sha256": file_sha256(lcfg["_path"]),
            "boundaries_layer": lcfg["boundaries"].get("layer"),
            "name_field": ctx["locator"]["bnd"]["name_field"],
            "boundaries_origin": {k2: str(v) for k2, v in lcfg["boundaries"]["origin"].items()
                                  if v is not None}, "sources": []}

    if ctx.get("web"):
        locpng = next((o for o in outputs if Path(o).name.startswith("locator_")
                       and str(o).endswith(".png")), None)
        page = web.build(cfg, ctx, run_dir, outputs, area["title"],
                         f"{area['subtitle']} · drought series", "drought", locpng)
        if page:
            outputs.append(page)
            print(f"  - viewer: {Path(page).name} ({Path(page).stat().st_size / 1e6:.1f} MB)")

    print("[3/3] Provenance")
    records["relief"] = {"sources": sorted(set(dem_sources))}
    record = write_provenance(cfg, run_id, run_dir, {"area": area, "region": region},
                              records, outputs)
    append_run_log(resolve(cfg, cfg["output"]["run_log"]), record)
    from drought_pipeline.report import build_report
    try:
        rep = build_report(record, cfg, run_dir)
    except (OSError, ValueError, KeyError) as e:      # the maps are made; say so and go on
        rep = None
        print(f"    could not write the run report: {e}")
    if rep:
        outputs.append(rep)
    cache.write_manifest(cfg, cache_folders(cfg), run_id, manifest_path(cfg))
    print("Done:", *outputs, sep="\n  ")
    if failed:
        sys.exit(f"Not made: {', '.join(failed)} (see messages above)")


if __name__ == "__main__":
    main()
