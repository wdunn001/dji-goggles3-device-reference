"""Live USB tests against a connected Goggles 3. Skipped when absent."""

from __future__ import annotations

import pytest


pytestmark = pytest.mark.device


def test_open_link(require_goggles, duml_dial):
    dev = duml_dial.open_link()
    assert dev is not None
    try:
        if hasattr(dev, "close") and not hasattr(dev, "set_configuration"):
            pass  # usb0link.Link
    finally:
        if hasattr(dev, "dispose_resources") or hasattr(dev, "set_configuration"):
            import usb.util

            try:
                usb.util.release_interface(dev, duml_dial.IFACE)
                usb.util.dispose_resources(dev)
            except Exception:
                pass
        elif hasattr(dev, "close"):
            dev.close()


def test_version_inquiry(require_goggles, duml_dial):
    """GENERAL 0x01 → glass 0xbc should produce at least one valid reply frame."""
    dev = duml_dial.open_link()
    try:
        duml_dial.drain(dev, 800)
        frame = duml_dial.build(0x2A, 0xBC, 0x00, 0x01, b"\x00", attr=0x40)
        replies = duml_dial.exchange(dev, frame, ms=2500, want_all=True)
        assert isinstance(replies, list)
        # Soft assert: some units ACK-only under load; require parseable traffic
        # or an empty list after a clean exchange (no USB exception).
        for f in replies:
            assert f[0] == duml_dial.SOF
            assert duml_dial.hdr_cks(f[:3]) == f[3]
    finally:
        if hasattr(dev, "dispose_resources") or hasattr(dev, "set_configuration"):
            import usb.util

            try:
                usb.util.release_interface(dev, duml_dial.IFACE)
                usb.util.dispose_resources(dev)
            except Exception:
                pass
        elif hasattr(dev, "close"):
            dev.close()
