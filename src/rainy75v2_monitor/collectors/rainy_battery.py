"""Passive stock Rainy75 V2 battery notifications on Windows.

Protocol facts: WOBHub 2.0.13 push reports documented by BatteryHub
(ferloom/Wireless-Device-Battery-Monitor, rainy75v2.rs, issues #1126/#1246).
No vendor commands or output/feature reports are sent.
"""
from __future__ import annotations

import sys
import time

VID, CABLE, RECEIVER = 0x36B0, 0x3075, 0x3071
PAGE, USAGE, REPORT = 0xFF60, 0x61, 257


def parse_battery(report: bytes, pid: int) -> dict | None:
    # Windows unnumbered HID reports start with report-ID zero.
    if len(report) == REPORT and report[0] == 0:
        report = report[1:]
    if len(report) < 6 or report[:2] != b"\xbe\xbb":
        return None
    length, pct, state = report[2:5]
    if length not in (6, 10, 14) or len(report) < length or report[length-1] != 0xED:
        return None
    if not 1 <= pct <= 100 or state not in (0, 1, 2) or pid not in (CABLE, RECEIVER):
        return None
    return {"battery_pct": pct, "charging": state == 2,
            "mode": "USB" if pid == CABLE else "2.4G"}


def is_padded_wired_battery_notification(report: bytes) -> bool:
    """Recognize stock asynchronous BE BB only; never treat it as an E4 ACK."""
    if len(report) == REPORT and report[0] == 0:
        report = report[1:]
    return (len(report) == REPORT - 1 and
            parse_battery(report, CABLE) is not None and
            not any(report[report[2]:]))

def _listen_windows(timeout_ms: int) -> dict | None:
    import ctypes as c
    from ctypes import wintypes as w

    class GUID(c.Structure):
        _fields_ = [("Data1",w.DWORD),("Data2",w.WORD),("Data3",w.WORD),("Data4",c.c_ubyte*8)]
    class Interface(c.Structure):
        _fields_ = [("cbSize",w.DWORD),("guid",GUID),("flags",w.DWORD),("reserved",c.c_size_t)]
    class Attr(c.Structure):
        _fields_ = [("size",w.ULONG),("vid",w.USHORT),("pid",w.USHORT),("version",w.USHORT)]
    class Caps(c.Structure):
        _fields_ = [("usage",w.USHORT),("page",w.USHORT),("in_size",w.USHORT),
                    ("out_size",w.USHORT),("feature_size",w.USHORT),("remaining",w.USHORT*27)]
    class Overlapped(c.Structure):
        _fields_ = [("internal",c.c_size_t),("internal_high",c.c_size_t),
                    ("offset",w.DWORD),("offset_high",w.DWORD),("event",w.HANDLE)]
    kernel=c.WinDLL("kernel32",use_last_error=True)
    setup=c.WinDLL("setupapi",use_last_error=True)
    hid=c.WinDLL("hid",use_last_error=True)
    def bind(dll,name,result,*args):
        f=getattr(dll,name);f.restype=result;f.argtypes=args;return f
    P=c.c_void_p; D=w.DWORD; B=w.BOOL; H=w.HANDLE
    get_guid=bind(hid,"HidD_GetHidGuid",None,c.POINTER(GUID))
    get_set=bind(setup,"SetupDiGetClassDevsW",H,c.POINTER(GUID),w.LPCWSTR,H,D)
    enum=bind(setup,"SetupDiEnumDeviceInterfaces",B,H,P,c.POINTER(GUID),D,c.POINTER(Interface))
    detail=bind(setup,"SetupDiGetDeviceInterfaceDetailW",B,H,c.POINTER(Interface),P,D,c.POINTER(D),P)
    destroy=bind(setup,"SetupDiDestroyDeviceInfoList",B,H)
    open_file=bind(kernel,"CreateFileW",H,w.LPCWSTR,D,D,P,D,D,H)
    close=bind(kernel,"CloseHandle",B,H)
    attributes=bind(hid,"HidD_GetAttributes",B,H,c.POINTER(Attr))
    get_preparsed=bind(hid,"HidD_GetPreparsedData",B,H,c.POINTER(P))
    free_preparsed=bind(hid,"HidD_FreePreparsedData",B,P)
    caps_fn=bind(hid,"HidP_GetCaps",c.c_long,P,c.POINTER(Caps))
    event_fn=bind(kernel,"CreateEventW",H,P,B,B,w.LPCWSTR)
    read=bind(kernel,"ReadFile",B,H,P,D,c.POINTER(D),c.POINTER(Overlapped))
    wait=bind(kernel,"WaitForSingleObject",D,H,D)
    result=bind(kernel,"GetOverlappedResult",B,H,c.POINTER(Overlapped),c.POINTER(D),B)
    cancel=bind(kernel,"CancelIoEx",B,H,c.POINTER(Overlapped))
    invalid=c.c_void_p(-1).value
    guid=GUID(); get_guid(c.byref(guid))
    devs=get_set(c.byref(guid),None,None,0x12)
    if devs in (None,invalid):return None
    targets=[]
    try:
        for i in range(1024):
            it=Interface();it.cbSize=c.sizeof(it)
            if not enum(devs,None,c.byref(guid),i,c.byref(it)):break
            size=D();detail(devs,c.byref(it),None,0,c.byref(size),None)
            if not 6<=size.value<=32768:continue
            buf=c.create_string_buffer(size.value)
            c.cast(buf,c.POINTER(D))[0]=8 if c.sizeof(P)==8 else 6
            if not detail(devs,c.byref(it),buf,size,None,None):continue
            path=c.wstring_at(c.addressof(buf)+4)
            lower=path.lower()
            if "vid_36b0" in lower and ("pid_3075" in lower or "pid_3071" in lower):
                targets.append(path)
    finally:
        destroy(devs)
    targets.sort(key=lambda path: "pid_3075" not in path.lower())
    deadline=time.monotonic()+timeout_ms/1000
    for path in targets:
        # Strictly GENERIC_READ, shared access and overlapped cancellation.
        handle=open_file(path,0x80000000,3,None,3,0x40000000,None)
        if handle in (None,invalid):continue
        try:
            a=Attr();a.size=c.sizeof(a)
            if not attributes(handle,c.byref(a)) or a.vid!=VID or a.pid not in (CABLE,RECEIVER):continue
            prep=P()
            if not get_preparsed(handle,c.byref(prep)):continue
            try:
                caps=Caps()
                if caps_fn(prep,c.byref(caps))!=0x110000:continue
                if (caps.page,caps.usage,caps.in_size,caps.out_size)!=(PAGE,USAGE,REPORT,REPORT):continue
            finally:
                free_preparsed(prep)
            while time.monotonic()<deadline:
                ev=event_fn(None,True,False,None)
                if not ev:break
                ov=Overlapped();ov.event=ev
                data=c.create_string_buffer(REPORT);n=D()
                try:
                    if not read(handle,data,REPORT,c.byref(n),c.byref(ov)):
                        if c.get_last_error()!=997:break
                        if wait(ev,max(0,int((deadline-time.monotonic())*1000)))!=0:
                            cancel(handle,c.byref(ov))
                            # The OVERLAPPED and buffer must live through cancellation.
                            result(handle,c.byref(ov),c.byref(n),True)
                            break
                        if not result(handle,c.byref(ov),c.byref(n),False):break
                    status=parse_battery(data.raw[:n.value],a.pid)
                    if status:return status
                finally:
                    close(ev)
        finally:
            close(handle)
    return None


def read_keyboard_battery(timeout_ms: int = 7000) -> dict | None:
    if sys.platform != "win32" or not 1 <= timeout_ms <= 10000:
        return None
    try:
        return _listen_windows(timeout_ms)
    except (OSError, ValueError):
        return None
