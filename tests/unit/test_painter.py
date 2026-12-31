"""Pixel composition rules shared by the SPI panel and the Tk debug window."""

import numpy as np
import pytest

from nutriscan.core.state_machine import ScanState, StateSnapshot
from nutriscan.ui.display import PreviewFrame, build_display_frame
from nutriscan.ui.painter import (
    bgr_to_rgb,
    letterbox,
    render_debug_image,
    render_frame_image,
    render_status_image,
    visible_lines,
    wrap_to_width,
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


def camera_frame(width: int = 640, height: int = 480) -> np.ndarray:
    """A BGR frame with a pure-red block, easy to find again after rendering."""
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :] = (10, 10, 10)
    frame[:, :] = (0, 0, 255)  # BGR merah murni
    return frame


def snap(state=ScanState.COOLDOWN, occ=False, payload=PAYLOAD):
    return StateSnapshot(state, 351.9, 351.9, 0.0, payload, occ, None)


# ------------------------------------------------------------------ warna


def test_bgr_to_rgb_swaps_the_outer_channels():
    bgr = np.array([[[1, 2, 3]]], dtype=np.uint8)

    assert bgr_to_rgb(bgr).tolist() == [[[3, 2, 1]]]


def test_bgr_to_rgb_expands_a_grayscale_frame():
    gray = np.array([[7, 8]], dtype=np.uint8)

    assert bgr_to_rgb(gray).shape == (1, 2, 3)


def test_bgr_to_rgb_drops_an_alpha_channel():
    bgra = np.array([[[1, 2, 3, 255]]], dtype=np.uint8)

    assert bgr_to_rgb(bgra).tolist() == [[[3, 2, 1]]]


def test_bgr_to_rgb_rejects_an_unusable_shape():
    with pytest.raises(ValueError, match="tidak didukung"):
        bgr_to_rgb(np.zeros((2, 2, 2), dtype=np.uint8))


# ------------------------------------------------------------- letterboxing


@pytest.mark.parametrize(
    "src_w,src_h",
    [(640, 480), (1280, 720), (320, 320), (200, 600)],
)
def test_letterbox_always_returns_the_requested_box(src_w, src_h):
    out = letterbox(np.zeros((src_h, src_w, 3), dtype=np.uint8), 240, 160)

    assert out.size == (240, 160)


def test_letterbox_keeps_the_aspect_ratio_and_centres_the_image():
    # Sumber 2:1 dalam kotak 1:1 -> tinggi terpakai separuh, sisanya bar.
    src = np.full((100, 200, 3), 255, dtype=np.uint8)

    out = np.asarray(letterbox(src, 200, 200))

    filled_rows = [y for y in range(200) if out[y, 100, 0] > 200]
    assert len(filled_rows) == pytest.approx(100, abs=2)
    assert min(filled_rows) == pytest.approx(50, abs=2)
    assert out[0, 100].tolist() != [255, 255, 255]


def test_letterbox_rejects_an_empty_frame():
    with pytest.raises(ValueError, match="RGB HxWx3"):
        letterbox(np.zeros((0, 0, 3), dtype=np.uint8), 100, 100)


# ----------------------------------------------------------- pemangkasan baris


def test_visible_lines_keeps_everything_when_it_fits():
    assert visible_lines(("a", "b"), 3) == ["a", "b"]


def test_visible_lines_drops_a_component_before_a_warning():
    lines = ("Nasi", "Ayam", "Sawi", "! tertutup sebagian")

    kept = visible_lines(lines, 3)

    assert kept == ["Nasi", "Ayam", "! tertutup sebagian"]


def test_visible_lines_never_exceeds_the_limit_of_warnings_alone():
    assert len(visible_lines(("!a", "!b", "!c", "!d"), 2)) == 2


# -------------------------------------------------------------- penggambaran


def test_render_frame_image_matches_the_requested_geometry():
    img = render_frame_image(build_display_frame(snap()), 480, 320)

    assert img.size == (480, 320)
    assert img.mode == "RGB"


def test_render_frame_image_picks_the_debug_layout_only_when_asked():
    plain = build_display_frame(snap())
    debug = build_display_frame(
        snap(), debug=True, preview=PreviewFrame(image_bgr=camera_frame())
    )

    assert np.asarray(render_frame_image(plain, 480, 320)).tobytes() == np.asarray(
        render_status_image(plain, 480, 320)
    ).tobytes()
    assert np.asarray(render_frame_image(debug, 480, 320)).tobytes() == np.asarray(
        render_debug_image(debug, 480, 320)
    ).tobytes()


def _red_mask(arr: np.ndarray) -> np.ndarray:
    """Merah murni hanya bisa berasal dari frame kamera, bukan dari palet UI."""
    return (arr[:, :, 0] > 200) & (arr[:, :, 1] < 60) & (arr[:, :, 2] < 60)


def test_debug_layout_fills_the_panel_with_the_camera_frame():
    frame = build_display_frame(
        snap(), debug=True, preview=PreviewFrame(image_bgr=camera_frame())
    )

    red = _red_mask(np.asarray(render_debug_image(frame, 480, 320)))

    # Gambar membentang melewati tengah panel, bukan kotak kecil di satu sisi.
    assert red[120, 240]
    assert red[120, 400]
    assert red.sum() > 50_000


def test_debug_layout_letterboxes_instead_of_cropping():
    # Sumber 4:3 pada panel 3:2 -> harus ada bilah di kiri dan kanan,
    # karena memotong berarti menyembunyikan sebagian bidang pandang kamera.
    frame = build_display_frame(
        snap(), debug=True, preview=PreviewFrame(image_bgr=camera_frame(640, 480))
    )

    red = _red_mask(np.asarray(render_debug_image(frame, 480, 320)))

    assert not red[120, 1]
    assert not red[120, 478]


def test_debug_overlays_let_the_camera_show_through():
    # Bilah status digambar tembus pandang: isi bilah ikut berubah bila
    # gambar di baliknya berubah.
    with_frame = np.asarray(
        render_debug_image(
            build_display_frame(
                snap(), debug=True, preview=PreviewFrame(image_bgr=camera_frame())
            ),
            480, 320,
        )
    )
    without = np.asarray(
        render_debug_image(build_display_frame(snap(), debug=True, preview=None), 480, 320)
    )

    # y=300 berada di dalam bilah bawah pada panel 320 piksel.
    assert with_frame[300, 240].tolist() != without[300, 240].tolist()


def test_debug_layout_without_a_frame_shows_the_reason_instead():
    with_frame = render_debug_image(
        build_display_frame(snap(), debug=True, preview=PreviewFrame(image_bgr=camera_frame())),
        480, 320,
    )
    without = render_debug_image(
        build_display_frame(snap(), debug=True, preview=None, preview_note="menunggu kamera"),
        480, 320,
    )

    assert without.size == (480, 320)
    assert np.asarray(without).tobytes() != np.asarray(with_frame).tobytes()


def test_debug_layout_survives_a_corrupt_camera_frame():
    frame = build_display_frame(
        snap(), debug=True, preview=PreviewFrame(image_bgr=np.zeros((2, 2, 2), dtype=np.uint8))
    )

    assert render_debug_image(frame, 480, 320).size == (480, 320)


def test_wrap_to_width_splits_on_words_and_honours_the_cap():
    from PIL import Image, ImageDraw, ImageFont

    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font = ImageFont.load_default()

    lines = wrap_to_width(draw, "satu dua tiga empat lima enam tujuh", font, 40, 2)

    assert 1 <= len(lines) <= 2
    assert lines[0].startswith("satu")
