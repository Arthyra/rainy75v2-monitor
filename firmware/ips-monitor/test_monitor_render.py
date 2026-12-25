"""Offline host renderer smoke/visual test. Requires gcc, Pillow.
No physical keyboard interaction; output generated files in temp only.
"""
from pathlib import Path
import tempfile, subprocess, json, struct, os, sys
from PIL import Image, ImageChops
root=Path(__file__).resolve().parents[2]
d=Path(__file__).parent
sys.path.insert(0,str(root/'src'))
from rainy75v2_monitor.iceblue import render_iceblue
from rainy75v2_monitor.snapshot import SystemSnapshot
from rainy75v2_monitor.history import UsageHistory
fixture=json.loads((root/'tests/fixtures/r75m-v1-known.json').read_text())
body=bytearray.fromhex(fixture['body_hex'])
# Match the approved time; recalculate CRC in C. Populate 13 actual points.
cpu=[18,24,42,50,68,74,55,56,72,65,76,80,74]
gpu=[10,13,56,85,89,96,96,94,95,98,87,93,96]
data=','.join(map(str,body))
source=r'''#include <stdio.h>
#include <stdint.h>
#include <assert.h>
#include "monitor_render.h"
static uint16_t pixels[320*172+2];
static uint8_t body[56]={BODY};
static const uint8_t cp[]={CPU},gp[]={GPU};
static void write_frame(const char *path,monitor_state_t *s,uint32_t now){
 pixels[0]=0xCAFE;pixels[320*172+1]=0xFACE;monitor_render(pixels+1,s,now);
 assert(pixels[0]==0xCAFE && pixels[320*172+1]==0xFACE);
 FILE *f=fopen(path,"wb");assert(f);assert(fwrite(pixels+1,2,320*172,f)==320*172);fclose(f);
}
int main(int argc,char **argv){
 assert(argc==4);monitor_state_t state;monitor_state_init(&state);
 for(unsigned i=0;i<13;i++){
  body[6]=(uint8_t)i;body[7]=0;body[16]=cp[i];body[17]=gp[i];body[47]=9;body[48]=58;body[49]=0;
  uint32_t t=5000*i;for(unsigned j=0;j<4;j++)body[50+j]=(uint8_t)(t>>(j*8));
  uint16_t crc=monitor_crc16(body,54);body[54]=(uint8_t)crc;body[55]=(uint8_t)(crc>>8);
  assert(monitor_state_ingest(&state,body,56,t)==MONITOR_OK);
 }
 write_frame(argv[1],&state,60000);
 state.latest.cpu_pct=100;state.latest.gpu_pct=0;write_frame(argv[2],&state,60000);
 monitor_state_tick(&state,80000);write_frame(argv[3],&state,80000);
}
'''.replace('BODY',data).replace('CPU',','.join(map(str,cpu))).replace('GPU',','.join(map(str,gpu)))
def decode(path):
 raw=path.read_bytes();assert len(raw)==110080
 def expand(v):
  r,g,b=v>>11,(v>>5)&63,v&31
  return (r*255//31,g*255//63,b*255//31)
 im=Image.new('RGB',(320,172));im.putdata([expand(v) for v, in struct.iter_unpack('<H',raw)]);return im
out=Path(tempfile.gettempdir())/'rainy-monitor-native';out.mkdir(exist_ok=True)
c=out/'harness.c';c.write_text(source)
exe=out/('harness.exe' if os.name=='nt' else 'harness')
subprocess.run(['gcc','-std=c99','-Os','-Wall','-Wextra','-Werror','-I',str(d),str(c),str(d/'monitor_render.c'),str(d/'monitor_state.c'),'-o',str(exe)],check=True)
names=[out/f'{n}.rgb565' for n in ['busy','fullzero','stale']]
subprocess.run([str(exe),*map(str,names)],check=True)
for name in names:
 im=decode(name);im.save(name.with_suffix('.png'));im.resize((960,516),Image.Resampling.NEAREST).save(name.with_name(name.stem+'-3x.png'))
# Compare Python approved busy design with same 13-point inputs for geometry.
snap=SystemSnapshot(**{**fixture['snapshot'],'timestamp':'09:58:00'})
history=UsageHistory()
for i,(c,g) in enumerate(zip(cpu,gpu)):history.add(SystemSnapshot(cpu_pct=c,gpu_pct=g),at=i*5)
ref=render_iceblue(snap,history)
ref.save(out/'reference.png')
actual=decode(names[0]);diff=ImageChops.difference(ref,actual)
print('mean absolute RGB channel difference:',sum(sum(p) for p in diff.getdata())/(320*172*3))
print('native frames:',out)
