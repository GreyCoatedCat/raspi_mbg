import json

import numpy as np
import pytest

from nutriscan.api.web_server import build_debug_payload, create_app, mjpeg_frames
from nutriscan.core.app import NutriScanApp
from nutriscan.core.config import load_config, with_mock_overrides


class Backend:
    def __init__(self):
        self.raw = 5000.0

    def read_raw(self):
        return self.raw

    def close(self):
        pass


def make_app(tmp_path):
    (tmp_path / "data").mkdir()
    path = tmp_path / "data" / "config.json"
    path.write_text(open("data/config.example.json").read())
    app = NutriScanApp(with_mock_overrides(load_config(path)), sleeper=lambda _s: None)
    backend = Backend()
    app.db.init_db()
    app.loadcell._backend, app.loadcell._is_mock = backend, False
    return app, backend, path


def test_zero_with_plate_then_span_is_saved(tmp_path):
    app, backend, path = make_app(tmp_path)
    app.calibrate("zero")
    assert app.loadcell.read_weight() == 0
    backend.raw = 5000 + 200 * 500
    app.calibrate("weight", 500)
    assert app.loadcell.read_weight() == pytest.approx(500)
    app.calibrate("offset", 100)
    assert app.loadcell.read_weight() == pytest.approx(400)
    saved = json.loads(path.read_text())["loadcell"]
    assert saved["reference_unit"] == pytest.approx(200)
    assert saved["auto_tare_on_boot"] is False


def test_rejects_missing_reference_load(tmp_path):
    app, _backend, _path = make_app(tmp_path)
    app.calibrate("zero")
    with pytest.raises(ValueError):
        app.calibrate("weight", 500)


def test_routes_stream_and_auth(tmp_path, monkeypatch):
    app, _backend, _path = make_app(tmp_path)
    monkeypatch.setenv(app.config.web.api_key_env, "k")
    client = create_app(app).test_client()
    assert client.post("/api/calibrate", json={"action": "zero"}).status_code == 401
    auth = {"Authorization": "Bearer k"}
    assert client.post("/api/calibrate", json={"action": "zero"}, headers=auth).status_code == 200
    assert client.post("/api/calibrate", json={"action": "x"}, headers=auth).status_code == 400
    assert client.get("/api/debug").get_json()["scale"]["raw"] is None
    assert b"/api/stream" in client.get("/").data
    app._preview_frame_bgr = np.zeros((720, 1280, 3), dtype=np.uint8)
    app._preview_stamp = 1.0
    assert b"image/jpeg" in next(mjpeg_frames(app))
    assert build_debug_payload(app)["camera"]["size"] == "1280x720"


def test_empty_scan_replaces_previous_result(tmp_path):
    app, _backend, _path = make_app(tmp_path)
    app.sm.trigger_processing(100)
    app.sm.finish_processing({"komponen": {"Nasi": {}}})
    app.sm.finish_sending()
    app.sm.complete_cooldown()
    app.sm.trigger_processing(100)
    app.sm.skip_empty_processing({"komponen": {}, "jumlah_deteksi": 0})
    assert app.sm.snapshot().last_scan_payload["komponen"] == {}
