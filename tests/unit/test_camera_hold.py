"""Verify the persistent result-window hold used by scripts/test_camera_ai.py."""

import sys
import types

import numpy as np
import pytest

from nutriscan.core.hold import ACTION_CLOSE, ACTION_REPEAT


class _FakeCv2(types.SimpleNamespace):
    """Minimal OpenCV HighGUI stand-in driving a scripted sequence of keypresses."""

    WND_PROP_VISIBLE = 4

    def __init__(self, keys, visible=True):
        super().__init__()
        self._keys = list(keys)
        self._visible = visible
        self.shown = 0
        self.destroyed = False

    # Nama metode sengaja mengikuti API OpenCV (camelCase), bukan gaya PEP 8.
    def setNumThreads(self, _n):  # noqa: N802
        return None

    def imshow(self, _title, _frame):
        self.shown += 1

    def waitKey(self, _delay):  # noqa: N802
        return self._keys.pop(0) if self._keys else 0xFF

    def getWindowProperty(self, _title, _prop):  # noqa: N802
        return 1.0 if self._visible else 0.0

    def destroyAllWindows(self):  # noqa: N802
        self.destroyed = True


def _window_with(monkeypatch, fake):
    monkeypatch.setitem(sys.modules, "cv2", fake)
    from scripts.test_camera_ai import Cv2PreviewWindow

    return Cv2PreviewWindow("test")


@pytest.fixture
def frame():
    return np.zeros((8, 8, 3), dtype=np.uint8)


def test_result_window_closes_on_q(monkeypatch, frame):
    fake = _FakeCv2([ord("q")])
    window = _window_with(monkeypatch, fake)

    assert window.wait_until_closed(frame) == ACTION_CLOSE
    assert fake.shown == 1


def test_result_window_closes_on_escape(monkeypatch, frame):
    window = _window_with(monkeypatch, _FakeCv2([27]))

    assert window.wait_until_closed(frame) == ACTION_CLOSE


def test_result_window_repeats_on_r(monkeypatch, frame):
    window = _window_with(monkeypatch, _FakeCv2([ord("r")]))

    assert window.wait_until_closed(frame) == ACTION_REPEAT


def test_result_window_ignores_other_keys_until_decided(monkeypatch, frame):
    # 0xFF is OpenCV's "no key pressed"; the window must keep holding, not fall through.
    window = _window_with(monkeypatch, _FakeCv2([0xFF, 0xFF, ord("x"), ord("R")]))

    assert window.wait_until_closed(frame) == ACTION_REPEAT


def test_result_window_treats_window_manager_close_as_close(monkeypatch, frame):
    # Operator clicked the title-bar X: no key arrives, the window just stops being visible.
    window = _window_with(monkeypatch, _FakeCv2([0xFF], visible=False))

    assert window.wait_until_closed(frame) == ACTION_CLOSE


def test_result_window_close_destroys_windows(monkeypatch, frame):
    fake = _FakeCv2([ord("q")])
    window = _window_with(monkeypatch, fake)
    window.wait_until_closed(frame)
    window.close()

    assert fake.destroyed is True


def test_create_preview_window_returns_none_without_display(monkeypatch, capsys):
    import scripts.test_camera_ai as cam_script

    monkeypatch.setattr(cam_script, "gui_display_available", lambda: False)

    assert cam_script._create_preview_window("auto", "test") is None
    assert "DISPLAY" in capsys.readouterr().out


def test_create_preview_window_returns_none_when_gui_disabled(monkeypatch):
    import scripts.test_camera_ai as cam_script

    # gui_mode "none" must short-circuit before any display probing happens.
    monkeypatch.setattr(
        cam_script,
        "gui_display_available",
        lambda: pytest.fail("display must not be probed when --no-gui is set"),
    )

    assert cam_script._create_preview_window("none", "test") is None
