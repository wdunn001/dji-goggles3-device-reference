"""ctypes shim over libusb-win32 (libusb-0.1) for the Goggles 3 bulk iface.

When DJI Assistant 2's libusb0 filter owns MI_03–MI_07, libusb-1.0/pyusb
cannot open the device. This loads Assistant's 64-bit libusb0.dll (or
LIBUSB0_DLL if set) and exposes write(ep, data) / read(ep, size, timeout).
"""

import ctypes
import os

_DEFAULT_DLL = (
    r"C:\Program Files (x86)\DJI Product\DJI Assistant 2 (Consumer Drones"
    r" Series)\Drivers\Drivers_Win10\DJI_BULK\bulk_amd64\libusb0.dll"
)
DLL = os.environ.get("LIBUSB0_DLL", _DEFAULT_DLL)
VID = 0x2CA3
PID = 0x0020


class Usb0Error(Exception):
    pass


def _u64(addr, off):
    return ctypes.c_uint64.from_address(addr + off).value


def _readable(addr, size=48):
    try:
        return ctypes.string_at(addr, size)
    except Exception:
        return b""


class Link:
    """One open handle on the goggles, over the libusb0 kernel filter."""

    def __init__(self, path=DLL, vid=VID, pid=PID, iface=4, ep_out=0x04,
                 ep_in=0x85):
        self.lib = ctypes.CDLL(path)
        self._proto()
        self.lib.usb_init()
        self.lib.usb_find_busses()
        self.lib.usb_find_devices()
        want = bytes([vid & 0xFF, vid >> 8, pid & 0xFF, pid >> 8])
        # The filter driver exposes one node per MI interface, so more than one
        # node carries the goggles' ids. Pick the one that takes bulk traffic on
        # the DUML endpoints, which is interface 4.
        why = []
        for node in self._nodes(want):
            handle = self.lib.usb_open(node)
            if not handle:
                why.append("open failed")
                continue
            rc = self.lib.usb_claim_interface(handle, iface)
            if rc < 0:
                why.append("claim %d" % rc)
                self.lib.usb_close(handle)
                continue
            self.lib.usb_set_altinterface(handle, 0)
            probe = (ctypes.c_ubyte * 6).from_buffer_copy(b"\x00" * 6)
            rc = self.lib.usb_bulk_write(handle, ep_out, probe, 6, 500)
            if rc < 0:
                # An aborted transfer by another program, a download cut short
                # for example, leaves the bulk endpoints stalled and every later
                # write fails. libusb0 can clear that; without this the channel
                # looks dead until the device is replugged.
                self.lib.usb_clear_halt(handle, ep_out)
                self.lib.usb_clear_halt(handle, ep_in)
                rc = self.lib.usb_bulk_write(handle, ep_out, probe, 6, 500)
            if rc < 0:
                why.append("write %d" % rc)
                self.lib.usb_release_interface(handle, iface)
                self.lib.usb_close(handle)
                continue
            self.dev, self.handle, self.iface = node, handle, iface
            return
        raise Usb0Error("no %04x:%04x interface %d taking bulk traffic (%s)"
                        % (vid, pid, iface, ", ".join(why) or "no node"))

    def _proto(self):
        lib = self.lib
        vp = ctypes.c_void_p
        lib.usb_init.restype = None
        lib.usb_find_busses.restype = ctypes.c_int
        lib.usb_find_devices.restype = ctypes.c_int
        lib.usb_get_busses.restype = vp
        lib.usb_open.argtypes = [vp]
        lib.usb_open.restype = vp
        lib.usb_close.argtypes = [vp]
        lib.usb_close.restype = ctypes.c_int
        lib.usb_claim_interface.argtypes = [vp, ctypes.c_int]
        lib.usb_claim_interface.restype = ctypes.c_int
        lib.usb_release_interface.argtypes = [vp, ctypes.c_int]
        lib.usb_release_interface.restype = ctypes.c_int
        lib.usb_set_altinterface.argtypes = [vp, ctypes.c_ubyte]
        lib.usb_set_altinterface.restype = ctypes.c_int
        for name in ("usb_bulk_write", "usb_bulk_read"):
            getattr(lib, name).argtypes = [
                vp,
                ctypes.c_uint,
                ctypes.c_void_p,
                ctypes.c_int,
                ctypes.c_int,
            ]
            getattr(lib, name).restype = ctypes.c_int
        lib.usb_clear_halt.argtypes = [vp, ctypes.c_uint]
        lib.usb_clear_halt.restype = ctypes.c_int

    def _nodes(self, want):
        """Every node in the bus and device chains carrying the id pair.

        The struct offsets are not stable across libusb0 builds: the DJI build
        in use here keeps the device descriptor at +544, where upstream libusb
        puts it near +286. So rather than hardcode an offset, read each node and
        keep any pointer that lands on a record holding the vendor and product
        pair.
        """
        bus = self.lib.usb_get_busses()
        seen, queue, found = set(), [bus], []
        while queue:
            node = queue.pop(0)
            if not node or node in seen:
                continue
            seen.add(node)
            if len(seen) > 128:
                break
            blob = _readable(node, 704)
            if want in blob[:600]:
                found.append(node)
                continue
            for off in range(0, 704, 8):
                p = int.from_bytes(blob[off:off + 8], "little")
                if 0x1000 < p < 0x7FFFFFFFFFFF:
                    queue.append(p)
        return found

    def write(self, ep, data):
        buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        rc = self.lib.usb_bulk_write(self.handle, ep, buf, len(data), 2000)
        if rc < 0:
            raise Usb0Error("bulk_write -> %d" % rc)
        return rc

    def read(self, ep, size, timeout=1000):
        buf = (ctypes.c_ubyte * size)()
        rc = self.lib.usb_bulk_read(self.handle, ep, buf, size, timeout)
        if rc < 0:
            raise Usb0Error("bulk_read -> %d" % rc)
        return bytes(bytearray(buf)[:rc])

    def close(self):
        try:
            self.lib.usb_release_interface(self.handle, self.iface)
        except Exception:
            pass
        try:
            self.lib.usb_close(self.handle)
        except Exception:
            pass


def open_link(iface=4):
    """Open the goggles over libusb0, or None if that stack is not in use.

    The interface can still be held for a moment by the process that just
    exited, and libusb0 reports that as a failed claim, so retry a few times
    before giving up.
    """
    import time

    for attempt in range(8):
        try:
            return Link(iface=iface)
        except (OSError, Usb0Error) as exc:
            last = exc
            time.sleep(0.4 + 0.4 * attempt)
    print("libusb0 path unavailable: %s" % last, file=__import__("sys").stderr)
    return None
