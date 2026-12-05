"""Small graph under each map: monthly lollipops (rain, temperature) or a histogram (NDVI)."""

import calendar

import numpy as np


def _style(ax, color):
    ax.set_facecolor("none")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("bottom", "left"):
        ax.spines[side].set_color(color)
        ax.spines[side].set_alpha(0.5)
        ax.spines[side].set_linewidth(0.6)
    ax.tick_params(colors=color, labelsize=7, length=2, width=0.5)


def monthly(ax, rows, kind, cmap, norm, color, background, target_year, normal_label):
    """rows: [{month, target, normal}] for the valley. kind: rain | temperature.
    Normal as a soft bar (rain) or a ring (temperature); the target year as a lollipop
    coloured like the map."""
    x = np.arange(len(rows))
    t = np.array([r["target"] for r in rows])
    n = np.array([r["normal"] for r in rows])
    anomaly = (t / n * 100) if kind == "rain" else (t - n)
    colors = cmap(norm(anomaly))
    if kind == "rain":
        ax.bar(x, n, width=0.6, color=color, alpha=0.18, zorder=1, label=normal_label)
        base = np.zeros_like(t)
        ax.set_ylabel("Rain (mm)", color=color, fontsize=7, labelpad=2)
        ax.set_ylim(0, max(np.nanmax(t), np.nanmax(n)) * 1.15)
    else:
        ax.scatter(x, n, s=40, facecolors="none", edgecolors=color, linewidths=0.9,
                   zorder=2, label=normal_label)
        lo = min(np.nanmin(t), np.nanmin(n))
        hi = max(np.nanmax(t), np.nanmax(n))
        pad = max((hi - lo) * 0.25, 0.5)
        ax.set_ylim(lo - pad, hi + pad)
        base = n                                     # stem = difference from the normal
        ax.set_ylabel("Temperature (°C)", color=color, fontsize=7, labelpad=2)
    ax.vlines(x, base, t, colors=colors, linewidth=1.6, zorder=3)
    ax.scatter(x, t, s=26, c=colors, edgecolors=color, linewidths=0.5, zorder=4,
               label=str(target_year))
    ax.set_xticks(x, [calendar.month_abbr[r["month"]] for r in rows])
    ax.set_xlim(-0.6, len(rows) - 0.4)
    _style(ax, color)
    leg = ax.legend(loc="upper right", fontsize=6.5, frameon=False, labelcolor=color,
                    ncol=2, handlelength=1.2)
    for h in leg.legend_handles:
        h.set_alpha(1)
    title = "Monthly rain in the valley" if kind == "rain" else "Monthly temperature in the valley"
    return title


def histogram(ax, values, cmap, norm, color, label):
    """Distribution of a change map (e.g. NDVI difference) over the valley floor."""
    v = values[np.isfinite(values)]
    lim = max(abs(norm.vmin), abs(norm.vmax))
    edges = np.linspace(-lim, lim, 41)
    counts, _ = np.histogram(np.clip(v, -lim, lim), bins=edges)
    share = counts / max(counts.sum(), 1) * 100
    mids = (edges[:-1] + edges[1:]) / 2
    ax.bar(edges[:-1], share, width=np.diff(edges), align="edge", color=cmap(norm(mids)),
           edgecolor=color, linewidth=0.2, zorder=2)
    ax.axvline(0, color=color, linewidth=0.6, alpha=0.6, zorder=3)
    med = float(np.median(v)) if v.size else float("nan")
    ax.axvline(med, color=color, linewidth=1.0, linestyle=(0, (3, 2)), zorder=4)
    ax.text(med, share.max() * 1.05, f"median {med:+.2f}",
            color=color, fontsize=6.5, ha="center", va="bottom")
    ax.set_xlim(-lim, lim)
    ax.set_ylim(0, share.max() * 1.25 if share.max() > 0 else 1)
    ax.set_xlabel(label, color=color, fontsize=7, labelpad=1)
    ax.set_ylabel("Share of valley floor (%)", color=color, fontsize=7, labelpad=2)
    _style(ax, color)
    return "Change across the valley floor"
