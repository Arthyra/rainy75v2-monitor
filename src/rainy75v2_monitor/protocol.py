"""Rainy75 V2 TFT USB HID protocol helpers.

Implemented strictly from the community specification documented in
xixiaotiam1219-lab/rainy75v2-tft (docs/protocol.md, MIT License).
NOTE: Verified by local unit tests only; NOT yet tested on physical hardware.
"""

from __future__ import annotations

from dataclasses import dataclass
import struct
import zlib
from typing import Iterable

from PIL import Image

VID = 0x36B0
PID = 0x3075
USAGE_PAGE = 0xFF60
USAGE = 0x61
REPORT_SIZE = 256

OP_IPS_QUERY = 11
OP_LY1_QUERY = 22
OP_LY1_HELLO = 24
OP_LY1_COVER = 28

COVER_FMT_RGB565_64 = 1
COVER_FMT_INDEX6_64 = 2
COVER_FMT_INDEX6_48 = 3

MODE_NAMES = {
    0: "2.4G",
    1: "USB",
    2: "BT1",
    3: "BT2",
    4: "BT3",
}


def sum16(data: bytes | bytearray) -> int:
    """16-bit wrapping additive checksum."""
    return sum(data) & 0xFFFF


def build_be1a(op: int, id_value: int = 0, payload: bytes = b"") -> bytes:
    """Build a 256-byte padded BE 1A control frame."""
    if not (0 <= op <= 0xFF):
        raise ValueError(f"op out of range: {op}")
    if not (0 <= id_value <= 0xFFFF):
        raise ValueError(f"id_value out of range: {id_value}")
    frame_len = 11 + len(payload)
    if frame_len > 255 or frame_len + 1 > REPORT_SIZE:
        raise ValueError(f"payload too large for single HID report: {len(payload)} bytes")

    body = bytes([0x0D, op, id_value & 0xFF, (id_value >> 8) & 0xFF, 0x00]) + bytes(payload)
    chk = sum16(body)
    packet = bytearray([0xBE, 0x1A, frame_len])
    packet.extend(body)
    packet.extend(struct.pack("<H", chk))
    packet.append(0xED)
    if len(packet) < REPORT_SIZE:
        packet.extend(b"\x00" * (REPORT_SIZE - len(packet)))
    return bytes(packet)


@dataclass(frozen=True)
class E4Ack:
    sub: int
    status: int
    value: int
    checksum_valid: bool
    legacy_fixed_checksum: bool = False


def parse_e4_ack(frame: bytes | bytearray) -> E4Ack | None:
    """Parse a BE E4 response descriptor.

    Expected layout:
      BE E4 0E 84 04 00 00 SUB STATUS VALUE_LO VALUE_HI SUM_LO SUM_HI ED
    """
    if len(frame) < 14:
        return None
    if frame[0:7] != bytes([0xBE, 0xE4, 0x0E, 0x84, 0x04, 0x00, 0x00]) or frame[13] != 0xED:
        return None
    sub = frame[7]
    status = frame[8]
    value = struct.unpack_from("<H", frame, 9)[0]
    got_chk = struct.unpack_from("<H", frame, 11)[0]
    expected_chk = sum16(frame[0:11])
    legacy_fixed = got_chk == 0x0357 and got_chk != expected_chk
    return E4Ack(
        sub=sub,
        status=status,
        value=value,
        checksum_valid=(got_chk == expected_chk),
        legacy_fixed_checksum=legacy_fixed,
    )


def build_ips_query(field_id: int) -> bytes:
    """Build OP 11 read request (ID 0=cap, 1=key, 2=battery, 3=mode, 14/15=chip info)."""
    return build_be1a(OP_IPS_QUERY, id_value=field_id)


def build_ly1_hello() -> bytes:
    """Build OP 24 LY1 HELLO packet."""
    return build_be1a(OP_LY1_HELLO, 0)


def build_ly1_query(field: int) -> bytes:
    """Build OP 22 LY1 status query packet."""
    return build_be1a(OP_LY1_QUERY, field)


def decode_mode(raw_mode: int) -> str:
    return MODE_NAMES.get(raw_mode, f"M{raw_mode}")


def rgb888_to_rgb565(r: int, g: int, b: int) -> int:
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def encode_cover_indexed_6bit(img: Image.Image, size: int = 48) -> bytes:
    """Encode an image into LY1 OP 28 64-color 6-bit indexed cover payload.

    Payload layout:
      - 128 bytes: 64 * u16LE RGB565 palette
      - packed continuous 6-bit LSB-first index stream
    Expected lengths:
      - size=48 -> 1856 bytes (format 3)
      - size=64 -> 3200 bytes (format 2)
    """
    if size not in (48, 64):
        raise ValueError(f"Unsupported indexed cover size: {size}")
    rgb = img.convert("RGB").resize((size, size), Image.Resampling.NEAREST)
    quant = rgb.quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    raw_pal = quant.getpalette() or []
    palette_bytes = bytearray(128)
    for idx in range(64):
        base = idx * 3
        r = raw_pal[base] if base < len(raw_pal) else 0
        g = raw_pal[base + 1] if base + 1 < len(raw_pal) else 0
        b = raw_pal[base + 2] if base + 2 < len(raw_pal) else 0
        struct.pack_into("<H", palette_bytes, idx * 2, rgb888_to_rgb565(r, g, b))

    raw_pixels = (
        quant.get_flattened_data()
        if hasattr(quant, "get_flattened_data")
        else quant.getdata()
    )
    pixels = list(raw_pixels)
    acc = 0
    bits = 0
    stream = bytearray()
    for p in pixels:
        acc |= (p & 0x3F) << bits
        bits += 6
        while bits >= 8:
            stream.append(acc & 0xFF)
            acc >>= 8
            bits -= 8
    if bits > 0:
        stream.append(acc & 0xFF)

    payload = bytes(palette_bytes) + bytes(stream)
    expected = 1856 if size == 48 else 3200
    if len(payload) != expected:
        raise RuntimeError(f"Unexpected cover payload size {len(payload)}, expected {expected}")
    return payload


def build_op28_packets(
    revision: int,
    payload: bytes,
    *,
    width: int = 48,
    height: int = 48,
    fmt: int = COVER_FMT_INDEX6_48,
    palette_hint: Iterable[int] = (0, 0, 0, 0),
    chunk_size: int = 200,
) -> list[bytes]:
    """Build OP 28 temporary cover BEGIN / DATA / COMMIT packets."""
    hints = list(palette_hint)[:4]
    while len(hints) < 4:
        hints.append(0)
    crc = zlib.crc32(payload) & 0xFFFFFFFF

    begin_payload = struct.pack(
        "<BHBBBI4H",
        0,  # BEGIN
        revision & 0xFFFF,
        width & 0xFF,
        height & 0xFF,
        fmt & 0xFF,
        crc,
        hints[0],
        hints[1],
        hints[2],
        hints[3],
    )
    packets = [build_be1a(OP_LY1_COVER, 0, begin_payload)]

    for offset in range(0, len(payload), chunk_size):
        chunk = payload[offset : offset + chunk_size]
        data_payload = struct.pack("<BHH", 1, revision & 0xFFFF, offset) + chunk
        packets.append(build_be1a(OP_LY1_COVER, 0, data_payload))

    commit_payload = struct.pack("<BH", 2, revision & 0xFFFF)
    packets.append(build_be1a(OP_LY1_COVER, 0, commit_payload))
    return packets


def build_op28_clear(revision: int) -> bytes:
    return build_be1a(OP_LY1_COVER, 0, struct.pack("<BH", 3, revision & 0xFFFF))


class Rainy75HidClient:
    """Thin optional USB HID wrapper (requires `pip install hidapi`).

    Never opened automatically unless the user explicitly invokes hardware I/O.
    """

    def __init__(self, vid: int = VID, pid: int = PID) -> None:
        self.vid = vid
        self.pid = pid
        self._device = None

    def open(self) -> None:
        try:
            import hid  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "hidapi is not installed. Run `pip install hidapi` to connect over USB HID."
            ) from exc

        target_path = None
        for info in hid.enumerate(self.vid, self.pid):
            if info.get("usage_page") == USAGE_PAGE and info.get("usage") == USAGE:
                target_path = info.get("path")
                break
        if target_path is None:
            raise RuntimeError(
                f"Rainy75 V2 HID interface ({self.vid:04X}:{self.pid:04X} "
                f"FF60:61) not found. Ensure USB cable is connected and WOBHub is closed."
            )
        dev = hid.device()
        dev.open_path(target_path)
        dev.set_nonblocking(False)
        self._device = dev

    def close(self) -> None:
        if self._device is not None:
            self._device.close()
            self._device = None

    def __enter__(self) -> "Rainy75HidClient":
        self.open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def send_and_read_ack(self, frame: bytes, timeout_ms: int = 300) -> E4Ack | None:
        if self._device is None:
            raise RuntimeError("HID device is not open.")
        # Report ID 0 prefix required by hidapi on Windows for unnumbered reports.
        self._device.write(b"\x00" + frame)
        resp = bytes(self._device.read(REPORT_SIZE, timeout_ms=timeout_ms))
        return parse_e4_ack(resp)

    def read_keyboard_state(self) -> dict[str, int | bool | str | None]:
        """Query battery/mode via OP 11 (raw format follows docs/protocol.md)."""
        batt_ack = self.send_and_read_ack(build_ips_query(2))
        mode_ack = self.send_and_read_ack(build_ips_query(3))
        battery_pct: int | None = None
        charging: bool | None = None
        if batt_ack and batt_ack.status == 1:
            raw_batt = batt_ack.value
            battery_pct = min(100, raw_batt & 0x7F)
            charging = bool(raw_batt & 0x80)
        mode = decode_mode(mode_ack.value) if (mode_ack and mode_ack.status == 1) else None
        return {"battery_pct": battery_pct, "charging": charging, "mode": mode}
