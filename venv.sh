#!/usr/bin/env bash
# Pintasan venv NutriScan.
#   source venv.sh          aktifkan venv di shell ini
#   ./venv.sh <perintah>    jalankan satu perintah di dalam venv, mis. ./venv.sh python main.py

_ns_dir="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"

if [[ ! -f "$_ns_dir/.venv/bin/activate" ]]; then
    echo "venv belum ada. Jalankan dulu: $_ns_dir/scripts/install.sh" >&2
    return 1 2>/dev/null || exit 1
fi

# shellcheck disable=SC1091
source "$_ns_dir/.venv/bin/activate"
export PYTHONPATH="$_ns_dir/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONFAULTHANDLER="${PYTHONFAULTHANDLER:-1}"
export OPENBLAS_CORETYPE="${OPENBLAS_CORETYPE:-ARMV8}"
export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-1}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-2}"
export OMP_WAIT_POLICY="${OMP_WAIT_POLICY:-PASSIVE}"

# Di-source: selesai di sini.
if (return 0 2>/dev/null); then
    unset _ns_dir
    return 0
fi

if [[ $# -eq 0 ]]; then
    echo "Pakai: source venv.sh   atau   ./venv.sh <perintah>" >&2
    exit 1
fi
cd "$_ns_dir"
exec "$@"
