# Native Streamlit Plotly with an explicit window control

**Status**: accepted

The heatmap is rendered with native `st.plotly_chart`, and the visible date window is driven by a Streamlit range control. A custom frontend component could have emitted Plotly `relayoutData` and adapted annotations and the colour scale on wheel zoom, but that would add a JavaScript layer and split the domain logic out of Python. We prefer keeping the core testable in Python and accept that wheel zoom does not adapt styling by itself.

## Considered Options

- Native Streamlit Plotly + explicit window control (chosen)
- A custom Plotly component emitting relayout and selection events
- `streamlit-plotly-events` (stale, unmaintained)
- An all-in-JS component (duplicates domain logic in JavaScript)

## Consequences

- Wheel zoom does not hide numbers, thin headers, or recompute the colour scale; the window control does.
- Selection uses `on_select` over an invisible marker grid, because Plotly heatmap traces do not support box or lasso selection.
- The window must live in session state so a selection rerun preserves the view.
