"""Lossless row/delta pack of existing original monitor antialias ring table."""
import re,sys,itertools
from pathlib import Path
p=Path(sys.argv[1]);s=p.read_text();a=re.search(r'monitor_ring_pixels\[\]\s*=\s*\{([^}]+)\}',s,re.S)
v=list(map(int,re.findall(r'\d+',a[1])));pts=[tuple(v[i:i+4]) for i in range(0,len(v),4)]
assert pts==sorted(pts,key=lambda p:(p[1],p[0]))
data=[]
for y,it in itertools.groupby(pts,key=lambda p:p[1]):
 row=list(it);data.extend((y,len(row)));last=0
 for x,_,alpha,pct in row:
  dx=x-last;assert 0<=alpha<16 and 0<=pct<128 and dx>=0
  word=min(dx,31)|(alpha<<5)|(pct<<9);data.extend((word&255,word>>8))
  if dx>=31:data.append(x)
  last=x
# Independent exact reconstruction and comparison.
i=0;decoded=[]
while i<len(data):
 y,n=data[i:i+2];i+=2;x=0
 for _ in range(n):
  w=data[i]|data[i+1]<<8;i+=2;dx=w&31
  if dx==31:x=data[i];i+=1
  else:x+=dx
  decoded.append((x,y,(w>>5)&15,w>>9))
assert decoded==pts
s=s[:a.start()]+ 'monitor_ring_packed[] = {\n'+ '\n'.join(' '+','.join(map(str,data[i:i+24]))+',' for i in range(0,len(data),24))+'\n}'+s[a.end():]
p.write_text(s);print(len(v),len(data))
