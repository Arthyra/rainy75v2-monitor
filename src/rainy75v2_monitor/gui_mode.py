"""Pure presentation model: host session knowledge, never physical-page identity."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum

from .gui_controller import State

class HostSession(str,Enum):
    NOT_CHECKED="not-checked"
    CHECKING="checking"
    ENTRY_ACCEPTED="entry-accepted"
    LAST_FRAME="last-frame"
    STOPPING="stopping"
    ENDED="ended"
    INACTIVE="inactive"
    UNKNOWN="unknown"

@dataclass(frozen=True)
class ModePresentation:
    title: str
    explanation: str
    start_enabled: bool
    stop_enabled: bool
    stop_text: str
    start_text: str
    native_hint: str
    cat_hint: str

class ModeCoordinator:
    """Observe existing controller state, not HID packets or keyboard events.

    Host-session evidence is independent of PC preview/demo selection.
    Physical page identity is always unobserved. No state transition performs
    a command or starts an operation; only explicit GUI actions do that.
    """
    def __init__(self):
        self.host=HostSession.NOT_CHECKED
        self.last_generation=-1
        self.last_sequence=None

    def observe(self,controller):
        if controller.generation<self.last_generation:return
        self.last_generation=controller.generation
        if controller.sample_kind!="v3":return  # PC preview/demo cannot change host evidence
        mapping={
            State.CHECKING:HostSession.CHECKING,
            State.ARMED:HostSession.ENTRY_ACCEPTED,
            State.STREAMING:HostSession.LAST_FRAME,
            State.STOPPING:HostSession.STOPPING,
            State.STOPPED:HostSession.ENDED,
            State.DISARMED:HostSession.INACTIVE,
            State.UNKNOWN:HostSession.UNKNOWN,
        }
        if controller.state in mapping:
            self.host=mapping[controller.state]
            self.last_sequence=controller.sequence if self.host==HostSession.LAST_FRAME else None

    def present(self,controller,*,quitting=False):
        self.observe(controller)
        title,detail={
            HostSession.NOT_CHECKED:("Keyboard not checked","No device session has been started."),
            HostSession.CHECKING:("Checking monitor","Checking the explicitly verified V3 wired device."),
            HostSession.ENTRY_ACCEPTED:("Starting monitor","Entry acknowledged; waiting for the first confirmed frame."),
            HostSession.LAST_FRAME:("PC monitor running","Latest frame acknowledged by firmware. Physical display not observed."),
            HostSession.STOPPING:("Stopping monitor","Waiting for the current operation to finish."),
            HostSession.ENDED:("Monitor session ended","The app is not sending monitor data. Current keyboard page unknown."),
            HostSession.INACTIVE:("Monitor lease inactive","The app will not take over again automatically. Current keyboard page unknown."),
            HostSession.UNKNOWN:("Device state unverified","Connection or response was uncertain. Start a new session only when ready."),
        }[self.host]
        busy=bool(controller.busy or quitting)
        if controller.sample_kind=="preview" and controller.busy:
            stop_text="Stop preview"
        elif controller.sample_kind=="v3" and controller.busy:
            stop_text="Stop monitor"
        elif controller.state==State.DEMO:
            stop_text="Stop demo"
        else:
            stop_text="Stop"
        start_text="Start V3 monitor..." if controller.platform=="win32" else "V3 monitor: Windows only"
        native_hint="Use Fn+= on the keyboard to select its native pages."
        if self.host in (HostSession.CHECKING,HostSession.ENTRY_ACCEPTED,HostSession.LAST_FRAME,HostSession.STOPPING):
            native_hint="Stop monitor, or use Fn+= on the keyboard. If the monitor lease is lost, the app does not take over again."
        if controller.sample_kind=="preview" and controller.busy:
            detail+=" Stop PC preview before starting a monitor session."
        cat_hint="V4 / BongoCat explains the S1 page and checks local installation records. V4 live access is not enabled."
        return ModePresentation(title,detail,not busy and controller.platform=="win32",
            bool(controller.busy or controller.state==State.DEMO),stop_text,start_text,native_hint,cat_hint)


def load_verification_file(path, *, duration=120):
    """Import user-supplied evidence, not authorization or automatic proof.

    File is never retained by the app. Native gate still needs explicit
    check-box and session confirmation; no hardware is opened here.
    """
    import json
    from pathlib import Path
    from .v3_runtime import InstallAssertion, ASSERTION
    with Path(path).open("rb") as stream:
        raw=stream.read(16385)
    if len(raw)>16384:raise ValueError("Verification file exceeds 16 KiB")
    try:data=json.loads(raw.decode("utf-8"))
    except (UnicodeError,ValueError) as e:raise ValueError("Invalid UTF-8 verification JSON") from e
    keys={"path","serial","installed_sha256","main_sha256","method","verification_ref","allow_legacy_089_checksum"}
    if type(data) is not dict or set(data)!=keys:
        raise ValueError("Verification file must contain exactly the documented fields")
    if any(type(data[k]) is not str for k in keys-{"allow_legacy_089_checksum"}):
        raise ValueError("Verification fields have invalid types")
    # Temporary assertion for schema/gate validation only. The GUI still
    # requires the operator to supply actual confirmation for every start.
    try:a=InstallAssertion(data["path"].encode("ascii"),data["serial"],data["installed_sha256"],data["main_sha256"],data["method"],data["verification_ref"],ASSERTION,duration,data["allow_legacy_089_checksum"])
    except (UnicodeError,TypeError) as e:raise ValueError("Invalid verification file") from e
    if not a.meets_gate():raise ValueError("File does not describe an independently verified V3 installation")
    return data
