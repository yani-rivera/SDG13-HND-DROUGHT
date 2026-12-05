# Changelog


## 0.9.0

Added
- `report`: a run report, `report_<area>.pdf`, like the flood and Tanaka pipelines': what the
  run found (NDVI change, rain and temperature against the normal, satellite scenes), what was
  made, the area, where every input came from (origins and file hashes, the Tanaka layer
  included), settings, how to reproduce, credits, how to cite, then every poster. Each page
  is signed. Optional config block in config/new_blocks_0.9.0.yaml.

Changed
- Locator: department names in a strip under the country, two per line (never outside the box).
- `--only` takes map names with spaces, commas or both.

## 0.8.1 (2026-12-05)

- `render.signature.logo_tint`: `auto` gives a one-colour logo the poster's text colour
  (cream on dark posters, ink on light ones), or set a colour; `none` keeps a colour logo
  as it is. The viewer's mark follows the same setting.

## 0.8.0 (2026-12-05)

- `render.signature`: a signature on every poster (a line in the footer and a mark inside the
  map corner, so it survives a cropped screenshot) and in the viewer's map corner. Text
  defaults to "Map: <author> · ORCID <id>" from CITATION.cff; optional PNG logo; corner,
  opacity and size in the config. Same `signature.py` as SDG13-HND-FLOOD and SDG11-TANAKA-STYLE.
- `config/new_blocks.yaml` lists every block added since the config was last shipped.

## 0.7.0 (2026-12-05)

- `CITATION.cff` (new): title, version, author with ORCID, licence, keywords; GitHub shows a
  "Cite this repository" button and Zenodo reads it. Add the concept DOI once archived.
- The viewer shows **How to cite**, written from `CITATION.cff`, with a link to the DOI
  (only a well-formed DOI becomes a link). Same in SDG13-HND-FLOOD and SDG11-TANAKA-STYLE.

## 0.6.1 (2026-12-05)

Security and mobile check of the viewer (7 screen sizes from a 320 px phone to a 1920 px
desktop, touch, keyboard, and a page built from hostile names).
- Fixed: the Content-Security-Policy hashes are taken from the page template before the
  data goes in, and every `<`, `>` and `&` in the embedded data is written as a `\u` escape.
  Before, a title or place name containing `<script>` made the policy block the page's own
  script (blank viewer; nothing injected ever ran).
- File links accept plain file names only and point to `./name`, never to a URL.
- Toggles: 44 px touch targets, larger checkboxes; credits at 12 px.

## 0.6.0 (2026-12-05)

- Graphs in the viewer: each map shows its graph in the side panel, drawn as SVG (sharp on
  any screen; hover or long-press a box, bar or dot for its numbers). Vegetation: one box per year on the valley floor (NDVI, 5–95 % whiskers), the target year coloured by its change. Rain and temperature: per month, a box of the normal years (whiskers: lowest and highest year) with the target year as a dot.
- Viewer module and page synced between the drought and flood series (box plots added).
- `config/new_blocks.yaml`: the locator now starts switched off, like `tanaka`.

## 0.5.0 (2026-12-05)

- Optional `tanaka`: the Tanaka map of the valley (GeoPackage of an SDG11-TANAKA-STYLE run,
  origin required, SHA-256 recorded) as the first layer of the viewer, with its own colours
  and line widths and tap-to-read height above sea. Off without the block.
- Optional `locator`: inset on the NDVI, rain, temperature and satellite posters,
  `locator_<area>.png`, and in the viewer (same module as SDG11-TANAKA-STYLE 1.4.0 and
  SDG13-HND-FLOOD, with `highlight: overlap`). Off without the block.
- Cache record `data/raw/cache_manifest.csv` written after every run, and
  `scripts/cache.py list | clean [--yes]` to see which cached files are in use, stale
  (old scene settings or old names) or partial, and to move them to `data/raw/_to_delete/`.
- New dependencies: shapely and pyogrio (pip wheels and conda-forge, every OS).
- New config blocks are in `config/new_blocks.yaml` to copy into your own config;
  `config/config.yaml` is no longer shipped in updates.

## 0.4.0 (2026-12-05)

- Interactive viewer `drought_<area>.html`, one self-contained page per run: every map as
  a layer (vegetation, rain, temperature, satellite views), valley and region views, tap
  to read values (NDVI change with the year and the normal; rain % and mm; temperature
  difference and mean), opacity, places and relief toggles, legend, summary, file links.
  No external resources; Content-Security-Policy with hashes; text set as plain text;
  desktop, phone and keyboard. WebP map images (`viewer.image_format`). New `viewer:`
  config block. Same `web.py` and page as SDG13-HND-FLOOD 0.3.0.

## 0.3.0 (2026-12-05)

Cleaner composites for the NDVI map and the satellite view. **Results change**: rerun both
maps (old caches are not reused, see below).
- Scenes are picked per Sentinel-2 tile (`ndvi.scenes_per_tile`, default on), so an area on
  a tile edge gets `max_items_per_year` scenes on each side. Fixes the straight seam with
  extra gaps and leftover clouds on the eastern side of the Otoro image.
- Clouds and shadows are widened by `ndvi.cloud_buffer_m` (default 60 m, plus one pixel
  for resampling), and the SCL "unclassified" class is masked (`ndvi.mask_unclassified`).
- The selection settings are part of the NDVI and image cache file names.
- The NDVI cache keeps its scene IDs (`_scenes.txt`), so provenance lists the scenes even
  when the composite comes from the cache. The image scenes CSV gains `mgrs_tile`.
- Runs print the scenes per tile; provenance records the selection settings.

## 0.2.1 (2026-12-05)

- No more "All-NaN slice encountered" warning: pixels that are cloudy in every scene are
  left as gaps quietly (new `median_of_clear` in sentinel2.py, used by NDVI and imagery).
- The image step always prints the clear share of the valley, with a hint when below 90 %.

## 0.2.0 (2026-12-05)

Satellite view of the valley.
- New map `image`: a cloud-free season composite of Sentinel-2 L2A (red, green, blue,
  near-infrared; per-pixel median of clear pixels), drawn as a true-colour poster and a
  smaller false-colour companion (near-infrared, red, green) with a colour key.
- It uses the same scenes as the NDVI map (same search, cloud filter and scene cap), and
  writes a 4-band reflectance GeoTIFF and a CSV of the scenes (utf-8-sig); scene IDs, the
  clear share and the colour settings go into provenance.json.
- Scene search and band reading moved from ndvi.py to a shared sentinel2.py (NDVI results
  unchanged).
- Poster frame: accepts an image, a colour key or a short note in the footer, and scales
  the text for narrower posters. Existing posters look the same.
- New `imagery:` config section and checks; `local` source (`image_<year>.tif`) and
  synthetic test image.

## 0.1.0 (2026-12-04)

First version.
- Three maps of a target year against the normal, each as a poster, a GeoTIFF and a CSV:
  NDVI change (Sentinel-2 L2A, Planetary Computer), rain as % of normal (CHIRPS v3),
  temperature difference (ERA5-Land monthly means, CDS).
- Valley grid for NDVI; wider region grid for rain and temperature, with the valley box
  outlined. Monthly lollipops for the valley floor; NDVI histogram for the valley floor.
- Relief under every map as shadows and soft highlights (Copernicus GLO-30).
- Months not published yet are skipped, and the normal uses the same months.
- Sentinel-2 processing-baseline 04.00 offset removed so all years compare.
- `local` source for every dataset (your own GeoTIFFs), offline synthetic test,
  provenance.json and run log per run. Names, boxes and places only in catalogs/.
