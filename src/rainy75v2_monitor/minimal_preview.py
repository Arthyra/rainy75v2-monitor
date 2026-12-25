"""Pixel-exact desktop mirror of the experimental minimal C monitor renderer.

No transport or hardware access. The same generated Quicksand alpha tables,
procedural arcs, integer RGB565 blending and telemetry encoder are used as the
screen model. This is not proof of a physical monitor's installed image.
"""
from __future__ import annotations
from array import array
import struct,sys
from functools import lru_cache
from PIL import Image
from .minimal_preview_assets import LAYOUTS
from .telemetry import encode_telemetry
from .snapshot import SystemSnapshot

def rgb(r,g,b):return ((r>>3)<<11)|((g>>2)<<5)|(b>>3)
BG=rgb(14,29,41);FG=rgb(230,242,250);ICE=rgb(166,220,233)
MUT=rgb(145,175,191);TRACK=rgb(48,73,86);HOT=rgb(244,183,122)
NA="\x02"
def trunc(n,d):return n//d if n>=0 else -((-n)//d)
def nib(data,i):return data[i//2]&15 if i&1 else data[i//2]>>4

@lru_cache(maxsize=2)
def _assets(layout):
    try:m,g,d=LAYOUTS[layout]
    except KeyError:raise ValueError("unknown preview layout") from None
    glyphs={x[:3]:x[3:] for x in g}
    raw=d.get("ring_packed",b"");i=0;points=[]
    while i<len(raw):
        y,n=raw[i:i+2];i+=2;x=0
        for _ in range(n):
            w=raw[i]|raw[i+1]<<8;i+=2;dx=w&31
            if dx==31:x=raw[i];i+=1
            else:x+=dx
            points.append((x,y,(w>>5)&15,w>>9))
    assert i==len(raw)
    return m,glyphs,d,tuple(points)

@lru_cache(maxsize=24)
def _capsule_mask(w,h,clipw):
    """Exact 4×4 C coverage of a rounded fill intersected with the track."""
    if w<=0 or h<=0:return ()
    r=min(w,h)*4;cr=min(clipw,h)*4
    l=r;rr=w*8-r;t=r;bottom=h*8-r
    cl=cr;right=clipw*8-cr;ct=cr;cb=h*8-cr
    # Separable squared distances; convex rounded rectangles cover all
    # 16 subpixels when both maximum squared distances lie inside.
    def distances(n,lo,hi):
        return tuple(tuple(max(lo-(i*8+k),0,(i*8+k)-hi)**2 for k in (1,3,5,7)) for i in range(n))
    xt=distances(w,l,rr);xc=distances(w,cl,right)
    yt=distances(h,t,bottom);yc=distances(h,ct,cb)
    xmt=tuple(map(max,xt));xmc=tuple(map(max,xc))
    r2=r*r;cr2=cr*cr;points=[]
    for y in range(h):
        dy=yt[y];cy=yc[y];ymt=max(dy);ymc=max(cy)
        for x in range(w):
            if xmt[x]+ymt<=r2 and xmc[x]+ymc<=cr2:cover=16
            else:
                cover=sum(dx+dy0<=r2 and cx+cy0<=cr2
                          for dx,cx in zip(xt[x],xc[x])
                          for dy0,cy0 in zip(dy,cy))
            if cover:points.append((x,y,(cover*15+8)//16))
    return tuple(points)

class _Canvas:
    __slots__=("frame","m","glyphs","data","points")
    def __init__(self,layout):
        self.frame=array("H",[BG])*(320*172)
        self.m,self.glyphs,self.data,self.points=_assets(layout)
    def blend(self,x,y,c,a):
        if not(0<=x<320 and 0<=y<172 and a):return
        idx=y*320+x
        if a>=15:self.frame[idx]=c;return
        b=self.frame[idx];t=15-a
        r=((c>>11)*a+(b>>11)*t+7)//15
        g=(((c>>5)&63)*a+((b>>5)&63)*t+7)//15
        v=((c&31)*a+(b&31)*t+7)//15
        self.frame[idx]=(r<<11)|(g<<5)|v
    def rect(self,x,y,w,h,c):
        for yy in range(y,y+h):
            for xx in range(x,x+w):self.blend(xx,yy,c,15)
    def glyph(self,s,w,ch):return self.glyphs.get((s,w,ord(ch)))
    def width(self,text,size,weight):
        return (sum(g[4] for c in text if (g:=self.glyph(size,weight,c)))+8)//16
    def text(self,x,y,s,size,weight,col,anchor=0,limit=0):
        w=self.width(s,size,weight);scale=limit*256//w if limit and w>limit else 256
        draw_w=(w*scale+128)//256
        if anchor==1:x-=draw_w//2
        elif anchor==2:x-=draw_w
        asc=max((max(0,-g[1]) for c in s if (g:=self.glyph(size,weight,c)) and g[3]),default=0)
        pen=0;alpha=self.data["glyph_alpha"]
        for c in s:
            g=self.glyph(size,weight,c)
            if not g:continue
            left,top,ww,hh,adv,offset=g
            gx=x+trunc((pen+left*16)*scale+2048,4096);gw=(ww*scale+128)//256
            if not gw and ww:gw=1
            for j in range(hh):
                for i in range(gw):
                    sx=min(ww-1,i*256//scale)
                    index=j*ww+sx; a=alpha[offset+index//2]
                    self.blend(gx+i,y+asc+top+j,col,(a&15) if index&1 else (a>>4))
            pen+=adv
    def ring(self,cx,cy,pct):
        m=self.m;capx=capy=0
        if pct>0:capx,capy=self.data["ring_caps"][pct*2:pct*2+2]
        for x,y,a,t in self.points:
            ax=x-capx;ay=y-capy
            filled=pct>0 and (t<=pct or pct<100 and 4*(ax*ax+ay*ay)<=m["RING_WIDTH"]**2)
            self.blend(cx-m["PAD"]+x,cy-m["PAD"]+y,ICE if filled else TRACK,a)
    def graphic_ring(self,cx,cy,pct,temp,gpu):
        self.ring(cx,cy,-1 if pct is None else pct)
        self.text(cx,cy-14,"GPU" if gpu else "CPU",25,700,FG,1)
        if pct is None:self.text(cx,cy+14,NA,20,700,MUT,1)
        if temp is not None and temp>=850:self.text(cx,cy+36,"HOT",14,700,HOT,1)
    def capsule(self,x,y,w,h,clipw,color):
        for px,py,a in _capsule_mask(w,h,clipw):self.blend(x+px,y+py,color,a)
    def graphic_bar(self,y,pct,temp,gpu):
        self.text(18,y+3,"GPU" if gpu else "CPU",25,700,FG)
        self.capsule(91,y,211,26,211,ICE if pct==100 else TRACK)
        if pct is not None and 0<pct<100:self.capsule(91,y,(211*pct+50)//100,26,211,ICE)
        elif pct is None:self.text(196,y+12,NA,20,700,MUT,1)
        if temp is not None and temp>=850:self.text(18,y+34,"HOT",14,700,HOT)

def render_rgb565(snapshot: SystemSnapshot, *,layout="D")->bytes:
    """Return little-endian native 320×172 RGB565 using the exact wire rounding."""
    b=encode_telemetry(snapshot,seq=1,session=1,sample_ms=0)
    valid=struct.unpack_from("<I",b,12)[0]
    def v(bit,off,fmt="B"):return struct.unpack_from("<"+fmt,b,off)[0] if valid&(1<<bit) else None
    c=_Canvas(layout)
    if layout=="C":
        c.graphic_ring(83,88,v(0,16),v(1,18,"h"),False)
        c.graphic_ring(237,88,v(4,17),v(5,20,"h"),True)
    elif layout=="D":
        c.graphic_bar(37,v(0,16),v(1,18,"h"),False)
        c.graphic_bar(109,v(4,17),v(5,20,"h"),True)
    if sys.byteorder!="little":c.frame.byteswap()
    return c.frame.tobytes()

def render_minimal(snapshot: SystemSnapshot, *,layout="D")->Image.Image:
    raw=render_rgb565(snapshot,layout=layout)
    out=Image.new("RGB",(320,172))
    out.putdata([((v>>11)*255//31,((v>>5)&63)*255//63,(v&31)*255//31) for (v,) in struct.iter_unpack("<H",raw)])
    return out
