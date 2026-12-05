# Changelog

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
