"""Offline tests for disasm_fn."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_constants(disasm_fn):
    assert disasm_fn.LOAD_PHYS == 0x80000
    assert disasm_fn.TEXT_BASE_VIRT == 0xFFFFFFC010080800


def test_cli_help():
    r = subprocess.run(
        [sys.executable, str(ROOT / "disasm_fn.py"), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0
    assert "dump" in r.stdout.lower() or "symbol" in r.stdout.lower()


def test_missing_symbol_file(disasm_fn, tmp_path, monkeypatch):
    dump = tmp_path / "k.bin"
    dump.write_bytes(b"\x00" * 64)
    syms = tmp_path / "syms.txt"
    syms.write_text("T 0xffffffc010080800 0x80000 _stext\n", encoding="utf-8")
    monkeypatch.setattr(
        "sys.argv",
        ["disasm_fn.py", str(dump), "no_such_symbol", "--kallsyms", str(syms)],
    )
    with pytest.raises(SystemExit):
        disasm_fn.main()
