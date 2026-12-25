"""Simulation-only V3 serial request/ACK handling.

Public API accepts exact in-memory mock types and the exact V3 model permit.
No physical adapter, device opening, hardware enable path, or CLI integration.
Public command-line usage remains dry-run/preview only.
"""
from types import MethodType
from collections import deque
import secrets
from rainy75v2_monitor.monitor_transport import MonitorTransportError, E4_QUERY, strict_monitor_ack
from rainy75v2_monitor.monitor_transport_v2_mock import (
    QUEUED, BUSY, FORMAT, DISARMED, PROCESSED_OK, STATUS_ID, build_enter_frame,
)
from rainy75v2_monitor.monitor_transport_v3_mock import (
    CAP_V3, CAP_STATUS, ARMED_ACK, FrameVisibility, NO_FRAME, RENDERING, DMA_COMPLETE, UNARMED,
)
from rainy75v2_monitor.protocol import build_be1a
from rainy75v2_monitor.telemetry import CANDIDATE_OP, OfflineTelemetrySession, build_offline_envelope
from rainy75v2_monitor.monitor_transport import SimulatedReportIO
from rainy75v2_monitor.monitor_transport_v3_mock import SimulatedNativeMonitorV3, V3SimulationPermit

def install_serial_polling(t):
    if (type(t) is not SimulatedNativeMonitorV3 or t.connected or t._lease is not None
        or type(t._io) is not SimulatedReportIO or type(t._permit) is not V3SimulationPermit
        or not t._valid(t._io,t._permit)):
        raise MonitorTransportError("fresh exact simulated V3 transport required")
    for fn in (connect, enter_monitor, send_snapshot, read_visibility, wait_for_frame, exit_monitor):
        setattr(t,fn.__name__,MethodType(fn,t))
    t.protocol_traces=deque(maxlen=128)
    t.last_snapshot_trace=None
    t._last_confirmed_dma=None

def _trace(t,op,seq=None):
    start=t._clock()
    tr={"phase":op,"sequence":seq,"timeout_seconds":t._timeout,"commands":[],"acks":[],
        "e4_queries":0,"raw_reads":0,"result":"started","elapsed_ms":None}
    t.protocol_traces.append(tr)
    return tr,start,start+t._timeout

def _finish(t,tr,start,result):
    tr["elapsed_ms"]=round((t._clock()-start)*1000,2)
    tr["result"]=result

def _pause(t,deadline,seconds=.03):
    t._sleep(min(seconds,max(0.,deadline-t._clock())))

def _read(t,tr,start,deadline,phase,limit=250):
    tr["raw_reads"]+=1
    raw=t._io.read_report(min(limit,t._budget_ms(deadline)))
    t._budget_ms(deadline)
    ack=strict_monitor_ack(raw,allow_legacy_089_checksum=t._permit.allow_legacy_089_checksum)
    if raw is not None or phase=="e4":
        tr["acks"].append({"phase":phase,"elapsed_ms":round((t._clock()-start)*1000,2),
            "status":None if ack is None else ack.status,"value":None if ack is None else ack.value,
            "raw_received":raw is not None})
    return raw,ack

def _drain(t,tr,start,deadline):
    # Raw drain only, no command generated. Old ACKs never authorize the next command.
    for _ in range(32):
        raw,_=_read(t,tr,start,deadline,"drain",limit=12)
        if raw is None:return
    raise MonitorTransportError("raw FIFO did not become quiet; no command replay")

def _command(t,tr,start,deadline,fid,payload=None):
    _drain(t,tr,start,deadline)
    tr["commands"].append({"id":fid,"elapsed_ms":round((t._clock()-start)*1000,2)})
    t._send(payload if payload is not None else build_be1a(CANDIDATE_OP,fid),deadline)

def _wait_ack(t,tr,start,deadline,accept):
    """Consume available raw report first, otherwise one E4 / one received report.
    No new E4 while its raw read is still outstanding. Invalid raw is consumed;
    missing raw waits to deadline rather than increasing the outstanding count.
    """
    while t._clock()<deadline:
        raw,a=_read(t,tr,start,deadline,"pending",limit=12)
        if raw is None:
            tr["e4_queries"]+=1
            t._send(E4_QUERY,deadline)
            while t._clock()<deadline:
                raw,a=_read(t,tr,start,deadline,"e4")
                if raw is not None: break
                _pause(t,deadline)
            if raw is None:break
        if a is not None and accept(a):return a
        _pause(t,deadline)
    raise MonitorTransportError("matching ACK deadline expired; no command replay")

def connect(self):
    self._enter_lock()
    tr,start,d=_trace(self,"capability")
    try:
        if self._capability:
            _finish(self,tr,start,"already connected");return
        if self._clock()<self._retry_after:raise MonitorTransportError("device stale window has not elapsed")
        self._disarm()
        _command(self,tr,start,d,0)
        a=_wait_ack(self,tr,start,d,lambda a:a.status==CAP_STATUS)
        if a.value!=CAP_V3:raise MonitorTransportError("incompatible capability (requires A7/4D54)")
        self._capability=True
        _finish(self,tr,start,"connected")
    except Exception as e:
        self._capability=False
        _finish(self,tr,start,str(e))
        if isinstance(e,MonitorTransportError):raise
        raise MonitorTransportError("V3 capability negotiation failed") from e
    finally:self._lock.release()

def enter_monitor(self):
    self._enter_lock()
    tr,start,d=_trace(self,"enter")
    attempted=False
    try:
        if not self._capability:raise MonitorTransportError("explicit V3 capability negotiation required")
        if self.armed:raise MonitorTransportError("already locally armed")
        self._disarm()
        if self._clock()<self._retry_after:raise MonitorTransportError("device stale window has not elapsed")
        lease=OfflineTelemetrySession.create();lease.sequence=secrets.randbelow(65536)
        attempted=True
        _command(self,tr,start,d,4,build_enter_frame(lease.session))
        a=_wait_ack(self,tr,start,d,lambda a:(a.status==ARMED_ACK and a.value==CAP_V3)
                    or (a.status in (BUSY,FORMAT,DISARMED) and a.value==4))
        if a.status!=ARMED_ACK:
            attempted=False
            raise MonitorTransportError(f"ENTER refused ({a.status:02x})")
        self._lease=lease;self._last_success=self._clock();self._last_confirmed_dma=None
        self._last_processed_sequence=None
        _finish(self,tr,start,"armed")
        return lease.session
    except Exception as e:
        if attempted:self._uncertain()
        _finish(self,tr,start,str(e))
        if isinstance(e,MonitorTransportError):raise
        raise MonitorTransportError("ENTER outcome uncertain") from e
    finally:self._lock.release()

def send_snapshot(self,snapshot):
    self._enter_lock()
    tr,start,d=_trace(self,"snapshot")
    self.last_snapshot_trace=tr
    attempted=disarm=False
    try:
        if not self.armed or self._lease is None:
            self._disarm();raise MonitorTransportError("explicit ENTER required; no telemetry sent")
        sample_ms=int(self._clock()*1000)&0xffffffff
        if self._last_sample_ms is not None and not 0<((sample_ms-self._last_sample_ms)&0xffffffff)<0x80000000:
            raise MonitorTransportError("monotonic sample clock did not advance")
        seq=self._lease.sequence;tr["sequence"]=seq
        frame=build_offline_envelope(self._lease.next_body(snapshot,sample_ms=sample_ms))
        attempted=True
        _command(self,tr,start,d,1,frame)
        a=_wait_ack(self,tr,start,d,lambda a:a.value==seq and a.status in (QUEUED,BUSY,FORMAT,DISARMED))
        if a.status==DISARMED:
            disarm=True;raise MonitorTransportError("native page disarmed telemetry")
        if a.status!=QUEUED:raise MonitorTransportError(f"snapshot not queued ({a.status:02x})")
        prior_busy=False
        while self._clock()<d:
            _command(self,tr,start,d,STATUS_ID)
            settle=self._clock()+.30 if prior_busy else self._clock()
            a=_wait_ack(self,tr,start,d,lambda a:(a.status==DISARMED and a.value==0)
                        or (a.value==seq and (0xd0<=a.status<=0xd7
                            or (a.status==BUSY and self._clock()>=settle))))
            if a.status==DISARMED:
                disarm=True;raise MonitorTransportError("native page disarmed session")
            if a.status==BUSY:
                prior_busy=True
                _pause(self,d,.10);continue
            if a.status!=PROCESSED_OK:raise MonitorTransportError(f"GUI rejected snapshot ({a.status:02x})")
            self._last_processed_sequence=seq
            self._last_sample_ms=sample_ms;self._last_success=self._clock()
            _finish(self,tr,start,"processed");return seq
        raise MonitorTransportError("GUI processing deadline expired; no command replay")
    except Exception as e:
        if disarm:self._disarm()
        elif attempted:self._uncertain()
        _finish(self,tr,start,str(e))
        if isinstance(e,MonitorTransportError):raise
        raise MonitorTransportError("snapshot outcome uncertain") from e
    finally:self._lock.release()

def _visible(t,tr,start,d,seq,previous_reply=None):
    _command(t,tr,start,d,5)
    # Prior E2 can be legitimate before first strip of new frame. It is not
    # evidence of current DMA; accept only the locally confirmed previous seq.
    settle=t._clock()+.30
    def accepted(a):
        if a.status==UNARMED and a.value==0:return True
        if a.status==DMA_COMPLETE and a.value==seq:return True
        pending=((a.status==NO_FRAME and a.value==0)
                 or (a.status==RENDERING and a.value==seq)
                 or (a.status==DMA_COMPLETE and t._last_confirmed_dma is not None
                     and a.value==t._last_confirmed_dma))
        pair=(a.status,None if a.status==NO_FRAME else a.value)
        return pending and (pair!=previous_reply or t._clock()>=settle)
    a=_wait_ack(t,tr,start,d,accepted)
    if a.status==UNARMED:t._disarm()
    status=FrameVisibility(a.status,None if a.status in (NO_FRAME,UNARMED) else a.value)
    if status.confirms_dma_for(seq):t._last_confirmed_dma=seq
    return status

def _visibility_guard(t,seq):
    if not t.armed or seq!=getattr(t,"_last_processed_sequence",None) or type(seq) is not int:
        raise MonitorTransportError("latest processed active lease required")

def read_visibility(self):
    self._enter_lock()
    seq=getattr(self,"_last_processed_sequence",None)
    tr,start,d=_trace(self,"visibility",seq)
    attempted=False
    try:
        _visibility_guard(self,seq);attempted=True
        status=_visible(self,tr,start,d,seq)
        _finish(self,tr,start,f"status {status.status:02x}");return status
    except Exception as e:
        if attempted:self._uncertain()
        _finish(self,tr,start,str(e))
        if isinstance(e,MonitorTransportError):raise
        raise MonitorTransportError("visibility uncertain") from e
    finally:self._lock.release()

def wait_for_frame(self,sequence,*,max_checks=10,interval=.10):
    if type(max_checks) is not int or not 1<=max_checks<=100 or not .03<=interval<=1:
        raise ValueError("bounded checks required")
    self._enter_lock()
    tr,start,d=_trace(self,"visibility_wait",sequence)
    attempted=False
    try:
        _visibility_guard(self,sequence);attempted=True
        # Only valid pending response allows another read-only ID5; a previous
        # E2 gets especially slow backoff and at most one requery per 0.30s.
        previous_reply=None
        for _ in range(max_checks):
            status=_visible(self,tr,start,d,sequence,previous_reply)
            previous_reply=(status.status,status.sequence)
            if status.status==UNARMED:
                attempted=False;raise MonitorTransportError("native page disarmed")
            if status.confirms_dma_for(sequence):
                _finish(self,tr,start,"DMA complete");return status
            if self._clock()>=d:break
            _pause(self,d,max(interval,.30) if status.status==DMA_COMPLETE else interval)
            if self._clock()>=d:break
        self._uncertain()
        _finish(self,tr,start,"DMA not confirmed");return None
    except Exception as e:
        if attempted:self._uncertain()
        _finish(self,tr,start,str(e))
        if isinstance(e,MonitorTransportError):raise
        raise MonitorTransportError("visibility uncertain") from e
    finally:self._lock.release()

def exit_monitor(self):
    self._enter_lock()
    tr,start,d=_trace(self,"exit")
    attempted=False
    try:
        if not self._capability or self._lease is None:raise MonitorTransportError("no known local lease to exit")
        attempted=True
        _command(self,tr,start,d,2)
        _wait_ack(self,tr,start,d,lambda a:a.status==1 and a.value==2)
        self._disarm()
        self._last_confirmed_dma=None
        _finish(self,tr,start,"exit acknowledged")
    except Exception as e:
        if attempted:self._uncertain()
        _finish(self,tr,start,str(e))
        if isinstance(e,MonitorTransportError):raise
        raise MonitorTransportError("EXIT outcome uncertain") from e
    finally:self._lock.release()
