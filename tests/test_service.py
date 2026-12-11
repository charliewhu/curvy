import datetime as dt

import polars as pl
import pytest
from conftest import business_days

from curvy.curve import TENORS
from curvy.service import CurveService


def _fake_curve() -> pl.DataFrame:
    dates = business_days(dt.date(2026, 11, 30), 12)
    rows = [
        {"date": date, "tenor": tenor, "spread": (tenor + 1) + index * 0.1}
        for index, date in enumerate(dates)
        for tenor in TENORS
    ]
    return pl.DataFrame(rows)


class InMemoryCurveRepository:
    def __init__(self, curve: pl.DataFrame) -> None:
        self._curve = curve

    def load_curve(self) -> pl.DataFrame:
        return self._curve


@pytest.fixture
def service() -> CurveService:
    return CurveService(InMemoryCurveRepository(_fake_curve()))


def test_default_window_is_last_10_business_days(service: CurveService) -> None:
    dates = service.available_dates()

    assert len(dates) == 12
    assert service.default_window() == dates[-10:]


def test_vs_reference_subtracts_spot_and_blanks_reference_row(
    service: CurveService,
) -> None:
    view = service.vs_reference_view(service.default_window(), reference_tenor=0.0)

    assert view.dates == service.default_window()
    assert view.row_labels[0] == "ref"
    assert view.reference_row == 0
    assert view.values[0] == (None,) * len(view.dates)
    assert view.values[1] == pytest.approx((0.5,) * len(view.dates))


def test_colour_bounds_exclude_reference_row(service: CurveService) -> None:
    view = service.vs_reference_view(service.default_window(), reference_tenor=0.0)

    assert view.zmin == pytest.approx(0.5)
    assert view.zmax == pytest.approx(3.0)


def test_reference_tenor_can_be_any_tenor(service: CurveService) -> None:
    view = service.vs_reference_view(service.default_window(), reference_tenor=1.0)

    assert view.reference_row == 2
    assert view.row_labels[2] == "ref"
    assert view.values[2] == (None,) * len(view.dates)
    assert view.values[0] == pytest.approx((-1.0,) * len(view.dates))
    assert view.values[3] == pytest.approx((0.5,) * len(view.dates))
    assert view.zmin == pytest.approx(-1.0)
    assert view.zmax == pytest.approx(2.0)


def test_view_only_uses_requested_dates(service: CurveService) -> None:
    window = service.default_window()[:2]

    view = service.vs_reference_view(window, reference_tenor=0.0)

    assert view.dates == window
    assert len(view.values[0]) == 2


def test_adjacent_steps_have_consecutive_tenor_labels_and_differences(
    service: CurveService,
) -> None:
    view = service.adjacent_steps_view(service.default_window())

    assert view.dates == service.default_window()
    assert view.row_labels == ("0-0.5", "0.5-1", "1-1.5", "1.5-2", "2-2.5", "2.5-3")
    assert view.reference_row is None
    for row in view.values:
        assert row == pytest.approx((0.5,) * len(view.dates))


def test_adjacent_steps_telescope_to_the_first_to_last_tenor_spread(
    service: CurveService,
) -> None:
    window = service.default_window()
    view = service.adjacent_steps_view(window)

    for column in range(len(window)):
        total = sum(row[column] for row in view.values if row[column] is not None)

        assert total == pytest.approx(3.0)


def test_resolve_window_defaults_to_the_last_ten_business_days(
    service: CurveService,
) -> None:
    dates = service.available_dates()

    assert service.resolve_window(0, len(dates) - 1) == dates
    assert service.resolve_window(0, 9) == dates[:10]


def test_resolve_window_enforces_a_minimum_of_ten_business_days(
    service: CurveService,
) -> None:
    dates = service.available_dates()

    assert service.resolve_window(4, 6) == dates[0:10]
    assert service.resolve_window(10, 11) == dates[2:12]


def test_resolve_window_slices_an_arbitrary_range(service: CurveService) -> None:
    dates = service.available_dates()

    assert service.resolve_window(2, 12) == dates[2:13]
    assert service.resolve_window(10, 9) == service.resolve_window(9, 10)


def test_colour_bounds_follow_the_visible_window(service: CurveService) -> None:
    view = service.vs_reference_view(
        service.resolve_window(0, 9), reference_tenor=0.0
    )
    wide = service.vs_reference_view(
        service.resolve_window(0, 11), reference_tenor=0.0
    )

    assert len(view.dates) == 10
    assert len(wide.dates) == 12


def _ramping_curve() -> pl.DataFrame:
    dates = business_days(dt.date(2026, 11, 30), 12)
    rows = [
        {
            "date": date,
            "tenor": tenor,
            "spread": (tenor + 1) * (1 + index * 0.1),
        }
        for index, date in enumerate(dates)
        for tenor in TENORS
    ]
    return pl.DataFrame(rows)


def test_colour_bounds_recompute_for_the_visible_window() -> None:
    service = CurveService(InMemoryCurveRepository(_ramping_curve()))

    narrow = service.vs_reference_view(
        service.resolve_window(0, 9), reference_tenor=0.0
    )
    deep = service.vs_reference_view(
        service.resolve_window(0, 11), reference_tenor=0.0
    )

    assert narrow.zmax < deep.zmax
    assert narrow.zmin == pytest.approx(0.5)
    assert deep.zmin == pytest.approx(0.5)


def test_adjacent_colour_bounds_recompute_for_the_visible_window() -> None:
    service = CurveService(InMemoryCurveRepository(_ramping_curve()))

    narrow = service.adjacent_steps_view(service.resolve_window(0, 9))
    deep = service.adjacent_steps_view(service.resolve_window(0, 11))

    assert narrow.zmax < deep.zmax


def test_day_over_day_is_today_minus_yesterday_in_vs_reference() -> None:
    service = CurveService(InMemoryCurveRepository(_ramping_curve()))

    view = service.vs_reference_view(
        service.resolve_window(0, 11), reference_tenor=0.0
    )

    assert view.today_index == 11
    assert view.day_change[0] is None
    assert view.day_change[1] == pytest.approx(0.05)
    assert view.day_change[2] == pytest.approx(0.10)


def test_day_over_day_is_today_minus_yesterday_in_adjacent_mode() -> None:
    service = CurveService(InMemoryCurveRepository(_ramping_curve()))

    view = service.adjacent_steps_view(service.resolve_window(0, 11))

    assert all(change == pytest.approx(0.05) for change in view.day_change)


def test_day_over_day_is_blank_when_today_is_outside_the_window() -> None:
    service = CurveService(InMemoryCurveRepository(_ramping_curve()))

    view = service.vs_reference_view(
        service.resolve_window(0, 9), reference_tenor=0.0
    )

    assert view.today_index is None
    assert view.day_change == (None,) * len(view.row_labels)


def test_selection_summary_totals_sum_mean_and_net_span() -> None:
    service = CurveService(InMemoryCurveRepository(_ramping_curve()))
    view = service.vs_reference_view(
        service.resolve_window(0, 11), reference_tenor=0.0
    )
    today = view.dates[-1]

    summary = service.summarise_selection(
        view, [(today, "0.5"), (today, "1"), (today, "1.5")]
    )

    assert summary.count == 3
    assert summary.grand_total == pytest.approx(1.05 + 2.10 + 3.15)
    assert len(summary.columns) == 1
    column = summary.columns[0]
    assert column.date == today
    assert column.total == pytest.approx(6.30)
    assert column.mean == pytest.approx(2.10)
    assert column.net_span == pytest.approx(3.15 - 1.05)


def test_selection_summary_breaks_down_by_column_in_date_order() -> None:
    service = CurveService(InMemoryCurveRepository(_ramping_curve()))
    view = service.vs_reference_view(
        service.resolve_window(0, 11), reference_tenor=0.0
    )
    today, yesterday = view.dates[-1], view.dates[-2]

    summary = service.summarise_selection(
        view, [(today, "1"), (yesterday, "0.5"), (yesterday, "1")]
    )

    assert [column.date for column in summary.columns] == [yesterday, today]
    assert summary.columns[0].count == 2
    assert summary.grand_total == pytest.approx(
        summary.columns[0].total + summary.columns[1].total
    )


def test_selection_ignores_the_reference_row_and_unknown_cells() -> None:
    service = CurveService(InMemoryCurveRepository(_ramping_curve()))
    view = service.vs_reference_view(
        service.resolve_window(0, 11), reference_tenor=0.0
    )
    today = view.dates[-1]

    summary = service.summarise_selection(
        view, [(today, "ref"), (today, "nope")]
    )

    assert summary.is_empty
    assert summary.grand_total == 0.0


def test_empty_selection_is_reported_as_empty() -> None:
    service = CurveService(InMemoryCurveRepository(_ramping_curve()))
    view = service.vs_reference_view(
        service.resolve_window(0, 11), reference_tenor=0.0
    )

    summary = service.summarise_selection(view, [])

    assert summary.is_empty
    assert summary.columns == ()


def test_adjacent_selection_telescopes_to_the_first_to_last_tenor_spread() -> None:
    service = CurveService(InMemoryCurveRepository(_ramping_curve()))
    view = service.adjacent_steps_view(service.resolve_window(0, 11))
    today = view.dates[-1]

    summary = service.summarise_selection(
        view,
        [(today, "0-0.5"), (today, "0.5-1"), (today, "1-1.5")],
    )

    expected = 1.5 * (1 + 0.1 * 11) - 0.0 * (1 + 0.1 * 11)
    assert summary.grand_total == pytest.approx(expected)
    assert summary.grand_total == pytest.approx(3.15)


def test_raw_window_returns_the_visible_long_format_curve() -> None:
    service = CurveService(InMemoryCurveRepository(_fake_curve()))
    window = service.resolve_window(0, 11)

    frame = service.raw_window(window)

    assert frame.columns == ["date", "tenor", "spread"]
    assert frame.height == len(window) * len(TENORS)
    assert set(frame.get_column("date").to_list()) == set(window)
    assert frame.get_column("date").to_list() == sorted(
        frame.get_column("date").to_list()
    )
    assert frame.get_column("tenor").to_list()[: len(TENORS)] == list(TENORS)


def test_raw_window_only_includes_the_requested_dates() -> None:
    service = CurveService(InMemoryCurveRepository(_fake_curve()))
    window = service.resolve_window(0, 11)[:10]

    frame = service.raw_window(window)

    assert set(frame.get_column("date").to_list()) == set(window)
    assert frame.height == 10 * len(TENORS)
