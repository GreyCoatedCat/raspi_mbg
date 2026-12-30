"""Quick camera + YOLO26n-seg NCNN test runner without Load Cell HX711/GPIO."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
import sys
import time

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC_DIR = _PROJECT_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from nutriscan.core.runtime_env import (  # noqa: E402
    apply_arm_runtime_guards,
    configure_opencv_threads,
    reexec_with_arm_guards_if_needed,
)

if __name__ == "__main__":
    # Jendela hasil kini dipakai pada mode 1-shot maupun --live, jadi guard GUI hanya
    # dimatikan bila operator memang meminta mode tanpa jendela.
    reexec_with_arm_guards_if_needed(
        enable_gui=("--no-gui" not in sys.argv and "--gui=none" not in sys.argv)
    )

import numpy as np  # noqa: E402

from nutriscan.ai.detector import NutriScanDetector  # noqa: E402
from nutriscan.core.app import format_analysis_report  # noqa: E402
from nutriscan.core.config import AppConfig, load_config  # noqa: E402
from nutriscan.core.hold import (  # noqa: E402
    ACTION_CLOSE,
    ACTION_REPEAT,
    add_hold_arguments,
    format_summary_banner,
    gui_display_available,
    run_with_hold,
)
from nutriscan.core.logger import configure_logging  # noqa: E402
from nutriscan.db.cloud_sync import save_frame_image  # noqa: E402
from nutriscan.hardware.camera import CameraManager  # noqa: E402

LIVE_TITLE = "NutriScan MBG - Live Camera AI Test (tekan q keluar)"
RESULT_TITLE = "NutriScan MBG - Hasil Segmentasi (q/Esc tutup, r ulangi)"


class TkPreviewWindow:
    """Zero-Qt live preview window using Python stdlib tkinter + binary PPM."""

    def __init__(self, title: str = LIVE_TITLE) -> None:
        import tkinter as tk

        self._tk = tk
        self._root = tk.Tk()
        self._root.title(title)
        self._closed = False
        self._action = ACTION_CLOSE
        self._photo = None
        self._label = tk.Label(self._root, bg="black")
        self._label.pack(fill="both", expand=True)
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._root.bind("<KeyPress-q>", lambda _e: self._on_close())
        self._root.bind("<KeyPress-Q>", lambda _e: self._on_close())
        self._root.bind("<Escape>", lambda _e: self._on_close())
        self._root.bind("<KeyPress-r>", lambda _e: self._on_repeat())
        self._root.bind("<KeyPress-R>", lambda _e: self._on_repeat())

    def _on_close(self) -> None:
        self._closed = True

    def _on_repeat(self) -> None:
        self._action = ACTION_REPEAT
        self._closed = True

    def show(self, frame_bgr: np.ndarray) -> bool:
        if self._closed:
            return False
        rgb = frame_bgr[:, :, ::-1]
        h, w = rgb.shape[:2]
        if w > 960:
            step = max(1, (w + 959) // 960)
            rgb = rgb[::step, ::step]
            h, w = rgb.shape[:2]
        ppm_data = f"P6 {w} {h} 255\n".encode("ascii") + np.ascontiguousarray(rgb, dtype=np.uint8).tobytes()
        photo = self._tk.PhotoImage(data=ppm_data, format="PPM")
        self._photo = photo
        self._label.configure(image=photo)
        self._root.update_idletasks()
        self._root.update()
        return not self._closed

    def wait_until_closed(self, frame_bgr: np.ndarray) -> str:
        """Hold a static result frame on screen until the operator closes or repeats it."""
        self._closed = False
        self._action = ACTION_CLOSE
        self.show(frame_bgr)
        try:
            while not self._closed:
                self._root.update_idletasks()
                self._root.update()
                time.sleep(0.03)
        except KeyboardInterrupt:
            self._action = ACTION_CLOSE
        except Exception:
            # Jendela dihancurkan window manager saat update() -> perlakukan sebagai ditutup.
            self._action = ACTION_CLOSE
        return self._action

    def close(self) -> None:
        self._closed = True
        try:
            self._root.destroy()
        except Exception:
            pass


class Cv2PreviewWindow:
    """Fallback OpenCV HighGUI preview window with single-thread guard."""

    def __init__(self, title: str = LIVE_TITLE) -> None:
        configure_opencv_threads()
        import cv2

        self._cv2 = cv2
        self._title = title

    def show(self, frame_bgr: np.ndarray) -> bool:
        self._cv2.imshow(self._title, frame_bgr)
        return (self._cv2.waitKey(1) & 0xFF) != ord("q")

    def wait_until_closed(self, frame_bgr: np.ndarray) -> str:
        """Hold a static result frame on screen until q/Esc (close) or r (repeat)."""
        self._cv2.imshow(self._title, frame_bgr)
        while True:
            key = self._cv2.waitKey(50) & 0xFF
            if key in (ord("r"), ord("R")):
                return ACTION_REPEAT
            if key in (ord("q"), ord("Q"), 27):
                return ACTION_CLOSE
            try:
                if self._cv2.getWindowProperty(self._title, self._cv2.WND_PROP_VISIBLE) < 1:
                    return ACTION_CLOSE
            except Exception:
                return ACTION_CLOSE

    def close(self) -> None:
        try:
            self._cv2.destroyAllWindows()
        except Exception:
            pass


def _create_preview_window(gui_mode: str, title: str = LIVE_TITLE):
    if gui_mode == "none":
        return None
    if not gui_display_available():
        print("[INFO] DISPLAY/WAYLAND_DISPLAY tidak terdeteksi; hasil ditahan di terminal saja.")
        return None
    if gui_mode in ("auto", "tk"):
        try:
            return TkPreviewWindow(title)
        except Exception as exc:
            if gui_mode == "tk":
                print(f"[INFO] Preview Tkinter tidak tersedia ({exc}); lanjut mode terminal.")
                return None
    if gui_mode in ("auto", "cv2"):
        try:
            return Cv2PreviewWindow(title)
        except Exception as exc:
            print(f"[INFO] Preview OpenCV tidak tersedia ({exc}); lanjut mode terminal.")
    return None


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Tes langsung Kamera + Model AI NCNN NutriScan tanpa Load Cell"
    )
    parser.add_argument("--config", default=None, help="Path file JSON konfigurasi")
    parser.add_argument(
        "--backend",
        choices=("auto", "picamera2", "opencv"),
        default=None,
        help="Paksa backend kamera tertentu (default: sesuai config)",
    )
    parser.add_argument(
        "--camera-id",
        type=int,
        default=None,
        help="Index USB webcam untuk OpenCV (misal 0 atau 2)",
    )
    parser.add_argument(
        "--variant",
        choices=("640", "416"),
        default=None,
        help="Pilih varian model NCNN (640 atau 416)",
    )
    parser.add_argument(
        "--weight",
        type=float,
        default=350.0,
        help="Berat simulasi dalam gram untuk kalkulasi gizi (default: 350.0)",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Mode live preview kamera + deteksi AI berulang (tekan 'q' atau Ctrl+C untuk keluar)",
    )
    parser.add_argument(
        "--gui",
        choices=("auto", "tk", "cv2", "none"),
        default="auto",
        help="Backend jendela preview/hasil (default: auto, prioritas Tkinter bebas Qt5)",
    )
    parser.add_argument(
        "--no-gui",
        action="store_true",
        help="Jangan buka jendela sama sekali (tahan hasil di terminal saja)",
    )
    parser.add_argument(
        "--output",
        default="data/captures/test_camera_ai.jpg",
        help="Lokasi simpan gambar hasil segmentasi (mode 1-shot)",
    )
    add_hold_arguments(parser)
    return parser.parse_args(argv)


def _apply_cli_overrides(cfg: AppConfig, args: argparse.Namespace) -> AppConfig:
    cam_cfg = cfg.camera
    if args.backend is not None:
        cam_cfg = replace(cam_cfg, backend=args.backend)
    if args.camera_id is not None:
        cam_cfg = replace(cam_cfg, camera_ids=(args.camera_id,))

    model_cfg = replace(cfg.model, mock_mode=False)
    if args.variant is not None:
        imgsz = int(args.variant)
        model_cfg = replace(
            model_cfg,
            variant=args.variant,
            imgsz=imgsz,
            path=(cfg.project_root / "models" / f"best_{args.variant}_ncnn_model").resolve(),
        )

    return replace(cfg, camera=cam_cfg, model=model_cfg)


def _single_shot_once(cfg, cam, detector, args) -> tuple[int, np.ndarray]:
    """Capture one frame, print its report, and return (exit_code, frame_to_display)."""
    frame = cam.capture_frame()
    analysis, annotated = detector.analyze(frame, weight_total_g=args.weight)

    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = cfg.project_root / out_path
    saved = save_frame_image(annotated if annotated is not None else frame, out_path)

    print("\n" + format_analysis_report(analysis))
    print(f"\nGambar hasil segmentasi disimpan di: {saved}")
    print(
        format_summary_banner(
            "RINGKASAN KAMERA + AI",
            {"deteksi": analysis.detection_count},
            (
                f"ADA MAKANAN TERDETEKSI ({cam.active_backend_name})"
                if analysis.detection_count
                else f"TIDAK ADA DETEKSI ({cam.active_backend_name})"
            ),
        )
    )
    return 0, (annotated if annotated is not None else frame)


def _run_live(cfg, cam, detector, args, gui_mode: str) -> int:
    """Stream camera + AI until the operator stops, then summarise the session."""
    preview = _create_preview_window(gui_mode, LIVE_TITLE)
    print("Mode --live aktif. Tekan 'q' di jendela kamera atau Ctrl+C di terminal untuk berhenti.")

    frames = 0
    fps_total = 0.0
    last_detections = 0
    try:
        while True:
            t0 = time.perf_counter()
            frame = cam.capture_frame()
            analysis, annotated = detector.analyze(frame, weight_total_g=args.weight)
            fps = 1.0 / max(1e-6, time.perf_counter() - t0)

            frames += 1
            fps_total += fps
            last_detections = analysis.detection_count

            print(f"\n[FPS: {fps:.2f}] Deteksi: {analysis.detection_count}")
            print(format_analysis_report(analysis))

            if preview is not None:
                display = annotated if annotated is not None else frame
                if not preview.show(display):
                    break
    except KeyboardInterrupt:
        print("\nDihentikan oleh pengguna.")
    finally:
        if preview is not None:
            preview.close()

    avg_fps = (fps_total / frames) if frames else 0.0
    print(
        format_summary_banner(
            "RINGKASAN SESI LIVE",
            {"frame": frames, "deteksi terakhir": last_detections},
            f"rata-rata {avg_fps:.2f} FPS ({cam.active_backend_name})",
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    gui_mode = "none" if args.no_gui else args.gui
    apply_arm_runtime_guards(enable_gui=(gui_mode != "none"))
    configure_logging(level="INFO", enable_file=False)

    cfg = _apply_cli_overrides(load_config(args.config, allow_example_fallback=True), args)
    detector = NutriScanDetector(cfg.model)
    detector.load_model()

    with CameraManager(cfg.camera) as cam:
        print(f"Kamera aktif: {cam.active_backend_name}")

        if args.live:
            return run_with_hold(
                lambda: _run_live(cfg, cam, detector, args, gui_mode),
                hold=args.hold,
            )

        if not args.hold:
            return _single_shot_once(cfg, cam, detector, args)[0]

        # Jendela hasil dibuat SEKALI sebelum pengambilan gambar, lalu dipakai ulang tiap
        # pengulangan, supaya satu penekanan 'r' tidak pernah memicu dua kali capture.
        window = _create_preview_window(gui_mode, RESULT_TITLE)
        if window is None:
            # Tanpa DISPLAY (SSH murni) atau --no-gui: pakai penahan terminal bersama.
            return run_with_hold(
                lambda: _single_shot_once(cfg, cam, detector, args)[0],
                hold=True,
            )

        try:
            while True:
                exit_code, display = _single_shot_once(cfg, cam, detector, args)
                print("\nJendela hasil terbuka. Tekan 'q'/Esc atau tutup jendela; 'r' ambil ulang.")
                if window.wait_until_closed(display) != ACTION_REPEAT:
                    return exit_code
                print("\n--- Mengambil ulang gambar ---\n")
        finally:
            window.close()


if __name__ == "__main__":
    sys.exit(main())
