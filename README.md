# DJI Goggles 3 — device reference

Sanitized hardware / OS / DUML / ADB facts for the DJI Goggles 3
(`e3t_zv902`), plus host-side tools that talk the USB bulk command channel.

**Start here:** [DEVICE-REFERENCE.md](DEVICE-REFERENCE.md)

## Tools

| Script | Purpose |
|---|---|
| `duml_dial.py` | DUML v1 dialer on USB bulk iface 4 (pyusb + libusb0 fallback) |
| `usb0link.py` | ctypes shim over Assistant’s `libusb0.dll` (or `LIBUSB0_DLL`) |
| `kallsyms_from_dump.py` | Rebuild kallsyms from a `/dev/mem` dump; locate `selinux_state` |
| `disasm_fn.py` | Capstone disasm of one kernel symbol from the same dump |

```
pip install -r requirements.txt

# Enable ADB (boot gadget / DUML iface 4 required — see DEVICE-REFERENCE §9)
python duml_dial.py once 01 1b 2a 07 64 40

# Version / SN
python duml_dial.py once 00 bc 2a 00 01 40
python duml_dial.py once 00 bc 2a 00 51 40
```

No serial numbers, keys, or personal paths are included. Read them from a
live unit with the commands in the reference.
