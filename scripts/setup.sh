#!/usr/bin/env bash
# Create .venv and install this repo with dev extras (pytest, pyusb, capstone).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! command -v python3 >/dev/null 2>&1 && ! command -v python >/dev/null 2>&1; then
  echo "python3/python not found on PATH" >&2
  exit 1
fi
PY=python3
command -v python3 >/dev/null 2>&1 || PY=python

if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "Creating .venv ..."
  "$PY" -m venv .venv
fi

.venv/bin/python -m pip install -U pip setuptools wheel
.venv/bin/python -m pip install -e ".[dev]"

echo
echo "OK. Activate with:"
echo "  source .venv/bin/activate"
echo "Then run:"
echo "  pytest"
echo "  duml-dial hello"
