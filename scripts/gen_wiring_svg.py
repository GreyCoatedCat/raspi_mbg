"""Generate docs/img/wiring-nutriscan.svg from the project's own pin configuration.

Pin GPIO tidak ditulis ulang di sini: ketiganya dibaca dari ``data/config.example.json``,
sedangkan daftar pin terlarang diturunkan dari ``DISPLAY_RESERVED_GPIO`` dan
``HAT_RESERVED_GPIO`` di ``nutriscan.core.config``. Dengan begitu ilustrasi tidak
dapat melenceng dari konfigurasi dan validator yang berlaku.

Jalankan ulang setelah mengubah alokasi pin:

    make wiring
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC_DIR = _PROJECT_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from nutriscan.core.config import (  # noqa: E402
    DISPLAY_RESERVED_GPIO,
    HAT_RESERVED_GPIO,
)
from nutriscan.core.sanity import BCM_TO_PHYSICAL  # noqa: E402

_HW = json.loads((_PROJECT_ROOT / "data" / "config.example.json").read_text(encoding="utf-8"))["hardware"]
PIN_DT = BCM_TO_PHYSICAL[_HW["pin_loadcell_dt"]]
PIN_SCK = BCM_TO_PHYSICAL[_HW["pin_loadcell_sck"]]
PIN_BTN = BCM_TO_PHYSICAL[_HW["pin_tombol"]]
GPIO_DT, GPIO_SCK, GPIO_BTN = _HW["pin_loadcell_dt"], _HW["pin_loadcell_sck"], _HW["pin_tombol"]

# Pin daya & GND dipilih di docs/HARDWARE.md, bukan di config.json.
PIN_HX_VCC, PIN_HX_GND = 17, 30
PIN_FAN_5V, PIN_FAN_GND = 4, 6
PIN_BTN_GND = 39

W, H = 1700, 1490
C = {
    "v33":"#f59e0b","v5":"#ef4444","gnd":"#111827","dt":"#2563eb","sck":"#7c3aed",
    "btn":"#059669","disp":"#3b82f6","cam":"#16a34a","board":"#14532d","board2":"#166534",
    "hdr":"#18181b","pin":"#d4d4d8","ink":"#111827","muted":"#6b7280","line":"#d1d5db",
}
ROW_H, Y0 = 35, 250
X_ODD, X_EVEN = 762, 872
BW, BH = 36, 26
L_EDGE, R_EDGE = X_ODD - BW // 2 - 8, X_EVEN + BW // 2 + 8

def pin_xy(p):
    return (X_ODD if p % 2 else X_EVEN), Y0 + ((p - 1) // 2) * ROW_H

USED = {PIN_FAN_5V:"v5", PIN_FAN_GND:"gnd", PIN_HX_VCC:"v33", PIN_DT:"dt",
        PIN_HX_GND:"gnd", PIN_SCK:"sck", PIN_BTN:"btn", PIN_BTN_GND:"gnd"}
# Diturunkan dari validator: pin fisik yang membawa sinyal display.
DISPLAY_SIGNAL = {BCM_TO_PHYSICAL[g] for g in DISPLAY_RESERVED_GPIO}
# Pin daya/ground yang benar-benar dikabel ke display: satu per rel, sisanya dilewati.
DISPLAY_POWER = {1, 2, 9}
# Sambungan display: pin Pi -> nama sinyal. Papan memetakan 1:1 (pin display N = pin Pi N).
DISPLAY_PINS: dict[int, str] = {
    1: "3.3V", 2: "5V", 9: "GND", 11: "TP_IRQ", 18: "LCD_RS", 19: "MOSI",
    21: "MISO", 22: "RST", 23: "SCLK", 24: "LCD_CS", 26: "TP_CS",
}
# Seluruh pin yang ditarik kabel jumper ke display.
DISPLAY_WIRED = DISPLAY_SIGNAL | DISPLAY_POWER
# Diturunkan dari validator: jalur EEPROM HAT.
HAT_RESERVED = {BCM_TO_PHYSICAL[g] for g in HAT_RESERVED_GPIO}

def build_svg() -> str:
    """Render the whole wiring illustration and return it as SVG text."""
    o: list[str] = []
    a = o.append
    a(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
      f'font-family="DejaVu Sans, Inter, Segoe UI, Helvetica, Arial, sans-serif">')
    a(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
    a(f'<defs><linearGradient id="pcb" x1="0" y1="0" x2="0" y2="1">'
      f'<stop offset="0" stop-color="{C["board2"]}"/><stop offset="1" stop-color="{C["board"]}"/></linearGradient></defs>')

    a(f'<text x="{W//2}" y="46" text-anchor="middle" font-size="27" font-weight="700" fill="{C["ink"]}">'
      f'Skematik Perkabelan NutriScan MBG - Raspberry Pi 4 Model B</text>')
    a(f'<text x="{W//2}" y="76" text-anchor="middle" font-size="15" fill="{C["muted"]}">'
      f'Camera Module 3 (CSI) &#183; Display 3.5 inci XPT2046 (kabel jumper) &#183; Load Cell + HX711 &#183; '
      f'Kipas heatsink (pin 4 &amp; 6) &#183; Tombol GPIO{GPIO_BTN}</text>')

    # ---- papan Pi ----
    BX, BY, BW_, BH_ = 650, 130, 340, 880
    a(f'<rect x="{BX}" y="{BY}" width="{BW_}" height="{BH_}" rx="22" fill="url(#pcb)"/>')
    a(f'<text x="{BX+BW_//2}" y="{BY+32}" text-anchor="middle" font-size="16" font-weight="700" fill="#dcfce7">Raspberry Pi 4 Model B</text>')
    for cx, cy in ((BX+22,BY+22),(BX+BW_-22,BY+22),(BX+22,BY+BH_-22),(BX+BW_-22,BY+BH_-22)):
        a(f'<circle cx="{cx}" cy="{cy}" r="8" fill="#f1f5f9" opacity="0.5"/>')
    a(f'<rect x="{BX-11}" y="330" width="24" height="90" rx="4" fill="#0f172a"/>')
    a(f'<text x="{BX-22}" y="330" text-anchor="end" font-size="12.5" font-weight="700" fill="#0f172a">PORT CSI</text>')
    a(f'<text x="{BX-22}" y="347" text-anchor="end" font-size="11" fill="{C["muted"]}">(bukan port DISPLAY)</text>')

    # ---- header + pita display ----
    HX_, HY_ = X_ODD-BW//2-16, Y0-BH//2-14
    HW_, HH_ = (X_EVEN+BW//2+16)-HX_, (Y0+19*ROW_H+BH//2+14)-HY_
    a(f'<rect x="{HX_}" y="{HY_}" width="{HW_}" height="{HH_}" rx="10" fill="{C["hdr"]}"/>')
    a(f'<text x="{X_ODD}" y="{HY_-16}" text-anchor="middle" font-size="12" font-weight="700" fill="#4b5563">GANJIL</text>')
    a(f'<text x="{X_EVEN}" y="{HY_-16}" text-anchor="middle" font-size="12" font-weight="700" fill="#4b5563">GENAP</text>')

    def pin_style(p):
        """Return (fill, stroke, dash, text colour) for one header pin."""
        if p in USED:
            return C[USED[p]], "#ffffff", None, "#ffffff"
        if p in DISPLAY_SIGNAL:
            return C["disp"], "#ffffff", None, "#ffffff"
        if p in DISPLAY_POWER:
            return "#bfdbfe", "#60a5fa", None, "#1e3a8a"
        if p in HAT_RESERVED:
            return "#fee2e2", "#dc2626", "3 3", "#991b1b"
        return C["pin"], "#9ca3af", None, "#374151"

    for p in range(1, 41):
        x, y = pin_xy(p)
        fill, stroke, dash, tcol = pin_style(p)
        sw = 2.5 if p in USED else 1.4
        dattr = f' stroke-dasharray="{dash}"' if dash else ""
        a(f'<rect x="{x-BW//2}" y="{y-BH//2}" width="{BW}" height="{BH}" rx="6" fill="{fill}" '
          f'stroke="{stroke}" stroke-width="{sw}"{dattr}/>')
        a(f'<text x="{x}" y="{y+5}" text-anchor="middle" font-size="13" font-weight="700" fill="{tcol}">{p}</text>')
    a(f'<text x="{(X_ODD+X_EVEN)//2}" y="{Y0+19*ROW_H+BH//2+38}" text-anchor="middle" font-size="12.5" font-weight="700" fill="#dcfce7">HEADER 40-PIN</text>')

    def box(x,y,w,h,fill,stroke,title,sub=None):
        a(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="2.5"/>')
        a(f'<text x="{x+w//2}" y="{y+27}" text-anchor="middle" font-size="16" font-weight="700" fill="{C["ink"]}">{title}</text>')
        for i, ln in enumerate(sub or []):
            a(f'<text x="{x+w//2}" y="{y+50+i*18}" text-anchor="middle" font-size="12.5" fill="#374151">{ln}</text>')

    def wire(pts,color,width=4.5,dash=None):
        d=" ".join(f"{x},{y}" for x,y in pts)
        ex=f' stroke-dasharray="{dash}"' if dash else ""
        a(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"{ex}/>')

    def tag(x,y,text,color):
        w=len(text)*7.3+16
        a(f'<rect x="{x-w/2}" y="{y-14}" width="{w}" height="21" rx="5" fill="#ffffff" stroke="{color}" stroke-width="1.4" opacity="0.97"/>')
        a(f'<text x="{x}" y="{y+1}" text-anchor="middle" font-size="12.5" font-weight="700" fill="{color}">{text}</text>')

    def warn(x,y,w,h,fill,stroke,tcol,title,lines):
        a(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="2.5"/>')
        a(f'<path d="M{x+24},{y+34} L{x+38},{y+12} L{x+52},{y+34} Z" fill="{stroke}"/>')
        a(f'<text x="{x+38}" y="{y+32}" text-anchor="middle" font-size="14" font-weight="700" fill="#ffffff">!</text>')
        a(f'<text x="{x+64}" y="{y+31}" font-size="15.5" font-weight="700" fill="{tcol}">{title}</text>')
        for i,ln in enumerate(lines):
            a(f'<text x="{x+24}" y="{y+60+i*21}" font-size="12.5" fill="{tcol}">{ln}</text>')

    # ---- kamera ----
    box(70,150,300,118,"#f0fdf4",C["cam"],"Camera Module 3",["Sensor IMX708 &#183; autofokus","TIDAK memakai GPIO sama sekali"])
    a('<rect x="298" y="362" width="72" height="26" rx="4" fill="#0f172a"/>')
    a('<text x="334" y="380" text-anchor="middle" font-size="11" fill="#e2e8f0">konektor</text>')
    wire([(220,268),(220,375),(298,375)],"#64748b",5)
    a('<path d="M370,375 L639,375" stroke="#94a3b8" stroke-width="18" stroke-linecap="round"/>')
    a('<path d="M370,375 L639,375" stroke="#cbd5e1" stroke-width="11" stroke-linecap="round"/>')
    tag(418,352,"Flex CSI-2 15-pin","#475569")
    a(f'<text x="470" y="412" text-anchor="middle" font-size="11.5" fill="{C["muted"]}">kontak emas menghadap port HDMI</text>')

    # ---- display ----
    # ---- Panel display: konektor 26-pin + tabel sambungan ----
    DX, DY, DW, DH = 1090, 150, 570, 530
    a(f'<rect x="{DX}" y="{DY}" width="{DW}" height="{DH}" rx="12" fill="#eff6ff" stroke="{C["disp"]}" stroke-width="2.5"/>')
    a(f'<text x="{DX+DW//2}" y="{DY+30}" text-anchor="middle" font-size="17" font-weight="700" fill="{C["ink"]}">Display 3.5 inci RPi (ILI9486 + XPT2046)</text>')
    a(f'<text x="{DX+DW//2}" y="{DY+52}" text-anchor="middle" font-size="12.5" fill="#374151">Konektor female 26-pin &#183; 11 lubang dipasangi kabel jumper</text>')

    # Konektor display: 2 kolom x 13 baris, tata letak sama seperti header Pi.
    CO_X, CE_X = 1160, 1215      # kolom ganjil & genap
    CO_Y, CO_ROW = 244, 26
    CBW, CBH = 30, 18
    a(f'<rect x="{CO_X-CBW//2-12}" y="{CO_Y-CBH//2-10}" width="{(CE_X+CBW//2+12)-(CO_X-CBW//2-12)}" '
      f'height="{12*CO_ROW+CBH+20}" rx="8" fill="{C["hdr"]}"/>')
    for dp in range(1, 27):
        cx = CO_X if dp % 2 else CE_X
        cy = CO_Y + ((dp - 1) // 2) * CO_ROW
        on = dp in DISPLAY_PINS
        a(f'<rect x="{cx-CBW//2}" y="{cy-CBH//2}" width="{CBW}" height="{CBH}" rx="4" '
          f'fill="{C["disp"] if on else "#9ca3af"}" stroke="#ffffff" stroke-width="{1.8 if on else 1}"/>')
        a(f'<text x="{cx}" y="{cy+5}" text-anchor="middle" font-size="11" font-weight="700" fill="#ffffff">{dp}</text>')
        if on:   # tonjolan menandai lubang yang dipasangi kabel, selalu mengarah ke Pi (kiri)
            sx = cx - CBW//2 - (12 if dp % 2 else 10)
            a(f'<line x1="{cx-CBW//2}" y1="{cy}" x2="{sx}" y2="{cy}" stroke="{C["disp"]}" stroke-width="3"/>')
            a(f'<circle cx="{sx}" cy="{cy}" r="3.4" fill="{C["disp"]}"/>')
    a(f'<text x="{(CO_X+CE_X)//2}" y="{CO_Y+12*CO_ROW+CBH//2+26}" text-anchor="middle" '
      f'font-size="11" font-weight="700" fill="#1e3a8a">KONEKTOR DISPLAY</text>')
    a(f'<text x="{(CO_X+CE_X)//2}" y="{CO_Y+12*CO_ROW+CBH//2+42}" text-anchor="middle" '
      f'font-size="10.5" fill="#6b7280">cari penanda pin 1 di sablon papan</text>')

    # Tabel sambungan di sisi kanan panel.
    TBX = 1300
    a(f'<text x="{TBX}" y="{DY+92}" font-size="11.5" font-weight="700" fill="#1e3a8a">PIN DISPLAY</text>')
    a(f'<text x="{TBX+108}" y="{DY+92}" font-size="11.5" font-weight="700" fill="#1e3a8a">PIN Pi</text>')
    a(f'<text x="{TBX+190}" y="{DY+92}" font-size="11.5" font-weight="700" fill="#1e3a8a">SINYAL</text>')
    a(f'<line x1="{TBX}" y1="{DY+100}" x2="{DX+DW-24}" y2="{DY+100}" stroke="{C["disp"]}" stroke-width="1.4"/>')
    for _i, (_pin, _sig) in enumerate(DISPLAY_PINS.items()):
        ry = DY + 122 + _i * 24
        a(f'<text x="{TBX}" y="{ry}" font-size="12.5" fill="#6b7280">pin {_pin}</text>')
        a(f'<text x="{TBX+108}" y="{ry}" font-size="12.5" font-weight="700" fill="{C["disp"]}">pin {_pin}</text>')
        a(f'<text x="{TBX+190}" y="{ry}" font-size="12.5" fill="#374151">{_sig}</text>')
    a(f'<text x="{TBX}" y="{DY+DH-22}" font-size="12" font-weight="700" fill="#166534">Pemetaan 1:1 - nomor pin display = nomor pin Pi</text>')

    # Berkas kabel: dari konektor display menyempit ke trunk menuju Pi.
    _wedge = (f"M1134,{CO_Y-14} L1134,{CO_Y+12*CO_ROW+14} L{DX-2},206 L{DX-2},176 Z")
    a(f'<path d="{_wedge}" fill="{C["disp"]}" opacity="0.20"/>')
    a(f'<path d="{_wedge}" fill="none" stroke="{C["disp"]}" stroke-width="1.8"/>')
    a(f'<text x="1096" y="{CO_Y+150}" font-size="11.5" font-weight="700" fill="#1e3a8a" '
      f'transform="rotate(-90 1096 {CO_Y+150})" text-anchor="middle">11 KABEL KE HEADER Pi</text>')


    # ---- Dua bus fan-out: tiap kabel keluar bus persis di baris pinnya,
    #      sehingga langkah mendatar tidak pernah memotong jalur yang masih turun.
    TRUNK_Y, BUS_L, BUS_R = 190, 712, 906
    odd_pins = sorted(q for q in DISPLAY_PINS if q % 2)
    even_pins = sorted(q for q in DISPLAY_PINS if q % 2 == 0)

    def bus(bx, y_from, y_to, crossings, sweep):
        """Vertical bus that arcs over wires it crosses, leaving them unbroken.

        ``sweep`` membuat busur menonjol MENJAUHI kolom pin, supaya tidak
        salah dibaca sebagai sambungan ke pin di baris itu.
        """
        cur = y_from
        for cy in sorted(crossings):
            if y_from < cy < y_to:
                wire([(bx, cur), (bx, cy - 10)], C["disp"], 3.2)
                a(f'<path d="M{bx},{cy-10} A 10 10 0 0 {sweep} {bx},{cy+10}" '
                  f'fill="none" stroke="{C["disp"]}" stroke-width="3.2"/>')
                cur = cy + 10
        wire([(bx, cur), (bx, y_to)], C["disp"], 3.2)

    wire([(DX,TRUNK_Y),(BUS_L,TRUNK_Y)],C["disp"],3.2)
    # Bus kiri menyeberangi kabel VCC HX711 (busur ke kiri, menjauhi pin);
    # bus kanan menyeberangi kedua kabel kipas (busur ke kanan).
    bus(BUS_L, TRUNK_Y, pin_xy(odd_pins[-1])[1], {pin_xy(PIN_HX_VCC)[1]}, 0)
    bus(BUS_R, TRUNK_Y, pin_xy(even_pins[-1])[1],
        {pin_xy(PIN_FAN_5V)[1], pin_xy(PIN_FAN_GND)[1]}, 1)
    a(f'<circle cx="{BUS_R}" cy="{TRUNK_Y}" r="4.5" fill="{C["disp"]}"/>')
    for q in odd_pins:
        wire([(BUS_L,pin_xy(q)[1]),(L_EDGE,pin_xy(q)[1])],C["disp"],3.2)
    for q in even_pins:
        wire([(BUS_R,pin_xy(q)[1]),(R_EDGE,pin_xy(q)[1])],C["disp"],3.2)
    tag(1012,TRUNK_Y-22,"11 kabel jumper",C["disp"])


    # ---- kipas ----
    y4,y6 = pin_xy(PIN_FAN_5V)[1], pin_xy(PIN_FAN_GND)[1]
    box(1180,690,250,108,"#fef2f2",C["v5"],"Kipas heatsink",["Merah (+) ke pin 4 = 5V","Hitam (-) ke pin 6 = GND"])
    wire([(R_EDGE,y4),(1010,y4),(1010,724),(1180,724)],C["v5"])
    wire([(R_EDGE,y6),(1045,y6),(1045,764),(1180,764)],C["gnd"])
    tag(966,264,f"5V ke pin {PIN_FAN_5V}",C["v5"])
    tag(970,344,f"GND ke pin {PIN_FAN_GND}",C["gnd"])

    # ---- HX711 ----
    box(230,470,300,150,"#fff7ed","#ea580c","Modul HX711",["ADC 24-bit untuk load cell"])
    for name,col,ty in (("VCC",C["v33"],500),("GND",C["gnd"],530),("DT",C["dt"],560),("SCK",C["sck"],590)):
        a(f'<circle cx="530" cy="{ty}" r="6" fill="{col}" stroke="#ffffff" stroke-width="2"/>')
        a(f'<text x="516" y="{ty+5}" text-anchor="end" font-size="12.5" font-weight="700" fill="{col}">{name}</text>')
    y17,y29,y31,y30 = (pin_xy(p)[1] for p in (PIN_HX_VCC,PIN_DT,PIN_SCK,PIN_HX_GND))
    wire([(530,500),(690,500),(690,y17),(L_EDGE,y17)],C["v33"])
    wire([(530,560),(664,560),(664,y29),(L_EDGE,y29)],C["dt"])
    wire([(530,590),(640,590),(640,y31),(L_EDGE,y31)],C["sck"])
    tag(600,490,f"3.3V ke pin {PIN_HX_VCC}",C["v33"])
    tag(614,y29-42,f"DT ke pin {PIN_DT}",C["dt"])
    tag(596,y31+28,f"SCK ke pin {PIN_SCK}",C["sck"])

    # GND HX711 -> pin 30 (kolom genap), memutar lewat bawah
    # Jalur balik pendek: turun, ke kanan, naik di x=960 (kiri dari kabel kipas), lalu masuk pin 30.
    wire([(530,530),(566,530),(566,1120),(960,1120),(960,y30),(R_EDGE,y30)],C["gnd"])
    tag(762,1112,f"GND memutar ke kolom genap (pin {PIN_HX_GND})",C["gnd"])

    # ---- load cell ----
    box(230,720,300,120,"#fafafa","#525252","Load Cell",["Sel beban jembatan Wheatstone"])
    for name,col,lx in (("E+","#dc2626",272),("E-","#171717",342),("A-","#9ca3af",412),("A+","#16a34a",482)):
        wire([(lx,720),(lx,620)],col,6)
        a(f'<circle cx="{lx}" cy="670" r="13" fill="#ffffff" stroke="{col}" stroke-width="2.5"/>')
        a(f'<text x="{lx}" y="675" text-anchor="middle" font-size="12" font-weight="700" fill="{col}">{name}</text>')
    a(f'<text x="380" y="866" text-anchor="middle" font-size="12.5" fill="{C["muted"]}">Merah=E+ &#183; Hitam=E- &#183; Putih=A- &#183; Hijau=A+</text>')

    # ---- tombol ----
    y37,y39 = pin_xy(PIN_BTN)[1], pin_xy(PIN_BTN_GND)[1]
    box(230,900,250,100,"#f0fdf4",C["btn"],"Tombol fisik",["Pull-up internal gpiozero"])
    wire([(480,935),(600,935),(600,y37),(L_EDGE,y37)],C["btn"])
    wire([(480,968),(624,968),(624,y39),(L_EDGE,y39)],C["gnd"])
    tag(540,892,f"GPIO{GPIO_BTN} ke pin {PIN_BTN}",C["btn"])
    tag(548,1016,f"GND ke pin {PIN_BTN_GND}",C["gnd"])
    for yy in (935,968):   # lompatan: kabel bersilangan tanpa tersambung
        a(f'<rect x="558" y="{yy-6}" width="16" height="12" fill="#ffffff"/>')
        a(f'<path d="M566,{yy-11} A 11 11 0 0 1 566,{yy+11}" fill="none" stroke="{C["gnd"]}" stroke-width="4.5"/>')

    # ---- info & peringatan (kanan) ----
    # keterangan warna kotak pin
    KX, KY, KW, KH = 1090, 840, 480, 232
    a(f'<rect x="{KX}" y="{KY}" width="{KW}" height="{KH}" rx="12" fill="#f8fafc" stroke="#94a3b8" stroke-width="2.5"/>')
    a(f'<text x="{KX+KW//2}" y="{KY+27}" text-anchor="middle" font-size="16" font-weight="700" fill="{C["ink"]}">Keterangan kotak pin</text>')
    KEYS = [
        (C["v5"],"#ffffff",None,"Dipakai komponen NutriScan (" + ", ".join(str(n) for n in sorted(USED)) + ")"),
        (C["disp"],"#ffffff",None,"Sinyal display - DITOLAK validator (" + ", ".join(str(n) for n in sorted(DISPLAY_SIGNAL)) + ")"),
        ("#bfdbfe","#60a5fa",None,"Daya/GND display (" + ", ".join(str(n) for n in sorted(DISPLAY_POWER)) + ")"),
        (C["pin"],"#9ca3af",None,"Bebas dipakai (3, 5, 7, 8, 10, 12-16, 20, 25, 32-36, 38, 40)"),
        ("#fee2e2","#dc2626","3 3","EEPROM HAT - DITOLAK validator (" + ", ".join(str(n) for n in sorted(HAT_RESERVED)) + ")"),
    ]
    for i,(f_,st,dh,txt) in enumerate(KEYS):
        ky = KY + 50 + i*29
        da = f' stroke-dasharray="{dh}"' if dh else ""
        a(f'<rect x="{KX+22}" y="{ky-13}" width="30" height="22" rx="5" fill="{f_}" stroke="{st}" stroke-width="1.6"{da}/>')
        a(f'<text x="{KX+62}" y="{ky+4}" font-size="12.5" fill="#374151">{txt}</text>')
    warn(1090,1098,480,150,"#fffbeb","#f59e0b","#78350f","Kabel jumper: jaga tetap pendek",
         ["SPI display berjalan sampai 32 MHz. Kabel jumper panjang atau",
          "tidak terpilin membuat layar berkedip, garis acak, atau putih.",
          "Pakai kabel &lt;20 cm. Bila tetap tidak stabil, turunkan speed SPI",
          "pada overlay display."])
    warn(70,1056,480,124,"#fef2f2","#dc2626","#7f1d1d","HX711 WAJIB 3.3V - JANGAN 5V",
         ["GPIO Raspberry Pi tidak toleran 5V. Memberi VCC dari pin 5V",
          "membuat jalur DT mengirim 5V ke GPIO5 dan merusak SoC",
          "secara permanen."])

    # ---- legenda ----
    LY = 1290
    a(f'<rect x="70" y="{LY}" width="{W-140}" height="166" rx="12" fill="#f9fafb" stroke="{C["line"]}" stroke-width="2"/>')
    a(f'<text x="96" y="{LY+28}" font-size="14" font-weight="700" fill="{C["ink"]}">Legenda kabel</text>')
    leg=[("3.3V (daya HX711)",C["v33"]),("5V (daya kipas)",C["v5"]),("GND (nol bersama)",C["gnd"]),("DT / data HX711",C["dt"]),
         ("SCK / clock HX711",C["sck"]),("Sinyal tombol",C["btn"]),("Kabel jumper display",C["disp"]),("Flex CSI kamera","#94a3b8")]
    for i,(name,col) in enumerate(leg):
        lx = 96 + (i % 4) * 385
        ly = LY + 56 + (i // 4) * 28
        a(f'<line x1="{lx}" y1="{ly}" x2="{lx+40}" y2="{ly}" stroke="{col}" stroke-width="5" stroke-linecap="round"/>')
        a(f'<text x="{lx+52}" y="{ly+5}" font-size="13" fill="#374151">{name}</text>')
    a(f'<text x="96" y="{LY+119}" font-size="12.5" font-weight="700" fill="#166534">Display disambung kabel jumper, bukan ditancapkan: TIDAK perlu stacking header, dan pin 1-26 tetap bisa diakses.</text>')
    a(f'<text x="96" y="{LY+145}" font-size="12.5" font-weight="700" fill="#374151">Alokasi pin ini divalidasi otomatis: load_config() menolak pin sinyal display (GPIO 7-11, 17, 24, 25) dan EEPROM HAT (GPIO 0, 1).</text>')
    a('</svg>')

    return "\n".join(o)


def main() -> int:
    out = _PROJECT_ROOT / "docs" / "img" / "wiring-nutriscan.svg"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_svg(), encoding="utf-8")
    print(f"ditulis {out.relative_to(_PROJECT_ROOT)} ({out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
