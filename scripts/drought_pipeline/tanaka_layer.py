"""The Tanaka (illuminated contour) map of the valley as a layer of the viewer.

It reads the GeoPackage that SDG11-TANAKA-STYLE writes for the same area (layers `bands`,
with each band's fill colour, and `tanaka`, the styled contour segments with their colour
and width) and draws it onto the valley frame, so the terrain and the drought maps can be
compared in one viewer. Nothing is recomputed: colours and widths are the Tanaka run's own.

The GeoPackage is a local input, so where it came from must be stated (tanaka.origin.name
and .url, e.g. its Zenodo DOI); the origin and the file's SHA-256 go to provenance.json.
Both pipelines map Honduras in UTM 16N (EPSG:32616), so the layers line up; a GeoPackage in
another CRS is refused rather than silently misplaced.
"""

from pathlib import Path

import numpy as np

from .config import resolve

REQUIRED_ORIGIN = ("name", "url")
DEFAULTS = {"show": False, "path": None, "width_scale": 1.0, "poster_width_in": 10.0,
            "origin": {}}


def tanaka_config(cfg):
    """Merge config `tanaka` over the defaults and check it (before any download)."""
    tc = {**DEFAULTS, **(cfg.get("tanaka") or {})}
    if not tc["show"]:
        return tc
    path = resolve(cfg, tc.get("path") or "")
    if not tc.get("path") or not Path(path).exists():
        raise ValueError(f"tanaka.path: file not found: {path}\n"
                         "Point it at the tanaka_<area>.gpkg of your SDG11-TANAKA-STYLE run "
                         "(or set tanaka.show: false).")
    og = tc.get("origin") or {}
    missing = [k for k in REQUIRED_ORIGIN if not str(og.get(k) or "").strip()]
    if missing:
        raise ValueError("tanaka: say where the GeoPackage comes from - add to the config:\n"
                         "  tanaka:\n    origin:\n      name: <e.g. SDG11-TANAKA-STYLE 1.3.0, "
                         "Valle de Otoro>\n      url: <e.g. the Zenodo DOI of the record>\n"
                         f"Missing: {', '.join('origin.' + k for k in missing)}")
    tc["_path"] = str(path)
    return tc


def _read(path, layer, crs):
    import pyogrio
    import shapely
    info = pyogrio.read_info(path, layer=layer)
    src = str(info.get("crs") or "")
    if src.upper() != str(crs).upper():
        raise ValueError(f"tanaka: layer {layer!r} is in {src or 'an unknown CRS'}, the valley map "
                         f"is in {crs}. Export the Tanaka run in the same UTM zone.")
    meta, _, wkb, fields = pyogrio.raw.read(path, layer=layer)
    return shapely.from_wkb(wkb), {n: np.asarray(fields[i]) for i, n in enumerate(meta["fields"])}


def _patch(geom, color):
    import shapely
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as MplPath
    verts, codes = [], []
    for poly in shapely.get_parts(geom):
        if poly.is_empty or poly.geom_type != "Polygon":
            continue
        for ring in [poly.exterior, *poly.interiors]:
            xy = np.asarray(ring.coords)
            verts.append(xy)
            codes.append([MplPath.MOVETO] + [MplPath.LINETO] * (len(xy) - 2) + [MplPath.CLOSEPOLY])
    if not verts:
        return None
    return PathPatch(MplPath(np.concatenate(verts), np.concatenate(codes)), facecolor=color,
                     edgecolor=color, linewidth=0.3)


def render_rgba(tc, grid, max_px):
    """The Tanaka map drawn on the grid's frame, as an RGBA array (transparent outside)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import shapely
    from matplotlib.collections import LineCollection
    left, right, bottom, top = grid.extent
    k = max(1, int(np.ceil(max(grid.shape) / max_px)))
    h, w = int(np.ceil(grid.height / k)), int(np.ceil(grid.width / k))
    fig = plt.figure(figsize=(w / 100, h / 100), dpi=100)
    fig.patch.set_alpha(0)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    ax.set_xlim(left, right)
    ax.set_ylim(bottom, top)
    bands, bf = _read(tc["_path"], "bands", grid.crs)
    for g, c in zip(bands, bf.get("fill_hex", ["#888888"] * len(bands))):
        p = _patch(g, str(c))
        if p is not None:
            ax.add_patch(p)
    segs, sf = _read(tc["_path"], "tanaka", grid.crs)
    # widths: the Tanaka poster's points, scaled to this image as if it were the poster
    scale = (w / 100) / float(tc["poster_width_in"]) * float(tc["width_scale"])
    order = np.argsort(sf["lit"]) if "lit" in sf else np.arange(len(segs))   # shaded first
    lines = [np.asarray(shapely.get_coordinates(segs[i])) for i in order]
    ax.add_collection(LineCollection(lines, colors=[str(sf["color_hex"][i]) for i in order],
                                     linewidths=sf["width_pt"][order].astype(float) * scale,
                                     capstyle="round"))
    fig.canvas.draw()
    rgba = np.asarray(fig.canvas.buffer_rgba()).copy()
    plt.close(fig)
    return rgba.astype("float32") / 255.0, {"bands": int(len(bands)), "segments": int(len(segs))}
