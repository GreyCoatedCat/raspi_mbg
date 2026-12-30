"""Root entrypoint for NutriScan MBG Raspberry Pi 4 runtime."""

from __future__ import annotations

from pathlib import Path
import sys

_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from nutriscan.core.runtime_env import (  # noqa: E402
    apply_arm_runtime_guards,
    reexec_with_arm_guards_if_needed,
)

# UI operator menggambar ke layar 3.5 inci, jadi guard GUI harus aktif kecuali
# dijalankan headless lewat --no-display.
_WANT_GUI = "--no-display" not in sys.argv

if __name__ == "__main__":
    reexec_with_arm_guards_if_needed(enable_gui=_WANT_GUI)

apply_arm_runtime_guards(enable_gui=_WANT_GUI)

from nutriscan.core.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
