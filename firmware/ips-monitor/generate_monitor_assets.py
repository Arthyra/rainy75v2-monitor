"""Generate only compact glyph/ring/logo masks from the approved renderer.
Run from repository root with Python/Pillow; Quicksand is OFL licensed.
"""
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont
import sys
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'src'))
from rainy75v2_monitor.iceblue import _background
font_path=root/'src/rainy75v2_monitor/fonts/Quicksand-Variable.ttf'
sets=[
 (10,700,'0123456789.%USBGTACPN?—'),
 (10,620,'%NUM'),
 (17,700,'0123456789:—'),
 (26,700,'0123456789—'),
 (22,700,'0123456789—'),
 (13,700,'0123456789.W °CGHz-—'),
 (12,700,'0123456789./G<—'),
 (8,620,'VRAM'),
 (9,620,'60s'),
 (10,620,'RAMDOWNUP'),
 (14,700,'0123456789./ GBKMTs—'),
]
# Native glyph codes 1=degree, 2=em dash.
def code(c): return 1 if c=='°' else 2 if c=='—' else ord(c)
glyphs=[]; pixels=[]
for size,weight,chars in sets:
 f=ImageFont.truetype(str(font_path),size);f.set_variation_by_axes([weight])
 for c in sorted(set(chars),key=code):
  if any(g[:3]==(size,weight,code(c)) for g in glyphs):continue
  l,t,r,b=f.getbbox(c,anchor='ls');w,h=r-l,b-t
  mask=Image.new('L',(max(1,w),max(1,h)));ImageDraw.Draw(mask).text((-l,-t),c,font=f,anchor='ls',fill=255)
  vals=[(v+8)//17 for v in mask.getdata()][:w*h]
  offset=len(pixels);pixels.extend((vals[i]<<4)|(vals[i+1] if i+1<len(vals) else 0) for i in range(0,len(vals),2))
  glyphs.append((size,weight,code(c),l,t,w,h,round(f.getlength(c)*16),offset))
# Use reference supersampled logo for exact shape; isolate alpha via red channel.
logo=_background().resize((320,172),Image.Resampling.LANCZOS).crop((5,2,34,26))
logo_pixels=[max(0,min(15,round((p[0]-14)/(166-14)*15))) for p in logo.getdata()]
logo_data=[(logo_pixels[i]<<4)|(logo_pixels[i+1] if i+1<len(logo_pixels) else 0) for i in range(0,len(logo_pixels),2)]
# Compact angle/coverage annulus, rendered as native one-pixel samples.
im=Image.new('L',(72*4,72*4)); d=ImageDraw.Draw(im)
d.arc(tuple(round(n*4) for n in (36-32.5,36-32.5,36+32.5,36+32.5)),135,405,fill=255,width=round(5.1*4))
im=im.resize((72,72),Image.Resampling.LANCZOS)
ring=[]
for y in range(72):
 for x in range(72):
  a=round(im.getpixel((x,y))/17)
  if a:
   angle=(math.degrees(math.atan2(y+.5-36,x+.5-36))-135)%360
   if angle>300:angle=0
   thresh=min(100,max(0,round(angle/2.7)))
   ring.append((x,y,a,thresh))
def array(name,items,typ='uint8_t'):
 return f'static const {typ} {name}[] = {{\n'+''.join(' '+','.join(str(v) for v in items[i:i+24])+',\n' for i in range(0,len(items),24))+'};\n'
out='/* Generated from Quicksand OFL font and approved iceblue geometry. */\n#ifndef MONITOR_ASSETS_H\n#define MONITOR_ASSETS_H\n'
out+='typedef struct { uint8_t size; uint16_t weight; uint8_t code; int8_t left,top; uint8_t w,h; uint16_t adv,offset; } monitor_glyph_t;\n'
out+='static const monitor_glyph_t monitor_glyphs[] = {\n'+''.join(' {'+','.join(map(str,g))+'},\n' for g in glyphs)+'};\n'
out+=array('monitor_glyph_alpha',pixels)+array('monitor_logo_alpha',logo_data)+array('monitor_ring_pixels',[v for row in ring for v in row])+'#endif\n'
Path(__file__).with_name('monitor_assets.h').write_text(out,encoding='ascii',newline='\n')
print('glyph alpha bytes',len(pixels),'glyph records',len(glyphs),'logo bytes',len(logo_data),'ring bytes',len(ring)*4)
