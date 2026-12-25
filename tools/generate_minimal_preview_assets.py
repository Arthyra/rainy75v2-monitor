"""Mirror original Quicksand/procedural ring alpha tables from a built C header.

No third-party cat images or device data. Run only on the approved monitor
renderer header(s); deterministic Python data for the zero-HID desktop preview.
"""
import argparse,base64,re
from pathlib import Path

def parse(p):
    src=p.read_text()
    macros={k:int(m[1]) for k in ("RADIUS","PAD","RING_WIDTH","BIG","TEMP") if (m:=re.search(r"^#define MINIMAL_"+k+r" (\d+)$",src,re.M))}
    block=re.search(r"static const monitor_glyph_t monitor_glyphs\[\]\s*=\s*\{(.*?)\};",src,re.S)[1]
    glyphs=[tuple(map(int,re.findall(r"-?\d+",s))) for s in re.findall(r"\{([^}]+)\}",block)]
    assert glyphs and all(len(g)==9 for g in glyphs)
    data={}
    for key in ("glyph_alpha","ring_packed","ring_caps","logo_alpha"):
        a=re.search(r"static const uint8_t monitor_"+key+r"\[\]\s*=\s*\{(.*?)\};",src,re.S)
        if a:data[key]=bytes(map(int,re.findall(r"\d+",a[1])))
    return macros,glyphs,data

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--c",type=Path);p.add_argument("--d",type=Path);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    lines=['"""Generated monitor-only tables (Quicksand OFL glyphs, procedural rings); no cat art."""','from base64 import b64decode as _b','LAYOUTS = {']
    for layout,header in (("C",a.c),("D",a.d)):
        if header is None:continue
        m,g,d=parse(header);lines.append(f'    {layout!r}: ( {m!r}, (')
        lines.extend(f"        {v!r}," for v in g)
        lines.append("    ), {")
        for k,v in d.items():
            b=base64.b64encode(v).decode("ascii")
            lines.append(f"        {k!r}: _b(")
            lines.extend(f"            {b[i:i+100]!r}" for i in range(0,len(b),100))
            lines.append("        ),")
        lines.append("    }),")
    lines.append("}")
    a.out.write_text("\n".join(lines)+"\n")
if __name__=="__main__":main()
