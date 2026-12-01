"""India maps: DC bubbles, source bubbles, density surface and source -> DC flows.

Static PNG (300 dpi) + SVG via matplotlib, interactive HTML via plotly (drawn on the
same boundary file, works offline). Bubble AREA is proportional to volume. Labels are
placed with adjustText so they don't overlap. No titles or legends inside the image.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from .formatting import GREEN, GREY, LIGHT, NAVY, PINK, figsize, fonts, heat_cmap, inr_group, pct

_BOUNDARY = {}


def load_boundary(path: Path):
    key = str(path)
    if key not in _BOUNDARY:
        import geopandas as gpd
        _BOUNDARY[key] = gpd.read_file(path)
    return _BOUNDARY[key]


# ── Point tables ─────────────────────────────────────────────────────────
def _partners(df, key, partner, k=3):
    g = df.groupby([key, partner])["value"].sum().reset_index().sort_values("value", ascending=False)
    return {n: ", ".join(f"{p} ({inr_group(v)})" for p, v in zip(x[partner].head(k), x["value"].head(k)))
            for n, x in g.groupby(key)}


def dc_points(df, highlight):
    d = df[df["dc_lat"].notna()]
    g = d.groupby("dc_name").agg(lat=("dc_lat", "first"), lon=("dc_lon", "first"), value=("value", "sum"),
                                 dc=("dc", "first")).reset_index().rename(columns={"dc_name": "name"})
    g["highlight"] = g["name"].isin(highlight) | g["dc"].isin(highlight)
    g["partners"] = g["name"].map(_partners(d[~d["unmapped"]], "dc_name", "source"))
    return g.sort_values("value", ascending=False).reset_index(drop=True)


def source_points(df, highlight):
    d = df[(~df["unmapped"]) & df["src_lat"].notna()]
    g = d.groupby("source").agg(lat=("src_lat", "first"), lon=("src_lon", "first"),
                                value=("value", "sum")).reset_index().rename(columns={"source": "name"})
    g["highlight"] = g["name"].isin(highlight)
    g["partners"] = g["name"].map(_partners(d, "source", "dc_name"))
    return g.sort_values("value", ascending=False).reset_index(drop=True)


def flow_lines(df, min_share, total):
    d = df[(~df["unmapped"]) & df["src_lat"].notna() & df["dc_lat"].notna()]
    g = d.groupby(["source", "dc_name"]).agg(slat=("src_lat", "first"), slon=("src_lon", "first"),
                                             dlat=("dc_lat", "first"), dlon=("dc_lon", "first"),
                                             value=("value", "sum")).reset_index()
    g["share"] = g["value"] / total if total else 0
    g = g[(g["share"] >= min_share) & (g["value"] > 0)]
    return g.sort_values("value").reset_index(drop=True)          # largest drawn last (on top)


# ── Static drawing (one axes) ────────────────────────────────────────────
def _base(ax, gdf):
    gdf.plot(ax=ax, color=LIGHT, edgecolor=GREY, linewidth=0.25)
    minx, miny, maxx, maxy = gdf.total_bounds
    ax.set_xlim(minx - 0.5, maxx + 0.5)
    ax.set_ylim(miny - 0.5, maxy + 0.5)
    ax.set_aspect(1 / math.cos(math.radians((miny + maxy) / 2)))
    ax.set_axis_off()


def _area(values, vmax, smax):
    return np.clip(values, 0, None) / (vmax or 1) * smax


def draw_bubbles(ax, gdf, pts, f, vmax, smax=900, label=True, fs=6, note=None):
    _base(ax, gdf)
    if pts.empty:
        return
    colors = [PINK if h else NAVY for h in pts["highlight"]]
    ax.scatter(pts["lon"], pts["lat"], s=_area(pts["value"].to_numpy(), vmax, smax), c=colors,
               alpha=0.75, edgecolors="white", linewidths=0.4, zorder=3)
    if label:
        from adjustText import adjust_text
        texts = [ax.text(r.lon, r.lat, f"{r.name}\n{inr_group(r.value)}", fontsize=fs, family=f["label"],
                         color=PINK if r.highlight else NAVY, zorder=4, linespacing=0.95)
                 for r in pts.itertuples()]
        adjust_text(texts, ax=ax, arrowprops=dict(arrowstyle="-", color=GREY, lw=0.4),
                    expand=(1.15, 1.3), force_text=(0.4, 0.6))
    if note:
        ax.text(0.99, 0.01, note, transform=ax.transAxes, ha="right", va="bottom", fontsize=fs,
                family=f["body"], color=GREY)


def draw_density(ax, gdf, pts, f, gridsize=28, vmax=None):
    _base(ax, gdf)
    if pts.empty:
        return None
    minx, miny, maxx, maxy = gdf.total_bounds
    hb = ax.hexbin(pts["lon"], pts["lat"], C=pts["value"].clip(lower=0), reduce_C_function=np.sum,
                   gridsize=gridsize, extent=(minx, maxx, miny, maxy), cmap=heat_cmap(),
                   mincnt=1, linewidths=0.2, edgecolors="white", zorder=3, vmin=0, vmax=vmax)
    return hb


def draw_flows(ax, gdf, lines, dcs, f, vmax, wmax=4.0, fs=6, highlight=()):
    _base(ax, gdf)
    if lines.empty:
        return
    cmap = heat_cmap()
    for r in lines.itertuples():                      # ascending, so big flows end on top
        t = r.value / (vmax or 1)
        ax.plot([r.slon, r.dlon], [r.slat, r.dlat], color=cmap(0.25 + 0.75 * t),
                linewidth=0.3 + wmax * t, alpha=0.9, solid_capstyle="round", zorder=3)
    src = lines.groupby("source").agg(lat=("slat", "first"), lon=("slon", "first"))
    ax.scatter(src["lon"], src["lat"], s=4, color=GREEN, zorder=4, linewidths=0)
    if not dcs.empty:
        ax.scatter(dcs["lon"], dcs["lat"], s=18, c=[PINK if h else NAVY for h in dcs["highlight"]],
                   zorder=5, edgecolors="white", linewidths=0.4)
        from adjustText import adjust_text
        texts = [ax.text(r.lon, r.lat, r.name, fontsize=fs, family=f["label"],
                         color=PINK if r.highlight else NAVY, zorder=6) for r in dcs.itertuples()]
        adjust_text(texts, ax=ax, arrowprops=dict(arrowstyle="-", color=GREY, lw=0.4))


# ── Figures (single or small multiples) ──────────────────────────────────
def _grid(n):
    cols = min(4, n)
    return math.ceil(n / cols), cols


def save_fig(fig, out_base: Path) -> list[Path]:
    paths = [out_base.with_suffix(".png"), out_base.with_suffix(".svg")]
    fig.savefig(paths[0], dpi=300, facecolor="white", bbox_inches="tight", pad_inches=0.02)
    fig.savefig(paths[1], facecolor="white", bbox_inches="tight", pad_inches=0.02)
    return paths


def render_static(view: str, panels: list[tuple[str, pd.DataFrame]], gdf, cfg: dict, opts: dict,
                  out_base: Path, settings: dict) -> list[Path]:
    """panels: [(label, df)] - one panel normally, one per month with --by-month."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    f = fonts(settings)
    hl = set(opts["highlight"])
    n = len(panels)
    w, h = figsize(opts["size"])
    if n > 1:
        r, c = _grid(n)
        fig, axes = plt.subplots(r, c, figsize=(w, h * r / max(1, c / 2)))
        axes = np.atleast_1d(axes).ravel()
    else:
        fig, ax = plt.subplots(figsize=(w, h))
        axes = [ax]
    fs = 6 if n == 1 else 4
    smax = (900 if opts["size"] == "full" else 650) / (n ** 0.5)

    # one scale across all panels so months compare fairly
    if view == "dc_map":
        all_pts = [dc_points(d, hl) for _, d in panels]
    elif view in ("source_map", "density"):
        all_pts = [source_points(d, hl) for _, d in panels]
    else:
        tot = [float(d["value"].sum()) for _, d in panels]
        all_pts = [flow_lines(d, cfg["min_flow_share"], t) for (_, d), t in zip(panels, tot)]
    vmax = max([p["value"].max() for p in all_pts if not p.empty] or [1])

    hb = None
    for ax, (label, d), pts in zip(axes, panels, all_pts):
        if view == "dc_map":
            draw_bubbles(ax, gdf, pts, f, vmax, smax, fs=fs)
        elif view == "source_map":
            top, rest_n, _ = pts.head(opts["top"]), max(0, len(pts) - opts["top"]), None
            draw_bubbles(ax, gdf, top, f, vmax, smax, fs=fs,
                         note=f"+ {rest_n} others" if rest_n else None)
        elif view == "density":
            hb = draw_density(ax, gdf, pts, f, gridsize=28 if n == 1 else 18)
        elif view == "flow":
            draw_flows(ax, gdf, pts, dc_points(d, hl), f, vmax, wmax=4.0 / (n ** 0.5), fs=fs, highlight=hl)
        if n > 1:
            ax.set_title(label, fontsize=fs + 1, family=f["label"], color=NAVY)
    for ax in axes[n:]:
        ax.set_axis_off()
    if view == "density" and hb is not None and n == 1:
        cb = fig.colorbar(hb, ax=axes[0], fraction=0.03, pad=0.01, aspect=40)
        cb.outline.set_visible(False)
        cb.ax.tick_params(labelsize=fs - 1, colors=NAVY, length=0)
        cb.ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: inr_group(v)))
    if opts.get("caption"):
        fig.text(0.01, 0.01, opts["caption"], fontsize=fs, family=f["body"], color=GREY)
    paths = save_fig(fig, out_base)
    plt.close(fig)
    return paths


# ── Interactive HTML ─────────────────────────────────────────────────────
def _boundary_traces(gdf):
    import plotly.graph_objects as go
    xs, ys = [], []
    for geom in gdf.geometry.boundary:
        parts = getattr(geom, "geoms", [geom])
        for p in parts:
            x, y = p.xy
            xs += list(x) + [None]
            ys += list(y) + [None]
    return go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=GREY, width=0.6),
                      hoverinfo="skip", showlegend=False)


def render_html(view: str, df: pd.DataFrame, gdf, cfg: dict, opts: dict, out_base: Path, units: str) -> Path:
    import plotly.graph_objects as go

    hl = set(opts["highlight"])
    total = float(df["value"].sum()) or 1.0
    fig = go.Figure(_boundary_traces(gdf))

    def hover(p):
        return [f"<b>{r.name}</b><br>{inr_group(r.value)} {units} · {pct(r.value / total)} of total"
                f"<br>Top partners: {r.partners if isinstance(r.partners, str) else '-'}" for r in p.itertuples()]

    if view in ("dc_map", "source_map"):
        pts = dc_points(df, hl) if view == "dc_map" else source_points(df, hl).head(opts["top"])
        vmax = pts["value"].max() if len(pts) else 1
        size = 2 * np.sqrt(_area(pts["value"].to_numpy(), vmax, 2500) / math.pi)   # area-true diameter
        fig.add_trace(go.Scatter(x=pts["lon"], y=pts["lat"], mode="markers+text",
                                 marker=dict(size=size, color=[PINK if h else NAVY for h in pts["highlight"]],
                                             opacity=0.75, line=dict(color="white", width=0.5)),
                                 text=[f"{n}<br>{inr_group(v)}" for n, v in zip(pts["name"], pts["value"])],
                                 textposition="top center", textfont=dict(size=9, color=NAVY),
                                 hovertext=hover(pts), hoverinfo="text", showlegend=False))
    elif view == "density":
        pts = source_points(df, hl)
        fig.add_trace(go.Histogram2d(x=pts["lon"], y=pts["lat"], z=pts["value"].clip(lower=0), histfunc="sum",
                                     nbinsx=40, nbinsy=40, colorscale=[[0, LIGHT], [1, NAVY]],
                                     colorbar=dict(thickness=8), hovertemplate="%{z:,.0f} " + units + "<extra></extra>",
                                     zmin=0))
        fig.add_trace(go.Scatter(x=pts["lon"], y=pts["lat"], mode="markers", marker=dict(size=3, color=GREEN),
                                 hovertext=hover(pts), hoverinfo="text", showlegend=False))
    elif view == "flow":
        lines = flow_lines(df, cfg["min_flow_share"], total)
        vmax = lines["value"].max() if len(lines) else 1
        from .formatting import heat_cmap
        from matplotlib.colors import to_hex
        cmap = heat_cmap()
        for r in lines.itertuples():
            t = r.value / vmax
            fig.add_trace(go.Scatter(x=[r.slon, r.dlon], y=[r.slat, r.dlat], mode="lines",
                                     line=dict(color=to_hex(cmap(0.25 + 0.75 * t)), width=0.5 + 6 * t),
                                     hovertext=f"<b>{r.source} → {r.dc_name}</b><br>{inr_group(r.value)} {units}"
                                               f" · {pct(r.value / total)} of total",
                                     hoverinfo="text", showlegend=False))
        dcs = dc_points(df, hl)
        fig.add_trace(go.Scatter(x=dcs["lon"], y=dcs["lat"], mode="markers+text", text=dcs["name"],
                                 textposition="top center", textfont=dict(size=9, color=NAVY),
                                 marker=dict(size=9, color=[PINK if h else NAVY for h in dcs["highlight"]]),
                                 hovertext=hover(dcs), hoverinfo="text", showlegend=False))
    minx, miny, maxx, maxy = gdf.total_bounds
    fig.update_xaxes(visible=False, range=[minx - 0.5, maxx + 0.5])
    fig.update_yaxes(visible=False, range=[miny - 0.5, maxy + 0.5],
                     scaleanchor="x", scaleratio=1 / math.cos(math.radians((miny + maxy) / 2)))
    fig.update_layout(plot_bgcolor="white", paper_bgcolor="white", margin=dict(l=5, r=5, t=5, b=5),
                      height=800, font=dict(family="Pilat Light, Arial", color=NAVY))
    p = out_base.with_suffix(".html")
    fig.write_html(p, include_plotlyjs=True, full_html=True)
    return p
