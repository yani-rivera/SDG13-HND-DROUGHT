"""Poster for one map of the series, in the same frame as the Tanaka posters:
title band, map (data over a soft hillshade, or a satellite image), optional graph band,
footer with credits and a colour scale, a colour key or a short note."""

import textwrap

import matplotlib
matplotlib.use("Agg")  # headless, works on any OS
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import patheffects
from matplotlib.patches import Rectangle

from . import signature
from .legend import add_color_scale, add_footer_note, add_north_star, add_scale_bar, add_swatch_key

HEADER_IN, FOOTER_IN = 1.3, 0.9
BASE_WIDTH_IN = 10          # text sizes are set for this width and shrink for narrower posters


def relief_rgba(hill, strength, altitude_deg=45):
    """Relief as shadows and soft highlights only, so flat ground keeps the data colours
    untouched: slopes facing away from the light darken, slopes facing it brighten a little."""
    flat = np.sin(np.deg2rad(altitude_deg))           # hillshade value of flat ground
    dark = np.clip((flat - hill) / flat, 0, 1)
    light = np.clip((hill - flat) / (1 - flat), 0, 1)
    rgba = np.zeros(hill.shape + (4,), dtype="float32")
    rgba[..., :3] = (light > 0)[..., None] * 1.0      # white where lit, black where shaded
    rgba[..., 3] = np.where(light > 0, light * strength * 0.5, dark * strength)
    return rgba


def _plain(text):
    return str(text).replace("$", r"\$")


def render_poster(grid, data, cmap, norm, hill, texts, rcfg, out_base, places=(),
                  box=None, chart=None, key=None, locator=None):
    """data: array on the grid, or an RGBA image (rows, cols, 4) with cmap=None.
    texts: {title, subtitle, scale_label, credits, fmt, note}.
    places: [(x, y, name)] in map units. box: (left, right, bottom, top) to outline.
    chart: callable(ax) -> heading, drawn in a band under the map, or None.
    key: [(colour, label)] drawn in the footer instead of the colour scale (images).
    locator: {"bnd", "lc"} from locator.py: inset of the country with this map's frame."""
    left, right, bottom, top = grid.extent
    aspect = (top - bottom) / (right - left)
    fig_w = rcfg["figure_width_in"]
    graph_h = float(rcfg.get("graph_height_in", 1.8)) if chart else 0.0
    fig_h = fig_w * aspect + HEADER_IN + FOOTER_IN + graph_h
    bg, tc = rcfg["background"], rcfg["title_color"]
    fig = plt.figure(figsize=(fig_w, fig_h), facecolor=bg)
    ax = fig.add_axes([0, (FOOTER_IN + graph_h) / fig_h, 1, fig_w * aspect / fig_h])
    ax.set_axis_off()

    is_image = cmap is None
    ax.imshow(np.full(grid.shape, 0.55 if is_image else 1.0), extent=grid.extent,
              cmap="gray", vmin=0, vmax=1, interpolation="nearest",
              zorder=0)                                          # neutral base under gaps
    if is_image:
        ax.imshow(data, extent=grid.extent, interpolation=rcfg.get("interpolation",
                                                                   "bilinear"), zorder=1)
    else:
        ax.imshow(np.ma.masked_invalid(data), extent=grid.extent, cmap=cmap, norm=norm,
                  interpolation=rcfg.get("interpolation", "bilinear"), zorder=1)
    if hill is not None and rcfg.get("hillshade_alpha", 0) > 0:
        ax.imshow(relief_rgba(hill, float(rcfg["hillshade_alpha"]),
                              float(rcfg.get("light_altitude_deg", 45))),
                  extent=grid.extent, interpolation="bilinear", zorder=2)
    halo = [patheffects.withStroke(linewidth=2.4, foreground=bg)]
    if box is not None:
        bl, br, bb, bt = box
        ax.add_patch(Rectangle((bl, bb), br - bl, bt - bb, fill=False, edgecolor=tc,
                               linewidth=1.0, linestyle=(0, (4, 3)), zorder=4,
                               path_effects=halo))
    for x, y, name in places:
        ax.plot(x, y, "o", ms=4.5, mfc=tc, mec=bg, mew=1.0, zorder=5)
        ax.text(x, y + (top - bottom) * 0.012, _plain(name), color=tc, fontsize=8,
                ha="center", va="bottom", zorder=5, path_effects=halo)
    ax.set_xlim(left, right)
    ax.set_ylim(bottom, top)
    ax.set_aspect("auto")

    k = min(1.0, fig_w / BASE_WIDTH_IN)                          # text scale
    if key:
        add_swatch_key(fig, key, texts.get("scale_label", ""), tc, bg, fig_h, FOOTER_IN,
                       fontsize=max(6.0, 7.5 * k))
    elif not is_image:
        add_color_scale(fig, cmap, norm, texts["scale_label"], tc, fig_h, FOOTER_IN,
                        fmt=texts.get("fmt", "{:,.0f}"))
    if texts.get("note") and not key:
        add_footer_note(fig, texts["note"], tc, fig_h, FOOTER_IN, wrap=int(4.0 * fig_w))
    if locator is not None and locator["lc"]["show"]:
        from .locator import add_inset
        add_inset(ax, locator["bnd"], locator["lc"], grid.extent, None, tc, bg)
    add_scale_bar(ax, grid.extent, rcfg.get("scale_bar", {}), tc, bg)
    add_north_star(ax, rcfg.get("north_star", {}), tc, bg, bg)
    signature.draw_corner(ax, tc, bg)

    if chart:
        cax = fig.add_axes([0.09, (FOOTER_IN + 0.42) / fig_h, 0.86, (graph_h - 0.72) / fig_h])
        heading = chart(cax)
        cax.text(0.5, 1.04, heading, transform=cax.transAxes, color=tc, fontsize=8,
                 alpha=0.9, ha="center", va="bottom")

    fig.text(0.5, 1 - 0.55 / fig_h, _plain(texts["title"]), ha="center", va="center",
             color=tc, fontsize=max(18.0, 30 * k), fontweight="bold",
             fontfamily="DejaVu Sans")
    subtitle = "\n".join(textwrap.wrap(_plain(texts["subtitle"]), int(9.5 * fig_w / k)))
    fig.text(0.5, 1 - 1.0 / fig_h, subtitle, ha="center", va="center",
             color=tc, fontsize=max(9.0, 12 * k), alpha=0.85, linespacing=1.15)
    credits = "\n".join(textwrap.wrap(" ".join(texts["credits"].split()), int(9.5 * fig_w)))
    fig.text(0.02, 0.4 / fig_h, credits, ha="left", va="center", color=tc, fontsize=6.5,
             alpha=0.75)
    signature.draw_footer(fig, tc, fig_h)

    written = []
    for fmt in rcfg["formats"]:
        path = f"{out_base}.{fmt}"
        fig.savefig(path, dpi=rcfg["dpi"], facecolor=bg)
        written.append(path)
    plt.close(fig)
    return written
