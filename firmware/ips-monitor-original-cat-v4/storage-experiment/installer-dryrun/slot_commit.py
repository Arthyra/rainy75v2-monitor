"""Exact original 0.02 slot commit semantics, no device opener.
Stock END at 0x08059d9e..0x08059df8 tests filename byte +4 against G,
not byte +3, then unlinks S1.GIF before renaming temp when name is S1.GIF.
The exact stock selector checks GIF first, then BIN. Preserve S1.BIN.
"""
import struct
import asset_install_dryrun as old
import asset_wire_session as wire

class SlotCommit(wire.WireSession):
    """Fake-only regression adapter, inherits strict provider class gate."""
    def transfer(self, assets, before, *, replace, disposable):
        if self.used:
            raise wire.Stop("spent session")
        expected=expected_directory(assets,before,disposable)
        self.used=True
        self.provider.check_permit(assets,before,replace)
        self.last=self.observe()
        if self.last==self.cap:self.ctrl(7,lambda a:a==wire.NATIVE)
        self.ctrl(0,lambda a:a==self.cap)
        self.ctrl(7,lambda a:a==wire.NATIVE)
        self.state({(old.IDLE,0),(old.IDLE,2)})
        if self.directory(initial=True)!=before:
            raise wire.Stop("initial directory changed")
        self.ctrl(8,lambda a:a==(13,0,8))
        self.settle((old.READY,0),(old.PAUSING,0))
        self.ctrl(7,lambda a:a==wire.LOCK)
        for i,asset in enumerate(assets):
            existed=asset.name in before
            begun=self.exchange(1,0,asset.wire_name+struct.pack("<IH",asset.size,asset.crc),
                          lambda a:a[0]==1 and (a[1]==0 or (a[1]==6 and existed and asset.name in replace)))
            # Actual 0.02 BEGIN success at 0x8059a3a reads f_getfree *after*
            # opening its temp file and returns free KiB. Independent second
            # guard: no DATA when the stock report cannot cover this asset.
            if begun[2]*1024 < asset.size:raise wire.Stop("stock BEGIN reports insufficient space; no DATA")
            self.state({(old.WRITING,i)})
            for offset in range(0,asset.size,old.CHUNK):
                seq=offset//old.CHUNK
                self.exchange(2,seq,asset.data[offset:offset+old.CHUNK],lambda a:a==(2,0,seq))
                self.chunks+=1
            self.exchange(3,0,struct.pack("<H",asset.crc),lambda a:a[:2]==(3,0))
            self.settle((old.COMPLETE if i else old.READY,i+1),(old.VERIFY,i))
        rows=self.directory()
        if rows!=expected:raise wire.Stop("directory differs from exact stock commit; no release")
        self.state({(old.COMPLETE,2)});self.ctrl(10,lambda a:a==(13,1,10));self.state({(old.IDLE,2)})
        self.ctrl(7,lambda a:a in (wire.NATIVE,(13,0xef,2),(13,0xef,3)))
        return wire.Result(rows,self.chunks,self.discarded,self.barriers)

def expected_directory(assets,before,disposable):
    """Preserve all other files, including S1.BIN; only S1.GIF may be replaced."""
    if type(before) is not dict or type(disposable) is not set or tuple(a.name for a in assets)!=("CAT.BIN","S1.GIF"):
        raise wire.Stop("fixed CAT/S1 directory and explicit scope required")
    if "CAT.BIN" in before:
        raise wire.Stop("existing unknown CAT.BIN requires independent backup/recovery")
    old_slot={"S1.GIF"} & set(before)
    if disposable!=old_slot:
        raise wire.Stop("exact prior S1.GIF disposal not authorized")
    expected=dict(before)
    expected.update({a.name:a.size for a in assets})
    return expected
