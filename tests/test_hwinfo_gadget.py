import pytest

from rainy75v2_monitor.collectors import hwinfo_gadget as g
from rainy75v2_monitor.collectors import collector
from rainy75v2_monitor.snapshot import SystemSnapshot


def sample():
    return {
        "Sensor2": "CPU [#0]: Intel Core Ultra 9 285H: DTS",
        "Label2": "CPU Package", "Value2": "56 °C", "ValueRaw2": "56",
        "Sensor9": "CPU [#0]: Intel Core Ultra 9 285H: Enhanced",
        "Label9": "CPU Package Power", "Value9": "11,7 W", "ValueRaw9": "11,7",
        "Sensor12": "GPU [#0]: NVIDIA", "Label12": "CPU Package", "Value12": "999 °C", "ValueRaw12": "999",
    }


def test_resolves_sensor_group_label_and_unit():
    assert g.parse_cpu_metrics(sample()) == {"cpu_temp_c":56,"cpu_power_w":11.7}
    vals=sample()
    vals["Value9"]="11.7 V"
    assert g.parse_cpu_metrics(vals)=={"cpu_temp_c":56}


def test_does_not_mix_cpu_packages():
    vals=sample()
    vals["Sensor9"]="CPU [#1]: Intel Core Ultra: Enhanced"
    assert g.parse_cpu_metrics(vals)=={"cpu_temp_c":56}


def test_rejects_conflicting_duplicate():
    vals=sample()
    vals.update(Sensor3=vals["Sensor2"], Label3="CPU Package",Value3="80 °C",ValueRaw3="80")
    assert g.parse_cpu_metrics(vals)=={"cpu_power_w":11.7}


def test_process_and_timestamp_must_be_fresh(monkeypatch):
    monkeypatch.setattr(g,"_read_registry",lambda:(sample(),100))
    monkeypatch.setattr(g,"_publisher_start",lambda:10)
    assert g.read_hwinfo_cpu(now=105)=={"cpu_temp_c":56, "cpu_power_w":11.7}
    assert g.read_hwinfo_cpu(now=116) is None
    assert g.read_hwinfo_cpu(now=98) is None
    monkeypatch.setattr(g,"_publisher_start",lambda:115)
    assert g.read_hwinfo_cpu(now=120) is None
    monkeypatch.setattr(g,"_publisher_start",lambda:None)
    assert g.read_hwinfo_cpu(now=105) is None


def test_absent_values_imply_unknown(monkeypatch):
    monkeypatch.setattr(g,"_read_registry",lambda:None)
    assert g.read_hwinfo_cpu() is None


def test_collector_opt_in_preserves_lhm_fallback(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(collector,"fetch_lhm",lambda url:{"cpu_temp_c":50,"cpu_power_w":12})
    monkeypatch.setattr(collector,"read_hwinfo_snapshot",lambda:({"cpu_temp_c":55},None))
    monkeypatch.setattr(collector,"_get_psutil",lambda:SimpleNamespace(read=lambda **kw:{"cpu_pct":10}))
    monkeypatch.setattr(collector,"read_lock_keys",lambda:dict(caps_lock=False,num_lock=False,scroll_lock=False))
    s=collector.collect_snapshot(hwinfo_gadget=True,enable_nvidia=False)
    assert s.cpu_temp_c==55 and s.cpu_power_w==12 and s.source=="hwinfo-gadget+lhm+psutil"
    s=collector.collect_snapshot(hwinfo_gadget=False,enable_nvidia=False)
    assert s.cpu_temp_c==50 and s.cpu_power_w==12 and s.source=="lhm+psutil"

def test_gpu_and_cpu_extra_metrics_names_units():
    vals=sample()
    def add(i,sensor,label,value,raw):
        vals[f"Sensor{i}"]=sensor
        vals[f"Label{i}"]=label
        vals[f"Value{i}"]=value
        vals[f"ValueRaw{i}"]=raw
    cpu="CPU [#0]: Intel: Enhanced"
    gpu="GPU [#2]: NVIDIA GeForce RTX 5060 Laptop"
    add(20,cpu,"Total CPU Usage","18.2 %","18.2")
    add(21,cpu,"Average Effective Clock","727.5 MHz","727.5")
    add(22,cpu,"Total CPU Utility","79 %","79")
    add(23,gpu,"GPU Power","12.290 W","12.290")
    add(24,gpu,"GPU Core Load","0.0 %","0.0")
    add(25,gpu,"GPU Temperature","43.5 °C","43.5")
    add(26,gpu,"Dedicated GPU Memory Usage","512 MB","512")
    add(27,"GPU [#0]: Intel Graphics","GPU Temperature","90 °C","90")
    add(28,"GPU [#0]: Intel Graphics","GPU Power","22 W","22")
    assert g.parse_cpu_metrics(vals)==dict(cpu_temp_c=56,cpu_power_w=11.7,cpu_pct=18.2,cpu_freq_mhz=727.5)
    assert g.parse_gpu_metrics(vals)==(dict(gpu_power_w=12.29,gpu_pct=0,gpu_temp_c=43.5,gpu_vram_used_gb=.5),"NVIDIA GeForce RTX 5060 Laptop")


def test_gpu_not_merged_across_adapters():
    vals={
        "Sensor0":"GPU [#2]: NVIDIA RTX A","Label0":"GPU Power","Value0":"10 W",
        "Sensor1":"GPU [#3]: NVIDIA RTX B","Label1":"GPU Temperature","Value1":"44 °C",
    }
    assert g.parse_gpu_metrics(vals)==({"gpu_power_w":10},"NVIDIA RTX A")


def test_nvidia_unique_model_matching_and_total_cache(monkeypatch):
    import subprocess
    from rainy75v2_monitor.collectors import nvidia as n
    n._vram_totals.clear()
    monkeypatch.setattr(n.shutil,"which",lambda _:True)
    calls=[]
    def run(command,**kw):
        calls.append(command)
        return subprocess.CompletedProcess(command,0,"NVIDIA RTX A GPU, 8192\nNVIDIA RTX B GPU, 4096","")
    monkeypatch.setattr(n.subprocess,"run",run)
    assert n.fetch_matching_nvidia_gpu("NVIDIA RTX A",total_only=True)=={"gpu_vram_total_gb":8}
    assert n.fetch_matching_nvidia_gpu("NVIDIA RTX A",total_only=True)=={"gpu_vram_total_gb":8}
    assert len(calls)==1
    monkeypatch.setattr(n.subprocess,"run",lambda c,**kw:subprocess.CompletedProcess(c,0,"NVIDIA RTX C GPU, 8192\nNVIDIA RTX C GPU, 4096",""))
    assert n.fetch_matching_nvidia_gpu("NVIDIA RTX C",total_only=True) is None
    n._vram_totals.clear()


def test_collector_no_cross_gpu_lhm_merge(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(collector,"read_hwinfo_snapshot",lambda:({"gpu_power_w":12},"NVIDIA RTX A"))
    monkeypatch.setattr(collector,"fetch_lhm",lambda _:{"gpu_temp_c":99,"cpu_temp_c":45,"cpu_power_w":15})
    monkeypatch.setattr(collector,"_get_psutil",lambda:SimpleNamespace(read=lambda **kw:{"cpu_pct":5}))
    monkeypatch.setattr(collector,"read_lock_keys",lambda:dict(caps_lock=False,num_lock=False,scroll_lock=False))
    monkeypatch.setattr(collector,"fetch_matching_nvidia_gpu",lambda name,**kw:{"gpu_temp_c":42,"gpu_power_w":90})
    result=collector.collect_snapshot(hwinfo_gadget=True)
    assert result.gpu_temp_c==42 and result.gpu_power_w==12


def test_collector_avoid_nvidia_if_complete_gadget(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(collector,"read_hwinfo_snapshot",lambda:({"cpu_temp_c":50,"cpu_power_w":20,"gpu_pct":0,"gpu_temp_c":42,"gpu_power_w":8,"gpu_vram_used_gb":1,"gpu_vram_total_gb":8},"NVIDIA RTX A"))
    monkeypatch.setattr(collector,"_get_psutil",lambda:SimpleNamespace(read=lambda **kw:{"cpu_pct":5}))
    monkeypatch.setattr(collector,"read_lock_keys",lambda:dict(caps_lock=False,num_lock=False,scroll_lock=False))
    monkeypatch.setattr(collector,"fetch_matching_nvidia_gpu",lambda *a,**kw:pytest.fail("must not start nvidia-smi"))
    result=collector.collect_snapshot(hwinfo_gadget=True,lhm_url=None)
    assert result.source=="hwinfo-gadget+psutil"
