#ifndef SHARED_DRAW_BUFFER_H
#define SHARED_DRAW_BUFFER_H
#include <stdint.h>
typedef union {uint16_t pixels[1280];uint8_t bytes[2560];uint32_t words[640];} shared_draw_buffer_t;
extern shared_draw_buffer_t shared_draw_buffer;
#endif
