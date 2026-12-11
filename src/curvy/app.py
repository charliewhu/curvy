"""Thin Streamlit layout; all domain work happens behind the injected service."""

from __future__ import annotations

import datetime as dt
from typing import Protocol

import streamlit as st

from curvy.chart import CHART_WIDTH, build_heatmap
from curvy.curve import format_tenor
from curvy.service import ADJACENT_STEPS, VIEW_MODES, HeatmapView

SELECTION_KEY = "selection"


class HeatmapService(Protocol):
    """The app's view of the service, defined next to its only consumer."""

    def available_tenors(self) -> tuple[float, ...]: ...

    def default_window(self, business_days: int = 10) -> tuple[dt.date, ...]: ...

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

    dates = service.default_window()
    if mode == ADJACENT_STEPS:
        view = service.adjacent_steps_view(dates)
    else:
        reference_tenor = st.selectbox(
            "Reference tenor",
            options=service.available_tenors(),
            index=0,
            format_func=format_tenor,
            key="reference_tenor",
            on_change=_clear_selection,
        )
        view = service.vs_reference_view(dates, reference_tenor=reference_tenor)

    st.plotly_chart(build_heatmap(view), width=CHART_WIDTH)
