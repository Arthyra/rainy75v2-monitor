/* Portable R75M v1 monitor parser and bounded history. */
#include "monitor_state.h"

static uint16_t le16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}
static uint32_t le32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
        ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static int16_t signed16(uint16_t raw) {
    /* Avoid implementation-defined uint16_t -> int16_t overflow. */
    return (int16_t)(raw < 0x8000u ? (int32_t)raw : (int32_t)raw - 65536);
}
uint16_t monitor_crc16(const uint8_t *data, size_t len) {
    uint16_t crc = 0xffffu;
    while (len--) {
        unsigned i;
        crc ^= (uint16_t)((uint16_t)*data++ << 8);
        for (i = 0; i < 8; ++i) {
            uint32_t shifted = (uint32_t)crc << 1;
            crc = (uint16_t)((crc & 0x8000u) ? shifted ^ 0x1021u : shifted);
        }
    }
    return crc;
}
void monitor_state_init(monitor_state_t *state) {
    /* A byte clear avoids reliance on the C library. */
    unsigned char *p = (unsigned char *)state;
    size_t n = sizeof *state;
    while (n--) *p++ = 0;
}
static int is_newer16(uint16_t next, uint16_t prev) {
    uint16_t delta = (uint16_t)(next - prev);
    return delta != 0 && delta < 0x8000u;
}
static int is_newer32(uint32_t next, uint32_t prev) {
    uint32_t delta = next - prev;
    return delta != 0 && delta < UINT32_C(0x80000000);
}
static int checked_unsigned(uint32_t validity, uint32_t bit,
        uint32_t value, uint32_t minimum, uint32_t maximum) {
    if (!(validity & bit)) return value == 0;
    return value >= minimum && value <= maximum;
}
static int checked_temp(uint32_t validity, uint32_t bit, int16_t value) {
    if (!(validity & bit)) return value == 0;
    return value >= -300 && value <= 1500;
}
static monitor_status_t decode(monitor_snapshot_t *s, const uint8_t *body,
        size_t length) {
    uint32_t v;
    if (!body || length != MONITOR_BODY_SIZE) return MONITOR_BAD_LENGTH;
    if (body[0]!='R' || body[1]!='7' || body[2]!='5' || body[3]!='M' ||
            body[4]!=1 || body[5]!=MONITOR_BODY_SIZE) return MONITOR_BAD_HEADER;
    if (monitor_crc16(body,54) != le16(body+54)) return MONITOR_BAD_CRC;
    s->seq = le16(body+6); s->session = le32(body+8);
    s->valid = v = le32(body+12);
    s->cpu_pct=body[16]; s->gpu_pct=body[17];
    s->cpu_temp_dc=signed16(le16(body+18)); s->gpu_temp_dc=signed16(le16(body+20));
    s->cpu_power_dw=le16(body+22); s->gpu_power_dw=le16(body+24);
    s->cpu_freq_mhz=le16(body+26);
    s->vram_used_cgib=le16(body+28); s->vram_total_cgib=le16(body+30);
    s->ram_used_cgib=le16(body+32); s->ram_total_cgib=le16(body+34);
    s->down_bps=le32(body+36); s->up_bps=le32(body+40);
    s->battery_pct=body[44]; s->mode=body[45]; s->flags=body[46];
    s->hour=body[47]; s->minute=body[48]; s->second=body[49];
    s->sample_ms=le32(body+50);
    if (!s->session || (v & ~MONITOR_VALID_MASK) || (s->flags & ~7u))
        return MONITOR_BAD_VALUE;
    if (!checked_unsigned(v,MONITOR_CPU_PCT,s->cpu_pct,0,100) ||
        !checked_unsigned(v,MONITOR_GPU_PCT,s->gpu_pct,0,100) ||
        !checked_temp(v,MONITOR_CPU_TEMP,s->cpu_temp_dc) ||
        !checked_temp(v,MONITOR_GPU_TEMP,s->gpu_temp_dc) ||
        !checked_unsigned(v,MONITOR_CPU_POWER,s->cpu_power_dw,0,65535) ||
        !checked_unsigned(v,MONITOR_GPU_POWER,s->gpu_power_dw,0,65535) ||
        !checked_unsigned(v,MONITOR_CPU_FREQ,s->cpu_freq_mhz,0,65535) ||
        !checked_unsigned(v,MONITOR_VRAM_USED,s->vram_used_cgib,0,65535) ||
        !checked_unsigned(v,MONITOR_VRAM_TOTAL,s->vram_total_cgib,1,65535) ||
        !checked_unsigned(v,MONITOR_RAM_USED,s->ram_used_cgib,0,65535) ||
        !checked_unsigned(v,MONITOR_RAM_TOTAL,s->ram_total_cgib,1,65535) ||
        !checked_unsigned(v,MONITOR_DOWN,s->down_bps,0,UINT32_MAX) ||
        !checked_unsigned(v,MONITOR_UP,s->up_bps,0,UINT32_MAX) ||
        !checked_unsigned(v,MONITOR_BATTERY,s->battery_pct,0,100) ||
        !checked_unsigned(v,MONITOR_MODE,s->mode,0,4) ||
        !checked_unsigned(v,MONITOR_CHARGING,s->flags & 1u,0,1) ||
        !checked_unsigned(v,MONITOR_CAPS,(s->flags >> 1)&1u,0,1) ||
        !checked_unsigned(v,MONITOR_NUM,(s->flags >> 2)&1u,0,1) ||
        !checked_unsigned(v,MONITOR_TIME,s->hour,0,23) ||
        !checked_unsigned(v,MONITOR_TIME,s->minute,0,59) ||
        !checked_unsigned(v,MONITOR_TIME,s->second,0,59))
        return MONITOR_BAD_VALUE;
    if ((v & (MONITOR_VRAM_USED|MONITOR_VRAM_TOTAL))==(MONITOR_VRAM_USED|MONITOR_VRAM_TOTAL)
            && s->vram_used_cgib>s->vram_total_cgib)
        return MONITOR_BAD_VALUE;
    if ((v & (MONITOR_RAM_USED|MONITOR_RAM_TOTAL))==(MONITOR_RAM_USED|MONITOR_RAM_TOTAL)
            && s->ram_used_cgib>s->ram_total_cgib)
        return MONITOR_BAD_VALUE;
    return MONITOR_OK;
}
static void clear_history(monitor_state_t *s) {
    s->history_head=0;
    s->history_count=0;
}
static void trim_history(monitor_state_t *s,uint32_t now_ms) {
    while (s->history_count) {
        monitor_history_point_t *p=&s->history[s->history_head];
        if ((uint32_t)(now_ms-p->at_ms) <= MONITOR_HISTORY_MS) break;
        s->history_head=(uint8_t)((s->history_head+1u)%MONITOR_HISTORY_CAP);
        --s->history_count;
    }
}
void monitor_state_tick(monitor_state_t *s,uint32_t now_ms) {
    if (s->connected && (uint32_t)(now_ms-s->last_rx_ms)>=MONITOR_STALE_MS) {
        s->connected=0;
        /* Keep session + sequence metadata to reject stale replays. */
        s->latest.valid=0;
        clear_history(s);
    }
    trim_history(s,now_ms);
}
monitor_status_t monitor_state_ingest(monitor_state_t *s,const uint8_t *body,
        size_t len,uint32_t now_ms) {
    monitor_snapshot_t next;
    monitor_history_point_t *point;
    size_t index;
    monitor_status_t status;
    monitor_state_tick(s,now_ms);
    status=decode(&next,body,len);
    if (status!=MONITOR_OK) return status;
    if (s->have_session && next.session==s->latest.session) {
        if (next.seq==s->latest.seq || next.sample_ms==s->latest.sample_ms)
            return MONITOR_DUPLICATE;
        if (!is_newer16(next.seq,s->latest.seq) ||
            !is_newer32(next.sample_ms,s->latest.sample_ms))
            return MONITOR_OUT_OF_ORDER;
    } else if (s->connected) {
        /* No handoff while the current session is live. After stale, a new
         * session may begin. This is state freshness, NOT authentication. */
        return MONITOR_SESSION_BUSY;
    } else {
        clear_history(s);
    }
    s->latest=next;
    s->have_session=s->connected=1;
    s->last_rx_ms=now_ms;
    if (s->history_count==MONITOR_HISTORY_CAP) {
        s->history_head=(uint8_t)((s->history_head+1u)%MONITOR_HISTORY_CAP);
        --s->history_count;
    }
    index=(s->history_head+s->history_count)%MONITOR_HISTORY_CAP;
    point=&s->history[index];
    point->at_ms=now_ms;
    point->valid=next.valid & (MONITOR_CPU_PCT|MONITOR_GPU_PCT);
    point->cpu_pct=next.cpu_pct;
    point->gpu_pct=next.gpu_pct;
    ++s->history_count;
    return MONITOR_OK;
}
const monitor_snapshot_t *monitor_state_snapshot(const monitor_state_t *s) {
    return s->connected ? &s->latest : 0;
}
const monitor_history_point_t *monitor_state_history(const monitor_state_t *s,size_t index) {
    if (index>=s->history_count) return 0;
    return &s->history[(s->history_head+index)%MONITOR_HISTORY_CAP];
}
size_t monitor_state_history_count(const monitor_state_t *s) {
    return s->history_count;
}
