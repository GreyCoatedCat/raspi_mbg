"""Environment, dependency, model, and config readiness checker for NutriScan."""

from __future__ import annotations

import argparse
import importlib
from pathlib import Path
import platform
import sys

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC_DIR = _PROJECT_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from nutriscan.core.hold import (  # noqa: E402
    add_hold_arguments,
    format_summary_banner,
    run_with_hold,
)

STATUS_OK = "OK"
STATUS_MISS = "MISS"
STATUS_WARN = "WARN"

CORE_PACKAGES: tuple[tuple[str, str], ...] = (
    ("numpy", "numpy"),
    ("PIL", "Pillow"),
    ("yaml", "PyYAML"),
    ("requests", "requests"),
)

OPTIONAL_PACKAGES: tuple[tuple[str, str], ...] = (
    ("cv2", "opencv / cv2"),
    ("tkinter", "tkinter (Live preview GUI)"),
    ("picamera2", "picamera2 (Pi Camera CSI)"),
    ("adafruit_hx711", "adafruit-circuitpython-hx711"),
    ("lgpio", "lgpio (Bookworm GPIO)"),
    ("gpiozero", "gpiozero (Tombol fisik)"),
    ("flask", "Flask (Web Dashboard)"),
    ("paho.mqtt.client", "paho-mqtt"),
    ("supabase", "supabase"),
)


def _probe_module(name: str, label: str, required: bool) -> tuple[str, str]:
    """Import a module and return its (status, human readable line) without raising."""
    try:
        importlib.import_module(name)
        return STATUS_OK, f"Python package: {label}"
    except Exception as exc:
        status = STATUS_MISS if required else STATUS_WARN
        return status, f"Python package: {label} ({exc})"


def _required_asset_paths() -> list[Path]:
    return [
        _PROJECT_ROOT / "models" / "best_640_ncnn_model" / "model.ncnn.bin",
        _PROJECT_ROOT / "models" / "best_640_ncnn_model" / "model.ncnn.param",
        _PROJECT_ROOT / "models" / "best_416_ncnn_model" / "model.ncnn.bin",
        _PROJECT_ROOT / "models" / "best_416_ncnn_model" / "model.ncnn.param",
        _PROJECT_ROOT / "data" / "classes_nutritions.csv",
        _PROJECT_ROOT / "data" / "config.example.json",
    ]


def run_environment_check(output_fn=print) -> tuple[int, dict[str, int], bool]:
    """Run every readiness probe, returning (exit_code, tallies, required_ok)."""
    importlib.invalidate_caches()

    results: list[tuple[str, str]] = []
    required_ok = True

    output_fn(f"=== NutriScan Environment Check ({platform.system()} / {platform.machine()}) ===")
    output_fn(f"Python: {sys.version.split()[0]}")

    for mod, label in CORE_PACKAGES:
        status, text = _probe_module(mod, label, required=True)
        results.append((status, text))
        required_ok = required_ok and status == STATUS_OK
        output_fn(f"[{status:<4}] {text}")

    ncnn_status, ncnn_text = _probe_module("ncnn", "ncnn (Native NCNN runtime)", required=True)
    results.append((ncnn_status, ncnn_text))
    output_fn(f"[{ncnn_status:<4}] {ncnn_text}")
    if ncnn_status != STATUS_OK:
        required_ok = False
        fb_status, fb_text = _probe_module(
            "ultralytics", "ultralytics (fallback opsional)", required=False
        )
        results.append((fb_status, fb_text))
        output_fn(f"[{fb_status:<4}] {fb_text}")

    output_fn("\n=== Paket Opsional / Hardware ===")
    for mod, label in OPTIONAL_PACKAGES:
        status, text = _probe_module(mod, label, required=False)
        results.append((status, text))
        output_fn(f"[{status:<4}] {text}")

    output_fn("\n=== Aset Model & Data ===")
    for path in _required_asset_paths():
        exists = path.is_file()
        status = STATUS_OK if exists else STATUS_MISS
        text = str(path.relative_to(_PROJECT_ROOT))
        results.append((status, text))
        required_ok = required_ok and exists
        output_fn(f"[{status:<4}] {text}")

    prod_cfg = _PROJECT_ROOT / "data" / "config.json"
    cfg_exists = prod_cfg.is_file()
    cfg_status = STATUS_OK if cfg_exists else STATUS_WARN
    cfg_text = (
        "data/config.json (ditemukan)"
        if cfg_exists
        else "data/config.json (belum dibuat; salin dari data/config.example.json)"
    )
    results.append((cfg_status, cfg_text))
    output_fn(f"[{cfg_status:<4}] {cfg_text}")

    tallies = {
        STATUS_OK: sum(1 for status, _ in results if status == STATUS_OK),
        STATUS_MISS: sum(1 for status, _ in results if status == STATUS_MISS),
        STATUS_WARN: sum(1 for status, _ in results if status == STATUS_WARN),
    }

    failing = [text for status, text in results if status == STATUS_MISS]
    if failing:
        output_fn("\n--- Wajib diperbaiki sebelum produksi ---")
        for text in failing:
            output_fn(f"  - {text}")

    verdict = "SIAP DIJALANKAN" if required_ok else "BELUM SIAP PRODUKSI"
    output_fn(format_summary_banner("RINGKASAN", tallies, verdict))

    return (0 if required_ok else 1), tallies, required_ok


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Cek kesiapan paket Python, model NCNN, dan konfigurasi NutriScan"
    )
    add_hold_arguments(parser)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return run_with_hold(lambda: run_environment_check()[0], hold=args.hold)


if __name__ == "__main__":
    sys.exit(main())
