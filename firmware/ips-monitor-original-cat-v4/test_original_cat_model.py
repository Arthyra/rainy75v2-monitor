"""Offline exact original vs combined ARM renderer and owner/asset handling.
Inputs supplied locally; no firmware image output, device or filesystem I/O emulation
beyond synthetic stock allocator/FAT and LCD/native GUI boundary stubs.
"""
import argparse, hashlib, struct, json
from pathlib import Path
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
from test_v4_full_model import BASE,SITES,build,body
class Model:
 def __init__(self,image,asset,combined=True):
  self.u=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
  for b,n in ((0x08000000,0x100000),(0x20000000,0x60000),(0x40000000,0x40000)):self.u.mem_map(b,n)
  self.u.mem_write(BASE,image);self.asset=asset;self.combined=combined;self.now=1000;self.pos=0
  self.obj=0x20010000;self.pix=self.obj+0x166c;self.stack=0x2000f000;self.pkt=0x20003000
  self.blocks={};self.draws=[];self.screen=bytearray(110080);self.ack=[];self.dma=None;self.stock=0;self.pages=[];self.keys=[];self.opens=0;self.fail_read=False;self.fail_alloc=False;self.ready=0;self.wiped=0
  self.put(0x40004c00,0x40);self.put(0x2004cbd8,0x20009000);self.put(0x20009010,0x20008000)
  self.guards=[(0x2005efc0,b'\xa5'*64),(0x2005fc90,b'\x5a'*(0x20060000-0x2005fc90))] if combined else []
  for a,b in self.guards:self.u.mem_write(a,b)
  for addr in (0x0803a2ba,0x08025c08,0x0802ab34,0x0803c804,0x0803d098,0x0803ccc8,0x0803d074,0x08036d40,0x0805d6f2,0x0805d68a,0x0805b244,0x0807a600,0x0802dca8,0x0805b030,0x080596ac,0x080305c2,0x0805a8f4,0x0805ac72,0x0805ae0a):
   self.u.hook_add(UC_HOOK_CODE,self.stub,begin=addr,end=addr)
  self.u.hook_add(UC_HOOK_MEM_WRITE,lambda u,t,a,n,v,d:self.ack.append(v&255),begin=0x40004c04,end=0x40004c04)
  self.site('start')
 def put(self,a,v,n=4):self.u.mem_write(a,int(v).to_bytes(n,'little'))
 def get(self,a,n=4):return int.from_bytes(self.u.mem_read(a,n),'little')
 def stub(self,u,addr,size,_):
  r=(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3);a,b,c,d=[u.reg_read(q) for q in r];result=0
  if addr==0x0803a2ba:result=self.now
  elif addr==0x08025c08:
   assert a<=13000
   if not self.fail_alloc:
    result=0x20040000
    for p,n in sorted(self.blocks.items()):
     if result+a<=p:break
     result=(p+n+3)&~3
    assert result+a<0x2005e000;self.blocks[result]=a
  elif addr==0x0802ab34:
   assert a in self.blocks
   if self.blocks[a]==924:
    cleared=bytes(u.mem_read(a,924));assert cleared[:24]==bytes(24) and cleared[28:]==bytes(896)
    self.wiped+=1
   del self.blocks[a]
  elif addr==0x0803c804:
   self.opens+=1;self.pos=0
   if self.asset is None:result=4
   else:self.put(a+12,len(self.asset))
  elif addr==0x0803d098:self.pos=b
  elif addr==0x0803ccc8:
   if self.fail_read:result=1;self.put(d,0)
   else:
    assert self.asset is not None and self.pos+c<=len(self.asset)
    assert any(p<=b and b+c<=p+n for p,n in self.blocks.items())
    u.mem_write(b,self.asset[self.pos:self.pos+c]);self.pos+=c;self.put(d,c)
  elif addr==0x08036d40:u.mem_write(a,bytes(u.mem_read(b,c)));result=a
  elif addr in (0x0805d6f2,0x0805d68a):
   assert self.dma is None and not self.get(0x20001c6c)
   src=self.get(u.reg_read(UC_ARM_REG_SP))
   assert a+c<=320 and b+d<=172 and c and d
   assert self.pix<=src and src+c*d*2<=self.pix+165120 or 0x2005f000<=src and src+c*d*2<=0x20060000
   raw=bytes(u.mem_read(src,c*d*2));self.dma=(a,b,c,d,src,raw);self.draws.append((a,b,c,d));self.put(0x20001c6c,1)
  elif addr==0x080596ac:self.stock+=1
  elif addr==0x0805a8f4:
   self.pages.append(a);self.put(0x2003edb2,a,1);self.put(0x2003edb3,0,1)
   if a!=2:self.put(0x2003ede8,0)
  elif addr==0x0805ac72:self.keys.append((a,b,c))
  elif addr==0x080305c2:self.ready+=1
  u.reg_write(UC_ARM_REG_R0,result);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 def site(self,k,*args):
  addr=SITES[k][0];r=(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)
  for i,q in enumerate(r):self.u.reg_write(q,args[i] if i<len(args) else 0)
  self.u.reg_write(UC_ARM_REG_SP,self.stack);self.u.reg_write(UC_ARM_REG_LR,(addr+4)|1)
  for i,v in enumerate(args[4:]):self.put(self.stack+4*i,v)
  self.u.emu_start(addr|1,addr+4,count=60000000)
  assert self.u.reg_read(UC_ARM_REG_PC)&~1==addr+4,k
 def finish(self):
  if self.dma:
   a,b,c,d,src,raw=self.dma
   assert bytes(self.u.mem_read(src,len(raw)))==raw,"DMA source prematurely reused"
   for i in range(d):
    to=((b+i)*320+a)*2;self.screen[to:to+c*2]=raw[i*c*2:(i+1)*c*2]
   self.dma=None
  self.put(0x20001c6c,0)
 def tick(self,n=1):
  for _ in range(n):self.finish();self.site('image');self.finish()
 def select(self,index=2,mark=True):
  self.put(0x2003edb2,index,1);self.put(0x2003edb3,0,1);self.put(0x2003ede8,self.obj if index>=2 else 0)
  self.u.mem_write(0x2003edba,struct.pack('<4H',320,172,0,0))
  self.put(self.obj+0x658,self.pix);self.put(self.obj+0x65c,self.pix+110080);self.put(self.obj+0x33c,256)
  self.u.mem_write(self.obj+0x340+750,bytes.fromhex('ff00ff00ff00ffff000000ff') if mark else bytes(12))
  self.u.mem_write(self.pix,b'\x55'*110080)
 def req(self,id,payload=b''):
  data=bytes((0xbe,0x1a,11+len(payload),13,31,id&255,id>>8,0))+payload
  data+=struct.pack('<H',sum(data[3:])&65535)+b'\xed'
  self.u.mem_write(self.pkt,data);self.ack.clear();self.site('ips',self.pkt,len(data))
  assert len(self.ack)==8
  return self.ack[4],self.ack[5]|self.ack[6]<<8
 def status(self,b=85,c=0,m=0):self.site('native_status',b,c,m)
 def notify(self,k):self.site('native_key',k,0,0)
 def guard(self):
  for a,b in self.guards:assert bytes(self.u.mem_read(a,len(b)))==b
def main():
 p=argparse.ArgumentParser();p.add_argument('--stock',type=Path,required=True);p.add_argument('--elf',type=Path,required=True);p.add_argument('--assets',type=Path,required=True);p.add_argument('--original-image',type=Path,required=True);p.add_argument('--original-assets',type=Path,required=True);a=p.parse_args()
 image,manifest,syms=build(a.stock.read_bytes(),a.elf.read_bytes());assets=a.assets.read_bytes()
 old=Model(a.original_image.read_bytes(),a.original_assets.read_bytes(),False);new=Model(image,assets)
 for m in (old,new):m.select();m.status();m.tick(12)
 # Compare exact full scene and HUD for every season and true native tap.
 frames=[]
 for slot in range(7):
  for m in (old,new):m.now=1000+slot*25000+3500;m.tick(10)
  assert old.screen==new.screen,(slot,'idle',hashlib.sha256(old.screen).hexdigest(),hashlib.sha256(new.screen).hexdigest())
  frames.append(hashlib.sha256(new.screen).hexdigest())
  for m in (old,new):m.now+=40;m.notify(4+slot);m.tick(10)
  assert old.screen==new.screen,(slot,'tap')
  frames.append(hashlib.sha256(new.screen).hexdigest())
 new.guard()
 # Cat->monitor->cat while S1 stays selected; owner releases all metadata/game.
 assert new.req(0)==(0xa7,0x4d56)
 assert new.req(4,struct.pack('<I',0x89abcdef))==(0xa8,0x4d56)
 assert new.req(1,body(7,0))==(0,7);new.tick(44)
 assert new.req(5)==(0xe2,7) and not new.blocks and new.wiped==1
 assert new.req(2)==(1,2);new.tick(15);assert new.blocks and new.req(5)==(0xe3,0)
 # Active cat -> native page while DMA pending; no cache release before idle.
 new.now+=100
 for _ in range(8):
  new.site('image')
  if new.dma:break
 assert new.dma is not None
 new.site('select_mode',1);assert not new.pages
 new.finish();new.tick();assert new.pages[-1]==1 and not new.blocks and new.wiped==2
 # Ordinary media command while renderer owns marked S1: no native
 # storage processing until current draw data is released, then delegate.
 m=Model(image,assets);m.select();m.tick(12)
 m.now+=100
 for _ in range(8):
  m.site('image')
  if m.dma:break
 assert m.dma
 m.u.mem_write(m.pkt,b"\xbe\x1a\x08\x02\x00\x00\x00\xed");m.ack.clear()
 m.site('ips',m.pkt,8);assert m.stock==0 and m.ack[4]==2 and m.blocks
 m.finish();m.site('ips',m.pkt,8);assert m.stock==1 and not m.blocks and m.wiped==1
 m.guard()
 # Missing/wrong assets must not paint and retry is throttled.
 for data in (None,assets[:-1],bytes([assets[0]^1])+assets[1:]):
  m=Model(image,data);m.select();m.tick(12);assert not m.draws and not m.blocks and m.opens==1
  m.guard()
 # Failure during active render: release resources and leave native page.
 m=Model(image,assets);m.select();m.tick(12);assert m.blocks
 m.fail_read=True;m.now+=25000*4+3500;m.tick(12)
 assert not m.blocks and m.pages[-1]==1
 m.guard()
 print(json.dumps({'manifest':manifest,'exact_original_cat_frames':frames,'monitor_cat_roundtrip':True,'deferred_page_exit':True,'media_command_dma_guard_and_release':True,'cat_state_wiped_before_free':True,'missing_and_corrupt_asset':True,'midfile_failure':True,'guard_canaries':True},indent=2))
if __name__=='__main__':main()
