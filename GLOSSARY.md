# Curvy

A systematic trader's view of the dated Brent vs frontline ICE Brent forward curve, shown as an annotated date × tenor heatmap.

## Language

**Tenor**:
Months from the frontline contract; the grid is 0, 0.5, 1, ..., 3, with 0 meaning spot/frontline.
_Avoid_: maturity, month

**Curve**:
The date × tenor history of spreads loaded from the repository.
_Avoid_: surface, matrix

**Forward curve**:
One date's spread across all tenors; the latest date's curve is the live curve.
_Avoid_: term structure, strip

**Dated Brent**:
Physical Brent priced for a specific loading date; the dated leg of the spread.
_Avoid_: physical, cash Brent

**Frontline**:
The nearest ICE Brent futures contract that dated forwards are compared against; the common reference for every tenor.
_Avoid_: benchmark, headline

**Spread**:
Dated forward minus frontline, in $/bbl; the value displayed in the heatmap.
_Avoid_: basis, differential

**Backwardation**:
A forward curve whose spread declines as tenor increases (the front is richer than the deferred).
_Avoid_: inversion

**Contango**:
A forward curve whose spread rises as tenor increases.
_Avoid_: carry

**View mode**:
Either vs reference or adjacent steps; it determines the row set and cell values.
_Avoid_: display mode

**Reference tenor**:
The tenor subtracted from every tenor in vs-reference mode; defaults to 0 (spot).
_Avoid_: base tenor

**Vs reference**:
A view mode where each cell is spread(tenor, date) − spread(reference tenor, date).
_Avoid_: relative mode

**Adjacent step**:
A view mode where each cell is spread(tenor_i, date) − spread(tenor_{i−1}, date).
_Avoid_: difference mode

**Net span**:
The last selected cell minus the first selected cell within a column.
_Avoid_: range

**Telescoping**:
The property that summing contiguous adjacent steps for one date equals the spread difference between the first and last tenor.
_Avoid_: cancellation

**Window**:
The contiguous range of dates currently visible in the heatmap.
_Avoid_: zoom, viewport

**Today**:
The latest date in the loaded curve, not wall-clock today.
_Avoid_: current date
