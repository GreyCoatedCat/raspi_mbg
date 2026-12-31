"""Local 3.5 inch display UI for NutriScan MBG.

Modul ini terbagi dua:

* **Komposisi (murni)** - :func:`build_display_frame` mengubah ``StateSnapshot``
  menjadi :class:`DisplayFrame`, yaitu teks siap gambar. Tidak menyentuh layar,
  sehingga seluruh aturan tampilannya dapat diuji tanpa Raspberry Pi.
* **Render** - :class:`TkDisplayRenderer` menggambar frame itu ke jendela Tk
  480x320, dan :class:`LocalDisplay` menjalankannya di thread tersendiri.

Layar tidak pernah boleh menjatuhkan aplikasi: bila Tk atau DISPLAY tidak
tersedia, :class:`LocalDisplay` hanya mencatat peringatan lalu diam.
"""

from __future__ import annotations

import contextlib
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from nutriscan.core.state_machine import ScanState, StateSnapshot

logger = logging.getLogger("nutriscan.ui")

PANEL_W, PANEL_H = 480, 320

# label, warna aksen (bar atas), warna teks di atas aksen
STATE_STYLE: dict[ScanState, tuple[str, str, str]] = {
    ScanState.IDLE: ("SIAP", "#334155", "#e2e8f0"),
    ScanState.STABILIZING: ("MENIMBANG", "#b45309", "#fff7ed"),
    ScanState.PROCESSING: ("MEMINDAI", "#1d4ed8", "#eff6ff"),
    ScanState.SENDING: ("MENGIRIM", "#6d28d9", "#f5f3ff"),
    ScanState.COOLDOWN: ("SELESAI", "#047857", "#ecfdf5"),
}
ERROR_STYLE = ("GAGAL", "#b91c1c", "#fef2f2")

MAX_LINES = 4


@dataclass(frozen=True)
class PreviewFrame:
    """One camera image offered to the debug screen, with its provenance."""

    image_bgr: Any = field(repr=False, compare=False)
    label: str = "LIVE"
    age_s: float | None = None
    source: str = ""


@dataclass(frozen=True)
class DisplayFrame:
    """Everything the renderer needs for one screen refresh."""

    state_label: str
    accent: str
    on_accent: str
    weight_text: str
    headline: str
    lines: tuple[str, ...] = ()
    footer: str = ""
    is_error: bool = False
    debug: bool = False
    debug_lines: tuple[str, ...] = ()
    preview_label: str = ""
    preview_note: str = ""
    # Array BGR kamera. Dikecualikan dari perbandingan: numpy tidak punya __eq__
    # bernilai bool, jadi DisplayFrame tetap bisa dibandingkan di dalam test.
    preview: Any = field(default=None, repr=False, compare=False)


def _fmt_weight(grams: float | None) -> str:
    if grams is None:
        return "--- g"
    if abs(grams) >= 1000:
        return f"{grams / 1000:.2f} kg"
    return f"{grams:.0f} g"


def _top_components(payload: dict[str, Any] | None, limit: int = MAX_LINES) -> list[str]:
    """Render the largest detected components as 'nama  45%  ~120 g' lines."""
    if not payload:
        return []
    komponen = payload.get("komponen")
    if not isinstance(komponen, dict) or not komponen:
        return []

    def _prop(item: tuple[str, Any]) -> float:
        data = item[1]
        return float(data.get("proporsi", 0.0)) if isinstance(data, dict) else 0.0

    rows: list[str] = []
    for name, data in sorted(komponen.items(), key=_prop, reverse=True)[:limit]:
        if not isinstance(data, dict):
            continue
        row = f"{name}  {float(data.get('proporsi', 0.0)) * 100:.0f}%"
        grams = data.get("estimasi_gram")
        if grams is not None:
            row += f"  ~{float(grams):.0f} g"
        rows.append(row)
    return rows


def _calories(payload: dict[str, Any] | None) -> str | None:
    if not payload:
        return None
    total = payload.get("total_gizi")
    if not isinstance(total, dict):
        return None
    kcal = total.get("energi_kcal")
    return None if kcal is None else f"{float(kcal):.0f} kkal"


def _frame_shape_text(image: Any) -> str:
    """Describe a camera frame as 'WxH' without importing numpy for a shape read."""
    shape = getattr(image, "shape", None)
    if not shape or len(shape) < 2:
        return "?"
    return f"{int(shape[1])}x{int(shape[0])}"


def debug_status_lines(
    snapshot: StateSnapshot,
    preview: PreviewFrame | None = None,
    notes: tuple[str, ...] = (),
) -> tuple[str, ...]:
    """Build the diagnostic strip shown under the camera window in debug mode."""
    locked = "-" if snapshot.locked_weight_g is None else f"{snapshot.locked_weight_g:.1f} g"
    lines = [
        f"state={snapshot.state.name}  berat={snapshot.current_weight_g:.1f} g  "
        f"kunci={locked}  stabil={snapshot.stable_elapsed_s:.1f}s"
    ]
    if preview is None:
        lines.append("kamera: belum ada frame")
    else:
        detail = f"kamera: {preview.label} {_frame_shape_text(preview.image_bgr)}"
        if preview.age_s is not None:
            detail += f"  usia {preview.age_s:.1f}s"
        if preview.source:
            detail += f"  [{preview.source}]"
        lines.append(detail)
    lines.extend(notes)
    return tuple(lines[:3])


def build_display_frame(
    snapshot: StateSnapshot,
    device_name: str = "NutriScan MBG",
    trigger_threshold_g: float = 30.0,
    *,
    debug: bool = False,
    preview: PreviewFrame | None = None,
    debug_notes: tuple[str, ...] = (),
    preview_note: str = "",
) -> DisplayFrame:
    """Turn one state snapshot into the text that belongs on the 3.5 inch panel.

    Dengan ``debug=True`` frame yang dihasilkan membawa gambar kamera terakhir
    beserta baris diagnostik; komposisi teksnya tetap sama, hanya tata letak
    penggambarnya yang berbeda.
    """
    def _with_debug(frame: DisplayFrame) -> DisplayFrame:
        if not debug:
            return frame
        return replace(
            frame,
            debug=True,
            debug_lines=debug_status_lines(snapshot, preview, debug_notes),
            preview=None if preview is None else preview.image_bgr,
            preview_label=preview.label if preview is not None else "",
            preview_note=preview_note,
        )

    if snapshot.last_error:
        label, accent, on_accent = ERROR_STYLE
        return _with_debug(DisplayFrame(
            state_label=label,
            accent=accent,
            on_accent=on_accent,
            weight_text=_fmt_weight(snapshot.current_weight_g),
            headline="Terjadi kesalahan",
            lines=(snapshot.last_error[:46],),
            footer=device_name,
            is_error=True,
        ))

    label, accent, on_accent = STATE_STYLE.get(snapshot.state, STATE_STYLE[ScanState.IDLE])
    weight = _fmt_weight(snapshot.current_weight_g)
    lines: list[str] = []
    footer = device_name

    if snapshot.state is ScanState.IDLE:
        headline = f"Letakkan nampan (min {trigger_threshold_g:.0f} g)"
        last = _top_components(snapshot.last_scan_payload, limit=2)
        if last:
            lines.append("Hasil terakhir:")
            lines.extend(last)
    elif snapshot.state is ScanState.STABILIZING:
        headline = f"Tahan, menstabilkan... {snapshot.stable_elapsed_s:.1f} s"
    elif snapshot.state is ScanState.PROCESSING:
        headline = "Menganalisis makanan..."
        lines.append(f"Berat terkunci: {_fmt_weight(snapshot.locked_weight_g)}")
    elif snapshot.state is ScanState.SENDING:
        headline = "Menyimpan & mengirim hasil..."
        lines.extend(_top_components(snapshot.last_scan_payload, limit=2))
    else:  # COOLDOWN
        payload = snapshot.last_scan_payload
        count = int(payload.get("jumlah_deteksi", 0)) if payload else 0
        headline = f"{count} komponen terdeteksi" if count else "Tidak ada makanan terdeteksi"
        lines.extend(_top_components(payload))
        kcal = _calories(payload)
        if kcal:
            footer = f"{device_name}  ·  Total {kcal}"
        weight = _fmt_weight(snapshot.locked_weight_g or snapshot.current_weight_g)

    # Peringatan oklusi menyangkut keakuratan hasil, jadi ia menyisihkan satu baris
    # komponen alih-alih ikut terpotong di akhir.
    if snapshot.has_occlusion:
        lines = lines[: MAX_LINES - 1]
        lines.append("! Piring tampak tertutup sebagian")

    return _with_debug(DisplayFrame(
        state_label=label,
        accent=accent,
        on_accent=on_accent,
        weight_text=weight,
        headline=headline,
        lines=tuple(lines[:MAX_LINES]),
        footer=footer,
    ))


class TkDisplayRenderer:
    """Zero-Qt fullscreen renderer for the 480x320 SPI panel."""

    def __init__(
        self, width: int = PANEL_W, height: int = PANEL_H, fullscreen: bool = True
    ) -> None:
        import tkinter as tk

        self._tk = tk
        self._root = tk.Tk()
        self._root.title("NutriScan MBG")
        self._root.configure(bg="#0f172a")
        self._root.geometry(f"{width}x{height}")
        if fullscreen:
            with contextlib.suppress(Exception):
                self._root.attributes("-fullscreen", True)
        self._root.config(cursor="none")
        self._closed = False
        self._root.protocol("WM_DELETE_WINDOW", self.close)
        self._root.bind("<Escape>", lambda _e: self.close())
        self._root.bind("<KeyPress-q>", lambda _e: self.close())

        self._w, self._h = width, height
        self._canvas = tk.Canvas(
            self._root, width=width, height=height, bg="#0f172a", highlightthickness=0
        )
        self._canvas.pack(fill="both", expand=True)
        self._photo: Any = None
        self._imagetk_warned = False

    @property
    def closed(self) -> bool:
        return self._closed

    def _draw_image(self, frame: DisplayFrame) -> bool:
        """Blit a painter-rendered image; False when ImageTk is unavailable."""
        try:
            from PIL import ImageTk

            from nutriscan.ui.painter import render_frame_image
        except ImportError as exc:
            if not self._imagetk_warned:
                logger.warning(
                    "Mode debug butuh Pillow + ImageTk (%s). Pasang "
                    "'sudo apt install python3-pil.imagetk', atau pakai backend framebuffer. "
                    "Sementara ini layar debug digambar tanpa gambar kamera.",
                    exc,
                )
                self._imagetk_warned = True
            return False

        img = render_frame_image(frame, self._w, self._h)
        # Referensi harus dipegang: Tk tidak memiliki PhotoImage-nya sendiri.
        self._photo = ImageTk.PhotoImage(img)
        self._canvas.delete("all")
        self._canvas.create_image(0, 0, anchor="nw", image=self._photo)
        self._root.update_idletasks()
        self._root.update()
        return True

    def draw(self, frame: DisplayFrame) -> None:
        """Repaint the whole panel; cheap enough at a few frames per second."""
        if self._closed:
            return
        if frame.debug and self._draw_image(frame):
            return
        c, w, h = self._canvas, self._w, self._h
        c.delete("all")

        head_h = int(h * 0.16)
        c.create_rectangle(0, 0, w, head_h, fill=frame.accent, outline="")
        c.create_text(
            16, head_h // 2, anchor="w", text=frame.state_label,
            fill=frame.on_accent, font=("DejaVu Sans", 20, "bold"),
        )

        c.create_text(
            w // 2, int(h * 0.38), text=frame.weight_text,
            fill="#f8fafc", font=("DejaVu Sans", 46, "bold"),
        )
        c.create_text(
            w // 2, int(h * 0.55), text=frame.headline,
            fill="#cbd5e1", font=("DejaVu Sans", 14),
        )

        y = int(h * 0.65)
        for line in frame.lines:
            c.create_text(
                18, y, anchor="w", text=line,
                fill="#fca5a5" if line.startswith("!") else "#e2e8f0",
                font=("DejaVu Sans", 12),
            )
            y += 20

        for note in frame.debug_lines:
            c.create_text(
                18, y, anchor="w", text=note, fill="#94a3b8", font=("DejaVu Sans", 9)
            )
            y += 16

        foot_h = int(h * 0.11)
        c.create_rectangle(0, h - foot_h, w, h, fill="#1e293b", outline="")
        c.create_text(
            16, h - foot_h // 2, anchor="w", text=frame.footer,
            fill="#94a3b8", font=("DejaVu Sans", 11),
        )

        self._root.update_idletasks()
        self._root.update()

    def close(self) -> None:
        self._closed = True
        with contextlib.suppress(Exception):
            self._root.destroy()


@dataclass
class LocalDisplay:
    """Background worker that keeps the SPI panel showing the current state."""

    snapshot_fn: Callable[[], StateSnapshot]
    device_name: str = "NutriScan MBG"
    backend: str = "auto"
    trigger_threshold_g: float = 30.0
    width: int = PANEL_W
    height: int = PANEL_H
    fullscreen: bool = True
    refresh_hz: float = 4.0
    debug: bool = False
    preview_fn: Callable[[], PreviewFrame | None] | None = None
    debug_notes_fn: Callable[[], tuple[str, ...]] | None = None
    renderer_factory: Callable[[], Any] | None = None
    sleeper: Callable[[float], None] = time.sleep

    _thread: threading.Thread | None = field(default=None, init=False, repr=False)
    _running: bool = field(default=False, init=False, repr=False)
    _renderer: Any | None = field(default=None, init=False, repr=False)

    def _make_framebuffer_renderer(self) -> Any:
        """Open the SPI panel directly; needs membership of the 'video' group."""
        from nutriscan.ui.framebuffer import FramebufferRenderer, discover_panel

        panel = discover_panel()
        if panel is None:
            raise RuntimeError(
                "tidak ada framebuffer fbtft (panel SPI) yang terdeteksi di /sys/class/graphics"
            )
        logger.info(
            "Panel SPI ditemukan di %s (%dx%d, %d bpp, driver %s)",
            panel.device, panel.width, panel.height, panel.bits_per_pixel, panel.driver,
        )
        return FramebufferRenderer(panel)

    def _make_renderer(self) -> Any:
        """Pick a renderer. 'auto' prefers the framebuffer: it needs no desktop."""
        if self.renderer_factory is not None:
            return self.renderer_factory()
        if self.backend == "framebuffer":
            return self._make_framebuffer_renderer()
        if self.backend == "tk":
            return TkDisplayRenderer(self.width, self.height, self.fullscreen)

        try:
            return self._make_framebuffer_renderer()
        except Exception as exc:
            logger.info("Backend framebuffer tidak dipakai (%s); mencoba Tk.", exc)
            return TkDisplayRenderer(self.width, self.height, self.fullscreen)

    def _collect_preview(self) -> tuple[PreviewFrame | None, str]:
        """Ask the app for a camera frame; a failure here must not stop the screen."""
        if self.preview_fn is None:
            return None, "tidak ada sumber kamera yang terpasang"
        try:
            preview = self.preview_fn()
        except Exception as exc:
            logger.debug("Preview kamera gagal diambil: %s", exc)
            return None, f"kamera gagal: {exc}"
        return preview, "" if preview is not None else "menunggu frame kamera..."

    def _collect_notes(self) -> tuple[str, ...]:
        if self.debug_notes_fn is None:
            return ()
        try:
            return tuple(self.debug_notes_fn())
        except Exception as exc:
            logger.debug("Catatan debug gagal diambil: %s", exc)
            return ()

    def render_once(self) -> DisplayFrame:
        """Compose and draw a single frame; returns what was drawn."""
        preview, note = self._collect_preview() if self.debug else (None, "")
        frame = build_display_frame(
            self.snapshot_fn(),
            self.device_name,
            self.trigger_threshold_g,
            debug=self.debug,
            preview=preview,
            debug_notes=self._collect_notes() if self.debug else (),
            preview_note=note,
        )
        if self._renderer is not None:
            self._renderer.draw(frame)
        return frame

    def _loop(self) -> None:
        try:
            self._renderer = self._make_renderer()
        except Exception as exc:
            from nutriscan.core.hold import display_hint

            logger.warning("Layar lokal tidak aktif (%s). %s", exc, display_hint())
            return

        interval = 1.0 / max(0.5, self.refresh_hz)
        logger.info(
            "Layar lokal aktif (%dx%d, %.1f Hz%s)",
            self.width, self.height, self.refresh_hz,
            ", MODE DEBUG dengan preview kamera" if self.debug else "",
        )
        while self._running and not getattr(self._renderer, "closed", False):
            try:
                self.render_once()
            except Exception as exc:
                logger.error("Gagal menggambar layar lokal: %s", exc)
                break
            self.sleeper(interval)

        with contextlib.suppress(Exception):
            self._renderer.close()
        self._renderer = None

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="DisplayThread", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
