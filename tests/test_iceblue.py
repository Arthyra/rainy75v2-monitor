from importlib.resources import files
from pathlib import Path

from PIL import Image, ImageChops
import pytest

from rainy75v2_monitor import cli
from rainy75v2_monitor.collectors import collector, nvidia
from rainy75v2_monitor.collectors.lhm import parse_lhm_tree
from rainy75v2_monitor.history import UsageHistory
from rainy75v2_monitor.iceblue import _font, _pair
from rainy75v2_monitor.pet_state import evaluate_pet_mood
from rainy75v2_monitor.renderer import ALL_THEMES, render_frame
from rainy75v2_monitor.snapshot import SystemSnapshot


def render(s):
    return render_frame(s, evaluate_pet_mood(s))


def test_default_theme_and_bundled_font():
    s = cli._demo_snapshot("busy")
    assert ALL_THEMES[0] == "iceblue" and len(ALL_THEMES) == 5
    assert render(s).tobytes() == render_frame(s, evaluate_pet_mood(s), theme="iceblue").tobytes()
    assert _font(26, 700).getname()[0] == "Quicksand"
    assert files("rainy75v2_monitor").joinpath("fonts/Quicksand-OFL.txt").is_file()


def test_empty_zero_and_full_are_different_states():
    s = SystemSnapshot(timestamp="09:58", cpu_pct=None)
    unknown = render(s)
    s.cpu_pct = 0
    zero = render(s)
    s.cpu_pct = 100
    full = render(s)
    # Center top of ring track; neither zero nor missing lights the track.
    assert unknown.getpixel((43,36)) == zero.getpixel((43,36)) != full.getpixel((43,36))
    assert ImageChops.difference(unknown, zero).crop((20,55,66,82)).getbbox()
    assert not ImageChops.difference(zero, full).crop((200,33,238,97)).getbbox()


def test_temperature_only_changes_its_local_digits():
    s = cli._demo_snapshot("busy")
    s.gpu_temp_c = 83
    cool = render(s)
    s.gpu_temp_c = 87
    hot = render(s)
    x0,y0,x1,y1 = ImageChops.difference(cool, hot).getbbox()
    assert 236 <= x0 < x1 <= 310 and 34 <= y0 < y1 <= 53


def test_history_real_times_bounds_unknown_and_pause():
    h = UsageHistory()
    for at, val in ((0,15),(2,20),(3,None),(5,0),(15,88),(62,32)):
        h.add(SystemSnapshot(cpu_pct=val), at=at)
    seg = h.segments("cpu")
    assert [len(s) for s in seg] == [1,1,1,1]
    assert seg[0][0][0] == 0 and seg[-1] == [(1.,32)]
    assert h.segments("gpu") == []
    h.add(SystemSnapshot(cpu_pct=55),at=62)
    assert h.segments("cpu")[-1] == [(1.,55)]
    with pytest.raises(ValueError):
        h.add(SystemSnapshot(),at=40)


def test_history_hard_cap_and_invalid_data():
    h = UsageHistory()
    for i in range(1300):
        h.add(SystemSnapshot(cpu_pct=10, gpu_pct=float("nan")), at=i/1000)
    assert sum(map(len,h.segments("cpu"))) == 512
    assert h.segments("gpu") == []


def test_only_same_lhm_gpu_data():
    def sensor(name,value):
        return {"Text":name, "Value":value}
    def gpu(name,nodes):
        return {"Text":name,"ImageURL":"images_icon/gpu.png","Children":nodes}
    data = {"Children":[
        gpu("Intel Graphics",[{"Text":"Load","Children":[sensor("GPU Core","21 %")]}]),
        gpu("GeForce RTX",[{"Text":"Small Data","Children":[sensor("GPU Memory Used","512 MB"),sensor("GPU Memory Total","8192 MB")]},
            {"Text":"Temperatures","Children":[sensor("GPU Core","67 °C")]}])
    ]}
    assert parse_lhm_tree(data) == {"gpu_pct":21}
    data["Children"].reverse()
    assert parse_lhm_tree(data) == {"gpu_vram_used_gb":.5,"gpu_vram_total_gb":8,"gpu_temp_c":67}


def test_nvidia_vram_from_same_row_and_na(monkeypatch):
    import subprocess
    monkeypatch.setattr(nvidia.shutil,"which", lambda name:"nvidia-smi")
    monkeypatch.setattr(nvidia.subprocess,"run", lambda *a, **kw: subprocess.CompletedProcess([],0,"11, N/A, 48, 256, 8192\n55, 35, 80, 300, 4000",""))
    assert nvidia.fetch_nvidia_gpu() == {"gpu_pct":11,"gpu_temp_c":48,"gpu_vram_used_gb":.25,"gpu_vram_total_gb":8}


def test_no_cross_adapter_nvidia_fill(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(collector, "fetch_lhm", lambda u:{"gpu_pct":15})
    monkeypatch.setattr(collector, "fetch_nvidia_gpu",lambda:pytest.fail("mixed or unnecessarily polled GPU"))
    monkeypatch.setattr(collector, "_get_psutil",lambda:SimpleNamespace(read=lambda **kw:{"cpu_pct":20}))
    monkeypatch.setattr(collector,"read_lock_keys",lambda:dict(caps_lock=False,num_lock=False,scroll_lock=False))
    s = collector.collect_snapshot()
    assert s.gpu_pct == 15 and s.gpu_vram_used_gb is None


def test_cli_only_records_actual_samples(monkeypatch, tmp_path):
    data = iter([32,55,88])
    monkeypatch.setattr(cli, "collect_snapshot",lambda **kwargs:SystemSnapshot(cpu_pct=next(data)))
    # A no-op sleep can yield identical monotonic timestamps on Windows.
    # Simulate the actual requested cadence without depending on clock resolution.
    from types import SimpleNamespace
    import rainy75v2_monitor.history as history_module
    clock = [0.0]
    def sleep(seconds):
        clock[0] += seconds
    fake_time = SimpleNamespace(monotonic=lambda:clock[0],sleep=sleep)
    monkeypatch.setattr(cli,"time",fake_time)
    monkeypatch.setattr(history_module,"time",fake_time)
    original = cli.render_frame
    observed = []
    def capture(*args, history, **kwargs):
        observed.append([v for s in history.segments("cpu") for _,v in s])
        return original(*args,history=history,**kwargs)
    monkeypatch.setattr(cli,"render_frame",capture)
    cli.main(["preview","--out",str(tmp_path/"first.png")])
    cli.main(["preview","--samples","2","--interval","0.2","--out",str(tmp_path/"next.png")])
    assert observed == [[32],[55,88]]
    for p in tmp_path.iterdir():
        with Image.open(p) as im:
            assert im.size == (320,172) and im.mode == "RGB"


def test_percent_text_and_vram_stay_within_native_columns(monkeypatch):
    from PIL import ImageDraw
    s = SystemSnapshot(cpu_pct=100,gpu_pct=100,cpu_temp_c=105,cpu_power_w=9999,
        gpu_temp_c=120,gpu_power_w=1500,gpu_vram_used_gb=127.4,gpu_vram_total_gb=128,
        ram_used_gb=1023,ram_total_gb=1024,net_up_bps=1e13,net_down_bps=1e14)
    drawn=[]
    original=ImageDraw.ImageDraw.text
    def recording(draw,xy,string,*args,**kwargs):
        box=draw.textbbox(xy,string,font=kwargs["font"],anchor=kwargs.get("anchor"))
        drawn.append((string,box))
        return original(draw,xy,string,*args,**kwargs)
    monkeypatch.setattr(ImageDraw.ImageDraw,"text",recording)
    render(s)
    assert all(0<=l<=r<=320 and 0<=t<=b<=172 for _,(l,t,r,b) in drawn)
    values=[b for v,b in drawn if v=="100"]
    assert len(values)==2 and all(left>=center-26 and right<=center+26 for (left,_,right,_),center in zip(values,(43,199)))
    percent_units = [b for val, b in drawn if val == "%"]
    assert all(b[2] <= cx+23 for b, cx in zip(percent_units,(43,199)))
    vram_label = next(b for v,b in drawn if v=="VRAM")
    vram_value = next(b for v,b in drawn if v=="127.4/128G")
    assert vram_value[0] > vram_label[2]
    assert _pair(.02,7.95996,"G",1) == "<0.1/8G"


def test_default_five_second_sampling_retains_one_minute(monkeypatch, tmp_path):
    clock=[10.]
    starts=[]
    observed=[]
    monkeypatch.setattr(cli.time,"monotonic",lambda:clock[0])
    monkeypatch.setattr(cli.time,"sleep",lambda seconds:clock.__setitem__(0,clock[0]+seconds))
    def capture(**kwargs):
        starts.append(clock[0])
        clock[0]+=0.25
        return SystemSnapshot(cpu_pct=25,gpu_pct=0)
    monkeypatch.setattr(cli,"collect_snapshot",capture)
    original=cli.render_frame
    def inspect(*args,history,**kwargs):
        observed.append(history.segments("cpu"))
        return original(*args,history=history,**kwargs)
    monkeypatch.setattr(cli,"render_frame",inspect)
    cli.main(["preview","--samples","13","--out",str(tmp_path/"minute.png")])
    assert starts==[10.+5*i for i in range(13)]
    assert len(observed[0])==1
    xvals=[x for x,_ in observed[0][0]]
    assert xvals==pytest.approx([i/12 for i in range(13)])
    starts.clear()
    cli.main(["preview","--samples","3","--interval","2","--out",str(tmp_path/"override.png")])
    assert [b-a for a,b in zip(starts,starts[1:])]==[2,2]
