"""Run the drought series:  python scripts/run.py --config config/config.yaml

Makes the maps listed in the config (or --only ndvi,rain,temperature,image) for the target
year against the normal, each as a poster, a GeoTIFF and a CSV, plus provenance.json.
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
from drought_pipeline.series import MAKERS                                               # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=str(PROJECT_ROOT / "config" / "config.yaml"))
    ap.add_argument("--only", help="comma list: ndvi,rain,temperature,image (overrides maps:)")
    ap.add_argument("--refresh", action="store_true", help="download again, ignore caches")
    args = ap.parse_args()

    try:
        cfg = load_config(args.config)
        maps = args.only.split(",") if args.only else list(cfg.get("maps", MAPS))
        bad = [m for m in maps if m not in MAPS]
        if bad:
            raise ValueError(f"--only: unknown {bad}; choose from {list(MAPS)}")
        if "image" in maps:
            check_imagery(cfg.get("imagery"))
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

    print(f"[1/3] Relief ({cfg['dem']['source']})")
    dem_sources = []
    if "ndvi" in maps:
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

    print("[3/3] Provenance")
    records["relief"] = {"sources": sorted(set(dem_sources))}
    record = write_provenance(cfg, run_id, run_dir, {"area": area, "region": region},
                              records, outputs)
    append_run_log(resolve(cfg, cfg["output"]["run_log"]), record)
    print("Done:", *outputs, sep="\n  ")
    if failed:
        sys.exit(f"Not made: {', '.join(failed)} (see messages above)")


if __name__ == "__main__":
    main()
