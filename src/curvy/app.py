"""Thin Streamlit layout; all domain work happens behind the injected service."""

from __future__ import annotations

import datetime as dt
from typing import Protocol

import polars as pl
import streamlit as st

from curvy.chart import CHART_WIDTH, build_heatmap, date_label
from curvy.curve import format_tenor, format_value
from curvy.service import (
    ADJACENT_STEPS,
    MIN_WINDOW_BUSINESS_DAYS,
    VIEW_MODES,
    HeatmapView,
    SelectionSummary,
)

SELECTION_KEY = "selection"
WINDOW_KEY = "window"
WINDOW_LAST_KEY = "window_last"
CHART_KEY = "heatmap"
PLACEHOLDER = "Select cells to see a total, mean, and net span."


class HeatmapService(Protocol):
    """The app's view of the service, defined next to its only consumer."""

    def available_tenors(self) -> tuple[float, ...]: ...

    def available_dates(self) -> tuple[dt.date, ...]: ...

    def resolve_window(self, start: int, end: int) -> tuple[dt.date, ...]: ...

    def vs_reference_view(
        self,
        dates: tuple[dt.date, ...],
        reference_tenor: float = 0.0,
    ) -> HeatmapView: ...

    def adjacent_steps_view(self, dates: tuple[dt.date, ...]) -> HeatmapView: ...

    def raw_window(self, dates: tuple[dt.date, ...]) -> pl.DataFrame: ...

    def summarise_selection(
        self,
        view: HeatmapView,
        selected: list[tuple[dt.date, str]],
    ) -> SelectionSummary: ...


def _clear_selection() -> None:
    """Drop any selection when the view mode or reference changes."""
    st.session_state[SELECTION_KEY] = []
    st.session_state.pop(CHART_KEY, None)


def _clamp_window() -> None:
    """Keep the two slider handles at least the minimum window apart."""
    start, end = st.session_state[WINDOW_KEY]
    if end - start + 1 >= MIN_WINDOW_BUSINESS_DAYS:
        return
    last = st.session_state.get(WINDOW_LAST_KEY, end)
    start = max(0, end - MIN_WINDOW_BUSINESS_DAYS + 1)
    if end - start + 1 < MIN_WINDOW_BUSINESS_DAYS:
        end = min(last, start + MIN_WINDOW_BUSINESS_DAYS - 1)
    st.session_state[WINDOW_KEY] = (start, end)


def _event_points(event: object) -> list[object]:
    selection = (
        event.get("selection")
        if isinstance(event, dict)
        else getattr(event, "selection", None)
    )
    points = (
        selection.get("points")
        if isinstance(selection, dict)
        else getattr(selection, "points", None)
    )
    return list(points or [])


def _point_xy(point: object) -> tuple[str | None, str | None]:
    if isinstance(point, dict):
        return point.get("x"), point.get("y")
    return getattr(point, "x", None), getattr(point, "y", None)


def _label_to_date(view: HeatmapView) -> dict[str, dt.date]:
    return {date.isoformat(): date for date in view.dates}


def _render_readout(summary: SelectionSummary) -> None:
    if summary.is_empty:
        st.caption(PLACEHOLDER)
        return
    st.metric("Selected total", format_value(summary.grand_total))
    st.dataframe(
        [
            {
                "Date": date_label(column.date),
                "Sum": format_value(column.total),
                "Mean": format_value(column.mean),
                "Net span": format_value(column.net_span),
            }
            for column in summary.columns
        ],
        hide_index=True,
    )


def render(service: HeatmapService) -> None:
    """Render the forward curve heatmap using the injected service."""
    st.title("Forward curve")
    mode = st.radio(
        "View mode",
        options=VIEW_MODES,
        key="mode",
        on_change=_clear_selection,
    )

    dates = service.available_dates()
    last = len(dates) - 1
    st.session_state[WINDOW_LAST_KEY] = last
    start, end = st.slider(
        "Window (business days)",
        min_value=0,
        max_value=last,
        value=(max(0, last - (MIN_WINDOW_BUSINESS_DAYS - 1)), last),
        key=WINDOW_KEY,
        on_change=_clamp_window,
        help=f"At least {MIN_WINDOW_BUSINESS_DAYS} business days.",
    )
    window = service.resolve_window(start, end)
    if len(window) != end - start + 1:
        st.caption(
            f"Showing the minimum window of {MIN_WINDOW_BUSINESS_DAYS} business days."
        )

    if mode == ADJACENT_STEPS:
        view = service.adjacent_steps_view(window)
    else:
        reference_tenor = st.selectbox(
            "Reference tenor",
            options=service.available_tenors(),
            index=0,
            format_func=format_tenor,
            key="reference_tenor",
            on_change=_clear_selection,
        )
        view = service.vs_reference_view(window, reference_tenor=reference_tenor)

    labels = _label_to_date(view)
    points = [
        (x, y)
        for point in _event_points(st.session_state.get(CHART_KEY))
        for x, y in [_point_xy(point)]
        if x in labels and y in view.row_labels
    ]
    st.session_state[SELECTION_KEY] = points
    st.plotly_chart(
        build_heatmap(view, selected=frozenset(points)),
        width=CHART_WIDTH,
        on_select="rerun",
        selection_mode=("points", "box", "lasso"),
        key=CHART_KEY,
    )
    _render_readout(
        service.summarise_selection(
            view, [(labels[x], y) for x, y in points]
        )
    )

    st.subheader("Raw data")
    st.dataframe(service.raw_window(view.dates), hide_index=True)
