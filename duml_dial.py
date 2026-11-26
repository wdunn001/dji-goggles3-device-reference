"""Raw DUML V1 dialer on the Goggles 3 USB bulk command channel (iface 4).

Builds and exchanges DUML frames over pyusb, with a libusb0 fallback
(usb0link) when DJI Assistant's filter driver owns the interfaces.
"""

import sys
import time

import usb.core
import usb.util

SOF = 0x55
CRC_SEED = 0x3692
HDR_SEED = 0x77
EP_IN = 0x85
EP_OUT = 0x04
IFACE = 4

CRC_TABLE = []
for i in range(256):
    c = i
    for _ in range(8):
        c = (c >> 1) ^ 0x8408 if c & 1 else c >> 1
    CRC_TABLE.append(c)

HDR_TABLE = bytes.fromhex(
    "005ebce2613fdd83c29c7e20a3fd1f41"
    "9dc3217ffca2401e5f01e3bd3e6082dc"
    "237d9fc1421cfea0e1bf5d0380de3c62"
    "bee0025cdf81633d7c22c09e1d43a1ff"
    "4618faa427799bc584da3866e5bb5907"
    "db856739bae406581947a5fb7826c49a"
    "653bd987045ab8e6a7f91b45c6987a24"
    "f8a6441a99c7257b3a6486d85b05e7b9"
    "8cd2306eedb3510f4e10f2ac2f7193cd"
    "114fadf3702ecc92d38d6f31b2ec0e50"
    "aff1134dce90722c6d33d18f0c52b0ee"
    "326c8ed0530defb1f0ae4c1291cf2d73"
    "ca947628abf517490856b4ea6937d58b"
    "5709ebb536688ad495cb2977f4aa4816"
    "e9b7550b88d6346a2b7597c94a14f6a8"
    "742ac896154ba9f7b6e80a54d7896b35"
)


def hdr_cks(data, seed=HDR_SEED):
    s = seed
    for b in data:
        s = HDR_TABLE[b ^ s]
    return s


def crc16(data, seed=CRC_SEED):
    c = seed
    for b in data:
        c = (c >> 8) ^ CRC_TABLE[(b ^ c) & 0xFF]
    return c


def build(sender, receiver, cmd_set, cmd_id, payload, seq=0, attr=0x21):
    whole = 11 + len(payload) + 2
    tag = (whole & 0x3FF) | (1 << 10)
    out = bytearray()
    out.append(SOF)
    out += tag.to_bytes(2, "little")
    out.append(hdr_cks(out[:3]))
    out.append(sender)
    out.append(receiver)
    out += seq.to_bytes(2, "little")
    out.append(attr)  # request, ack need, no encryption unless bit 0 cleared
    out.append(cmd_set)
    out.append(cmd_id)
    out += payload
    body = bytes(out)
    c = crc16(body)
    out += c.to_bytes(2, "little")
    return bytes(out)


def open_link():
    # On Windows, Assistant's libusb0 filter owns MI_03–MI_07. A failed
    # pyusb/libusb-1.0 claim can poison that filter node, so try usb0link first.
    if sys.platform == "win32":
        import usb0link

        link = usb0link.open_link(IFACE)
        if link is not None:
            return link

    dev = usb.core.find(idVendor=0x2CA3, idProduct=0x0020)
    if dev is not None:
        try:
            try:
                dev.detach_kernel_driver(IFACE)
            except Exception:
                pass
            dev.set_configuration()
            usb.util.claim_interface(dev, IFACE)
            return dev
        except usb.core.USBError:
            pass

    if sys.platform != "win32":
        import usb0link

        link = usb0link.open_link(IFACE)
        if link is not None:
            return link

    raise SystemExit("Goggles 3 (2ca3:0020) not reachable on either USB stack")


def drain(dev, ms):
    dev.write(EP_OUT, b"\x00" * 6)
    time.sleep(ms / 1000.0)
    try:
        dev.read(EP_IN, 2048, timeout=200)
    except Exception:
        pass


def exchange(dev, frame, ms=1500, want_all=False):
    """Send one frame. Return frames that come back.

    The device answers a request with a one byte status ACK and then pushes the
    real payload as further frames, so a reader that stops at the first frame
    only ever sees the ACK. want_all keeps the window open and takes everything.
    """
    try:
        dev.read(EP_IN, 2048, timeout=100)
    except Exception:
        pass
    dev.write(EP_OUT, frame)
    end = time.time() + ms / 1000.0
    got = []
    while time.time() < end:
        try:
            data = bytes(dev.read(EP_IN, 2048, timeout=300))
        except Exception:
            # A read timeout here is just a gap in the stream, not the end of
            # it: the device pushes file chunks with pauses between them, and
            # breaking on the first gap loses the body.
            if want_all:
                continue
            break
        if not data:
            if want_all:
                continue
            break
        got.extend(parse(data))
        if got and not want_all:
            break
    return got


def parse(data):
    """Find 0x55 frames whose checksums verify inside a raw read."""
    out = []
    i = 0
    n = len(data)
    while i < n:
        if data[i] != SOF or i + 3 >= n:
            i += 1
            continue
        tag = int.from_bytes(data[i + 1 : i + 3], "little")
        whole = tag & 0x3FF
        if whole < 13 or i + whole > n:
            i += 1
            continue
        frame = data[i : i + whole]
        if hdr_cks(frame[:3]) != frame[3]:
            i += 1
            continue
        if crc16(frame[:-2]) != int.from_bytes(frame[-2:], "little"):
            i += 1
            continue
        out.append(frame)
        i += whole
    return out


def show(frames):
    if not frames:
        print("        no answer")
        return
    for f in frames:
        sender = f[4]
        receiver = f[5]
        seq = int.from_bytes(f[6:8], "little")
        body = f[11:-2]
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in body)
        print(
            "        set=%02x id=%02x sender=%02x receiver=%02x seq=%d len=%d payload=%s"
            % (f[9], f[10], sender, receiver, seq, len(body), body.hex(" "))
        )
        if text.strip("."):
            print("          as text: %s" % text[:120])


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "hello"
    dev = open_link()
    drain(dev, 1500)
    try:
        if mode == "hello":
            print("GENERAL 0x01 identity:")
            show(exchange(dev, build(0x2A, 0xBC, 0x00, 0x01, b"\x01")))
        elif mode == "dial":
            sets = [int(x, 16) for x in sys.argv[2].split(",")]
            ids = [int(x, 16) for x in sys.argv[3].split(",")]
            hits = []
            for s in sets:
                for c in ids:
                    f = exchange(dev, build(0x2A, 0xBC, s, c, b""), ms=900)
                    if f:
                        hits.append((s, c))
                        print("set=%02x id=%02x ->" % (s, c))
                        show(f)
                    time.sleep(0.05)
            print("answered:", ["%02x/%02x" % (s, c) for s, c in hits])
        elif mode == "dcs":
            # The stock identity read sends a 51 byte DCS body: flag at 0,
            # magic 0x30637001 at 14, module type 10 at 50. The two DCS calls
            # in the engine pass op 0 (write return route) and op 3 (probe).
            op = int(sys.argv[2], 16)
            body = bytearray(51)
            body[0] = op
            body[14:18] = (0x30637001).to_bytes(4, "little")
            body[50] = 10
            for label, payload in (
                ("body only", bytes(body)),
                ("op-prefixed", bytes([op]) + bytes(body)),
            ):
                print("GENERAL 0x2a DCS op %02x, %s:" % (op, label))
                show(exchange(dev, build(0x2A, 0xBC, 0x00, 0x2A, payload), ms=3000, want_all=True))
        elif mode == "listen":
            ms = int(sys.argv[2]) if len(sys.argv) > 2 else 4000
            print("listening %d ms, no send:" % ms)
            dev.write(EP_OUT, b"\x00" * 6)
            end = time.time() + ms / 1000.0
            pushed = []
            while time.time() < end:
                try:
                    data = bytes(dev.read(EP_IN, 2048, timeout=500))
                except Exception:
                    continue
                if data:
                    pushed.extend(parse(data))
            print("unsolicited frames: %d" % len(pushed))
            show(pushed[:12])
        elif mode == "idscan":
            # One module, many commands: the transpose of addrsweep.
            recv = int(sys.argv[2], 16)
            cmd_set = int(sys.argv[3], 16)
            lo = int(sys.argv[4], 16)
            hi = int(sys.argv[5], 16)
            payload = bytes.fromhex(sys.argv[6].replace(" ", "")) if len(sys.argv) > 6 else b""
            print("to %02x set=%02x ids %02x..%02x:" % (recv, cmd_set, lo, hi))
            for c in range(lo, hi + 1):
                for f in exchange(dev, build(0x2A, recv, cmd_set, c, payload), ms=380, want_all=True):
                    if f[10] == 0x81:
                        continue
                    body = f[11:-2]
                    text = "".join(chr(b) if 32 <= b < 127 else "." for b in body)
                    print("  %02x -> id=%02x len=%d %s%s"
                          % (c, f[10], len(body), body.hex(" "),
                             ("  | " + text[:90]) if text.strip(".") else ""))
        elif mode == "addrsweep":
            # The device routes by packed module address (type | index<<5), so a
            # command that is unregistered at one address may be registered at
            # another. Walk receiver addresses with one command and report which
            # addresses answer, including the bare valid-handler ACK.
            cmd_set = int(sys.argv[2], 16)
            cmd_id = int(sys.argv[3], 16)
            payload = bytes.fromhex(sys.argv[4].replace(" ", "")) if len(sys.argv) > 4 else b""
            lo = int(sys.argv[5], 16) if len(sys.argv) > 5 else 0x00
            hi = int(sys.argv[6], 16) if len(sys.argv) > 6 else 0xFF
            print("set=%02x id=%02x, receiver %02x..%02x:" % (cmd_set, cmd_id, lo, hi))
            for r in range(lo, hi + 1):
                for f in exchange(dev, build(0x2A, r, cmd_set, cmd_id, payload), ms=320, want_all=True):
                    if f[10] == 0x81:
                        continue
                    body = f[11:-2]
                    text = "".join(chr(b) if 32 <= b < 127 else "." for b in body)
                    print("  to %02x -> id=%02x len=%d %s%s"
                          % (r, f[10], len(body), body.hex(" "),
                             ("  | " + text[:80]) if text.strip(".") else ""))
        elif mode == "probeall":
            # Same walk as sweep, but the one byte valid-handler ACK is kept, so
            # this reads as the handler map rather than only the loud handlers.
            cmd_set = int(sys.argv[2], 16)
            lo = int(sys.argv[3], 16)
            hi = int(sys.argv[4], 16)
            payload = bytes.fromhex(sys.argv[5].replace(" ", ""))
            print("set=%02x ids %02x..%02x, all answers except the identity broadcast:"
                  % (cmd_set, lo, hi))
            for c in range(lo, hi + 1):
                for f in exchange(dev, build(0x2A, 0xBC, cmd_set, c, payload), ms=450, want_all=True):
                    if f[10] == 0x81:
                        continue
                    body = f[11:-2]
                    text = "".join(chr(b) if 32 <= b < 127 else "." for b in body)
                    print("  %02x -> id=%02x len=%d %s%s"
                          % (c, f[10], len(body), body.hex(" "),
                             ("  | " + text[:80]) if text.strip(".") else ""))
        elif mode == "sweep":
            # Send one payload across a command id range and report only frames
            # that are not the plain one byte ACK and not the identity broadcast.
            cmd_set = int(sys.argv[2], 16)
            lo = int(sys.argv[3], 16)
            hi = int(sys.argv[4], 16)
            payload = bytes.fromhex(sys.argv[5].replace(" ", ""))
            interesting = []
            for c in range(lo, hi + 1):
                frames = exchange(dev, build(0x2A, 0xBC, cmd_set, c, payload), ms=450, want_all=True)
                for f in frames:
                    body = f[11:-2]
                    if f[10] == 0x81:
                        continue
                    if f[10] == c and body == b"\x01":
                        continue
                    interesting.append((c, f))
            print("set=%02x ids %02x..%02x, %d unusual frame(s):" % (cmd_set, lo, hi, len(interesting)))
            for c, f in interesting[:20]:
                print("  sent %02x -> set=%02x id=%02x seq=%d payload=%s"
                      % (c, f[9], f[10], int.from_bytes(f[6:8], "little"), f[11:-2].hex(" ")))
        elif mode == "dcs2":
            # The DCS envelope exactly as the vendor engine encodes it in
            # FUN_140142e2c: payload = 0x08, one flag byte from the request
            # object, then the request string, which FUN_14014db88 builds as
            # op byte, path, optional extra. Sender is the PC module 0x0a and
            # the receiver is 0x5d, or 0x97 for the second target. The engine
            # sends this with header attributes 0x40, not the 0x21 used by the
            # other probes.
            flag = int(sys.argv[2], 16)
            op = int(sys.argv[3], 16)
            path = bytes.fromhex(sys.argv[4].replace(" ", ""))
            recv = int(sys.argv[5], 16) if len(sys.argv) > 5 else 0x5D
            attr = int(sys.argv[6], 16) if len(sys.argv) > 6 else 0x40
            extra = bytes.fromhex(sys.argv[7].replace(" ", "")) if len(sys.argv) > 7 else b""
            payload = bytes([0x08, flag, op]) + path + extra
            print("to %02x attr %02x, DCS env 08 %02x op %02x path %r:"
                  % (recv, attr, flag, op, path.decode("latin1")))
            show(exchange(dev, build(0x0A, recv, 0x00, 0x2A, payload, attr=attr),
                          ms=3000, want_all=True))
        elif mode == "dcsop":
            # DCS request as the engine builds it: payload = op byte, then the
            # path, then an optional extra. The engine sends it from module 0x0a
            # to the device address, not from the 0x2a/0xbc pair.
            op = int(sys.argv[2], 16)
            path = sys.argv[3] if len(sys.argv) > 3 else ""
            sender = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0x0A
            recv = int(sys.argv[5], 16) if len(sys.argv) > 5 else 0x5D
            payload = bytes([op]) + path.encode()
            print("set=00 id=2a from %02x to %02x, DCS op %02x path %r (%d byte payload):"
                  % (sender, recv, op, path, len(payload)))
            show(exchange(dev, build(sender, recv, 0x00, 0x2A, payload), ms=2500, want_all=True))
        elif mode == "once":
            # One frame, sent first, with nothing else on the wire before it.
            # The link open writes a probe frame to find the right node, and a
            # stateful peer may count that as traffic, so this is for questions
            # like "does the first request of a session behave differently".
            recv = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x5D
            sender = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0x0A
            cmd_set = int(sys.argv[5], 16) if len(sys.argv) > 5 else 0x00
            cmd_id = int(sys.argv[6], 16) if len(sys.argv) > 6 else 0x2A
            attr = int(sys.argv[7], 16) if len(sys.argv) > 7 else 0x40
            seq = int(sys.argv[8], 16) if len(sys.argv) > 8 else 0x270C
            ms = int(sys.argv[9]) if len(sys.argv) > 9 else 4000
            payload = bytes.fromhex(sys.argv[2])
            frames = exchange(dev, build(sender, recv, cmd_set, cmd_id, payload,
                                         seq=seq, attr=attr),
                              ms=ms, want_all=True)
            for f in frames:
                body = f[11:-2]
                text = "".join(chr(b) if 32 <= b < 127 else "." for b in body)
                print("id=%02x from %02x attr=%02x seq=%d len=%d"
                      % (f[10], f[4], f[8], int.from_bytes(f[6:8], "little"),
                         len(body)))
                print("   ", body.hex(" ")[:400])
                if text.strip("."):
                    print("      | %s" % text[:300])
                if f[10] == 0x81:
                    continue
        elif mode == "batch":
            # Run a whole probe matrix in one process. One line per probe:
            # label, attributes byte, payload hex, and optionally cmd_set and
            # cmd_id (default 00 2a). The libusb0 filter driver starts refusing
            # claims after enough short lived processes have come and gone, so
            # batching is not a convenience, it is what keeps the channel
            # usable.
            recv = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x5D
            sender = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0x0A
            for line in open(sys.argv[2], encoding="utf-8"):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                attr = int(parts[1], 16)
                payload = bytes.fromhex(parts[2])
                cmd_set = int(parts[3], 16) if len(parts) > 3 else 0x00
                cmd_id = int(parts[4], 16) if len(parts) > 4 else 0x2A
                seq = int(parts[5], 16) if len(parts) > 5 else 0
                # Some handlers (the 0x4f config reader) push their windows
                # seconds apart, so let a line carry its own window in ms.
                ms = int(parts[6]) if len(parts) > 6 else 2500
                frames = exchange(dev, build(sender, recv, cmd_set, cmd_id,
                                             payload, attr=attr, seq=seq),
                                  ms=ms, want_all=True)
                replies = [f for f in frames if f[10] != 0x81]
                brief = "; ".join("id=%02x %s" % (f[10], f[11:-2].hex(" "))
                                  for f in replies[:3]) or "no answer"
                print("%-26s %s" % (parts[0], brief[:150]))
                if len(sys.argv) > 5:
                    # Full payloads, for reading a file header or body whose
                    # length runs past the summary width.
                    for f in replies:
                        body = f[11:-2]
                        text = "".join(chr(b) if 32 <= b < 127 else "."
                                       for b in body)
                        print("      seq=%d attr=%02x len=%d %s"
                              % (int.from_bytes(f[6:8], "little"), f[8],
                                 len(body), body.hex(" ")))
                        if text.strip("."):
                            print("        | %s" % text)
        elif mode == "send":
            cmd_set = int(sys.argv[2], 16)
            cmd_id = int(sys.argv[3], 16)
            payload = bytes.fromhex(sys.argv[4].replace(" ", ""))
            recv = int(sys.argv[5], 16) if len(sys.argv) > 5 else 0xBC
            sender = int(sys.argv[6], 16) if len(sys.argv) > 6 else 0x2A
            attr = int(sys.argv[7], 16) if len(sys.argv) > 7 else 0x21
            print("set=%02x id=%02x from %02x to %02x attr %02x, payload %d bytes:"
                  % (cmd_set, cmd_id, sender, recv, attr, len(payload)))
            show(exchange(dev, build(sender, recv, cmd_set, cmd_id, payload, attr=attr),
                          ms=3000, want_all=True))
    finally:
        if hasattr(dev, "dispose_resources") or hasattr(dev, "set_configuration"):
            usb.util.release_interface(dev, IFACE)
            usb.util.dispose_resources(dev)
        else:
            dev.close()


if __name__ == "__main__":
    main()
