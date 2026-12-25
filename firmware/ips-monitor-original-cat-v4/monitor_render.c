/* Freestanding native RGB565 dashboard: no allocation or hardware I/O. */
#include "monitor_render.h"
#include "monitor_assets.h"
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
typedef struct { char s[32]; unsigned n; } str_t;
typedef struct { uint16_t *pixels; unsigned row, count; } canvas_t;
static void put(str_t *s,char c){ if(s->n+1<sizeof(s->s)){s->s[s->n++]=c;s->s[s->n]=0;} }
static void cat(str_t *s,const char *t){while(*t)put(s,*t++);}
static void num(str_t *s,uint32_t n){char tmp[10];unsigned i=0;do{tmp[i++]=(char)('0'+n%10);n/=10;}while(n);while(i)put(s,tmp[--i]);}
static void one(str_t *s,uint32_t v){num(s,v/10);put(s,'.');put(s,(char)('0'+v%10));}
static void integer(str_t *s,int32_t v){if(v<0){put(s,'-');v=-v;}num(s,(uint32_t)v);}
static int valid(const monitor_snapshot_t *s,uint32_t mask){return s && (s->valid&mask)==mask;}
static void blend(canvas_t *fb,int x,int y,uint16_t c,unsigned a){
 if((unsigned)x>=320u || (unsigned)y<fb->row || (unsigned)y>=fb->row+fb->count || !a)return;
 uint16_t *p=fb->pixels+((unsigned)y-fb->row)*320u+(unsigned)x; if(a>=15){*p=c;return;}unsigned b=*p,t=15-a;
 unsigned r=(((c>>11)*a+(b>>11)*t+7)/15);
 unsigned g=((((c>>5)&63)*a+((b>>5)&63)*t+7)/15);
 unsigned v=(((c&31)*a+(b&31)*t+7)/15);
 *p=(uint16_t)((r<<11)|(g<<5)|v);
}
static void rect(canvas_t *fb,int x,int y,int w,int h,uint16_t c){int j0=y<(int)fb->row?(int)fb->row-y:0;int j1=y+h>(int)(fb->row+fb->count)?(int)(fb->row+fb->count)-y:h;for(int j=j0;j<j1;j++)for(int i=0;i<w;i++)blend(fb,x+i,y+j,c,15);}
static void hline(canvas_t *fb,int x,int y,int w,uint16_t c){rect(fb,x,y,w,1,c);}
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
static void ring(canvas_t *fb,int cx,int pct){
 const uint8_t *p=monitor_ring_packed,*end=p+sizeof(monitor_ring_packed);
 while(p<end){unsigned y=*p++,n=*p++,x=0;while(n--){unsigned w=p[0]|(unsigned)p[1]<<8;p+=2;
  unsigned dx=w&31u;if(dx==31u)x=*p++;else x+=dx;
  blend(fb,cx-36+(int)x,66-36+(int)y,pct>0&&(int)(w>>9)<=pct?ICE:TRACK,(w>>5)&15u);
 }}

}
static void dot(canvas_t *fb,int x,int y){blend(fb,x,y,ICE,15);blend(fb,x-1,y,ICE,10);blend(fb,x+1,y,ICE,10);blend(fb,x,y-1,ICE,10);blend(fb,x,y+1,ICE,10);}
static void chart(canvas_t *fb,const monitor_state_t *st,int x,int gpu,uint32_t now){
 hline(fb,x+1,120,143,RGB(32,55,71));hline(fb,x+1,132,143,LINE);
 uint32_t mask=gpu?MONITOR_GPU_PCT:MONITOR_CPU_PCT;int prevx=-1,prevy=0;uint32_t last=0;
 for(size_t i=0;i<monitor_state_history_count(st);i++){
  const monitor_history_point_t *p=monitor_state_history(st,i);if(!p)continue;
  uint32_t age=now-p->at_ms;if(age>60000u||!(p->valid&mask)){prevx=-1;continue;}
  int px=x+143-(int)((age*142u+30000u)/60000u);
  int py=132-(27*(gpu?p->gpu_pct:p->cpu_pct)+50)/100;
  if(prevx>=0&&p->at_ms-last<=12500u&&px>prevx){
   for(int j=prevx;j<=px;j++){int yy=prevy+(py-prevy)*(j-prevx)/(px-prevx);rect(fb,j,yy,1,132-yy,FILL);blend(fb,j,yy,TRACE,15);}
  } else dot(fb,px,py);
  prevx=px;prevy=py;last=p->at_ms;
 }
 if(prevx>=0)dot(fb,prevx,prevy);
 text(fb,x+1,96,"60s",9,620,LABEL,0,0);
}
static void pair(str_t *out,uint16_t used,uint16_t total,int vram){
 if(vram){if(used&&used<5)cat(out,"<0.1");else one(out,(used+5u)/10u);}
 else num(out,(used+50u)/100u);
 put(out,'/');unsigned t=(total+5u)/10u;if(t%10)one(out,t);else num(out,t/10);
 cat(out,vram?"G":" GB");
}
static void rate(str_t *out,uint32_t v){
 const char *units[]={" B/s"," KB/s"," MB/s"," GB/s"};unsigned i=0;uint32_t scale=1;
 while(i<3&&v/scale>=1024u){scale*=1024u;i++;}
 uint32_t whole=v/scale,rem=v%scale;
 if(whole<10&&rem&&scale>=16u){uint32_t dec=(uint32_t)(((rem/16u)*10u+scale/32u)/(scale/16u));if(dec==10){whole++;dec=0;}one(out,whole*10+dec);}
 else num(out,whole+(rem>=((scale+1u)/2u)));
 cat(out,units[i]);
}
static void dial(canvas_t *fb,const monitor_snapshot_t *s,const monitor_state_t *st,int x,int gpu,uint32_t now){
 uint32_t pm=gpu?MONITOR_GPU_PCT:MONITOR_CPU_PCT,tm=gpu?MONITOR_GPU_TEMP:MONITOR_CPU_TEMP,wm=gpu?MONITOR_GPU_POWER:MONITOR_CPU_POWER;
 int pct=valid(s,pm)?(gpu?s->gpu_pct:s->cpu_pct):-1;int cx=x+33;
 ring(fb,cx,pct);text(fb,cx,46,gpu?"GPU":"CPU",10,700,MUT,1,0);
 str_t buf={{0},0};
 if(pct<0)text(fb,cx,59,NA,26,700,FG,1,0);
 else {num(&buf,(uint32_t)pct);unsigned size=pct==100?22:26;int n=width(buf.s,size,700),p=width("%",10,620),left=cx-(n+p+2)/2;text(fb,left,59,buf.s,size,700,FG,0,0);text(fb,left+n+2,72,"%",10,620,MUT,0,0);}
 buf.n=0;buf.s[0]=0;int temp=valid(s,tm)?(gpu?s->gpu_temp_dc:s->cpu_temp_dc):-10000;
 if(temp!=-10000){integer(&buf,(temp+(temp>=0?5:-5))/10);cat(&buf,"\001C");}else cat(&buf,NA);
 text(fb,x+142,36,buf.s,13,700,temp>=850?HOT:FG,2,70);
 buf.n=0;buf.s[0]=0;
 if(valid(s,wm)){num(&buf,((gpu?s->gpu_power_dw:s->cpu_power_dw)+5u)/10u);cat(&buf," W");}else cat(&buf,NA);
 text(fb,x+142,57,buf.s,13,700,FG,2,70);
 buf.n=0;buf.s[0]=0;
 if(gpu){text(fb,x+70,81,"VRAM",8,620,LABEL,0,0);if(valid(s,MONITOR_VRAM_USED|MONITOR_VRAM_TOTAL))pair(&buf,s->vram_used_cgib,s->vram_total_cgib,1);else cat(&buf,NA);}
 else if(valid(s,MONITOR_CPU_FREQ)){one(&buf,(s->cpu_freq_mhz+50u)/100u);cat(&buf," GHz");}else cat(&buf,NA);
 text(fb,x+142,78,buf.s,gpu?12:13,700,FG,2,gpu?46:72);chart(fb,st,x,gpu,now);
}
void monitor_render_rows(uint16_t *pixels,const monitor_state_t *st,uint32_t now,unsigned row,unsigned count){
 if(!pixels||row>=172u||!count||count>172u-row)return;
 canvas_t c={pixels,row,count};canvas_t *fb=&c;
 const monitor_snapshot_t *s=monitor_state_snapshot(st);
 for(unsigned i=0;i<320u*count;i++)pixels[i]=BG;
 for(unsigned y=0;y<24;y++)for(unsigned x=0;x<29;x++)blend(fb,5+x,2+y,ICE,nib(monitor_logo_alpha,y*29+x));
 hline(fb,10,27,301,LINE);hline(fb,10,139,301,LINE);
 const char *modes[]={"2.4G","USB","BT1","BT2","BT3"};
 text(fb,39,8,valid(s,MONITOR_MODE)&&s->mode<5?modes[s->mode]:NA,10,700,MUT,0,32);
 hline(fb,74,9,15,MUT);hline(fb,74,17,15,MUT);rect(fb,73,10,1,7,MUT);rect(fb,89,10,1,7,MUT);rect(fb,90,11,2,4,MUT);
 str_t buf={{0},0};
 if(valid(s,MONITOR_BATTERY)){rect(fb,75,11,(12*s->battery_pct+50)/100,5,ICE);num(&buf,s->battery_pct);put(&buf,'%');}else cat(&buf,NA);
 text(fb,94,8,buf.s,10,700,FG,0,0);
 if(valid(s,MONITOR_CAPS)&&(s->flags&2))text(fb,142,8,"CAPS",10,700,ICE,0,0);
 if(valid(s,MONITOR_NUM)&&(s->flags&4))text(fb,177,8,"NUM",10,620,MUT,0,0);
 buf.n=0;buf.s[0]=0;
 if(valid(s,MONITOR_TIME)){if(s->hour<10)put(&buf,'0');num(&buf,s->hour);put(&buf,':');if(s->minute<10)put(&buf,'0');num(&buf,s->minute);}else cat(&buf,NA);
 text(fb,309,5,buf.s,17,700,FG,2,70);
 dial(fb,s,st,10,0,now);dial(fb,s,st,166,1,now);
 const char *titles[]={"RAM","DOWN","UP"};int xs[]={10,124,222},limits[]={105,90,90};
 for(int i=0;i<3;i++){buf.n=0;buf.s[0]=0;text(fb,xs[i],143,titles[i],10,620,LABEL,0,0);
 if(i==0&&valid(s,MONITOR_RAM_USED|MONITOR_RAM_TOTAL))pair(&buf,s->ram_used_cgib,s->ram_total_cgib,0);
 else if(i==1&&valid(s,MONITOR_DOWN))rate(&buf,s->down_bps);
 else if(i==2&&valid(s,MONITOR_UP))rate(&buf,s->up_bps);else cat(&buf,NA);
 text(fb,xs[i],155,buf.s,14,700,FG,0,limits[i]);}
}

void monitor_render(uint16_t *pixels,const monitor_state_t *st,uint32_t now){monitor_render_rows(pixels,st,now,0,172);}
