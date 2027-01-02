#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ALLOW_NON_ARM=false
SKIP_APT=false

for arg in "$@"; do
    case "$arg" in
        --allow-non-arm) ALLOW_NON_ARM=true ;;
        --skip-apt) SKIP_APT=true ;;
        *)
            echo "Argumen tidak dikenal: $arg"
            echo "Penggunaan: $0 [--allow-non-arm] [--skip-apt]"
            exit 1
            ;;
    esac
done

ARCH="$(uname -m)"
echo "=== NutriScan IoT Setup (dir: $PROJECT_DIR, arch: $ARCH) ==="

if [[ "$ARCH" != "aarch64" && "$ALLOW_NON_ARM" != "true" ]]; then
    echo "Peringatan: Sistem target adalah Raspberry Pi OS 64-bit (aarch64)."
    echo "Jika ingin menguji instalasi di x86_64/laptop, tambahkan --allow-non-arm."
    exit 1
fi

if [[ "$SKIP_APT" != "true" ]] && command -v apt-get >/dev/null 2>&1; then
    echo "[1/4] Memasang paket sistem Raspberry Pi OS (picamera2, lgpio, sqlite3)..."
    sudo apt-get update
    sudo apt-get install -y \
        curl \
        python3-picamera2 \
        python3-lgpio \
        python3-opencv \
        python3-tk \
        libgl1 \
        libglib2.0-0 \
        sqlite3
else
    echo "[1/4] Melewati apt-get (--skip-apt atau apt-get tidak tersedia)."
fi

echo "[2/4] Memastikan uv terpasang..."
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/0.13.13/install.sh | sh
fi

echo "[3/4] Membuat .venv (Python sistem + paket apt) dan memasang dependensi dari uv.lock..."
cd "$PROJECT_DIR"
SYSTEM_PYTHON="/usr/bin/python3"
[[ -x "$SYSTEM_PYTHON" ]] || SYSTEM_PYTHON="$(command -v python3)"
uv venv --clear --system-site-packages --python "$SYSTEM_PYTHON" .venv
uv sync --locked

echo "[4/4] Menyiapkan direktori kerja & berkas konfigurasi awal..."
mkdir -p "$PROJECT_DIR/data/captures" "$PROJECT_DIR/logs"

if [[ ! -f "$PROJECT_DIR/data/config.json" ]]; then
    cp "$PROJECT_DIR/data/config.example.json" "$PROJECT_DIR/data/config.json"
    echo "Dibuat: data/config.json (silakan sesuaikan mode, pin, & endpoint)."
fi

if [[ ! -f "$PROJECT_DIR/.env" ]]; then
    cp "$PROJECT_DIR/.env.example" "$PROJECT_DIR/.env"
    chmod 600 "$PROJECT_DIR/.env"
    echo "Dibuat: .env (chmod 600 — isi kredensial produksi Anda)."
fi

# Tombol kalibrasi di dashboard web butuh API key; buat bila masih kosong.
if grep -q '^NUTRISCAN_API_KEY=$' "$PROJECT_DIR/.env"; then
    KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(12))')"
    sed -i "s|^NUTRISCAN_API_KEY=$|NUTRISCAN_API_KEY=$KEY|" "$PROJECT_DIR/.env"
    echo "API key dashboard dibuat (lihat .env)."
fi

echo ""
echo "Instalasi selesai!"
echo "Langkah selanjutnya:"
echo "  1. source venv.sh"
echo "  2. python scripts/check_env.py"
echo "  3. python scripts/calibrate_hx711.py"
echo "  4. python main.py"
