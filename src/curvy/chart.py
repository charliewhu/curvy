"""Pure Plotly figure builders for the forward curve heatmap."""

from __future__ import annotations

import datetime as dt
import math

import plotly.colors as pc
import plotly.graph_objects as go

from curvy.curve import format_signed, format_value
from curvy.service import HeatmapView

COLORSCALE = "Greys"
LUMINANCE_THRESHOLD = 0.55
WHITE_TEXT = "white"
DARK_TEXT = "#111111"
REFERENCE_FILL = "#d9d9d9"
SELECTED_LINE = "#ff7f0e"
DELTA_HEADER = "Δ 1d"
MAIN_X_END = 0.86
DELTA_X = 0.95
MAIN_Y_START = 0.16
LEGEND_Y = 0.035
CHART_WIDTH = 1100
MARGIN_LEFT = 60
MARGIN_RIGHT = 40
MARGIN_TOP = 30
MARGIN_BOTTOM = 80
PLOT_WIDTH = CHART_WIDTH - MARGIN_LEFT - MARGIN_RIGHT
MIN_CELL_WIDTH = 26
MIN_DATE_LABEL_WIDTH = 56


def date_label(date: dt.date) -> str:
    """Day of month plus short month, e.g. ``10 Dec``."""
    return f"{date.day} {date:%b}"


def _date_ids(view: HeatmapView) -> list[str]:
    """Stable category identities: ISO dates never collide across a long window."""
    return [date.isoformat() for date in view.dates]


def _date_labels(view: HeatmapView) -> list[str]:
    """Short display labels for the date headers."""
    return [date_label(date) for date in view.dates]


def cell_width(columns: int) -> float:
    """Server-side estimate of one cell's width at the fixed chart width."""
    return PLOT_WIDTH / columns if columns else PLOT_WIDTH


def numbers_visible(columns: int) -> bool:
    """Numbers are shown only while cells stay wide enough to hold them."""
    return cell_width(columns) >= MIN_CELL_WIDTH


def visible_tick_labels(
    labels: list[str], must_include: str | None = None
) -> list[str]:
    """Thin date headers so neighbouring labels never collide."""
    step = max(1, math.ceil(MIN_DATE_LABEL_WIDTH / cell_width(len(labels))))
    ticks = labels[::step]
    if must_include is not None and must_include in labels and must_include not in ticks:
        forced = labels.index(must_include)
        ticks = [
            tick for tick in ticks if abs(labels.index(tick) - forced) >= step
        ]
        ticks.append(must_include)
        ticks.sort(key=labels.index)
    return ticks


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
    rgb = pc.sample_colorscale(COLORSCALE, fraction)[0]
    return WHITE_TEXT if _relative_luminance(rgb) < LUMINANCE_THRESHOLD else DARK_TEXT


def _text_overlay(view: HeatmapView) -> go.Scatter:
    dates = _date_ids(view)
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


def _selection_grid(view: HeatmapView) -> go.Scatter:
    """Invisible cell-centre markers; heatmap cells themselves are not selectable."""
    dates = _date_ids(view)
    xs: list[str] = []
    ys: list[str] = []
    for index, (row_label, values) in enumerate(
        zip(view.row_labels, view.values, strict=True)
    ):
        if view.reference_row is not None and index == view.reference_row:
            continue
        for date, value in zip(dates, values, strict=True):
            if value is None:
                continue
            xs.append(date)
            ys.append(row_label)

    return go.Scatter(
        x=xs,
        y=ys,
        mode="markers",
        marker={"size": 12, "color": "rgba(0,0,0,0)"},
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
        colorscale=COLORSCALE,
        zmin=view.zmin,
        zmax=view.zmax,
        showscale=False,
        hoverinfo="skip",
        xaxis="x2",
        yaxis="y2",
    )


def build_heatmap(
    view: HeatmapView,
    selected: frozenset[tuple[str, str]] = frozenset(),
) -> go.Figure:
    """Build the default vs-reference heatmap for a visible window."""
    ids = _date_ids(view)
    labels = _date_labels(view)
    display = dict(zip(ids, labels, strict=True))
    heatmap = go.Heatmap(
        z=[list(row) for row in view.values],
        x=ids,
        y=list(view.row_labels),
        colorscale=COLORSCALE,
        zmin=view.zmin,
        zmax=view.zmax,
        showscale=False,
        hoverongaps=False,
        xgap=1,
        ygap=1,
    )

    today_id = ids[view.today_index] if view.today_index is not None else None

    shapes: list[dict[str, object]] = []
    if view.reference_row is not None:
        reference_label = view.row_labels[view.reference_row]
        shapes.append(
            {
                "type": "rect",
                "xref": "paper",
                "yref": "y",
                "x0": 0,
                "x1": MAIN_X_END,
                "y0": reference_label,
                "y1": reference_label,
                "y0shift": -0.5,
                "y1shift": 0.5,
                "fillcolor": REFERENCE_FILL,
                "line": {"width": 0},
                "layer": "below",
            }
        )
    if today_id is not None:
        shapes.append(
            {
                "type": "rect",
                "xref": "x",
                "yref": "paper",
                "x0": today_id,
                "x1": today_id,
                "x0shift": -0.5,
                "x1shift": 0.5,
                "y0": MAIN_Y_START,
                "y1": 1.0,
                "line": {"color": DARK_TEXT, "width": 2},
                "fillcolor": "rgba(0,0,0,0)",
                "layer": "above",
            }
        )

    reference_label = (
        view.row_labels[view.reference_row] if view.reference_row is not None else None
    )
    for date_name, row_name in sorted(selected):
        if date_name not in ids or row_name not in view.row_labels:
            continue
        if row_name == reference_label:
            continue
        shapes.append(
            {
                "type": "rect",
                "xref": "x",
                "yref": "y",
                "x0": date_name,
                "x1": date_name,
                "x0shift": -0.5,
                "x1shift": 0.5,
                "y0": row_name,
                "y1": row_name,
                "y0shift": -0.5,
                "y1shift": 0.5,
                "line": {"color": SELECTED_LINE, "width": 2},
                "fillcolor": "rgba(0,0,0,0)",
                "layer": "above",
            }
        )

    traces: list[go.Heatmap | go.Scatter] = [heatmap, _selection_grid(view)]
    if numbers_visible(len(ids)):
        traces.append(_text_overlay(view))
    traces.append(_legend_strip(view))

    figure = go.Figure(data=traces)
    tick_ids = visible_tick_labels(ids, must_include=today_id)
    tick_text = [
        f"<b>{display[tick_id]}</b>" if tick_id == today_id else display[tick_id]
        for tick_id in tick_ids
    ]
    annotations: list[dict[str, object]] = [
        {
            "x": 0.0,
            "y": LEGEND_Y,
            "xref": "paper",
            "yref": "paper",
            "text": format_value(view.zmin),
            "showarrow": False,
            "xanchor": "left",
            "yanchor": "bottom",
            "font": {"size": 10},
        },
        {
            "x": MAIN_X_END,
            "y": LEGEND_Y,
            "xref": "paper",
            "yref": "paper",
            "text": format_value(view.zmax),
            "showarrow": False,
            "xanchor": "right",
            "yanchor": "bottom",
            "font": {"size": 10},
        },
        {
            "x": DELTA_X,
            "y": 1.02,
            "xref": "paper",
            "yref": "paper",
            "text": f"<b>{DELTA_HEADER}</b>",
            "showarrow": False,
            "xanchor": "center",
            "yanchor": "bottom",
            "font": {"size": 11, "color": DARK_TEXT},
        },
    ]
    changes = view.day_change or tuple(None for _ in view.row_labels)
    for label, change in zip(view.row_labels, changes, strict=True):
        annotations.append(
            {
                "x": DELTA_X,
                "y": label,
                "xref": "paper",
                "yref": "y",
                "text": format_signed(change),
                "showarrow": False,
                "xanchor": "center",
                "yanchor": "middle",
                "font": {"size": 10, "color": DARK_TEXT},
            }
        )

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
            "categoryarray": ids,
            "domain": [0.0, MAIN_X_END],
            "tickmode": "array",
            "tickvals": tick_ids,
            "ticktext": tick_text,
            "showgrid": False,
        },
        yaxis={
            "type": "category",
            "autorange": "reversed",
            "domain": [MAIN_Y_START, 1.0],
            "showgrid": False,
        },
        xaxis2={
            "domain": [0.0, MAIN_X_END],
            "anchor": "y2",
            "visible": False,
            "fixedrange": True,
        },
        yaxis2={
            "domain": [0.0, 0.02],
            "anchor": "x2",
            "visible": False,
            "fixedrange": True,
        },
        annotations=annotations,
        shapes=shapes,
    )
    return figure
