"""Offline tests for DUML frame build / CRC / parse."""


def test_hdr_cks_deterministic(duml_dial):
    hdr = bytes([0x55, 0x0E, 0x04])
    a = duml_dial.hdr_cks(hdr)
    b = duml_dial.hdr_cks(hdr)
    assert a == b
    assert 0 <= a <= 0xFF


def test_crc16_empty_seed(duml_dial):
    assert duml_dial.crc16(b"") == duml_dial.CRC_SEED


def test_build_sof_and_length(duml_dial):
    frame = duml_dial.build(0x2A, 0xBC, 0x00, 0x01, b"\x00", seq=1, attr=0x40)
    assert frame[0] == duml_dial.SOF
    tag = int.from_bytes(frame[1:3], "little")
    whole = tag & 0x3FF
    version = (tag >> 10) & 0x3F
    assert version == 1
    assert whole == len(frame)
    assert whole == 11 + 1 + 2


def test_build_header_checksum(duml_dial):
    frame = duml_dial.build(0x2A, 0x1B, 0x07, 0x64, b"\x01", attr=0x40)
    assert duml_dial.hdr_cks(frame[:3]) == frame[3]


def test_build_crc16_trailer(duml_dial):
    frame = duml_dial.build(0x2A, 0xBC, 0x00, 0x51, b"", seq=0x270C, attr=0x40)
    body_crc = duml_dial.crc16(frame[:-2])
    assert int.from_bytes(frame[-2:], "little") == body_crc


def test_build_fields(duml_dial):
    payload = bytes.fromhex("010203")
    frame = duml_dial.build(0x2A, 0xBC, 0x00, 0x01, payload, seq=7, attr=0x40)
    assert frame[4] == 0x2A
    assert frame[5] == 0xBC
    assert int.from_bytes(frame[6:8], "little") == 7
    assert frame[8] == 0x40
    assert frame[9] == 0x00
    assert frame[10] == 0x01
    assert frame[11:-2] == payload


def test_parse_roundtrip(duml_dial):
    frame = duml_dial.build(0x2A, 0xBC, 0x00, 0x01, b"\x00", seq=42, attr=0x40)
    got = duml_dial.parse(frame)
    assert got == [frame]


def test_parse_with_noise(duml_dial):
    frame = duml_dial.build(0x2A, 0xBC, 0x00, 0x51, b"", attr=0x40)
    blob = b"\x00\xff" + frame + b"\xaa"
    got = duml_dial.parse(blob)
    assert got == [frame]


def test_parse_rejects_bad_crc(duml_dial):
    frame = bytearray(duml_dial.build(0x2A, 0xBC, 0x00, 0x01, b"\x00"))
    frame[-1] ^= 0xFF
    assert duml_dial.parse(bytes(frame)) == []


def test_parse_rejects_bad_header_cks(duml_dial):
    frame = bytearray(duml_dial.build(0x2A, 0xBC, 0x00, 0x01, b"\x00"))
    frame[3] ^= 0xFF
    assert duml_dial.parse(bytes(frame)) == []


def test_adb_enable_frame_shape(duml_dial):
    """Canonical 07/64 enable frame used in DEVICE-REFERENCE §9."""
    frame = duml_dial.build(0x2A, 0x1B, 0x07, 0x64, b"\x01", attr=0x40)
    assert frame[4] == 0x2A
    assert frame[5] == 0x1B
    assert frame[9] == 0x07
    assert frame[10] == 0x64
    assert frame[11:-2] == b"\x01"
    assert duml_dial.parse(frame) == [frame]


def test_endpoints_and_iface(duml_dial):
    assert duml_dial.IFACE == 4
    assert duml_dial.EP_OUT == 0x04
    assert duml_dial.EP_IN == 0x85
