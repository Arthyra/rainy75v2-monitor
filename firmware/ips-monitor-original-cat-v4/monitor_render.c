/* Freestanding native RGB565 dashboard: no allocation or hardware I/O. */
#include "monitor_render.h"
#ifdef RAINY_GRAPHIC_C
#include "monitor_assets_c.h"
#else
#include "monitor_assets.h"
#endif
#define RGB(r,g,b) ((uint16_t)(((r)>>3)<<11|((g)>>2)<<5|((b)>>3)))
#define BG RGB(14,29,41)
#define FG RGB(230,242,250)
#define ICE RGB(166,220,233)
#define TRACE RGB(127,199,219)
#define MUT RGB(145,175,191)
#define LABEL RGB(118,146,162)
#define TRACK RGB(48,73,86)
#define LINE RGB(48,70,84)
#define HOT RGB(244,183,122)
#define FILL RGB(24,53,64)
#define NA "\002"
typedef struct { uint16_t *pixels; unsigned row, count; } canvas_t;
static int valid(const monitor_snapshot_t *s,uint32_t mask){return s && (s->valid&mask)==mask;}
static void blend(canvas_t *fb,int x,int y,uint16_t c,unsigned a){
 if((unsigned)x>=320u || (unsigned)y<fb->row || (unsigned)y>=fb->row+fb->count || !a)return;
 uint16_t *p=fb->pixels+((unsigned)y-fb->row)*320u+(unsigned)x; if(a>=15){*p=c;return;}unsigned b=*p,t=15-a;
 unsigned r=(((c>>11)*a+(b>>11)*t+7)/15);
 unsigned g=((((c>>5)&63)*a+((b>>5)&63)*t+7)/15);
 unsigned v=(((c&31)*a+(b&31)*t+7)/15);
 *p=(uint16_t)((r<<11)|(g<<5)|v);
}
static unsigned nib(const uint8_t *p,unsigned i){return (i&1)?p[i/2]&15:p[i/2]>>4;}
static const monitor_glyph_t *glyph(unsigned size,unsigned weight,uint8_t code){
 for(unsigned i=0;i<sizeof(monitor_glyphs)/sizeof(*monitor_glyphs);i++){
  const monitor_glyph_t *g=monitor_glyphs+i;
  if(g->size==size&&g->weight==weight&&g->code==code)return g;
 }return 0;
}
static int width(const char *s,unsigned size,unsigned weight){unsigned n=0;for(;*s;s++){const monitor_glyph_t *g=glyph(size,weight,(uint8_t)*s);if(g)n+=g->adv;}return (int)((n+8)/16);}
static void text(canvas_t *fb,int x,int y,const char *s,unsigned size,unsigned weight,uint16_t color,int anchor,int limit){
 int w=width(s,size,weight),scale=256,asc=0,pen=0;
 if(limit && w>limit && w)scale=limit*256/w;
 int draw_w=(w*scale+128)/256;if(anchor==1)x-=draw_w/2;else if(anchor==2)x-=draw_w;
 for(const char *p=s;*p;p++){const monitor_glyph_t *g=glyph(size,weight,(uint8_t)*p);if(g&&g->h&&-g->top>asc)asc=-g->top;}
 for(;*s;s++){
  const monitor_glyph_t *g=glyph(size,weight,(uint8_t)*s);if(!g)continue;
  int gx=x+(((pen+g->left*16)*scale+2048)/4096),gw=(g->w*scale+128)/256;
  if(!gw&&g->w)gw=1;
  for(unsigned j=0;j<g->h;j++)for(int i=0;i<gw;i++){
   unsigned sx=(unsigned)(i*256/scale);if(sx>=g->w)sx=g->w-1;
   blend(fb,gx+i,y+asc+g->top+(int)j,color,nib(monitor_glyph_alpha+g->offset,j*g->w+sx));}
  pen+=g->adv;
 }
}


#ifdef RAINY_GRAPHIC_C
static void ring(canvas_t *fb,int cx,int cy,int pct){
 const uint8_t *p=monitor_ring_packed,*end=p+sizeof(monitor_ring_packed);
 unsigned capx=pct>0?monitor_ring_caps[pct*2]:0,capy=pct>0?monitor_ring_caps[pct*2+1]:0;
 while(p<end){unsigned y=*p++,n=*p++,x=0;while(n--){unsigned w=p[0]|(unsigned)p[1]<<8;p+=2;
  unsigned dx=w&31u;if(dx==31u)x=*p++;else x+=dx;
  int ax=(int)x-(int)capx,ay=(int)y-(int)capy;
  int filled=pct>0&&((int)(w>>9)<=pct||(pct<100&&4*(ax*ax+ay*ay)<=MINIMAL_RING_WIDTH*MINIMAL_RING_WIDTH));
  blend(fb,cx-MINIMAL_PAD+(int)x,cy-MINIMAL_PAD+(int)y,filled?ICE:TRACK,(w>>5)&15u);
 }}
}

static void dial(canvas_t *fb,const monitor_snapshot_t *s,int cx,int cy,int gpu){
 uint32_t pm=gpu?MONITOR_GPU_PCT:MONITOR_CPU_PCT,tm=gpu?MONITOR_GPU_TEMP:MONITOR_CPU_TEMP;
 int pct=valid(s,pm)?(gpu?s->gpu_pct:s->cpu_pct):-1;
 ring(fb,cx,cy,pct);
 text(fb,cx,cy-14,gpu?"GPU":"CPU",25,700,FG,1,0);
 if(pct<0)text(fb,cx,cy+14,NA,20,700,MUT,1,0);
 if(valid(s,tm)&&(gpu?s->gpu_temp_dc:s->cpu_temp_dc)>=850)
  text(fb,cx,cy+36,"HOT",14,700,HOT,1,0);
}

void monitor_render_rows(uint16_t *pixels,const monitor_state_t *st,uint32_t now,unsigned row,unsigned count){
 (void)now;
 if(!pixels||row>=172u||!count||count>172u-row)return;
 canvas_t c={pixels,row,count};canvas_t *fb=&c;
 const monitor_snapshot_t *s=monitor_state_snapshot(st);
 for(unsigned i=0;i<320u*count;i++)pixels[i]=BG;
 dial(fb,s,83,88,0);dial(fb,s,237,88,1);
}
void monitor_render(uint16_t *p,const monitor_state_t *st,uint32_t now){monitor_render_rows(p,st,now,0,172);}

#else
/* Antialiased rounded rectangle, with a real clipped width; no minimum
 * fill, no fake value. Only edge pixels use integer 4x4 coverage. */
static int inside(int a,int b,int left,int right,int top,int bottom,int r){
 int dx=a<left?left-a:a>right?a-right:0,dy=b<top?top-b:b>bottom?b-bottom:0;
 return dx*dx+dy*dy<=r*r;
}
static void capsule(canvas_t *fb,int x,int y,int w,int h,int clipw,uint16_t color){
 if(w<=0||h<=0)return;
 int r=(w<h?w:h)*4,cr=(clipw<h?clipw:h)*4;
 int left=x*8+r,right=(x+w)*8-r,top=y*8+r,bottom=(y+h)*8-r;
 int cl=x*8+cr,ct=y*8+cr,cb=(y+h)*8-cr,rr=(x+clipw)*8-cr;
 int y0=y>(int)fb->row?y:(int)fb->row,y1=y+h<(int)(fb->row+fb->count)?y+h:(int)(fb->row+fb->count);
 for(int py=y0;py<y1;py++)for(int px=x;px<x+w;px++){
  unsigned cover=0;for(int j=1;j<8;j+=2)for(int i=1;i<8;i+=2){
   int a=px*8+i,b=py*8+j;
   cover+=inside(a,b,left,right,top,bottom,r)&&inside(a,b,cl,rr,ct,cb,cr);
  }
  if(cover)blend(fb,px,py,color,(cover*15+8)/16);
 }
}
static void gauge(canvas_t *fb,const monitor_snapshot_t *s,int y,int gpu){
 int pct=valid(s,gpu?MONITOR_GPU_PCT:MONITOR_CPU_PCT)?(gpu?s->gpu_pct:s->cpu_pct):-1;
 text(fb,18,y+3,gpu?"GPU":"CPU",25,700,FG,0,0);
 if(pct==100)capsule(fb,91,y,211,26,211,ICE);
 else capsule(fb,91,y,211,26,211,TRACK);
 if(pct>0&&pct<100)capsule(fb,91,y,(211*pct+50)/100,26,211,ICE);
 else if(pct<0)text(fb,196,y+12,NA,20,700,MUT,1,0);
 if(valid(s,gpu?MONITOR_GPU_TEMP:MONITOR_CPU_TEMP)&&(gpu?s->gpu_temp_dc:s->cpu_temp_dc)>=850)
  text(fb,18,y+34,"HOT",14,700,HOT,0,0);
}

void monitor_render_rows(uint16_t *pixels,const monitor_state_t *st,uint32_t now,unsigned row,unsigned count){
 (void)now;
 if(!pixels||row>=172u||!count||count>172u-row)return;
 canvas_t c={pixels,row,count};canvas_t *fb=&c;
 const monitor_snapshot_t *s=monitor_state_snapshot(st);
 for(unsigned i=0;i<320u*count;i++)pixels[i]=BG;
 gauge(fb,s,37,0);gauge(fb,s,109,1);
}
void monitor_render(uint16_t *p,const monitor_state_t *st,uint32_t now){monitor_render_rows(p,st,now,0,172);}

#endif
