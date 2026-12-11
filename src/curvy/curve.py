"""The forward curve: tenor grid, schema, seeded dummy generator, and transforms."""

from __future__ import annotations

import datetime as dt
import math
import random

import dataframely as dy
import polars as pl

TENORS: tuple[float, ...] = (0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0)

SEED = 7
HISTORY_DAYS = 260
LATEST_DATE = dt.date(2026, 12, 10)

LEVEL_TARGET = 1.8
SLOPE_TARGET = -0.2
CURVATURE_TARGET = 0.0
TENOR_NOISE = 0.03

_LEVEL_PHI = 0.95
_LEVEL_SIGMA = 0.05
_SLOPE_PHI = 0.95
_SLOPE_SIGMA = 0.02
_CURVATURE_PHI = 0.95
_CURVATURE_SIGMA = 0.01


class CurveSchema(dy.Schema):
    """Long-format forward curve: one spread per (date, tenor)."""

    date = dy.Date(primary_key=True)
    tenor = dy.Float64(
        primary_key=True,
        check={"allowed": lambda expr: expr.is_in(TENORS)},
    )
    spread = dy.Float64(allow_inf=False, allow_nan=False)

    @dy.rule()
    def complete_tenor_coverage(cls) -> pl.Expr:
        return pl.col("tenor").n_unique().over("date") == len(TENORS)


def _weekdays_ending(end: dt.date, count: int) -> list[dt.date]:
    days: list[dt.date] = []
    day = end
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day -= dt.timedelta(days=1)
    return list(reversed(days))


def _mean_revert(current: float, target: float, phi: float, sigma: float, shock: float) -> float:
    return target + phi * (current - target) + sigma * shock


def generate_dummy_curve(
    seed: int = SEED,
    days: int = HISTORY_DAYS,
    end: dt.date = LATEST_DATE,
) -> pl.DataFrame:
    """Generate a deterministic, backwardated dummy forward curve."""
    rng = random.Random(seed)
    level = LEVEL_TARGET
    slope = SLOPE_TARGET
    curvature = CURVATURE_TARGET

    rows: list[dict[str, object]] = []
    for date in _weekdays_ending(end, days):
        level = _mean_revert(
            level, LEVEL_TARGET, _LEVEL_PHI, _LEVEL_SIGMA, rng.gauss(0.0, 1.0)
        )
        slope = _mean_revert(
            slope, SLOPE_TARGET, _SLOPE_PHI, _SLOPE_SIGMA, rng.gauss(0.0, 1.0)
        )
        curvature = _mean_revert(
            curvature, CURVATURE_TARGET, _CURVATURE_PHI, _CURVATURE_SIGMA, rng.gauss(0.0, 1.0)
        )
        noises = [rng.gauss(0.0, TENOR_NOISE) for _ in TENORS]
        for tenor, noise in zip(TENORS, noises, strict=True):
            shape = (
                level * math.exp(-tenor / 2)
                + slope * tenor / 3
                + curvature * 4 * (tenor / 3) * (1 - tenor / 3)
            )
            rows.append({"date": date, "tenor": tenor, "spread": shape + noise})

    return CurveSchema.validate(pl.DataFrame(rows))


def format_tenor(tenor: float) -> str:
    """Format a tenor for a row or control label."""
    return f"{tenor:g}"


def format_value(value: float) -> str:
    """Format a spread for display: two decimals, leading zero stripped, -0 normalised."""
    text = f"{value:.2f}"
    negative = text.startswith("-")
    digits = text[1:] if negative else text
    if digits.startswith("0."):
        digits = digits[1:]
    text = f"{'-' if negative else ''}{digits}"
    if text == "-.00":
        text = ".00"
    return text


def format_signed(value: float | None) -> str:
    """Format a day-over-day change with an explicit sign, or a dash when absent."""
    if value is None:
        return "—"
    text = format_value(value)
    if value > 0:
        return f"+{text}"
    return text
