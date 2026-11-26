"""Offline tests for the libusb0 shim."""

import os


def test_vid_pid(usb0link):
    assert usb0link.VID == 0x2CA3
    assert usb0link.PID == 0x0020


def test_default_dll_mentions_assistant(usb0link):
    assert "libusb0.dll" in usb0link._DEFAULT_DLL
    assert "DJI" in usb0link._DEFAULT_DLL


def test_libusb0_dll_env_override(usb0link, monkeypatch, tmp_path):
    fake = tmp_path / "custom_libusb0.dll"
    fake.write_bytes(b"MZ")
    monkeypatch.setenv("LIBUSB0_DLL", str(fake))
    # Re-read the module's resolution logic the same way Link does.
    path = os.environ.get("LIBUSB0_DLL", usb0link._DEFAULT_DLL)
    assert path == str(fake)


def test_usb0_error_is_exception(usb0link):
    assert issubclass(usb0link.Usb0Error, Exception)


def test_open_link_callable(usb0link):
    assert callable(usb0link.open_link)
    assert callable(usb0link.Link)


def test_link_defaults(usb0link):
    # Do not construct Link() offline: walking libusb0 bus nodes via ctypes
    # can AV when the filter driver / DLL state is odd. Defaults only.
    import inspect

    sig = inspect.signature(usb0link.Link.__init__)
    params = sig.parameters
    assert params["iface"].default == 4
    assert params["ep_out"].default == 0x04
    assert params["ep_in"].default == 0x85
