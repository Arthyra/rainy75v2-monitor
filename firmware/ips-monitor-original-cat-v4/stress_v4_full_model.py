"""Exact original-cat V4 offline ARM monitor stress regression. No HID, device or image output.
SPDX-License-Identifier: MIT

Requires reproducible candidate ELF built from the same repository source, and
the exact factory IPS 0.02 payload supplied separately by the operator.
The LCD/GUI boundary is modeled; this test is not physical panel proof.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
from test_v4_full_model import BASE, SITES, build, body, crc

MODEL_SHAS={"C":"a959af6e7b71e098d9686f37f02c0e2b4358ce938a1e5724aa40c8e39701b494","D":"8248d82960a33d3c790a2b308e54a91ace5cd7445a794603ef60a9efcd3af919"}

def stress(image,model_sha):
 if hashlib.sha256(image).hexdigest()!=model_sha:
  raise ValueError('Wrong exact V3 model image')
 u=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
 for b,n in ((0x08000000,0x100000),(0x20000000,0x60000),(0x40000000,0x40000)):u.mem_map(b,n)
 u.mem_write(BASE,image)
 stock_ptr=0x20010000;obj=0x20006000;stack=0x2005e000;pkt=0x20000100
 driver=0x20007000;drawbuf=0x20007100;root=0x20008000
 ctx={"now":1000,"acks":[],"draws":[],"gui":0,"misc":0,"image":0,"stock":0,"lvgl_flush":0,"invalidated":0,"select_mode":0,"lcd":bytearray(110080),"dma":None}
 regs=(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)
 def put(a,v,n=4):u.mem_write(a,int(v).to_bytes(n,"little"))
 def get(a,n=4):return int.from_bytes(u.mem_read(a,n),"little")
 def stub(cpu,at,size,_):
  if at==0x0803a2ba:val=ctx["now"]
  else:
   val=0;k={0x0805d6f2:"draws",0x0805d68a:"lvgl_flush",0x080596ac:"stock",0x0802dca8:"gui",
                  0x0805b030:"misc",0x0805b244:"image",0x0807a600:"start",0x080305c2:"invalidated",0x0805a8f4:"select_mode"}[at]
   if k in ("draws","lvgl_flush"):
    assert not get(0x20001c6c)
    x,y,w,h=[u.reg_read(r) for r in regs];p=get(u.reg_read(UC_ARM_REG_SP))
    assert x==0 and w==320 and 0<=y<172 and 0<h<=172-y
    raw=bytes(u.mem_read(p,w*h*2));ctx["draws"].append((y,h,p,raw))
    ctx["dma"]=(y,h,p,raw,k);put(0x20001c6c,1)
    if k=="lvgl_flush":ctx[k]+=1
   elif k=="invalidated":
    assert u.reg_read(UC_ARM_REG_R0)==root
    ctx[k]+=1
   else:ctx[k]=ctx.get(k,0)+1
  u.reg_write(UC_ARM_REG_R0,val);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for a in (0x0803a2ba,0x0805d6f2,0x0805d68a,0x080596ac,0x0802dca8,0x0805b030,0x0805b244,0x0807a600,0x080305c2,0x0805a8f4):
  u.hook_add(UC_HOOK_CODE,stub,begin=a,end=a)
 def wr(cpu,access,at,size,val,_):
  assert at==0x40004c04,hex(at);ctx["acks"].append(val&255)
 u.hook_add(UC_HOOK_MEM_WRITE,wr,begin=0x40000000,end=0x4003ffff)
 def site(k,*a):
  addr=SITES[k][0]
  for i,r in enumerate(regs):u.reg_write(r,a[i] if i<len(a) else 0)
  for i,v in enumerate(a[4:]):put(stack+4*i,v)
  u.reg_write(UC_ARM_REG_SP,stack);u.reg_write(UC_ARM_REG_LR,(addr+4)|1)
  u.emu_start(addr|1,addr+4,count=6000000,timeout=12000000)
  assert u.reg_read(UC_ARM_REG_PC)&~1==addr+4,k
 def finish():
  if ctx["dma"]:
   y,h,p,raw,k=ctx["dma"];assert bytes(u.mem_read(p,len(raw)))==raw
   ctx["lcd"][y*640:(y+h)*640]=raw;ctx["dma"]=None
   if k=="lvgl_flush":put(drawbuf+0x10,0);put(drawbuf+0x14,0)
  put(0x20001c6c,0)
 def tick(dt=0):ctx["now"]+=dt;finish();site("image");finish()
 def req(id,payload=b"",sub=13,op=31):
  b=bytes((0xbe,0x1a,11+len(payload),sub,op,id&255,id>>8,0))+payload
  b+=struct.pack("<H",sum(b[3:])&65535)+b"\xed"
  u.mem_write(pkt,b);ctx["acks"]=[];site("ips",pkt,len(b))
  if sub!=13:return None
  r=bytes(ctx["acks"]);assert len(r)==8 and r[:4]==b"\xbe\x1a\x08\x0d" and r[-1]==0xed,r
  return r[4],int.from_bytes(r[5:7],"little")
 def enter():
  assert req(4,struct.pack("<I",0x89abcdef))==(0xa8,0x4d56)
  assert req(5)==(0xe0,0)
 def send(seq,t):assert req(1,body(seq,t))==(0,seq)
 def lvgl():
  put(drawbuf+0x10,1);put(drawbuf+0x14,1)
  site("lvgl_flush",0,0,320,172,stock_ptr)
 stock=bytes([0x12,0x34])*55040
 put(0x40004c00,0x40);put(0x20001c68,driver);put(driver+12,drawbuf)
 put(0x2004cbd8,0x20009000);put(0x20009000+0x10,root)
 put(0x2003ede8,0);u.mem_write(stock_ptr,stock);site("start")
 assert req(0)==(0xa7,0x4d56)
 lvgl();finish()
 enter()
 traces=[]
 # Force sequence and sender millisecond rollover; 20 frames at 5-second cadence.
 base_now=ctx["now"]
 for i in range(20):
  seq=(65531+i)&65535;sample=(0xffffd000+i*5000)&0xffffffff
  ctx["now"]=base_now+i*5000
  draw_start=len(ctx["draws"])
  payload=bytearray(body(seq,sample))
  payload[16]=(3+i*7)%101;payload[17]=(i*13)%101
  payload[49]=i%60
  struct.pack_into("<H",payload,54,crc(payload[:54]))
  assert req(1,bytes(payload))==(0,seq)
  # Host's seven polls can all legitimately see BUSY if service not scheduled.
  # No monitor_image call in this interval; GUI/misc + native flush still run.
  before=[]
  delay_ms=0 if i%3==0 else 360
  if i==4:delay_ms=700
  for j in range(7):
   if delay_ms:
    ctx["now"]=base_now+i*5000+(delay_ms*j)//7
    site("gui");site("misc")
    if i and j%2==0:lvgl();finish()
   reply=req(3);before.append(reply)
   assert reply==(2,seq),(i,j,reply)
  ctx["now"]=base_now+i*5000+delay_ms
  # Emulate physical busy independently: processing must precede DMA gating.
  if i==4:
   put(0x20001c6c,1);site("image")
   assert req(3)==(0xd0,seq)
   put(0x20001c6c,0)
  site("image");finish()
  processed=req(3);assert processed==(0xd0,seq),(i,processed)
  # Actual rendered 43 strips and completed status per installed image.
  for _ in range(43):
   site("gui");site("misc")
   if _%3==0:lvgl();finish()
   tick()
  visible=req(5);assert visible==(0xe2,seq),(i,visible)
  strips=ctx["draws"][draw_start:]
  assert len(strips)==43 and [r[0] for r in strips]==list(range(0,172,4)),(i,len(strips))
  assert all(r[1]==4 and 0x2005f000<=r[2]<=0x20060000-2560 for r in strips)
  assert bytes(u.mem_read(stock_ptr,len(stock)))==stock
  # Read exact native BSS state (session + validity + sender timestamp prefix)
  # and history count; no mutation.
  prefix=struct.pack("<III",0x89abcdef,0x7ffff,sample)
  ram=bytes(u.mem_read(0x2005f000,0x1000))
  found=[j for j in range(0,len(ram)-212,4) if ram[j:j+12]==prefix]
  assert found,(i,"state missing")
  counts=[ram[j+211] for j in found]
  # Device-clock delay jitter can trim >60s; ring remains bounded.
  expected=min(13,i+1)
  assert any(expected-1<=n<=expected for n in counts),(i,counts)
  traces.append({"i":i,"seq":seq,"sample_ms":sample,"service_delay_ms":delay_ms,
                 "before_worker":before,"processed":processed,"visible":visible,"history_counts":counts,"strips":len(strips)})
 assert req(2)==(1,2);tick();assert req(5)==(0xe3,0)
 return traces


if __name__=="__main__":
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument("--stock",required=True,type=Path,help="Factory IPS 0.02 application supplied locally")
 p.add_argument("--elf",required=True,type=Path,help="Reproducible original-cat V4 ELF")
 p.add_argument("--variant",choices=("C","D"),default="D");a=p.parse_args()
 image,manifest,_=build(a.stock.read_bytes(),a.elf.read_bytes())
 if manifest["model_sha256"]!=MODEL_SHAS[a.variant]:
  raise ValueError("Wrong exact V4 candidate")
 traces=stress(image,MODEL_SHAS[a.variant])
 print(json.dumps({"candidate_sha256":MODEL_SHAS[a.variant],"traces":traces},indent=2))
