import struct
import zlib

from PIL import Image

from rainy75v2_monitor.protocol import (
    COVER_FMT_INDEX6_48,
    REPORT_SIZE,
    build_be1a,
    build_ips_query,
    build_op28_packets,
    decode_mode,
    encode_cover_indexed_6bit,
    parse_e4_ack,
    sum16,
)


def test_build_be1a_structure_and_checksum():
    frame = build_ips_query(2)
    assert len(frame) == REPORT_SIZE
    assert frame[0:3] == bytes([0xBE, 0x1A, 11])
    assert frame[3:8] == bytes([0x0D, 11, 2, 0, 0])
    expected = sum16(frame[3:8])
    assert struct.unpack_from("<H", frame, 8)[0] == expected
    assert frame[10] == 0xED
    assert frame[11:] == b"\x00" * (REPORT_SIZE - 11)


def test_parse_e4_ack_valid_and_legacy():
    head = bytes([0xBE, 0xE4, 0x0E, 0x84, 0x04, 0x00, 0x00, 0xB2, 0x01, 0x56, 0x00])
    chk = struct.pack("<H", sum16(head))
    ack = parse_e4_ack(head + chk + b"\xED")
    assert ack is not None
    assert ack.checksum_valid is True
    assert ack.legacy_fixed_checksum is False
    assert ack.sub == 0xB2
    assert ack.status == 1
    assert ack.value == 0x0056

    legacy = parse_e4_ack(head + struct.pack("<H", 0x0357) + b"\xED")
    assert legacy is not None
    assert legacy.checksum_valid is False
    assert legacy.legacy_fixed_checksum is True


def test_cover_encoding_and_op28_packets():
    img48 = Image.new("RGB", (48, 48), (120, 200, 255))
    payload48 = encode_cover_indexed_6bit(img48, size=48)
    assert len(payload48) == 1856

    img64 = Image.new("RGB", (64, 64), (255, 100, 80))
    payload64 = encode_cover_indexed_6bit(img64, size=64)
    assert len(payload64) == 3200

    pkts = build_op28_packets(7, payload48, width=48, height=48, fmt=COVER_FMT_INDEX6_48)
    assert len(pkts) >= 3
    # BEGIN packet contains CRC32 of payload at offset 3 + 5 + 5 = 13
    begin_payload_len = pkts[0][2] - 11
    begin_payload = pkts[0][8 : 8 + begin_payload_len]
    sub, rev, w, h, fmt, crc = struct.unpack_from("<BHBBBI", begin_payload, 0)
    assert (sub, rev, w, h, fmt) == (0, 7, 48, 48, COVER_FMT_INDEX6_48)
    assert crc == (zlib.crc32(payload48) & 0xFFFFFFFF)
    # Last packet is COMMIT (sub=2, rev=7)
    commit_payload = pkts[-1][8:11]
    assert struct.unpack("<BH", commit_payload) == (2, 7)


def test_decode_mode():
    assert decode_mode(0) == "2.4G"
    assert decode_mode(1) == "USB"
    assert decode_mode(2) == "BT1"
