"""CLI smoke tests (no USB required)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_duml_dial_importable(duml_dial):
    assert callable(duml_dial.main)
    assert callable(duml_dial.build)
    assert callable(duml_dial.open_link)


def test_kallsyms_cli_help():
    r = subprocess.run(
        [sys.executable, str(ROOT / "kallsyms_from_dump.py"), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0
    assert "--load-phys" in r.stdout


def test_scripts_exist():
    for name in (
        "duml_dial.py",
        "usb0link.py",
        "kallsyms_from_dump.py",
        "disasm_fn.py",
        "DEVICE-REFERENCE.md",
        "scripts/setup.ps1",
        "scripts/setup.sh",
    ):
        assert (ROOT / name).exists(), name
