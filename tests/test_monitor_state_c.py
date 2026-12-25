"""Build and execute the freestanding C parser with the Python encoder fixture."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest


def test_portable_monitor_state(tmp_path):
    gcc = shutil.which("gcc")
    if not gcc:
        pytest.skip("host gcc required for standalone IPS parser conformance test")
    root = Path(__file__).resolve().parents[1]
    firmware = root / "firmware" / "ips-monitor"
    fixture = json.loads((root/"tests"/"fixtures"/"r75m-v1-known.json").read_text())
    raw = bytes.fromhex(fixture["body_hex"])
    (tmp_path/"monitor_fixture.h").write_text(
        "static const uint8_t monitor_fixture[] = {"
        + ",".join(hex(x) for x in raw) + "};\n", encoding="utf-8"
    )
    exe = tmp_path / "monitor_state_host.exe"
    cmd = [gcc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic",
           "-ffreestanding", "-fno-builtin", "-O2",
           "-I", str(firmware), "-I", str(tmp_path),
           str(firmware/"monitor_state.c"),
           str(root/"tests"/"monitor_state_host.c"), "-o", str(exe)]
    subprocess.run(cmd,check=True,capture_output=True,text=True,timeout=30)
    result = subprocess.run([str(exe)],check=True,capture_output=True,text=True,timeout=10)
    assert "assertions passed" in result.stdout
