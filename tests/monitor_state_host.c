/* Host-only assertion harness; no device interaction. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "monitor_state.h"
#include "monitor_fixture.h"

static void set16(uint8_t *p,uint16_t v) {
    p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8);
}
static void set32(uint8_t *p,uint32_t v) {
    unsigned i;
    for(i=0;i<4;++i) p[i]=(uint8_t)(v>>(8*i));
}
static void fix_crc(uint8_t *p) { set16(p+54,monitor_crc16(p,54)); }
static void make(uint8_t *p,uint16_t seq,uint32_t session,uint32_t sample) {
    memcpy(p,monitor_fixture,MONITOR_BODY_SIZE);
    set16(p+6,seq); set32(p+8,session); set32(p+50,sample); fix_crc(p);
}
int main(void) {
    monitor_state_t state;
    const monitor_snapshot_t *s;
    const monitor_history_point_t *point;
    uint8_t b[MONITOR_BODY_SIZE];
    size_t i;
    assert(monitor_crc16((const uint8_t*)"123456789",9)==0x29b1);
    monitor_state_init(&state);
    assert(monitor_state_snapshot(&state)==NULL);
    assert(monitor_state_history_count(&state)==0);
    assert(monitor_state_ingest(&state,monitor_fixture,55,100)==MONITOR_BAD_LENGTH);
    assert(monitor_state_ingest(&state,NULL,56,100)==MONITOR_BAD_LENGTH);
    assert(monitor_state_ingest(&state,monitor_fixture,56,100)==MONITOR_OK);
    s=monitor_state_snapshot(&state);
    assert(s && s->valid==MONITOR_VALID_MASK && s->seq==0x1234 &&
           s->session==0x89abcdefu && s->sample_ms==0xfedcba98u);
    assert(s->cpu_pct==74 && s->gpu_pct==96 && s->cpu_temp_dc==670 && s->gpu_temp_dc==870);
    assert(s->cpu_power_dw==420 && s->gpu_power_dw==1050 && s->cpu_freq_mhz==3800);
    assert(s->vram_used_cgib==640 && s->vram_total_cgib==800 &&
           s->ram_used_cgib==2400 && s->ram_total_cgib==3200);
    assert(s->down_bps==1234567u && s->up_bps==389120u &&
           s->battery_pct==62 && s->mode==0 && s->flags==6);
    assert(s->hour==23 && s->minute==59 && s->second==58);
    point=monitor_state_history(&state,0);
    assert(point && point->at_ms==100 && point->cpu_pct==74 && point->gpu_pct==96);
    assert(point->valid==(MONITOR_CPU_PCT|MONITOR_GPU_PCT));
    assert(monitor_state_history(&state,1)==NULL);
    assert(monitor_state_ingest(&state,monitor_fixture,56,101)==MONITOR_DUPLICATE);
    assert(state.last_rx_ms==100 && monitor_state_history_count(&state)==1);
    make(b,0x1233,0x89abcdefu,0xfedcba99u);
    assert(monitor_state_ingest(&state,b,56,110)==MONITOR_OUT_OF_ORDER);
    make(b,0x1235,0x89abcdefu,0xfedcba97u);
    assert(monitor_state_ingest(&state,b,56,110)==MONITOR_OUT_OF_ORDER);
    make(b,0x1235,1u,1u);
    assert(monitor_state_ingest(&state,b,56,14999)==MONITOR_SESSION_BUSY);
    monitor_state_tick(&state,15099);
    assert(monitor_state_snapshot(&state)!=NULL);
    monitor_state_tick(&state,15100);
    assert(monitor_state_snapshot(&state)==NULL && monitor_state_history_count(&state)==0);
    assert(monitor_state_ingest(&state,monitor_fixture,56,15101)==MONITOR_DUPLICATE);
    assert(monitor_state_ingest(&state,b,56,15102)==MONITOR_OK);
    assert(monitor_state_snapshot(&state)->session==1u);
    /* Invalid packets must not refresh or replace an active snapshot. */
    make(b,0x1236,1u,2u); b[0]='X'; fix_crc(b);
    assert(monitor_state_ingest(&state,b,56,15103)==MONITOR_BAD_HEADER);
    make(b,0x1236,1u,2u); b[18]^=1u;
    assert(monitor_state_ingest(&state,b,56,15103)==MONITOR_BAD_CRC);
    make(b,0x1236,1u,2u); b[16]=101; fix_crc(b);
    assert(monitor_state_ingest(&state,b,56,15103)==MONITOR_BAD_VALUE);
    make(b,0x1236,1u,2u); set16(b+28,801); fix_crc(b);
    assert(monitor_state_ingest(&state,b,56,15103)==MONITOR_BAD_VALUE);
    make(b,0x1236,1u,2u); set16(b+30,0); fix_crc(b);
    assert(monitor_state_ingest(&state,b,56,15103)==MONITOR_BAD_VALUE);
    make(b,0x1236,1u,2u); b[45]=5; fix_crc(b);
    assert(monitor_state_ingest(&state,b,56,15103)==MONITOR_BAD_VALUE);
    make(b,0x1236,1u,2u); b[46]=8; fix_crc(b);
    assert(monitor_state_ingest(&state,b,56,15103)==MONITOR_BAD_VALUE);
    make(b,0x1236,1u,2u); b[47]=24; fix_crc(b);
    assert(monitor_state_ingest(&state,b,56,15103)==MONITOR_BAD_VALUE);
    make(b,0x1236,1u,2u); b[15]=0x80; fix_crc(b);
    assert(monitor_state_ingest(&state,b,56,15103)==MONITOR_BAD_VALUE);
    make(b,0x1236,0u,2u);
    assert(monitor_state_ingest(&state,b,56,15103)==MONITOR_BAD_VALUE);
    make(b,0x1236,1u,2u); b[12]&=(uint8_t)~MONITOR_CPU_PCT; fix_crc(b);
    assert(monitor_state_ingest(&state,b,56,15103)==MONITOR_BAD_VALUE);
    assert(state.last_rx_ms==15102 && monitor_state_history_count(&state)==1);
    /* Unknown all-zero values and real zero values remain distinguishable. */
    make(b,0x1236,1u,2u); memset(b+12,0,38); fix_crc(b);
    assert(monitor_state_ingest(&state,b,56,15104)==MONITOR_OK);
    s=monitor_state_snapshot(&state); assert(s && s->valid==0);
    point=monitor_state_history(&state,1); assert(point && point->valid==0);
    make(b,0x1237,1u,3u); memset(b+12,0,38);
    set32(b+12,MONITOR_GPU_PCT|MONITOR_CPU_PCT); fix_crc(b);
    assert(monitor_state_ingest(&state,b,56,15105)==MONITOR_OK);
    point=monitor_state_history(&state,2);
    assert(point && point->valid==(MONITOR_CPU_PCT|MONITOR_GPU_PCT) && point->cpu_pct==0);
    /* Independent seq, host sample clock and device receipt-clock wrapping. */
    monitor_state_init(&state);
    make(b,0xffffu,2u,0xfffffff0u);
    assert(monitor_state_ingest(&state,b,56,0xfffffff0u)==MONITOR_OK);
    make(b,0,2u,4u);
    assert(monitor_state_ingest(&state,b,56,0x10u)==MONITOR_OK);
    monitor_state_tick(&state,0x10u+MONITOR_STALE_MS-1u);
    assert(monitor_state_snapshot(&state)!=NULL);
    monitor_state_tick(&state,0x10u+MONITOR_STALE_MS);
    assert(monitor_state_snapshot(&state)==NULL);
    /* Real timestamp window, bounded at 13; no synthetic points for seq gaps. */
    monitor_state_init(&state);
    for (i=0;i<16;++i) {
        make(b,(uint16_t)(i*2),3u,(uint32_t)(i*5000));
        assert(monitor_state_ingest(&state,b,56,(uint32_t)(i*5000))==MONITOR_OK);
    }
    assert(monitor_state_history_count(&state)==13);
    assert(monitor_state_history(&state,0)->at_ms==15000);
    assert(monitor_state_history(&state,12)->at_ms==75000);
    monitor_state_tick(&state,80001);
    assert(monitor_state_history_count(&state)==11);
    assert(monitor_state_history(&state,0)->at_ms==25000);
    puts("monitor_state C cross-language/invalidity/wrap/stale/history assertions passed");
    return 0;
}
