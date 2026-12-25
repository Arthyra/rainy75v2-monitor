"""Run portable firmware-side IAP adapter tests; fake transport only."""
from pathlib import Path
import subprocess
import sys

def test_ips_update_adapter_mock():
    root=Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable,str(root/"firmware/ips-monitor/test_ips_update_adapter.py")],check=True,cwd=root)
