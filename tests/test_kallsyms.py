"""Offline tests for kallsyms recovery helpers."""


def test_u_helpers(kallsyms):
    blob = (0x1234).to_bytes(2, "little") + (0xABCDEF01).to_bytes(4, "little")
    blob += (0x1122334455667788).to_bytes(8, "little")
    assert kallsyms.u16(blob, 0) == 0x1234
    assert kallsyms.u32(blob, 2) == 0xABCDEF01
    assert kallsyms.u64(blob, 6) == 0x1122334455667788


def test_s32_signed(kallsyms):
    neg = (-5).to_bytes(4, "little", signed=True)
    assert kallsyms.s32(neg, 0) == -5


def test_parse_names_rejects_empty(kallsyms):
    assert kallsyms.parse_names(b"", 0, 1) is None


def test_parse_names_simple(kallsyms):
    # one name record: len=2, two token indices
    data = bytes([2, 0x41, 0x42]) + b"\x00" * 8
    end = kallsyms.parse_names(data, 0, 1)
    assert end == 3


def test_parse_names_rejects_zero_len(kallsyms):
    assert kallsyms.parse_names(b"\x00\x01", 0, 1) is None


def test_locate_empty_dump(kallsyms):
    assert kallsyms.locate(b"\x00" * 64) is None


def test_locate_random_noise(kallsyms):
    noise = bytes((i * 17) & 0xFF for i in range(4096))
    assert kallsyms.locate(noise) is None


def test_main_missing_file_raises(kallsyms, tmp_path, monkeypatch):
    missing = tmp_path / "nope.bin"
    monkeypatch.setattr(
        "sys.argv",
        ["kallsyms_from_dump.py", str(missing)],
    )
    try:
        kallsyms.main()
        raise AssertionError("expected FileNotFoundError")
    except FileNotFoundError:
        pass


def test_main_no_tables(kallsyms, tmp_path, monkeypatch):
    dump = tmp_path / "empty.bin"
    dump.write_bytes(b"\x00" * 256)
    monkeypatch.setattr(
        "sys.argv",
        ["kallsyms_from_dump.py", str(dump)],
    )
    assert kallsyms.main() == 1
