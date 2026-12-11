import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).parents[1] / "src" / "curvy" / "main.py"


def test_app_renders_default_view() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run(timeout=10)

    assert not app.exception, [error.message for error in app.exception]
    charts = app.get("plotly_chart")
    assert len(charts) == 1

    spec = json.loads(charts[0].proto.spec)
    heatmap = spec["data"][0]
    assert len(heatmap["x"]) == 10
    assert len(heatmap["y"]) == 7
    assert heatmap["y"][0] == "ref"


def test_reference_control_updates_the_chart() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run(timeout=10)

    app.selectbox(key="reference_tenor").set_value(1.0)
    app.run(timeout=10)

    assert not app.exception, [error.message for error in app.exception]
    spec = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert spec["data"][0]["y"][2] == "ref"
