"""Exact f085228 D offline preflight. No USB, updater, IAP, or image output.
All inputs are operator-supplied paths. Results are never physical proof.
"""
import argparse,hashlib,importlib.util,json,sys,zlib
from pathlib import Path
SOURCE_COMMIT="f085228229f371118093823f404bbb22b4e1ce60"
BLOBS={
"monitor_ips.c":"59d2f93e84992d5fd3c4e838d4189c96344ea81d",
"monitor_state.c":"5207b5863f6b7631d70a998f3e2d8fe0c1f3027d",
"monitor_state.h":"e011e4b93eca7534cb74f924eeeca5e27a3d4529",
"monitor_render.c":"42b881e887d29535b7aad47a87e6c0357604bf86",
"monitor_render.h":"da9ea2fce52721366bf72730a17ff50782d7d4ae",
"monitor_assets.h":"6c40dea1ee4a0900b565bc2d2e8343b5470e51df",
"cat_owner.c":"7ccbe94a4bed7879ca3ce5c72c9890f8a67988d8",
"cat_game.c":"4998f2e13b10e6fe895e6e52615dab0cb428cabe",
"cat_game.h":"81d0601bafc592853367c64170a5f624035bea99",
"cat_owner.h":"6636a8fd882f9de3c5a5ad32a625bb728a4235c7",
"native_ui.h":"2f40c49cd588ae010ad6285539f03b3e3dccfb55",
"shared_draw_buffer.h":"b41753556478b5fe084e275cb2647fcf948ecc76",
"monitor.ld":"54c06c53e459d29ce0096f91e84ab3f590fcd499",
"cat_owner_stub.c":"bcb802bba06a1fb2374403c121aa1359fbf56f70",
"test_v4_full_model.py":"ac5a8ae2823e1011c0f0951ad77e6502004c6e9a",
}
STOCK=(502925,"32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41")
V3=(540672,"b28ad79531d923fd061be4c126be69ba73e9f16483d6d008711436da93476094")
D_SHA="8248d82960a33d3c790a2b308e54a91ace5cd7445a794603ef60a9efcd3af919"
D_ELF="45de6819549b7bc5d36045d72333a1d46b3befe1c3c3d8f13e25f7961cfae84a"
ORIG_CAT=(611216,"e3572da9cda3ca3856b7e96cfd2f23d57cee1ff1e0d9c274fb83e4a60b0ac1f4")
ORIG_HEADER=(51792,"6c04d86fa7c0c54012bff73a48267af4c4b5e41b62de2a7c0fb81b3b912da41a")
MARKER=(12164,"76c7fb67f6af1c5c775d5eca1a5977e24c72fce99a13f4c97a813d172c6b6f95")
CAT=(626800,"4bc0bd4e6cb2fbecc1a9d79045584a478fc37d0c7caddfc9bbb0bce63f403831")
HEADER=(6793,"2a3f2a453e0dd642f7c52309ee64cb6e1654f3f994057d44d4630b75abf2617e")
def need(condition,message):
 if not condition:raise ValueError(message)
def sha(data):return hashlib.sha256(data).hexdigest()
def read_exact(path,pin):
 data=path.read_bytes();need((len(data),sha(data))==pin,f"Input length/hash mismatch: {path.name}")
 return data
def gitblob(data):return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def check(a):
 need(__debug__,"Do not run with -O; underlying stock audit uses assertions")
 source=a.source.resolve()
 for name,pin in BLOBS.items():need(gitblob((source/name).read_bytes())==pin,f"Exact source blob mismatch: {name}")
 stock=read_exact(a.stock,STOCK);elf=a.elf.read_bytes();need(sha(elf)==D_ELF,"Exact D ELF mismatch")
 original_cat=read_exact(a.original_pack/'CAT.BIN',ORIG_CAT)
 read_exact(a.original_pack/'cat_assets.h',ORIG_HEADER)
 marker=read_exact(a.marker,MARKER)
 cat=read_exact(a.relocated_pack/'CAT.BIN',CAT)
 read_exact(a.relocated_pack/'cat_external.h',HEADER)
 need(zlib.crc32(cat)==0x9148de6a,"Relocated CAT.BIN CRC32 mismatch")
 need(cat.startswith(original_cat),"Original external stream must be unchanged")
 # Source file checked against exact GitHub blob before import, no image-writing entry point.
 spec=importlib.util.spec_from_file_location("pinned_model",source/'test_v4_full_model.py')
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 image,manifest,_=m.build(stock,elf)
 need(len(image)==540672 and manifest['model_sha256']==D_SHA,"Exact D model mismatch")
 need(manifest['text_bytes']==20260 and manifest['bss_bytes']==3216,"Reserved section size mismatch")
 need(len(m.SITES)==11,"Unexpected number of stock BL callsites")
 need(sum(x!=y for x,y in zip(stock,image))==40,"Unexpected original-byte differences")
 need(all(x==255 for x in image[len(stock):507904]),"Unexpected padded stock tail")
 need(all(x==255 for x in image[507904+20260:]),"Unexpected Bank2 tail")
 # Exact private V3 recovery image is independent of V4 model reconstruction.
 v3_ok=False
 if a.v3_recovery:
  read_exact(a.v3_recovery,V3);v3_ok=True
 return {"source_commit":SOURCE_COMMIT,"exact_source_blobs":len(BLOBS),"candidate_D":manifest,
   "candidate_bytes":len(image),"original_stock_changed_bytes":40,"verified_original_callsites":11,
   "stock_recovery":{"bytes":STOCK[0],"sha256":STOCK[1],"local_input_verified":True},
   "v3_recovery":{"bytes":V3[0],"sha256":V3[1],"local_file_verified":v3_ok},
   "private_assets":{"CAT.BIN":{"bytes":len(cat),"sha256":sha(cat),"crc32":"9148de6a"},"S1.GIF":{"bytes":len(marker),"sha256":sha(marker)}},
   "hardware_accessed":False,"firmware_output":False,"storage_output":False,"physical_activation_allowed":False,
   "physical_blockers":["physical device identity/current V3 installation not rechecked",
       "actual unit bootloader erase range historically assumed, not independently established",
       "V4 4D56 physical runtime intentionally unavailable",
       "missing reviewed V4 safe asset-transfer capability and owner pause/close lifecycle",
       "actual slot and CAT.BIN replacement authorization/backup evidence absent",
       "exact IPS-only physical operation approval absent"]}
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for n in ("source","stock","elf","original-pack","relocated-pack","marker"):p.add_argument("--"+n,type=Path,required=True)
 p.add_argument("--v3-recovery",type=Path)
 a=p.parse_args()
 try:print(json.dumps(check(a),indent=2))
 except (OSError,ValueError,AssertionError,ImportError) as e:
  print(json.dumps({"offline_preflight_passed":False,"physical_activation_allowed":False,"error":str(e)},indent=2))
  raise SystemExit(2)
if __name__=="__main__":main()
