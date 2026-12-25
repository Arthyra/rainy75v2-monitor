import json
import time
from pathlib import Path
import pytest

from rainy75v2_monitor.collectors.rainy_battery import CABLE, RECEIVER, parse_battery
from rainy75v2_monitor.collectors.lhm_local import read_local_cpu
from rainy75v2_monitor.collectors import collector
from rainy75v2_monitor import cli


@pytest.mark.parametrize("length", [6,10,14])
def test_passive_battery_lengths(length):
    data=bytearray(257)
    data[1:6]=bytes([0xBE,0xBB,length,78,2])
    data[length]=0xED
    assert parse_battery(bytes(data),CABLE)==dict(battery_pct=78,charging=True,mode="USB")
    assert parse_battery(bytes(data[1:]),RECEIVER)==dict(battery_pct=78,charging=True,mode="2.4G")


@pytest.mark.parametrize("b",[b"", b"\xbe\xbb\x04\xed",b"\xbe\xbb\x06\x65\x00\xed",
                             b"\xbe\xbb\x06\x23\x03\xed", b"\xbe\xbb\x06\x23\x00\x00"])
def test_invalid_battery_ignored(b):
    assert parse_battery(b,CABLE) is None


def test_storage_demultiplexes_passive_battery_only():
    from rainy75v2_monitor.collectors.rainy_battery import is_padded_wired_battery_notification as notification
    raw=bytes.fromhex("be bb 06 64 02 ed").ljust(256,b"\0")
    assert notification(raw) and notification(b"\0"+raw)
    assert not notification(bytes.fromhex("be e4 0e 84 04 00 00 02 00 04 00 57 03 ed").ljust(256,b"\0"))
    assert not notification(raw[:6]+b"\x01"+raw[7:])
    assert not notification(raw[:5]+b"\x00"+raw[6:])

def test_battery_full_not_charging_and_unrecognized_device():
    packet=b"\xbe\xbb\x06\x64\x01\xed"
    assert parse_battery(packet,CABLE)==dict(battery_pct=100,charging=False,mode="USB")
    assert parse_battery(packet,0x9999) is None


def test_fresh_local_sensor_file(tmp_path):
    p=tmp_path/"cpu.json"
    def write(payload):
        p.write_text(json.dumps(payload),encoding="utf-8")
    assert read_local_cpu(p) is None
    obj=dict(provider="LibreHardwareMonitor",unix_time=123.45,cpu_temp_c=51.5,cpu_power_w=12.25)
    write(obj)
    assert read_local_cpu(p,now=124)=={"cpu_temp_c":51.5,"cpu_power_w":12.25}
    assert read_local_cpu(p,now=150) is None
    assert read_local_cpu(p,now=100) is None
    obj["cpu_temp_c"]=True
    obj["cpu_power_w"]=None
    write(obj)
    assert read_local_cpu(p,now=124) is None
    p.write_text("{broken")
    assert read_local_cpu(p) is None


def test_keyboard_cli_opt_in(monkeypatch,capsys):
    from rainy75v2_monitor.snapshot import SystemSnapshot
    monkeypatch.setattr(cli,"collect_snapshot",lambda **kw:SystemSnapshot())
    monkeypatch.setattr(cli,"read_keyboard_battery",lambda:dict(battery_pct=80,charging=True,mode="USB"))
    cli.main(["once"])
    assert json.loads(capsys.readouterr().out)["kb_battery_pct"] is None
    cli.main(["once","--keyboard"])
    assert json.loads(capsys.readouterr().out)["kb_battery_pct"]==80
