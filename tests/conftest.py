"""Shared fixtures for offline and optional live-device tests."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

VID = 0x2CA3
PID = 0x0020


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "device: needs a live DJI Goggles 3 on USB (2CA3:0020)"
    )


@pytest.fixture(scope="session")
def goggles_present() -> bool:
    try:
        import usb.core
    except ImportError:
        return False
    return usb.core.find(idVendor=VID, idProduct=PID) is not None


@pytest.fixture
def require_goggles(goggles_present):
    if not goggles_present:
        pytest.skip("no DJI Goggles 3 (2CA3:0020) on USB")


@pytest.fixture(scope="session")
def duml_dial():
    return importlib.import_module("duml_dial")


@pytest.fixture(scope="session")
def usb0link():
    return importlib.import_module("usb0link")


@pytest.fixture(scope="session")
def kallsyms():
    return importlib.import_module("kallsyms_from_dump")


@pytest.fixture(scope="session")
def disasm_fn():
    return importlib.import_module("disasm_fn")
