import datetime as dt
import itertools
import math

import pytest

from curvy.chart import (
    MIN_DATE_LABEL_WIDTH,
    SELECTED_LINE,
    build_heatmap,
    cell_width,
    date_label,
    visible_tick_labels,
)
from curvy.service import HeatmapView


def _view() -> HeatmapView:
    return HeatmapView(
        dates=(dt.date(2026, 12, 9), dt.date(2026, 12, 10)),
        row_labels=("ref", "0.5", "1", "1.5", "2", "2.5", "3"),
        values=(
            (None, None),
            (0.5, 0.75),
            (1.0, 1.25),
            (1.5, 1.75),
            (2.0, 2.25),
            (2.5, 2.75),
            (3.0, 3.25),
        ),
        reference_row=0,
        zmin=0.5,
        zmax=3.25,
    )


def test_heatmap_trace_structure() -> None:
    figure = build_heatmap(_view())
    heatmap = figure.data[0]

    assert heatmap.type == "heatmap"
    assert heatmap.showscale is False
    assert heatmap.zmin == pytest.approx(0.5)
    assert heatmap.zmax == pytest.approx(3.25)
    assert list(heatmap.x) == ["2026-12-09", "2026-12-10"]
    assert list(heatmap.y) == ["ref", "0.5", "1", "1.5", "2", "2.5", "3"]
    assert list(heatmap.z[0]) == [None, None]
    assert list(heatmap.z[1]) == [0.5, 0.75]
    stops = [stop[1] for stop in heatmap.colorscale]
    assert stops[0] == "#440154"
    assert stops[-1] == "#fde725"


def test_axes_are_categorical_with_spot_at_the_top() -> None:
    figure = build_heatmap(_view())

    assert figure.layout.xaxis.type == "category"
    assert figure.layout.xaxis.categoryarray == ("2026-12-09", "2026-12-10")
    assert figure.layout.yaxis.type == "category"
    assert figure.layout.yaxis.autorange == "reversed"


def test_reference_row_is_grey_and_excluded_from_the_scale() -> None:
    figure = build_heatmap(_view())

    reference_shapes = [
        shape
        for shape in figure.layout.shapes
        if shape.type == "rect" and shape.fillcolor == "#d9d9d9"
    ]

    assert len(reference_shapes) == 1
    assert reference_shapes[0].y0 == "ref"
    assert reference_shapes[0].y1 == "ref"
    assert figure.data[0].zmin == pytest.approx(0.5)


def test_text_overlay_prints_formatted_values_with_readable_colours() -> None:
    figure = build_heatmap(_view())
    overlay = next(trace for trace in figure.data if trace.type == "scatter" and trace.mode == "text")

    assert len(overlay.text) == 12
    assert ".50" in overlay.text
    assert "3.00" in overlay.text
    assert "ref" not in list(overlay.y)
    assert set(overlay.textfont.color) <= {"white", "#111111"}
    assert len(set(overlay.textfont.color)) == 2


def test_legend_strip_shows_window_minimum_and_maximum() -> None:
    figure = build_heatmap(_view())
    strips = [
        trace
        for trace in figure.data
        if trace.type == "heatmap" and len(trace.x) == 256
    ]

    assert len(strips) == 1
    assert strips[0].z[0][0] == pytest.approx(0.5)
    assert strips[0].z[0][-1] == pytest.approx(3.25)
    annotation_text = [annotation.text for annotation in figure.layout.annotations]
    assert ".50" in annotation_text
    assert "3.25" in annotation_text


def _adjacent_view() -> HeatmapView:
    return HeatmapView(
        dates=(dt.date(2026, 12, 9), dt.date(2026, 12, 10)),
        row_labels=("0-0.5", "0.5-1", "1-1.5", "1.5-2", "2-2.5", "2.5-3"),
        values=(
            (-0.9, -0.8),
            (-0.4, -0.3),
            (0.1, 0.2),
            (0.6, 0.7),
            (1.1, 1.2),
            (1.6, 1.7),
        ),
        reference_row=None,
        zmin=-0.9,
        zmax=1.7,
    )


def test_adjacent_view_has_six_rows_and_no_reference_shape() -> None:
    figure = build_heatmap(_adjacent_view())
    heatmap = figure.data[0]

    assert list(heatmap.y) == ["0-0.5", "0.5-1", "1-1.5", "1.5-2", "2-2.5", "2.5-3"]
    assert len(heatmap.z) == 6
    assert [shape for shape in figure.layout.shapes if shape.fillcolor == "#d9d9d9"] == []


def test_adjacent_view_scale_and_legend_use_its_own_bounds() -> None:
    figure = build_heatmap(_adjacent_view())
    heatmap = figure.data[0]
    strip = next(
        trace for trace in figure.data if trace.type == "heatmap" and len(trace.x) == 256
    )

    assert heatmap.zmin == pytest.approx(-0.9)
    assert heatmap.zmax == pytest.approx(1.7)
    assert strip.z[0][0] == pytest.approx(-0.9)
    assert strip.z[0][-1] == pytest.approx(1.7)
    annotation_text = [annotation.text for annotation in figure.layout.annotations]
    assert "-.90" in annotation_text
    assert "1.70" in annotation_text


def _view_with_dates(count: int) -> HeatmapView:
    start = dt.date(2026, 12, 10).toordinal() - count - 3
    dates = tuple(
        dt.date.fromordinal(start + offset) for offset in range(count)
    )
    return HeatmapView(
        dates=dates,
        row_labels=("ref", "0.5", "1"),
        values=(
            (None,) * count,
            tuple(0.1 * (index + 1) for index in range(count)),
            tuple(0.2 * (index + 1) for index in range(count)),
        ),
        reference_row=0,
        zmin=0.1,
        zmax=0.2 * count,
    )


def _weekday_view(count: int) -> HeatmapView:
    day = dt.date(2026, 12, 10)
    dates: list[dt.date] = []
    while len(dates) < count:
        if day.weekday() < 5:
            dates.append(day)
        day -= dt.timedelta(days=1)
    dates.reverse()
    return HeatmapView(
        dates=tuple(dates),
        row_labels=("0.5",),
        values=(tuple(0.1 * (index + 1) for index in range(count)),),
        reference_row=None,
        zmin=0.1,
        zmax=0.1 * count,
    )


def test_long_window_keeps_every_date_category_distinct() -> None:
    view = _weekday_view(260)

    figure = build_heatmap(view)
    categories = list(figure.data[0].x)

    assert len({date_label(date) for date in view.dates}) < len(view.dates)
    assert len(categories) == 260
    assert len(set(categories)) == 260
    assert categories == [date.isoformat() for date in view.dates]


def test_numbers_are_shown_when_cells_are_wide_enough() -> None:
    figure = build_heatmap(_view_with_dates(10))
    overlay = next(
        (trace for trace in figure.data if trace.type == "scatter" and trace.mode == "text"),
        None,
    )

    assert overlay is not None
    assert len(overlay.text) == 20


def test_numbers_hide_when_cells_become_too_narrow() -> None:
    figure = build_heatmap(_view_with_dates(50))

    overlay = [
        trace for trace in figure.data if trace.type == "scatter" and trace.mode == "text"
    ]
    assert overlay == []


def test_headers_thin_out_as_the_window_grows() -> None:
    narrow = build_heatmap(_view_with_dates(10))
    wide = build_heatmap(_view_with_dates(50))

    assert len(narrow.layout.xaxis.tickvals) == 10
    assert len(wide.layout.xaxis.tickvals) < 50
    assert len(wide.layout.xaxis.tickvals) >= 2


def test_forced_today_header_never_collides_with_its_neighbours() -> None:
    labels = [f"2026-12-{day:02d}" for day in range(1, 41)]
    must_include = labels[7]

    ticks = visible_tick_labels(labels, must_include=must_include)

    step = math.ceil(MIN_DATE_LABEL_WIDTH / cell_width(len(labels)))
    positions = [labels.index(tick) for tick in ticks]
    assert must_include in ticks
    assert all(
        later - earlier >= step
        for earlier, later in itertools.pairwise(positions)
    )


def test_legend_bounds_track_the_visible_window() -> None:
    narrow = build_heatmap(_view_with_dates(10))
    wide = build_heatmap(_view_with_dates(50))

    narrow_strip = next(
        trace for trace in narrow.data if trace.type == "heatmap" and len(trace.x) == 256
    )
    wide_strip = next(
        trace for trace in wide.data if trace.type == "heatmap" and len(trace.x) == 256
    )

    assert narrow_strip.z[0][-1] == pytest.approx(2.0)
    assert wide_strip.z[0][-1] == pytest.approx(10.0)
    narrow_text = [annotation.text for annotation in narrow.layout.annotations]
    wide_text = [annotation.text for annotation in wide.layout.annotations]
    assert "2.00" in narrow_text
    assert "10.00" in wide_text


def _view_with_today() -> HeatmapView:
    return HeatmapView(
        dates=(dt.date(2026, 12, 9), dt.date(2026, 12, 10)),
        row_labels=("ref", "0.5", "1"),
        values=(
            (None, None),
            (0.5, 0.75),
            (1.0, 1.4),
        ),
        reference_row=0,
        zmin=0.5,
        zmax=1.4,
        today_index=1,
        day_change=(None, 0.25, 0.4),
    )


def _delta_texts(figure) -> dict[str, str]:
    return {
        annotation.y: annotation.text
        for annotation in figure.layout.annotations
        if annotation.yref == "y" and annotation.y in _view_with_today().row_labels
    }


def test_day_change_panel_shows_signed_values_and_a_dash_for_the_reference_row() -> None:
    figure = build_heatmap(_view_with_today())

    texts = _delta_texts(figure)

    assert texts["ref"] == "—"
    assert texts["0.5"] == "+.25"
    assert texts["1"] == "+.40"


def test_day_change_panel_has_a_header() -> None:
    figure = build_heatmap(_view_with_today())

    assert any("Δ 1d" in annotation.text for annotation in figure.layout.annotations)


def test_today_column_is_outlined_and_its_header_is_bold_when_visible() -> None:
    figure = build_heatmap(_view_with_today())

    outlines = [
        shape
        for shape in figure.layout.shapes
        if shape.type == "rect" and shape.x0 == "2026-12-10"
    ]

    assert len(outlines) == 1
    assert tuple(figure.layout.xaxis.ticktext) == ("Wed 9", "<b>Thu 10</b>")
    assert tuple(figure.layout.xaxis.tickvals) == ("2026-12-09", "2026-12-10")


def test_today_emphasis_is_absent_when_today_is_not_visible() -> None:
    view = HeatmapView(
        dates=(dt.date(2026, 12, 9), dt.date(2026, 12, 10)),
        row_labels=("ref", "0.5"),
        values=((None, None), (0.5, 0.75)),
        reference_row=0,
        zmin=0.5,
        zmax=0.75,
        today_index=None,
        day_change=(),
    )

    figure = build_heatmap(view)

    assert [shape for shape in figure.layout.shapes if shape.type == "rect" and shape.x0 == "2026-12-10"] == []
    assert not any("<b>" in text for text in figure.layout.xaxis.ticktext)
    assert _delta_texts(figure) == {"ref": "—", "0.5": "—"}


def test_selection_grid_covers_every_non_reference_cell() -> None:
    figure = build_heatmap(_view_with_today())

    grid = next(
        trace for trace in figure.data if trace.type == "scatter" and trace.mode == "markers"
    )

    assert "ref" not in list(grid.y)
    assert len(grid.x) == 4
    assert set(grid.y) == {"0.5", "1"}


def test_selected_cells_are_outlined_and_the_reference_row_is_not() -> None:
    figure = build_heatmap(
        _view_with_today(),
        selected=frozenset({("2026-12-10", "0.5"), ("2026-12-10", "ref")}),
    )

    outlines = [
        shape
        for shape in figure.layout.shapes
        if shape.line.color == SELECTED_LINE
    ]

    assert len(outlines) == 1
    assert outlines[0].x0 == "2026-12-10"
    assert outlines[0].y0 == "0.5"
