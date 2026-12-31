"""Composition rules for the 3.5 inch operator display."""

import pytest

from nutriscan.core.state_machine import ScanState, StateSnapshot
from nutriscan.ui.display import (
    MAX_LINES,
    STATE_STYLE,
    DisplayFrame,
    LocalDisplay,
    build_display_frame,
)

PAYLOAD = {
    "jumlah_deteksi": 3,
    "komponen": {
        "Nasi": {"proporsi": 0.50, "estimasi_gram": 175.9},
        "Ayam Goreng": {"proporsi": 0.30, "estimasi_gram": 105.6},
        "Sawi": {"proporsi": 0.20, "estimasi_gram": 70.4},
    },
    "total_gizi": {"energi_kcal": 635.18},
}


def snap(state, weight=0.0, locked=None, elapsed=0.0, payload=None, occ=False, err=None):
    return StateSnapshot(state, weight, locked, elapsed, payload, occ, err)


# ------------------------------------------------------------------ per state


@pytest.mark.parametrize("state", list(ScanState))
def test_every_state_has_its_own_badge(state):
    frame = build_display_frame(snap(state))

    assert frame.state_label == STATE_STYLE[state][0]
    assert frame.accent.startswith("#")
    assert frame.headline


def test_idle_tells_operator_the_trigger_weight():
    frame = build_display_frame(snap(ScanState.IDLE), trigger_threshold_g=30.0)

    assert "30 g" in frame.headline


def test_stabilizing_shows_the_elapsed_hold_time():
    frame = build_display_frame(snap(ScanState.STABILIZING, weight=348.2, elapsed=0.8))

    assert "0.8" in frame.headline
    assert frame.weight_text == "348 g"


def test_processing_shows_the_locked_weight():
    frame = build_display_frame(snap(ScanState.PROCESSING, weight=351.9, locked=351.9))

    assert any("352 g" in line for line in frame.lines)


def test_cooldown_lists_components_and_total_calories():
    frame = build_display_frame(
        snap(ScanState.COOLDOWN, weight=351.9, locked=351.9, payload=PAYLOAD),
        device_name="NUTRISCAN-PI-01",
    )

    assert "3 komponen" in frame.headline
    assert frame.lines[0].startswith("Nasi")       # terbesar lebih dulu
    assert "635 kkal" in frame.footer
    assert "NUTRISCAN-PI-01" in frame.footer


def test_cooldown_without_detection_says_so():
    frame = build_display_frame(
        snap(ScanState.COOLDOWN, payload={"jumlah_deteksi": 0, "komponen": {}})
    )

    assert "Tidak ada makanan" in frame.headline


def test_idle_keeps_showing_the_previous_result():
    frame = build_display_frame(snap(ScanState.IDLE, payload=PAYLOAD))

    assert any("Hasil terakhir" in line for line in frame.lines)


# ------------------------------------------------------------------ berat


@pytest.mark.parametrize(
    ("grams", "expected"),
    [(0.0, "0 g"), (351.9, "352 g"), (1250.0, "1.25 kg"), (None, "--- g")],
)
def test_weight_formatting(grams, expected):
    assert build_display_frame(snap(ScanState.IDLE, weight=grams)).weight_text == expected


# ------------------------------------------------------------------ error & oklusi


def test_error_takes_over_the_whole_screen():
    frame = build_display_frame(snap(ScanState.PROCESSING, err="Timeout HX711 DOUT"))

    assert frame.is_error
    assert frame.state_label == "GAGAL"
    assert any("Timeout" in line for line in frame.lines)


def test_occlusion_warning_is_never_dropped_when_lines_are_full():
    # Regresi: dengan 4+ komponen, peringatan oklusi sempat terpotong hilang.
    crowded = dict(PAYLOAD)
    crowded["komponen"] = dict(PAYLOAD["komponen"])
    crowded["komponen"]["Tempe Orek"] = {"proporsi": 0.12, "estimasi_gram": 42.0}
    crowded["komponen"]["Kerupuk"] = {"proporsi": 0.08, "estimasi_gram": 28.0}

    frame = build_display_frame(snap(ScanState.COOLDOWN, payload=crowded, occ=True))

    assert len(frame.lines) <= MAX_LINES
    assert frame.lines[-1].startswith("!"), "peringatan oklusi harus tetap tampil"


def test_lines_never_exceed_the_panel_budget():
    crowded = {"jumlah_deteksi": 9, "komponen": {
        f"Menu {i}": {"proporsi": 0.1, "estimasi_gram": 10.0} for i in range(9)
    }}

    frame = build_display_frame(snap(ScanState.COOLDOWN, payload=crowded))

    assert len(frame.lines) <= MAX_LINES


def test_malformed_payload_does_not_crash_the_screen():
    for bad in ({"komponen": None}, {"komponen": []}, {"komponen": {"X": "bukan dict"}}, {}):
        frame = build_display_frame(snap(ScanState.COOLDOWN, payload=bad))
        assert isinstance(frame, DisplayFrame)


# ------------------------------------------------------------------ LocalDisplay


class _FakeRenderer:
    def __init__(self):
        self.frames = []
        self.closed = False

    def draw(self, frame):
        self.frames.append(frame)

    def close(self):
        self.closed = True


def test_local_display_draws_the_current_snapshot():
    renderer = _FakeRenderer()
    display = LocalDisplay(
        snapshot_fn=lambda: snap(ScanState.COOLDOWN, payload=PAYLOAD),
        renderer_factory=lambda: renderer,
    )
    display._renderer = renderer

    frame = display.render_once()

    assert frame.state_label == "SELESAI"
    assert renderer.frames == [frame]


def test_local_display_survives_a_missing_screen(caplog):
    def boom():
        raise RuntimeError("no display name and no $DISPLAY environment variable")

    display = LocalDisplay(
        snapshot_fn=lambda: snap(ScanState.IDLE),
        renderer_factory=boom,
        sleeper=lambda _s: None,
    )
    display._running = True
    display._loop()          # tidak boleh melempar: aplikasi harus tetap jalan

    assert any("Layar lokal tidak aktif" in r.message for r in caplog.records)


def test_no_display_flag_turns_the_panel_off():
    # Operator harus bisa menjalankan unit headless tanpa menyunting config.
    from nutriscan.core.app import parse_args

    assert parse_args([]).no_display is False
    assert parse_args(["--no-display"]).no_display is True


def test_start_honours_enable_display(monkeypatch):
    import inspect

    from nutriscan.core.app import NutriScanApp

    source = inspect.getsource(NutriScanApp.start)
    # Layar hanya hidup bila config DAN flag runtime sama-sama mengizinkan.
    assert "enable_display and self.config.display.enabled" in source


# ------------------------------------------------------------------ pemilihan backend


def test_backend_tk_never_touches_the_framebuffer(monkeypatch):
    import nutriscan.ui.display as display_mod

    def boom():
        raise AssertionError("backend 'tk' tidak boleh membuka framebuffer")

    monkeypatch.setattr(LocalDisplay, "_make_framebuffer_renderer", lambda _self: boom())
    monkeypatch.setattr(display_mod, "TkDisplayRenderer", lambda *a, **k: "tk")

    display = LocalDisplay(snapshot_fn=lambda: snap(ScanState.IDLE), backend="tk")

    assert display._make_renderer() == "tk"


def test_backend_framebuffer_does_not_fall_back_to_tk(monkeypatch):
    # Bila operator memilih framebuffer secara eksplisit, kegagalan harus terlihat,
    # bukan diam-diam membuka jendela yang tak akan tampil di panel.
    monkeypatch.setattr(
        LocalDisplay, "_make_framebuffer_renderer",
        lambda _self: (_ for _ in ()).throw(RuntimeError("tidak ada panel")),
    )

    display = LocalDisplay(snapshot_fn=lambda: snap(ScanState.IDLE), backend="framebuffer")

    with pytest.raises(RuntimeError, match="tidak ada panel"):
        display._make_renderer()


def test_backend_auto_prefers_the_framebuffer(monkeypatch):
    monkeypatch.setattr(LocalDisplay, "_make_framebuffer_renderer", lambda _self: "fb")

    display = LocalDisplay(snapshot_fn=lambda: snap(ScanState.IDLE), backend="auto")

    assert display._make_renderer() == "fb"


def test_backend_auto_falls_back_to_tk_without_a_panel(monkeypatch):
    import nutriscan.ui.display as display_mod

    monkeypatch.setattr(
        LocalDisplay, "_make_framebuffer_renderer",
        lambda _self: (_ for _ in ()).throw(RuntimeError("tidak ada panel")),
    )
    monkeypatch.setattr(display_mod, "TkDisplayRenderer", lambda *a, **k: "tk")

    display = LocalDisplay(snapshot_fn=lambda: snap(ScanState.IDLE), backend="auto")

    assert display._make_renderer() == "tk"


# ------------------------------------------------------------------ mode debug


class _FakeRenderer:
    """Records what it was asked to draw; stands in for Tk or the framebuffer."""

    def __init__(self):
        self.frames = []
        self.closed = False

    def draw(self, frame):
        self.frames.append(frame)

    def close(self):
        self.closed = True


def _camera_frame():
    import numpy as np

    return np.zeros((480, 640, 3), dtype=np.uint8)


def test_debug_is_off_unless_asked():
    frame = build_display_frame(snap(ScanState.IDLE))

    assert frame.debug is False
    assert frame.preview is None
    assert frame.debug_lines == ()


def test_debug_frame_carries_the_camera_image_and_its_label():
    from nutriscan.ui.display import PreviewFrame

    image = _camera_frame()
    frame = build_display_frame(
        snap(ScanState.IDLE),
        debug=True,
        preview=PreviewFrame(image_bgr=image, label="LIVE", age_s=0.3),
    )

    assert frame.debug is True
    assert frame.preview is image
    assert frame.preview_label == "LIVE"


def test_debug_frame_keeps_the_ordinary_text_untouched():
    plain = build_display_frame(snap(ScanState.COOLDOWN, 351.9, 351.9, payload=PAYLOAD))
    debug = build_display_frame(
        snap(ScanState.COOLDOWN, 351.9, 351.9, payload=PAYLOAD), debug=True
    )

    assert debug.lines == plain.lines
    assert debug.weight_text == plain.weight_text
    assert debug.headline == plain.headline


def test_debug_works_on_the_error_screen_too():
    from nutriscan.ui.display import PreviewFrame

    frame = build_display_frame(
        snap(ScanState.IDLE, err="HX711 tidak merespons"),
        debug=True,
        preview=PreviewFrame(image_bgr=_camera_frame()),
    )

    assert frame.is_error is True
    assert frame.debug is True
    assert frame.preview is not None


def test_debug_status_lines_report_the_state_and_the_frame():
    from nutriscan.ui.display import PreviewFrame, debug_status_lines

    lines = debug_status_lines(
        snap(ScanState.STABILIZING, 212.4, None, 0.8),
        PreviewFrame(image_bgr=_camera_frame(), label="LIVE", age_s=0.4, source="picamera2"),
    )

    assert "state=STABILIZING" in lines[0]
    assert "212.4 g" in lines[0]
    assert "640x480" in lines[1]
    assert "LIVE" in lines[1]
    assert "picamera2" in lines[1]


def test_debug_status_lines_say_so_when_no_frame_arrived():
    from nutriscan.ui.display import debug_status_lines

    lines = debug_status_lines(snap(ScanState.IDLE), None)

    assert "belum ada frame" in lines[1]


def test_debug_status_lines_stay_within_three_rows():
    from nutriscan.ui.display import debug_status_lines

    lines = debug_status_lines(snap(ScanState.IDLE), None, ("a", "b", "c", "d"))

    assert len(lines) == 3


def test_local_display_pulls_a_preview_only_in_debug_mode():
    calls = []

    def preview_fn():
        calls.append(1)
        return None

    plain = LocalDisplay(
        snapshot_fn=lambda: snap(ScanState.IDLE), preview_fn=preview_fn, debug=False
    )
    plain.render_once()
    assert calls == []

    debug = LocalDisplay(
        snapshot_fn=lambda: snap(ScanState.IDLE), preview_fn=preview_fn, debug=True
    )
    debug.render_once()
    assert calls == [1]


def test_local_display_hands_the_preview_to_the_renderer():
    from nutriscan.ui.display import PreviewFrame

    image = _camera_frame()
    renderer = _FakeRenderer()
    display = LocalDisplay(
        snapshot_fn=lambda: snap(ScanState.IDLE),
        debug=True,
        preview_fn=lambda: PreviewFrame(image_bgr=image, label="LIVE"),
        debug_notes_fn=lambda: ("AI 400 ms",),
    )
    display._renderer = renderer

    display.render_once()

    assert renderer.frames[0].preview is image
    assert "AI 400 ms" in renderer.frames[0].debug_lines


def test_a_broken_preview_source_still_leaves_a_usable_screen():
    def boom():
        raise RuntimeError("kamera lepas")

    renderer = _FakeRenderer()
    display = LocalDisplay(
        snapshot_fn=lambda: snap(ScanState.IDLE), debug=True, preview_fn=boom
    )
    display._renderer = renderer

    frame = display.render_once()

    assert frame.preview is None
    assert "kamera lepas" in frame.preview_note
    assert renderer.frames == [frame]


def test_broken_debug_notes_are_skipped_rather_than_fatal():
    def boom():
        raise RuntimeError("nope")

    display = LocalDisplay(
        snapshot_fn=lambda: snap(ScanState.IDLE), debug=True, debug_notes_fn=boom
    )

    frame = display.render_once()

    assert frame.debug is True
    assert len(frame.debug_lines) == 2
