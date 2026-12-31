"""Draw the operator UI straight onto the SPI panel's framebuffer device.

Jalur ini sengaja tidak memakai X maupun Wayland: ia menulis piksel langsung ke
``/dev/fbN``. Akibatnya panel tetap menyala walau Raspberry Pi boot ke CLI, dan
sama sekali tidak terpengaruh oleh sesi desktop maupun VNC.

Panel dikenali dari **nama driver** (semua driver fbtft berawalan ``fb_``), bukan
dari nomor perangkat: urutan pemuatan terhadap KMS menentukan apakah panel
mendarat di ``fb0`` atau ``fb1``.
"""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from nutriscan.ui.display import DisplayFrame

logger = logging.getLogger("nutriscan.ui.fb")

SYS_GRAPHICS = "/sys/class/graphics"
PANEL_DRIVER_PREFIX = "fb_"

_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans{bold}.ttf",
    "/usr/share/fonts/TTF/DejaVuSans{bold}.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans{bold}.ttf",
)


@dataclass(frozen=True)
class FramebufferInfo:
    """Geometry and pixel format of one framebuffer device."""

    device: Path
    width: int
    height: int
    bits_per_pixel: int
    driver: str

    @property
    def is_panel(self) -> bool:
        return self.driver.startswith(PANEL_DRIVER_PREFIX)


def parse_virtual_size(text: str) -> tuple[int, int] | None:
    """Parse the '480,320' form that sysfs uses for virtual_size."""
    parts = text.strip().split(",")
    if len(parts) != 2:
        return None
    try:
        width, height = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    return (width, height) if width > 0 and height > 0 else None


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def list_framebuffers(
    sys_graphics: str = SYS_GRAPHICS, dev_dir: str = "/dev"
) -> list[FramebufferInfo]:
    """Describe every framebuffer the kernel exposes, in device order."""
    base = Path(sys_graphics)
    if not base.is_dir():
        return []

    found: list[FramebufferInfo] = []
    for entry in sorted(base.iterdir(), key=lambda e: e.name):
        if not (entry.name.startswith("fb") and entry.name[2:].isdigit()):
            continue
        size = parse_virtual_size(_read(entry / "virtual_size") or "")
        if size is None:
            continue
        bpp_text = _read(entry / "bits_per_pixel") or ""
        try:
            bpp = int(bpp_text)
        except ValueError:
            continue
        found.append(
            FramebufferInfo(
                device=Path(dev_dir) / entry.name,
                width=size[0],
                height=size[1],
                bits_per_pixel=bpp,
                driver=_read(entry / "name") or "?",
            )
        )
    return found


def discover_panel(
    sys_graphics: str = SYS_GRAPHICS, dev_dir: str = "/dev"
) -> FramebufferInfo | None:
    """Return the fbtft SPI panel, whichever /dev/fbN the kernel gave it."""
    for info in list_framebuffers(sys_graphics, dev_dir):
        if info.is_panel:
            return info
    return None


def pack_rgb565(rgb: np.ndarray) -> bytes:
    """Pack an HxWx3 uint8 RGB array into little-endian RGB565 bytes."""
    red = rgb[:, :, 0].astype(np.uint16)
    green = rgb[:, :, 1].astype(np.uint16)
    blue = rgb[:, :, 2].astype(np.uint16)
    packed = ((red >> 3) << 11) | ((green >> 2) << 5) | (blue >> 3)
    return packed.astype("<u2").tobytes()


def pack_xrgb8888(rgb: np.ndarray) -> bytes:
    """Pack an HxWx3 uint8 RGB array into 32-bit BGRX, the common fbdev order."""
    height, width = rgb.shape[:2]
    out = np.zeros((height, width, 4), dtype=np.uint8)
    out[:, :, 0] = rgb[:, :, 2]   # blue
    out[:, :, 1] = rgb[:, :, 1]   # green
    out[:, :, 2] = rgb[:, :, 0]   # red
    return out.tobytes()


def pack_for(rgb: np.ndarray, bits_per_pixel: int) -> bytes:
    """Convert an RGB image to the byte layout the framebuffer expects."""
    if bits_per_pixel == 16:
        return pack_rgb565(rgb)
    if bits_per_pixel == 32:
        return pack_xrgb8888(rgb)
    raise ValueError(f"Kedalaman warna framebuffer {bits_per_pixel} bpp belum didukung")


def _load_font(size: int, bold: bool = False):
    from PIL import ImageFont

    suffix = "-Bold" if bold else ""
    for pattern in _FONT_CANDIDATES:
        path = pattern.format(bold=suffix)
        if Path(path).is_file():
            with contextlib.suppress(Exception):
                return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def render_frame_image(frame: DisplayFrame, width: int, height: int):
    """Draw one DisplayFrame into a PIL RGB image, mirroring the Tk layout."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (width, height), "#0f172a")
    draw = ImageDraw.Draw(img)

    head_h = int(height * 0.16)
    draw.rectangle([0, 0, width, head_h], fill=frame.accent)
    draw.text((16, head_h // 2), frame.state_label,
              fill=frame.on_accent, font=_load_font(max(14, int(height * 0.062)), bold=True),
              anchor="lm")

    draw.text((width // 2, int(height * 0.38)), frame.weight_text,
              fill="#f8fafc", font=_load_font(max(24, int(height * 0.144)), bold=True),
              anchor="mm")
    draw.text((width // 2, int(height * 0.55)), frame.headline,
              fill="#cbd5e1", font=_load_font(max(10, int(height * 0.044))), anchor="mm")

    line_font = _load_font(max(9, int(height * 0.0375)))
    y = int(height * 0.65)
    for line in frame.lines:
        draw.text((18, y), line,
                  fill="#fca5a5" if line.startswith("!") else "#e2e8f0",
                  font=line_font, anchor="lm")
        y += int(height * 0.0625)

    foot_h = int(height * 0.11)
    draw.rectangle([0, height - foot_h, width, height], fill="#1e293b")
    draw.text((16, height - foot_h // 2), frame.footer,
              fill="#94a3b8", font=_load_font(max(8, int(height * 0.034))), anchor="lm")
    return img


class FramebufferRenderer:
    """Render DisplayFrames by writing bytes to a framebuffer device."""

    def __init__(self, info: FramebufferInfo) -> None:
        self.info = info
        self._closed = False
        # Gagal cepat bila perangkat tidak bisa ditulis, supaya pemanggil bisa
        # jatuh ke backend lain alih-alih diam-diam tidak menampilkan apa pun.
        # Handle sengaja dipegang sepanjang umur renderer dan ditutup di close(),
        # jadi context manager tidak cocok di sini.
        self._handle = Path(info.device).open("r+b")  # noqa: SIM115

    @property
    def closed(self) -> bool:
        return self._closed

    def draw(self, frame: DisplayFrame) -> None:
        if self._closed:
            return
        img = render_frame_image(frame, self.info.width, self.info.height)
        payload = pack_for(np.asarray(img, dtype=np.uint8), self.info.bits_per_pixel)
        self._handle.seek(0)
        self._handle.write(payload)
        self._handle.flush()

    def close(self) -> None:
        self._closed = True
        with contextlib.suppress(Exception):
            self._handle.close()
