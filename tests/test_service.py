import datetime as dt

import polars as pl
import pytest

from curvy.curve import TENORS
from curvy.service import CurveService


def _business_days(start: dt.date, count: int) -> list[dt.date]:
    days: list[dt.date] = []
    day = start
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day += dt.timedelta(days=1)
    return days


def _fake_curve() -> pl.DataFrame:
    dates = _business_days(dt.date(2026, 11, 30), 12)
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
    dates = _business_days(dt.date(2026, 11, 30), 12)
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
