/* R75M v1: portable, freestanding state machine; no device I/O. */
#ifndef RAINY_MONITOR_STATE_H
#define RAINY_MONITOR_STATE_H

#include <stdint.h>
#include <stddef.h>

#define MONITOR_BODY_SIZE 56u
#define MONITOR_HISTORY_CAP 13u
#define MONITOR_HISTORY_MS 60000u
#define MONITOR_STALE_MS 15000u
#define MONITOR_VALID_MASK UINT32_C(0x0007ffff)

enum monitor_valid_bit {
    MONITOR_CPU_PCT = 1u << 0, MONITOR_CPU_TEMP = 1u << 1,
    MONITOR_CPU_POWER = 1u << 2, MONITOR_CPU_FREQ = 1u << 3,
    MONITOR_GPU_PCT = 1u << 4, MONITOR_GPU_TEMP = 1u << 5,
    MONITOR_GPU_POWER = 1u << 6, MONITOR_VRAM_USED = 1u << 7,
    MONITOR_VRAM_TOTAL = 1u << 8, MONITOR_RAM_USED = 1u << 9,
    MONITOR_RAM_TOTAL = 1u << 10, MONITOR_DOWN = 1u << 11,
    MONITOR_UP = 1u << 12, MONITOR_BATTERY = 1u << 13,
    MONITOR_MODE = 1u << 14, MONITOR_CHARGING = 1u << 15,
    MONITOR_CAPS = 1u << 16, MONITOR_NUM = 1u << 17,
    MONITOR_TIME = 1u << 18
};

typedef enum monitor_status {
    MONITOR_OK = 0,
    MONITOR_BAD_LENGTH,
    MONITOR_BAD_HEADER,
    MONITOR_BAD_CRC,
    MONITOR_BAD_VALUE,
    MONITOR_SESSION_BUSY,
    MONITOR_DUPLICATE,
    MONITOR_OUT_OF_ORDER
} monitor_status_t;

/* Values retain their wire scaling. 'valid' distinguishes real zero from
 * unknown. Access snapshot through the getter, which returns NULL if stale. */
typedef struct monitor_snapshot {
    uint32_t session, valid, sample_ms;
    uint32_t down_bps, up_bps;
    uint16_t seq, cpu_power_dw, gpu_power_dw, cpu_freq_mhz;
    uint16_t vram_used_cgib, vram_total_cgib, ram_used_cgib, ram_total_cgib;
    int16_t cpu_temp_dc, gpu_temp_dc;
    uint8_t cpu_pct, gpu_pct, battery_pct, mode, flags, hour, minute, second;
} monitor_snapshot_t;

typedef struct monitor_history_point {
    uint32_t at_ms;  /* device-local monotonic receipt time, modulo 2^32 */
    uint32_t valid;  /* ONLY MONITOR_CPU_PCT and MONITOR_GPU_PCT bits */
    uint8_t cpu_pct, gpu_pct;
} monitor_history_point_t;

typedef struct monitor_state {
    monitor_snapshot_t latest;
    monitor_history_point_t history[MONITOR_HISTORY_CAP];
    uint32_t last_rx_ms;
    uint8_t connected, have_session, history_head, history_count;
} monitor_state_t;

/* All calls must be serialized (e.g. GUI/worker owns state; UART queues bytes).
 * now_ms is the SAME device-monotonic u32 clock on ingest and tick.
 * Call tick during idle as well as packet receipt. Elapsed intervals must be
 * <2^31 ms; wrapping 32-bit millis is supported. */
void monitor_state_init(monitor_state_t *state);
monitor_status_t monitor_state_ingest(monitor_state_t *state,
    const uint8_t *body, size_t length, uint32_t now_ms);
void monitor_state_tick(monitor_state_t *state, uint32_t now_ms);
const monitor_snapshot_t *monitor_state_snapshot(const monitor_state_t *state);
const monitor_history_point_t *monitor_state_history(const monitor_state_t *state, size_t index);
size_t monitor_state_history_count(const monitor_state_t *state);
uint16_t monitor_crc16(const uint8_t *data, size_t len);

#endif
