"""Offline-only model image builder; does not send or package flashable firmware.
SPDX-License-Identifier: MIT
Hash-selected hook locations and Thumb BL encoding are based on
rainy75v2-tft (MIT), revision 7db1f7362571c4c79214d73d11b5dbff317eeb5d.
"""
import argparse
import hashlib
import json
import struct
import subprocess
from pathlib import Path

STOCK_SHA="32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41"
BASE=0x08004000
CODE=0x08080000
END=0x08088000
STATE=0x2005f000
STATE_END=0x20060000
HOOKS=(
    (0x0807ca16,0x0807a600,"start"),
    (0x0805b5b8,0x080596ac,"ips"),
    (0x0807a73e,0x0802dca8,"gui"),
    (0x0807a760,0x0805b244,"image"),
    (0x0807a764,0x0805b030,"misc"),
    (0x0805b282,0x0805d6f2,"cached_draw"),
)
def sha(b):return hashlib.sha256(b).hexdigest()
def elf_info(blob):
    assert blob[:6]==b"\x7fELF\x01\x01","Expected LE ELF32"
    h=struct.unpack_from("<16sHHIIIIIHHHHHH",blob)
    sec=[struct.unpack_from("<10I",blob,h[6]+i*h[11]) for i in range(h[12])]
    strings=sec[h[13]]
    names=blob[strings[4]:strings[4]+strings[5]]
    def name(s):return names[s[0]:names.find(b"\0",s[0])].decode()
    syms={}
    for row in sec:
        if row[1]!=2:continue
        st=sec[row[6]];ss=blob[st[4]:st[4]+st[5]]
        for i in range(row[4],row[4]+row[5],row[9]):
            n,val,_,_,_,_=struct.unpack_from("<IIIBBH",blob,i)
            if n:syms[ss[n:ss.find(b"\0",n)].decode()]=val
    seg=[struct.unpack_from("<8I",blob,h[5]+i*h[9]) for i in range(h[10])]
    return {name(s):s for s in sec},syms,seg

def thumb_bl(src,dest):
    diff=(dest&~1)-src-4
    assert diff%2==0 and -(1<<24)<=diff<(1<<24)
    v=diff&0x1ffffff;s=v>>24;i1=(v>>23)&1;i2=(v>>22)&1
    return struct.pack("<HH",0xf000|s<<10|(v>>12)&1023,
                       0xd000|((~(i1^s))&1)<<13|((~(i2^s))&1)<<11|(v>>1)&2047)

def build(stock_path,out,clang,lld,srcdirs):
    stock=stock_path.read_bytes()
    assert sha(stock)==STOCK_SHA and len(stock)==502925,"Fail closed: wrong original IPS bytes"
    root=Path(__file__).resolve().parent
    paths=[root,*srcdirs]
    def find(n):
        for p in paths:
            q=p/n
            if q.is_file():return q
        raise FileNotFoundError(n)
    out.mkdir(parents=True,exist_ok=True)
    elf=out/"monitor.elf"
    cmd=[str(clang),"--target=arm-none-eabi","-mcpu=cortex-m4","-mthumb",
         "-ffreestanding","-fno-builtin","-Oz","-Wall","-Wextra","-Werror",
         "-nostdlib","--ld-path="+str(lld),"-Wl,-T,"+str(root/"monitor.ld")]
    for p in paths:cmd+=["-I",str(p)]
    cmd += [str(find(n)) for n in ("monitor_ips.c","monitor_state.c","monitor_render.c")]
    cmd += ["-o",str(elf)]
    subprocess.run(cmd,check=True)
    data=elf.read_bytes();sec,symbols,segments=elf_info(data)
    assert sec[".text"][3]==CODE and sec[".text"][5]<=END-CODE
    assert not sec.get(".data",[0]*6)[5]
    assert sec[".bss"][3]==STATE and sec[".bss"][5]<=STATE_END-STATE
    image=bytearray(stock)
    for kind,off,va,pa,n,mem,flags,align in segments:
        if kind!=1 or not n:continue
        assert CODE<=va and va+n<=END and va==pa
        i=va-BASE
        assert i>=len(stock)
        if len(image)<i+n:image.extend(b"\xff"*(i+n-len(image)))
        image[i:i+n]=data[off:off+n]
    changed=[]
    for addr,old,name in HOOKS:
        i=addr-BASE
        assert image[i:i+4]==thumb_bl(addr,old),"Unexpected stock instruction"
        target=symbols["rainy_hook_"+name]
        assert CODE<=(target&~1)<END
        image[i:i+4]=thumb_bl(addr,target)
        changed.append([hex(addr),name])
    allowed={addr-BASE+i for addr,_,_ in HOOKS for i in range(4)}
    assert all(a==b or i in allowed for i,(a,b) in enumerate(zip(stock,image)))
    assert len(image)<=END-BASE
    image.extend(b"\xff"*(END-BASE-len(image)))
    # Deliberately not an updater filename. Never upload this offline model image.
    model=out/"offline-model.img"
    model.write_bytes(image)
    report={"stock_sha256":sha(stock),"offline_model_sha256":sha(image),
            "elf_sha256":sha(data),"source_sha256":{n:sha(find(n).read_bytes()) for n in ("monitor_ips.c","monitor_state.c","monitor_render.c")},
            "code_bytes":sec[".text"][5],"bss_bytes":sec[".bss"][5],
            "model_image_bytes":len(image),"hooks":changed,"physical_device_accessed":False,
            "limitations":"Model only, original 0.02 IPS input, 1024KiB compatibility condition unverified on user device. No firmware upload API."}
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--stock",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--clang",type=Path,required=True)
    p.add_argument("--lld",type=Path,required=True)
    p.add_argument("--src",type=Path,action="append",default=[])
    a=p.parse_args();build(a.stock.resolve(),a.out.resolve(),a.clang.resolve(),a.lld.absolute(),[x.resolve() for x in a.src])
