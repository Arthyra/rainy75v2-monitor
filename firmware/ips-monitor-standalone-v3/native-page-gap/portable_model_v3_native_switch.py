"""Read-only offline model of exact stock and installed V3 native UI paths.
Never generates a firmware file or opens HID. Native hardware/FS/flash calls stubbed.
"""
from pathlib import Path
import sys,hashlib,struct,json
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
import argparse
parser=argparse.ArgumentParser()
parser.add_argument("--stock", required=True, type=Path)
parser.add_argument("--historical-elf", required=True, type=Path)
parser.add_argument("--historical-model-dir", required=True, type=Path)
parser.add_argument("--candidate-elf", type=Path)
parser.add_argument("--candidate-model-dir", type=Path)
args=parser.parse_args()
sys.path.insert(0,str(args.historical_model_dir))
from test_v3_model import build,body,SITES
stock=args.stock.read_bytes()
image,manifest,syms=build(stock,args.historical_elf.read_bytes())
assert manifest['model_sha256']=="b28ad79531d923fd061be4c126be69ba73e9f16483d6d008711436da93476094"
STATE=0x2003eda0;PACKET=0x20010000;STOP=0x08000100;SP=0x2005e000
def run(rom,v3=False,patched_gap=False):
    u=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x08000000,0x100000),(0x20000000,0x60000),(0x40000000,0x40000)):u.mem_map(a,n)
    u.mem_write(0x08004000,rom);u.mem_write(0x40004c00,(0x40).to_bytes(4,'little'))
    ctx={'now':1000,'selected':[],'pwm':[],'persisted':[],'acks':[],'draws':0}
    def put(a,v,n=1):u.mem_write(a,int(v).to_bytes(n,'little'))
    def rd(a,n=1):return int.from_bytes(u.mem_read(a,n),'little')
    def stub(cpu,addr,size,_):
        a=u.reg_read(UC_ARM_REG_R0)
        v=0
        if addr==0x0803a2ba:v=ctx['now']
        elif addr==0x0803a2c2:v=(ctx['now']-a)&0xffffffff
        elif addr==0x0805a8f4:
            ctx['selected'].append(a);put(STATE+0x12,a)
        elif addr==0x0805b7f4:ctx['pwm'].append((a,u.reg_read(UC_ARM_REG_R1),u.reg_read(UC_ARM_REG_R2)))
        elif addr==0x0805ae5c:ctx['persisted'].append((rd(STATE+0xc),rd(STATE+0xd)))
        elif addr==0x0805d6f2:ctx['draws']+=1
        u.reg_write(UC_ARM_REG_R0,v);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    for a in (0x0803a2ba,0x0803a2c2,0x0805a8f4,0x0805b7f4,0x0805ae5c,0x0805b606,0x0807a600,0x0805b244,0x0805d6f2):
        u.hook_add(UC_HOOK_CODE,stub,begin=a,end=a)
    def wr(cpu,access,at,size,val,_):
        ctx['acks'].append(val&255)
    u.hook_add(UC_HOOK_MEM_WRITE,wr,begin=0x40004c04,end=0x40004c04)
    def call(addr,*args,site=False):
        stop=addr+4 if site else STOP
        for reg,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),args):u.reg_write(reg,v)
        u.reg_write(UC_ARM_REG_SP,SP);u.reg_write(UC_ARM_REG_LR,stop|1)
        u.emu_start(addr|1,stop,count=6000000)
        assert u.reg_read(UC_ARM_REG_PC)&~1==stop,(hex(addr),hex(u.reg_read(UC_ARM_REG_PC)))
    def native(data):
        u.mem_write(PACKET,bytes(data));call(0x0805b400,PACKET,len(data))
    def req(i,payload=b''):
        b=bytes((0xbe,0x1a,11+len(payload),13,31,i&255,i>>8,0))+payload
        b+=struct.pack('<H',sum(b[3:])&65535)+b'\xed'
        ctx['acks']=[];u.mem_write(PACKET,b);call(SITES['ips'][0],PACKET,len(b),site=True)
        r=bytes(ctx['acks']);assert len(r)==8,r
        return r[4],int.from_bytes(r[5:7],'little')
    if v3:call(SITES['start'][0],site=True)
    put(STATE+0xc,20);put(STATE+0xd,1);put(STATE+0x12,1);put(STATE+0x16,20)
    # native relative decrement to zero then relative increment, unchanged
    # original dispatcher + brightness setter, PWM callback stubbed.
    native([0xbe,0x16,6,2,0,0xed])
    assert rd(STATE+0xc)==0 and rd(STATE+0x16)==0
    native([0xbe,0x16,6,1,0,0xed])
    assert rd(STATE+0xc)==20 and rd(STATE+0x16)==20
    result={'brightness':(rd(STATE+0xc),ctx['pwm'][:])}
    if v3:
        assert req(4,struct.pack('<I',0x89abcdef))==(0xa8,0x4d54)
        assert req(1,body(1,0))==(0,1)
        call(SITES['image'][0],site=True)
        assert req(5)==(0xe1,1)
    # Native previous mode from current page1 -> page0 (blank root).
    native([0xbe,0x17,6,2,0,0xed])
    assert rd(STATE+0xd)==0 and rd(STATE+0x13)==1
    if patched_gap:
        # The BE17 command itself (before 55ms native fade) stops the next
        # monitor transfer; actual stock selector still executes later.
        assert req(5)==(0xe3,0)
        before=ctx["draws"]
        call(SITES["image"][0],site=True)
        assert ctx["draws"]==before
    ctx['now']+=56
    call(0x0805b030)
    assert ctx['selected'][-1]==0
    assert rd(STATE+0x13)==2
    if v3:
        result['monitor_status_after_native_previous']=req(5)
        assert result['monitor_status_after_native_previous']==((0xe3,0) if patched_gap else (0xe1,1))
    # Native next from requested page0 -> cloud page1.
    native([0xbe,0x17,6,1,0,0xed])
    assert rd(STATE+0xd)==1 and rd(STATE+0x13)==1
    ctx['now']+=56
    call(0x0805b030)
    assert ctx['selected'][-1]==1
    if v3:
        result['monitor_status_after_native_next']=req(5)
        assert result['monitor_status_after_native_next']==((0xe3,0) if patched_gap else (0xe1,1))
    ctx['now']+=2100
    call(0x0805b030)
    assert ctx['persisted'][-1]==(20,1)
    result.update(selected=ctx['selected'],persist_callback_arguments=ctx['persisted'])
    return result
a=run(stock);b=run(image,True)
assert a['brightness']==b['brightness']
assert a['selected']==b['selected']==[0,1]
import importlib.util
folder=Path(__file__).resolve().parent
candidate=args.candidate_elf
report={'exact_model':manifest,'stock':a,'v3':b,
 'limitation':'Original dispatcher, brightness setter, fade worker run; actual PWM, native selector drawing and flash writes stubbed. No physical keymap/keyboard.'}
if candidate is not None:
    spec=importlib.util.spec_from_file_location("v3_candidate",args.candidate_model_dir/"test_v3_model.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    fixed,meta,nsyms=mod.build(stock,candidate.read_bytes())
    c=run(fixed,True,True)
    assert c["brightness"]==a["brightness"] and c["selected"]==a["selected"]
    assert c["persist_callback_arguments"]==a["persist_callback_arguments"]
    standard=mod.test(fixed,nsyms)
    standard["actual_native_frames_equal"]=mod.compare_actual_native(stock,fixed)
    report.update(candidate=meta,patched_v3=c,existing_model_regression=standard)
print(json.dumps(report,indent=2))
