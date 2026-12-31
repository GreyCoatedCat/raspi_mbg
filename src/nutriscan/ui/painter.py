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
    """Draw the debug screen: the camera image itself, with the status floating on it.

    Berbeda dari layar biasa, di sini gambar kamera **mengisi seluruh panel**.
    Bilah status dan baris diagnostik digambar tembus pandang di atasnya, jadi
    gambar tetap terlihat utuh di balik teks.

    Gambar di-letterbox, bukan dipotong: untuk alat diagnosis, melihat seluruh
    bidang pandang kamera lebih penting daripada memenuhi layar tanpa sisa.
    """
    from PIL import Image, ImageColor, ImageDraw

    pad = max(4, int(width * 0.017))
    bar_h = int(height * 0.135)
    strip_y = int(height * 0.60)

    if frame.preview is not None:
        try:
            base = letterbox(bgr_to_rgb(frame.preview), width, height).convert("RGBA")
            failure = ""
        except Exception as exc:  # frame rusak tidak boleh mematikan layar
            base = Image.new("RGBA", (width, height), BG)
            failure = f"frame kamera tidak terbaca: {exc}"
    else:
        base = Image.new("RGBA", (width, height), BG)
        failure = ""

    # Bilah tembus pandang: teks terbaca, gambar di baliknya tetap tampak.
    veil = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    vdraw = ImageDraw.Draw(veil)
    vdraw.rectangle([0, 0, width, bar_h], fill=(*ImageColor.getrgb(frame.accent), 205))
    # Cukup pekat agar angka diagnostik tetap terbaca di atas makanan apa pun,
    # tapi tidak buram total: gambar di baliknya masih terlihat.
    vdraw.rectangle([0, strip_y, width, height], fill=(2, 6, 18, 208))
    img = Image.alpha_composite(base, veil).convert("RGB")
    draw = ImageDraw.Draw(img)

    note = failure or frame.preview_note
    if frame.preview is None or failure:
        note_font = _load_font(max(9, int(height * 0.040)))
        centre_y = (bar_h + strip_y) // 2
        for offset, text in enumerate(
            wrap_to_width(draw, note or "menunggu frame kamera...", note_font, width - 8 * pad, 3)
        ):
            draw.text((width // 2, centre_y + (offset - 1) * int(height * 0.055)), text,
                      fill=TEXT_WARN if failure else TEXT_DIM, font=note_font, anchor="mm")

    # Bilah atas: state di kiri, berat di kanan.
    draw.text((pad + 4, bar_h // 2), frame.state_label,
              fill=frame.on_accent, font=_load_font(max(12, int(height * 0.056)), bold=True),
              anchor="lm")
    draw.text((width - pad - 4, bar_h // 2), frame.weight_text,
              fill=frame.on_accent, font=_load_font(max(14, int(height * 0.072)), bold=True),
              anchor="rm")

    # Lencana melayang: menandai mode debug sekaligus asal gambar.
    chip_font = _load_font(max(8, int(height * 0.031)), bold=True)
    chip_text = f"DEBUG  {frame.preview_label}".strip() if frame.preview_label else "DEBUG"
    chip_w = int(draw.textlength(chip_text, font=chip_font)) + 2 * pad
    chip_h = max(13, int(height * 0.052))
    chip_y = bar_h + pad
    draw.rectangle([pad, chip_y, pad + chip_w, chip_y + chip_h], fill=DEBUG_CHIP)
    draw.text((pad + chip_w // 2, chip_y + chip_h // 2), chip_text,
              fill="#1f1300", font=chip_font, anchor="mm")

    # Bilah bawah: judul, satu baris isi, diagnostik, lalu footer.
    y = strip_y + int(height * 0.045)
    head_font = _load_font(max(10, int(height * 0.040)))
    for text in wrap_to_width(draw, frame.headline, head_font, width - 2 * pad - 8, 1):
        draw.text((pad + 4, y), text, fill="#f1f5f9", font=head_font, anchor="lm")

    y += int(height * 0.058)
    line_font = _load_font(max(9, int(height * 0.036)))
    for line in visible_lines(frame.lines, 1):
        for text in wrap_to_width(draw, line, line_font, width - 2 * pad - 8, 1):
            draw.text((pad + 4, y), text,
                      fill=TEXT_WARN if line.startswith("!") else TEXT,
                      font=line_font, anchor="lm")

    y += int(height * 0.052)
    dbg_font = _load_font(max(8, int(height * 0.031)))
    for text in frame.debug_lines[:3]:
        draw.text((pad + 4, y), text, fill="#cbd5e1", font=dbg_font, anchor="lm")
        y += int(height * 0.040)

    draw.text((pad + 4, height - int(height * 0.035)), frame.footer,
              fill=TEXT_DIM, font=_load_font(max(8, int(height * 0.030))), anchor="lm")
    return img


def render_frame_image(frame: DisplayFrame, width: int, height: int):
    """Draw one DisplayFrame into a PIL RGB image of exactly width x height."""
    if frame.debug:
        return render_debug_image(frame, width, height)
    return render_status_image(frame, width, height)
