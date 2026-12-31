"""Verdict logic for the per-pin hardware sanity checks."""

import pytest

from nutriscan.core.sanity import (
    FAIL,
    HX711_FULL_SCALE,
    MANUAL,
    PASS,
    SKIP,
    WARN,
    CheckResult,
    SanityReport,
    check_button,
    check_button_pin_conflict,
    check_camera_detected,
    check_camera_frame,
    check_display_framebuffer,
    check_fan,
    check_hx711_link,
    check_hx711_not_stuck,
    check_loadcell_bridge,
    check_loadcell_responds,
    check_power,
    check_spi_bus,
    check_touch_controller,
    format_report,
)

# ------------------------------------------------------------------ catu daya


@pytest.mark.parametrize(
    ("throttled", "expected"),
    [
        ("throttled=0x0", PASS),
        ("0x0", PASS),
        ("throttled=0x1", FAIL),       # under-voltage sedang terjadi
        ("throttled=0x4", FAIL),       # sedang di-throttle
        ("throttled=0x50000", WARN),   # pernah under-voltage/throttle daya
        ("throttled=0x8", WARN),       # batas suhu lunak aktif (termal)
        ("throttled=0x80000", WARN),   # pernah kena batas suhu (petunjuk kipas mati)
        (None, SKIP),
        ("sampah", SKIP),
    ],
)
def test_check_power_bit_flags(throttled, expected):
    assert check_power(throttled).status == expected


def test_check_power_failure_names_the_psu_remedy():
    result = check_power("throttled=0x1")
    assert "5V/3A" in result.remedy


def test_check_power_separates_thermal_from_power_faults():
    thermal = check_power("throttled=0x80000")
    # Jejak panas adalah satu-satunya petunjuk tak langsung soal kipas yang tak bisa diuji.
    assert "termal" in thermal.detail
    assert "kipas" in thermal.remedy.lower()

    power = check_power("throttled=0x50000")
    assert "daya" in power.detail
    assert "adaptor" in power.remedy.lower()


# --------------------------------------------------------------------- display


def test_check_spi_bus():
    assert check_spi_bus(True).status == PASS
    missing = check_spi_bus(False)
    assert missing.status == FAIL
    assert "dtparam=spi=on" in missing.remedy


def test_panel_is_found_by_driver_name_not_by_index():
    # Regresi nyata: panel SPI menempati fb0 (bukan fb1) saat dimuat sebelum KMS.
    # Mencari "fb1" membuat panel yang sehat dilaporkan gagal.
    on_fb0 = check_display_framebuffer({"fb0": "fb_ili9486"})
    assert on_fb0.status == PASS
    assert "/dev/fb0" in on_fb0.detail

    on_fb1 = check_display_framebuffer({"fb0": "vc4drmfb", "fb1": "fb_ili9486"})
    assert on_fb1.status == PASS
    assert "/dev/fb1" in on_fb1.detail


def test_kms_framebuffer_alone_is_not_the_panel():
    only_kms = check_display_framebuffer({"fb0": "vc4drmfb"}, overlay_installed=True)

    assert only_kms.status == FAIL
    assert "vc4drmfb" in only_kms.detail


def test_check_display_framebuffer_without_any_framebuffer():
    assert check_display_framebuffer({}).status == FAIL


def test_check_touch_controller_accepts_compatible_chip_name():
    # XPT2046 mendaftar ke kernel memakai nama chip kompatibel ADS7846.
    assert check_touch_controller("N: Name=\"ADS7846 Touchscreen\"").status == PASS
    assert check_touch_controller("N: Name=\"xpt2046\"").status == PASS
    assert check_touch_controller("N: Name=\"USB Keyboard\"").status == FAIL
    assert check_touch_controller(None).status == SKIP


# ---------------------------------------------------------------------- kamera


def test_check_camera_detected():
    assert check_camera_detected(1).status == PASS
    assert check_camera_detected(0).status == FAIL
    assert check_camera_detected(None).status == SKIP

    err = check_camera_detected(None, error="no cameras available")
    assert err.status == FAIL
    assert "CAMERA" in err.remedy


def test_check_camera_frame_flags_uniform_image():
    assert check_camera_frame(42.0).status == PASS
    assert check_camera_frame(0.0).status == WARN
    assert check_camera_frame(None).status == SKIP


# ------------------------------------------------------------------- load cell


def test_check_hx711_link_reports_timeout_as_wiring_fault():
    ok = check_hx711_link([100.0, 101.0])
    assert ok.status == PASS

    dead = check_hx711_link(None, error="Timeout menunggu HX711 DOUT menjadi LOW")
    assert dead.status == FAIL
    assert "3.3V" in dead.remedy


def test_check_hx711_not_stuck_detects_frozen_dt_line():
    assert check_hx711_not_stuck([100.0, 103.0, 99.0]).status == PASS

    frozen = check_hx711_not_stuck([8388607.0] * 5)
    assert frozen.status == FAIL
    assert "pin 29" in frozen.remedy

    assert check_hx711_not_stuck([100.0]).status == SKIP
    assert check_hx711_not_stuck(None).status == SKIP


def test_check_loadcell_bridge_detects_saturation():
    assert check_loadcell_bridge([1200.0, -900.0]).status == PASS

    railed = check_loadcell_bridge([HX711_FULL_SCALE * 0.99])
    assert railed.status == FAIL
    assert "Merah=E+" in railed.remedy

    # Saturasi negatif (polaritas tertukar) harus ikut tertangkap.
    assert check_loadcell_bridge([-HX711_FULL_SCALE * 0.99]).status == FAIL


def test_check_loadcell_responds_needs_a_real_weight_change():
    assert check_loadcell_responds(0.0, 350.0).status == PASS

    flat = check_loadcell_responds(0.0, 2.0)
    assert flat.status == FAIL
    assert "putih" in flat.remedy.lower()

    assert check_loadcell_responds(None, None).status == SKIP


# ----------------------------------------------------------------------- tombol


def test_check_button():
    assert check_button(True).status == PASS
    assert check_button(False).status == FAIL
    assert check_button(None).status == SKIP


def test_check_button_pin_conflict_catches_display_pins():
    conflict = check_button_pin_conflict(17)
    assert conflict.status == FAIL
    assert "TP_IRQ" in conflict.detail

    for spi_pin in (7, 8, 9, 10, 11, 24, 25):
        assert check_button_pin_conflict(spi_pin).status == FAIL

    assert check_button_pin_conflict(0).status == WARN
    assert check_button_pin_conflict(26).status == PASS
    assert check_button_pin_conflict(16).status == PASS


# ------------------------------------------------------------------------ kipas


def test_check_fan_cannot_be_proven_by_software():
    # Tanpa konfirmasi operator, status harus MANUAL - bukan PASS palsu.
    undecided = check_fan(45.0, None)
    assert undecided.status == MANUAL
    assert "45.0" in undecided.detail

    assert check_fan(45.0, True).status == PASS

    broken = check_fan(78.0, False)
    assert broken.status == FAIL
    assert "pin 4" in broken.remedy


# ---------------------------------------------------------------------- laporan


def _report(*statuses):
    rep = SanityReport()
    for i, st in enumerate(statuses):
        rep.add(CheckResult(f"Komponen{i}", f"pin{i}", st, "detail", "perbaikan"))
    return rep


def test_report_exit_code_and_verdict():
    clean = _report(PASS, PASS)
    assert clean.exit_code == 0
    assert clean.verdict == "SEMUA JALUR TERVERIFIKASI"

    warned = _report(PASS, WARN)
    assert warned.exit_code == 0
    assert "PERINGATAN" in warned.verdict

    broken = _report(PASS, FAIL, WARN)
    assert broken.exit_code == 1
    assert broken.verdict == "ADA KABEL/PIN BERMASALAH"
    assert len(broken.failures) == 1


def test_report_manual_status_does_not_fail_the_run():
    # Kipas yang belum dikonfirmasi tidak boleh menggagalkan seluruh pengecekan.
    rep = _report(PASS, MANUAL)
    assert rep.exit_code == 0


def test_report_tallies_count_each_status():
    rep = _report(PASS, PASS, FAIL, SKIP)
    assert rep.tallies[PASS] == 2
    assert rep.tallies[FAIL] == 1
    assert rep.tallies[SKIP] == 1
    assert WARN not in rep.tallies


def test_format_report_lists_remedies_for_problems_only():
    rep = SanityReport()
    rep.add(CheckResult("Kamera", "CSI", PASS, "oke", "jangan tampil"))
    rep.add(CheckResult("HX711", "pin 29", FAIL, "beku", "cek kabel DT"))

    text = format_report(rep)

    assert "Tindakan yang disarankan" in text
    assert "cek kabel DT" in text
    assert "jangan tampil" not in text


def test_physical_pin_mapping_matches_the_40_pin_header():
    from nutriscan.core.sanity import physical_pin

    assert physical_pin(17) == "pin 11"   # TP_IRQ display
    assert physical_pin(26) == "pin 37"   # tombol yang disarankan
    assert physical_pin(5) == "pin 29"    # HX711 DT
    assert physical_pin(6) == "pin 31"    # HX711 SCK
    assert physical_pin(999) == "pin ?"


def test_check_button_reports_the_real_physical_pin():
    # GPIO17 ada di pin 11, bukan pin 37 - label tidak boleh salah menuntun operator.
    assert "pin 11" in check_button(False, 17).pins
    assert "pin 37" in check_button(False, 26).pins
    assert "pin 11" in check_button(False, 17).remedy


def test_format_report_keeps_columns_aligned_with_manual_status():
    rep = SanityReport()
    rep.add(CheckResult("A", "p1", PASS, "d"))
    rep.add(CheckResult("B", "p2", MANUAL, "d"))

    rows = [ln for ln in format_report(rep).splitlines() if ln.startswith("[")]

    assert len({ln.index("]") for ln in rows}) == 1


def test_check_desktop_session_covers_x_wayland_and_none():
    from nutriscan.core.sanity import check_desktop_session

    assert check_desktop_session([":0"], []).status == PASS

    # Wayland saja bukan kegagalan kabel, tapi UI tetap tidak muncul tanpa XWayland.
    only_wayland = check_desktop_session([], ["wayland-0"])
    assert only_wayland.status == WARN
    assert "XWayland" in only_wayland.detail

    nothing = check_desktop_session([], [])
    assert nothing.status == WARN
    assert "tidak akan tampil" in nothing.detail


def test_desktop_session_never_fails_the_wiring_check():
    # Tidak adanya desktop bukan masalah perkabelan, jadi exit code harus tetap 0.
    from nutriscan.core.sanity import SanityReport, check_desktop_session

    rep = SanityReport()
    rep.add(check_desktop_session([], []))

    assert rep.exit_code == 0


def test_check_kms_overlay_detects_the_disabled_line():
    from nutriscan.core.sanity import check_kms_overlay

    # Persis kasus nyata: baris KMS dikomentari prosedur Waveshare, fbtft aktif.
    broken = check_kms_overlay(
        "dtparam=spi=on\n#dtoverlay=vc4-kms-v3d\ndtoverlay=waveshare35a\nmax_framebuffers=2\n"
    )
    assert broken.status == FAIL
    assert "VNC" in broken.detail or "desktop" in broken.detail
    assert "fbcp" in broken.remedy


def test_check_kms_overlay_passes_on_a_healthy_config():
    from nutriscan.core.sanity import check_kms_overlay

    assert check_kms_overlay("dtparam=spi=on\ndtoverlay=vc4-kms-v3d\n").status == PASS


def test_both_drivers_active_is_the_intended_setup():
    # Panel butuh fbtft untuk /dev/fb1; kamera & desktop butuh KMS. Keduanya benar.
    from nutriscan.core.sanity import check_kms_overlay

    both = check_kms_overlay("dtoverlay=vc4-kms-v3d\ndtoverlay=waveshare35a\n")
    assert both.status == PASS


def test_commented_duplicate_kms_line_is_ignored():
    # config.txt nyata sering menyisakan baris lama yang dikomentari skrip vendor.
    from nutriscan.core.sanity import check_kms_overlay

    real = check_kms_overlay(
        "#dtoverlay=vc4-kms-v3d\ndtoverlay=waveshare35a\n"
        "dtoverlay=vc4-kms-v3d\nmax_framebuffers=2\n"
    )
    assert real.status == PASS


def test_check_kms_overlay_skips_when_config_is_unreadable():
    from nutriscan.core.sanity import check_kms_overlay

    assert check_kms_overlay(None).status == SKIP


def test_display_check_names_the_missing_dtbo_file():
    # Penyebab tersering panel tidak muncul: berkas overlay belum disalin.
    result = check_display_framebuffer({"fb0": "vc4drmfb"}, overlay_installed=False)

    assert result.status == FAIL
    assert ".dtbo" in result.remedy


def test_display_check_does_not_blame_cables_when_no_fb_exists():
    # Tidak ada fb sama sekali: itu urusan driver, bukan kabel header.
    result = check_display_framebuffer({}, overlay_installed=None)

    assert result.status == FAIL
    assert "Bukan soal kabel" in result.remedy


def test_display_check_still_passes_with_the_panel_present():
    framebuffers = {"fb0": "fb_ili9486", "fb1": "vc4drmfb"}
    assert check_display_framebuffer(framebuffers, overlay_installed=True).status == PASS
