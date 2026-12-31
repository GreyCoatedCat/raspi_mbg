"""Compose the operator UI into a PIL image, for both the panel and Tk.

Modul ini satu-satunya tempat piksel UI digambar. :mod:`nutriscan.ui.framebuffer`
memakainya untuk menulis ke ``/dev/fbN``, dan :class:`~nutriscan.ui.display.TkDisplayRenderer`
memakainya untuk mode debug (yang menampilkan gambar kamera, sesuatu yang tidak
bisa digambar Tk Canvas dengan primitif biasa).

Semua ukuran dinyatakan sebagai pecahan dari lebar/tinggi panel, jadi tata letak
ikut menyesuaikan bila suatu saat panelnya bukan 480x320.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any

import numpy as np

from nutriscan.ui.display import DisplayFrame

BG = "#0f172a"
PANEL_BG = "#111c33"
PANEL_EDGE = "#334155"
TEXT = "#e2e8f0"
TEXT_DIM = "#94a3b8"
TEXT_WARN = "#fca5a5"
DEBUG_CHIP = "#f59e0b"

_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans{bold}.ttf",
    "/usr/share/fonts/TTF/DejaVuSans{bold}.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans{bold}.ttf",
)


def _load_font(size: int, bold: bool = False):
    from PIL import ImageFont

    suffix = "-Bold" if bold else ""
    for pattern in _FONT_CANDIDATES:
        path = pattern.format(bold=suffix)
        if Path(path).is_file():
            with contextlib.suppress(Exception):
                return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def bgr_to_rgb(image: np.ndarray) -> np.ndarray:
    """Reorder an OpenCV-style BGR array to RGB, leaving grayscale alone."""
    arr = np.asarray(image)
    if arr.ndim == 2:
        return np.stack([arr] * 3, axis=-1)
    if arr.ndim == 3 and arr.shape[2] >= 3:
        return arr[:, :, 2::-1]
    raise ValueError(f"Bentuk frame kamera tidak didukung: {arr.shape}")


def letterbox(rgb: np.ndarray, box_w: int, box_h: int):
    """Fit an RGB array inside box_w x box_h without distorting it.

    Mengembalikan gambar PIL berukuran persis kotaknya; sisa ruang diisi warna
    latar panel, bukan diregangkan, supaya proporsi makanan di layar tetap jujur.
    """
    from PIL import Image

    arr = np.asarray(rgb, dtype=np.uint8)
    if arr.ndim != 3 or arr.shape[2] != 3 or arr.shape[0] < 1 or arr.shape[1] < 1:
        raise ValueError(f"letterbox butuh array RGB HxWx3, dapat {arr.shape}")

    src = Image.fromarray(arr, mode="RGB")
    scale = min(box_w / src.width, box_h / src.height)
    new_w = max(1, min(box_w, round(src.width * scale)))
    new_h = max(1, min(box_h, round(src.height * scale)))
    canvas = Image.new("RGB", (box_w, box_h), PANEL_BG)
    canvas.paste(src.resize((new_w, new_h), Image.BILINEAR),
                 ((box_w - new_w) // 2, (box_h - new_h) // 2))
    return canvas


def wrap_to_width(draw: Any, text: str, font: Any, max_width: int, max_lines: int) -> list[str]:
    """Greedy word wrap measured with the real font metrics."""
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
            if len(lines) == max_lines:
                break
    if len(lines) < max_lines:
        lines.append(current)
    return lines[:max_lines]


def visible_lines(lines: tuple[str, ...] | list[str], limit: int) -> list[str]:
    """Trim to `limit` lines while keeping every warning line (those starting '!').

    Kolom kanan layar debug jauh lebih sempit daripada layar biasa, jadi baris
    harus dipangkas. Peringatan oklusi menyangkut keakuratan hasil, karena itu
    ia menggeser baris komponen, bukan ikut terpotong.
    """
    if len(lines) <= limit:
        return list(lines)
    warnings = [line for line in lines if line.startswith("!")][:limit]
    normal = [line for line in lines if not line.startswith("!")]
    return normal[: limit - len(warnings)] + warnings


def render_status_image(frame: DisplayFrame, width: int, height: int):
    """Draw the ordinary operator screen: state, weight, components, footer."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (width, height), BG)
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
                  fill=TEXT_WARN if line.startswith("!") else TEXT,
                  font=line_font, anchor="lm")
        y += int(height * 0.0625)

    foot_h = int(height * 0.11)
    draw.rectangle([0, height - foot_h, width, height], fill="#1e293b")
    draw.text((16, height - foot_h // 2), frame.footer,
              fill=TEXT_DIM, font=_load_font(max(8, int(height * 0.034))), anchor="lm")
    return img


def render_debug_image(frame: DisplayFrame, width: int, height: int):
    """Draw the debug screen: camera image on the left, status on the right."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(img)
    pad = max(4, int(width * 0.017))

    head_h = int(height * 0.13)
    draw.rectangle([0, 0, width, head_h], fill=frame.accent)
    draw.text((pad + 4, head_h // 2), frame.state_label,
              fill=frame.on_accent, font=_load_font(max(12, int(height * 0.053)), bold=True),
              anchor="lm")
    chip_font = _load_font(max(8, int(height * 0.031)), bold=True)
    chip_w = int(draw.textlength("DEBUG", font=chip_font)) + 2 * pad
    chip_h = int(head_h * 0.56)
    chip_x = width - pad - chip_w
    chip_y = (head_h - chip_h) // 2
    draw.rectangle([chip_x, chip_y, chip_x + chip_w, chip_y + chip_h], fill=DEBUG_CHIP)
    draw.text((chip_x + chip_w // 2, chip_y + chip_h // 2), "DEBUG",
              fill="#1f1300", font=chip_font, anchor="mm")

    # Kolom kiri: jendela kamera, 3:2 agar cocok dengan frame 640x480 / 1280x720.
    prev_w = int(width * 0.52)
    prev_h = int(prev_w * 2 / 3)
    prev_x, prev_y = pad, head_h + pad
    label_font = _load_font(max(8, int(height * 0.031)), bold=True)

    if frame.preview is not None:
        try:
            shot = letterbox(bgr_to_rgb(frame.preview), prev_w, prev_h)
            img.paste(shot, (prev_x, prev_y))
        except Exception as exc:  # frame rusak tidak boleh mematikan layar
            draw.rectangle([prev_x, prev_y, prev_x + prev_w, prev_y + prev_h], fill=PANEL_BG)
            draw.text((prev_x + prev_w // 2, prev_y + prev_h // 2), f"frame tidak terbaca: {exc}",
                      fill=TEXT_WARN, font=label_font, anchor="mm")
    else:
        draw.rectangle([prev_x, prev_y, prev_x + prev_w, prev_y + prev_h], fill=PANEL_BG)
        note = frame.preview_note or "menunggu frame kamera..."
        note_font = _load_font(max(8, int(height * 0.034)))
        for offset, text in enumerate(wrap_to_width(draw, note, note_font, prev_w - 2 * pad, 3)):
            draw.text((prev_x + prev_w // 2, prev_y + prev_h // 2 + (offset - 1) * 14), text,
                      fill=TEXT_DIM, font=note_font, anchor="mm")
    draw.rectangle([prev_x, prev_y, prev_x + prev_w, prev_y + prev_h],
                   outline=PANEL_EDGE, width=1)

    if frame.preview_label:
        tag_w = int(draw.textlength(frame.preview_label, font=label_font)) + pad + 4
        tag_h = max(12, int(height * 0.05))
        draw.rectangle([prev_x + 1, prev_y + 1, prev_x + 1 + tag_w, prev_y + 1 + tag_h],
                       fill="#0b1220")
        draw.text((prev_x + 1 + tag_w // 2, prev_y + 1 + tag_h // 2), frame.preview_label,
                  fill=DEBUG_CHIP, font=label_font, anchor="mm")

    # Kolom kanan: ringkasan state, lebih rapat daripada layar biasa.
    col_x = prev_x + prev_w + 2 * pad
    col_w = width - col_x - pad
    draw.text((col_x, prev_y + int(height * 0.075)), frame.weight_text,
              fill="#f8fafc", font=_load_font(max(18, int(height * 0.105)), bold=True),
              anchor="lm")

    head_font = _load_font(max(9, int(height * 0.036)))
    y = prev_y + int(height * 0.155)
    for text in wrap_to_width(draw, frame.headline, head_font, col_w, 2):
        draw.text((col_x, y), text, fill="#cbd5e1", font=head_font, anchor="lm")
        y += int(height * 0.045)

    line_font = _load_font(max(8, int(height * 0.033)))
    y += int(height * 0.012)
    for line in visible_lines(frame.lines, 3):
        for text in wrap_to_width(draw, line, line_font, col_w, 1):
            draw.text((col_x, y), text,
                      fill=TEXT_WARN if line.startswith("!") else TEXT,
                      font=line_font, anchor="lm")
        y += int(height * 0.044)

    # Jalur bawah: angka-angka diagnostik selebar panel.
    foot_h = int(height * 0.09)
    dbg_font = _load_font(max(8, int(height * 0.031)))
    dbg_y = prev_y + prev_h + pad + int(height * 0.028)
    for note in frame.debug_lines[:3]:
        draw.text((pad + 2, dbg_y), note, fill=TEXT_DIM, font=dbg_font, anchor="lm")
        dbg_y += int(height * 0.042)

    draw.rectangle([0, height - foot_h, width, height], fill="#1e293b")
    draw.text((pad + 4, height - foot_h // 2), frame.footer,
              fill=TEXT_DIM, font=_load_font(max(8, int(height * 0.031))), anchor="lm")
    return img


def render_frame_image(frame: DisplayFrame, width: int, height: int):
    """Draw one DisplayFrame into a PIL RGB image of exactly width x height."""
    if frame.debug:
        return render_debug_image(frame, width, height)
    return render_status_image(frame, width, height)
