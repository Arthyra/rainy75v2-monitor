#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "monitor_render.h"
extern void monitor_render_original(uint16_t *,const monitor_state_t *,uint32_t);
static uint16_t old[320*172],new[320*172],strip[320*4+2];
static void compare(monitor_state_t *s,uint32_t t){
 monitor_render_original(old,s,t); monitor_render(new,s,t);
 assert(!memcmp(old,new,sizeof(old)));
 for(unsigned y=0;y<172;y+=4){
  strip[0]=strip[320*4+1]=0xA55A;
  monitor_render_rows(strip+1,s,t,y,4);
  assert(strip[0]==0xA55A&&strip[320*4+1]==0xA55A);
  assert(!memcmp(old+320*y,strip+1,320*4*2));
 }
}
int main(void){
 monitor_state_t s;monitor_state_init(&s);
 compare(&s,1000);
 uint8_t body[56]={0x52,0x37,0x35,0x4d,0x01,0x38,0x34,0x12,0xef,0xcd,0xab,0x89,0xff,0xff,0x07,0x00,0x4a,0x60,0x9e,0x02,0x66,0x03,0xa4,0x01,0x1a,0x04,0xd8,0x0e,0x80,0x02,0x20,0x03,0x60,0x09,0x80,0x0c,0x87,0xd6,0x12,0x00,0x00,0xf0,0x05,0x00,0x3e,0x00,0x06,0x17,0x3b,0x3a,0x98,0xba,0xdc,0xfe,0xc8,0xfc};
 for(unsigned i=0;i<13;i++){
  body[6]=i;body[7]=0;body[16]=(i*7)%101;body[17]=100-i*5;
  uint32_t tm=i*5000;for(unsigned j=0;j<4;j++)body[50+j]=tm>>(8*j);
  uint16_t crc=monitor_crc16(body,54);body[54]=crc;body[55]=crc>>8;
  assert(monitor_state_ingest(&s,body,sizeof(body),1000+tm)==MONITOR_OK);compare(&s,1000+tm);
 }
 monitor_state_tick(&s,76000);compare(&s,76000);
 puts("15 scenes: original full renderer equals new full and all 43 independent strips, all guard pixels intact");
}
