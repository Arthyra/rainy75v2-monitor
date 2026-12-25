"""Thread-safe, no-device-by-default desktop controller."""
from __future__ import annotations

from dataclasses import dataclass, replace, asdict
from enum import Enum
import json
from pathlib import Path
import os
import queue
import sys
import tempfile
import threading
import time

from .snapshot import SystemSnapshot
from .history import UsageHistory
from .monitor_lifecycle import SessionInterrupted

GROUPS={
    "CPU":("cpu_pct","cpu_power_w","cpu_temp_c","cpu_freq_mhz"),
    "GPU":("gpu_pct","gpu_power_w","gpu_temp_c","gpu_vram_used_gb","gpu_vram_total_gb"),
    "Memory":("ram_pct","ram_used_gb","ram_total_gb"),
    "Network":("net_down_bps","net_up_bps"),
    "Keyboard":("caps_lock","num_lock","scroll_lock","kb_battery_pct","kb_charging","kb_mode"),
}
ALL_GROUPS=tuple(GROUPS)

@dataclass(frozen=True)
class Settings:
    preview_interval: int=5
    metrics: tuple[str,...]=ALL_GROUPS
    hwinfo_gadget: bool=True
    close_to_tray: bool=False
    candidate_layout: str="D"

    def __post_init__(self):
        if type(self.preview_interval) is not int or not 1<=self.preview_interval<=60:
            raise ValueError("preview interval must be 1–60 seconds")
        if type(self.metrics) is not tuple or not self.metrics or any(g not in GROUPS for g in self.metrics) or len(set(self.metrics))!=len(self.metrics):
            raise ValueError("invalid metric groups")
        if self.candidate_layout not in ("C","D"):raise ValueError("invalid offline candidate layout")
        if type(self.hwinfo_gadget) is not bool or type(self.close_to_tray) is not bool:
            raise ValueError("invalid preference")

def config_path():
    base=Path(os.environ.get("LOCALAPPDATA",str(Path.home()/".config")))
    return base/"Rainy75V2Monitor"/"gui-settings.json"

def load_settings(path=None):
    path=Path(path) if path is not None else config_path()
    try:
        data=json.loads(path.read_text(encoding="utf8"))
        if not isinstance(data,dict):return Settings()
        return Settings(preview_interval=data.get("preview_interval",5),
            metrics=tuple(data.get("metrics",ALL_GROUPS)),hwinfo_gadget=data.get("hwinfo_gadget",True),
            close_to_tray=data.get("close_to_tray",False),candidate_layout=data.get("candidate_layout","D"))
    except (OSError,ValueError,TypeError):return Settings()

def save_settings(settings,path=None):
    if type(settings) is not Settings:raise ValueError("settings required")
    path=Path(path) if path is not None else config_path()
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=".gui-settings-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf8") as handle:
            json.dump(asdict(settings),handle,indent=2)
            handle.flush();os.fsync(handle.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)

class State(str,Enum):
    IDLE="idle"
    PREVIEW="preview"
    DEMO="demo"
    CHECKING="checking"
    ARMED="armed"
    STREAMING="streaming"
    STOPPING="stopping"
    STOPPED="stopped"
    DISARMED="disarmed"
    UNKNOWN="unknown"

@dataclass(frozen=True)
class Event:
    generation: int
    state: State
    detail: str
    snapshot: SystemSnapshot|None=None
    sequence: int|None=None
    final: bool=False
    sample_at: float|None=None

def mask_snapshot(snap,settings):
    """Disabled metrics become unknown, not zero; firmware layout stays fixed."""
    missing={field:None for group,fields in GROUPS.items() if group not in settings.metrics for field in fields}
    return replace(snap,**missing)

def _default_collector(**kwargs):
    from .collectors import collect_snapshot
    return collect_snapshot(**kwargs)

def _default_open(assertion,**kwargs):
    from .v3_runtime import _open_live
    return _open_live(assertion,**kwargs)

class Controller:
    """Only worker owns a live handle. UI queues a cooperative stop, never kills."""
    def __init__(self,settings=None,*,collector=_default_collector,live_open=_default_open,platform=sys.platform):
        self.settings=settings or Settings()
        self.collector=collector
        self.live_open=live_open
        self.platform=platform
        # A stalled UI cannot accumulate an unlimited preview backlog.
        self.events=queue.Queue(maxsize=128)
        self.generation=0
        self.state=State.IDLE
        self.detail="Keyboard not checked. Native pages remain independent."
        self.snapshot=None
        self.sequence=None
        self.revision=0
        self.sample_kind="none"
        self.history=UsageHistory()
        self._worker=None
        self._stop=None
        self.closing=False
        self._terminal_generation=None

    @property
    def busy(self):return self._worker is not None and self._worker.is_alive()

    def _emit(self,generation,state,detail,*,snapshot=None,sequence=None,final=False):
        event=Event(generation,state,detail,snapshot,sequence,final,
                    time.monotonic() if snapshot is not None else None)
        # Single worker producer. Keep newest event; a final event is last
        # for this generation and is never blocked by a full sample queue.
        while True:
            try:self.events.put_nowait(event);return
            except queue.Full:
                try:self.events.get_nowait()
                except queue.Empty:pass

    def poll(self):
        """UI thread drains events; late events from prior generations ignored."""
        changes=[]
        def drain():
            while True:
                try:event=self.events.get_nowait()
                except queue.Empty:break
                if event.generation!=self.generation or self._terminal_generation==event.generation:continue
                if self.state==State.STOPPING and not event.final:
                    continue
                self.state=event.state;self.detail=event.detail
                if event.snapshot is not None:
                    self.snapshot=event.snapshot
                    self.history.add(event.snapshot,at=event.sample_at)
                self.sequence=event.sequence
                self.revision+=1
                if event.final:self._terminal_generation=event.generation
                changes.append(event)
        drain()
        if self._worker is not None and not self._worker.is_alive():
            self._worker.join()
            self._worker=None
            drain() # worker may have queued its last event just after initial drain
            if self._terminal_generation!=self.generation:
                self.state=State.UNKNOWN;self.detail="Worker ended without a final status; no automatic restart."
                self._terminal_generation=self.generation
        return changes

    def _start(self,target,state,detail):
        self.poll()
        if self.busy or self.closing:raise RuntimeError("stop current operation first")
        self.generation+=1
        self._terminal_generation=None
        self.revision+=1
        self.snapshot=None;self.sequence=None;self.history=UsageHistory(max_gap=12.5 if state==State.CHECKING else max(6,self.settings.preview_interval*2.5))
        self._stop=threading.Event()
        self.state=state;self.detail=detail
        self.sample_kind="v3" if state==State.CHECKING else "preview"
        self._worker=threading.Thread(target=target,args=(self.generation,self._stop,self.settings),daemon=False)
        self._worker.start()

    def apply_settings(self,settings):
        self.poll()
        if self.busy or self.closing:raise RuntimeError("stop current operation before applying settings")
        if type(settings) is not Settings:raise ValueError("settings required")
        self.settings=settings
        self.snapshot=None;self.sequence=None;self.history=UsageHistory()
        self.revision+=1
        self.state=State.IDLE;self.sample_kind="none"
        self.detail="Settings saved. Start a new preview or explicit monitor session."

    def start_preview(self):
        self._start(self._preview_worker,State.PREVIEW,"PC sensors only; no keyboard access.")

    def start_demo(self,mood="busy"):
        self.poll()
        if self.busy or self.closing:raise RuntimeError("stop current operation first")
        if mood not in ("idle","focus","busy","hot"):raise ValueError("invalid demo")
        from .cli import _demo_snapshot,_demo_history
        self.generation+=1
        self._terminal_generation=None
        self.revision+=1
        self.snapshot=mask_snapshot(_demo_snapshot(mood),self.settings)
        self.history=_demo_history(mood,self.snapshot) if set(self.settings.metrics)==set(ALL_GROUPS) else UsageHistory()
        self.sequence=None
        self.state=State.DEMO;self.sample_kind="demo"
        self.detail="Synthetic demo values; not your PC or keyboard."

    def start_live(self,assertion,*,confirmed=False):
        from .v3_runtime import InstallAssertion
        if confirmed is not True or type(assertion) is not InstallAssertion or not assertion.meets_gate():
            raise ValueError("explicit independently verified V3 installation and consent required")
        if self.platform!="win32":raise ValueError("Live monitor supports Windows wired V3 only")
        self._start(lambda g,s,c:self._live_worker(g,s,c,assertion),State.CHECKING,
                    "Checking exact verified V3 wired device; no automatic retry.")

    def _collect(self,index,settings):
        snap=self.collector(hwinfo_gadget=settings.hwinfo_gadget,lhm_url=None,
                           read_keyboard=False,cpu_sample_interval=.25 if index==0 else None)
        return mask_snapshot(snap,settings)

    def _preview_worker(self,generation,stop,settings):
        try:
            index=0
            while not stop.is_set():
                start=time.monotonic()
                snap=self._collect(index,settings)
                if stop.is_set():break
                self._emit(generation,State.PREVIEW,"PC sensor sample; no keyboard access.",snapshot=snap)
                index+=1
                stop.wait(max(0.,settings.preview_interval-(time.monotonic()-start)))
            self._emit(generation,State.STOPPED,"Preview stopped. No keyboard command was sent.",final=True)
        except Exception:
            self._emit(generation,State.UNKNOWN,"Sensor collection failed; preview stopped.",final=True)

    def _live_worker(self,generation,stop,settings,assertion):
        t=None
        clean=False
        final=State.UNKNOWN
        detail="Monitor state unverified; no automatic re-entry."
        try:
            if stop.is_set():
                final=State.STOPPED;detail="Stopped before device access.";return
            deadline=time.monotonic()+assertion.duration_seconds-10
            t=self.live_open(assertion,explicit_live=True)
            check=getattr(t,"check_continuity",lambda:None)
            check()
            if stop.is_set() or time.monotonic()>=deadline:
                final=State.STOPPED;detail="Stopped before capability probe.";return
            t.connect()
            check()
            if stop.is_set() or time.monotonic()>=deadline:
                final=State.STOPPED;detail="Stopped before monitor entry.";return
            t.enter_monitor()
            check()
            clean=True
            self._emit(generation,State.ARMED,"V3 entry accepted; no screen confirmation yet.")
            index=0
            # End early enough to leave time for one clean EXIT. At most 30min.
            while not stop.is_set() and time.monotonic()<deadline:
                check()
                if not t.armed:break
                start=time.monotonic()
                snap=self._collect(index,settings)
                check()
                if stop.is_set() or time.monotonic()>=deadline or not t.armed:break
                clean=False
                seq=t.send_snapshot(snap)
                visibility=t.wait_for_frame(seq,max_checks=8,interval=.10)
                if visibility is None or not visibility.confirms_dma_for(seq):
                    raise RuntimeError("exact DMA completion missing")
                check()
                clean=True
                self._emit(generation,State.STREAMING,
                    "Firmware reports matching frame DMA completion (not optical proof).",snapshot=snap,sequence=seq)
                index+=1
                stop.wait(max(0.,min(5.-(time.monotonic()-start),deadline-time.monotonic())))
            check()
            if clean and t.armed:
                clean=False
                t.exit_monitor()
                final=State.STOPPED;detail="EXIT acknowledged. Native page controls are independent."
            else:
                final=State.DISARMED;detail="No known active monitor lease. Native page is not identified."
        except SessionInterrupted as e:
            final=State.UNKNOWN;detail=f"{e}. No retry or re-entry."
        except Exception:
            if t is not None and getattr(t,"connected",False) and not getattr(t,"armed",False):
                final=State.DISARMED;detail="Monitor lease is no longer active. Device page is not identified."
            else:
                final=State.UNKNOWN;detail="Connection/status interrupted or uncertain. No retry or re-entry."
        finally:
            if t is not None:
                try:t.close()
                except Exception:
                    final=State.UNKNOWN;detail="Handle close uncertain; no automatic restart."
            self._emit(generation,final,detail,final=True)

    def stop(self):
        self.poll()
        if self.busy and self._terminal_generation!=self.generation:
            self.state=State.STOPPING;self.detail="Stopping; waiting for any current device/collection operation."
            self._stop.set()
        elif self.state==State.DEMO:
            self.state=State.STOPPED;self.detail="Demo stopped. No keyboard command was sent."
        return not self.busy

    def request_close(self):
        self.closing=True
        self.stop()
        return not self.busy
