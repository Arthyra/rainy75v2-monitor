"""Read-only, offline Rainy75 V2 main-controller forwarding model.

No USB/HID code, no flash image output, no device operations. The WCH
compressed byte instruction and shift-add model are based on the community
MIT-licensed test_main_model.py brain of rainy75v2-tft at revision
7db1f7362571c4c79214d73d11b5dbff317eeb5d. The test harness below uses
unmodified original stock firmware, supplied independently by WOBHub.
"""
from pathlib import Path
import collections
import hashlib
import json
import struct

from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV32, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.riscv_const import UC_RISCV_REG_X0, UC_RISCV_REG_PC

ROOT = Path(__file__).resolve().parent
PROFILES = {
    "071": dict(sha="c9ecade81300d083e3a067498e67401dd323668b76c26450ad23f758394ccbd4",
        reset=0x12048, dispatch=0x2643c, handler=0x2159a, tick=0x20005156,
        worker=0x200072c2, buffer=0x20017ecc, gp=0x20011940,
        screen=0x25c, gate=-0x68c, pending=-0x140),
    "089": dict(sha="15fa7d4e7e54bd989150b8520ec43a73c3fd92bd2ce337c80c4927abecd3bb05",
        reset=0x126b4, dispatch=0x274b0, handler=0x22aa2, tick=0x200060fe,
        worker=0x20006dbe, buffer=0x200164fc, gp=0x200120b0,
        screen=0x3c0, gate=-0x680, pending=-0x100),
}
def reg(n): return UC_RISCV_REG_X0 + n

def run(blob, p, op, payload, *, screen=1, legacy_sub=None, legacy_sequence=0):
    cpu=Uc(UC_ARCH_RISCV, UC_MODE_RISCV32)
    for base,size in ((0,0x90000),(0x20000000,0x20000),(0x40000000,0x100000),(0xe000e000,0x1000)):
        cpu.mem_map(base,size)
    cpu.mem_write(0,b"\xff"*0x90000)
    cpu.mem_write(0x2000,blob)
    cpu.mem_write(0x7f024,struct.pack("<I",9))
    uart=[];entered=[];trace=collections.deque(maxlen=30)
    def peripheral(at,v):
        if at != 0x40003008:
            raise AssertionError(f"Unexpected modeled peripheral write: {at:#x}")
        uart.append(v&255)
    def code(u,pc,size,_):
        trace.append(pc)
        word=int.from_bytes(u.mem_read(pc,4),"little")
        half=word&0xffff
        # Same narrow hardware boundaries as the public community model:
        # skip physical clock initialization and provide a stable tick value.
        if pc in (0x200000a2,p["tick"]):
            if pc==p["tick"]:u.reg_write(reg(10),123456)
            u.reg_write(UC_RISCV_REG_PC,u.reg_read(reg(1)));return
        if pc==p["handler"]:entered.append(u.reg_read(reg(11)))
        group=half&0xe003
        if group in (0x2000,0xa000):
            rd,rs=8+((half>>2)&7),8+((half>>7)&7)
            offset=((half>>12)&1)|(((half>>5)&3)<<1)|(((half>>10)&3)<<3)
            addr=(u.reg_read(reg(rs))+offset)&0xffffffff
            if group==0x2000:
                u.reg_write(reg(rd),u.mem_read(addr,1)[0])
            else:
                value=u.reg_read(reg(rd))&255
                u.mem_write(addr,bytes([value]))
                if 0x40000000<=addr<0x60000000:peripheral(addr,value)
            u.reg_write(UC_RISCV_REG_PC,pc+2)
        elif word&0xfe00707f==0x20004033:
            rd,rs1,rs2=(word>>7)&31,(word>>15)&31,(word>>20)&31
            u.reg_write(reg(rd),((u.reg_read(reg(rs1))<<2)+u.reg_read(reg(rs2)))&0xffffffff)
            u.reg_write(UC_RISCV_REG_PC,pc+4)
    def write(u,access,addr,size,val,_):peripheral(addr,val)
    cpu.hook_add(UC_HOOK_CODE,code)
    cpu.hook_add(UC_HOOK_MEM_WRITE,write,begin=0x40000000,end=0x400fffff)
    def call(entry):
        cpu.reg_write(reg(2),0x2001fff0)
        cpu.reg_write(reg(1),0x1000)
        cpu.emu_start(entry,0x1000,timeout=1_000_000,count=250000)
        assert cpu.reg_read(UC_RISCV_REG_PC)==0x1000
    cpu.emu_start(p["reset"],0x200001c2,timeout=5_000_000,count=2_000_000)
    assert cpu.reg_read(UC_RISCV_REG_PC)==0x200001c2 and cpu.reg_read(reg(3))==p["gp"]
    # The legacy storage option is only used by offline synthetic routing tests.
    if legacy_sub is None:
        frame=bytes([0xbe,0x1a,11+len(payload),13,op,0,0,0])+payload
    else:
        assert legacy_sub in (1,2,3,4,10,11) and 0 <= legacy_sequence <= 65535
        frame=bytes([0xbe,0x1a,11+len(payload),legacy_sub,legacy_sequence&255,legacy_sequence>>8,0,0])+payload
    frame+=struct.pack("<H",sum(frame[3:]))+b"\xed"
    cpu.mem_write(0x20014000,frame)
    cpu.reg_write(reg(10),0x20014000)
    cpu.mem_write(p["gp"]+p["screen"],struct.pack("<I",screen))
    call(p["dispatch"])
    queued=bytes(cpu.mem_read(p["buffer"],len(frame)))==frame
    pending=int.from_bytes(cpu.mem_read(p["gp"]+p["pending"],4),"little")
    cpu.mem_write(p["gp"]+p["gate"],struct.pack("<I",1))
    call(p["worker"])
    equal=bytes(uart)==frame
    assert entered==[len(frame)] and queued and pending==1
    assert (equal if screen else len(uart)==0)
    return dict(op=op,payload_length=len(payload),screen=bool(screen),frame_length=len(frame),
                handler_reached=True,queue_byte_identical=queued,pending=pending,
                simulated_uart_length=len(uart),simulated_uart_byte_identical=equal)

def main():
    outcomes={}
    for ver,p in PROFILES.items():
        blob=(ROOT/f"stock{ver}.bin").read_bytes()
        assert hashlib.sha256(blob).hexdigest()==p["sha"]
        cases=[(0,b""),(11,b""),(24,b""),(28,b"\x12"*8),
               (30,bytes([50,0,0,0,0,1])),(31,bytes(range(32))),
               (31,bytes(range(64)))]
        rows=[]
        for op,payload in cases:
            rows.append(run(blob,p,op,payload))
        rows.append(run(blob,p,31,b"dry-run",screen=0))
        outcomes[ver]=dict(sha=p["sha"],rows=rows)
    print(json.dumps(dict(physical_hid=False,original_firmware_unmodified=True,
        conditions="Model reset and actual stock dispatcher/queue/worker; hardware boot clock init/tick and WCH-specific instructions modeled; configured screen present/UART gate set explicitly. Unknown op payloads are synthetic routing probes, not assigned commands; no IPS reply/firmware implementation or real timing tested.",
        results=outcomes),indent=2))
if __name__=="__main__":main()
