"""Pure Plotly figure builders for the forward curve heatmap."""

from __future__ import annotations

import datetime as dt
import math

import plotly.colors as pc
import plotly.graph_objects as go

from curvy.curve import format_value
from curvy.service import HeatmapView

VIRIDIS = "Viridis"
LUMINANCE_THRESHOLD = 0.55
WHITE_TEXT = "white"
DARK_TEXT = "#111111"
REFERENCE_FILL = "#d9d9d9"
CHART_WIDTH = 1100
MARGIN_LEFT = 60
MARGIN_RIGHT = 40
MARGIN_TOP = 30
MARGIN_BOTTOM = 50
PLOT_WIDTH = CHART_WIDTH - MARGIN_LEFT - MARGIN_RIGHT
MIN_CELL_WIDTH = 26
MIN_DATE_LABEL_WIDTH = 56


def date_label(date: dt.date) -> str:
    """Short weekday plus day of month, e.g. ``Wed 9``."""
    return f"{date:%a} {date.day}"


def cell_width(columns: int) -> float:
    """Server-side estimate of one cell's width at the fixed chart width."""
    return PLOT_WIDTH / columns if columns else PLOT_WIDTH


def numbers_visible(columns: int) -> bool:
    """Numbers are shown only while cells stay wide enough to hold them."""
    return cell_width(columns) >= MIN_CELL_WIDTH


def visible_tick_labels(labels: list[str]) -> list[str]:
    """Thin date headers so neighbouring labels never collide."""
    step = max(1, math.ceil(MIN_DATE_LABEL_WIDTH / cell_width(len(labels))))
    return labels[::step]


def _relative_luminance(rgb: str) -> float:
    inner = rgb[rgb.index("(") + 1 : rgb.index(")")]
    channels = [int(part) / 255 for part in inner.split(",")]
    linear = [
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def text_colour(value: float, zmin: float, zmax: float) -> str:
    """White on dark cells, near-black on bright cells, switching at mid luminance."""
    fraction = 0.0 if zmax == zmin else (value - zmin) / (zmax - zmin)
    fraction = min(max(fraction, 0.0), 1.0)
    rgb = pc.sample_colorscale(VIRIDIS, fraction)[0]
    return WHITE_TEXT if _relative_luminance(rgb) < LUMINANCE_THRESHOLD else DARK_TEXT


def _text_overlay(view: HeatmapView) -> go.Scatter:
    dates = [date_label(date) for date in view.dates]
    xs: list[str] = []
    ys: list[str] = []
    texts: list[str] = []
    colours: list[str] = []
    for row_label, values in zip(view.row_labels, view.values, strict=True):
        for date, value in zip(dates, values, strict=True):
            if value is None:
                continue
            xs.append(date)
            ys.append(row_label)
            texts.append(format_value(value))
            colours.append(text_colour(value, view.zmin, view.zmax))

    return go.Scatter(
        x=xs,
        y=ys,
        mode="text",
        text=texts,
        textposition="middle center",
        textfont={"color": colours, "size": 10},
        hoverinfo="skip",
        showlegend=False,
    )


def _legend_strip(view: HeatmapView) -> go.Heatmap:
    span = view.zmax - view.zmin
    gradient = [view.zmin + span * index / 255 for index in range(256)]
    return go.Heatmap(
        z=[gradient],
        x=list(range(256)),
        y=[0],
        colorscale=VIRIDIS,
        zmin=view.zmin,
        zmax=view.zmax,
        showscale=False,
        hoverinfo="skip",
        xaxis="x2",
        yaxis="y2",
    )


def build_heatmap(view: HeatmapView) -> go.Figure:
    """Build the default vs-reference heatmap for a visible window."""
    labels = [date_label(date) for date in view.dates]
    heatmap = go.Heatmap(
        z=[list(row) for row in view.values],
        x=labels,
        y=list(view.row_labels),
        colorscale=VIRIDIS,
        zmin=view.zmin,
        zmax=view.zmax,
        showscale=False,
        hoverongaps=False,
        xgap=1,
        ygap=1,
    )

    shapes: list[dict[str, object]] = []
    if view.reference_row is not None:
        reference_label = view.row_labels[view.reference_row]
        shapes.append(
            {
                "type": "rect",
                "xref": "paper",
                "yref": "y",
                "x0": 0,
                "x1": 1,
                "y0": reference_label,
                "y1": reference_label,
                "y0shift": -0.5,
                "y1shift": 0.5,
                "fillcolor": REFERENCE_FILL,
                "line": {"width": 0},
                "layer": "below",
            }
        )

    traces: list[go.Heatmap | go.Scatter] = [heatmap]
    if numbers_visible(len(labels)):
        traces.append(_text_overlay(view))
    traces.append(_legend_strip(view))

    figure = go.Figure(data=traces)
    tick_labels = visible_tick_labels(labels)
    figure.update_layout(
        width=CHART_WIDTH,
        margin={
            "l": MARGIN_LEFT,
            "r": MARGIN_RIGHT,
            "t": MARGIN_TOP,
            "b": MARGIN_BOTTOM,
        },
        xaxis={
            "type": "category",
            "categoryorder": "array",
            "categoryarray": labels,
            "tickmode": "array",
            "tickvals": tick_labels,
            "ticktext": tick_labels,
            "showgrid": False,
        },
        yaxis={
            "type": "category",
            "autorange": "reversed",
            "domain": [0.08, 1.0],
            "showgrid": False,
        },
        xaxis2={
            "domain": [0.0, 1.0],
            "anchor": "y2",
            "visible": False,
            "fixedrange": True,
        },
        yaxis2={
            "domain": [0.0, 0.025],
            "anchor": "x2",
            "visible": False,
            "fixedrange": True,
        },
        annotations=[
            {
                "x": 0.0,
                "y": 0.04,
                "xref": "paper",
                "yref": "paper",
                "text": format_value(view.zmin),
                "showarrow": False,
                "xanchor": "left",
                "yanchor": "bottom",
                "font": {"size": 10},
            },
            {
                "x": 1.0,
                "y": 0.04,
                "xref": "paper",
                "yref": "paper",
                "text": format_value(view.zmax),
                "showarrow": False,
                "xanchor": "right",
                "yanchor": "bottom",
                "font": {"size": 10},
            },
        ],
        shapes=shapes,
    )
    return figure
