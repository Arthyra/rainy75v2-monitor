"""Offline encoder for the proposed R75M telemetry extension.

No transport, device discovery, or HID writes live here. OP31 is an offline
candidate only; a real implementation must verify capability before sending.
"""
from __future__ import annotations

import binascii
import math
import re
import secrets
import struct
import time
from dataclasses import dataclass

from .protocol import MODE_NAMES, build_be1a
from .snapshot import SystemSnapshot

MAGIC = b"R75M"
VERSION = 1
BODY_SIZE = 56
CANDIDATE_OP = 31
SNAPSHOT_ID = 1
CAPABILITY_ID = 0
VALIDITY_MASK = (1 << 19) - 1
_MODE_CODES = {name: raw for raw, name in MODE_NAMES.items()}


def crc16_ccitt_false(data: bytes) -> int:
    """CRC-16/CCITT-FALSE: poly 0x1021, init 0xffff, no final XOR."""
    return binascii.crc_hqx(data, 0xFFFF)


def _number(value, scale: int, low: float, high: float) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        result = float(value)
    except (OverflowError, ValueError):
        return None
    if not math.isfinite(result) or not low <= result <= high:
        return None
    return round(result * scale)


def _unsigned(value: int, maximum: int, name: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f"{name} out of range")
    return value


def encode_telemetry(snapshot: SystemSnapshot, *, seq: int, session: int, sample_ms: int) -> bytes:
    """Encode exactly one proposed 56-byte telemetry body, little endian."""
    seq = _unsigned(seq, 0xFFFF, "seq")
    session = _unsigned(session, 0xFFFFFFFF, "session", minimum=1)
    sample_ms = _unsigned(sample_ms, 0xFFFFFFFF, "sample_ms")
    body = bytearray(BODY_SIZE)
    struct.pack_into("<4sBBHII", body, 0, MAGIC, VERSION, BODY_SIZE, seq, session, 0)
    valid = 0

    def put(bit: int, offset: int, fmt: str, value: int | None) -> None:
        nonlocal valid
        if value is not None:
            struct.pack_into("<" + fmt, body, offset, value)
            valid |= 1 << bit

    fields = (
        (0,16,"B",snapshot.cpu_pct,1,0,100),
        (1,18,"h",snapshot.cpu_temp_c,10,-30,150),
        (2,22,"H",snapshot.cpu_power_w,10,0,6553.5),
        (3,26,"H",snapshot.cpu_freq_mhz,1,0,65535),
        (4,17,"B",snapshot.gpu_pct,1,0,100),
        (5,20,"h",snapshot.gpu_temp_c,10,-30,150),
        (6,24,"H",snapshot.gpu_power_w,10,0,6553.5),
        (11,36,"I",snapshot.net_down_bps,1,0,0xFFFFFFFF),
        (12,40,"I",snapshot.net_up_bps,1,0,0xFFFFFFFF),
        (13,44,"B",snapshot.kb_battery_pct,1,0,100),
    )
    for bit, off, fmt, value, scale, low, high in fields:
        put(bit, off, fmt, _number(value, scale, low, high))
    for bit, off, used, total in (
        (7,28,snapshot.gpu_vram_used_gb,snapshot.gpu_vram_total_gb),
        (9,32,snapshot.ram_used_gb,snapshot.ram_total_gb),
    ):
        u, t = _number(used,100,0,655.35), _number(total,100,.01,655.35)
        if u is not None and t is not None and (u > t or used > total):
            u = t = None
        put(bit, off, "H", u)
        put(bit+1, off+2, "H", t)
    if isinstance(snapshot.kb_mode, str):
        put(14,45,"B",_MODE_CODES.get(snapshot.kb_mode))
    for bit, flag, value in ((15,0,snapshot.kb_charging),(16,1,snapshot.caps_lock),(17,2,snapshot.num_lock)):
        if type(value) is bool:
            valid |= 1 << bit
            if value:
                body[46] |= 1 << flag
    if isinstance(snapshot.timestamp, str):
        match = re.fullmatch(r"(\d{2}):(\d{2}):(\d{2})", snapshot.timestamp, flags=re.ASCII)
        if match:
            hours, minutes, seconds = map(int, match.groups())
            if hours < 24 and minutes < 60 and seconds < 60:
                body[47:50] = bytes((hours, minutes, seconds))
                valid |= 1 << 18
    struct.pack_into("<I", body, 12, valid)
    struct.pack_into("<I", body, 50, sample_ms)
    struct.pack_into("<H", body, 54, crc16_ccitt_false(body[:54]))
    return bytes(body)


def build_offline_capability_probe() -> bytes:
    """Synthetic candidate ID0 probe bytes; no ACK assumption or transport."""
    return build_be1a(CANDIDATE_OP, CAPABILITY_ID)


def build_offline_envelope(body: bytes) -> bytes:
    """Build candidate BE1A frame bytes for inspection/fixtures only."""
    if len(body) != BODY_SIZE or body[:6] != MAGIC + bytes((VERSION, BODY_SIZE)):
        raise ValueError("invalid telemetry header")
    if struct.unpack_from("<I", body, 12)[0] & ~VALIDITY_MASK:
        raise ValueError("invalid reserved validity bits")
    if crc16_ccitt_false(body[:54]) != struct.unpack_from("<H", body, 54)[0]:
        raise ValueError("invalid telemetry CRC")
    return build_be1a(CANDIDATE_OP, SNAPSHOT_ID, body)


@dataclass
class OfflineTelemetrySession:
    """Sequence state for offline frame generation; wraps without changing nonce."""
    session: int
    sequence: int = 0

    @classmethod
    def create(cls) -> OfflineTelemetrySession:
        return cls(secrets.randbelow(0xFFFFFFFF) + 1)

    def next_body(self, snapshot: SystemSnapshot, *, sample_ms: int | None = None) -> bytes:
        if sample_ms is None:
            sample_ms = (time.monotonic_ns() // 1_000_000) & 0xFFFFFFFF
        body = encode_telemetry(snapshot, seq=self.sequence, session=self.session, sample_ms=sample_ms)
        self.sequence = (self.sequence + 1) & 0xFFFF
        return body
