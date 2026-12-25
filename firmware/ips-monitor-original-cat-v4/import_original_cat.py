"""Relocate exact pinned upstream private cat streams into an external asset.

No fetching, HID, firmware image, installer, or automatic distribution.
Inputs are manually supplied, lawfully obtained output of the pinned
Toooooooday ca064806d38b6af19f1db8bfae9eb1f6c7fdd464 builder.
Produced header and CAT.BIN remain private local build inputs, not source.
"""
import argparse
import binascii
import hashlib
import json
import os
import tempfile
from pathlib import Path
import re
import struct

UPSTREAM_COMMIT="ca064806d38b6af19f1db8bfae9eb1f6c7fdd464"
INPUTS={
    "CAT.BIN":(611216,"e3572da9cda3ca3856b7e96cfd2f23d57cee1ff1e0d9c274fb83e4a60b0ac1f4"),
    "cat_assets.h":(51792,"6c04d86fa7c0c54012bff73a48267af4c4b5e41b62de2a7c0fb81b3b912da41a"),
}
MARKER=(12164,"76c7fb67f6af1c5c775d5eca1a5977e24c72fce99a13f4c97a813d172c6b6f95")
NOTICES={
    "LICENSE":(1096,"eef4c738e2bdfa0cea652dad798e95ef0e6fcf5da4f02ff6baea2e3dded39acb"),
    "LICENSE-NOTICE.txt":(1083,"ffc59686ad572c355e2b9c9a5bcafe2c4bc1bd1a9eff7b62d04e6e8c87a5a83a"),
    "THIRD_PARTY_NOTICES.md":(1720,"036c284a252ae979db231365bd196efbf75429085f2e85af76cb764b2ad6c6c6"),
}

def sha(data):return hashlib.sha256(data).hexdigest()
def _checked(directory,name,spec):
    data=(directory/name).read_bytes()
    if (len(data),sha(data))!=spec:raise ValueError(f"{name}: exact pinned size/SHA mismatch")
    return data
def _array(text,ctype,name):
    matches=re.findall(r"static const "+ctype+r"\s+"+name+r"\[\]\s*=\s*\{(.*?)\};",text,re.S)
    if len(matches)!=1:raise ValueError(f"{name}: exact single initializer required")
    return matches[0]
def _bytes(text,ctype,name):
    block=_array(text,ctype,name)
    if not re.fullmatch(r"[\d,\s]+",block):raise ValueError(f"{name}: invalid byte literal")
    return bytes(int(x) for x in re.findall(r"\d+",block))
def _records(text,ctype,name,n):
    block=_array(text,ctype,name)
    rows=re.findall(r"\{([\d,\s]+)\}",block)
    if not rows or re.sub(r"\{[\d,\s]+\}", "",block).strip(" ,\r\n\t"):
        raise ValueError(f"{name}: malformed records")
    data=[tuple(int(v) for v in row.split(",")) for row in rows]
    if any(len(r)!=n for r in data):raise ValueError(f"{name}: unexpected record width")
    return data
def _align(buf):buf.extend(bytes((-len(buf))%4))
def _macro(text,name):
    a=re.findall(r"^#define "+name+r" (0x[0-9a-fA-F]+|\d+)u$",text,re.M)
    if len(a)!=1:raise ValueError(f"{name}: missing/ambiguous macro")
    return int(a[0],0)

def relocate(original,header):
    text=header.decode("utf8")
    if _macro(text,"CAT_SCREEN_REVISION")!=0x4358 or _macro(text,"CAT_PAGE_BYTES")!=4096:
        raise ValueError("wrong original format revision")
    if _macro(text,"CAT_ASSET_BYTES")!=len(original) or _macro(text,"CAT_ASSET_CRC")!=binascii.crc32(original):
        raise ValueError("original metadata/data mismatch")
    embedded=_bytes(text,"u8","embedded_stream")
    palette=_bytes(text,"u8","sprite_palette")
    shade=_bytes(text,"u8","rain_shade")
    if len(palette)%3:raise ValueError("palette width")
    sprites=_records(text,"CatSprite","sprites",7)
    keys=_records(text,"CatKey","keys",8)
    glyphs=_records(text,"CatGlyph","glyphs",3)
    result=bytearray(original)
    result.extend(embedded)
    _align(result)
    meta_start=len(result)
    meta=bytearray()
    def table(data):
        _align(meta)
        offset=len(meta)
        meta.extend(data)
        return offset
    palette_off=table(palette)
    relocated=[]
    for start,pal,x,y,w,h,other in sprites:
        if start&0x80000000:
            offset=start&0x7fffffff
            if offset>=len(embedded):raise ValueError("embedded offset out of range")
            start=len(original)+offset
        elif start>=len(original):raise ValueError("external offset out of range")
        if pal>=len(palette)//3 or not w or not h or x+w>320 or y+h>172:
            raise ValueError("sprite metadata out of range")
        relocated.append((start,pal,x,y,w,h,other))
    for code,x,y,left,right,cap,lh,rh in keys:
        if x>=320 or y>=172 or left>len(sprites) or right>len(sprites) or cap>=len(sprites) or lh>1 or rh>1:
            raise ValueError("key metadata out of range")
    for _,a,b in glyphs:
        if a>=len(sprites) or b>=len(sprites):raise ValueError("glyph metadata out of range")
    sprites_off=table(b"".join(struct.pack("<I6H",*r) for r in relocated))
    keys_off=table(b"".join(struct.pack("<3H5Bx",*r) for r in keys))
    # CatKey has three uint16 and five uint8; natural alignment rounds
    # the 11-byte payload to 12 bytes (one explicit pad).
    glyphs_off=table(b"".join(struct.pack("<H2B",*r) for r in glyphs))
    _align(meta)
    result.extend(meta)
    defines=[]
    for line in text.splitlines():
        if line.startswith("#define "):
            if not re.fullmatch(r"#define CAT_[A-Z0-9_]+ (?:0x[0-9a-fA-F]+|\d+)u",line):
                raise ValueError("unexpected generated define")
            if line.split()[1] not in ("CAT_ASSET_BYTES","CAT_ASSET_CRC"):
                defines.append(line)
    metadata={"CAT_META_OFFSET":meta_start,"CAT_META_BYTES":len(meta),
              "CAT_PALETTE_OFFSET":palette_off,"CAT_SPRITES_OFFSET":sprites_off,
              "CAT_KEYS_OFFSET":keys_off,"CAT_GLYPHS_OFFSET":glyphs_off,
              "CAT_KEYS_COUNT":len(keys),"CAT_GLYPHS_COUNT":len(glyphs),
              "CAT_SPRITES_COUNT":len(sprites),"CAT_ASSET_BYTES":len(result),
              "CAT_ASSET_CRC":binascii.crc32(result)}
    defines.extend(f"#define {k} {v}u" for k,v in metadata.items())
    defines.append("static const u8 rain_shade[]={"+",".join(map(str,shade))+"};")
    return bytes(result),("\n".join(defines)+"\n").encode(),metadata

def verify_marker(path):
    marker=path.read_bytes()
    if (len(marker),sha(marker))!=MARKER:raise ValueError("S1.GIF: exact pinned size/SHA mismatch")
    # The exact pinned bytes were independently inspected: 320x172, one
    # frame; upper-left four RGB pixels magenta, green, yellow, blue.
    if marker[:6] not in (b"GIF87a",b"GIF89a") or struct.unpack_from("<HH",marker,6)!=(320,172):
        raise ValueError("S1.GIF: unexpected geometry")
    return marker

def checked_output_directory(out,protected):
    """Require a new directory outside all source trees and marker parent."""
    if out.is_symlink() or out.exists():
        raise FileExistsError("output must be a fresh, nonexistent directory")
    target=out.resolve()
    for source in protected:
        source=source.resolve()
        if target==source or target.is_relative_to(source) or source.is_relative_to(target):
            raise ValueError("output overlaps source or marker directory")
    if not target.parent.is_dir():
        raise ValueError("output parent must already exist")
    return target

def write_bundle(out,files):
    """Reserve fresh private directory; stage and publish exclusively.

    Manifest is linked last, so a failed write cannot advertise completion.
    No existing target file is overwritten. Remove only links created here
    on failure; a foreign file is never removed.
    """
    if out.is_symlink():
        raise FileExistsError("output cannot be a symlink")
    out.mkdir(mode=0o700,exist_ok=False)
    created=[]
    try:
        with tempfile.TemporaryDirectory(prefix=".stage-",dir=out) as tmp:
            stage=Path(tmp)
            for name,data in files.items():
                with (stage/name).open("xb") as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
            try:
                for name in files:
                    source=stage/name
                    target=out/name
                    os.link(source,target) # exclusively publish, never overwrite
                    created.append((source,target))
            except BaseException:
                for source,target in reversed(created):
                    if target.exists() and os.path.samefile(source,target):
                        target.unlink()
                raise
    except BaseException:
        try:out.rmdir()
        except OSError:pass
        raise

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--notices",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--marker",type=Path,required=True,help="Exact separately provided original S1.GIF; never copied")
    p.add_argument("--lawful-input",action="store_true",required=True)
    a=p.parse_args(argv)
    out=checked_output_directory(a.out,(a.input,a.notices,a.marker.parent))
    for n,spec in NOTICES.items():_checked(a.notices,n,spec)
    verify_marker(a.marker)
    original=_checked(a.input,"CAT.BIN",INPUTS["CAT.BIN"])
    header=_checked(a.input,"cat_assets.h",INPUTS["cat_assets.h"])
    data,generated,metadata=relocate(original,header)
    manifest={"source_commit":UPSTREAM_COMMIT,"private_assets":True,"art_license_granted":False,
              "inputs":{n:{"bytes":spec[0],"sha256":spec[1]} for n,spec in INPUTS.items()},
              "marker":{"bytes":MARKER[0],"sha256":MARKER[1],"width":320,"height":172,"frames":1},
              "outputs":{"CAT.BIN":{"bytes":len(data),"sha256":sha(data)},
                         "cat_external.h":{"bytes":len(generated),"sha256":sha(generated)}},
              "metadata":metadata}
    write_bundle(out,{"CAT.BIN":data,"cat_external.h":generated,
                      "asset-manifest.json":(json.dumps(manifest,indent=2)+"\n").encode()})
    print(json.dumps(manifest,indent=2))

if __name__=="__main__":main()
