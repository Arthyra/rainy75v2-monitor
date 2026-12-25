"""4D57 + BE17 fixed CAT/S1 installer: in-memory fake only, no hardware adapter.
SPDX-License-Identifier: MIT
Factual legacy format: pinned Toooooooday ca064806 web/cat-install.mjs,
web/hid.mjs; stock 0.89 E4 cached reply and exact 0.02 dispatcher model.
Synthetic correlation tokens used here are NOT available in real E4 packets.
"""
from dataclasses import dataclass,asdict,replace
from hashlib import sha256
from pathlib import Path
import argparse,json,struct,re,zlib
from collections import Counter

MODEL_SHA="8319a9dd5b21f4c91d27ed6d8c7bc13a1c2558a9f83bf83e33ac2890fe0e54d9"
STOCK_SHA="32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41"
MAIN_SHA="15fa7d4e7e54bd989150b8520ec43a73c3fd92bd2ce337c80c4927abecd3bb05"
V3_SHA="b28ad79531d923fd061be4c126be69ba73e9f16483d6d008711436da93476094"
PINNED=(("CAT.BIN",b"CAT     BIN",626800,"4bc0bd4e6cb2fbecc1a9d79045584a478fc37d0c7caddfc9bbb0bce63f403831",37487,0x9148de6a),
        ("S1.GIF",b"S1      GIF",12164,"76c7fb67f6af1c5c775d5eca1a5977e24c72fce99a13f4c97a813d172c6b6f95",18715,0x3eabce1b))
CHUNK=232;CAP=0x4d57;IDLE,PAUSING,READY,WRITING,VERIFY,COMPLETE,FAILED,ABORTED=range(8)
SIM="synthetic-model-only";TTL=900.;PER_REQUEST=8.;MAX_POLLS=32
class InstallError(RuntimeError):pass
class Uncertain(InstallError):pass
class Rejected(InstallError):pass
def require(value,message):
    if not value:raise InstallError(message)
def digest(b):return sha256(b).hexdigest()
def hash_ok(v):return isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) is not None
def crc16(b):
    c=0xffff
    for x in b:
        c^=x<<8
        for _ in range(8):c=((c<<1)^(0x1021 if c&0x8000 else 0))&65535
    return c
@dataclass(frozen=True)
class Asset:
    name:str; wire_name:bytes; data:bytes; sha:str; crc:int; crc32:int
    @property
    def size(self):return len(self.data)
def _assets(cat,s1,exact=True):
    out=[]
    for pin,data in zip(PINNED,(cat,s1)):
        n,w,size,h,c,c32=pin
        require(type(data) is bytes and 0<len(data)<=size,"invalid immutable input")
        actual=(len(data),digest(data),crc16(data),zlib.crc32(data))
        if exact:require(actual==(size,h,c,c32),"exact private asset pin mismatch: "+n)
        out.append(Asset(n,w,data,actual[1],actual[2],actual[3]))
    return tuple(out)
def exact_assets(cat,s1):return _assets(cat,s1)
def synthetic_assets(cat,s1):return _assets(cat,s1,False)
@dataclass(frozen=True)
class Identity:
    path:str;serial:str;generation:int;vid:int=0x36b0;pid:int=0x3075;usage_page:int=0xff60;usage:int=0x61;report_id:int=0;report_payload:int=256
    def valid(self):
        return self.path.startswith("FAKE/") and bool(self.serial) and self.generation>0 and (self.vid,self.pid,self.usage_page,self.usage,self.report_id,self.report_payload)==(0x36b0,0x3075,0xff60,0x61,0,256)
@dataclass(frozen=True)
class Provenance:
    provider:str;identity:Identity;receipt_id:str;issued:float;expires:float
    installed_sha:str;stock_sha:str;main_sha:str;rollback_sha:str
    flash_kib:int;family:int;main_version:str;receiver_version:str
    full_expected_byte_verify:bool;normal_reenumeration:bool;ips_only:bool
    recovery_verified:bool
@dataclass(frozen=True)
class Backup:
    name:str;present:bool;size:int;sha:str;verified:bool
@dataclass(frozen=True)
class Permit:
    provider:str;receipt:Provenance;approval_id:str;issued:float;expires:float
    asset_hashes:tuple;backups:tuple;free_bytes:int;space_checked:bool
    exact_pair_approved:bool;exclusive_owner_approved:bool;abort_approved:bool
    exact_inputs:bool
def fake_permit(target,assets,now=0.,*,exact=False,identifier="test-approval",previous=None,free_bytes=2_000_000,abort=False,candidate_sha=MODEL_SHA):
    """Synthetic fixture only. Not a device authorization."""
    previous=previous or {}
    backups=tuple(Backup(a.name,a.name in previous,len(previous.get(a.name,b"")),digest(previous[a.name]) if a.name in previous else "",True) for a in assets)
    receipt=Provenance(SIM,target,"fake-receipt/"+identifier,now,now+TTL,candidate_sha,STOCK_SHA,MAIN_SHA,V3_SHA,1024,13,"0.89","0.67",True,True,True,True)
    return Permit(SIM,receipt,identifier,now,now+TTL,tuple(a.sha for a in assets),backups,free_bytes,True,True,True,abort,exact)
def _frame(sub,seq,payload=b"",op=None):
    # Only private fake packet representations; cannot output to a device.
    if op is not None:
        require(sub==13 and op==31 and seq in (0,7,8,9,10) and not payload,"unsupported control")
        body=bytes((sub,op,seq&255,seq>>8,0))
    else:
        require(sub in (1,2,3,4,10,11) and 0<=seq<=65535,"unsupported legacy opcode")
        body=bytes((sub,seq&255,seq>>8,0,0))+payload
    n=6+len(body);require(n<=243,"oversize")
    return bytes((0xbe,0x1a,n))+body+struct.pack("<H",sum(body)&65535)+b"\xed"
def _ack(sub,status,value,legacy=True):
    b=bytes((0xbe,0xe4,14,0x84,4,0,0,sub,status,value&255,value>>8))
    return b+struct.pack("<H",0x0357 if legacy else sum(b)&65535)+b"\xed"+bytes(242)
def _parse_ack(raw):
    if type(raw) is not bytes or len(raw)!=256 or any(raw[14:]) or raw[:7]!=bytes((0xbe,0xe4,14,0x84,4,0,0)) or raw[13]!=0xed:
        raise Uncertain("malformed E4 report")
    c=struct.unpack_from("<H",raw,11)[0]
    if c not in (sum(raw[:11])&65535,0x0357):raise Uncertain("E4 checksum mismatch")
    return raw[7],raw[8],int.from_bytes(raw[9:11],"little")
@dataclass(frozen=True)
class FakeReply:
    token:int;generation:int;received_at:float;raw:bytes
class FakeLink:
    """No actual transport. Strict exact class required; no duck-typed backend."""
    used_approvals=set()
    def __init__(self,identity,assets,*,previous=None,cap=CAP,owner=0,free_bytes=2_000_000,fail_at=None,failure=None):
        self.identities=[identity];self.asset=assets;self.cap=cap;self.owner=owner;self.free_bytes=free_bytes
        self.files=dict(previous or {});self.state=IDLE;self.file=0;self.seq=0;self.tx=None;self.last=0.;self.clock=0.
        self.events=[];self.requests=0;self.polls=0;self.token=0;self.pending=None;self.fail_at=fail_at;self.failure=failure
        self.consumed=set();self.listing=b"";self.last_reply=None;self.cache_sent=False
    def enumerate(self):return tuple(self.identities)
    def _reply(self,sub,status,value):return _ack(sub,status,value)
    def _control(self,op):
        if op==0:return self._reply(13,0xa7,self.cap)
        if op==7:return self._reply(13,0xef,4 if self.state else self.owner)
        if op==8:
            if self.state or self.owner:return self._reply(13,2,8)
            self.state=PAUSING;self.file=0;return self._reply(13,0,8)
        if op==9:
            if self.state==PAUSING:self.state=READY
            elif self.state==VERIFY:
                a=self.asset[self.file]
                if self.files.get(a.name)==a.data:self.file+=1;self.state=COMPLETE if self.file==2 else READY
                else:self.state=FAILED
            return self._reply(13,0xf0+self.state,self.file)
        if op==10 and self.state==COMPLETE:
            self.state=IDLE;return self._reply(13,1,10)
        return self._reply(13,2,op)
    def _stock(self,sub,seq,payload):
        if sub==10 and self.state==COMPLETE:
            self.listing="".join(f"{n} {len(b)}\n" for n,b in sorted(self.files.items())).encode("ascii")
            return self._reply(10,0,len(self.listing)|(len(self.files)<<8))
        if sub==11 and self.state==COMPLETE:
            v=int.from_bytes(self.listing[seq:seq+2].ljust(2,b"\0"),"little")
            return self._reply(11,0,v)
        if sub==4 and self.state in (WRITING,FAILED):
            self.tx=None;self.state=ABORTED;return self._reply(4,0,0)
        if self.file>=2:return self._reply(sub,5,seq)
        a=self.asset[self.file]
        if sub==1 and self.state==READY and payload==a.wire_name+struct.pack("<IH",a.size,a.crc):
            self.state=WRITING;self.seq=0;self.tx=bytearray();return self._reply(1,0,min(self.free_bytes//1024,65535))
        if sub==2 and self.state==WRITING and seq==self.seq and payload==a.data[seq*CHUNK:(seq+1)*CHUNK]:
            self.tx.extend(payload);self.seq+=1;return self._reply(2,0,seq)
        if sub==3 and self.state==WRITING and bytes(self.tx)==a.data and payload==struct.pack("<H",a.crc):
            self.files[a.name]=bytes(self.tx);self.tx=None;self.state=VERIFY
            return self._reply(3,0,min(a.size,65535))
        self.state=FAILED;return self._reply(sub,5,seq)
    def submit(self,frame):
        require(self.pending is None,"more than one outstanding request")
        self.requests+=1;self.token+=1;self.last=self.clock
        n=frame[2];require(len(frame)==n and frame[:2]==b"\xbe\x1a" and frame[-1]==0xed and sum(frame[3:-3])&65535==int.from_bytes(frame[-3:-1],"little"),"fake frame malformed")
        sub=frame[3];seq=int.from_bytes(frame[4:6],"little");payload=frame[8:-3]
        self.events.append((sub,frame[5] if sub==13 else seq,len(payload)))
        if self.fail_at==self.requests and self.failure=="reject":
            self.state=FAILED;raw=self._reply(sub,5,seq)
        else:
            raw=self._control(frame[5]) if sub==13 else self._stock(sub,seq,payload)
        fault=self.failure if self.fail_at==self.requests else None
        if fault=="wrong-seq":raw=self._reply(sub,0,(seq+1)&65535)
        elif fault=="bad-checksum":raw=raw[:11]+b"\x99\x99"+raw[13:]
        elif fault=="bad-list":raw=self._reply(10,0,0)
        elif fault=="replace-status" and sub==1:raw=self._reply(1,6,min(self.free_bytes//1024,65535))
        elif fault=="bad-padding":raw=raw[:-1]+b"\x01"
        elif fault=="corrupt-file" and sub==3:self.files[self.asset[self.file].name]=b"broken"
        elif fault=="wrong-device":self.identities=[replace(self.identities[0],generation=2)]
        token=self.token-1 if fault=="stale" else self.token
        when=self.clock-1. if fault=="stale-time" else self.clock+.05
        self.pending=(FakeReply(token,self.identities[0].generation,when,raw),fault);self.cache_sent=False
        return self.token
    def poll(self):
        self.polls+=1;self.clock+=.05
        if self.pending is None:return None
        r,fault=self.pending
        if fault=="timeout":return None
        if fault=="cache-delay" and not self.cache_sent and self.last_reply is not None:
            self.cache_sent=True;return self.last_reply
        self.pending=None;self.last_reply=r;return r
    def read_space(self):return self.free_bytes
class Installer:
    def __init__(self,link,permit,assets):
        if type(link) is not FakeLink or type(permit) is not Permit:raise PermissionError("exact in-memory fake only")
        self.link=link;self.permit=permit;self.assets=assets;self.uncertain=False;self.rejected=False;self.finished=False;self.started=False;self.abort_used=False
        self.trace=[];self.last_token=0;self.last_reply=None
    def _identity(self):
        # Extra matching or wrong identity blocks even before fake command.
        candidates=[i for i in self.link.enumerate() if (i.vid,i.pid)==(0x36b0,0x3075)]
        require(len(candidates)==1 and candidates[0].valid() and candidates[0]==self.permit.receipt.identity,"target identity/re-enumeration mismatch")
        return candidates[0]
    def _time(self):
        p=self.permit;r=p.receipt;t=self.link.clock
        require(0<=t-p.issued<=TTL and p.issued<=t<p.expires<=p.issued+TTL and 0<=t-r.issued<=TTL and r.issued<=t<r.expires<=r.issued+TTL,"stale approval/receipt or deadline")
    def _authorize(self,*,candidate_sha=MODEL_SHA):
        p=self.permit;r=p.receipt;self._identity();self._time()
        require(p.provider==r.provider==SIM and p.approval_id and r.receipt_id and (p.approval_id not in self.link.consumed) and ("receipt:"+r.receipt_id not in self.link.consumed) and p.approval_id not in FakeLink.used_approvals and ("receipt:"+r.receipt_id not in FakeLink.used_approvals),"wrong provider or stale/replayed permit")
        require((r.installed_sha,r.stock_sha,r.main_sha,r.rollback_sha)==(candidate_sha,STOCK_SHA,MAIN_SHA,V3_SHA),"candidate/recovery provenance mismatch")
        require((r.flash_kib,r.family,r.main_version,r.receiver_version)==(1024,13,"0.89","0.67") and all((r.full_expected_byte_verify,r.normal_reenumeration,r.ips_only,r.recovery_verified)),"model hardware or recovery proof missing")
        require(type(self.assets) is tuple and len(self.assets)==2 and all(type(a) is Asset for a in self.assets),"fixed asset pair required")
        checked=_assets(*(a.data for a in self.assets),exact=p.exact_inputs)
        require(checked==self.assets==self.link.asset and p.asset_hashes==tuple(a.sha for a in checked),"asset approval/hash mismatch")
        require(all((p.exact_pair_approved,p.exclusive_owner_approved,p.space_checked)),"specific approval or space proof missing")
        require(type(p.backups) is tuple and len(p.backups)==2 and all(type(b) is Backup and b.verified for b in p.backups),"backup proof missing")
        for a,b in zip(self.assets,p.backups):
            require(b.name==a.name,"backup identity mismatch")
            if b.present:require(b.size>0 and hash_ok(b.sha),"backup digest/size missing")
            else:require(b.size==0 and b.sha=="","absence proof invalid")
            # Fake authority can check modeled current storage; real prior user-media backup must never be inferred.
            current=self.link.files.get(a.name)
            require((current is not None)==b.present and (current is None or (len(current),digest(current))==(b.size,b.sha)),"prior slot backup mismatch")
        need=sum(a.size for a in self.assets)+4096
        require(type(p.free_bytes) is int and p.free_bytes>=need and p.free_bytes==self.link.read_space(),"insufficient or changed modeled free space")
        self.link.consumed.update((p.approval_id,"receipt:"+r.receipt_id));FakeLink.used_approvals.update((p.approval_id,"receipt:"+r.receipt_id))
    def _request(self,sub,seq=0,payload=b"",*,control=False):
        try:
            self._identity();self._time()
            submitted_at=self.link.clock
            token=self.link.submit(_frame(sub,seq,payload,31 if control else None))
            deadline=self.link.clock+PER_REQUEST
            for _ in range(MAX_POLLS):
                self._identity();self._time()
                if self.link.clock>=deadline:break
                reply=self.link.poll()
                if reply is None:continue
                # Fake-only metadata proves freshness; real main E4 has no
                # request token. No assumption that actual device can do this.
                if reply==self.last_reply and reply.token==self.last_token:
                    # Fake-only prior token + exact old raw bytes prove this
                    # is a cached previous reply. Discard without reissuing.
                    continue
                if reply.token!=token or reply.token<=self.last_token or reply.generation!=self.permit.receipt.identity.generation or not submitted_at<=reply.received_at<=self.link.clock+1e-6:
                    raise Uncertain("stale or wrong-generation response")
                a=_parse_ack(reply.raw);self.last_token=reply.token;self.last_reply=reply
                if a[0]!=sub:raise Uncertain("ACK sub mismatch")
                self.trace.append((sub,seq,a[1],a[2]))
                return a[1:]
            raise Uncertain("matching ACK deadline; no command replay")
        except Exception:
            self.uncertain=True
            raise
    def _ctrl(self,op):return self._request(13,op,control=True)
    def _expect(self,got,want,label):
        if got!=want:self.uncertain=True;raise Uncertain(label+" mismatch")
    def _state(self,allowed,count):
        st,val=self._ctrl(9)
        if st not in tuple(0xf0+x for x in allowed) or val!=count:
            self.uncertain=True;raise Uncertain("unexpected guard status")
        return st-0xf0
    def _stock_ack(self,sub,seq,payload,want_value=None):
        status,value=self._request(sub,seq,payload)
        if sub==2 and value!=seq:
            self.uncertain=True;raise Uncertain("wrong data ACK sequence")
        if status!=0 and not (sub==1 and status==6):
            self.rejected=True;raise Rejected(f"stock sub {sub} refused: {status}")
        if sub==1 and status==6:
            # Upstream permits code6 on replacement. Require actual synthetic backed-up predecessor.
            if not self.permit.backups[self.link.file].present:self.uncertain=True;raise Uncertain("unexpected replacement ACK")
        if want_value is not None and value!=want_value:
            self.uncertain=True;raise Uncertain("stock ACK value mismatch")
    def _listing(self):
        st,h=self._request(10)
        require(st==0,"list header refused")
        length,count=h&255,h>>8;require(0<length<=255 and 2<=count<=20,"invalid list header")
        raw=bytearray()
        for pos in range(0,length,2):
            st,v=self._request(11,pos)
            require(st==0,"list word refused")
            raw+=v.to_bytes(2,"little")
        raw=raw[:length]
        rows={}
        try:
            for row in raw.decode("ascii").strip().splitlines():
                m=re.fullmatch(r"([A-Za-z0-9_.-]+)\s+(\d+)",row)
                require(m is not None and m[1].upper() not in rows,"malformed/duplicate list row")
                rows[m[1].upper()]=int(m[2])
        except UnicodeDecodeError as e:raise Uncertain("list encoding") from e
        require(len(rows)==count and all(rows.get(a.name)==a.size for a in self.assets),"list readback mismatch")
        return rows
    def run(self):
        require(not self.started and not self.finished,"installer not reusable")
        self._authorize();self.started=True
        # Preflight failure before prepare means no storage lock/write.
        self._expect(self._ctrl(0),(0xa7,CAP),"capability")
        self._expect(self._ctrl(7),(0xef,0),"native owner")
        self._state((IDLE,),0)
        self._expect(self._ctrl(8),(0,8),"prepare")
        self._state((READY,),0)
        self._expect(self._ctrl(7),(0xef,4),"storage lock")
        for i,a in enumerate(self.assets):
            self._stock_ack(1,0,a.wire_name+struct.pack("<IH",a.size,a.crc))
            self._state((WRITING,),i)
            for seq,off in enumerate(range(0,a.size,CHUNK)):
                self._stock_ack(2,seq,a.data[off:off+CHUNK],seq)
            self._stock_ack(3,0,struct.pack("<H",a.crc),min(a.size,65535))
            for _ in range(MAX_POLLS):
                st,val=self._ctrl(9)
                if st==(0xf0+(COMPLETE if i==1 else READY)) and val==i+1:break
                if (st,val)!=(0xf0+VERIFY,i):
                    self.uncertain=True;raise Uncertain("on-disk verification not confirmed")
            else:self.uncertain=True;raise Uncertain("readback timeout")
        rows=self._listing()
        self._state((COMPLETE,),2)
        self._expect(self._ctrl(10),(1,10),"release")
        self._state((IDLE,),2);self._expect(self._ctrl(7),(0xef,0),"native released")
        self.finished=True
        return self.summary(rows)
    def qualified_abort(self):
        # NEVER automatic. Only an explicit, preapproved fake recovery step
        # when a definite stock refusal (not a timeout/stale/unknown result)
        # was observed. It does not release/restart.
        require(self.started and self.rejected and not self.uncertain and not self.finished and not self.abort_used and self.permit.abort_approved,"abort not qualified")
        self._identity();self._time()
        st,val=self._ctrl(9)
        require(st in (0xf0+FAILED,0xf0+WRITING) and val in (0,1),"unknown guard state; no abort")
        self._expect(self._ctrl(7),(0xef,4),"storage lock")
        self.abort_used=True
        self._expect(self._request(4),(0,0),"explicit abort")
        self._state((ABORTED,),val)
        return {"model_abort_confirmed":True,"release":False,"external_reviewed_reinitialization_required":True}
    def summary(self,rows):
        counts=Counter(s for s,_,_,_ in self.trace)
        return {"mode":SIM,"physical_activation_allowed":False,"candidate_sha256":MODEL_SHA,
                "exact_private_inputs":self.permit.exact_inputs,"asset_sizes":{a.name:a.size for a in self.assets},
                "asset_sha256":{a.name:a.sha for a in self.assets},"data_chunks":counts[2],
                "commands":len(self.trace),"polls":self.link.polls,"simulated_seconds":round(self.link.clock,3),
                "confirmed_readback_sizes":{a.name:rows[a.name] for a in self.assets},"verified_crc32":{a.name:f"{a.crc32:08x}" for a in self.assets},
                "released":self.finished,"sample_ACK_trace":self.trace[:12]+self.trace[-12:],"FAT_commit_atomicity_proven":False,
                "real_E4_freshness_proven":False,"actual_device_accessed":False}
def activate_actual(*_args,**_kwargs):
    raise PermissionError("Physical installation hard-denied: real provider-bound freshness/FAT/cleanup and operator authorization not implemented")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cat",type=Path);p.add_argument("--marker",type=Path);p.add_argument("--synthetic-fixture",action="store_true")
    a=p.parse_args()
    if a.synthetic_fixture:
        if a.cat or a.marker:p.error("choose synthetic fixture OR exact two local files")
        assets=synthetic_assets(bytes((i%251 for i in range(626800))),bytes((i%239 for i in range(12164))))
        exact=False
    else:
        if not a.cat or not a.marker:p.error("exact local pair required, or --synthetic-fixture")
        require(a.cat.stat().st_size==PINNED[0][2] and a.marker.stat().st_size==PINNED[1][2],"wrong asset length")
        assets=exact_assets(a.cat.read_bytes(),a.marker.read_bytes());exact=True
    ident=Identity("FAKE/normal-0", "synthetic-only",1)
    link=FakeLink(ident,assets);permit=fake_permit(ident,assets,exact=exact)
    print(json.dumps(Installer(link,permit,assets).run(),indent=2))
if __name__=="__main__":main()
