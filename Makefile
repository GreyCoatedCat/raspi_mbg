.PHONY: setup run run-mock check check-env sanity sanity-auto test-display test-display-debug run-debug wiring test-camera test-camera-live test-loadcell test-loadcell-mock calibrate test test-coverage lint clean

setup:
	bash scripts/install.sh

run:
	./venv.sh python -m nutriscan.core.app

run-mock:
	./venv.sh python -m nutriscan.core.app --mock --once --no-web

# --- Pengecekan komponen (hasil ditahan di layar sampai ditutup operator) ---
# Tambahkan HOLD=--no-hold untuk langsung keluar, misal: make check-env HOLD=--no-hold
HOLD ?=

check: check-env test-loadcell test-camera test-display

# Sanity check tiap pin & kabel. Interaktif: minta beban, tekan tombol, konfirmasi kipas.
sanity:
	./venv.sh python scripts/sanity_check.py $(HOLD)

# Versi non-interaktif: lewati semua uji yang butuh operator.
sanity-auto:
	./venv.sh python scripts/sanity_check.py --auto $(HOLD)

check-env:
	./venv.sh python scripts/check_env.py $(HOLD)

test-camera:
	./venv.sh python scripts/test_camera_ai.py $(HOLD)

test-camera-live:
	./venv.sh python scripts/test_camera_ai.py --live $(HOLD)

test-loadcell:
	./venv.sh python scripts/test_loadcell.py $(HOLD)

test-loadcell-mock:
	./venv.sh python scripts/test_loadcell.py --mock --count 20 $(HOLD)

# Tampilkan UI operator di layar 3.5 inci tanpa hardware apa pun.
test-display:
	./venv.sh python scripts/test_display.py $(HOLD)

# Tata letak mode debug (jendela kamera + diagnostik), dengan frame sintetis.
test-display-debug:
	./venv.sh python scripts/test_display.py --debug $(HOLD)

# Jalankan aplikasi penuh dengan jendela kamera di layar.
run-debug:
	./venv.sh python main.py --debug-display

calibrate:
	./venv.sh python scripts/calibrate_hx711.py $(HOLD)

# Bangun ulang ilustrasi wiring dari alokasi pin di data/config.example.json.
wiring:
	./venv.sh python scripts/gen_wiring_svg.py

test:
	./venv.sh python -m pytest tests/ -v

test-coverage:
	./venv.sh python -m pytest tests/ --cov=src/nutriscan --cov=scripts.calibrate_hx711 --cov-report=term-missing

lint:
	./venv.sh ruff check src/ scripts/ tests/ main.py

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache .coverage htmlcov
