# DJI Goggles 3 — device reference

Hardware, OS, filesystem, DUML, and ADB notes for the DJI Goggles 3
(`e3t_zv902`), plus host tools for the USB bulk command channel.

Full write-up: [DEVICE-REFERENCE.md](DEVICE-REFERENCE.md)

## Requirements

- Python 3.10+
- Windows host recommended for the libusb0 path (DJI Assistant 2 filter driver)
- Optional: `adb` on `PATH` for the ADB sections of the reference
- Optional: DJI Assistant 2 installed (provides `libusb0.dll`), or set
  `LIBUSB0_DLL` to a 64-bit libusb-win32 DLL

## Setup

From the repo root:

```powershell
# Windows (PowerShell)
.\scripts\setup.ps1
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
./scripts/setup.sh
source .venv/bin/activate
```

The setup script creates `.venv`, upgrades pip, and installs the package
with development extras (`pyusb`, `capstone`, `pytest`).

Manual equivalent:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Unix:    source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e ".[dev]"
```

## Tools

| Command | Purpose |
|---|---|
| `duml-dial` / `python duml_dial.py` | DUML v1 dialer (USB bulk iface 4) |
| `usb0link.py` | libusb0 fallback used by the dialer |
| `kallsyms-from-dump` / `python kallsyms_from_dump.py` | Rebuild kallsyms from a `/dev/mem` dump |
| `disasm-fn` / `python disasm_fn.py` | Capstone disasm of one kernel symbol |

```bash
# Identity (glass 0xbc) — boot gadget with DUML on iface 4
duml-dial once 00 bc 2a 00 01 40
duml-dial once 00 bc 2a 00 51 40

# Enable ADB — see DEVICE-REFERENCE §9
duml-dial once 01 1b 2a 07 64 40
```

Close DJI Assistant (`DJIService`) before opening the bulk interface, or the
claim may fail. If pyusb cannot open the device, the dialer falls back to
`usb0link` automatically.

## Tests

```bash
pytest
```

Offline unit tests always run. Live USB checks are skipped unless a Goggles 3
(`2CA3:0020`) is present, or you force them:

```bash
pytest -m device          # only live device tests
pytest -m "not device"    # offline only
```

## Layout

```
DEVICE-REFERENCE.md     product / protocol reference
duml_dial.py            DUML dialer CLI
usb0link.py             libusb0 ctypes shim
kallsyms_from_dump.py   kallsyms recovery
disasm_fn.py            symbol disassembly
scripts/setup.ps1       Windows setup
scripts/setup.sh        Unix setup
tests/                  pytest suite
```
