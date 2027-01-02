# Skematik & Perkabelan NutriScan MBG (Raspberry Pi 4 Model B)

Dokumen ini adalah acuan tunggal perakitan hardware NutriScan MBG: peta 40-pin GPIO, skematik antar-komponen, urutan perakitan, dan prosedur verifikasi.

> [!NOTE]
> **Hardware terkonfirmasi.** Sensor berat = **Load Cell + modul ADC HX711**. Layar = **3.5 inch RPi Display dengan touch controller XPT2046** (resistif, SPI) — dikonfirmasi langsung dari unit yang dipakai.

---

## 1. Daftar Komponen (Bill of Materials)

| # | Komponen | Antarmuka ke Pi | Catatan |
|---|---|---|---|
| 1 | Raspberry Pi 4 Model B (64-bit OS) | — | Minimal 4 GB RAM |
| 2 | **Camera Module 3** | **Konektor CSI** (flex cable 15-pin) | **Tidak memakai GPIO sama sekali** |
| 3 | **3.5 inch RPi Display** (ILI9486 + XPT2046) | **11 kabel jumper** ke header | Tidak ditancapkan langsung |
| 4 | **Load Cell** + modul **HX711** | Pin 17, 29, 30, 31 | Bit-bang, bukan SPI |
| 5 | **Kipas heatsink** | Pin 4 (5V) & 6 (GND) | Langsung ke rel daya |
| 6 | Tombol fisik (opsional) | Pin 37 (GPIO26) & 39 (GND) | Pull-up internal |
| 7 | **Kabel jumper female-female** | — | ±15 buah, **panjang < 20 cm** (§5.3) |
| 8 | Adaptor USB-C **5V / 3A** | — | Jangan pakai daya dari port USB PC |

> [!NOTE]
> **Stacking header tidak diperlukan.** Karena display disambung dengan kabel jumper dan bukan ditancapkan sebagai HAT, seluruh 40 pin header tetap dapat diakses langsung.


## 2. Ilustrasi Perkabelan

![Skematik perkabelan NutriScan MBG pada Raspberry Pi 4](img/wiring-nutriscan.svg)

Gambar di atas menunjukkan posisi fisik setiap pin pada header 40-pin, warna kabel tiap jalur, dan area yang ditutup display.

Kedua ujung sambungan display digambar:

- **Sisi display** — konektor female 26-pin papan digambar utuh. Sebelas lubang yang dipasangi kabel diberi warna biru dan tonjolan kecil mengarah ke Pi; 15 lubang sisanya abu-abu (tidak dipakai). Gunakan ini untuk memastikan Anda menancapkan jumper pada lubang yang benar. **Cari penanda pin 1 pada sablon papan** sebelum menghitung.
- **Sisi Pi** — tiap kabel digambar satu per satu: sebuah *trunk* bercabang menjadi dua bus vertikal (kiri untuk pin kolom ganjil, kanan untuk kolom genap), dan tiap kabel keluar dari bus persis di baris pinnya.

Di tiga titik, bus menyeberangi kabel lain; di sana bus digambar **berbusur menjauhi pin**, yang berarti menyeberang tanpa tersambung.

Setiap kotak pin diberi warna sesuai statusnya:

| Warna kotak | Arti |
|---|---|
| Berwarna penuh (merah/oranye/biru/ungu/hijau/hitam) | Dipakai komponen NutriScan |
| Biru tua | Sinyal display (kabel jumper) — **ditolak** `load_config()` |
| Biru muda | Daya/GND display: pin 1, 2, 9 |
| Abu-abu polos | Bebas dipakai |
| Merah muda garis putus | Jalur EEPROM HAT — **ditolak** `load_config()` |

### Membangun ulang ilustrasi

Ilustrasi **tidak digambar manual**. [`scripts/gen_wiring_svg.py`](../scripts/gen_wiring_svg.py) membangkitkannya dengan membaca pin langsung dari `data/config.example.json`, dan daftar pin terlarang dari `DISPLAY_RESERVED_GPIO` serta `HAT_RESERVED_GPIO` di `nutriscan.core.config`. Jadi gambar tidak dapat melenceng dari konfigurasi yang berlaku.

Setelah mengubah alokasi pin, bangun ulang dengan:

```bash
make wiring
```

Ada test yang gagal bila Anda lupa: `tests/unit/test_wiring_svg.py` membandingkan berkas tersimpan dengan hasil pembangkitan dan melaporkan `"sudah basi; jalankan make wiring"`.

### Diagram alur logis

```mermaid
flowchart TB
    PSU["Adaptor USB-C<br/>5V / 3A"] -->|USB-C| PI

    subgraph PI["Raspberry Pi 4 Model B"]
        CSI["Port CSI<br/>(15-pin FFC)"]
        HDR["Header GPIO 40-pin"]
    end

    CAM["Camera Module 3<br/>IMX708 · autofocus"] ---|"Flex cable CSI-2<br/>TANPA GPIO"| CSI

    HDR -->|"11 kabel jumper<br/>pin 1, 2, 9, 11, 18, 19, 21-24, 26"| LCD["3.5in RPi Display<br/>ILI9486 + XPT2046"]
    HDR -->|"pin 4 = 5V<br/>pin 6 = GND"| FAN["Kipas heatsink"]
    HDR -->|"pin 17 = 3.3V · pin 30 = GND<br/>pin 29 = DT · pin 31 = SCK"| HX["Modul HX711"]
    HDR -->|"pin 37 = GPIO26<br/>pin 39 = GND"| BTN["Tombol fisik"]

    HX ---|"4 kabel jembatan Wheatstone"| LC["Load Cell<br/>(sel beban)"]

    style CAM fill:#e8f5e9,stroke:#2e7d32
    style LCD fill:#e3f2fd,stroke:#1565c0
    style HX fill:#fff3e0,stroke:#ef6c00
    style FAN fill:#fce4ec,stroke:#c2185b
```

---

## 3. Peta Lengkap Header 40-Pin

19 dari 40 pin terpakai; 19 sisanya bebas. Pin 27 & 28 dihindari (EEPROM HAT).

| Pin | Nama | Dipakai oleh | | Pin | Nama | Dipakai oleh |
|---:|---|---|---|---:|---|---|
| **1** | 3.3V | **Display** — logic | | **2** | 5V | **Display** — daya |
| 3 | GPIO2 SDA | — bebas | | **4** | 5V | **Kipas (+)** |
| 5 | GPIO3 SCL | — bebas | | **6** | GND | **Kipas (−)** |
| 7 | GPIO4 | — bebas | | 8 | GPIO14 TXD | — bebas |
| **9** | GND | **Display** — GND | | 10 | GPIO15 RXD | — bebas |
| **11** | GPIO17 | **Display** `TP_IRQ` | | 12 | GPIO18 | — bebas *(lihat §5.3)* |
| 13 | GPIO27 | — bebas | | 14 | GND | — bebas |
| 15 | GPIO22 | — bebas | | 16 | GPIO23 | — bebas |
| **17** | 3.3V | **HX711 VCC** | | **18** | GPIO24 | **Display** `LCD_RS` |
| **19** | GPIO10 MOSI | **Display** MOSI | | 20 | GND | — bebas |
| **21** | GPIO9 MISO | **Display** MISO | | **22** | GPIO25 | **Display** `RST` |
| **23** | GPIO11 SCLK | **Display** SCLK | | **24** | GPIO8 CE0 | **Display** `LCD_CS` |
| 25 | GND | — bebas | | **26** | GPIO7 CE1 | **Display** `TP_CS` |
| 27 | GPIO0 ID_SD | ⛔ EEPROM HAT | | 28 | GPIO1 ID_SC | ⛔ EEPROM HAT |
| **29** | GPIO5 | **HX711 DT** | | **30** | GND | **HX711 GND** |
| **31** | GPIO6 | **HX711 SCK** | | 32 | GPIO12 | — bebas |
| 33 | GPIO13 | — bebas | | 34 | GND | — bebas |
| 35 | GPIO19 | — bebas | | 36 | GPIO16 | — bebas |
| **37** | GPIO26 | **Tombol fisik** | | 38 | GPIO20 | — bebas |
| **39** | GND | **Tombol GND** | | 40 | GPIO21 | — bebas |


## 4. Status Konflik Pin

> [!NOTE]
> **Tidak ada konflik pin pada konfigurasi ini.** Keempat komponen memakai pin yang sepenuhnya terpisah. Bagian ini menjelaskan mengapa, dan pengaman apa yang mencegahnya kembali.

### Mengapa tidak ada konflik

Display 3.5 inci dirancang untuk ditancapkan langsung dan secara fisik menutupi pin 1–26. **Karena di sini ia disambung dengan kabel jumper**, hanya 11 pin yang benar-benar terpakai, dan sisanya tetap terbuka:

- Display memakai pin **1, 2, 9, 11, 18, 19, 21, 22, 23, 24, 26**
- Rel daya yang terduplikasi (pin 4 dan 17 untuk 5V/3.3V; pin 6, 14, 20, 25 untuk GND) **tidak perlu dikabel** — cukup satu per rel. Pin-pin itu jadi bebas untuk komponen lain.
- Itulah sebabnya kipas bisa memakai pin **4 & 6**, dan HX711 bisa memakai pin **17** untuk 3.3V, tanpa berebut dengan display.

> [!IMPORTANT]
> Kalau suatu saat display ditancapkan langsung sebagai HAT, konflik ini muncul kembali dan **stacking header 2×20 menjadi wajib** — sebab pin 5V hanya ada di pin 2 & 4 dan 3.3V hanya di pin 1 & 17, semuanya di bawah display.

### Pengaman otomatis

`load_config()` memvalidasi ketiga pin hardware dan **menolak startup** bila ada yang bentrok:

| Daftar | GPIO (BCM) | Pin fisik | Alasan |
|---|---|---|---|
| `DISPLAY_RESERVED_GPIO` | 7, 8, 9, 10, 11, 17, 24, 25 | 26, 24, 21, 19, 23, 11, 18, 22 | Sinyal display |
| `HAT_RESERVED_GPIO` | 0, 1 | 27, 28 | EEPROM HAT |

Contoh penolakan:

```
ConfigError: 'hardware.pin_tombol' = GPIO17 bentrok dengan TP_IRQ display (pin 11).
Pakai GPIO bebas seperti 26 (pin 37), 16 (pin 36), 20 (pin 38) atau 21 (pin 40).
Lihat docs/HARDWARE.md.
```

Berlaku untuk `pin_loadcell_dt` dan `pin_loadcell_sck` juga, bukan hanya tombol.

### Catatan historis

Tombol fisik dulu disetel ke GPIO17 (pin 11), yang juga dipakai display sebagai `TP_IRQ` — jalur interrupt sentuh XPT2046 yang ditarik LOW setiap layar disentuh. Akibatnya setiap sentuhan terbaca sebagai penekanan tombol. Sejak itu tombol dipindah ke **GPIO26 (pin 37)** dan validator di atas mencegahnya terulang.


## 5. Skematik Per-Komponen

### 5.1 Camera Module 3 → Port CSI

Camera Module 3 **tidak tersambung ke GPIO**. Ia memakai flex cable CSI-2 15-pin ke port **CAMERA** Pi 4 (port di antara jack audio dan port HDMI, bukan port DISPLAY).

```mermaid
flowchart LR
    CAM["Camera Module 3<br/>sensor IMX708"]
    FFC["Flex cable 15-pin<br/>kontak emas"]
    PORT["Port CAMERA Pi 4<br/>(bukan port DISPLAY)"]
    CAM --- FFC --- PORT
```

| Hal | Ketentuan |
|---|---|
| Port tujuan | **CAMERA** (dekat jack audio 3.5mm), **bukan** DISPLAY (dekat slot microSD) |
| Arah flex cable di sisi Pi | **Kontak emas menghadap port HDMI**; sisi biru menghadap port Ethernet/USB |
| Arah flex cable di sisi kamera | Kontak emas menghadap **papan kamera (sisi lensa)**; sisi biru menjauhi papan |
| Pemasangan | Tarik klip hitam ke atas → masukkan flex tegak lurus sampai mentok → tekan klip turun |
| Keamanan | **Pasang/lepas hanya saat Pi mati total dan adaptor dicabut** |

> [!WARNING]
> Camera Module 3 **hanya didukung tumpukan `libcamera`/`picamera2`** pada Raspberry Pi OS Bookworm 64-bit. Stack kamera lama (`raspistill`, `start_x=1`) **tidak akan mendeteksinya**. Proyek ini sudah memakai `picamera2`, jadi tidak perlu perubahan kode.

### 5.2 Load Cell → HX711 → Raspberry Pi

**Tahap 1 — Load Cell (4 kabel) ke terminal HX711:**

| Kabel Load Cell | Terminal HX711 | Fungsi |
|---|---|---|
| 🔴 Merah | `E+` | Eksitasi + |
| ⚫ Hitam | `E−` | Eksitasi − |
| ⚪ Putih | `A−` | Sinyal jembatan − |
| 🟢 Hijau | `A+` | Sinyal jembatan + |

**Tahap 2 — HX711 ke header Pi:**

| Pin HX711 | Pin fisik Pi | BCM | Kunci config |
|---|---|---|---|
| `VCC` | **Pin 17 (3.3V)** | — | — |
| `GND` | **Pin 30 (GND)** | — | — |
| `DT` / `DOUT` | **Pin 29** | GPIO 5 | `hardware.pin_loadcell_dt: 5` |
| `SCK` / `PD_SCK` | **Pin 31** | GPIO 6 | `hardware.pin_loadcell_sck: 6` |

```mermaid
flowchart LR
    LC["Load Cell"]
    HX["Modul HX711"]
    PI["Header Pi 4"]

    LC -->|"Merah -> E+"| HX
    LC -->|"Hitam -> E-"| HX
    LC -->|"Putih -> A-"| HX
    LC -->|"Hijau -> A+"| HX

    HX -->|"VCC -> pin 17 (3.3V)"| PI
    HX -->|"GND -> pin 30"| PI
    HX -->|"DT  -> pin 29 (GPIO5)"| PI
    HX -->|"SCK -> pin 31 (GPIO6)"| PI
```

> [!CAUTION]
> **WAJIB 3.3V — JANGAN 5V.** Pin GPIO Raspberry Pi 4 bekerja pada 3.3V dan **tidak toleran 5V**. Memberi `VCC` HX711 dari pin 5V membuat jalur `DT` mengirim 5V ke GPIO5 dan dapat **merusak permanen** pin GPIO atau SoC.

### 5.3 Display 3.5 inch → 11 Kabel Jumper

Papan display punya header female 26-pin yang dirancang mate 1:1 dengan header Pi. Karena di sini disambung dengan kabel, **pemetaannya tetap 1:1: pin display N → pin Pi N.** Dari 26 pin itu, hanya 11 yang perlu dikabel.

| # | Pin display | Pin Pi | Sinyal | Fungsi |
|---:|---:|---:|---|---|
| 1 | 1 | **1** | `3.3V` | Daya logic |
| 2 | 2 | **2** | `5V` | Daya papan & backlight |
| 3 | 6 / 9 / 14 / 20 / 25 | **9** | `GND` | Ground bersama — cukup **satu** |
| 4 | 11 | **11** | `TP_IRQ` | Interrupt sentuh (GPIO17) |
| 5 | 18 | **18** | `LCD_RS` | Pilih register data/perintah (GPIO24) |
| 6 | 19 | **19** | `MOSI` | SPI data ke display (GPIO10) |
| 7 | 21 | **21** | `TP_SO` | SPI data dari touch (GPIO9) |
| 8 | 22 | **22** | `RST` | Reset (GPIO25) |
| 9 | 23 | **23** | `SCLK` | SPI clock (GPIO11) |
| 10 | 24 | **24** | `LCD_CS` | Chip select LCD (GPIO8) |
| 11 | 26 | **26** | `TP_CS` | Chip select touch (GPIO7) |

> [!IMPORTANT]
> **Hitung pin display dari penanda pin 1 pada sablon papan**, bukan dari arah pandang Anda. Konektor female mudah terbalik: salah hitung membuat `3.3V` masuk ke jalur sinyal. Ilustrasi di §2 menggambarkan konektor ini lengkap dengan 11 lubang yang dipakai.

> [!IMPORTANT]
> **Butuh 3.3V DAN 5V dua-duanya.** Papan ini memakai 5V untuk backlight/catu papan dan 3.3V untuk logic. Memberi salah satu saja adalah penyebab umum layar menyala putih polos atau tidak menyala sama sekali.

#### Pin yang TIDAK perlu dikabel

Papan menyediakan beberapa titik untuk rel yang sama. Cukup sambungkan satu, sisanya biarkan:

| Pin display | Sama dengan | Status |
|---|---|---|
| 17 | pin 1 (3.3V) | Lewati — pin 17 Pi dipakai HX711 |
| 4 | pin 2 (5V) | Lewati — pin 4 Pi dipakai kipas |
| 6, 14, 20, 25 | pin 9 (GND) | Lewati — pin 6 Pi dipakai kipas |
| 3, 5, 7, 8, 10, 12, 13, 15, 16 | — | NC, tidak dipakai display |

> [!WARNING]
> **Kabel jumper harus pendek.** Bus SPI display berjalan sampai 32 MHz. Kabel panjang atau tidak tertata membuat layar berkedip, menampilkan garis acak, atau putih polos. Pakai kabel **di bawah 20 cm**, dan satukan jalur `MOSI`, `SCLK`, `MISO` berdekatan dengan kabel GND. Bila masih tidak stabil, turunkan kecepatan SPI lewat parameter `speed` pada overlay display.

> [!CAUTION]
> **Overlay `waveshare35a` dapat mematikan desktop, VNC, dan kamera.** Driver fbtft itu menuntut `dtoverlay=vc4-kms-v3d` dinonaktifkan, padahal:
> - Kompositor desktop Bookworm (wayfire/labwc) **butuh** KMS — tanpanya tidak ada sesi Wayland, sehingga **VNC gagal terhubung**.
> - **Camera Module 3 juga butuh KMS** lewat `libcamera`.
>
> Untuk proyek ini — yang memakai kamera *dan* VNC — jangan tempuh jalur itu. Pakai **fbcp** (§di bawah).

#### Jalur yang dipakai proyek ini: fbcp (KMS tetap hidup)

Biarkan desktop berjalan normal di KMS, lalu salin isinya ke panel SPI. Kamera, VNC, dan layar sama-sama hidup.

Di `/boot/firmware/config.txt`, **pertahankan** baris KMS dan tambahkan SPI saja:

```ini
dtparam=spi=on
dtoverlay=vc4-kms-v3d
max_framebuffers=2
```

Pasang panel sebagai framebuffer kedua tanpa mematikan KMS, lalu bangun fbcp:

```bash
sudo apt-get install -y cmake git
git clone https://github.com/tasanakorn/rpi-fbcp && cd rpi-fbcp && mkdir -p build && cd build
cmake .. && make && sudo install fbcp /usr/local/bin/fbcp
```

Jalankan otomatis saat boot (`/etc/rc.local` sebelum `exit 0`, atau unit systemd sendiri):

```bash
fbcp &
```

#### Jika Anda terlanjur memakai overlay fbtft dan VNC mati

Kembalikan dulu agar desktop hidup lagi:

```bash
sudo nano /boot/firmware/config.txt
```

Beri tanda `#` pada baris `dtoverlay=waveshare35a` (atau varian lain), pastikan `dtoverlay=vc4-kms-v3d` **tidak** dikomentari, lalu `sudo reboot`.

> [!NOTE]
> Tabel overlay di bawah tetap dicantumkan sebagai rujukan varian papan, tetapi hanya relevan bila Anda menjalankan panel **tanpa** desktop dan **tanpa** kamera.

#### Menampilkan UI NutriScan di layar ini

Dengan fbcp berjalan, desktop tampil di panel SPI sekaligus tetap ada di `/dev/fb0`, sehingga VNC dan kamera tidak terganggu. Aplikasi menggambar UI operatornya ke desktop itu.

> [!WARNING]
> Jangan taruh `startx` di `~/.bash_profile`. Berkas itu dieksekusi **setiap login termasuk SSH**, sehingga sesi SSH ikut mencoba menjalankan X dan bisa menggantung. Biarkan desktop dimulai oleh display manager seperti biasa.

Uji dulu tanpa hardware apa pun:

```bash
make test-display
```

Perintah itu menampilkan setiap state (SIAP, MENIMBANG, MEMINDAI, MENGIRIM, SELESAI, dan layar error) dengan data contoh. Tekan `q` atau `Esc` di jendela untuk berhenti. Tanpa desktop aktif, skripnya otomatis mencetak isi tiap layar ke terminal, jadi tetap berguna lewat SSH.

> [!NOTE]
> **Pinout ini sama untuk ketiga varian Waveshare.** Wiki resmi 3.5inch RPi LCD **(A)**, **(B)**, dan **(C)** mendefinisikan pemetaan 26-pin yang **identik** — termasuk `TP_IRQ` di pin 11 dan `TP_CS` di pin 26. Karena touch controller unit Anda sudah dikonfirmasi **XPT2046**, tabel di atas berlaku apa pun variannya.
>
> Yang berbeda antar varian hanyalah **nama overlay driver**:
>
> | Varian | Overlay di `config.txt` |
> |---|---|
> | 3.5inch RPi LCD (A) | `dtoverlay=waveshare35a` |
> | 3.5inch RPi LCD (B) — lama | `dtoverlay=waveshare35b` |
> | 3.5inch RPi LCD (B) — Rev2.0 | `dtoverlay=waveshare35b-v2` |
> | 3.5inch RPi LCD (C) | `dtoverlay=waveshare35c` |
>
> Kenali Rev2.0 dari sablon di sisi belakang papan. Di X11, touch XPT2046 dikenali dengan nama produk **`ADS7846 Touchscreen`** (chip kompatibel) — gunakan nama itu pada `99-calibration.conf` saat kalibrasi sentuh.

> [!WARNING]
> **Backlight PWM memakai GPIO18 (pin 12).** Secara bawaan pin 12 bebas, tetapi bila Anda menjembatani pad resistor 0Ω di belakang display untuk mengaktifkan peredupan backlight, **GPIO18 ikut terpakai** dan perlu satu kabel tambahan ke pin 12.


### 5.4 Kipas Heatsink → Pin 4 & 6

| Kabel kipas | Pin fisik Pi | Keterangan |
|---|---|---|
| 🔴 Merah (+) | **Pin 4** | 5V |
| ⚫ Hitam (−) | **Pin 6** | GND |

Kipas 5V tersambung langsung ke rel daya, jadi **berputar terus** tanpa kendali PWM. Bila nanti ingin kipas berbasis suhu, pindahkan kabel merah ke pin 2 (5V) dan tambahkan transistor/MOSFET yang digerbang oleh GPIO bebas (misal GPIO12/pin 32, yang mendukung PWM).

### 5.5 Tombol Fisik → Pin 37 & 39

| Terminal tombol | Pin fisik Pi | BCM |
|---|---|---|
| Kaki 1 | **Pin 37** | GPIO 26 |
| Kaki 2 | **Pin 39** | GND |

Tidak perlu resistor eksternal — driver memakai *internal pull-up* `gpiozero`, sehingga tombol cukup menghubungkan GPIO26 ke GND saat ditekan.

---

## 5.6 UI Operator di Layar 3.5 Inci

Aplikasi menggambar status sistem ke panel secara langsung, tanpa browser. Satu layar per state:

| State | Badge | Isi layar |
|---|---|---|
| `IDLE` | **SIAP** (abu-abu) | Ajakan meletakkan nampan + ringkasan hasil scan sebelumnya |
| `STABILIZING` | **MENIMBANG** (oranye) | Berat berjalan + hitungan detik stabilisasi |
| `PROCESSING` | **MEMINDAI** (biru) | Berat terkunci selagi NCNN bekerja |
| `SENDING` | **MENGIRIM** (ungu) | Komponen teratas selagi disimpan & dikirim |
| `COOLDOWN` | **SELESAI** (hijau) | Jumlah komponen, proporsi, estimasi gram, total kalori |
| error apa pun | **GAGAL** (merah) | Pesan kesalahan memenuhi layar |

Bila deteksi menunjukkan piring tertutup sebagian, baris peringatan merah selalu ditampilkan — ia menggeser satu baris komponen, bukan ikut terpotong.

### Dua backend render

| Backend | Cara kerja | Butuh desktop? |
|---|---|---|
| `framebuffer` | Menulis piksel langsung ke `/dev/fbN` panel | **Tidak** |
| `tk` | Jendela Tk fullscreen di sesi X | Ya, beserta `DISPLAY` |
| `auto` *(bawaan)* | Coba framebuffer dulu, jatuh ke Tk bila tak ada panel | — |

**Pakai `framebuffer` untuk unit produksi.** Ia tidak bergantung pada sesi desktop, `DISPLAY`, maupun VNC: panel tetap menyala walau Pi boot ke CLI.

Panel dikenali dari **nama driver**, bukan nomor perangkat. Semua driver fbtft berawalan `fb_` (panel ini `fb_ili9486`), sedangkan framebuffer KMS bernama lain seperti `vc4drmfb`. Ini penting karena panel bisa mendarat di `fb0` maupun `fb1` tergantung urutan pemuatan driver terhadap KMS — mencari `fb1` saja akan keliru melaporkan panel sehat sebagai rusak.

Format piksel dipilih dari `bits_per_pixel` perangkat: RGB565 untuk 16 bpp (panel ini), BGRX untuk 32 bpp.

> [!IMPORTANT]
> Backend framebuffer menulis ke `/dev/fbN`, jadi penggunanya **harus anggota grup `video`**:
>
> ```bash
> sudo usermod -aG video $USER && newgrp video
> ```
>
> Unit systemd sudah menyertakan `SupplementaryGroups=gpio video`.

Coba di panel tanpa hardware lain:

```bash
make test-display HOLD=--no-hold
```

Paksa satu backend tertentu:

```bash
./venv.sh python scripts/test_display.py --backend framebuffer
```

### Pengaturan

```json
{
  "display": {
    "enabled": true,
    "backend": "auto",
    "width": 480,
    "height": 320,
    "fullscreen": true,
    "refresh_hz": 4.0,
    "debug": false,
    "debug_preview_hz": 2.0
  }
}
```

`width`/`height`/`fullscreen` hanya dipakai backend `tk`; backend framebuffer mengambil geometri dari perangkat panel itu sendiri.

Setel `enabled: false` untuk menjalankan sistem tanpa layar (misal unit produksi headless), atau jalankan sekali saja tanpa layar dengan `python main.py --no-display`. Layar **tidak pernah menjatuhkan aplikasi**: bila Tk atau desktop tidak tersedia, sistem mencatat peringatan dan terus berjalan.

### Mode debug: tangkapan kamera di layar

Dengan `display.debug` menyala, **gambar kamera itu sendiri yang mengisi panel**.
Bilah status dan baris diagnostik digambar tembus pandang di atasnya, jadi gambar
tetap terlihat di baliknya.

```bash
python main.py --debug-display
```

atau permanen lewat config:

```json
{ "display": { "debug": true, "debug_preview_hz": 2.0 } }
```

**Gambar yang ditampilkan mengikuti state**, sehingga layar selalu memberi tahu apa
yang sebenarnya dilihat sistem:

| State | Label di gambar | Isi gambar |
|---|---|---|
| `IDLE`, `STABILIZING` | **LIVE** | Frame kamera langsung, diambil `debug_preview_hz` kali per detik |
| `PROCESSING` | **FRAME SCAN** | Frame persis yang sedang dianalisis NCNN |
| `SENDING`, `COOLDOWN` | **HASIL AI** | Frame beranotasi, lengkap dengan mask/segmentasi hasil deteksi |

Susunan layarnya:

* **Bilah atas** — badge state di kiri, berat berjalan di kanan.
* **Lencana melayang** di bawahnya — `DEBUG` beserta asal gambar (`LIVE`,
  `FRAME SCAN`, atau `HASIL AI`).
* **Bilah bawah** — judul state, satu baris isi (peringatan oklusi selalu menang
  atas baris komponen), lalu tiga baris diagnostik: state + berat + lama stabil;
  asal, resolusi & umur frame; waktu inferensi AI dan ambang confidence model.

Gambar **di-letterbox, bukan dipotong**: untuk alat diagnosis, melihat seluruh
bidang pandang kamera lebih penting daripada memenuhi layar tanpa sisa. Sumber 4:3
pada panel 3:2 karena itu menyisakan bilah gelap di kiri dan kanan — itu normal,
bukan tanda gambar terpotong.

> [!NOTE]
> Hanya **CamThread** yang boleh menyentuh kamera. Frame preview diambil di thread
> itu juga, lalu disalin ke thread layar — bukan di-capture ulang dari thread layar.
> Preview juga berhenti sendiri selama scan berlangsung, sehingga mode debug tidak
> pernah berebut kamera dengan pipeline deteksi.

> [!IMPORTANT]
> Mode debug membuat kamera bekerja terus-menerus. Biarkan `debug: false` pada unit
> lapangan; ini alat diagnosis, bukan tampilan operasional. Turunkan
> `debug_preview_hz` (minimal 0.2) bila Pi terasa panas atau berat.

Pada backend `tk`, mode debug memerlukan **ImageTk**:

```bash
sudo apt install python3-pil.imagetk
```

Tanpa paket itu layar debug tetap tampil, tapi tanpa gambar kamera, dan alasannya
dicatat di log. Backend `framebuffer` tidak memerlukannya.

Mencoba tata letaknya tanpa kamera sama sekali (frame sintetis bergerak):

```bash
make test-display-debug HOLD=--no-hold
```

### Autostart systemd

`deploy/setup_autostart.sh` menyisipkan `DISPLAY` dan `XAUTHORITY` ke unit systemd, karena service tanpa keduanya berjalan tanpa akses layar dan panel tidak akan menampilkan apa pun. Skrip memakai `DISPLAY` sesi Anda saat ini (default `:0`); timpa bila perlu:

```bash
DISPLAY=:0 ./deploy/setup_autostart.sh
```

---

## 5.7 Mematikan Keyboard Layar Otomatis

Begitu panel sentuh XPT2046 terdaftar sebagai perangkat input, Raspberry Pi OS menganggap sistem punya layar sentuh dan **memunculkan keyboard virtual otomatis** setiap kali ada kolom teks terfokus. Pada alat dapur ini perilaku tersebut mengganggu: keyboard menutupi UI operator.

Cek dulu mana yang terpasang:

```bash
systemctl --user list-unit-files | grep -iE 'squeek|keyboard'; echo "---"; command -v squeekboard matchbox-keyboard wvkbd-mobintl; echo "---"; grep -i keyboard ~/.config/wf-panel-pi.ini 2>/dev/null
```

**Bookworm / Wayland (paling umum)** — keyboardnya Squeekboard:

```bash
systemctl --user stop squeekboard && systemctl --user mask squeekboard
```

Lewat antarmuka: *Preferences → Raspberry Pi Configuration → Display → On-screen keyboard → **Never***.

**X11 / matchbox-keyboard:**

```bash
rm -f ~/.config/autostart/matchbox-keyboard.desktop /etc/xdg/autostart/matchbox-keyboard.desktop
```

Keyboard fisik lewat SSH tetap berfungsi normal; yang dimatikan hanya keyboard virtual di panel.

> [!NOTE]
> Backend `framebuffer` tidak terpengaruh sama sekali — ia menggambar langsung ke panel di luar desktop, sehingga keyboard virtual tidak pernah menimpanya. Langkah ini hanya perlu bila Anda memakai backend `tk`, atau agar desktop di panel tetap bersih.

---

## 6. Anggaran Daya

| Beban | Arus tipikal | Puncak |
|---|---:|---:|
| Raspberry Pi 4 (CPU 4 core terpakai penuh saat inferensi NCNN) | ~1200 mA | ~1500 mA |
| 3.5 inch Display + backlight | ~150 mA | ~200 mA |
| Camera Module 3 | ~250 mA | ~300 mA |
| Kipas heatsink 5V | ~100 mA | ~200 mA |
| HX711 + Load Cell | ~2 mA | ~2 mA |
| **Total** | **~1.7 A** | **~2.2 A** |

Gunakan **adaptor USB-C resmi 5V/3A**. Margin di atas sudah memperhitungkan lonjakan saat keempat core dipakai inferensi bersamaan dengan backlight menyala penuh.

Tanda daya kurang: ikon petir di layar, `vcgencmd get_throttled` ≠ `0x0`, atau Pi reboot sendiri saat inferensi dimulai.

```bash
vcgencmd get_throttled
```

---

## 7. Urutan Perakitan

> [!CAUTION]
> Lakukan **seluruh** langkah 2–6 dengan Pi **mati total dan adaptor tercabut**. Memasang flex cable kamera atau mencolok HX711 pada Pi yang menyala berisiko merusak board.

1. Cabut adaptor. Pastikan LED PWR padam.
2. Tempel heatsink pada SoC.
3. Pasang **flex cable Camera Module 3** ke port CAMERA (perhatikan arah kontak emas, §5.1).
4. Rakit **Load Cell → HX711** (4 kabel), lalu **HX711 → pin 17, 29, 30, 31**.
5. Pasang **11 kabel jumper display** sesuai tabel §5.3. Kerjakan satu per satu sambil dicentang — tertukar satu kabel saja membuat layar putih polos.
6. Pasang **kabel kipas** ke pin 4 (merah) dan pin 6 (hitam), lalu **tombol** ke pin 37 dan 39 bila dipakai.
7. Rapikan kabel: ikat jalur SPI display agar pendek dan tidak menjuntai (§5.3).
8. Periksa ulang: tidak ada kabel telanjang bersentuhan, tidak ada pin bengkok, tidak ada dua kabel pada satu pin.
9. Colok adaptor 5V/3A, nyalakan.


## 8. Sanity Check Otomatis Tiap Pin & Kabel

```bash
make sanity
```

Perintah ini memeriksa setiap jalur satu per satu dan menahan hasilnya di layar. Gunakan `make sanity-auto` untuk melewati uji yang butuh operator.

### Apa yang BISA dibuktikan perangkat lunak

| Jalur / Pin | Cara pembuktian | Arti bila gagal |
|---|---|---|
| Catu daya USB-C | Bit `vcgencmd get_throttled` | Adaptor kurang kuat, atau Pi kepanasan |
| Pin 19/21/23 (SPI0) | `/dev/spidev0.*` ada | `dtparam=spi=on` belum aktif |
| Pin 1–26 display | `/dev/fb1` muncul | Overlay display salah/tidak dimuat |
| Pin 11 `TP_IRQ` + pin 26 `TP_CS` | Input device `ADS7846` terdaftar | Driver sentuh atau kabel header bermasalah |
| Flex CSI kamera | `libcamera` menghitung kamera | Flex terbalik, longgar, atau salah port |
| Lajur data CSI | Simpangan baku piksel frame | Sensor mati atau flex rusak (frame rata) |
| Pin 17, 30, 29, 31 (HX711) | Pembacaan raw berhasil tanpa timeout | Salah satu dari VCC/GND/DT/SCK putus |
| Pin 29 `DT` | Nilai raw berfluktuasi antar pembacaan | DT beku → kabel putus atau modul rusak |
| 4 kabel jembatan load cell | ADC tidak saturasi di ±8.388.607 | Satu kabel E+/E−/A+/A− putus atau tertukar |
| Sinyal A+/A− | Berat berubah saat diberi beban *(interaktif)* | Kabel putih/hijau tidak menghantar sinyal |
| Alokasi `pin_tombol` | Dibandingkan dengan pin milik display | Bentrok dengan `TP_IRQ` atau bus SPI |
| Pin tombol + pin 39 GND | Penekanan terdeteksi *(interaktif)* | Kabel tombol putus atau pin salah |

### Apa yang TIDAK bisa dibuktikan perangkat lunak

> [!WARNING]
> **Kipas heatsink pada pin 4 (5V) dan pin 6 (GND) tidak dapat diuji dari software.** Kipas tersambung langsung ke rel daya — tidak lewat GPIO, dan kipas 2-kabel tidak punya jalur tachometer. Tidak ada cara bagi program untuk mengetahui apakah baling-balingnya benar-benar berputar.
>
> Karena itu statusnya **`MANUAL`**: skrip menampilkan suhu CPU saat ini lalu meminta Anda memastikan sendiri secara fisik. Statusnya tidak pernah menggagalkan pengecekan.
>
> Satu petunjuk **tidak langsung** tetap dilaporkan: bila `vcgencmd get_throttled` menunjukkan Pi pernah mencapai batas suhu lunak (bit `0x80000`), itu tanda kuat pendinginan kurang — dan sanity check akan menyebutkan kipas pada saran perbaikannya.

Keterbatasan lain yang jujur perlu disebut:

- **Pin daya (1, 2, 4, 17) dan GND** hanya terbukti secara tidak langsung: bila komponen yang memakainya merespons, berarti relnya hidup.
- **Pin NC display** (3, 5, 7, 8, 10, 12, 13, 15, 16) tidak diuji karena memang tidak dipakai.
- **Kualitas kalibrasi** bukan urusan sanity check — berat bisa terbaca tapi salah nilainya. Jalankan `make calibrate` untuk itu.

### Status yang dipakai

| Status | Arti | Memengaruhi exit code? |
|---|---|---|
| `PASS` | Jalur terbukti berfungsi | — |
| `FAIL` | Jalur terbukti bermasalah | **Ya**, exit code 1 |
| `WARN` | Berfungsi, tapi ada gejala perlu diperhatikan | Tidak |
| `SKIP` | Tidak dapat diuji di lingkungan ini | Tidak |
| `MANUAL` | Perlu verifikasi fisik operator | Tidak |

---

## 9. Verifikasi Setelah Perakitan

Jalankan pengecekan komponen — hasilnya tertahan di layar sampai Anda tutup (lihat [README §Pengecekan Komponen](../README.md#pengecekan-komponen-hasil-ditahan-di-layar)):

```bash
make check-env
```

```bash
make test-loadcell
```

```bash
make test-camera
```

| Gejala | Kemungkinan penyebab | Tindakan |
|---|---|---|
| `make test-loadcell` menampilkan Raw ADC konstan / tidak berubah | DT atau SCK tertukar, atau HX711 tidak dapat 3.3V | Periksa pin 29/31 dan VCC di pin 17 |
| Berat melompat liar / tidak stabil | Kabel load cell longgar, atau VCC dari 5V | Periksa 4 kabel jembatan; pastikan **3.3V** |
| Berat terbaca tapi nilainya salah | Belum dikalibrasi | Jalankan `make calibrate` |
| Kamera tidak terdeteksi | Flex terbalik, atau salah port (DISPLAY, bukan CAMERA) | Ulangi §5.1; cek `rpicam-hello --list-cameras` |
| Layar putih / gelap total | `dtoverlay` salah atau SPI belum aktif | Cek `/boot/firmware/config.txt` (§5.3) |
| Sentuhan layar meleset / tombol fisik memicu sendiri | `pin_tombol` disetel ulang ke pin milik display | `load_config()` akan menolaknya; kembalikan ke 26 |
| Ikon petir muncul di layar | Daya kurang | Ganti adaptor ke 5V/3A resmi |

Bila daftar kamera kosong, cek `/boot/firmware/config.txt`:

- Modul resmi Raspberry Pi: `camera_auto_detect=1`.
- Modul tiruan/pihak ketiga yang tidak terdeteksi otomatis: `camera_auto_detect=0` lalu tambahkan `dtoverlay=` sesuai sensornya (`ov5647`, `imx219`, atau `imx708`).

Reboot setelah mengubahnya. `dmesg | grep -iE "imx|ov5647"` menunjukkan apakah driver gagal membaca chip sensor.

Cek kamera terdeteksi oleh stack libcamera:

```bash
rpicam-hello --list-cameras
```

---

## 10. Ringkasan Alokasi Pin

**Tidak ada konflik, dan tidak ada yang perlu Anda ubah.**

| Komponen | Pin fisik | Jumlah kabel |
|---|---|---:|
| Camera Module 3 | Port CSI | 1 flex |
| Display 3.5 inci | 1, 2, 9, 11, 18, 19, 21, 22, 23, 24, 26 | 11 |
| HX711 + Load Cell | 17, 29, 30, 31 (+4 kabel ke load cell) | 4 + 4 |
| Kipas heatsink | 4, 6 | 2 |
| Tombol fisik | 37, 39 | 2 |
| **Total pin header terpakai** | **19 dari 40** | |

Pin bebas: 3, 5, 7, 8, 10, 12, 13, 14, 15, 16, 20, 25, 32, 33, 34, 35, 36, 38, 40. Hindari pin 27 & 28 (EEPROM HAT).

Nilai di `data/config.example.json` (`pin_loadcell_dt: 5`, `pin_loadcell_sck: 6`, `pin_tombol: 26`) sudah benar. Bila Anda menyuntingnya, `load_config()` akan menolak kombinasi yang bentrok saat startup (§4). Jalankan `make sanity` untuk memastikan kabelnya benar di perangkat nyata.
