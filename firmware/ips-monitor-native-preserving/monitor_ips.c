/* Separate native-preserving wallpaper monitor experiment. Offline only.
 * No stock framebuffer mutation. The stock callback boundary and exact
 * memory locations derive from independently tested hash-selected 0.02 APP.
 */
#include <stdint.h>
#include "monitor_state.h"
#include "monitor_render.h"
#define U32(a) (*(volatile uint32_t *)(uintptr_t)(a))
#define U16(a) (*(volatile uint16_t *)(uintptr_t)(a))
#define LCD_BUSY U32(0x20001c6c)
#define CAP_OP 31u
#define CAP_STATUS 0xa7u
#define CAP_VALUE 0x4d53u /* distinct from old implicit-takeover candidate */
#define ENTER_STATUS 0xa8u
#define QUEUED 0u
#define DONE 1u
#define BUSY 2u
#define FORMAT 3u
#define UNARMED 4u
#define STATUS_BASE 0xd0u
#define STRIP_ROWS 4u
static monitor_state_t state,frame_state;
static uint16_t strip[320u*STRIP_ROWS] __attribute__((aligned(4)));
static uint8_t pending[56];
static volatile uint8_t pending_ready, exit_requested, enter_requested;
static volatile uint8_t processed_status, processed_valid, armed;
static volatile uint16_t processed_seq;
static volatile uint32_t session;
static uint32_t surface_at,object_at,armed_at,frame_at;
static uint16_t next_y;
static uint8_t dirty, rendering;
static volatile uint8_t overlay_drawn, restore_pending;
extern uint8_t __live_bss_start__, __live_bss_end__;
static uint32_t now_ms(void){return ((uint32_t(*)(void))0x0803a2bbu)();}
static inline void barrier(void){__asm__ volatile("":::"memory");}
static uint16_t rd16(const uint8_t *p){return (uint16_t)(p[0]|(uint16_t)p[1]<<8);}
static uint32_t rd32(const uint8_t *p){return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static uint16_t crc16(const uint8_t *p,unsigned n){
 uint16_t c=0xffff;
 while(n--){c^=(uint16_t)((uint16_t)*p++<<8);for(unsigned i=0;i<8;i++)c=(uint16_t)((c<<1)^(c&0x8000u?0x1021u:0u));}
 return c;
}
static int valid_outer(const uint8_t *p,unsigned n){
 unsigned sum=0;
 if(n<11||n>241||p[0]!=0xbe||p[1]!=0x1a||p[2]!=n||p[7]!=0||p[n-1]!=0xed)return 0;
 for(unsigned i=3;i<n-3;i++)sum+=p[i];
 return (uint16_t)sum==rd16(p+n-3);
}
static void ack(unsigned code,uint16_t seq){
 uint8_t p[8]={0xbe,0x1a,8,13,(uint8_t)code,(uint8_t)seq,(uint8_t)(seq>>8),0xed};
 for(unsigned i=0;i<8;i++){
  unsigned spin=4096;
  while(spin&&!(U32(0x40004c00)&0x40u))spin--;
  if(!spin)return;
  U32(0x40004c04)=p[i];
 }
}
static uint32_t original_object(void){
 uint32_t o=U32(0x2003ede8);
 return o>=0x20000000u&&o<=0x2005f000u-0x65cu?o:0;
}
static int owned_surface(uint32_t ptr,uint32_t obj){
 return obj&&ptr>=0x20000000u&&ptr<=0x2005f000u-110080u&&
 (ptr&1u)==0&&U32(obj+0x658u)==ptr&&U16(0x2003edba)==320u&&U16(0x2003edbc)==172u&&
 !U16(0x2003edbe)&&!U16(0x2003edc0);
}
static int surface_matches(void){
 return surface_at&&object_at==original_object()&&owned_surface(surface_at,object_at);
}
static void original_draw(uint16_t x,uint16_t y,uint16_t w,uint16_t h,const uint8_t *p){
 ((void(*)(uint16_t,uint16_t,uint16_t,uint16_t,const uint8_t*))0x0805d6f3u)(x,y,w,h,p);
}
static void clear_surface(void){surface_at=object_at=0;overlay_drawn=restore_pending=0;}
static void disarm(int restore){
 armed=0;enter_requested=0;pending_ready=0;processed_valid=0;session=0;
 dirty=rendering=0;next_y=0;
 monitor_state_init(&state);
 if(restore&&overlay_drawn&&surface_matches())restore_pending=1;
 else clear_surface();
}
/* Mode-changing UART handler may run between worker iterations. It disarms
 * immediately, before invoking stock. No subsequent monitor strip may be
 * issued unless another explicit ENTER arrives. The native command owns
 * restoration; never draw a stale prior wallpaper over its result. */
static void request_native_exit(void){
 armed=0;enter_requested=0;pending_ready=0;session=0;exit_requested=2;
}
static void service(uint32_t now){
 if(exit_requested){
  uint8_t reason=exit_requested;
  disarm(reason==1);
  barrier();exit_requested=0;return;
 }
 if(enter_requested){
  monitor_state_init(&state);
  clear_surface();dirty=rendering=processed_valid=0;next_y=0;
  armed_at=now;armed=1;barrier();enter_requested=0;
 }
 if(!armed)return;
 if(surface_at&&!surface_matches()){disarm(0);return;}
 if(pending_ready){
  barrier();
  monitor_status_t result=monitor_state_ingest(&state,pending,56,now);
  processed_seq=rd16(pending+6);processed_status=(uint8_t)result;processed_valid=1;
  barrier();pending_ready=0;
  if(result==MONITOR_OK)dirty=1;
 }
 monitor_state_tick(&state,now);
 /* A new full wallpaper observation is mandatory after ENTER. Without it,
  * expire the armed-but-pending intent even if host keeps streaming. */
 if((!surface_at&&(uint32_t)(now-armed_at)>=MONITOR_STALE_MS)||
    (!monitor_state_snapshot(&state)&&(uint32_t)(now-armed_at)>=MONITOR_STALE_MS)){
  disarm(1);return;
 }
}
int rainy_hook_start(void){
 for(volatile uint8_t *p=&__live_bss_start__;p<&__live_bss_end__;p++)*p=0;
 monitor_state_init(&state);
 return ((int(*)(void))0x0807a601u)();
}
void rainy_hook_ips(const uint8_t *p,uint16_t n){
 if(!p||n<4)return;
 if(p[3]!=13||n<5||p[4]!=CAP_OP){
  if(p[3]!=13&&(p[3]==1||p[3]==2||p[3]==3||p[3]==4||p[3]==12))request_native_exit();
  ((void(*)(const uint8_t*,uint16_t))0x080596adu)(p,n);return;
 }
 if(!valid_outer(p,n)){ack(FORMAT,0);return;}
 uint16_t id=rd16(p+5);
 if(id==0&&n==11){ack(CAP_STATUS,CAP_VALUE);return;}
 if(id==2&&n==11){if(!exit_requested)exit_requested=1;armed=0;enter_requested=0;pending_ready=0;ack(DONE,2);return;}
 if(id==3&&n==11){if(!armed&&!enter_requested){ack(UNARMED,0);return;}if(pending_ready){ack(BUSY,rd16(pending+6));return;}if(!processed_valid){ack(FORMAT,0);return;}ack(STATUS_BASE|(processed_status&15u),processed_seq);return;}
 if(id==4&&n==15){
  uint32_t s=rd32(p+8);
  if(!s){ack(FORMAT,4);return;}
  if(armed||enter_requested||exit_requested||restore_pending||overlay_drawn||LCD_BUSY){ack(BUSY,4);return;}
  session=s;barrier();enter_requested=1;ack(ENTER_STATUS,CAP_VALUE);return;
 }
 if(id!=1||n!=67){ack(FORMAT,id);return;}
 const uint8_t *b=p+8;
 if(b[0]!='R'||b[1]!='7'||b[2]!='5'||b[3]!='M'||b[4]!=1||b[5]!=56||rd16(b+54)!=crc16(b,54)){
  ack(FORMAT,0);return;
 }
 if((!armed&&!enter_requested)||exit_requested||rd32(b+8)!=session){ack(UNARMED,rd16(b+6));return;}
 if(pending_ready){ack(BUSY,rd16(b+6));return;}
 for(unsigned i=0;i<56;i++)pending[i]=b[i];
 barrier();pending_ready=1;ack(QUEUED,rd16(b+6));
}
/* All stock GUI/audio/animation callbacks keep running, including when armed.
 * Only known wallpaper full-frame cached-draw can be covered. */
void rainy_hook_gui(void){((void(*)(void))0x0802dca9u)();}
void rainy_hook_misc(void){((void(*)(void))0x0805b031u)();}
/* Exact stock LVGL native animation draw-event call 0x0805c2be.
 * This is not the stock renderer itself; all six arguments pass unchanged.
 * Even if old wallpaper object survives, a native widget draw wins. */
void rainy_hook_native_draw(uint32_t a,uint32_t b,uint32_t c,uint32_t d,uint32_t e,uint32_t f){
 if(armed||enter_requested||overlay_drawn||restore_pending){
  disarm(0);
 }
 ((void(*)(uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t))0x0805eab1u)(a,b,c,d,e,f);
}
void rainy_hook_cached_draw(uint16_t x,uint16_t y,uint16_t w,uint16_t h,const uint8_t *p){
 uint32_t ptr=(uint32_t)(uintptr_t)p,obj=original_object();
 int full=!x&&!y&&w==320&&h==172;
 if(full&&!LCD_BUSY&&owned_surface(ptr,obj)&&!exit_requested&&armed){
  if(surface_at&&(surface_at!=ptr||object_at!=obj)){
   disarm(0);original_draw(x,y,w,h,p);return;
  }
  int first=!surface_at;
  surface_at=ptr;object_at=obj;
  if(monitor_state_snapshot(&state)){
   /* No write to p. Preserve the stock decoded buffer & stock decoder.
    * A native full frame refresh would cover monitor; defer only this
    * exact known wallpaper draw until exit. */
   if(first)dirty=1;
   return;
  }
 }else if(armed){
  /* Any other cached draw indicates uncertain native ownership. */
  disarm(0);
 }
 if(restore_pending&&full){clear_surface();}
 original_draw(x,y,w,h,p);
}
void rainy_hook_image(void){
 uint32_t now=now_ms();
 service(now);
 ((void(*)(void))0x0805b245u)();
 if(exit_requested||LCD_BUSY)return;
 if(restore_pending){
  if(surface_matches())original_draw(0,0,320,172,(const uint8_t *)(uintptr_t)surface_at);
  clear_surface();return;
 }
 if(!armed||!surface_matches()||!monitor_state_snapshot(&state))return;
 if(!rendering&&dirty){
  frame_state=state;frame_at=now;next_y=0;rendering=1;dirty=0;
 }
 if(!rendering)return;
 unsigned rows=172u-next_y;if(rows>STRIP_ROWS)rows=STRIP_ROWS;
 monitor_render_rows(strip,&frame_state,frame_at,next_y,rows);
 /* No strip reuse until real stock LCD_BUSY clears. No original framebuffer
  * writes anywhere. Recheck asynchronous exit and ownership before DMA. */
 if(!armed||exit_requested||LCD_BUSY||!surface_matches()){
  if(armed&&!surface_matches())disarm(0);
  return;
 }
 original_draw(0,next_y,320,(uint16_t)rows,(const uint8_t *)strip);
 overlay_drawn=1;
 next_y=(uint16_t)(next_y+rows);
 if(next_y==172u){rendering=0;next_y=0;}
}
void __aeabi_memclr4(void *p,unsigned n){volatile uint8_t *q=(volatile uint8_t *)p;while(n--)*q++=0;}
void __aeabi_memcpy4(void *d,const void *s,unsigned n){volatile uint8_t *q=(volatile uint8_t *)d;const uint8_t *p=s;while(n--)*q++=*p++;}
