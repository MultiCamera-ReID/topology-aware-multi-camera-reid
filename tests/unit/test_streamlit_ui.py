import json
from pathlib import Path
from unittest.mock import patch

from app.api.client import APIError, Client
from app.api.contracts import History, Hit, Job
from PIL import Image
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[2] / "app/ui/streamlit_app.py"


def start():
    return AppTest.from_file(str(APP), default_timeout=60).run()


def test_offline_recovery(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch.object(Client, "jobs", side_effect=APIError("Service down")):
        ui = start()
        assert ui.error[0].value == "Service down"
        ui.sidebar.radio[0].set_value("Offline replay").run()
        assert ui.warning
        root = Path("artifacts/replay")
        root.mkdir(parents=True)
        (root / "clock.json").write_text('{"8400": {}, "8401": {}}')
        ui.run()
        assert len(ui.warning) == 2
        ui.button[1].click().run()
        assert ui.select_slider[0].value == 8401
        ui.button[0].click().run()
        assert ui.select_slider[0].value == 8400
        assert not ui.exception


def test_reference_reveal(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path("artifacts/replay")
    root.mkdir(parents=True)
    case = dict(camera=1, frame=100, gap=0.1, ranking=[dict(correct=True, camera=2)])
    (root / "cases.json").write_text(
        json.dumps(dict(samples=2, cases={"Success": case}))
    )
    with patch.object(Client, "jobs", return_value=[]):
        ui = start()
        assert "No runs" in ui.info[0].value
        ui.sidebar.radio[0].set_value("Faculty cases").run()
        assert ui.radio[0].options == ["Case 1"]
        assert "correct" not in ui.dataframe[0].value
        ui.toggle[0].set_value(True).run()
        assert "correct" in ui.dataframe[0].value
        assert ui.subheader[-1].value == "Success"


def test_run_review(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    job = Job(
        id="run",
        status="completed",
        attempt=1,
        checkpoint={},
        error=None,
        payload=dict(
            mode="scout", sources=[dict(camera=1), dict(camera=2)], start=8400, end=8420
        ),
        model_id="model",
        graph_id=None,
    )
    track = dict(key="c1-t1", identity="g1", start_us=100, exclusion=None)

    def request(self, kind, path):
        if "/tracks?" in path:
            return [track]
        if "/ranking?" in path:
            return dict(appearance=[], combined=[], rejected=[])
        if path.endswith("/evaluation"):
            return dict(
                verification=dict(frames=1, tracks=1, descriptors=1, excluded=0)
            )
        if path.endswith("/topology"):
            return dict(nodes=[dict(id=1)], edges=[])
        assert path == "models"
        return {}

    history = History(identity="g1", timeline=[], crops=[], links=[], confidence=None)
    with (
        patch.object(Client, "jobs", return_value=[job]),
        patch.object(Client, "request", request),
        patch.object(Client, "history", return_value=history),
        patch.object(Client, "search", return_value=[]) as search,
    ):
        ui = start()
        assert ui.warning
        ui.radio(key="section").set_value("Person search").run()
        assert "No other-camera" in ui.info[0].value
        search.return_value = [Hit(track="c2-t2", camera=2, identity="g1", cosine=0.8)]
        ui.run()
        assert "Same query, two rankings" in [s.value for s in ui.subheader]
        ui.radio(key="section").set_value("Performance & topology").run()
        assert len(ui.metric) == 4
        assert not ui.exception


def test_direct_offline_playback(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path("artifacts/replay")
    folder = root / "offline"
    folder.mkdir(parents=True)
    times = {}
    for frame in (8400, 8401):
        times[str(frame)] = {"1": 1000000, "2": 1100000}
        for camera in (1, 2):
            Image.new("RGB", (64, 36), "blue").save(folder / f"{frame}-{camera}.jpg")
    (root / "clock.json").write_text(json.dumps(times))
    ui = AppTest.from_file(str(APP), default_timeout=60)
    ui.query_params["offline"] = "1"
    with patch.object(Client, "jobs") as jobs:
        ui.run()
        assert ui.sidebar.radio[0].value == "Offline replay"
        ui.toggle[0].set_value(True).run()
        assert not ui.exception and not ui.warning
        assert ui.select_slider[0].value == 8401
        assert sum("Frame 8401" in item.value for item in ui.markdown) == 2
        jobs.assert_not_called()
