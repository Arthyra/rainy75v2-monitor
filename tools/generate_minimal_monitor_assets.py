"""Build graphic-only monitor glyphs and original procedural iceblue ring.
No runtime compiler, network, imagegen, or external artwork; Quicksand OFL.
"""
from PIL import Image,ImageDraw,ImageFont
from pathlib import Path
import argparse,math
def code(ch):return 2 if ch=='—' else ord(ch)
def arr(name,values):
 return f'static const uint8_t {name}[]={{\n'+''.join(' '+','.join(map(str,values[i:i+24]))+',\n' for i in range(0,len(values),24))+'};\n'
def generate(variant,font,out):
 sets=[(25,700,'CPUG'),(14,700,'HOT'),(20,700,'—')]
 glyphs=[];pixels=[]
 for size,weight,chars in sets:
  f=ImageFont.truetype(str(font),size);f.set_variation_by_axes([weight])
  for ch in sorted(set(chars),key=code):
   l,t,r,b=f.getbbox(ch,anchor='ls');w,h=r-l,b-t
   m=Image.new('L',(max(1,w),max(1,h)));ImageDraw.Draw(m).text((-l,-t),ch,font=f,anchor='ls',fill=255)
   v=[(q+8)//17 for q in m.getdata()][:w*h];off=len(pixels);pixels.extend((v[i]<<4)|(v[i+1] if i+1<len(v) else 0) for i in range(0,len(v),2))
   glyphs.append((size,weight,code(ch),l,t,w,h,round(f.getlength(ch)*16),off))
 h='/* Procedural graphics, Quicksand OFL. */\n#ifndef MONITOR_ASSETS_H\n#define MONITOR_ASSETS_H\n'
 h+='typedef struct { uint8_t size; uint16_t weight; uint8_t code; int8_t left,top; uint8_t w,h; uint16_t adv,offset; } monitor_glyph_t;\n'
 h+='static const monitor_glyph_t monitor_glyphs[]={\n'+''.join(' {'+','.join(map(str,g))+'},\n' for g in glyphs)+'};\n'+arr('monitor_glyph_alpha',pixels)
 if variant=='C':
  rad=57;thick=7;pad=rad+2;side=pad*2+1;S=4
  im=Image.new('L',(side*S,side*S));draw=ImageDraw.Draw(im);c=(pad+.5)*S;outer=rad*S;center=rad-thick/2;cap=thick/2
  draw.arc((round(c-outer),round(c-outer),round(c+outer),round(c+outer)),135,405,fill=255,width=round(thick*S))
  for angle in (135,405):
   x=c+center*S*math.cos(math.radians(angle));y=c+center*S*math.sin(math.radians(angle));r=cap*S
   draw.ellipse((round(x-r),round(y-r),round(x+r),round(y+r)),fill=255)
  im=im.resize((side,side),Image.Resampling.LANCZOS);packed=[]
  for y in range(side):
   row=[]
   for x in range(side):
    a=round(im.getpixel((x,y))/17)
    if a:
     angle=(math.degrees(math.atan2(y-pad,x-pad))-135)%360
     if angle>315:angle=0
     row.append((x,a,min(100,max(0,round(angle/2.7)))))
   if row:
    packed.extend([y,len(row)]);last=0
    for x,a,t in row:
     dx=x-last;v=min(dx,31)|(a<<5)|(t<<9);packed.extend([v&255,v>>8])
     if dx>=31:packed.append(x)
     last=x
  caps=[]
  for pct in range(101):
   angle=math.radians(135+pct*2.7);caps.extend([round(pad+center*math.cos(angle)),round(pad+center*math.sin(angle))])
  h+=f'#define MINIMAL_RADIUS {rad}\n#define MINIMAL_PAD {pad}\n#define MINIMAL_RING_WIDTH {thick}\n'
  h+=arr('monitor_ring_packed',packed)+arr('monitor_ring_caps',caps)
 h+='#endif\n';out.write_text(h)
def main():
 p=argparse.ArgumentParser();p.add_argument('--variant',required=True,choices=['C','D']);p.add_argument('--font',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();generate(a.variant,a.font,a.out)
if __name__=='__main__':main()
