"""Origin (state) × DC matrix heat map: PNG (300 dpi), SVG and interactive HTML.

Rows and columns sorted by total, values in cells (blank for zero), row and column
totals, single-hue light-to-dark scale, slim colour bar, no title inside the image.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .formatting import GREY, LIGHT, NAVY, PINK, figsize, fonts, heat_cmap, inr_group, pct


def render_matrix_static(m: pd.DataFrame, out_base: Path, size: str, highlight: set,
                         caption: str | None, settings: dict) -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    f = fonts(settings)
    body = m.drop(index="Total", errors="ignore").drop(columns="Total", errors="ignore")
    rows, cols = list(body.index), list(body.columns)
    nr, nc = len(rows), len(cols)
    w, h = figsize(size)
    # grow with the table so every cell stays readable; slides scale the image down
    w = max(w, 1.1 + 0.55 * (nc + 1))
    h = max(h, 0.8 + 0.2 * (nr + 1))
    fig, ax = plt.subplots(figsize=(w, h))
    vals = body.to_numpy(dtype=float)
    masked = np.ma.masked_where(vals == 0, vals)
    cmap = heat_cmap().with_extremes(bad="white")
    im = ax.imshow(masked, cmap=cmap, aspect="auto", vmin=0, vmax=vals.max() if vals.size else 1)
    fs = max(4.5, min(8, 120 / max(nr, nc, 1)))
    vmax = vals.max() if vals.size else 1
    for i in range(nr):
        for j in range(nc):
            v = vals[i, j]
            if v:
                ax.text(j, i, inr_group(v), ha="center", va="center", fontsize=fs, family=f["body"],
                        color="white" if v > 0.55 * vmax else NAVY)
    # totals: an extra column and row drawn as text
    for i, r in enumerate(rows):
        ax.text(nc - 0.5 + 0.6, i, inr_group(m.loc[r, "Total"]), ha="left", va="center",
                fontsize=fs, family=f["label"], color=NAVY)
    for j, c in enumerate(cols):
        ax.text(j, nr - 0.5 + 0.45, inr_group(m.loc["Total", c]), ha="center", va="top",
                fontsize=fs, family=f["label"], color=NAVY)
    ax.text(nc - 0.5 + 0.6, nr - 0.5 + 0.45, inr_group(m.loc["Total", "Total"]), ha="left", va="top",
            fontsize=fs, family=f["label"], color=NAVY)
    ax.text(nc - 0.5 + 0.6, -0.9, "Total", ha="left", va="bottom", fontsize=fs, family=f["label"], color=NAVY)
    ax.text(-0.6, nr - 0.5 + 0.45, "Total", ha="right", va="top", fontsize=fs, family=f["label"], color=NAVY)

    ax.set_xticks(range(nc))
    ax.set_xticklabels(cols, rotation=45, ha="left", fontsize=fs, family=f["label"])
    ax.xaxis.tick_top()
    ax.set_yticks(range(nr))
    ax.set_yticklabels(rows, fontsize=fs, family=f["label"])
    for lab in ax.get_xticklabels():
        lab.set_color(PINK if lab.get_text() in highlight else NAVY)
    for lab in ax.get_yticklabels():
        lab.set_color(NAVY)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xticks(np.arange(-0.5, nc, 1), minor=True)
    ax.set_yticks(np.arange(-0.5, nr, 1), minor=True)
    ax.grid(which="minor", color=LIGHT, linewidth=0.6)
    ax.tick_params(which="minor", length=0)
    # colour bar sits to the right of the totals column, clear of the numbers
    from mpl_toolkits.axes_grid1.inset_locator import inset_axes
    cax = inset_axes(ax, width="2%", height="100%", loc="lower left",
                     bbox_to_anchor=(1 + 1.6 / max(nc, 1), 0, 1, 1), bbox_transform=ax.transAxes, borderpad=0)
    cb = fig.colorbar(im, cax=cax)
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=fs - 0.5, colors=NAVY, length=0)
    cb.ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: inr_group(v)))
    if caption:
        fig.text(0.01, 0.005, caption, fontsize=fs, family=f["body"], color=GREY, ha="left", va="bottom")
    paths = [out_base.with_suffix(".png"), out_base.with_suffix(".svg")]
    fig.savefig(paths[0], dpi=300, facecolor="white", bbox_inches="tight", pad_inches=0.05)
    fig.savefig(paths[1], facecolor="white", bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    return paths


def render_matrix_html(m: pd.DataFrame, df: pd.DataFrame, out_base: Path, units: str,
                       row_key: str = "source_state") -> Path:
    import plotly.graph_objects as go

    body = m.drop(index="Total", errors="ignore").drop(columns="Total", errors="ignore")
    total = float(m.loc["Total", "Total"]) or 1.0
    # top 3 partners behind each cell: sources, or vendors when the rows are sources
    partner = "source" if row_key != "source" else ("vendor" if "vendor" in df else None)
    tops = {}
    if partner:
        g = (df[df[row_key].isin(body.index)].groupby([row_key, "dc_name", partner])["value"].sum()
             .reset_index().sort_values("value", ascending=False))
        tops = {k: ", ".join(f"{p} ({inr_group(v)})" for p, v in zip(x[partner].head(3), x.value.head(3)))
                for k, x in g.groupby([row_key, "dc_name"])}
    label = {"source": "Top sources", "vendor": "Top vendors"}.get(partner, "Top partners")
    z = body.to_numpy(dtype=float)
    text = [[inr_group(v) if v else "" for v in row] for row in z]
    hover = [[(f"<b>{r} → {c}</b><br>{inr_group(z[i][j])} {units} · {pct(z[i][j] / total)} of total"
               f"<br>{label}: {tops.get((r, c), '-')}") if z[i][j] else ""
              for j, c in enumerate(body.columns)] for i, r in enumerate(body.index)]
    fig = go.Figure(go.Heatmap(
        z=np.where(z == 0, np.nan, z), x=list(body.columns), y=list(body.index),
        text=text, texttemplate="%{text}", hovertext=hover, hoverinfo="text",
        colorscale=[[0, LIGHT], [1, NAVY]], colorbar=dict(thickness=8), xgap=1, ygap=1))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(side="top")
    fig.update_layout(plot_bgcolor="white", margin=dict(l=10, r=10, t=80, b=10),
                      font=dict(family="Pilat Light, Arial", color=NAVY),
                      height=max(400, 28 * len(body.index) + 150))
    p = out_base.with_suffix(".html")
    fig.write_html(p, include_plotlyjs=True, full_html=True)
    return p
