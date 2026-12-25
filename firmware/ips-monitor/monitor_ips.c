/* SPDX-License-Identifier: MIT
 * Independent monitor-only IPS overlay. The hash-selected stock callback
 * boundaries, LCD_BUSY and surface ownership checks are based on the MIT
 * rainy75v2-tft reference implementation at 7db1f7362571c4c79214d73d11b5dbff317eeb5d.
 * Offline model candidate; no PC hardware writer is provided.
 */
#include <stdint.h>
#include "monitor_state.h"
#include "monitor_render.h"
#define U32(a) (*(volatile uint32_t *)(uintptr_t)(a))
#define U16(a) (*(volatile uint16_t *)(uintptr_t)(a))
#define LCD_BUSY U32(0x20001c6c)
#define CAP_OP 31u
#define CAP_STATUS 0xa7u
#define CAP_VALUE 0x4d52u
#define QUEUED 0u
#define DONE 1u
#define BUSY 2u
#define FORMAT 3u
#define STATUS_BASE 0xd0u
static monitor_state_t state;
static uint8_t pending[56];
static volatile uint8_t pending_ready, exit_requested;
static volatile uint8_t processed_status, processed_valid;
static volatile uint16_t processed_seq;
static uint32_t surface_at,object_at;
static uint8_t visible, dirty, fallback_pending;
extern uint8_t __live_bss_start__, __live_bss_end__;
static uint32_t now_ms(void){return ((uint32_t(*)(void))0x0803a2bbu)();}
static inline void barrier(void){__asm__ volatile("":::"memory");}
static uint16_t rd16(const uint8_t *p){return (uint16_t)(p[0]|(uint16_t)p[1]<<8);}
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
static int valid_surface(uint32_t ptr,uint32_t obj){
 return !LCD_BUSY && obj && ptr>=0x20000000u && ptr<=0x2005f000u-110080u &&
 (ptr&1u)==0 && U32(obj+0x658u)==ptr &&
 U16(0x2003edba)==320u&&U16(0x2003edbc)==172u&&
 !U16(0x2003edbe)&&!U16(0x2003edc0);
}
static int surface_matches(void){
 return surface_at&&object_at==original_object()&&valid_surface(surface_at,object_at);
}
static void original_draw(uint16_t x,uint16_t y,uint16_t w,uint16_t h,const uint8_t *p){
 ((void(*)(uint16_t,uint16_t,uint16_t,uint16_t,const uint8_t*))0x0805d6f3u)(x,y,w,h,p);
}
static void service(uint32_t now){
 if(exit_requested){
  pending_ready=0;monitor_state_init(&state);
  if(visible&&surface_at)fallback_pending=1;visible=dirty=0;processed_valid=0;barrier();exit_requested=0;
  return;
 }
 if(pending_ready){
  barrier();
  monitor_status_t result=monitor_state_ingest(&state,pending,56,now);
  processed_seq=rd16(pending+6);processed_status=(uint8_t)result;processed_valid=1;
  barrier();pending_ready=0;
  dirty=1;
 }
 monitor_state_tick(&state,now);
 if(!monitor_state_snapshot(&state)){
  if(visible&&surface_at)fallback_pending=1;
  visible=dirty=0;
 }else if(fallback_pending){
  fallback_pending=0;dirty=1;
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
  if(p[3]!=13&&(p[3]==1||p[3]==2||p[3]==3||p[3]==4||p[3]==12)){visible=0;fallback_pending=0;surface_at=object_at=0;exit_requested=1;}
  ((void(*)(const uint8_t*,uint16_t))0x080596adu)(p,n);return;
 }
 if(!valid_outer(p,n)){ack(FORMAT,0);return;}
 uint16_t id=rd16(p+5);
 if(id==0&&n==11){ack(CAP_STATUS,CAP_VALUE);return;}
 if(id==2&&n==11){exit_requested=1;ack(DONE,2);return;}
 if(id==3&&n==11){if(pending_ready){ack(BUSY,rd16(pending+6));return;}if(!processed_valid){ack(FORMAT,0);return;}ack(STATUS_BASE|(processed_status&15u),processed_seq);return;}
 if(id!=1||n!=67){ack(FORMAT,id);return;}
 const uint8_t *b=p+8;
 if(b[0]!='R'||b[1]!='7'||b[2]!='5'||b[3]!='M'||b[4]!=1||b[5]!=56||rd16(b+54)!=crc16(b,54)){
  ack(FORMAT,0);return;
 }
 if(pending_ready||exit_requested){ack(BUSY,rd16(b+6));return;}
 for(unsigned i=0;i<56;i++)pending[i]=b[i];
 barrier();pending_ready=1;
 ack(QUEUED,rd16(b+6));
}
void rainy_hook_gui(void){
 if(!visible)((void(*)(void))0x0802dca9u)();
}
void rainy_hook_misc(void){
 if(!visible)((void(*)(void))0x0805b031u)();
}
void rainy_hook_cached_draw(uint16_t x,uint16_t y,uint16_t w,uint16_t h,const uint8_t *p){
 uint32_t ptr=(uint32_t)(uintptr_t)p,obj=original_object();
 if(!x&&!y&&w==320&&h==172&&!exit_requested&&monitor_state_snapshot(&state)&&valid_surface(ptr,obj)){
  surface_at=ptr;object_at=obj;
  monitor_render((uint16_t *)(uintptr_t)ptr,&state,now_ms());
  visible=1;dirty=0;
 }else if(fallback_pending&&!x&&!y&&w==320&&h==172){
  /* A new stock full frame restored native contents. Do not cover it. */
  fallback_pending=0;surface_at=object_at=0;
 }else if(visible){
  /* A stock partial draw is never silently discarded; redraw the monitor
   * at the next idle worker turn if its complete borrowed surface survives. */
  dirty=1;
 }
 original_draw(x,y,w,h,p);
}
void rainy_hook_image(void){
 uint32_t now=now_ms();
 service(now);
 ((void(*)(void))0x0805b245u)();
 if(dirty&&monitor_state_snapshot(&state)&&surface_matches()){
  monitor_render((uint16_t *)(uintptr_t)surface_at,&state,now);
  visible=1;dirty=0;
  original_draw(0,0,320,172,(const uint8_t *)(uintptr_t)surface_at);
 }else if(fallback_pending){
  /* If stock decoding has no new frame, clear stale readings on the last
   * still-owned idle surface once, then leave all further draws to stock. */
  if(surface_matches()){
   monitor_render((uint16_t *)(uintptr_t)surface_at,&state,now);
   original_draw(0,0,320,172,(const uint8_t *)(uintptr_t)surface_at);
   fallback_pending=0;surface_at=object_at=0;
  }else if(!LCD_BUSY){
   fallback_pending=0;surface_at=object_at=0;
  }
 }
}
/* Clang emits this standard EABI helper for zero-initialized local arrays.
 * The byte loop has no other runtime dependency. */
void __aeabi_memclr4(void *p,unsigned n){
 volatile uint8_t *q=(volatile uint8_t *)p;while(n--)*q++=0;
}
