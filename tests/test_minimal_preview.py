"""Exact synthetic ARM/native C fixtures. No physical device or monitor session."""
import hashlib
import pytest
from rainy75v2_monitor.minimal_preview import render_minimal,render_rgb565
from rainy75v2_monitor.snapshot import SystemSnapshot

SAMPLES={
    "idle":(5,0,43,39),
    "busy":(50,100,81,77),
    "hot":(100,50,91,77),
    "unknown":(None,None,None,None),
}
HASHES={
    ("C","idle"):"cfbae07315f62ae86d6ba0560dc933fb2f6f4b5ec4760b4db7fa22952bd03e02",
    ("C","busy"):"4daec4d5b52d8793aabbf5847c0e900d8dbbbffd41e31381b481608452201563",
    ("C","hot"):"6756f16bb9093be389ebcca5a6d177f27414fa9e121d7e1e460ffa9ef3cf071f",
    ("C","unknown"):"2f62812fedc874a371fdbd7808f021520e86c19cae06c433ecb51484b49434bf",
    ("D","idle"):"933c9fdfcbe0bf6dcd6bc5343df9267d7eaab6462a9c7c9422a72b9043ef93cb",
    ("D","busy"):"a3c60733d9c5c9f14e7987608c82503aded5811376db6cacdb02fe179d7328e6",
    ("D","hot"):"2ad23108abbcea164f549c7ec83161cefe070f59811cb8e8c11d4336f62f02e8",
    ("D","unknown"):"4cd695f63b15b096f2a27794f9de852f6617261bedac174ab2733bb9271f56ae",
}
@pytest.mark.parametrize("layout,sample",HASHES)
def test_exact_arm_preview(layout,sample):
    cpu,gpu,ct,gt=SAMPLES[sample]
    snap=SystemSnapshot(cpu_pct=cpu,gpu_pct=gpu,cpu_temp_c=ct,gpu_temp_c=gt,timestamp="")
    raw=render_rgb565(snap,layout=layout)
    assert len(raw)==320*172*2
    assert hashlib.sha256(raw).hexdigest()==HASHES[(layout,sample)]
    assert render_minimal(snap,layout=layout).size==(320,172)

@pytest.mark.parametrize("layout",("C","D"))
def test_unknown_and_zero_and_invalid(layout):
    missing=SystemSnapshot(timestamp="")
    bad=SystemSnapshot(timestamp="",cpu_pct=-1,gpu_pct=float("nan"),cpu_temp_c=999,kb_battery_pct=-1)
    valid_zero=SystemSnapshot(timestamp="",cpu_pct=0,gpu_pct=0,cpu_temp_c=0)
    assert render_rgb565(bad,layout=layout)==render_rgb565(missing,layout=layout)
    assert render_rgb565(valid_zero,layout=layout)!=render_rgb565(missing,layout=layout)
@pytest.mark.parametrize("layout",("C","D"))
def test_graphic_temperature_qualitative_only(layout):
    base=SystemSnapshot(cpu_pct=50,gpu_pct=50,cpu_temp_c=30,gpu_temp_c=40)
    normal=SystemSnapshot(cpu_pct=50,gpu_pct=50,cpu_temp_c=84.9,gpu_temp_c=50)
    hot=SystemSnapshot(cpu_pct=50,gpu_pct=50,cpu_temp_c=85,gpu_temp_c=50)
    assert render_rgb565(base,layout=layout)==render_rgb565(normal,layout=layout)
    assert render_rgb565(hot,layout=layout)!=render_rgb565(normal,layout=layout)
def test_provisional_default_D_and_reject_superseded_numeric_layout():
    snap=SystemSnapshot()
    assert render_rgb565(snap)==render_rgb565(snap,layout="D")
    with pytest.raises(ValueError):render_rgb565(snap,layout="A")
