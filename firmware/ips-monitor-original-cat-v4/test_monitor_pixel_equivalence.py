"""Historical e5bd4b8 detailed-dashboard host comparison against original V3.
Not applicable to intentional graphic C/D visual changes; see test_minimal_dashboard_arm.py.
Both local source directories are caller supplied; no art download or devices.
"""
import argparse,ctypes as C,hashlib,struct,subprocess,tempfile
from pathlib import Path
from test_v4_full_model import body,crc
def main():
 p=argparse.ArgumentParser();p.add_argument('--v3-dir',type=Path,required=True);p.add_argument('--combined-dir',type=Path,required=True);a=p.parse_args()
 with tempfile.TemporaryDirectory() as td:
  libs=[]
  for i,root in enumerate((a.v3_dir,a.combined_dir)):
   so=Path(td)/f'monitor-{i}.so'
   subprocess.run(['cc','-shared','-fPIC','-O2','-I',str(root),str(root/'monitor_render.c'),str(root/'monitor_state.c'),'-o',str(so)],check=True)
   l=C.CDLL(str(so));l.monitor_state_init.argtypes=[C.c_void_p];l.monitor_state_ingest.argtypes=[C.c_void_p,C.c_void_p,C.c_size_t,C.c_uint32]
   l.monitor_render_rows.argtypes=[C.c_void_p,C.c_void_p,C.c_uint32,C.c_uint,C.c_uint];libs.append(l)
  for k in range(-1,101):
   buf=bytearray(body(1,0));buf[16]=max(0,k);buf[17]=max(0,100-k) if k>=0 else 0
   if k<0:buf[12:50]=bytes(38)
   struct.pack_into('<H',buf,54,crc(buf[:54])); hashes=[]
   for l in libs:
    st=(C.c_uint8*256)();l.monitor_state_init(st);b=C.create_string_buffer(bytes(buf));assert l.monitor_state_ingest(st,b,len(buf),1000)==0
    frame=(C.c_uint16*(320*172))()
    for y in range(0,172,4):l.monitor_render_rows(C.byref(frame,y*640),st,1000,y,4)
    hashes.append(hashlib.sha256(bytes(frame)).hexdigest())
   assert hashes[0]==hashes[1],(k,hashes)
  print('102 native monitor RGB565 frames exactly byte-identical (0–100 + unknown)')
if __name__=='__main__':main()
