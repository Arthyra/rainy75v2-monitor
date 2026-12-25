"""Offline synthetic stock asset write planner, no transport or packet output.
Wire facts independently modeled from Toooooooday ca064806 web/cat-install.mjs
writeAsset / web/hid.mjs stock. MIT original source, see linked documentation.
No production authorization mechanism or device backend exists here.
"""
from dataclasses import dataclass
from hashlib import sha256

CHUNK=232
CAT_NAME="CAT     BIN"
S1_NAME="S1      GIF"
CAT_PIN=(626800,"4bc0bd4e6cb2fbecc1a9d79045584a478fc37d0c7caddfc9bbb0bce63f403831")
S1_PIN=(12164,"76c7fb67f6af1c5c775d5eca1a5977e24c72fce99a13f4c97a813d172c6b6f95")
def crc16(data):
 c=0xffff
 for byte in data:
  c^=byte<<8
  for _ in range(8):c=((c<<1)^(0x1021 if c&0x8000 else 0))&0xffff
 return c
@dataclass(frozen=True)
class FilePlan:
 fat_83_name:str
 bytes:int
 chunks:int
 final_chunk_bytes:int
 crc16:int
 sha256:str

def _plan(name,data):
 if name not in (CAT_NAME,S1_NAME) or not data:raise ValueError("Invalid fixed asset")
 count=(len(data)+CHUNK-1)//CHUNK
 if count>65536:raise ValueError("Sequence range")
 return FilePlan(name,len(data),count,len(data)-(count-1)*CHUNK,crc16(data),sha256(data).hexdigest())
def exact_plan(cat,s1):
 if (len(cat),sha256(cat).hexdigest())!=CAT_PIN or (len(s1),sha256(s1).hexdigest())!=S1_PIN:
  raise ValueError("Exact private asset pins required")
 return (_plan(CAT_NAME,cat),_plan(S1_NAME,s1))
@dataclass(frozen=True)
class SyntheticEvidence:
 # This dataclass is *not* a real device permit, never used for hardware.
 model_only:bool=False
 target_matches:bool=False
 candidate_verified:bool=False
 owner_pause_completed:bool=False
 owner_idle:bool=False
 files_closed:bool=False
 storage_approved:bool=False
 backups_available:bool=False
 enough_space:bool=False
 expected_ack_semantics:bool=False
class MockFailure(RuntimeError):pass
class MockStorage:
 """Pure mock. Commit/abort here are hypothetical, not claims of stock FAT atomicity."""
 def __init__(self,evidence,fail_at=None,fail_kind="timeout"):
  if not isinstance(evidence,SyntheticEvidence) or not all(vars(evidence).values()):
   raise PermissionError("Model blocked: every synthetic proof required")
  self.fail_at=fail_at;self.fail_kind=fail_kind;self.events=[];self.stored={};self.stopped=False
 def event(self,phase,name,sequence=None,length=None):
  if self.stopped:raise MockFailure("Transport stopped")
  self.events.append((phase,name,sequence,length))
  if self.fail_at==len(self.events):
   self.stopped=True;raise MockFailure(self.fail_kind)
 def run(self,assets):
  # Prevalidate both known fixed names and bytes before any mock step.
  pairs=list(assets)
  if [p.fat_83_name for p,data in pairs]!=[CAT_NAME,S1_NAME]:raise ValueError("Fixed order only")
  for p,data in pairs:
   if p!=_plan(p.fat_83_name,data):raise ValueError("Plan/input mismatch")
  for p,data in pairs:
   self.event("verified_owner_idle",p.fat_83_name)
   self.event("begin",p.fat_83_name,length=p.bytes)
   received=bytearray()
   for seq,off in enumerate(range(0,p.bytes,CHUNK)):
    part=data[off:off+CHUNK];self.event("data",p.fat_83_name,seq,len(part));received.extend(part)
   if len(received)!=p.bytes or crc16(received)!=p.crc16:raise MockFailure("Verification failed")
   self.event("end",p.fat_83_name,length=p.bytes)
   self.event("list_verified",p.fat_83_name,length=p.bytes)
   self.stored[p.fat_83_name]=bytes(received)
  return tuple(self.events)
def activate_actual(*args,**kwargs):
 raise PermissionError("No live storage path. V4 lacks reviewed owner-pause capability/actual approval.")
