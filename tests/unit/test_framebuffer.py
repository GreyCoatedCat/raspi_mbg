"""Direct-to-framebuffer rendering for the SPI panel (no X, no desktop)."""

from pathlib import Path

import numpy as np
import pytest

from nutriscan.core.state_machine import ScanState, StateSnapshot
from nutriscan.ui.display import build_display_frame
from nutriscan.ui.framebuffer import (
    FramebufferInfo,
    FramebufferRenderer,
    discover_panel,
    list_framebuffers,
    pack_for,
    pack_rgb565,
    pack_xrgb8888,
    parse_virtual_size,
    render_frame_image,
)


def _fake_sysfs(tmp_path: Path, entries) -> str:
    for name, driver, size, bpp in entries:
        node = tmp_path / name
        node.mkdir()
        (node / "name").write_text(driver)
        (node / "virtual_size").write_text(size)
        (node / "bits_per_pixel").write_text(bpp)
    return str(tmp_path)


# ------------------------------------------------------------------ geometri


@pytest.mark.parametrize(
    ("text", "expected"),
    [("480,320", (480, 320)), (" 1920,1080 ", (1920, 1080)),
     ("rusak", None), ("480", None), ("0,320", None), ("a,b", None)],
)
def test_parse_virtual_size(text, expected):
    assert parse_virtual_size(text) == expected


def test_list_framebuffers_reads_every_device(tmp_path):
    sysfs = _fake_sysfs(tmp_path, [
        ("fb0", "fb_ili9486", "480,320", "16"),
        ("fb1", "vc4drmfb", "1920,1080", "32"),
        ("bukan-fb", "x", "1,1", "16"),
    ])

    found = list_framebuffers(sysfs, "/dev")

    assert [f.device.name for f in found] == ["fb0", "fb1"]
    assert found[0].is_panel and not found[1].is_panel


def test_discover_panel_ignores_the_device_index(tmp_path):
    # Regresi nyata: panel SPI dapat menempati fb0 maupun fb1 tergantung urutan
    # pemuatan driver terhadap KMS, jadi pemilihan harus lewat nama driver.
    sysfs = _fake_sysfs(tmp_path, [
        ("fb0", "vc4drmfb", "1920,1080", "32"),
        ("fb1", "fb_ili9486", "480,320", "16"),
    ])

    panel = discover_panel(sysfs, "/dev")

    assert panel is not None
    assert panel.device.name == "fb1"
    assert (panel.width, panel.height, panel.bits_per_pixel) == (480, 320, 16)


def test_discover_panel_returns_none_without_an_fbtft_device(tmp_path):
    sysfs = _fake_sysfs(tmp_path, [("fb0", "vc4drmfb", "1920,1080", "32")])

    assert discover_panel(sysfs, "/dev") is None


def test_list_framebuffers_survives_a_missing_sysfs():
    assert list_framebuffers("/tidak/ada", "/dev") == []


# ------------------------------------------------------------------ packing


def test_pack_rgb565_primary_colours():
    px = np.array([[[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255], [0, 0, 0]]],
                  dtype=np.uint8)

    words = np.frombuffer(pack_rgb565(px), dtype="<u2")

    assert list(words) == [0xF800, 0x07E0, 0x001F, 0xFFFF, 0x0000]


def test_pack_rgb565_size_is_two_bytes_per_pixel():
    px = np.zeros((320, 480, 3), dtype=np.uint8)

    assert len(pack_rgb565(px)) == 320 * 480 * 2


def test_pack_xrgb8888_uses_bgr_order():
    px = np.array([[[255, 0, 0]]], dtype=np.uint8)   # merah

    assert list(pack_xrgb8888(px)) == [0, 0, 255, 0]


def test_pack_for_rejects_unsupported_depth():
    px = np.zeros((1, 1, 3), dtype=np.uint8)

    assert len(pack_for(px, 16)) == 2
    assert len(pack_for(px, 32)) == 4
    with pytest.raises(ValueError, match="bpp"):
        pack_for(px, 8)


# ------------------------------------------------------------------ render


def test_render_frame_image_matches_the_panel_geometry():
    snap = StateSnapshot(ScanState.IDLE, 0.0, None, 0.0, None, False, None)

    img = render_frame_image(build_display_frame(snap), 480, 320)

    assert img.size == (480, 320)
    assert img.mode == "RGB"


def test_rendered_screen_is_not_blank():
    snap = StateSnapshot(ScanState.COOLDOWN, 351.9, 351.9, 0.0, None, False, None)

    arr = np.asarray(render_frame_image(build_display_frame(snap), 480, 320))

    # Header berwarna + teks putih harus memberi variasi jelas.
    assert arr.std() > 10


def test_renderer_writes_the_whole_panel_to_the_device(tmp_path):
    # Perangkat palsu berukuran tepat satu layar 16 bpp.
    device = tmp_path / "fb0"
    device.write_bytes(b"\x00" * (480 * 320 * 2))
    info = FramebufferInfo(device=device, width=480, height=320, bits_per_pixel=16,
                           driver="fb_ili9486")
    snap = StateSnapshot(ScanState.COOLDOWN, 351.9, 351.9, 0.0, None, False, None)

    renderer = FramebufferRenderer(info)
    try:
        renderer.draw(build_display_frame(snap))
    finally:
        renderer.close()

    written = device.read_bytes()
    assert len(written) == 480 * 320 * 2
    assert written != b"\x00" * len(written), "framebuffer tidak tertulis"
    assert renderer.closed


def test_renderer_ignores_draw_after_close(tmp_path):
    device = tmp_path / "fb0"
    device.write_bytes(b"\x00" * (8 * 8 * 2))
    info = FramebufferInfo(device=device, width=8, height=8, bits_per_pixel=16,
                           driver="fb_ili9486")
    snap = StateSnapshot(ScanState.IDLE, 0.0, None, 0.0, None, False, None)

    renderer = FramebufferRenderer(info)
    renderer.close()
    renderer.draw(build_display_frame(snap))     # tidak boleh melempar

    assert device.read_bytes() == b"\x00" * (8 * 8 * 2)


def test_renderer_fails_fast_on_an_unwritable_device(tmp_path):
    info = FramebufferInfo(device=tmp_path / "tidak-ada", width=8, height=8,
                           bits_per_pixel=16, driver="fb_ili9486")

    # Harus melempar supaya pemanggil bisa jatuh ke backend lain, bukan diam saja.
    with pytest.raises(OSError):
        FramebufferRenderer(info)


def test_debug_frame_fills_the_panel_device_exactly(tmp_path):
    """A debug screen must write the same byte count as an ordinary one."""
    import numpy as np

    from nutriscan.core.state_machine import ScanState, StateSnapshot
    from nutriscan.ui.display import PreviewFrame, build_display_frame

    device = tmp_path / "fb0"
    device.write_bytes(b"\x00" * (480 * 320 * 2))
    info = FramebufferInfo(
        device=device, width=480, height=320, bits_per_pixel=16, driver="fb_ili9486"
    )

    renderer = FramebufferRenderer(info)
    snap = StateSnapshot(ScanState.COOLDOWN, 351.9, 351.9, 0.0, None, False, None)
    renderer.draw(
        build_display_frame(
            snap,
            debug=True,
            preview=PreviewFrame(
                image_bgr=np.full((480, 640, 3), 128, dtype=np.uint8), label="LIVE"
            ),
            debug_notes=("AI 400 ms",),
        )
    )
    renderer.close()

    written = device.read_bytes()
    assert len(written) == 480 * 320 * 2
    assert written != b"\x00" * (480 * 320 * 2)
