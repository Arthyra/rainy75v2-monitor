import json
import math
import struct
from pathlib import Path

import pytest

from rainy75v2_monitor import cli
from rainy75v2_monitor.protocol import sum16
from rainy75v2_monitor.snapshot import SystemSnapshot
from rainy75v2_monitor.telemetry import (
    BODY_SIZE, VALIDITY_MASK, OfflineTelemetrySession, build_offline_envelope,
    crc16_ccitt_false, encode_telemetry, build_offline_capability_probe,
)


def full_snapshot():
    return SystemSnapshot(timestamp="23:59:58", cpu_pct=74, gpu_pct=96,
        cpu_temp_c=67, gpu_temp_c=87, cpu_power_w=42, gpu_power_w=105,
        cpu_freq_mhz=3800, gpu_vram_used_gb=6.4, gpu_vram_total_gb=8,
        ram_used_gb=24, ram_total_gb=32, net_down_bps=1234567, net_up_bps=380*1024,
        kb_battery_pct=62, kb_mode="2.4G", kb_charging=False,
        caps_lock=True, num_lock=True, source="demo")


def body(snapshot):
    return encode_telemetry(snapshot, seq=0x1234, session=0x89ABCDEF, sample_ms=0xFEDCBA98)


def test_crc_check_and_exact_offsets():
    assert crc16_ccitt_false(b"123456789") == 0x29B1
    b = body(full_snapshot())
    assert len(b) == BODY_SIZE
    assert struct.unpack_from("<4sBBHII", b) == (b"R75M",1,56,0x1234,0x89ABCDEF,VALIDITY_MASK)
    assert b[16:18] == bytes([74,96])
    assert struct.unpack_from("<hhHHHHHHHII",b,18) == (670,870,420,1050,3800,640,800,2400,3200,1234567,389120)
    assert b[44:50] == bytes([62,0,6,23,59,58])
    assert struct.unpack_from("<IH",b,50) == (0xFEDCBA98, crc16_ccitt_false(b[:54]))
    f=build_offline_envelope(b)
    assert len(f)==256 and f[:8]==bytes([0xBE,0x1A,67,13,31,1,0,0])
    assert f[8:64]==b and f[66]==0xED and f[67:]==bytes(189)
    assert struct.unpack_from("<H",f,64)[0]==sum16(f[3:64])


def test_unknown_zero_bytes_and_real_zero_distinction():
    unknown=body(SystemSnapshot(timestamp="",source="none"))
    assert struct.unpack_from("<I",unknown,12)[0]==0 and unknown[16:50]==bytes(34)
    known=body(SystemSnapshot(timestamp="00:00:00",cpu_pct=0,gpu_pct=0,kb_battery_pct=0,
        kb_mode="2.4G",kb_charging=False,caps_lock=False,num_lock=False))
    assert known[16:50]==bytes(34)
    assert struct.unpack_from("<I",known,12)[0] == sum(1<<bit for bit in (0,4,13,14,15,16,17,18))


def test_invalid_fields_no_fabrication():
    s=SystemSnapshot(timestamp="24:00:00",cpu_pct=math.nan,gpu_pct=101,
        cpu_temp_c=-31,gpu_temp_c=151,cpu_power_w=-1,gpu_power_w=6553.6,
        cpu_freq_mhz=math.inf, gpu_vram_used_gb=9,gpu_vram_total_gb=8,
        ram_used_gb=4,ram_total_gb=0,net_down_bps=-1,net_up_bps=0x100000000,
        kb_battery_pct=101,kb_mode="M9",kb_charging=1,caps_lock="yes",num_lock=None)
    b=body(s)
    assert struct.unpack_from("<I",b,12)[0]==1<<9
    assert struct.unpack_from("<H",b,32)[0]==400
    assert b[16:32]==bytes(16) and b[34:50]==bytes(16)


def test_wrap_session_and_crc_rejection():
    session=OfflineTelemetrySession(123,65535)
    a=session.next_body(full_snapshot(),sample_ms=0xFFFFFFFF)
    b=session.next_body(full_snapshot(),sample_ms=0)
    assert struct.unpack_from("<HI",a,6)==(65535,123)
    assert struct.unpack_from("<HI",b,6)==(0,123)
    assert session.sequence==1
    with pytest.raises(ValueError):
        encode_telemetry(full_snapshot(),seq=65536,session=123,sample_ms=0)
    with pytest.raises(ValueError):
        encode_telemetry(full_snapshot(),seq=0,session=0,sample_ms=0)
    bad=bytearray(b);bad[19]^=1
    with pytest.raises(ValueError):
        build_offline_envelope(bytes(bad))


def test_cli_real_read_only_default_5s_and_demo(monkeypatch,capsys):
    observed=[]
    def collect(**kwargs):
        assert kwargs["read_keyboard"] is False
        observed.append(kwargs)
        return full_snapshot()
    def refuse(*a,**k):
        pytest.fail("no passive/active HID calls permitted")
    monkeypatch.setattr(cli,"collect_snapshot",collect)
    monkeypatch.setattr(cli,"read_keyboard_battery",refuse)
    times=iter((0,0.125,5.0))
    monkeypatch.setattr(cli.time,"monotonic",lambda:next(times))
    sleeps=[]
    monkeypatch.setattr(cli.time,"sleep",sleeps.append)
    assert cli.main(["telemetry","--samples","2","--dry-run"])==0
    rows=[json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert len(rows)==2 and all(r["offline"] and not r["device_output"] and not r["demo"] for r in rows)
    assert sleeps==[4.875] and len(observed)==2
    packets=[bytes.fromhex(r["body_hex"]) for r in rows]
    assert [struct.unpack_from("<H",b,6)[0] for b in packets]==[0,1]
    monkeypatch.setattr(cli,"collect_snapshot",refuse)
    monkeypatch.setattr(cli.time,"monotonic",lambda:0)
    assert cli.main(["telemetry","--demo-mood","busy"])==0
    assert json.loads(capsys.readouterr().out)["demo"] is True


def test_cross_language_known_fixture_and_synthetic_capability():
    fixture=json.loads((Path(__file__).parent/"fixtures/r75m-v1-known.json").read_text())
    result=encode_telemetry(SystemSnapshot(**fixture["snapshot"]), seq=fixture["sequence"],
        session=fixture["session"],sample_ms=fixture["sample_ms"])
    assert result.hex()==fixture["body_hex"]
    probe=build_offline_capability_probe()
    assert probe[:11].hex()==fixture["candidate_capability_frame_prefix_hex"]
    assert len(probe)==256 and probe[11:]==bytes(245)


def test_modeled_stock089_ack_parse():
    from rainy75v2_monitor.protocol import parse_e4_ack
    for frame, status, value in [
        ("bee40e840400000da7524d5703ed", 0xA7, 0x4D52),
        ("bee40e840400000d0034125703ed", 0x00, 0x1234),
        ("bee40e840400000dd034125703ed", 0xD0, 0x1234),
    ]:
        ack = parse_e4_ack(bytes.fromhex(frame))
        assert ack is not None
        assert (ack.sub, ack.status, ack.value) == (13, status, value)
        assert ack.legacy_fixed_checksum and not ack.checksum_valid
