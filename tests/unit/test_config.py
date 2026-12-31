import json
from pathlib import Path
import pytest

from nutriscan.core.config import (
    ConfigError,
    get_secret,
    load_config,
    load_dotenv_file,
    with_camera_only_overrides,
    with_mock_overrides,
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def test_load_config_example_success():
    cfg = load_config(_repo_root() / "data" / "config.example.json")
    assert cfg.device.id == "NUTRISCAN-PI-01"
    assert cfg.model.variant == "640"
    assert cfg.model.imgsz == 640
    assert cfg.model.path == (_repo_root() / "models" / "best_640_ncnn_model").resolve()
    assert cfg.hardware.pin_loadcell_dt == 5
    assert cfg.hardware.pin_loadcell_sck == 6
    assert cfg.hardware.pin_tombol == 26


def test_load_config_missing_without_fallback_raises(tmp_path: Path):
    with pytest.raises(ConfigError, match="tidak ditemukan"):
        load_config(tmp_path / "missing.json", allow_example_fallback=False)


def test_load_config_fallback_to_example(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    example = _repo_root() / "data" / "config.example.json"
    (data_dir / "config.example.json").write_text(example.read_text(encoding="utf-8"), encoding="utf-8")

    cfg = load_config(data_dir / "config.json", allow_example_fallback=True)
    assert cfg.config_path.name == "config.example.json"
    assert cfg.project_root == tmp_path.resolve()


def test_load_config_invalid_json_raises(tmp_path: Path):
    bad = tmp_path / "config.json"
    bad.write_text("{broken json", encoding="utf-8")
    with pytest.raises(ConfigError, match="rusak"):
        load_config(bad)


def test_load_config_rejects_duplicate_gpio_pins(tmp_path: Path):
    raw = json.loads((_repo_root() / "data" / "config.example.json").read_text(encoding="utf-8"))
    raw["hardware"]["pin_loadcell_sck"] = raw["hardware"]["pin_loadcell_dt"]
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(ConfigError, match="tidak boleh sama"):
        load_config(cfg_file)


def test_load_config_rejects_invalid_thresholds(tmp_path: Path):
    raw = json.loads((_repo_root() / "data" / "config.example.json").read_text(encoding="utf-8"))
    raw["loadcell"]["removal_threshold_g"] = raw["loadcell"]["trigger_threshold_g"]
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(ConfigError, match="removal_threshold_g"):
        load_config(cfg_file)


def test_with_mock_overrides_returns_new_immutable_copy():
    original = load_config(_repo_root() / "data" / "config.example.json")
    mocked = with_mock_overrides(original)

    assert original.environment == "development"
    assert original.model.mock_mode is False
    assert mocked.environment == "mock"
    assert mocked.model.mock_mode is True
    assert mocked.camera.backend == "mock"
    assert mocked.loadcell.backend == "mock"
    assert mocked.loadcell.mock.enabled is True
    assert mocked.hardware.enable_physical_button is False


def test_with_camera_only_overrides_keeps_real_camera_and_model():
    original = load_config(_repo_root() / "data" / "config.example.json")
    cam_only = with_camera_only_overrides(original, weight_g=400.0)

    assert cam_only.model.mock_mode is False
    assert cam_only.camera.backend == "auto"
    assert cam_only.hardware.enable_physical_button is False
    assert cam_only.loadcell.backend == "mock"
    assert cam_only.loadcell.auto_tare_on_boot is False
    assert cam_only.loadcell.mock.enabled is True
    assert cam_only.loadcell.mock.static_weight_g == 400.0
    assert cam_only.storage.send_empty_detections is True


def test_load_dotenv_and_get_secret(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("NUTRISCAN_TEST_TOKEN", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("# comment\nNUTRISCAN_TEST_TOKEN='secret-123'\n", encoding="utf-8")

    load_dotenv_file(env_file)
    assert get_secret("NUTRISCAN_TEST_TOKEN") == "secret-123"
    assert get_secret("MISSING_ENV_VAR", "fallback-val") == "fallback-val"


def _write_cfg_with_pins(tmp_path: Path, **pins) -> Path:
    """Copy the example config with overridden hardware pins."""
    data = json.loads((_repo_root() / "data" / "config.example.json").read_text(encoding="utf-8"))
    data["hardware"].update(pins)
    target = tmp_path / "config.json"
    target.write_text(json.dumps(data), encoding="utf-8")
    return target


def test_config_rejects_button_on_display_touch_irq(tmp_path: Path):
    # GPIO17 = TP_IRQ display: setiap sentuhan layar akan terbaca sebagai tombol.
    cfg_file = _write_cfg_with_pins(tmp_path, pin_tombol=17)

    with pytest.raises(ConfigError, match="TP_IRQ"):
        load_config(cfg_file, allow_example_fallback=False)


@pytest.mark.parametrize("gpio", [7, 8, 9, 10, 11, 24, 25])
def test_config_rejects_pins_owned_by_the_display(tmp_path: Path, gpio: int):
    cfg_file = _write_cfg_with_pins(tmp_path, pin_tombol=gpio)

    with pytest.raises(ConfigError, match="bentrok"):
        load_config(cfg_file, allow_example_fallback=False)


@pytest.mark.parametrize("gpio", [0, 1])
def test_config_rejects_hat_eeprom_pins(tmp_path: Path, gpio: int):
    cfg_file = _write_cfg_with_pins(tmp_path, pin_tombol=gpio)

    with pytest.raises(ConfigError, match="EEPROM HAT"):
        load_config(cfg_file, allow_example_fallback=False)


def test_config_rejects_loadcell_pin_on_display_bus(tmp_path: Path):
    # Konflik harus terdeteksi pada pin HX711 juga, bukan hanya tombol.
    cfg_file = _write_cfg_with_pins(tmp_path, pin_loadcell_dt=10)

    with pytest.raises(ConfigError, match="pin_loadcell_dt"):
        load_config(cfg_file, allow_example_fallback=False)


@pytest.mark.parametrize("gpio", [26, 16, 20, 21, 12, 13, 19])
def test_config_accepts_every_documented_free_pin(tmp_path: Path, gpio: int):
    cfg_file = _write_cfg_with_pins(tmp_path, pin_tombol=gpio)

    assert load_config(cfg_file, allow_example_fallback=False).hardware.pin_tombol == gpio


def test_example_config_has_no_pin_conflicts():
    # Penjaga regresi: konfigurasi contoh yang dikirim harus selalu bebas konflik.
    from nutriscan.core.config import DISPLAY_RESERVED_GPIO, HAT_RESERVED_GPIO

    cfg = load_config(_repo_root() / "data" / "config.example.json")
    pins = (cfg.hardware.pin_loadcell_dt, cfg.hardware.pin_loadcell_sck, cfg.hardware.pin_tombol)

    for pin in pins:
        assert pin not in DISPLAY_RESERVED_GPIO, f"GPIO{pin} dipakai display"
        assert pin not in HAT_RESERVED_GPIO, f"GPIO{pin} dicadangkan EEPROM HAT"
    assert len(set(pins)) == 3


def test_config_without_display_section_still_loads(tmp_path: Path):
    # Regresi: data/config.json yang dibuat sebelum bagian 'display' ada tidak boleh
    # menggagalkan startup setelah upgrade.
    data = json.loads((_repo_root() / "data" / "config.example.json").read_text(encoding="utf-8"))
    del data["display"]
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps(data), encoding="utf-8")

    cfg = load_config(cfg_file, allow_example_fallback=False)

    assert cfg.display.enabled is True
    assert (cfg.display.width, cfg.display.height) == (480, 320)


def test_partial_display_section_fills_the_rest_from_defaults(tmp_path: Path):
    data = json.loads((_repo_root() / "data" / "config.example.json").read_text(encoding="utf-8"))
    data["display"] = {"enabled": False}
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps(data), encoding="utf-8")

    cfg = load_config(cfg_file, allow_example_fallback=False)

    assert cfg.display.enabled is False
    assert cfg.display.refresh_hz == 4.0


def test_display_values_are_still_validated(tmp_path: Path):
    data = json.loads((_repo_root() / "data" / "config.example.json").read_text(encoding="utf-8"))
    data["display"] = {"refresh_hz": 99}
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ConfigError, match="refresh_hz"):
        load_config(cfg_file, allow_example_fallback=False)


def test_debug_display_is_off_by_default(tmp_path: Path):
    # Mode debug menyalakan kamera terus-menerus, jadi ia tidak boleh aktif
    # pada unit lapangan kecuali dinyalakan dengan sengaja.
    data = json.loads((_repo_root() / "data" / "config.example.json").read_text(encoding="utf-8"))
    del data["display"]
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps(data), encoding="utf-8")

    cfg = load_config(cfg_file, allow_example_fallback=False)

    assert cfg.display.debug is False
    assert cfg.display.debug_preview_hz == 2.0


def test_debug_display_can_be_switched_on_in_config(tmp_path: Path):
    data = json.loads((_repo_root() / "data" / "config.example.json").read_text(encoding="utf-8"))
    data["display"] = {"debug": True, "debug_preview_hz": 1.0}
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps(data), encoding="utf-8")

    cfg = load_config(cfg_file, allow_example_fallback=False)

    assert cfg.display.debug is True
    assert cfg.display.debug_preview_hz == 1.0
    assert cfg.display.backend == "auto"


@pytest.mark.parametrize("bad_hz", [0.0, 0.1, 25.0])
def test_debug_preview_rate_is_bounded(tmp_path: Path, bad_hz: float):
    data = json.loads((_repo_root() / "data" / "config.example.json").read_text(encoding="utf-8"))
    data["display"] = {"debug_preview_hz": bad_hz}
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ConfigError, match="debug_preview_hz"):
        load_config(cfg_file, allow_example_fallback=False)
