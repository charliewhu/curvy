"""Thin Streamlit layout; all domain work happens behind the injected service."""

from __future__ import annotations

import datetime as dt
from typing import Protocol

import streamlit as st

from curvy.chart import CHART_WIDTH, build_heatmap
from curvy.curve import format_tenor
from curvy.service import (
    ADJACENT_STEPS,
    MIN_WINDOW_BUSINESS_DAYS,
    VIEW_MODES,
    HeatmapView,
)

SELECTION_KEY = "selection"
WINDOW_KEY = "window"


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


def _clear_selection() -> None:
    """Drop any selection when the view mode or reference changes."""
    st.session_state[SELECTION_KEY] = []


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
    start, end = st.slider(
        "Window (business days)",
        min_value=0,
        max_value=last,
        value=(max(0, last - (MIN_WINDOW_BUSINESS_DAYS - 1)), last),
        key=WINDOW_KEY,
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

    st.plotly_chart(build_heatmap(view), width=CHART_WIDTH)
