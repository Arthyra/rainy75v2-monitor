"""Exact synthetic monitor visual regression on actual ARM owner/renderer.
No hardware/file access other than explicit local stock/ELF/result inputs.
"""
from pathlib import Path
import argparse,hashlib,json,struct
from test_v4_full_model import build
from test_original_cat_model import Model

def crc(b):
 c=0xffff
 for q in b:
  c^=q<<8
  for _ in range(8):c=((c<<1)^(0x1021 if c&0x8000 else 0))&65535
 return c

def body(cpu,gpu,ct,gt,cp,gp,bat,h,m,valid=0x7ffff):
 b=bytearray.fromhex('5237354d01383412efcdab89ffff07004a609e026603a4011a04d80e800220036009800c87d6120000f005003e0006173b3a98badcfec8fc')
 struct.pack_into('<I',b,12,valid);b[16],b[17]=cpu,gpu
 struct.pack_into('<hhHH',b,18,ct*10,gt*10,cp*10,gp*10)
 b[44]=bat;b[47]=h;b[48]=m
 if not valid:b[16:50]=bytes(34)
 struct.pack_into('<H',b,54,crc(b[:54]));return bytes(b)

CASES={'idle':(5,0,43,39,7,9,100,9,41),'busy':(50,100,81,77,29,84,85,16,28),'hot':(100,50,91,77,42,110,85,17,3),'unknown':(0,0,0,0,0,0,0,0,0,0)}

def run(stock,elf,expected=None,variant='D',previews=None):
 image,manifest,syms=build(stock,elf);out={}
 for label,args in CASES.items():
  m=Model(image,None)
  assert m.req(0)==(0xa7,0x4d56)
  assert m.req(4,struct.pack('<I',0x89abcdef))==(0xa8,0x4d56)
  framebody=body(*args);seq=struct.unpack_from('<H',framebody,6)[0]
  assert m.req(1,framebody)==(0,seq);m.tick(44)
  assert m.req(3)==(0xd0,seq) and m.req(5)==(0xe2,seq)
  assert len(m.draws)==43 and all(x==0 and w==320 and h==4 and y==i*4 for i,(x,y,w,h) in enumerate(m.draws))
  digest=hashlib.sha256(m.screen).hexdigest()
  if expected is not None: assert digest==expected[variant+'-'+label],(label,digest)
  if previews:
   from PIL import Image
   previews.mkdir(parents=True,exist_ok=True)
   im=Image.new('RGB',(320,172));im.putdata([((v>>11)*255//31,((v>>5)&63)*255//63,(v&31)*255//31) for v, in struct.iter_unpack('<H',m.screen)])
   im.save(previews/(label+'-ARM-320x172.png'));im.resize((960,516),Image.Resampling.NEAREST).save(previews/(label+'-ARM-3x.png'))
  assert m.req(2)==(1,2);m.tick();assert m.req(5)==(0xe3,0)
  m.guard();out[label]={'rgb565_sha256':digest,'strips':43,'host_exact':expected is not None}
 return {'manifest':manifest,'cases':out}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stock',type=Path,required=True);p.add_argument('--elf',type=Path,required=True)
 p.add_argument('--expected',type=Path);p.add_argument('--variant',choices=['C','D'],default='D');p.add_argument('--preview-dir',type=Path);a=p.parse_args()
 print(json.dumps(run(a.stock.read_bytes(),a.elf.read_bytes(),json.loads(a.expected.read_text()) if a.expected else None,a.variant,a.preview_dir),indent=2))
if __name__=='__main__':main()
