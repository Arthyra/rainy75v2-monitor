"""Execute actual offline ARM model image, with modeled stock GUI and UART.
No USB/HID, no hardware and no generated device installation packages.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from PIL import Image
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR
from build_monitor_model import HOOKS, elf_info, BASE

CAP=31
KNOWN=bytes.fromhex("5237354d01383412efcdab89ffff07004a609e026603a4011a04d80e800220036009800c87d6120000f005003e0006173b3a98badcfec8fc")
def crc(data):
    c=0xffff
    for x in data:
        c^=x<<8
        for _ in range(8):c=((c<<1)^(0x1021 if c&0x8000 else 0))&65535
    return c
def body(seq,sample_ms,cpu=74,gpu=96,session=0x89abcdef):
    b=bytearray(KNOWN)
    struct.pack_into("<H",b,6,seq)
    struct.pack_into("<I",b,8,session)
    b[16]=cpu;b[17]=gpu
    b[47:50]=bytes([9,58,0])
    struct.pack_into("<I",b,50,sample_ms)
    struct.pack_into("<H",b,54,crc(b[:54]))
    return bytes(b)
def outer(op,id,payload=b""):
    b=bytes([0xbe,0x1a,11+len(payload),13,op,id&255,id>>8,0])+payload
    return b+struct.pack("<H",sum(b[3:])&65535)+b"\xed"
def save(raw,path):
    im=Image.new("RGB",(320,172))
    im.putdata([(((p>>11)&31)*255//31,((p>>5)&63)*255//63,(p&31)*255//31)
                for (p,) in struct.iter_unpack("<H",raw)])
    im.save(path)
    im.resize((960,516),Image.Resampling.NEAREST).save(path.with_name(path.stem+"-3x.png"))

def test(folder):
    manifest=json.loads((folder/"manifest.json").read_text())
    image=(folder/"offline-model.img").read_bytes()
    assert hashlib.sha256(image).hexdigest()==manifest["offline_model_sha256"]
    _,syms,_=elf_info((folder/"monitor.elf").read_bytes())
    u=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for base,size in ((0x08000000,0x100000),(0x20000000,0x60000),(0x1ffff000,0x1000),(0x40000000,0x40000)):u.mem_map(base,size)
    u.mem_write(BASE,image)
    ctx={"now":1000,"acks":[],"draws":0,"stock_ips":0,"gui":0,"misc":0,"image":0,"writes":0}
    surface=0x20010000;object_at=0x20006000;stack=0x2005e000;pkt=0x20000100
    def put(a,v,n=4):u.mem_write(a,int(v).to_bytes(n,"little"))
    def get(a,n=4):return int.from_bytes(u.mem_read(a,n),"little")
    def ret(v=0):
        u.reg_write(UC_ARM_REG_R0,v)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    def stock(cpu,at,size,_):
        if at==0x0803a2ba:ret(ctx["now"]);return
        if at==0x0805d6f2:
            ctx["draws"]+=1;put(0x20001c6c,1)
        elif at==0x080596ac:ctx["stock_ips"]+=1
        elif at==0x0802dca8:ctx["gui"]+=1
        elif at==0x0805b030:ctx["misc"]+=1
        elif at==0x0805b244:ctx["image"]+=1
        ret()
    for addr in (0x0803a2ba,0x0805d6f2,0x080596ac,0x0802dca8,0x0805b030,0x0805b244,0x0807a600):
        u.hook_add(UC_HOOK_CODE,stock,begin=addr,end=addr)
    def writes(cpu,access,at,size,value,_):
        assert not 0x40023c00<=at<0x40023d00,"Unexpected Flash controller write"
        if at==0x40004c04:ctx["acks"].append(value&255)
        else:raise AssertionError(f"Unexpected model MMIO write {at:#x}")
    u.hook_add(UC_HOOK_MEM_WRITE,writes,begin=0x40000000,end=0x4003ffff)
    addresses={name:addr for addr,_,name in HOOKS}
    def site(name,*args):
        # Enter original, patched BL instruction, not a jump straight to the replacement.
        for i,reg in enumerate([UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3]):
            u.reg_write(reg,args[i] if i<len(args) else 0)
        for i,v in enumerate(args[4:]):put(stack+4*i,v)
        addr=addresses[name]
        u.reg_write(UC_ARM_REG_SP,stack);u.reg_write(UC_ARM_REG_LR,(addr+4)|1)
        u.emu_start(addr|1,addr+4,count=6_000_000,timeout=12_000_000)
        assert u.reg_read(UC_ARM_REG_PC)&~1==addr+4,name
    def finish():put(0x20001c6c,0)
    def request(id,payload=b"",op=CAP):
        b=outer(op,id,payload);u.mem_write(pkt,b);ctx["acks"]=[]
        site("ips",pkt,len(b));r=bytes(ctx["acks"])
        assert len(r)==8 and r[:4]==b"\xbe\x1a\x08\x0d" and r[-1]==0xed,r
        return r[4],int.from_bytes(r[5:7],"little")
    def tick(dt=0):
        ctx["now"]=(ctx["now"]+dt)&0xffffffff;finish();site("image");finish()
    def draw():
        finish();site("cached_draw",0,0,320,172,surface);finish()
    def getframe():return bytes(u.mem_read(surface,110080))
    put(0x40004c00,0x40)
    put(0x2003ede8,object_at);put(object_at+0x658,surface)
    for a,v in [(0x2003edba,320),(0x2003edbc,172),(0x2003edbe,0),(0x2003edc0,0)]:put(a,v,2)
    guard=b"\x9a"*32;u.mem_write(surface-32,guard);u.mem_write(surface+110080,guard)
    stock=bytes([0x12,0x34])*55040;u.mem_write(surface,stock)
    site("start")
    assert request(0)==(0xa7,0x4d52)
    assert request(3)==(3,0)
    draw();assert getframe()==stock
    broken=bytearray(body(1,0));broken[-1]^=1
    assert request(1,bytes(broken))==(3,0)
    assert request(1,b"short")==(3,1)
    assert request(1,body(1,0))==(0,1)
    assert request(1,body(2,5000))==(2,2)
    assert request(3)==(2,1)
    tick();assert request(3)==(0xd0,1)
    draw();assert getframe()!=stock
    # Update while DMA busy: queue only, no framebuffer writes from UART.
    old=getframe();put(0x20001c6c,1)
    assert request(1,body(2,5000))==(0,2);assert getframe()==old
    # Direct cached draw while busy must leave pixels unchanged.
    site("cached_draw",0,0,320,172,surface);assert getframe()==old
    tick(5000);assert request(3)==(0xd0,2)
    # Duplicate / reordered sequence reaches worker but is rejected, no new history.
    assert request(1,body(2,5000))==(0,2);tick();assert request(3)==(0xd6,2)
    assert request(1,body(1,0))==(0,1);tick();assert request(3)==(0xd7,1)
    # Re-session now is not allowed, a new sender waits for stale/explicit exit.
    assert request(1,body(3,10000,session=55))==(0,3);tick();assert request(3)==(0xd5,3)
    # Start a clean 13-point synthetic reference scene through explicit leave.
    assert request(2)==(1,2);tick()
    u.mem_write(surface,stock);draw();assert getframe()==stock
    cpu=[18,32,50,66,74,55,81,84,88,73,80,76,74]
    gpu=[10,39,74,89,96,96,94,95,98,87,97,93,96]
    for i,(c,g) in enumerate(zip(cpu,gpu)):
        assert request(1,body(i,5000*i,c,g,session=0x12345678))==(0,i)
        tick(5000 if i else 0);assert request(3)==(0xd0,i)
        if i==0:draw()
    raw=getframe();assert raw!=stock
    save(raw,folder/"busy.png")
    assert bytes(u.mem_read(surface-32,32))==guard and bytes(u.mem_read(surface+110080,32))==guard
    # At 15 seconds, stop overlaying: stock GUI/misc and the next native frame pass through.
    ctx["now"]+=15000;put(0x20001c6c,1);site("image")
    assert getframe()==raw # never modify a DMA-owned surface
    tick();assert getframe()!=raw
    save(getframe(),folder/"stale.png")
    before=(ctx["gui"],ctx["misc"]);site("gui");site("misc")
    assert (ctx["gui"],ctx["misc"])==(before[0]+1,before[1]+1)
    u.mem_write(surface,stock);draw();assert getframe()==stock
    # New sender may reconnect once old session is stale.
    assert request(1,body(0,0,0,100,session=99))==(0,0);tick();assert request(3)==(0xd0,0);draw()
    save(getframe(),folder/"fullzero.png")
    assert request(2)==(1,2);tick()
    native=outer(0,0);u.mem_write(pkt,native);before=ctx["stock_ips"];site("ips",pkt,len(native));assert ctx["stock_ips"]==before+1
    assert bytes(u.mem_read(surface-32,32))==guard and bytes(u.mem_read(surface+110080,32))==guard
    result={"pass":True,"native_rgb565_size":[320,172],"busy_rgb565_sha256":hashlib.sha256(raw).hexdigest(),
       "model_manifest":manifest,"patched_stock_call_sites_executed":True,
       "checks":["capability / no display until valid snapshot","inner CRC and length rejection","bounded queue and busy ACK","GUI-only render, DMA-busy pixels unchanged","duplicate, out-of-order, session clash rejected","13-point synthetic history, actual ARM model-rendered frame","framebuffer canary boundaries","15s stale defers during DMA, clears readings on idle borrowed frame, restores stock GUI and next native frame","new session reconnect","explicit exit and delegated stock query"],
       "limitation":"Original GUI, LCD/DMA and UART are modeled at known callback/MMIO boundaries; no stock GUI physical rendering, screen update latency, physical ACK return through main or actual IPS chip capacity tested. Native image recovery proven on the next original full frame; if none arrives, the stale readings on the still-owned full frame are cleared to unknown once, then stock GUI resumes. Actual static wallpaper redraw timing remains unverified."}
    (folder/"model-results.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--build",type=Path,required=True);test(p.parse_args().build)
