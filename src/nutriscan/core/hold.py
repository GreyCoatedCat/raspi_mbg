"""Keep component check results on screen until the operator explicitly closes them.

Dipakai oleh seluruh skrip pengecekan komponen NutriScan (``scripts/check_env.py``,
``scripts/test_camera_ai.py``, ``scripts/test_loadcell.py``, ``scripts/calibrate_hx711.py``)
supaya hasil pengecekan tidak langsung hilang saat proses selesai, baik ketika dijalankan
dari terminal desktop Raspberry Pi melalui VNC maupun dari sesi SSH.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

ACTION_CLOSE = "close"
ACTION_REPEAT = "repeat"

CLOSE_KEYS = frozenset({"", "\r", "\n", "q", "Q", "\x1b"})
REPEAT_KEYS = frozenset({"r", "R"})

HOLD_PROMPT = "[ Tekan ENTER / 'q' untuk menutup  ·  'r' untuk ulangi pengecekan ]"
NON_TTY_NOTICE = "[INFO] Output bukan terminal interaktif; mode tahan hasil (--hold) dilewati."


def gui_display_available(env: dict[str, str] | None = None) -> bool:
    """Return True when an X11/Wayland desktop (misal sesi VNC Raspberry Pi) is reachable."""
    source = os.environ if env is None else env
    return bool(source.get("DISPLAY") or source.get("WAYLAND_DISPLAY"))


def running_x_displays(socket_dir: str = "/tmp/.X11-unix") -> list[str]:
    """List X displays that exist on this machine, e.g. ``[':0']``.

    Berguna saat shell SSH tidak punya DISPLAY padahal desktop (VNC) sedang jalan:
    soket X-nya tetap ada, jadi kita bisa menyarankan nomor yang benar.
    """
    try:
        names = [entry.name for entry in Path(socket_dir).iterdir()]
    except OSError:
        return []
    return sorted(f":{n[1:]}" for n in names if n.startswith("X") and n[1:].isdigit())


def running_wayland_displays(runtime_dir: str | None = None) -> list[str]:
    """List Wayland sockets for this user, e.g. ``['wayland-0']``.

    Raspberry Pi OS Bookworm memakai Wayland secara bawaan, jadi memeriksa
    /tmp/.X11-unix saja akan salah menyimpulkan 'tidak ada desktop'.
    """
    base = runtime_dir or os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    try:
        names = [entry.name for entry in Path(base).iterdir()]
    except OSError:
        return []
    return sorted(n for n in names if n.startswith("wayland-") and not n.endswith(".lock"))


def spi_panel_present(fb_path: str = "/dev/fb1") -> bool:
    """True when the display overlay has created the second framebuffer."""
    return Path(fb_path).exists()


def display_hint(env: dict[str, str] | None = None) -> str:
    """One actionable line telling the operator how to get a window on screen."""
    x_found = running_x_displays()
    wl_found = running_wayland_displays()
    panel = "" if spi_panel_present() else (
        " Catatan: /dev/fb1 belum ada, jadi overlay display juga belum dimuat "
        "(cek dtoverlay di /boot/firmware/config.txt)."
    )

    if x_found:
        return (
            f"Desktop X terdeteksi di {', '.join(x_found)} tetapi shell ini tidak "
            f"menyetelnya. Jalankan ulang dengan: DISPLAY={x_found[0]} <perintah>{panel}"
        )
    if wl_found:
        # Tk tidak bisa langsung ke Wayland; ia butuh XWayland yang menyediakan DISPLAY.
        return (
            f"Sesi Wayland terdeteksi ({', '.join(wl_found)}) tetapi tidak ada soket X. "
            "Tk memerlukan XWayland. Pasang dengan 'sudo apt install xwayland', atau "
            "jalankan dari terminal di dalam desktop itu." + panel
        )
    return (
        "Tidak ada desktop berjalan (tidak ada soket X maupun Wayland untuk user ini). "
        "Bila VNC Anda menampilkan desktop milik user lain, jalankan perintah ini sebagai "
        "user tersebut. Untuk memulai desktop di panel SPI: "
        "'export FRAMEBUFFER=/dev/fb1 && startx'." + panel
    )


def is_interactive_tty(stdin: TextIO | None = None, stdout: TextIO | None = None) -> bool:
    """Return True only when both streams are a real terminal, so holding cannot hang a pipe."""
    in_stream = sys.stdin if stdin is None else stdin
    out_stream = sys.stdout if stdout is None else stdout
    try:
        return bool(in_stream.isatty() and out_stream.isatty())
    except Exception:
        return False


def read_single_key(stdin: TextIO | None = None) -> str:
    """Read one keypress without requiring ENTER, falling back to line input when unavailable."""
    stream = sys.stdin if stdin is None else stdin
    try:
        import termios
        import tty

        fd = stream.fileno()
        previous = termios.tcgetattr(fd)
    except Exception:
        try:
            return stream.readline().strip()
        except Exception:
            return ""

    try:
        tty.setraw(fd)
        char = stream.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, previous)

    if char in ("\x03", "\x04"):
        raise KeyboardInterrupt
    return char


def wait_for_close(
    prompt: str = HOLD_PROMPT,
    output_fn: Callable[[str], None] = print,
    read_key_fn: Callable[[], str] = read_single_key,
) -> str:
    """Block until the operator closes the result, returning ACTION_CLOSE or ACTION_REPEAT."""
    output_fn(f"\n{prompt}")
    while True:
        key = read_key_fn()
        if key in REPEAT_KEYS:
            return ACTION_REPEAT
        if key in CLOSE_KEYS:
            return ACTION_CLOSE


def run_with_hold(
    check_fn: Callable[[], int],
    hold: bool = True,
    output_fn: Callable[[str], None] = print,
    wait_fn: Callable[[], str] = wait_for_close,
    interactive_fn: Callable[[], bool] = is_interactive_tty,
) -> int:
    """Run a component check, hold its result on screen, and repeat it on demand.

    Exit code dari ``check_fn`` selalu diteruskan apa adanya supaya ``make`` dan CI tetap
    dapat membedakan pengecekan yang lulus dari yang gagal.
    """
    while True:
        exit_code = check_fn()

        if not hold:
            return exit_code
        if not interactive_fn():
            output_fn(f"\n{NON_TTY_NOTICE}")
            return exit_code

        try:
            action = wait_fn()
        except KeyboardInterrupt:
            output_fn("")
            return exit_code

        if action != ACTION_REPEAT:
            return exit_code
        output_fn("\n--- Mengulang pengecekan ---\n")


def add_hold_arguments(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """Register the shared --hold/--no-hold switch used by every component check script."""
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--hold",
        dest="hold",
        action="store_true",
        default=True,
        help="Tahan hasil pengecekan di layar sampai ditutup operator (default: aktif)",
    )
    group.add_argument(
        "--no-hold",
        dest="hold",
        action="store_false",
        help="Langsung keluar setelah pengecekan selesai (untuk systemd/CI/pipe)",
    )
    return parser


def format_summary_banner(title: str, tallies: dict[str, int], verdict: str) -> str:
    """Build the closing banner, e.g. '=== RINGKASAN: 12 OK / 3 MISS → BELUM SIAP ==='."""
    counts = " / ".join(f"{value} {label}" for label, value in tallies.items())
    return f"\n=== {title}: {counts}  →  {verdict} ==="
