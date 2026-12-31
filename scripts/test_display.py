"""Show the NutriScan operator UI on the 3.5 inch SPI panel, without any hardware.

Berjalan melalui setiap state (IDLE, STABILIZING, PROCESSING, SENDING, COOLDOWN)
dengan data contoh, sehingga layar dapat diverifikasi tanpa load cell atau kamera.
"""

from __future__ import annotations

import argparse
import itertools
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
    reexec_with_arm_guards_if_needed(enable_gui=True)

apply_arm_runtime_guards(enable_gui=True)

from nutriscan.core.config import load_config  # noqa: E402
from nutriscan.core.hold import (  # noqa: E402
    add_hold_arguments,
    display_hint,
    format_summary_banner,
    gui_display_available,
    run_with_hold,
)
from nutriscan.core.logger import configure_logging  # noqa: E402
from nutriscan.core.state_machine import ScanState, StateSnapshot  # noqa: E402
from nutriscan.ui.display import (  # noqa: E402
    LocalDisplay,
    PreviewFrame,
    build_display_frame,
)

DEMO_PAYLOAD = {
    "jumlah_deteksi": 3,
    "komponen": {
        "Nasi": {"proporsi": 0.50, "estimasi_gram": 175.9},
        "Ayam Goreng": {"proporsi": 0.30, "estimasi_gram": 105.6},
        "Sawi": {"proporsi": 0.20, "estimasi_gram": 70.4},
    },
    "total_gizi": {"energi_kcal": 635.18},
}


def demo_snapshots() -> list[tuple[str, StateSnapshot]]:
    """One representative snapshot per state, plus the error screen."""
    return [
        ("IDLE kosong", StateSnapshot(ScanState.IDLE, 0.0, None, 0.0, None, False, None)),
        ("STABILIZING", StateSnapshot(ScanState.STABILIZING, 348.2, None, 0.8, None, False, None)),
        ("PROCESSING", StateSnapshot(ScanState.PROCESSING, 351.9, 351.9, 0.0, None, False, None)),
        ("SENDING", StateSnapshot(ScanState.SENDING, 351.9, 351.9, 0.0, DEMO_PAYLOAD, False, None)),
        (
            "COOLDOWN",
            StateSnapshot(ScanState.COOLDOWN, 351.9, 351.9, 0.0, DEMO_PAYLOAD, False, None),
        ),
        (
            "COOLDOWN + oklusi",
            StateSnapshot(ScanState.COOLDOWN, 351.9, 351.9, 0.0, DEMO_PAYLOAD, True, None),
        ),
        (
            "IDLE dgn hasil",
            StateSnapshot(ScanState.IDLE, 0.0, None, 0.0, DEMO_PAYLOAD, False, None),
        ),
        (
            "ERROR",
            StateSnapshot(
                ScanState.IDLE, 0.0, None, 0.0, None, False,
                "Timeout menunggu HX711 DOUT menjadi LOW",
            ),
        ),
    ]


def demo_preview(tick: int) -> PreviewFrame:
    """A synthetic 640x480 BGR frame that visibly moves, so a stuck screen shows."""
    import numpy as np

    h, w = 480, 640
    frame = np.zeros((h, w, 3), dtype=np.uint8)
    frame[:, :] = (40, 50, 60)
    frame[int(h * 0.15) : int(h * 0.55), int(w * 0.10) : int(w * 0.50)] = (235, 235, 235)
    frame[int(h * 0.15) : int(h * 0.55), int(w * 0.55) : int(w * 0.90)] = (60, 120, 190)
    frame[int(h * 0.60) : int(h * 0.88), int(w * 0.25) : int(w * 0.75)] = (70, 175, 80)
    # Penanda bergerak: kalau ini diam, layar tidak sedang di-refresh.
    x = int((tick * 17) % (w - 40))
    frame[h - 36 : h - 12, x : x + 40] = (0, 215, 255)
    return PreviewFrame(image_bgr=frame, label="DEMO", age_s=0.1, source="sintetis")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Tes tampilan layar 3.5 inci NutriScan")
    parser.add_argument("--config", default=None, help="Path file JSON konfigurasi")
    parser.add_argument(
        "--seconds", type=float, default=2.5, help="Lama tiap state ditampilkan (default: 2.5)"
    )
    parser.add_argument(
        "--loop", action="store_true", help="Ulangi siklus terus sampai jendela ditutup"
    )
    parser.add_argument(
        "--windowed", action="store_true", help="Jangan fullscreen (untuk mencoba di laptop)"
    )
    parser.add_argument(
        "--backend",
        choices=("auto", "framebuffer", "tk"),
        default=None,
        help="Paksa backend render (default: ikut display.backend di config)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Tampilkan tata letak mode debug (jendela kamera + baris diagnostik)",
    )
    parser.add_argument(
        "--text-only", action="store_true", help="Cetak isi tiap layar ke terminal, tanpa jendela"
    )
    add_hold_arguments(parser)
    return parser.parse_args(argv)


def _print_frame(name: str, frame) -> None:
    print(f"\n--- {name} ---")
    print(f"  [{frame.state_label}]  {frame.weight_text}")
    print(f"  {frame.headline}")
    for line in frame.lines:
        print(f"    {line}")
    for note in frame.debug_lines:
        print(f"  . {note}")
    print(f"  {frame.footer}")


def run_display_demo(args, output_fn=print) -> int:
    cfg = load_config(args.config, allow_example_fallback=True)
    scenes = demo_snapshots()

    def compose(snap, tick: int = 0):
        return build_display_frame(
            snap,
            cfg.device.id,
            cfg.loadcell.trigger_threshold_g,
            debug=args.debug,
            preview=demo_preview(tick) if args.debug else None,
            debug_notes=("AI 412 ms (infer 355)  model=demo",) if args.debug else (),
        )

    backend = args.backend or cfg.display.backend
    # Framebuffer tidak butuh desktop, jadi hanya backend Tk yang perlu DISPLAY.
    needs_desktop = backend == "tk"
    if args.text_only or (needs_desktop and not gui_display_available()):
        if not args.text_only:
            output_fn("[INFO] DISPLAY/WAYLAND_DISPLAY tidak terdeteksi; mencetak ke terminal.")
            output_fn(f"       {display_hint()}")
        for name, snap in scenes:
            _print_frame(name, compose(snap))
        output_fn(
            format_summary_banner(
                "RINGKASAN LAYAR", {"layar diuji": len(scenes)}, "MODE TEKS (tanpa jendela)"
            )
        )
        if not args.text_only:
            output_fn(f"\n{display_hint()}")
        return 0

    driver = LocalDisplay(
        snapshot_fn=lambda: scenes[0][1],
        backend=backend,
        width=cfg.display.width,
        height=cfg.display.height,
        fullscreen=not args.windowed,
    )
    try:
        # Sengaja memakai pemilihan backend yang sama dengan aplikasi.
        renderer = driver._make_renderer()
    except Exception as exc:
        output_fn(f"\n[ERROR] Tidak dapat membuka layar (backend={backend}): {exc}")
        output_fn(f"  {display_hint()}")
        output_fn("  Untuk panel SPI tanpa desktop: --backend framebuffer "
                  "(perlu keanggotaan grup 'video').")
        return 1

    output_fn(f"Backend aktif: {type(renderer).__name__}")
    output_fn(f"Menampilkan {len(scenes)} layar. Tekan Ctrl+C untuk berhenti.")
    shown = 0
    try:
        sequence = itertools.cycle(scenes) if args.loop else iter(scenes)
        for name, snap in sequence:
            if renderer.closed:
                break
            frame = compose(snap)
            renderer.draw(frame)
            output_fn(f"  [{frame.state_label:<10}] {name}")
            shown += 1
            deadline = time.monotonic() + args.seconds
            tick = 0
            while time.monotonic() < deadline and not renderer.closed:
                tick += 1
                # Mode debug menggambar ulang previewnya supaya penanda bergerak.
                renderer.draw(compose(snap, tick) if args.debug else frame)
                time.sleep(0.05)
    except KeyboardInterrupt:
        output_fn("\nDihentikan oleh pengguna.")
    finally:
        renderer.close()

    output_fn(
        format_summary_banner(
            "RINGKASAN LAYAR",
            {"layar ditampilkan": shown},
            f"backend {type(renderer).__name__}",
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging(level="WARNING", enable_file=False)
    return run_with_hold(lambda: run_display_demo(args), hold=args.hold)


if __name__ == "__main__":
    sys.exit(main())
