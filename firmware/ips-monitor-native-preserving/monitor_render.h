#ifndef MONITOR_RENDER_H
#define MONITOR_RENDER_H
#include "monitor_state.h"
#include <stdint.h>
#define MONITOR_WIDTH 320u
#define MONITOR_HEIGHT 172u
/* Caller owns the framebuffer and ensures DMA is idle. GUI worker serializes
 * state updates; tick state before drawing. No I/O, heap, or mutable globals. */
void monitor_render(uint16_t *framebuffer, const monitor_state_t *state, uint32_t now_ms);
void monitor_render_rows(uint16_t *pixels,const monitor_state_t *state,uint32_t now_ms,unsigned row,unsigned count);
#endif
