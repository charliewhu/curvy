import datetime as dt

import polars as pl
import pytest
from dataframely.exc import ValidationError
from polars.testing import assert_frame_equal

from curvy.curve import (
    TENORS,
    CurveSchema,
    format_signed,
    format_value,
    generate_dummy_curve,
)


def test_dummy_curve_is_deterministic() -> None:
    first = generate_dummy_curve()
    second = generate_dummy_curve()

    assert_frame_equal(first, second)


def test_dummy_curve_has_260_weekdays_ending_2026_12_10() -> None:
    curve = generate_dummy_curve()
    dates = curve.get_column("date").unique().sort()

    assert curve.height == 260 * len(TENORS)
    assert dates.len() == 260
    assert dates.max() == dt.date(2026, 12, 10)
    assert all(date.weekday() < 5 for date in dates)
    assert CurveSchema.is_valid(curve)


def test_dummy_curve_is_backwardated_on_average() -> None:
    curve = generate_dummy_curve()
    means = (
        curve.group_by("tenor")
        .agg(pl.col("spread").mean())
        .sort("tenor")
        .get_column("spread")
        .to_list()
    )

    assert means == sorted(means, reverse=True)
    assert means[0] == pytest.approx(1.8, abs=0.1)
    assert means[-1] == pytest.approx(0.2, abs=0.1)


def _valid_curve() -> pl.DataFrame:
    dates = [dt.date(2026, 12, 9), dt.date(2026, 12, 10)]
    return pl.DataFrame(
        {
            "date": [date for date in dates for _ in TENORS],
            "tenor": [tenor for _ in dates for tenor in TENORS],
            "spread": [1.8 - 0.5 * tenor for _ in dates for tenor in TENORS],
        }
    )


def test_valid_curve_passes_schema() -> None:
    assert CurveSchema.is_valid(_valid_curve())


def test_missing_tenor_fails_schema() -> None:
    bad = _valid_curve().filter(pl.col("tenor") != 3.0)

    with pytest.raises(ValidationError):
        CurveSchema.validate(bad)

    _, failure = CurveSchema.filter(bad)
    assert "complete_tenor_coverage" in failure.counts()


def test_duplicate_date_tenor_fails_schema() -> None:
    duplicate = _valid_curve().filter(pl.col("tenor") == 0.0)
    bad = pl.concat([_valid_curve(), duplicate])

    assert not CurveSchema.is_valid(bad)


def test_tenor_outside_grid_fails_schema() -> None:
    bad = _valid_curve().with_columns(
        pl.when(pl.col("tenor") == 3.0).then(4.0).otherwise(pl.col("tenor")).alias("tenor")
    )

    assert not CurveSchema.is_valid(bad)


def test_non_finite_spread_fails_schema() -> None:
    bad = _valid_curve().with_columns(
        pl.when(pl.col("tenor") == 3.0)
        .then(float("inf"))
        .otherwise(pl.col("spread"))
        .alias("spread")
    )

    assert not CurveSchema.is_valid(bad)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1.8, "1.80"),
        (0.123, ".12"),
        (-0.044, "-.04"),
        (0.0, ".00"),
        (-0.001, ".00"),
        (-0.0, ".00"),
        (-1.234, "-1.23"),
        (12.345, "12.35"),
    ],
)
def test_format_value_matches_display_rules(value: float, expected: str) -> None:
    assert format_value(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.25, "+.25"),
        (-0.04, "-.04"),
        (0.0, ".00"),
        (1.2, "+1.20"),
        (None, "—"),
    ],
)
def test_format_signed_shows_the_sign_or_a_dash(
    value: float | None, expected: str
) -> None:
    assert format_signed(value) == expected
