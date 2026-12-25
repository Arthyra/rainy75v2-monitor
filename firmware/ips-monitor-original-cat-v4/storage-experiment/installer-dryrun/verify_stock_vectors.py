"""Verify fixed stock BEGIN/DATA/END reports vs pinned, local MIT JS codec.
No browser, HID, copies of art, repository downloads or hardware. Supply
three local files: protocol.mjs CAT.BIN S1.GIF. Emits only counts and digest.
"""
from pathlib import Path
import sys
import hashlib
import json
import subprocess

import asset_wire_session as wire
import asset_install_dryrun as old

UPSTREAM = 'bbc7c14fee9f08d3a635c5d4ce5217e33debd7c5ff716c43938edc49a9da4110'
JS = """
import fs from 'node:fs'; import {createHash} from 'node:crypto';
const [mod,cat,gif]=process.argv.slice(1);
const {frame,crc16}=await import(mod);
const h=createHash('sha256'); let count=0;
function emit(bytes){const p=Buffer.alloc(256); p.set(bytes); h.update(p);count++;}
for(const [name,path] of [['CAT     BIN',cat],['S1      GIF',gif]]){
 const data=fs.readFileSync(path); const c=crc16(data); let start=Buffer.alloc(17);
 start.write(name,0,'ascii'); start.writeUInt32LE(data.length,11); start.writeUInt16LE(c,15);
 emit(frame(1,0,0,0,start));
 for(let i=0,seq=0;i<data.length;i+=232,seq++)emit(frame(2,seq&255,seq>>>8,0,data.subarray(i,i+232)));
 emit(frame(3,0,0,0,[c&255,c>>>8]));
}
console.log(JSON.stringify([count,h.digest('hex')]));
"""


def main(argv):
    upstream, cat, marker = map(lambda x:Path(x).resolve(),argv)
    content = upstream.read_bytes()
    if hashlib.sha256(content).hexdigest() != UPSTREAM:
        raise ValueError("upstream codec differs from pinned ca064806")
    import base64
    # Execute precisely the bytes hashed, not a path reopened after the check.
    url = "data:text/javascript;base64,"+base64.b64encode(content).decode('ascii')
    assets = old.exact_assets(cat.read_bytes(), marker.read_bytes())
    js = subprocess.run(["node","--input-type=module","-e",JS,url,str(cat),str(marker)],
                        capture_output=True,text=True,check=True,timeout=60)
    want_n,want_hash=json.loads(js.stdout)
    ident = old.Identity("FAKE/independent","comparison",1)
    link = old.FakeLink(ident,assets)
    import uuid
    permit=old.fake_permit(ident,assets,exact=True,identifier=str(uuid.uuid4()))
    provider=wire.CacheFixture(link,permit,assets)
    send=provider.send; h=hashlib.sha256(); n=0
    def observe(report):
        nonlocal n
        if report[3] in (1,2,3):
            h.update(report);n+=1
        send(report)
    provider.send=observe
    wire.WireSession(provider).transfer(assets,{},replace=set())
    if [n,h.hexdigest()] != [want_n,want_hash] or n!=2759:
        raise ValueError("wire vectors differ")
    print(json.dumps(dict(matching_stock_reports=n,combined_padded_sha256=h.hexdigest(),hardware_access=False)))


if __name__ == '__main__':
    main(sys.argv[1:])
