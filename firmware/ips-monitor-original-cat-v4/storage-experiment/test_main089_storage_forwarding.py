"""Offline actual stock 0.89 UART forwarding, synthetic payloads only.
No device, no installer, no output firmware. Uses pinned repository model.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path


def main(path):
    tool=Path(__file__).resolve().parents[3]/"tools/verify_stock_forwarding.py"
    spec=importlib.util.spec_from_file_location("stock_forwarding",tool)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    blob=path.read_bytes();p=m.PROFILES["089"]
    assert hashlib.sha256(blob).hexdigest()==p["sha"],"Exact original 0.89 input required"
    cases=[("legacy full data sequence 239",2,239,232,1),("legacy full data high sequence",2,2450,232,1),
           ("legacy final tail high sequence",2,2701,168,1),("legacy begin synthetic",1,0,17,1),
           ("legacy end synthetic",3,0,2,1),("legacy abort synthetic",4,0,0,1),
           ("legacy listing one",10,0,0,1),("legacy listing two",11,0,0,1),
           ("legacy full data panel absent",2,2450,232,0)]
    out=[]
    for label,sub,seq,n,present in cases:
        payload=bytes(i&255 for i in range(n))
        out.append(dict(case=label,group=sub,sequence=seq,**m.run(blob,p,0,payload,screen=present,legacy_sub=sub,legacy_sequence=seq)))
    return dict(stock_sha256=p["sha"],hardware_accessed=False,frame_output_to_device=False,
                synthetic_payloads=True,scope="Actual main reset/dispatch/queue/worker, modeled WCH instructions/clock and UART write; no IPS FAT target, no actual HID, no real timing or ACK testing",cases=out)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--stock-main",type=Path,required=True);a=p.parse_args()
    print(json.dumps(main(a.stock_main),indent=2))
