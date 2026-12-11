"""Composition root: wire the dummy repository to the service and the app."""

from __future__ import annotations

import polars as pl

from curvy.app import render
from curvy.curve import generate_dummy_curve
from curvy.service import CurveService


class DummyCurveRepository:
    """The seeded, in-memory curve used until a real loader exists."""

    def load_curve(self) -> pl.DataFrame:
        return generate_dummy_curve()


def build_service() -> CurveService:
    return CurveService(DummyCurveRepository())


def main() -> None:
    render(build_service())


if __name__ == "__main__":
    main()
