"""Separate native-preserving candidate: actual ARM model, no HID or output image."""
import hashlib, json, struct, sys
from pathlib import Path
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
BASE=0x08004000
STOCK_SHA="32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41"
SITES={"start":(0x0807ca16,0x0807a600),"ips":(0x0805b5b8,0x080596ac),
       "gui":(0x0807a73e,0x0802dca8),"image":(0x0807a760,0x0805b244),
       "misc":(0x0807a764,0x0805b030),"draw":(0x0805b282,0x0805d6f2),
       "native_draw":(0x0805c2be,0x0805eab0)}
def bl(src,dest):
    v=((dest&~1)-src-4)&0x1ffffff;s=v>>24;i1=(v>>23)&1;i2=(v>>22)&1
    return struct.pack("<HH",0xf000|s<<10|(v>>12)&1023,0xd000|((~(i1^s))&1)<<13|((~(i2^s))&1)<<11|(v>>1)&2047)
def build(stock,elf):
    assert hashlib.sha256(stock).hexdigest()==STOCK_SHA
    h=struct.unpack_from("<16sHHIIIIIHHHHHH",elf)
    sec=[struct.unpack_from("<10I",elf,h[6]+i*h[11]) for i in range(h[12])]
    syms={}
    for row in sec:
        if row[1]!=2:continue
        st=sec[row[6]];ss=elf[st[4]:st[4]+st[5]]
        for i in range(row[4],row[4]+row[5],row[9]):
            n,v,*_=struct.unpack_from("<IIIBBH",elf,i)
            if n:syms[ss[n:ss.find(b"\0",n)].decode()]=v
    image=bytearray(stock.ljust(540672,b"\xff"))
    length=bss=0
    for i in range(h[10]):
        kind,off,va,pa,n,mem,flags,align=struct.unpack_from("<8I",elf,h[5]+i*h[9])
        if kind!=1:continue
        if not n:assert va==0x2005f000 and mem<=4096;bss=mem;continue
        assert va==pa==0x08080000 and n<=32768
        image[va-BASE:va-BASE+n]=elf[off:off+n];length=n
    assert length and bss
    for k,(addr,old) in SITES.items():
        assert image[addr-BASE:addr-BASE+4]==bl(addr,old)
        sym="rainy_hook_cached_draw" if k=="draw" else "rainy_hook_"+k
        image[addr-BASE:addr-BASE+4]=bl(addr,syms[sym])
    allowed={a-BASE+i for a,_ in SITES.values() for i in range(4)}
    assert all(a==b or i in allowed for i,(a,b) in enumerate(zip(stock,image)))
    return bytes(image),dict(text_bytes=length,bss_bytes=bss,model_sha256=hashlib.sha256(image).hexdigest(),elf_sha256=hashlib.sha256(elf).hexdigest()),syms
def crc(b):
    c=0xffff
    for q in b:
        c^=q<<8
        for _ in range(8):c=((c<<1)^(0x1021 if c&0x8000 else 0))&65535
    return c
def body(seq,t,session=0x89abcdef):
    b=bytearray.fromhex("5237354d01383412efcdab89ffff07004a609e026603a4011a04d80e800220036009800c87d6120000f005003e0006173b3a98badcfec8fc")
    struct.pack_into("<H",b,6,seq);struct.pack_into("<I",b,8,session);struct.pack_into("<I",b,50,t)
    struct.pack_into("<H",b,54,crc(b[:54]));return bytes(b)
def test(image,syms,preview=None):
    u=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for b,n in ((0x08000000,0x100000),(0x20000000,0x60000),(0x1ffff000,0x1000),(0x40000000,0x40000)):u.mem_map(b,n)
    u.mem_write(BASE,image)
    s=0x20010000;o=0x20006000;stack=0x2005e000;pkt=0x20000100
    ctx={"now":1000,"acks":[],"draws":[],"gui":0,"misc":0,"image":0,"stock":0,"native_args":[],"lcd":bytearray(110080),"dma":None}
    regs=[UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3]
    def put(a,v,n=4):u.mem_write(a,int(v).to_bytes(n,"little"))
    def get(a,n=4):return int.from_bytes(u.mem_read(a,n),"little")
    def st(cpu,at,size,_):
        if at==0x0803a2ba:val=ctx["now"]
        else:
            val=0;k={0x0805d6f2:"draws",0x080596ac:"stock",0x0802dca8:"gui",
                      0x0805b030:"misc",0x0805b244:"image",0x0807a600:"start",0x0805eab0:"native_args"}[at]
            if k=="draws":
                assert not get(0x20001c6c),"called draw while DMA busy"
                x,y,w,h=[u.reg_read(r) for r in regs];p=get(u.reg_read(UC_ARM_REG_SP))
                assert x==0 and w==320 and 0<=y<172 and 0<h<=172-y
                raw=bytes(u.mem_read(p,w*h*2));ctx["draws"].append((y,h,p,raw))
                ctx["dma"]=(y,h,p,raw);put(0x20001c6c,1)
            elif k=="native_args":ctx[k].append(tuple([u.reg_read(r) for r in regs]+[get(u.reg_read(UC_ARM_REG_SP)),get(u.reg_read(UC_ARM_REG_SP)+4)]))
            else:ctx[k]=ctx.get(k,0)+1
        u.reg_write(UC_ARM_REG_R0,val);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    for a in (0x0803a2ba,0x0805d6f2,0x080596ac,0x0802dca8,0x0805b030,0x0805b244,0x0807a600,0x0805eab0):u.hook_add(UC_HOOK_CODE,st,begin=a,end=a)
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
            y,h,p,raw=ctx["dma"]
            assert bytes(u.mem_read(p,len(raw)))==raw,"DMA source reused before ready"
            ctx["lcd"][y*640:(y+h)*640]=raw;ctx["dma"]=None
        put(0x20001c6c,0)
    def draw():finish();site("draw",0,0,320,172,s);finish()
    def tick(dt=0):ctx["now"]+=dt;finish();site("image");finish()
    def frame():return bytes(u.mem_read(s,110080))
    def req(id,payload=b"",sub=13,op=31):
        b=bytes((0xbe,0x1a,11+len(payload),sub,op,id&255,id>>8,0))+payload
        b+=struct.pack("<H",sum(b[3:])&65535)+b"\xed"
        u.mem_write(pkt,b);ctx["acks"]=[];site("ips",pkt,len(b))
        if sub!=13:return None
        r=bytes(ctx["acks"]);assert len(r)==8 and r[:4]==b"\xbe\x1a\x08\x0d" and r[-1]==0xed,r
        return r[4],int.from_bytes(r[5:7],"little")
    stock=bytes([0x12,0x34])*55040
    put(0x40004c00,0x40);put(0x2003ede8,o);put(o+0x658,s)
    for a,v in ((0x2003edba,320),(0x2003edbc,172),(0x2003edbe,0),(0x2003edc0,0)):put(a,v,2)
    u.mem_write(s,stock);site("start")
    assert req(0)==(0xa7,0x4d53)
    assert req(1,body(0,0))==(4,0);tick();draw();assert bytes(ctx["lcd"])==stock
    site("gui");site("misc");assert ctx["gui"]==ctx["misc"]==1
    assert req(4,struct.pack("<I",0x89abcdef))==(0xa8,0x4d53)
    assert req(1,body(0,0,0x12345678))==(4,0)
    invalid=bytearray(body(0,0));invalid[-1]^=1
    assert req(1,bytes(invalid))==(3,0)
    assert req(1,body(0,0))==(0,0)
    assert req(1,body(1,5000))==(2,1);assert req(3)==(2,0)
    tick();assert req(3)==(0xd0,0)
    assert req(1,body(0,0))==(0,0);tick();assert req(3)==(0xd6,0)
    assert req(1,body(65535,1000))==(0,65535);tick();assert req(3)==(0xd7,65535)
    assert len(ctx["draws"])==1 # no wallpaper after ENTER; still native
    draw() # recognized wallpaper observed, no writes to borrowed stock buffer
    assert frame()==stock;assert len(ctx["draws"])==1
    start=len(ctx["draws"])
    site("image");assert ctx["dma"] and ctx["dma"][1]==4
    old=ctx["dma"];site("image");assert ctx["dma"]==old and len(ctx["draws"])==start+1
    finish()
    for _ in range(42):tick()
    assert frame()==stock
    strips=ctx["draws"][start:]
    assert len(strips)==43 and [r[0] for r in strips]==list(range(0,172,4))
    assert all(r[2]==strips[0][2] and 0x2005f000<=r[2]<=0x20060000-2560 for r in strips)
    assert bytes(ctx["lcd"])!=stock
    monitor=bytes(ctx["lcd"])
    if preview:
        from PIL import Image
        out=Image.new("RGB",(320,172))
        out.putdata([((v>>11)*255//31,((v>>5)&63)*255//63,(v&31)*255//31) for (v,) in struct.iter_unpack("<H",monitor)])
        out.save(preview)
        out.resize((960,516),Image.Resampling.NEAREST).save(Path(preview).with_name("native-preserving-monitor-3x.png"))
    site("gui");site("misc");assert ctx["gui"]==ctx["misc"]==2
    assert req(2)==(1,2);tick();assert bytes(ctx["lcd"])==stock and frame()==stock
    assert req(1,body(1,5000))==(4,1);tick();assert bytes(ctx["lcd"])==stock
    # Explicit ENTER without any new cached wallpaper expires despite host telemetry.
    assert req(4,struct.pack("<I",0x89abcdef))==(0xa8,0x4d53)
    assert req(1,body(0,0))==(0,0);tick()
    for j in range(1,4):
        assert req(1,body(j,j*5000))==(0,j);tick(5000)
    assert req(1,body(4,20000))==(4,4);assert bytes(ctx["lcd"])==stock
    # Explicit ENTER plus ownership change disarms and cannot re-enter automatically.
    assert req(4,struct.pack("<I",0x89abcdef))==(0xa8,0x4d53)
    assert req(1,body(0,0))==(0,0);tick();draw();tick()
    put(0x2003ede8,0);tick();assert req(1,body(1,5000))==(4,1)
    put(0x2003ede8,o);draw();assert bytes(ctx["lcd"])==stock
    # Native mode command delegated; no old wallpaper restore over changed page.
    assert req(4,struct.pack("<I",0x89abcdef))==(0xa8,0x4d53)
    assert req(1,body(0,0))==(0,0);tick();draw();tick()
    req(0,sub=2,op=1);assert ctx["stock"]==1
    tick();assert req(1,body(1,5000))==(4,1);assert frame()==stock
    # Mock native next full frame passes unchanged.
    native=bytes([0xaa,0xbb])*55040;u.mem_write(s,native);draw();assert bytes(ctx["lcd"])==native
    # Native animation draw takes precedence even if prior wallpaper remains owned.
    assert req(4,struct.pack("<I",0x89abcdef))==(0xa8,0x4d53)
    assert req(1,body(0,0))==(0,0);tick();draw();tick()
    args=(11,22,33,44,55,66);site("native_draw",*args)
    assert ctx["native_args"][-1]==args
    count=len(ctx["draws"]);tick();assert len(ctx["draws"])==count
    assert req(1,body(1,5000))==(4,1);assert frame()==native
    # Stale restoration while DMA busy defers, then exact untouched native buffer.
    assert req(4,struct.pack("<I",0x89abcdef))==(0xa8,0x4d53)
    assert req(1,body(0,0))==(0,0);tick();draw();site("image")
    ctx["now"]+=15000;site("image");assert ctx["dma"] is not None
    finish();tick();assert bytes(ctx["lcd"])==native and frame()==native
    assert req(1,body(1,5000))==(4,1)
    return dict(checks=8,monitor_rgb565_sha256=hashlib.sha256(monitor).hexdigest(),
                stock_framebuffer_unchanged=True,actual_stock_gui_model="callback and DMA boundary only",
                native_modes_proven_physical=False)
def compare_actual_native(stock,image):
    # Actual stock cloud widget / mode1 digital rain renderer. Same synthetic
    # seed, timestamps and pixel buffers: pure original vs patched call site.
    # Full GUI/device integration is not being emulated.
    STATE=0x20001000;STATUS=0x20002000;PIXELS=0x20004000;SP=0x2003e000;STOP=0x08000100
    def capture(rom,patched):
        u=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
        u.mem_map(0x08000000,0x100000);u.mem_write(BASE,rom)
        u.mem_map(0x20000000,0x60000);u.mem_map(0xe000e000,0x2000)
        u.reg_write(UC_ARM_REG_C1_C0_2,0xf00000);u.reg_write(UC_ARM_REG_FPEXC,0x40000000)
        regs=(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)
        def call(addr,values,extra=(),site=False):
            stop=addr+4 if site else STOP
            u.reg_write(UC_ARM_REG_SP,SP);u.reg_write(UC_ARM_REG_LR,stop|1)
            for r,v in zip(regs,values):u.reg_write(r,v)
            if extra:u.mem_write(SP,struct.pack("<"+"I"*len(extra),*extra))
            u.emu_start(addr|1,stop,timeout=8000000,count=100000000)
            assert u.reg_read(UC_ARM_REG_PC)==stop,(hex(addr),hex(u.reg_read(UC_ARM_REG_PC)))
        call(0x805e92a,(STATE,10000,0x12345678,0))
        result=[]
        for mode,t in ((0,10000),(0,12000),(1,14000),(2,16000)):
            if mode!=u.mem_read(STATE+0x2d8,1)[0]:call(0x805e87c,(STATE,mode,t,0))
            addr=0x0805c2be if patched else 0x0805eab0
            call(addr,(STATE,t,PIXELS,320),(0,172),patched)
            result.append((mode,t,bytes(u.mem_read(PIXELS,110080)),bytes(u.mem_read(STATE,0x2fc))))
        # Exercise the actual native mood update path too (same synthetic
        # key counters/time as native-only study; no real keystrokes captured).
        call(0x805e92a,(STATE,20000,0x12345678,0))
        call(0x805e87c,(STATE,2,20000,0))
        u.mem_write(STATE+0x2f0,struct.pack("<I",2))
        total=changed=0;seen=set()
        for t in range(20000,32001,50):
            if (21000<=t<=23500 and t%500==0) or (24000<=t<=25000 and t%100==0):
                total+=1;changed+=1
            status=bytearray(0x24);struct.pack_into("<III",status,0,changed,total,2)
            u.mem_write(STATUS,bytes(status))
            call(0x805e988,(STATE,STATUS,t,0))
            mood=u.mem_read(STATE,1)[0]
            if mood not in seen:
                seen.add(mood)
                addr=0x0805c2be if patched else 0x0805eab0
                call(addr,(STATE,t,PIXELS,320),(0,172),patched)
                result.append((f"mode2-mood-{mood}",t,bytes(u.mem_read(PIXELS,110080)),bytes(u.mem_read(STATE,0x2fc))))
        return result
    original=capture(stock,False);patched=capture(image,True)
    assert original==patched,"actual native stock draw differs under patched delegation"
    return [{"raw_mode":m,"time_ms":t,"rgb565_sha256":hashlib.sha256(p).hexdigest()} for m,t,p,_ in original]
if __name__=="__main__":
    stock=Path(sys.argv[1]).read_bytes();elf=Path(sys.argv[2]).read_bytes()
    image,manifest,syms=build(stock,elf);result=test(image,syms,sys.argv[3] if len(sys.argv)>3 else None)
    result["actual_native_frames_equal"]=compare_actual_native(stock,image)
    print(json.dumps(dict(manifest=manifest,**result),indent=2))
