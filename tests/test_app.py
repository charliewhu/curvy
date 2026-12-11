import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from curvy.app import CHART_KEY, PLACEHOLDER, SELECTION_KEY
from curvy.chart import SELECTED_LINE
from curvy.curve import generate_dummy_curve

APP_PATH = Path(__file__).parents[1] / "src" / "curvy" / "main.py"


def test_app_renders_default_view() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run(timeout=20)

    assert not app.exception, [error.message for error in app.exception]
    charts = app.get("plotly_chart")
    assert len(charts) == 1

    spec = json.loads(charts[0].proto.spec)
    heatmap = spec["data"][0]
    assert len(heatmap["x"]) == 10
    assert len(heatmap["y"]) == 7
    assert heatmap["y"][0] == "ref"


def test_reference_control_updates_the_chart() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run(timeout=20)

    app.selectbox(key="reference_tenor").set_value(1.0)
    app.run(timeout=20)

    assert not app.exception, [error.message for error in app.exception]
    spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert spec["data"][0]["y"][2] == "ref"


def test_adjacent_mode_shows_six_rows_and_hides_the_reference_control() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run(timeout=20)

    app.radio(key="mode").set_value("adjacent steps")
    app.run(timeout=20)

    assert not app.exception, [error.message for error in app.exception]
    spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert spec["data"][0]["y"] == [
        "0-0.5",
        "0.5-1",
        "1-1.5",
        "1.5-2",
        "2-2.5",
        "2.5-3",
    ]
    assert "reference_tenor" not in [box.key for box in app.selectbox]


def test_changing_mode_clears_the_selection() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run(timeout=20)
    app.session_state[SELECTION_KEY] = [("2026-12-09", "0.5")]

    app.radio(key="mode").set_value("adjacent steps")
    app.run(timeout=20)

    assert not app.exception, [error.message for error in app.exception]
    assert app.session_state[SELECTION_KEY] == []


def test_changing_reference_clears_the_selection() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run(timeout=20)
    app.session_state[SELECTION_KEY] = [("2026-12-09", "0.5")]

    app.selectbox(key="reference_tenor").set_value(1.0)
    app.run(timeout=20)

    assert not app.exception, [error.message for error in app.exception]
    assert app.session_state[SELECTION_KEY] == []


def test_window_control_updates_the_rendered_dates() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run(timeout=20)
    default_spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert len(default_spec["data"][0]["x"]) == 10

    app.slider(key="window").set_value((0, 19))
    app.run(timeout=20)

    assert not app.exception, [error.message for error in app.exception]
    spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert len(spec["data"][0]["x"]) == 20


def test_window_control_will_not_go_below_ten_business_days() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run(timeout=20)

    app.slider(key="window").set_value((0, 2))
    app.run(timeout=20)

    assert not app.exception, [error.message for error in app.exception]
    start, end = app.slider(key="window").value
    assert end - start + 1 == 10
    spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert len(spec["data"][0]["x"]) == 10


def test_window_persists_across_reruns() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run(timeout=20)
    app.slider(key="window").set_value((0, 19))
    app.run(timeout=20)

    app.run(timeout=20)

    assert not app.exception, [error.message for error in app.exception]
    assert tuple(app.slider(key="window").value) == (0, 19)
    spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert len(spec["data"][0]["x"]) == 20


def test_app_renders_a_selection_grid_and_the_empty_placeholder() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run(timeout=20)

    assert not app.exception, [error.message for error in app.exception]
    spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    grids = [trace for trace in spec["data"] if trace.get("mode") == "markers"]
    assert len(grids) == 1
    assert any(PLACEHOLDER in caption.value for caption in app.caption)


def test_selection_outlines_are_drawn_from_the_widget_state_in_the_same_run() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run(timeout=20)
    today = (
        generate_dummy_curve()
        .get_column("date")
        .unique()
        .sort()
        .to_list()[-1]
        .isoformat()
    )

    app.session_state[CHART_KEY] = {
        "selection": {"points": [{"x": today, "y": "0.5"}]}
    }
    app.run(timeout=20)

    assert not app.exception, [error.message for error in app.exception]
    assert app.session_state[SELECTION_KEY] == [(today, "0.5")]
    spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    outlines = [
        shape
        for shape in spec["layout"]["shapes"]
        if shape.get("line", {}).get("color") == SELECTED_LINE
    ]
    assert len(outlines) == 1
    assert outlines[0]["x0"] == today


def test_app_shows_the_visible_window_as_a_raw_table() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run(timeout=20)

    assert not app.exception, [error.message for error in app.exception]
    assert len(app.dataframe) == 1
    table = app.dataframe[0].value
    assert list(table.columns) == ["date", "tenor", "spread"]
    assert len(table) == 10 * 7
