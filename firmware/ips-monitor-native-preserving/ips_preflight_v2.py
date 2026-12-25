"""Offline-only native-preserving V2 candidate validation. No hardware I/O.

Legacy 4D52 image explicitly excluded. Exact 4D53 model and official stock
hashes are requirements, not evidence of physical capacity or erase bounds.
"""
from hashlib import sha256
from pathlib import Path
import json

BASE=0x08004000
APP_BYTES=507904
STOCK_BYTES=502925
MODEL_BYTES=540672
CODE_BYTES=20388
BSS_BYTES=3080
STOCK_SHA="32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41"
MODEL_SHA="38288aeb3a02d3d3f6cbce7a37919b076472bbc4a88ba3f7d9d2281bc8dc55e7"
LEGACY_SHA="ec36c31f55892075c8ac483ddc5f674c6197ed2742d47a5632c12f7b21f38f45"
HOOKS=(0x0807CA16,0x0805B5B8,0x0807A73E,0x0807A760,0x0807A764,0x0805B282,0x0805C2BE)
CAPABILITY=0x4D53
class PreflightError(ValueError):pass
def require(ok,reason):
    if not ok:raise PreflightError(reason)
def digest(b):return sha256(b).hexdigest()
def audit_model(stock:bytes,model:bytes,results:dict):
    require(len(stock)==STOCK_BYTES and digest(stock)==STOCK_SHA,"exact stock 0.02 required")
    require(digest(model)!=LEGACY_SHA,"legacy 4D52 image excluded")
    require(len(model)==MODEL_BYTES and digest(model)==MODEL_SHA,"wrong native-preserving 4D53 model")
    allowed={a-BASE+i for a in HOOKS for i in range(4)}
    actual={i for i,(x,y) in enumerate(zip(stock,model[:STOCK_BYTES])) if x!=y}
    require(actual<=allowed,"unexpected modification in original application")
    require(all(any(a-BASE+i in actual for i in range(4)) for a in HOOKS),"missing hook replacement")
    require(model[STOCK_BYTES:APP_BYTES]==b"\xff"*(APP_BYTES-STOCK_BYTES),"Bank1 padding changed")
    require(model[APP_BYTES+CODE_BYTES:]==b"\xff"*(MODEL_BYTES-APP_BYTES-CODE_BYTES),"unexpected Bank2 tail")
    manifest=results.get("manifest",{})
    require((manifest.get("model_sha256"),manifest.get("text_bytes"),manifest.get("bss_bytes"))==(MODEL_SHA,CODE_BYTES,BSS_BYTES),"model/test manifest mismatch")
    require(results.get("stock_framebuffer_unchanged") is True and results.get("old_arm_full_equals_new_strip") is True,"missing native preservation test results")
    equal=results.get("actual_native_frames_equal",[])
    require({x.get("raw_mode") for x in equal if isinstance(x.get("raw_mode"),str)}=={"mode2-mood-"+str(i) for i in range(6)},"missing six original cloud state comparisons")
    require(results.get("native_modes_proven_physical") is False,"unexpected physical-proof claim")
    return {"model_sha256":MODEL_SHA,"capability":hex(CAPABILITY),"source_area_changed_bytes":len(actual),"hook_count":len(HOOKS),"six_cloud_states_equal":True,"native_preservation_model":True,"physical_device_accessed":False,"physical_flash_authorized":False}
def real_preflight(stock:bytes,model:bytes,results:dict):
    return {**audit_model(stock,model,results),"allowed":False,"reason":"actual detector capacity/family and independently reviewed effective erase bounds, target/recovery and separate operation approval not established; no live backend"}
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--stock",type=Path,required=True);p.add_argument("--model",type=Path,required=True);p.add_argument("--results",type=Path,default=Path(__file__).with_name("model-results.json"));a=p.parse_args()
    print(json.dumps(real_preflight(a.stock.read_bytes(),a.model.read_bytes(),json.loads(a.results.read_text(encoding="utf8"))),indent=2))
