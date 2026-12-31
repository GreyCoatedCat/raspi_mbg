"""Per-pin sanity checks for every NutriScan hardware component.

Setiap fungsi di modul ini **murni**: ia menerima hasil pembacaan mentah (probe) dan
mengembalikan ``CheckResult``. Semua akses hardware dilakukan oleh ``scripts/sanity_check.py``,
sehingga logika penilaian di sini dapat diuji penuh tanpa Raspberry Pi.

Batas kemampuan: lihat ``UNVERIFIABLE`` — tidak semua kabel dapat dibuktikan dari software.
"""

from __future__ import annotations

from dataclasses import dataclass, field

PASS = "PASS"
FAIL = "FAIL"
WARN = "WARN"
SKIP = "SKIP"
MANUAL = "MANUAL"

STATUS_ORDER = (FAIL, WARN, MANUAL, SKIP, PASS)

# Peta nomor BCM -> nomor pin fisik pada header 40-pin Raspberry Pi 4.
BCM_TO_PHYSICAL: dict[int, int] = {
    2: 3, 3: 5, 4: 7, 14: 8, 15: 10, 17: 11, 18: 12, 27: 13, 22: 15, 23: 16,
    24: 18, 10: 19, 9: 21, 25: 22, 11: 23, 8: 24, 7: 26, 0: 27, 1: 28, 5: 29,
    6: 31, 12: 32, 13: 33, 19: 35, 16: 36, 26: 37, 20: 38, 21: 40,
}


def physical_pin(bcm: int) -> str:
    """Render a BCM number as its physical header position, e.g. 'pin 37'."""
    pin = BCM_TO_PHYSICAL.get(bcm)
    return f"pin {pin}" if pin else "pin ?"


# HX711 adalah ADC 24-bit bertanda: rentang -8388608..8388607.
HX711_FULL_SCALE = 8_388_607
HX711_RAIL_RATIO = 0.95

UNVERIFIABLE = (
    "Kipas heatsink pada pin 4 (5V) dan pin 6 (GND) tersambung langsung ke rel daya "
    "tanpa jalur GPIO dan tanpa kabel tachometer, sehingga putarannya TIDAK dapat "
    "dideteksi perangkat lunak. Verifikasi kipas hanya bisa dilakukan secara fisik."
)


@dataclass(frozen=True)
class CheckResult:
    """One component/pin verdict, ready to print."""

    component: str
    pins: str
    status: str
    detail: str
    remedy: str = ""


@dataclass
class SanityReport:
    """Aggregate of every check performed in one run."""

    results: list[CheckResult] = field(default_factory=list)

    def add(self, result: CheckResult) -> CheckResult:
        self.results.append(result)
        return result

    @property
    def tallies(self) -> dict[str, int]:
        return {
            status: sum(1 for r in self.results if r.status == status)
            for status in STATUS_ORDER
            if any(r.status == status for r in self.results)
        }

    @property
    def failures(self) -> list[CheckResult]:
        return [r for r in self.results if r.status == FAIL]

    @property
    def exit_code(self) -> int:
        return 1 if self.failures else 0

    @property
    def verdict(self) -> str:
        if self.failures:
            return "ADA KABEL/PIN BERMASALAH"
        if any(r.status == WARN for r in self.results):
            return "JALAN, TAPI ADA PERINGATAN"
        return "SEMUA JALUR TERVERIFIKASI"


# --------------------------------------------------------------------------- daya


def check_power(throttled: str | None) -> CheckResult:
    """Interpret `vcgencmd get_throttled` bit flags into a power-supply verdict."""
    pins = "USB-C PSU"
    if throttled is None:
        return CheckResult(
            "Catu daya", pins, SKIP, "vcgencmd tidak tersedia (bukan Raspberry Pi?)"
        )
    try:
        value = int(throttled.strip().replace("throttled=", ""), 16)
    except ValueError:
        return CheckResult("Catu daya", pins, SKIP, f"Keluaran tidak dikenali: {throttled!r}")

    # Bit daya: 0 = under-voltage kini, 2 = throttle kini, 16/18 = pernah terjadi.
    # Bit termal: 3 = soft temp limit kini, 19 = pernah terjadi.
    if value & 0x1:
        return CheckResult(
            "Catu daya", pins, FAIL, f"Under-voltage SEDANG TERJADI (0x{value:X})",
            "Ganti ke adaptor USB-C resmi 5V/3A; jangan pakai port USB PC.",
        )
    if value & 0x4:
        return CheckResult(
            "Catu daya", pins, FAIL, f"CPU sedang di-throttle (0x{value:X})",
            "Periksa adaptor dan pendinginan.",
        )
    if value & 0x50000:
        return CheckResult(
            "Catu daya", pins, WARN,
            f"Pernah under-voltage/throttle daya sejak boot (0x{value:X})",
            "Pantau; bila berulang saat inferensi, ganti adaptor ke 5V/3A.",
        )
    if value & 0x8:
        return CheckResult(
            "Catu daya", pins, WARN,
            f"Batas suhu lunak SEDANG aktif (0x{value:X}) - ini termal, bukan daya",
            "Pi kepanasan: pastikan kipas pin 4/6 benar-benar berputar.",
        )
    if value & 0x80000:
        return CheckResult(
            "Catu daya", pins, WARN,
            f"Pernah mencapai batas suhu lunak sejak boot (0x{value:X}) - termal, bukan daya",
            "Petunjuk tak langsung kipas mungkin mati. "
            "Periksa kipas secara fisik.",
        )
    return CheckResult("Catu daya", pins, PASS, f"Tegangan & suhu stabil (0x{value:X})")


# ------------------------------------------------------------------------- display


def check_spi_bus(spidev_present: bool) -> CheckResult:
    """SPI0 must be enabled for the display's MOSI/MISO/SCLK pins to do anything."""
    pins = "19 MOSI, 21 MISO, 23 SCLK"
    if spidev_present:
        return CheckResult("Bus SPI0", pins, PASS, "/dev/spidev0.* tersedia")
    return CheckResult(
        "Bus SPI0", pins, FAIL, "/dev/spidev0.0 dan /dev/spidev0.1 tidak ada",
        "Tambahkan 'dtparam=spi=on' di /boot/firmware/config.txt lalu reboot.",
    )


# Driver fbtft selalu dinamai fb_<controller>, misal fb_ili9486 untuk panel ini.
# Framebuffer KMS/HDMI dinamai lain (vc4drmfb, simple-framebuffer), jadi nama driver
# adalah cara yang andal mengenali panel SPI - indeks fb TIDAK andal.
PANEL_DRIVER_PREFIX = "fb_"


def check_display_framebuffer(
    framebuffers: dict[str, str], overlay_installed: bool | None = None
) -> CheckResult:
    """Find the SPI panel by its fbtft driver name, whatever /dev/fbN it landed on.

    Panel bisa menempati fb0 maupun fb1 tergantung urutan pemuatan driver terhadap
    KMS. Mencari 'fb1' saja akan melaporkan gagal pada panel yang sebenarnya hidup.
    """
    pins = "1-26 (display)"
    panels = {
        dev: drv for dev, drv in framebuffers.items() if drv.startswith(PANEL_DRIVER_PREFIX)
    }
    if panels:
        dev, drv = sorted(panels.items())[0]
        return CheckResult(
            "Display 3.5in", pins, PASS, f"Panel SPI aktif di /dev/{dev} (driver {drv})"
        )

    if overlay_installed is False:
        return CheckResult(
            "Display 3.5in", pins, FAIL,
            "Berkas overlay panel tidak ada di /boot/overlays",
            "Raspberry Pi OS tidak memaketkannya. Unduh dari Waveshare lalu salin, "
            "misal: sudo cp waveshare35a.dtbo /boot/overlays/ - kemudian reboot.",
        )

    if framebuffers:
        listed = ", ".join(f"{d}={v}" for d, v in sorted(framebuffers.items()))
        return CheckResult(
            "Display 3.5in", pins, FAIL,
            f"Tidak ada framebuffer fbtft; yang ada: {listed}",
            "Overlay panel gagal dimuat. Cek 'dmesg | grep -i fbtft' dan pastikan "
            "berkas .dtbo-nya ada di /boot/overlays.",
        )

    return CheckResult(
        "Display 3.5in", pins, FAIL,
        "Tidak ada /dev/fb* sama sekali",
        "Bukan soal kabel: overlay panel gagal total. Cek 'dmesg | grep -i fbtft'.",
    )


def check_touch_controller(input_devices: str | None) -> CheckResult:
    """XPT2046 registers itself under the compatible name 'ADS7846 Touchscreen'."""
    pins = "11 TP_IRQ, 26 TP_CS"
    if input_devices is None:
        return CheckResult("Touch XPT2046", pins, SKIP, "/proc/bus/input/devices tidak terbaca")
    haystack = input_devices.lower()
    if "ads7846" in haystack or "xpt2046" in haystack:
        return CheckResult("Touch XPT2046", pins, PASS, "Perangkat sentuh terdaftar di kernel")
    return CheckResult(
        "Touch XPT2046", pins, FAIL, "Tidak ada input device ADS7846/XPT2046",
        "Pasang overlay ads7846 / driver display; cek pin 11 (TP_IRQ) dan 26 (TP_CS).",
    )


def check_kms_overlay(config_txt: str | None) -> CheckResult:
    """Missing vc4-kms-v3d kills the desktop (so VNC) and libcamera (so the camera).

    Prosedur driver fbtft Waveshare mengomentari baris itu. Gejalanya khas:
    SSH tetap jalan, VNC mati, kamera tidak terdeteksi.
    """
    pins = "/boot/firmware/config.txt"
    if config_txt is None:
        return CheckResult("Driver KMS", pins, SKIP, "config.txt tidak terbaca")

    active = [
        ln.strip()
        for ln in config_txt.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    has_kms = any("vc4-kms-v3d" in ln or "vc4-fkms-v3d" in ln for ln in active)
    has_fbtft = any("dtoverlay=waveshare3" in ln or "dtoverlay=tft" in ln for ln in active)

    if has_kms:
        # Keduanya aktif adalah konfigurasi yang DIINGINKAN proyek ini: fbtft
        # menyediakan /dev/fb1 untuk panel, KMS melayani desktop & libcamera.
        if has_fbtft:
            return CheckResult(
                "Driver KMS", pins, PASS,
                "vc4-kms-v3d + overlay panel fbtft sama-sama aktif",
            )
        return CheckResult(
            "Driver KMS", pins, PASS,
            "vc4-kms-v3d aktif (tanpa overlay panel fbtft)",
        )

    return CheckResult(
        "Driver KMS", pins, FAIL,
        "dtoverlay=vc4-kms-v3d TIDAK aktif - desktop/VNC dan kamera akan gagal",
        "Aktifkan kembali baris itu di /boot/firmware/config.txt, komentari overlay "
        "fbtft, lalu reboot. Tampilkan panel lewat fbcp (lihat docs/HARDWARE.md 5.3).",
    )


def check_desktop_session(
    x_displays: list[str], wayland_displays: list[str], hint: str = ""
) -> CheckResult:
    """The panel can be wired perfectly and still show nothing without a desktop."""
    pins = "UI operator"
    if x_displays:
        return CheckResult(
            "Sesi desktop", pins, PASS, f"Soket X tersedia: {', '.join(x_displays)}"
        )
    if wayland_displays:
        return CheckResult(
            "Sesi desktop", pins, WARN,
            f"Hanya sesi Wayland ({', '.join(wayland_displays)}); Tk perlu XWayland",
            hint or "Pasang xwayland, atau jalankan dari terminal di dalam desktop.",
        )
    return CheckResult(
        "Sesi desktop", pins, WARN,
        "Tidak ada sesi desktop; UI operator tidak akan tampil di panel",
        hint or "Mulai desktop di panel: export FRAMEBUFFER=/dev/fb1 && startx",
    )


# -------------------------------------------------------------------------- kamera


def check_camera_detected(camera_count: int | None, error: str | None = None) -> CheckResult:
    """Camera Module 3 enumerating at all proves the 15-pin CSI flex is seated correctly."""
    pins = "Port CSI (flex 15-pin)"
    if error:
        return CheckResult(
            "Camera Module 3", pins, FAIL, f"Gagal membuka stack kamera: {error}",
            "Cek flex di port CAMERA (bukan DISPLAY), kontak emas menghadap HDMI.",
        )
    if camera_count is None:
        return CheckResult("Camera Module 3", pins, SKIP, "picamera2/libcamera tidak terpasang")
    if camera_count <= 0:
        return CheckResult(
            "Camera Module 3", pins, FAIL, "libcamera tidak menemukan kamera",
            "Flex terbalik/longgar, atau tertancap di port DISPLAY. "
            "Matikan Pi sebelum membetulkan.",
        )
    return CheckResult("Camera Module 3", pins, PASS, f"{camera_count} kamera terdeteksi")


def check_camera_frame(pixel_stddev: float | None) -> CheckResult:
    """A captured frame with near-zero variance means a dead sensor or a covered lens."""
    pins = "Port CSI (data lanes)"
    if pixel_stddev is None:
        return CheckResult("Frame kamera", pins, SKIP, "Tidak ada frame untuk diperiksa")
    if pixel_stddev < 1.0:
        return CheckResult(
            "Frame kamera", pins, WARN,
            f"Frame nyaris seragam (stddev {pixel_stddev:.2f})",
            "Lepas tutup lensa / tambah cahaya. Bila tetap rata, curigai flex CSI rusak.",
        )
    return CheckResult(
        "Frame kamera", pins, PASS, f"Frame bervariasi normal (stddev {pixel_stddev:.2f})"
    )


# --------------------------------------------------------------------- load cell


def check_hx711_link(raw_samples: list[float] | None, error: str | None = None) -> CheckResult:
    """Any successful HX711 read proves VCC, GND, DT and SCK are all wired."""
    pins = "17 VCC, 30 GND, 29 DT, 31 SCK"
    if error:
        return CheckResult(
            "HX711 jalur data", pins, FAIL, f"Pembacaan gagal: {error}",
            "Timeout DOUT = salah satu dari VCC/GND/DT/SCK putus. Cek keempatnya. WAJIB 3.3V.",
        )
    if not raw_samples:
        return CheckResult("HX711 jalur data", pins, SKIP, "Tidak ada sampel terbaca")
    return CheckResult(
        "HX711 jalur data", pins, PASS,
        f"{len(raw_samples)} sampel terbaca (VCC/GND/DT/SCK tersambung)",
    )


def check_hx711_not_stuck(raw_samples: list[float] | None) -> CheckResult:
    """A real HX711 always dithers in its low bits; a frozen value means a dead DT line."""
    pins = "29 DT, 31 SCK"
    if not raw_samples or len(raw_samples) < 2:
        return CheckResult("HX711 pin DT", pins, SKIP, "Butuh minimal 2 sampel")
    spread = max(raw_samples) - min(raw_samples)
    if spread == 0:
        return CheckResult(
            "HX711 pin DT", pins, FAIL,
            f"Nilai raw beku di {raw_samples[0]:.0f} untuk {len(raw_samples)} pembacaan",
            "DT tidak berubah sama sekali: cek pin 29 (DT) dan pin 31 (SCK), "
            "atau modul HX711 rusak.",
        )
    return CheckResult(
        "HX711 pin DT", pins, PASS, f"Raw berfluktuasi normal (rentang {spread:.0f})"
    )


def check_loadcell_bridge(raw_samples: list[float] | None) -> CheckResult:
    """A railed ADC means one of the four bridge wires (E+/E-/A+/A-) is broken or swapped."""
    pins = "E+/E- & A+/A- (4 kabel)"
    if not raw_samples:
        return CheckResult("Jembatan load cell", pins, SKIP, "Tidak ada sampel terbaca")
    peak = max(abs(v) for v in raw_samples)
    if peak > HX711_FULL_SCALE * HX711_RAIL_RATIO:
        return CheckResult(
            "Jembatan load cell", pins, FAIL,
            f"ADC mentok di {peak:.0f} (saturasi)",
            "Satu kabel jembatan putus/tertukar. Urutan: Merah=E+, Hitam=E-, Putih=A-, Hijau=A+.",
        )
    return CheckResult(
        "Jembatan load cell", pins, PASS, f"ADC dalam rentang wajar (puncak {peak:.0f})"
    )


def check_loadcell_responds(baseline_g: float | None, loaded_g: float | None,
                            min_delta_g: float = 20.0) -> CheckResult:
    """Interactive: pressing the cell must move the reading, proving A+/A- actually sense."""
    pins = "A+/A- (sinyal jembatan)"
    if baseline_g is None or loaded_g is None:
        return CheckResult(
            "Respons load cell", pins, SKIP, "Uji beban dilewati (mode --auto)"
        )
    delta = abs(loaded_g - baseline_g)
    if delta < min_delta_g:
        return CheckResult(
            "Respons load cell", pins, FAIL,
            f"Berat hanya berubah {delta:.1f} g saat diberi beban",
            "Sinyal A+/A- tidak sampai. Cek kabel putih & hijau, dan baut load cell.",
        )
    return CheckResult("Respons load cell", pins, PASS, f"Berat berubah {delta:.1f} g saat ditekan")


# ---------------------------------------------------------------------- tombol


def check_button(pressed: bool | None, pin_bcm: int = 26) -> CheckResult:
    """Interactive: only an actual press proves the GPIO and its GND return are wired."""
    where = physical_pin(pin_bcm)
    pins = f"{where} (GPIO{pin_bcm}), pin 39 GND"
    if pressed is None:
        return CheckResult("Tombol fisik", pins, SKIP, "Uji tombol dilewati")
    if not pressed:
        return CheckResult(
            "Tombol fisik", pins, FAIL, "Tidak ada penekanan terdeteksi dalam batas waktu",
            f"Cek kabel ke {where} (GPIO{pin_bcm}) dan pin 39 (GND), serta kondisi tombol.",
        )
    return CheckResult("Tombol fisik", pins, PASS, "Penekanan terdeteksi")


def check_button_pin_conflict(pin_bcm: int) -> CheckResult:
    """GPIO17 is the display's TP_IRQ: sharing it makes every touch look like a press."""
    pins = f"GPIO{pin_bcm}"
    if pin_bcm == 17:
        return CheckResult(
            "Alokasi pin tombol", pins, FAIL,
            "pin_tombol=17 bentrok dengan TP_IRQ display (pin 11)",
            "Kembalikan hardware.pin_tombol ke 26 (pin 37) di data/config.json.",
        )
    if pin_bcm in (7, 8, 9, 10, 11, 24, 25):
        return CheckResult(
            "Alokasi pin tombol", pins, FAIL,
            f"GPIO{pin_bcm} dipakai bus SPI display",
            "Pilih GPIO26 (pin 37), atau GPIO16/20/21.",
        )
    if pin_bcm in (0, 1):
        return CheckResult(
            "Alokasi pin tombol", pins, WARN,
            f"GPIO{pin_bcm} dicadangkan untuk EEPROM HAT", "Pilih GPIO26 (pin 37).",
        )
    return CheckResult("Alokasi pin tombol", pins, PASS, f"GPIO{pin_bcm} bebas dari display")


# ------------------------------------------------------------------------- kipas


def check_fan(cpu_temp_c: float | None, operator_confirmed: bool | None) -> CheckResult:
    """The fan sits on raw 5V with no tacho, so only the operator can confirm it spins."""
    pins = "4 (5V), 6 (GND)"
    temp = f"suhu CPU {cpu_temp_c:.1f}°C" if cpu_temp_c is not None else "suhu CPU tidak terbaca"

    if operator_confirmed is True:
        return CheckResult(
            "Kipas heatsink", pins, PASS,
            f"Dikonfirmasi berputar oleh operator ({temp})",
        )
    if operator_confirmed is False:
        return CheckResult(
            "Kipas heatsink", pins, FAIL, f"Operator melaporkan kipas TIDAK berputar ({temp})",
            "Cek kabel merah di pin 4 (5V) dan hitam di pin 6 (GND); "
            "pastikan tidak tertutup display.",
        )
    return CheckResult(
        "Kipas heatsink", pins, MANUAL,
        f"Tidak dapat diuji perangkat lunak ({temp})",
        "Lihat/dengar kipas secara fisik. Tanpa kabel tacho, software tidak bisa membuktikannya.",
    )


# ----------------------------------------------------------------------- laporan


def format_report(report: SanityReport) -> str:
    """Render the full result table plus a remedy list for anything that failed."""
    width = max((len(r.component) for r in report.results), default=10)
    status_w = max(len(s) for s in STATUS_ORDER)
    lines = [f"{'STATUS':<{status_w + 2}} {'KOMPONEN':<{width}}  PIN / KABEL"]
    lines.append("-" * (status_w + width + 36))
    for r in report.results:
        lines.append(f"[{r.status:<{status_w}}] {r.component:<{width}}  {r.pins}")
        lines.append(f"{'':<{status_w + 3}}{r.detail}")

    problems = [r for r in report.results if r.status in (FAIL, WARN)]
    if problems:
        lines.append("\n--- Tindakan yang disarankan ---")
        for r in problems:
            if r.remedy:
                lines.append(f"  [{r.status}] {r.component}: {r.remedy}")
    return "\n".join(lines)
