# NutriScan IoT – Raspberry Pi 4 (64-bit)

Sistem Edge AI & IoT **NutriScan MBG** untuk mendeteksi menu makanan Makan Bergizi Gratis (39 kelas) menggunakan model segmentasi **YOLO26n-seg (NCNN)** di **Raspberry Pi 4 (Raspberry Pi OS 64-bit)** yang terintegrasi otomatis dengan sensor berat **Load Cell (HX711)**, penyimpanan **SQLite WAL offline-first**, sinkronisasi cloud (**Supabase / HTTP REST / MQTT**), serta **Web Dashboard lokal**.

Repositori ini menggabungkan:
- **Engine AI & Kalkulasi Gizi** dari `model-mbg` (`yolo/detect.py` + `classes_nutritions.csv` + bobot NCNN `640` & `416`).
- **Arsitektur Hardware, CPU Core-Pinning, & Offline-First Runtime** dari `dish-counter-apparatus`.

---

## Arsitektur & Alur State-Machine

```mermaid
stateDiagram-v2
    [*] --> IDLE: Boot + Auto-Tare HX711
    IDLE --> STABILIZING: Berat >= trigger_threshold_g (30g)
    STABILIZING --> IDLE: Berat turun < 30g
    STABILIZING --> PROCESSING: Berat stabil >= 1.5s (±3g)
    IDLE --> PROCESSING: Tombol Fisik GPIO17 / Web /api/trigger
    PROCESSING --> SENDING: Segmentasi NCNN + Proporsi Mask + Gizi selesai
    PROCESSING --> COOLDOWN: Tidak ada makanan / Error sensor
    SENDING --> COOLDOWN: Simpan SQLite + Kirim Cloud/MQTT/HTTP
    COOLDOWN --> IDLE: Jeda minimum & berat < 10g selama 0.8s
```

### Pemetaan CPU Core Pinning (Raspberry Pi 4 Quad-Core)
- **Core 0 (`MainThread` / `WebThread`)**: Orchestrator utama & Flask Dashboard (`:5000`).
- **Core 1 (`CamThread`)**: Pengambilan frame Pi Camera (`picamera2`) / USB Webcam MJPEG.
- **Core 2 (`SensorThread`)**: Polling Load Cell HX711, *trimmed-mean outlier filter*, dan monitor stabilitas.
- **Core 3 (`AIThread`)**: Inferensi segmentasi NCNN & kalkulasi nutrisi per komponen.

---

## Pilihan Model NCNN (`YOLO26n-seg`)

| Varian Model | Lokasi Folder | Mask mAP50 | Mask mAP50-95 | Karakteristik |
|---|---|---:|---:|---|
| `640` (default) | `models/best_640_ncnn_model/` | 0.975 | 0.892 | Akurasi segmentasi tertinggi |
| `416` | `models/best_416_ncnn_model/` | 0.969 | 0.830 | ~2x lebih cepat di CPU Raspberry Pi 4 |

Ubah `model.variant` (`"640"` atau `"416"`) sekaligus `model.imgsz` (`640` atau `416`) di `data/config.json`. Nilai `imgsz` divalidasi otomatis terhadap `metadata.yaml` di folder NCNN saat startup.

---

## Wiring Hardware (Konfigurasi Lengkap)

> [!TIP]
> **Skematik lengkap, peta 40-pin, anggaran daya, dan urutan perakitan ada di [`docs/HARDWARE.md`](docs/HARDWARE.md).** Bagian di bawah hanya ringkasan.

![Skematik perkabelan NutriScan MBG pada Raspberry Pi 4](docs/img/wiring-nutriscan.svg)

Konfigurasi perangkat yang didukung: **Camera Module 3** (flex CSI), **3.5 inch RPi Display** dengan touch **XPT2046** (11 kabel jumper), **Load Cell + HX711**, dan **kipas heatsink** pada pin 4 & 6. **19 dari 40 pin terpakai, tanpa konflik.**

> [!CAUTION]
> **WAJIB 3.3V, JANGAN 5V!** Pin GPIO Raspberry Pi 4 bekerja pada level tegangan **3.3V** (tidak *5V-tolerant*). Menghubungkan `VCC` modul HX711 ke pin 5V dapat merusak pin GPIO Raspberry Pi secara permanen.

> [!NOTE]
> **Display disambung dengan 11 kabel jumper, bukan ditancapkan sebagai HAT.** Karena itu **stacking header tidak diperlukan** dan seluruh 40 pin tetap dapat diakses. Daftar lengkap 11 kabelnya ada di [`docs/HARDWARE.md` §5.3](docs/HARDWARE.md#53-display-35-inch--11-kabel-jumper).
>
> Kabel jumper harus **pendek (< 20 cm)** — bus SPI display berjalan sampai 32 MHz dan kabel panjang membuat layar berkedip atau putih polos.

### 1. Load Cell (4 Kabel) → HX711
| Kabel Load Cell | Terminal HX711 | Keterangan |
|---|---|---|
| Merah (`E+`) | `E+` | Eksitasi + |
| Hitam (`E-`) | `E-` | Eksitasi - |
| Putih (`A-`) | `A-` | Sinyal jembatan - |
| Hijau (`A+`) | `A+` | Sinyal jembatan + |

### 2. HX711, Kipas & Tombol → Raspberry Pi 4 (40-Pin Header)
| Modul / Pin | Pin BCM | Pin Fisik Header | Konfigurasi `data/config.json` |
|---|---|---|---|
| HX711 `VCC` | **3.3V Power** | **Pin 17** | — |
| HX711 `GND` | **Ground** | **Pin 30** | — |
| HX711 `DT` (`DOUT`) | **GPIO 5** | **Pin 29** | `hardware.pin_loadcell_dt: 5` |
| HX711 `SCK` (`PD_SCK`) | **GPIO 6** | **Pin 31** | `hardware.pin_loadcell_sck: 6` |
| Kipas heatsink (+) | **5V Power** | **Pin 4** | — |
| Kipas heatsink (−) | **Ground** | **Pin 6** | — |
| Tombol Manual *(opsional)* | **GPIO 26** ↔ **GND** | **Pin 37** ↔ **Pin 39** | `hardware.pin_tombol: 26` |
| Camera Module 3 | *(tanpa GPIO)* | **Port CSI** | `camera.backend: "auto"` |
| Display 3.5 inch | SPI0 | **Pin 1, 2, 9, 11, 18, 19, 21–24, 26** | *(di luar aplikasi)* |

> [!NOTE]
> **Alokasi pin sudah bebas konflik.** Tombol fisik memakai GPIO26 (pin 37), bukan GPIO17 — GPIO17 (pin 11) dipakai display 3.5" sebagai `TP_IRQ`, interrupt layar sentuh **XPT2046**. `load_config()` menolak konfigurasi yang memakai GPIO milik display (7, 8, 9, 10, 11, 17, 24, 25) atau EEPROM HAT (0, 1).

---

## Instalasi di Raspberry Pi 4 (OS 64-bit)

Jalankan skrip instalasi otomatis (memasang `python3-picamera2`, `python3-lgpio`, memasang `uv`, membuat `.venv` dari `uv.lock`, serta menyalin `data/config.json` & `.env`):

```zsh
cd nutriscan-iot-raspi
chmod +x venv.sh scripts/install.sh scripts/run.sh deploy/setup_autostart.sh
./scripts/install.sh
```

Cek kesiapan paket, model NCNN, dan CSV nutrisi:

```zsh
source venv.sh
python3 scripts/check_env.py
```

### Memakai venv

```zsh
source venv.sh                  # aktifkan di shell ini
./venv.sh python main.py        # atau jalankan satu perintah
uv add nama-paket               # tambah dependensi (memperbarui uv.lock)
uv sync --locked                # samakan .venv dengan uv.lock
```

`.venv` dibuat oleh `scripts/install.sh` dengan `--system-site-packages`. Bila `.venv` terhapus, jalankan skrip itu lagi, bukan `uv sync` saja, agar `picamera2` tetap terlihat.

---

## Dashboard Web

Jalankan `./scripts/run.sh`, lalu buka `http://<ip-pi>:5000` dari perangkat di jaringan yang sama. Halaman ini menampilkan kamera langsung, hasil AI, data debug, dan kalibrasi timbangan. Tombol aksi memerlukan `NUTRISCAN_API_KEY` dari `.env`. Siapa pun di jaringan itu dapat melihat kamera tanpa kunci.

**Piring tetap di atas sensor:** letakkan piring kosong, lalu tekan *Nol-kan sekarang* dengan *Simpan setelah restart* tercentang. Untuk kalibrasi skala, setelah di-nol-kan letakkan beban yang beratnya diketahui di atas piring.

---

## Pengecekan Komponen (Hasil Ditahan di Layar)

Setiap skrip pengecekan komponen **menahan hasilnya di layar sampai Anda sendiri yang menutupnya**, sehingga aman dijalankan lewat VNC/SSH tanpa hasil yang langsung hilang saat proses selesai.

| Perintah | Komponen yang dicek | Cara menutup hasil |
|---|---|---|
| `make check-env` | Paket Python, model NCNN, aset data, config | `ENTER`/`q` di terminal |
| `make test-camera` | Kamera + segmentasi AI (1 frame) | Tutup jendela hasil, atau `q`/`Esc` |
| `make test-camera-live` | Kamera + AI berulang (live preview) | `q` di jendela, lalu `ENTER`/`q` di terminal |
| `make test-loadcell` | Load Cell HX711 (streaming berat) | `Ctrl+C`, lalu `ENTER`/`q` di terminal |
| `make calibrate` | Kalibrasi `reference_unit` HX711 | `ENTER`/`q` di terminal |
| `make test-display` | UI operator di layar 3.5 inci (tanpa hardware) | `q`/Esc di jendela |
| `make test-display-debug` | Tata letak mode debug: jendela kamera + diagnostik | `q`/Esc di jendela |
| `make sanity` | **Sanity check tiap pin & kabel semua komponen** | `ENTER`/`q` di terminal |
| `make sanity-auto` | Sanity check tanpa uji interaktif | `ENTER`/`q` di terminal |
| `make check` | Menjalankan ketiga pengecekan utama berurutan | per komponen seperti di atas |

### Tombol saat hasil ditahan

- **`ENTER`, `q`, atau `Esc`** — tutup hasil dan keluar.
- **`r`** — ulangi pengecekan tanpa keluar dari skrip. Berguna saat Anda mencabut-pasang kabel HX711 atau menggeser piring di depan kamera, lalu ingin cek ulang langsung.
- **Mode 1-shot kamera**: jendela hasil segmentasi tetap terbuka di desktop (terlihat via VNC); tekan `r` di jendela itu untuk mengambil gambar ulang.

### Menonaktifkan penahan (`systemd` / CI / pipe)

Penahan hasil **mati otomatis** bila output bukan terminal interaktif (misal di-pipe ke file atau dijalankan oleh `systemd`), jadi tidak akan pernah menggantung di background. Untuk mematikannya secara eksplisit:

```zsh
python3 scripts/check_env.py --no-hold
```

```zsh
make check-env HOLD=--no-hold
```

Kode keluar (*exit code*) tetap dipertahankan apa adanya: `0` bila komponen wajib lengkap, `1` bila ada yang kurang — sehingga `make` dan CI tetap bisa membedakan lulus dari gagal.

### Ringkasan terhitung

`check_env.py` kini menutup dengan ringkasan terhitung agar tidak perlu dihitung manual:

```
--- Wajib diperbaiki sebelum produksi ---
  - Python package: ncnn (Native NCNN runtime) (No module named 'ncnn')

=== RINGKASAN: 18 OK / 1 MISS / 3 WARN  →  BELUM SIAP PRODUKSI ===

[ Tekan ENTER / 'q' untuk menutup  ·  'r' untuk ulangi pengecekan ]
```

Status `MISS` berarti komponen **wajib** (paket inti, runtime NCNN, bobot model, CSV nutrisi) belum tersedia; `WARN` berarti komponen opsional/hardware (picamera2, lgpio, Flask, Supabase, `data/config.json`) yang tidak menggagalkan pengecekan.

---

## Kalibrasi Load Cell HX711

Sebelum produksi, wajib kalibrasi faktor skala (`reference_unit`) menggunakan benda yang beratnya diketahui pasti (misal air mineral 600 g atau anak timbangan 500 g):

```zsh
source venv.sh
python3 scripts/calibrate_hx711.py
```

Skrip akan memandu:
1. Mengukur offset nol (`tare`) saat piring/nampan kosong.
2. Menimbang benda referensi untuk menghitung `reference_unit = (raw_beban - raw_kosong) / berat_gram`.
3. Menyimpan nilai `loadcell.reference_unit` dan `loadcell.tare_offset` secara otomatis ke `data/config.json`.

Untuk mencoba alur kalibrasi di laptop tanpa hardware:

```zsh
python3 scripts/calibrate_hx711.py --mock --no-save
```

---

## Konfigurasi Produksi (`data/config.json` & `.env`)

1. Salin `data/config.example.json` → `data/config.json` (otomatis dibuat oleh `install.sh`).
2. Ubah `"environment": "production"` saat dijalankan di Raspberry Pi fisik agar sistem langsung memberi error eksplisit jika sensor HX711 terputus.
3. Simpan semua token/password di `.env` (`chmod 600 .env`), **bukan** di `data/config.json`:

```zsh
cp .env.example .env
chmod 600 .env
nano .env
```

### Mode Sinkronisasi IoT (`sync`)
Semua hasil scan selalu disimpan terlebih dahulu ke **SQLite WAL** (`data/nutriscan.db`) sebelum dikirim ke jaringan, sehingga aman apabila Wi-Fi/internet dapur terputus:
- **Supabase (`sync.supabase.enabled: true`)**: Upsert ke tabel `nutriscan_scans` berdasarkan `scan_uuid` via `NUTRISCAN_SUPABASE_URL` & `NUTRISCAN_SUPABASE_KEY`.
- **HTTP REST (`sync.http.enabled: true`)**: POST `multipart` (payload JSON + JPEG) atau `json` (+ `image_base64`) dengan header `Authorization: Bearer $NUTRISCAN_HTTP_TOKEN`.
- **MQTT Broker (`sync.mqtt.enabled: true`)**: Publish ke topik `nutriscan/{device_id}/telemetry` dengan QoS 1 & opsional TLS.

---

## Testing & Simulasi di Laptop / PC (Tanpa Hardware)

Jalankan 1 siklus penuh (`IDLE -> STABILIZING -> PROCESSING -> SENDING -> COOLDOWN -> IDLE`) menggunakan simulator kamera, HX711, dan model:

```zsh
python3 main.py --mock --once --no-web
```

Jalankan seluruh unit & integration test beserta laporan coverage:

```zsh
PYTHONPATH=src python3 -m pytest tests/ --cov=src/nutriscan --cov=scripts.calibrate_hx711 --cov-report=term-missing
```

---

## Deployment Otomatis (`systemd`)

Pasang service agar NutriScan berjalan otomatis saat Raspberry Pi 4 menyala:

```zsh
./deploy/setup_autostart.sh
sudo systemctl start nutriscan
sudo journalctl -u nutriscan -f
```

Web Dashboard lokal dapat diakses melalui browser di jaringan lokal pada `http://<IP_RASPBERRY_PI>:5000`.

Selain itu, **UI operator tampil langsung di layar 3.5 inci** — digambar ke framebuffer panel tanpa perlu desktop maupun `DISPLAY`: badge status berwarna per state (SIAP / MENIMBANG / MEMINDAI / MENGIRIM / SELESAI), berat berjalan, komponen terdeteksi, dan total kalori. Atur lewat section `display` di `data/config.json`, atau coba tanpa hardware dengan `make test-display`. Rinciannya di [`docs/HARDWARE.md` §5.6](docs/HARDWARE.md#56-ui-operator-di-layar-35-inci).

**Mode debug** (`python main.py --debug-display`, atau `display.debug: true`) membuat **gambar kamera mengisi seluruh panel**, dengan status dan diagnostik melayang tembus pandang di atasnya: frame **LIVE** saat menunggu, **FRAME SCAN** persis yang dianalisis saat memindai, lalu **HASIL AI** beranotasi setelah deteksi selesai — plus baris diagnostik berisi state, umur frame, resolusi, dan waktu inferensi. Preview diambil di thread kamera yang sama dan berhenti sendiri selama scan, jadi ia tidak pernah berebut kamera dengan pipeline deteksi. Biarkan mati di unit lapangan: ini alat diagnosis, dan kamera bekerja terus-menerus saat menyala.
