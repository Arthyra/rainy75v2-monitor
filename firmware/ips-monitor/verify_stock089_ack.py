"""Offline 0.89 IPS->main->host ACK routing experiment.
SPDX-License-Identifier: MIT. WCH instruction and clock boundaries follow
public rainy75v2-tft model; no HID, no physical operations.
"""
import argparse,hashlib,struct,collections,json
from pathlib import Path
from unicorn import Uc,UC_ARCH_RISCV,UC_MODE_RISCV32,UC_HOOK_CODE
from unicorn.riscv_const import UC_RISCV_REG_X0,UC_RISCV_REG_PC
SHA="15fa7d4e7e54bd989150b8520ec43a73c3fd92bd2ce337c80c4927abecd3bb05"
def reg(n):return UC_RISCV_REG_X0+n
def test(blob,ack,model_copy=False):
    gp=0x200120b0
    u=Uc(UC_ARCH_RISCV,UC_MODE_RISCV32)
    for base,n in ((0,0x90000),(0x20000000,0x20000),(0x40000000,0x100000),(0xe000e000,0x1000)):u.mem_map(base,n)
    u.mem_write(0,b"\xff"*0x90000);u.mem_write(0x2000,blob)
    u.mem_write(0x7f024,(9).to_bytes(4,"little"))
    trace=collections.deque(maxlen=40);rx=[ack];uart=[];unsupported=[]
    def hook(u,pc,size,_):
        trace.append(pc);word=int.from_bytes(u.mem_read(pc,4),"little");h=word&65535
        if pc==0x2000e1ba:
            a0,a1,a2=[u.reg_read(reg(i)) for i in (10,11,12)]
            payload=bytes(u.mem_read(a1,min(a2,256))).hex() if 0x20000000<=a1<0x20020000 and a2<=256 else ""
            unsupported.append(dict(pc=hex(pc),a0=hex(a0),a1=hex(a1),length=a2,source_bytes=payload))
            if model_copy:
                assert 0x20000000<=a0<=0x20020000-a2 and 0x20000000<=a1<=0x20020000-a2 and 0<=a2<=256
                u.mem_write(a0,bytes(u.mem_read(a1,a2)))
                u.reg_write(UC_RISCV_REG_PC,u.reg_read(reg(1)));return
        if pc in (0x200000a2,0x200060fe,0x20001106):
            if pc==0x200060fe:u.reg_write(reg(10),123456)
            if pc==0x20001106:
                data=rx.pop(0) if rx else b"";u.mem_write(u.reg_read(reg(10)),data);u.reg_write(reg(10),len(data))
            u.reg_write(UC_RISCV_REG_PC,u.reg_read(reg(1)));return
        group=h&0xe003
        if group in (0x2000,0xa000):
            rd,rs=8+((h>>2)&7),8+((h>>7)&7);off=((h>>12)&1)|(((h>>5)&3)<<1)|(((h>>10)&3)<<3)
            at=(u.reg_read(reg(rs))+off)&0xffffffff
            if group==0x2000:u.reg_write(reg(rd),u.mem_read(at,1)[0])
            else:u.mem_write(at,bytes([u.reg_read(reg(rd))&255]))
            u.reg_write(UC_RISCV_REG_PC,pc+2)
        elif word&0xfe00707f in (0x20004033,0x48005033,0x08004033,0x0a004033,0x0a005033,0x0a006033,0x0a007033):
            rd,rs1,rs2=(word>>7)&31,(word>>15)&31,(word>>20)&31
            x,y=u.reg_read(reg(rs1)),u.reg_read(reg(rs2))
            op=word&0xfe00707f
            if op==0x20004033:v=((x<<2)+y)&0xffffffff
            elif op==0x48005033:v=(x>>(y&31))&1
            elif op==0x08004033:v=(x&65535)|((y&65535)<<16)
            else:
                sx=x-2**32 if x&2**31 else x;sy=y-2**32 if y&2**31 else y
                v=(min(sx,sy) if op==0x0a004033 else min(x,y) if op==0x0a005033 else max(sx,sy) if op==0x0a006033 else max(x,y))&0xffffffff
            u.reg_write(reg(rd),v);u.reg_write(UC_RISCV_REG_PC,pc+4)
    u.hook_add(UC_HOOK_CODE,hook)
    def call(entry):
        u.reg_write(reg(2),0x2001fff0);u.reg_write(reg(1),0x1000);trace.clear()
        u.emu_start(entry,0x1000,timeout=1_000_000,count=250000)
    u.emu_start(0x126b4,0x200001c2,timeout=5_000_000,count=2_000_000)
    for off,v in [(0x3c0,1),(-0x680,1),(-0x69c,0xffffffff)]:u.mem_write(gp+off,struct.pack("<I",v))
    call(0x20006e66)
    stored=bytes(u.mem_read(gp-0xf8,4))
    assert stored==ack[3:7] and not rx
    q=bytes.fromhex("bee40a840400003402ed");u.mem_write(0x20014000,q);u.reg_write(reg(10),0x20014000)
    error=None
    try:call(0x274b0)
    except Exception as e:error=str(e)
    ram=bytes(u.mem_read(0x20000000,0x20000));pat=bytes.fromhex("bee40e8404")
    responses=[];i=0
    while True:
        i=ram.find(pat,i)
        if i<0:break
        responses.append(dict(addr=hex(0x20000000+i),frame=ram[i:i+14].hex()));i+=1
    expected=(bytes.fromhex("bee40e84040000")+ack[3:7]+bytes.fromhex("5703ed")).hex()
    wrapped=any(x["frame"]==expected for x in responses)
    if model_copy:assert wrapped,"Host query did not build expected response"
    return dict(ips_uart_ack=ack.hex(),main_ack_stored=stored.hex(),collector_received=True,expected_host_frame=expected,host_frame_built=wrapped,
                host_response_candidates=responses,copy_boundary_modeled=model_copy,unsupported_boundary=unsupported,error=error,last_trace=list(map(hex,trace)))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--stock",type=Path,required=True);a=p.parse_args();data=a.stock.read_bytes()
    assert hashlib.sha256(data).hexdigest()==SHA
    cases=[bytes.fromhex(x) for x in ("be1a080da7524ded","be1a080d003412ed","be1a080dd03412ed")]
    print(json.dumps(dict(stock_sha256=SHA,physical_hid=False,strict_results=[test(data,b) for b in cases],modeled_copy_results=[test(data,b,True) for b in cases]),indent=2))
