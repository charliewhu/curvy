"""The injected service that turns a repository curve into display views."""

from __future__ import annotations

import datetime as dt
import itertools
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Protocol

import polars as pl

from curvy.curve import TENORS, CurveSchema, format_tenor

VS_REFERENCE = "vs reference"
ADJACENT_STEPS = "adjacent steps"
VIEW_MODES = (VS_REFERENCE, ADJACENT_STEPS)

MIN_WINDOW_BUSINESS_DAYS = 10


class CurveRepository(Protocol):
    """Loads the long-format curve that the service validates and transforms."""

    def load_curve(self) -> pl.DataFrame: ...


@dataclass(frozen=True)
class HeatmapView:
    """A date × tenor view ready for the chart builder."""

    dates: tuple[dt.date, ...]
    row_labels: tuple[str, ...]
    values: tuple[tuple[float | None, ...], ...]
    reference_row: int | None
    zmin: float
    zmax: float
    today_index: int | None = None
    day_change: tuple[float | None, ...] = ()


@dataclass(frozen=True)
class ColumnSummary:
    """Selected values for one date."""

    date: dt.date
    total: float
    mean: float
    net_span: float
    count: int


@dataclass(frozen=True)
class SelectionSummary:
    """Aggregated readout for the currently selected cells."""

    grand_total: float
    columns: tuple[ColumnSummary, ...]
    count: int

    @property
    def is_empty(self) -> bool:
        return self.count == 0


class CurveService:
    """Owns windowing, reference logic, and colour bounds."""

    def __init__(self, repository: CurveRepository) -> None:
        self._repository = repository
        self._curve: pl.DataFrame | None = None

    def _validated_curve(self) -> pl.DataFrame:
        if self._curve is None:
            self._curve = CurveSchema.validate(self._repository.load_curve())
        return self._curve

    def available_tenors(self) -> tuple[float, ...]:
        return TENORS

    def available_dates(self) -> tuple[dt.date, ...]:
        return tuple(
            self._validated_curve().get_column("date").unique().sort().to_list()
        )

    def today(self) -> dt.date | None:
        """The latest date in the loaded curve, not wall-clock today."""
        dates = self.available_dates()
        return dates[-1] if dates else None

    def day_over_day(
        self,
        view: HeatmapView,
    ) -> tuple[float | None, ...]:
        """Today minus yesterday per displayed row, using the view's own values."""
        today = self.today()
        if today is None or today not in view.dates:
            return tuple(None for _ in view.values)
        today_index = view.dates.index(today)
        if today_index == 0:
            return tuple(None for _ in view.values)

        changes: list[float | None] = []
        for row_index, row in enumerate(view.values):
            if row_index == view.reference_row:
                changes.append(None)
                continue
            current = row[today_index]
            previous = row[today_index - 1]
            if current is None or previous is None:
                changes.append(None)
            else:
                changes.append(current - previous)
        return tuple(changes)

    def today_index(self, dates: tuple[dt.date, ...]) -> int | None:
        today = self.today()
        if today is None or today not in dates:
            return None
        return dates.index(today)

    def default_window(
        self, business_days: int = MIN_WINDOW_BUSINESS_DAYS
    ) -> tuple[dt.date, ...]:
        dates = self.available_dates()
        return self.resolve_window(len(dates) - business_days, len(dates) - 1)

    def resolve_window(self, start: int, end: int) -> tuple[dt.date, ...]:
        """Slice the history by inclusive index bounds, enforcing the minimum window."""
        dates = self.available_dates()
        if not dates:
            return ()
        last = len(dates) - 1
        start = min(max(start, 0), last)
        end = min(max(end, 0), last)
        if start > end:
            start, end = end, start
        if end - start + 1 < MIN_WINDOW_BUSINESS_DAYS:
            start = max(0, end - MIN_WINDOW_BUSINESS_DAYS + 1)
            if end - start + 1 < MIN_WINDOW_BUSINESS_DAYS:
                end = min(last, start + MIN_WINDOW_BUSINESS_DAYS - 1)
        return tuple(dates[start : end + 1])

    def _spreads_by_date(
        self, dates: tuple[dt.date, ...]
    ) -> dict[dt.date, dict[float, float]]:
        frame = self._validated_curve().filter(pl.col("date").is_in(dates))
        spreads: dict[dt.date, dict[float, float]] = {}
        for date, tenor, spread in frame.select(["date", "tenor", "spread"]).iter_rows():
            spreads.setdefault(date, {})[tenor] = spread
        return spreads

    @staticmethod
    def _bounds(
        rows: Iterable[tuple[str, tuple[float | None, ...]]],
    ) -> tuple[float, float]:
        values = [value for _, row in rows for value in row if value is not None]
        return (min(values), max(values)) if values else (0.0, 1.0)

    def vs_reference_view(
        self,
        dates: tuple[dt.date, ...],
        reference_tenor: float = 0.0,
    ) -> HeatmapView:
        if reference_tenor not in TENORS:
            raise ValueError(f"Unknown reference tenor: {reference_tenor}")

        spreads = self._spreads_by_date(dates)

        visible_dates = tuple(dates)
        rows: list[tuple[str, tuple[float | None, ...], bool]] = []
        for tenor in TENORS:
            is_reference = tenor == reference_tenor
            if is_reference:
                values: tuple[float | None, ...] = (None,) * len(visible_dates)
                label = "ref"
            else:
                values = tuple(
                    spreads[date][tenor] - spreads[date][reference_tenor]
                    for date in visible_dates
                )
                label = format_tenor(tenor)
            rows.append((label, values, is_reference))

        reference_row = next(
            (index for index, (_, _, is_ref) in enumerate(rows) if is_ref), None
        )
        zmin, zmax = self._bounds(
            (label, values) for label, values, _ in rows
        )

        view = HeatmapView(
            dates=visible_dates,
            row_labels=tuple(label for label, _, _ in rows),
            values=tuple(values for _, values, _ in rows),
            reference_row=reference_row,
            zmin=zmin,
            zmax=zmax,
            today_index=self.today_index(visible_dates),
        )
        return replace(view, day_change=self.day_over_day(view))

    def adjacent_steps_view(self, dates: tuple[dt.date, ...]) -> HeatmapView:
        """View each cell as the difference from the preceding tenor."""
        spreads = self._spreads_by_date(dates)

        visible_dates = tuple(dates)
        pairs = tuple(itertools.pairwise(TENORS))
        rows = [
            (
                f"{format_tenor(previous)}-{format_tenor(current)}",
                tuple(
                    spreads[date][current] - spreads[date][previous]
                    for date in visible_dates
                ),
            )
            for previous, current in pairs
        ]
        zmin, zmax = self._bounds(rows)

        view = HeatmapView(
            dates=visible_dates,
            row_labels=tuple(label for label, _ in rows),
            values=tuple(values for _, values in rows),
            reference_row=None,
            zmin=zmin,
            zmax=zmax,
            today_index=self.today_index(visible_dates),
        )
        return replace(view, day_change=self.day_over_day(view))

    def raw_window(self, dates: tuple[dt.date, ...]) -> pl.DataFrame:
        """The unformatted long-format curve for the visible window."""
        return (
            self._validated_curve()
            .filter(pl.col("date").is_in(dates))
            .sort(["date", "tenor"])
            .select(["date", "tenor", "spread"])
        )

    def summarise_selection(
        self,
        view: HeatmapView,
        selected: Iterable[tuple[dt.date, str]],
    ) -> SelectionSummary:
        """Total, per-column sum/mean, and net span of the selected cells."""
        row_index = {label: index for index, label in enumerate(view.row_labels)}
        date_index = {date: index for index, date in enumerate(view.dates)}
        cells: dict[dt.date, list[tuple[int, float]]] = {}
        for date, label in selected:
            index = row_index.get(label)
            if index is None or date not in date_index:
                continue
            if view.reference_row is not None and index == view.reference_row:
                continue
            value = view.values[index][date_index[date]]
            if value is None:
                continue
            cells.setdefault(date, []).append((index, value))

        columns: list[ColumnSummary] = []
        count = 0
        grand_total = 0.0
        for date in view.dates:
            if date not in cells:
                continue
            values = [value for _, value in sorted(cells[date])]
            total = sum(values)
            count += len(values)
            grand_total += total
            columns.append(
                ColumnSummary(
                    date=date,
                    total=total,
                    mean=total / len(values),
                    net_span=values[-1] - values[0],
                    count=len(values),
                )
            )
        return SelectionSummary(
            grand_total=grand_total,
            columns=tuple(columns),
            count=count,
        )
