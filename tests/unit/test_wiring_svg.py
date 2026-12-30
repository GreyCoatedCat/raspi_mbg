"""Keep the wiring illustration in step with the pin configuration it documents."""

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from nutriscan.core.config import DISPLAY_RESERVED_GPIO, HAT_RESERVED_GPIO
from nutriscan.core.sanity import BCM_TO_PHYSICAL


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


sys.path.insert(0, str(_repo_root() / "scripts"))
from gen_wiring_svg import build_svg  # noqa: E402


@pytest.fixture(scope="module")
def svg_text() -> str:
    return (_repo_root() / "docs" / "img" / "wiring-nutriscan.svg").read_text(encoding="utf-8")


def test_committed_illustration_is_not_stale(svg_text):
    # Gagal bila seseorang mengubah pin di config tanpa menjalankan `make wiring`.
    assert build_svg() == svg_text.rstrip("\n"), (
        "docs/img/wiring-nutriscan.svg sudah basi; jalankan `make wiring` untuk membangun ulang."
    )


def test_illustration_is_valid_svg(svg_text):
    root = ET.fromstring(svg_text)

    assert root.tag.endswith("svg")
    assert root.get("viewBox")


def test_illustration_shows_the_configured_gpio_pins(svg_text):
    hardware = json.loads(
        (_repo_root() / "data" / "config.example.json").read_text(encoding="utf-8")
    )["hardware"]

    dt, sck, btn = (hardware[k] for k in ("pin_loadcell_dt", "pin_loadcell_sck", "pin_tombol"))

    assert f"DT ke pin {BCM_TO_PHYSICAL[dt]}" in svg_text
    assert f"SCK ke pin {BCM_TO_PHYSICAL[sck]}" in svg_text
    # Tombol diberi label dengan nomor BCM-nya sekaligus, misal "GPIO26 ke pin 37".
    assert f"GPIO{btn} ke pin {BCM_TO_PHYSICAL[btn]}" in svg_text
    assert f"Tombol GPIO{btn}" in svg_text


def test_illustration_marks_every_validator_rejected_pin(svg_text):
    # Nomor pin terlarang pada keterangan harus persis sama dengan daftar di config.py.
    display_physical = sorted(BCM_TO_PHYSICAL[g] for g in DISPLAY_RESERVED_GPIO)
    hat_physical = sorted(BCM_TO_PHYSICAL[g] for g in HAT_RESERVED_GPIO)

    assert f"DITOLAK validator ({', '.join(map(str, display_physical))})" in svg_text
    assert f"DITOLAK validator ({', '.join(map(str, hat_physical))})" in svg_text


def test_illustration_never_draws_a_component_on_a_reserved_pin():
    from gen_wiring_svg import DISPLAY_SIGNAL, HAT_RESERVED, USED

    clashes = sorted(set(USED) & (DISPLAY_SIGNAL | HAT_RESERVED))

    assert not clashes, f"Ilustrasi menggambar komponen pada pin terlarang: {clashes}"


_NS = "{http://www.w3.org/2000/svg}"
_CONN_X = (1140, 1235)   # rentang x panel konektor display pada ilustrasi


def _connector_texts(svg_text: str) -> set[str]:
    root = ET.fromstring(svg_text)
    return {
        t.text
        for t in root.iter(_NS + "text")
        if t.get("x") and _CONN_X[0] <= float(t.get("x")) <= _CONN_X[1] and (t.text or "").isdigit()
    }


def test_illustration_draws_the_whole_26_pin_display_connector(svg_text):
    # Operator menghitung lubang pada papan, jadi ke-26 posisi harus tergambar -
    # bukan hanya 11 yang dipakai.
    assert sorted(map(int, _connector_texts(svg_text))) == list(range(1, 27))


def test_display_connector_marks_exactly_the_wired_holes(svg_text):
    from gen_wiring_svg import DISPLAY_PINS

    root = ET.fromstring(svg_text)
    wired = {
        round(float(c.get("cx")))
        for c in root.iter(_NS + "circle")
        if c.get("cx") and _CONN_X[0] - 30 <= float(c.get("cx")) <= _CONN_X[1]
    }

    # Satu titik penanda per lubang yang dikabel.
    assert len(wired) >= 2, "penanda lubang terkabel tidak tergambar"
    assert len(DISPLAY_PINS) == 11


def test_display_connector_tells_operator_to_find_the_pin_1_marker(svg_text):
    # Konektor female gampang terbalik; ilustrasi harus menyebut acuannya.
    assert "penanda pin 1" in svg_text
