# Drought series: vegetation, rain and temperature against the normal

A pure-Python pipeline that maps one season of a target year against the long-term normal,
for a valley and the region around it, plus a satellite view of the valley. The maps share
the poster frame of the Tanaka series (SDG11-TANAKA-STYLE), so they can be shown side by side:

| Map | What it shows | Data | Grid |
|---|---|---|---|
| `ndvi` | Vegetation change: season NDVI of the target year minus the normal | Sentinel-2 L2A (ESA), Microsoft Planetary Computer | valley, 30 m |
| `rain` | Season rain as % of the normal | CHIRPS v3 monthly, UC Santa Barbara | region, ~5 km data |
| `temperature` | Season mean temperature minus the normal (°C) | ERA5-Land monthly means, Copernicus C3S | region, ~9 km data |
| `image` | Satellite view of the valley in the target-year season: true colour, plus a smaller false-colour companion (near-infrared, red, green) | Sentinel-2 L2A, the **same scenes** as `ndvi` | valley, 20 m |

The satellite view helps read the NDVI: it shows whether a brown patch is a ploughed field,
a dry pasture, a river bed or a town. In the false-colour companion healthy vegetation is
bright red and dry or sparse vegetation is dull pink to brown; a colour key explains it.

Each compared map also gets a small graph for the valley floor (monthly lollipops for rain and
temperature, a histogram of the change for NDVI), a GeoTIFF with all layers, and a CSV.
The relief (Copernicus GLO-30) sits under every map as shadows and soft highlights.

It runs the same on Windows, macOS and Linux: no OS-specific tools, no VM.

## Interactive viewer

Every run also writes **one self-contained HTML page** (`drought_<area>.html`) with every
map of the run as a layer: switch between the valley and the region, switch maps, tap or
click to read the values under the finger (NDVI change, the target year and the normal; rain as % of normal and in mm; temperature difference and mean), see each map's graph (box plots,
lollipops or bars) in the side panel, change the opacity, and turn rivers,
places and relief on and off. The legend, the summary line, the credits of the map shown,
the locator map and links to the run's files are in the side panel.

- **Self-contained and offline:** images and data are embedded; nothing is loaded from
  the internet (no tiles, fonts or scripts), so it opens from a USB stick or GitHub Pages.
- **Secure:** a Content-Security-Policy with hashes allows only the page's own script
  and style; every text is set as plain text, never parsed as HTML.
- **Desktop and phone:** drag to move, pinch or scroll to zoom; the panel moves under the
  map on a phone; keyboard: arrows, + and -, 0 resets, Enter reads the centre.
- **Size:** about 5 MB on the test data. Map images are WebP (`viewer.image_format: png`
  for lossless, larger files); `viewer.max_px` and `viewer.value_px` set the detail.
- Same viewer module and page as SDG13-HND-FLOOD, so the two series look and work alike.

## Optional: the Tanaka map and the locator map

Both are off unless their config blocks are there (see `config/new_blocks_0.5.0.yaml`);
without them the series runs exactly as before.

- **`tanaka`**: if you have run SDG11-TANAKA-STYLE for the same valley, its GeoPackage
  (`tanaka_<area>.gpkg`, layers `bands` and `tanaka`) becomes the first layer of the viewer,
  drawn with the Tanaka run's own colours and line widths, with tap-to-read height above sea.
  Its origin (`name`, `url`, e.g. the Zenodo DOI) is required and recorded with the file's
  SHA-256. The GeoPackage must be in the same UTM zone as the valley map (16N for Honduras).
- **`locator`**: Honduras and its departments with the map frame, as an inset on the posters,
  as `locator_<area>.png` and in the viewer. Needs a local boundary file (e.g. OCHA COD-AB
  admin 1 from HDX) with its origin. Same module as SDG11-TANAKA-STYLE and the flood series.

## The download cache

Downloads are kept in `data/raw/` and reused. After every run, `data/raw/cache_manifest.csv`
(utf-8-sig) records each cache file the run used: dataset, year, scene settings, size, when
it was made, when it was last used and by which run. To look after the cache:

```bash
python scripts/cache.py list      # every cached file: in use / stale / partial / kept
python scripts/cache.py clean     # moves stale and partial files to data/raw/_to_delete/
python scripts/cache.py clean --yes   # deletes them instead
```

- **in use**: matches your current settings. **stale**: a satellite composite made with
  other scene settings, or with the older names without settings; never read again with
  this config. **partial**: an interrupted download. **kept**: relief, rain and
  temperature windows, reused whenever the same area and months come up.
- `clean` only touches stale and partial files; check `_to_delete/` and delete it yourself.
- Don't run `clean` while a run is downloading (its `.part` file would be moved).
- Status is judged against `config/config.yaml` (or `--config`): if you switch between
  configs with different scene settings, a file stale for one may be in use for the other.

## Install

```bash
conda env create -f environment.yml
conda activate drought
```

or `pip install -r requirements.txt` in a virtual environment.

### Credentials (temperature only)

ERA5-Land needs a free Copernicus Climate Data Store account, and you must accept the
dataset licence once on its CDS page. `cdsapi` reads the key from the environment, which
you can keep inside the conda environment:

```bash
conda env config vars set CDSAPI_URL=https://cds.climate.copernicus.eu/api CDSAPI_KEY=<your-key>
conda activate drought        # reactivate so the variables load
```

(A `~/.cdsapirc` file also works.) NDVI and rain need no account.

## Run

```bash
python scripts/run.py                                  # all maps in config/config.yaml
python scripts/run.py --only rain                      # one map
python scripts/run.py --only ndvi,temperature
python scripts/run.py --only image                     # the satellite view alone
python scripts/run.py --config config/my_valley.yaml   # another valley or year
python scripts/run.py --refresh                        # download again, ignore caches
```

Every run writes to `output/<area_id>_<time>/`:

| File | Content |
|---|---|
| `ndvi_<area>.png`, `rain_<region>.png`, `temperature_<region>.png` | posters |
| `image_<area>.png`, `falsecolor_<area>.png` | satellite view (true colour) and its false-colour companion |
| `image_<area>.tif` | bands `red_reflectance`, `green_reflectance`, `blue_reflectance`, `nir_reflectance` (0-1) |
| `image_<area>_scenes.csv` | the Sentinel-2 scenes used: ID, date, cloud cover, processing baseline |
| `ndvi_<area>.tif` | bands `ndvi_target`, `ndvi_normal`, `ndvi_change` |
| `rain_<region>.tif` | `rain_target_mm`, `rain_normal_mm`, `rain_pct_of_normal`, `rain_diff_mm` |
| `temperature_<region>.tif` | `t2m_target_c`, `t2m_normal_c`, `t2m_diff_c` |
| `ndvi_<area>_summary.csv` | median NDVI change on the valley floor and the whole area |
| `rain_<area>_monthly.csv`, `temperature_<area>_monthly.csv` | valley-floor values per month |
| `drought_<area>.html` | the interactive viewer (all maps as layers) |
| `provenance.json` | script version, git commit, packages, full config and its hash, months used and missing, normal years, sources (scene IDs, file URLs, CDS dataset) |

GeoTIFFs open directly in QGIS (band names are stored), CSVs are UTF-8 with BOM, and
`output/run_log.csv` gets one row per run.

### Offline test

```bash
python tests/make_synthetic.py
python scripts/run.py --config tests/config_synthetic.yaml     # writes to output/tests/
```

The synthetic data is invented (a dry, warm target year in a made-up valley) and the
posters say so in their credits.

## Change the config

Copy `config/config.yaml`, change what you need, run the copy with `--config`.

| I want to… | Change |
|---|---|
| another year | `period.target_year` |
| another season | `period.months`, e.g. `[5, 6, 7, 8]` for the primera only |
| another normal | `rain.normal_years`, `temperature.normal_years`, `ndvi.normal_years` |
| another valley | add rows to the catalogs (see below), then `area_id` / `region_id` |
| sharper NDVI | `ndvi.resolution_m: 10` (slower, bigger downloads) |
| sharper satellite view | `imagery.resolution_m: 10` (about 4x the memory and time of 20 m) |
| brighter or softer satellite view | `imagery.true_color.stretch_percentiles`, `imagery.true_color.gamma` |
| false-colour key text or colours | `imagery.false_color.key` |
| width of the false-colour companion | `imagery.false_color.figure_width_in` |
| fewer or more scenes | `ndvi.max_items_per_year` (per tile), `ndvi.max_cloud_pct` |
| pick scenes over the whole area, not per tile | `ndvi.scenes_per_tile: false` |
| stronger or no cloud-edge cleaning | `ndvi.cloud_buffer_m` (0 = off), `ndvi.mask_unclassified` |
| show the climate cells as they are | `rain.resampling: nearest`, `temperature.resampling: nearest` |
| colours | `render.ndvi.colormap`, `render.rain.colormap`, `render.temperature.colormap` (any matplotlib name) |
| colour range | `render.ndvi.limit`, `render.rain.limit_pct`, `render.temperature.limit_c` |
| stronger or no relief | `render.hillshade_alpha` (0 = none) |
| use files you downloaded yourself | `source: local` for that dataset (see below) |

A wrong setting (e.g. a normal that includes the target year) stops the run before any
download.

## Catalogs

Place names, boxes and points live only here, never in the code or the config.

`catalogs/areas.csv`, one row per area:

| Column | Meaning |
|---|---|
| `area_id` | used in the config and in file names (letters, digits, `-`, `_`) |
| `title`, `subtitle` | poster title and the start of the subtitle |
| `west`, `south`, `east`, `north` | bounding box (WGS84) |
| `utm_epsg` | UTM zone for the map, e.g. 32616 for most of Honduras |
| `floor_max_m` | valley floor = ground at or below this height; used for the graphs and the CSVs. Leave empty to use the whole box. |

`catalogs/places.csv` labels points on the maps: `place_id`, `name`, `lon`, `lat`, and
`area_ids` (the areas whose maps show it, separated by `;`).

To map another valley, add two area rows (the valley box and a region about 100 km
across around it) and any places, then point `area_id` and `region_id` at them.

## Data notes

- **Months not published yet are skipped.** CHIRPS final data appears about three weeks
  after the month ends; ERA5-Land monthly means a few days to weeks after. The subtitle
  shows the months actually used, the normal uses the same months, and `provenance.json`
  lists any missing ones.
- **Rain and temperature are coarse.** CHIRPS cells are about 5 km and ERA5-Land cells
  about 9 km, which is why they are mapped over the wider region. With `bilinear` the
  map is smoothed between cells; that is interpolation, not extra detail. Use `nearest`
  to show the cells as they are.
- **The valley floor in the graphs** is the part of the valley box at or below
  `floor_max_m`; on the region grid that is only a few climate cells, so read the monthly
  values as the valley's broad climate, not a station record.
- **Scenes are picked per Sentinel-2 tile.** Otoro sits on the edge between two tiles; with
  one cap for the whole area, the clearer tile took almost all the scenes and the other
  side of the valley got few, which left a straight seam with more gaps on one side.
  Now `max_items_per_year` least cloudy scenes come from each tile. The run prints the
  scenes per tile, and the scenes CSV and provenance list them.
- **Cloud edges and shadow rims** that the scene classification misses are removed by
  widening every cloud and shadow by `cloud_buffer_m` (default 60 m, plus one pixel for
  resampling); the "unclassified" class, often thin cloud, is masked too.
- **Cache names carry these settings** (e.g. `..._pt12-c60-b60-u1.tif`), so changing them
  downloads again instead of mixing composites made in different ways.
- **NDVI in the rainy season** has many cloudy scenes. Clouds and shadows are masked per
  pixel with the Sentinel-2 scene classification, the least cloudy scenes are used first,
  and the composite is a per-pixel median; gaps that stay cloudy all season are left
  empty. The normal is the median of the yearly composites.
- **The satellite view uses the NDVI scenes.** Search, cloud filter and scene cap come from
  the `ndvi:` section, so both maps show the same days. Per band the composite is the
  per-pixel median reflectance of the clear pixels; a gap that stayed cloudy all season
  shows as flat grey, and the run prints a note when less than 90 % of the valley is clear.
  Brightness is a percentile stretch (2-98 % by default), so colours are relative to this
  image: compare two years' images only if they share the same stretch.
- **Sentinel-2 baseline 04.00** (from 25 January 2022) added an offset of −1000 to the
  reflectance values. It is removed per scene, so years before and after compare.
- Caches live in `data/raw/` (DEM windows, monthly rain windows, the ERA5-Land request
  and its monthly files, yearly NDVI composites); delete a file or use `--refresh` to
  fetch it again.

### Using your own files (`source: local`)

| Dataset | Folder (config) | File names | Units |
|---|---|---|---|
| NDVI | `ndvi.local_dir` | `ndvi_<year>.tif` (season composite) | NDVI |
| satellite view | `imagery.local_dir` | `image_<year>.tif`, 4 bands: red, green, blue, nir | reflectance 0-1 or 0-10000 |
| rain | `rain.local_dir` | `rain_<year>_<MM>.tif` | mm per month |
| temperature | `temperature.local_dir` | `temp_<year>_<MM>.tif` | °C |
| relief | `dem.local_path` | any GeoTIFF | m |

Any CRS works; files are reprojected onto the map grid.

## Layout

```
config/config.yaml        all settings
catalogs/areas.csv        areas: boxes, titles, valley-floor height
catalogs/places.csv       labelled places
scripts/run.py            runs the series
scripts/drought_pipeline/
  config.py               config and catalogs, early checks
  grid.py                 map grid (UTM) and reprojection
  dem.py                  relief: Copernicus GLO-30 window, hillshade
  monthly.py              shared monthly handling: season totals/means, valley series
  rain.py                 CHIRPS v3 (window read over HTTPS, cached per month) or local
  temperature.py          ERA5-Land via the CDS API (one request, cached) or local
  ndvi.py                 Sentinel-2 L2A via Planetary Computer, cloud mask, composites
  series.py               the three maps: compute, poster, GeoTIFF, CSV
  render.py               poster frame shared by the series
  chart.py                monthly lollipops and the NDVI histogram
  legend.py               colour scale, scale bar, north star
  outputs.py              GeoTIFF and CSV writers
  provenance.py           provenance.json and run log
  web.py                  interactive viewer (same module as the flood series)
  tanaka_layer.py         optional Tanaka layer for the viewer, from a Tanaka GeoPackage
  locator.py              optional locator map (same module as SDG11-TANAKA-STYLE)
  cache.py                cache record and housekeeping (same module as the flood series)
scripts/cache.py          list / clean the download cache
  viewer_template.html    the viewer page
tests/                    synthetic data and its config
```

## Data credits

- Copernicus Sentinel-2 L2A data (ESA), accessed through Microsoft Planetary Computer.
- Funk, C. et al. CHIRPS v3, Climate Hazards Center, UC Santa Barbara.
- Muñoz Sabater, J. ERA5-Land monthly averaged data from 1950 to present. Copernicus
  Climate Change Service (C3S) Climate Data Store. doi:10.24381/cds.68d2bb30.
  Contains modified Copernicus Climate Change Service information.
- Copernicus DEM GLO-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH
  2014-2018, provided under COPERNICUS by the European Union and ESA.

## Cite

See `CITATION.cff` (GitHub shows a "Cite this repository" button); every viewer page also
carries its own "How to cite" line with the DOI. After the first Zenodo release, put the
concept DOI ("Cite all versions") in `CITATION.cff` so the viewers and the citation point
to every version.

## Licence

MIT (code). Data keep their own licences.
