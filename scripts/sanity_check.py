"""End-to-end hardware sanity check: verifies every pin/cable NutriScan depends on.

Menjalankan pemeriksaan per komponen (catu daya, display SPI, touch XPT2046, Camera
Module 3, HX711 + load cell, tombol fisik, kipas) lalu menahan hasilnya di layar sampai
operator menutup. Semua logika penilaian ada di ``nutriscan.core.sanity``; berkas ini
hanya melakukan probe hardware nyata.
"""

from __future__ import annotations

import argparse
import contextlib
import subprocess
import sys
import time
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC_DIR = _PROJECT_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from nutriscan.core.runtime_env import (  # noqa: E402
    apply_arm_runtime_guards,
    reexec_with_arm_guards_if_needed,
)

if __name__ == "__main__":
    reexec_with_arm_guards_if_needed(enable_gui=False)

apply_arm_runtime_guards(enable_gui=False)

from nutriscan.core.config import load_config, with_mock_overrides  # noqa: E402
from nutriscan.core.hold import (  # noqa: E402
    add_hold_arguments,
    display_hint,
    format_summary_banner,
    run_with_hold,
    running_wayland_displays,
    running_x_displays,
)
from nutriscan.core.logger import configure_logging  # noqa: E402
from nutriscan.core.sanity import (  # noqa: E402
    UNVERIFIABLE,
    SanityReport,
    check_button,
    check_button_pin_conflict,
    check_camera_detected,
    check_camera_frame,
    check_desktop_session,
    check_display_framebuffer,
    check_fan,
    check_hx711_link,
    check_hx711_not_stuck,
    check_kms_overlay,
    check_loadcell_bridge,
    check_loadcell_responds,
    check_power,
    check_spi_bus,
    check_touch_controller,
    format_report,
)

# ----------------------------------------------------------------- probe sistem


def probe_throttled() -> str | None:
    try:
        out = subprocess.run(
            ["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=5, check=False
        )
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def probe_cpu_temp() -> float | None:
    try:
        raw = Path("/sys/class/thermal/thermal_zone0/temp").read_text(encoding="utf-8")
        return int(raw.strip()) / 1000.0
    except (OSError, ValueError):
        return None


def probe_spidev_present() -> bool:
    return any(Path(f"/dev/spidev0.{n}").exists() for n in (0, 1))


def probe_framebuffers() -> dict[str, str]:
    """Map each framebuffer to its driver name, e.g. {'fb0': 'fb_ili9486'}."""
    found: dict[str, str] = {}
    base = Path("/sys/class/graphics")
    if not base.is_dir():
        return found
    for entry in base.iterdir():
        if not (entry.name.startswith("fb") and entry.name[2:].isdigit()):
            continue
        try:
            found[entry.name] = (entry / "name").read_text(encoding="utf-8").strip()
        except OSError:
            found[entry.name] = "?"
    return found


def probe_boot_config() -> str | None:
    for candidate in ("/boot/firmware/config.txt", "/boot/config.txt"):
        try:
            return Path(candidate).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    return None


def probe_panel_overlay_installed() -> bool | None:
    """True/False when a panel .dtbo is present; None when /boot/overlays is unreadable."""
    for base in ("/boot/firmware/overlays", "/boot/overlays"):
        folder = Path(base)
        if not folder.is_dir():
            continue
        return any(
            f.name.startswith(("waveshare3", "tft")) and f.suffix == ".dtbo"
            for f in folder.iterdir()
        )
    return None


def probe_input_devices() -> str | None:
    try:
        return Path("/proc/bus/input/devices").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


# ----------------------------------------------------------------- probe kamera


def probe_camera(cfg) -> tuple[int | None, float | None, str | None]:
    """Return (jumlah kamera, stddev piksel frame, pesan error)."""
    try:
        from picamera2 import Picamera2
    except Exception:
        return None, None, None

    try:
        infos = Picamera2.global_camera_info()
    except Exception as exc:
        return None, None, str(exc)

    count = len(infos or [])
    if count == 0:
        return 0, None, None

    stddev = None
    try:
        import numpy as np

        from nutriscan.hardware.camera import CameraManager

        with CameraManager(cfg.camera) as cam:
            frame = cam.capture_frame()
            stddev = float(np.asarray(frame, dtype="float32").std())
    except Exception as exc:
        return count, None, f"frame gagal diambil: {exc}"
    return count, stddev, None


# -------------------------------------------------------------- probe load cell


def probe_hx711(cfg, samples: int) -> tuple[list[float] | None, str | None, object]:
    """Return (daftar raw, pesan error, objek LoadCell terbuka atau None)."""
    from nutriscan.hardware.loadcell import LoadCell, LoadCellError

    scale = LoadCell(cfg.loadcell, cfg.hardware, environment=cfg.environment)
    try:
        scale.init_loadcell()
    except LoadCellError as exc:
        return None, str(exc), None

    raws: list[float] = []
    try:
        for _ in range(samples):
            # read_raw_average(1) = satu pembacaan mentah tanpa rerata, sehingga
            # dithering bit rendah HX711 tetap terlihat untuk deteksi DT beku.
            raws.append(float(scale.read_raw_average(1)))
            time.sleep(0.05)
    except LoadCellError as exc:
        scale.close()
        return (raws or None), str(exc), None
    return raws, None, scale


def probe_load_response(scale, input_fn, output_fn, min_delta_g: float):
    """Ask the operator to press the plate, proving the A+/A- signal pair really works."""
    try:
        baseline = float(scale.read_weight())
    except Exception as exc:
        output_fn(f"  Gagal membaca berat dasar: {exc}")
        return None, None

    output_fn(f"  Berat saat kosong: {baseline:.1f} g")
    input_fn(f"  Letakkan beban (min ~{min_delta_g:.0f} g) di atas load cell, lalu tekan ENTER...")
    try:
        loaded = float(scale.read_weight())
    except Exception as exc:
        output_fn(f"  Gagal membaca berat berbeban: {exc}")
        return baseline, None
    output_fn(f"  Berat saat berbeban: {loaded:.1f} g")
    return baseline, loaded


# ---------------------------------------------------------------- probe tombol


def probe_button(pin_bcm: int, timeout_s: float, output_fn) -> bool | None:
    try:
        from gpiozero import Button
    except Exception as exc:
        output_fn(f"  gpiozero tidak tersedia ({exc}); uji tombol dilewati.")
        return None

    try:
        button = Button(pin_bcm, pull_up=True, bounce_time=0.05)
    except Exception as exc:
        output_fn(f"  Gagal membuka GPIO{pin_bcm} ({exc}); uji tombol dilewati.")
        return None

    try:
        output_fn(f"  Tekan tombol fisik sekarang (batas {timeout_s:.0f} detik)...")
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if button.is_pressed:
                return True
            time.sleep(0.05)
        return False
    finally:
        with contextlib.suppress(Exception):
            button.close()


def ask_yes_no(prompt: str, input_fn) -> bool | None:
    answer = input_fn(prompt).strip().lower()
    if answer in ("y", "ya", "yes"):
        return True
    if answer in ("n", "no", "tidak"):
        return False
    return None


# ------------------------------------------------------------------------- CLI


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sanity check setiap pin & kabel komponen NutriScan"
    )
    parser.add_argument("--config", default=None, help="Path file JSON konfigurasi")
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Lewati semua uji yang butuh operator (beban, tombol, konfirmasi kipas)",
    )
    parser.add_argument(
        "--samples", type=int, default=8, help="Jumlah pembacaan raw HX711 (default: 8)"
    )
    parser.add_argument(
        "--button-timeout",
        type=float,
        default=10.0,
        help="Batas waktu menunggu penekanan tombol, detik (default: 10)",
    )
    parser.add_argument(
        "--min-load-g",
        type=float,
        default=20.0,
        help="Perubahan berat minimum agar load cell dianggap responsif (default: 20 g)",
    )
    parser.add_argument(
        "--mock", action="store_true", help="Jalankan dengan simulator (tanpa hardware)"
    )
    add_hold_arguments(parser)
    return parser.parse_args(argv)


def run_sanity_check(args, output_fn=print, input_fn=input) -> SanityReport:
    """Probe every component in order and collect one verdict per pin group."""
    cfg = load_config(args.config, allow_example_fallback=True)
    if args.mock:
        cfg = with_mock_overrides(cfg)

    report = SanityReport()
    interactive = not args.auto

    output_fn("=== SANITY CHECK PIN & KABEL NUTRISCAN MBG ===\n")

    output_fn("[1/7] Catu daya...")
    report.add(check_power(probe_throttled()))

    output_fn("[2/7] Bus SPI0 (pin 19/21/23)...")
    report.add(check_spi_bus(probe_spidev_present()))

    output_fn("[3/7] Display 3.5 inci (pin 1-26)...")
    report.add(check_kms_overlay(probe_boot_config()))
    report.add(
        check_display_framebuffer(probe_framebuffers(), probe_panel_overlay_installed())
    )
    report.add(check_touch_controller(probe_input_devices()))
    report.add(
        check_desktop_session(running_x_displays(), running_wayland_displays(), display_hint())
    )

    output_fn("[4/7] Camera Module 3 (flex CSI)...")
    count, stddev, cam_err = probe_camera(cfg)
    report.add(check_camera_detected(count, cam_err))
    report.add(check_camera_frame(stddev))

    output_fn("[5/7] HX711 + load cell (pin 17/29/30/31)...")
    raws, hx_err, scale = probe_hx711(cfg, max(2, args.samples))
    report.add(check_hx711_link(raws, hx_err))
    report.add(check_hx711_not_stuck(raws))
    report.add(check_loadcell_bridge(raws))

    baseline = loaded = None
    if scale is not None and interactive:
        baseline, loaded = probe_load_response(scale, input_fn, output_fn, args.min_load_g)
    if scale is not None:
        with contextlib.suppress(Exception):
            scale.close()
    report.add(check_loadcell_responds(baseline, loaded, args.min_load_g))

    output_fn("[6/7] Tombol fisik...")
    pin_tombol = cfg.hardware.pin_tombol
    report.add(check_button_pin_conflict(pin_tombol))
    pressed = (
        probe_button(pin_tombol, args.button_timeout, output_fn)
        if (interactive and cfg.hardware.enable_physical_button)
        else None
    )
    report.add(check_button(pressed, pin_tombol))

    output_fn("[7/7] Kipas heatsink (pin 4/6)...")
    output_fn(f"  {UNVERIFIABLE}")
    temp = probe_cpu_temp()
    confirmed = (
        ask_yes_no("  Apakah kipas terlihat/terdengar berputar? [y/n]: ", input_fn)
        if interactive
        else None
    )
    report.add(check_fan(temp, confirmed))

    return report


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging(level="WARNING", enable_file=False)

    def once() -> int:
        report = run_sanity_check(args)
        print("\n" + format_report(report))
        print(format_summary_banner("RINGKASAN SANITY CHECK", report.tallies, report.verdict))
        return report.exit_code

    return run_with_hold(once, hold=args.hold)


if __name__ == "__main__":
    sys.exit(main())
