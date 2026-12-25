/* SPDX-License-Identifier: MIT */
/* Rendering the approved 320x172 prototype into the original IPS GIF surface. */
#include "cat_game.h"
#include "cache_font.h"
#include "ui_assets.h"

typedef struct { u32 start; u16 palette, x, y, w, h, palette_bytes; } CatSprite;
typedef struct { u16 code, x, y; u8 left, right, cap, hide_left, hide_right; } CatKey;
typedef struct { u16 code; u8 small, large; } CatGlyph;
#include "cat_external.h"
#include "cat_owner.h"
#include "shared_draw_buffer.h"
_Static_assert(sizeof(CatSprite)==16,"sprite ABI");
_Static_assert(sizeof(CatKey)==12,"key ABI");
_Static_assert(sizeof(CatGlyph)==4,"glyph ABI");
static u8 *cat_metadata;
#define sprite_palette (cat_metadata+CAT_PALETTE_OFFSET)
#define sprites ((const CatSprite*)(cat_metadata+CAT_SPRITES_OFFSET))
#define keys ((const CatKey*)(cat_metadata+CAT_KEYS_OFFSET))
#define glyphs ((const CatGlyph*)(cat_metadata+CAT_GLYPHS_OFFSET))

const RainyThemeSlot r75_theme __attribute__((section(".rodata.r75_theme"),used)) = R75_THEME_INIT;
#define R32(a) (*(volatile u32*)(a))
#define R16(a) (*(volatile u16*)(a))
#define R8(a) (*(volatile u8*)(a))
#define LCD_BUSY R32(0x20001c6cu)
#define LCD_TRANSFER_MS R32(0x20001c74u)
#define WIDTH 320
#define HEIGHT 172
#define PAW_X 150
#define PAW_Y 72
#define PAW_W (WIDTH-PAW_X)
#define PAW_H (HEIGHT-PAW_Y)
#define CARD_X 18
#define CARD_Y 28
#define CARD_W 64
#define CARD_H 60
#define BATTERY_SHIFT 1
#define MODE_LEFT_LINE (67+BATTERY_SHIFT)
#define MODE_RIGHT_LINE 119
#define RATE_SHIFT 13
#define COUNTER_X 126
#define COUNTER_W 50
#define COUNTER_H 19
#define RATE_BAR_X (COUNTER_X+COUNTER_W)
#define PAW_PIXELS (PAW_W*PAW_H)
#define CARD_PIXELS (CARD_W*CARD_H)
#define FRAME_PIXELS (WIDTH*HEIGHT)
#define FIRST_BAND 60u
#define NEXT_BAND 56u
#define COPY_BYTES ((void(*)(void *,const void *,unsigned))0x08036d41u)
#define FIL_BYTES 0x1028u
#define CAT_FILE_ALLOC ((void *(*)(unsigned))0x08025c09u)
#define CAT_FILE_FREE ((void (*)(void *))0x0802ab35u)
#define CAT_FILE_OPEN ((unsigned (*)(void *, const char *, unsigned))0x0803c805u)
#define CAT_FILE_READ ((unsigned (*)(void *, void *, unsigned, unsigned *))0x0803ccc9u)
#define CAT_FILE_SEEK ((unsigned (*)(void *, u32))0x0803d099u)
#define CAT_FILE_CLOSE ((unsigned (*)(void *))0x0803d075u)
#define CACHE_SLOTS 2u
#define N(a) (sizeof(a)/sizeof((a)[0]))
#define RGB(r,g,b) (((r)>>3)<<11 | ((g)>>2)<<5 | ((b)>>3))
#define WEATHER_MS 25000u
#define WEATHER_FADE_MS 1600u
#define CLIP_STEP_MS 60u
#define BIRD_FLIGHT_MS (CAT_CLIP_BIRD_COUNT*CLIP_STEP_MS)
#define SUMMER_LOOP_FRAME ((1200u-CAT_CLIP_SUMMER_START)/CLIP_STEP_MS)

extern u8 __live_bss_start__, __live_bss_end__;
static struct {
    u8 *file;
    struct {
        u8 *bytes;
        u32 page, last;
    } slots[CACHE_SLOTS];
    u16 *surface;
    u32 object, next_frame, next_open, weather_start, cache_tick;
    u32 drawn_total, backdrop_elapsed, counter_total;
    u32 visit, action_at, bird_at;
    u16 leaf_at[2], outgoing_leaf[2];
    u16 shown_actor, outgoing_actor;
    u16 render_ms, press_ms, press_pixels, press_transfer_ms;
    short body_pose;
    u8 active, suspended, known, battery, charge, mode, clock_started, paw_cached, last_face;
    u8 asset_ready, file_open, asset_error, cache_slots, input_dirty, card_pending;
    u8 backdrop_stage, band_y, clip_paw, last_ear, press_transfer_pending, counter_pose;
    u8 scene_seen, worn, outgoing_hat, action_done, bird_pass, bird_on_frame;
} ui;
_Static_assert(2u*(PAW_PIXELS+2u*CARD_PIXELS+COUNTER_W*COUNTER_H)<=FRAME_PIXELS,
               "Caches and partial uploads must fit the native indexed surface");
_Static_assert(PAW_PIXELS<=PAW_Y*WIDTH+PAW_X,"Packing the paw rectangle must not overlap its source rows");
_Static_assert(PAW_PIXELS<=FIRST_BAND*WIDTH,"Packing must leave any pending LCD band intact");
/* Shared storage is only used after monitor DMA has released the strip. */
#define history_ring shared_draw_buffer
static u32 fault_object;

static u32 clock_ms(void)
{
    return ((u32(*)(void))0x0803a2bbu)();
}

static u32 crc32_update(u32 crc,const u8 *buffer,unsigned count){
    while(count--){crc^=*buffer++;for(unsigned bit=0;bit<8;bit++)crc=(crc>>1)^((crc&1u)?0xedb88320u:0);}
    return crc;
}
static void unload_assets(void)
{
    ui.asset_ready = 0;
    if(cat_metadata){CAT_FILE_FREE(cat_metadata);cat_metadata=0;}
    for (unsigned i=0;i<ui.cache_slots;++i) {
        CAT_FILE_FREE(ui.slots[i].bytes);
        ui.slots[i].bytes=0;
    }
    ui.cache_slots=0;
    if (ui.file) {
        if (ui.file_open) CAT_FILE_CLOSE(ui.file);
        CAT_FILE_FREE(ui.file);
    }
    ui.file=0;
    ui.file_open=0;
}

static unsigned page_size(u32 origin)
{
    u32 left=CAT_ASSET_BYTES-origin;
    return left>CAT_PAGE_BYTES?CAT_PAGE_BYTES:left;
}

static int read_page(u8 *buffer,unsigned length)
{
    unsigned count=0;
    return !CAT_FILE_READ(ui.file,buffer,length,&count) && count==length;
}

static void open_assets(u32 now)
{
    if (ui.asset_ready || (int)(now-ui.next_open) < 0) return;
    ui.next_open = now + 5000u;
    unload_assets();
    ui.asset_error=1;
    ui.file=CAT_FILE_ALLOC(FIL_BYTES);
    if (!ui.file) return;
    for (unsigned i=0;i<FIL_BYTES;++i) ui.file[i]=0;
    unsigned result=CAT_FILE_OPEN(ui.file,"CAT.BIN",1);
    if (result) {ui.asset_error=(u8)(0x10u+result);goto fail;}
    ui.file_open=1;
    if (((u32*)ui.file)[3]!=CAT_ASSET_BYTES) {ui.asset_error=2;goto fail;}
    cat_metadata=CAT_FILE_ALLOC(CAT_META_BYTES);
    if(!cat_metadata){ui.asset_error=3;goto fail;}
    for (unsigned i=0;i<CACHE_SLOTS;++i) {
        u8 *memory=CAT_FILE_ALLOC(CAT_PAGE_BYTES);
        if (!memory) break;
        ui.slots[i].bytes=memory;
        ui.slots[i].page=0xffffffffu;
        ui.slots[i].last=0;
        ++ui.cache_slots;
    }
    if (!ui.cache_slots) {ui.asset_error=3;goto fail;}
    u32 crc=0xffffffffu;
    for (unsigned offset=0;offset<CAT_ASSET_BYTES;offset+=CAT_PAGE_BYTES) {
        unsigned n=page_size(offset);
        if (!read_page(ui.slots[0].bytes,n)) {ui.asset_error=4;goto fail;}
        crc=crc32_update(crc,ui.slots[0].bytes,n);
    }
    if (~crc!=CAT_ASSET_CRC) {ui.asset_error=5;goto fail;}
    if(CAT_FILE_SEEK(ui.file,CAT_META_OFFSET)||!read_page(cat_metadata,CAT_META_BYTES)){ui.asset_error=4;goto fail;}
    ui.asset_ready=1;
    ui.asset_error=0;
    return;
fail:
    unload_assets();
}

static const u8 *get_asset(u32 offset)
{
    if (!ui.asset_ready) return 0;
    u32 page=offset&~(CAT_PAGE_BYTES-1u);
    unsigned slot=0;
    for (unsigned i=0;i<ui.cache_slots;++i) {
        if (ui.slots[i].page==page) {
            slot=i;
            goto found;
        }
        if (ui.slots[i].last<ui.slots[slot].last) slot=i;
    }
    if (offset>=CAT_ASSET_BYTES || CAT_FILE_SEEK(ui.file,page) ||
        !read_page(ui.slots[slot].bytes,page_size(page))) {
        ui.asset_ready=0;
        ui.asset_error=6;
        return 0;
    }
    ui.slots[slot].page=page;
found:
    ui.slots[slot].last=++ui.cache_tick;
    return ui.slots[slot].bytes+(offset&(CAT_PAGE_BYTES-1u));
}

typedef struct {
    const u8 *next;
    u32 boundary, remaining;
    unsigned embedded;
} AssetReader;

static unsigned next_token(AssetReader *reader)
{
    if (reader->embedded) return *reader->next++;
    if (!reader->remaining) {
        reader->next=get_asset(reader->boundary);
        reader->remaining=CAT_PAGE_BYTES;
        reader->boundary+=CAT_PAGE_BYTES;
    }
    if (!reader->next) return 0;
    --reader->remaining;
    return *reader->next++;
}

static const CatKey *lookup_key(u16 code)
{
    for (unsigned i = 0; i < CAT_KEYS_COUNT; ++i) if (keys[i].code == code) return &keys[i];
    return 0;
}

unsigned cat_side(u16 code)
{
    const CatKey *key = lookup_key(code);
    if (!key) return 2;
    if (key->left && key->right) return cat.last_space_side;
    return key->left ? 0u : 1u;
}

static u16 mix565(u16 bg, u16 fg, unsigned a)
{
    if (a == 16u) return fg;
    unsigned inv = 16u - a;
    return (u16)((((((bg >> 11)*inv + (fg >> 11)*a+8u)>>4)<<11)&0xf800u) |
             (((((bg >> 5 & 63u)*inv + (fg >> 5 & 63u)*a+8u)>>4)<<5)&0x07e0u) |
             ((((bg & 31u)*inv + (fg & 31u)*a+8u)>>4)&31u));
}

static void pixel(u16 *frame, int x, int y, u16 color, unsigned alpha)
{
    if ((unsigned)x >= WIDTH || (unsigned)y >= HEIGHT) return;
    if (ui.clip_paw && (x<PAW_X || y<PAW_Y)) return;
    u16 *p = frame + (unsigned)y*WIDTH + x;
    *p = mix565(*p,color,alpha);
}

static void color_span(u16 *p, unsigned n, u16 color, unsigned a)
{
    if (a==16u) {
        for (unsigned i=0;i<n;++i) p[i]=color;
    } else {
        for (unsigned i=0;i<n;++i) p[i]=mix565(p[i],color,a);
    }
}

static void history_run(unsigned cursor, unsigned n, unsigned value)
{
    const u32 word=value*0x01010101u;
    while (n && (cursor&3u)) {
        history_ring.bytes[cursor++&2047u]=(u8)value;
        --n;
    }
    while (n>=4u) {
        history_ring.words[(cursor>>2)&511u]=word;
        cursor+=4u;
        n-=4u;
    }
    while (n--) history_ring.bytes[cursor++&2047u]=(u8)value;
}

static u32 palette_entry(const u8 *palette, unsigned value)
{
    const u8 *p=palette+3u*value;
    return p[0]|(u32)p[1]<<8|(u32)p[2]<<16;
}

static void paint_sprite(u16 *frame, const CatSprite *art, const u8 *palette,
                         int dx, int dy, int stretch, unsigned alpha, int max_x)
{
    if (!alpha) return;
    unsigned embedded=0;
    unsigned remaining_page=CAT_PAGE_BYTES-(art->start&(CAT_PAGE_BYTES-1u));
    AssetReader reader={
        .next=get_asset(art->start),
        .boundary=art->start+remaining_page,.remaining=remaining_page,.embedded=embedded,
    };
    if (!reader.next) return;
    unsigned cursor = 0, remaining = 0, kind = 0, value = 0, back = 0;
    int left=ui.clip_paw?PAW_X:0, top=ui.clip_paw?PAW_Y:0;
    int scale_x=stretch>>8, scale_y=stretch&255;
    int step=256+scale_x;
    int origin=(art->x+dx)*256+((int)art->x-229)*scale_x+128;
    for (unsigned row = 0; row < art->h; ++row) {
        int yy = art->y + (int)row;
        int repeat_row=0;
        if (scale_y && yy<117) {
            int offset=(117-yy)*scale_y+128;
            repeat_row=(offset>>8)!=((offset-scale_y)>>8);
            yy-=offset>>8;
        }
        yy+=dy;
        int xx=origin;
        int right = max_x<WIDTH ? max_x : WIDTH;
        if (yy<top || yy>=HEIGHT) right=0;
        for (unsigned col = 0; col < art->w;) {
            if (!remaining) {
                unsigned token = next_token(&reader);
                if (token & 0x80u) {
                    kind = 2;
                    remaining = ((token>>4)&7u)+3u;
                    back = 1u + ((token&15u)<<8) + next_token(&reader);
                } else if (token & 0x40u) {
                    kind = 1;
                    remaining = (token&63u)+3u;
                    value = next_token(&reader);
                } else {
                    kind = 0;
                    remaining = token+1u;
                }
                if (!reader.next) return;
            }
            if (kind==1u) {
                unsigned n=art->w-col;
                if (n>remaining) n=remaining;
                history_run(cursor,n,value);
                int x=xx>>8;
                xx+=step*(int)n;
                int end=xx>>8;
                if (x<left) x=left;
                if (end>right) end=right;
                if (value && end>x) {
                    u32 pair=palette_entry(palette,value);
                    unsigned a=((pair&15u)*alpha+7u)/15u;
                    color_span(frame+(unsigned)yy*WIDTH+x,(unsigned)(end-x),(u16)(pair>>4),a);
                    if (repeat_row) color_span(frame+(unsigned)(yy+1)*WIDTH+x,(unsigned)(end-x),(u16)(pair>>4),a);
                }
                cursor+=n;
                col+=n;
                remaining-=n;
            } else {
                unsigned index=kind ? history_ring.bytes[(cursor-back)&2047u] : next_token(&reader);
                if (!reader.next) return;
                history_ring.bytes[cursor++&2047u]=(u8)index;
                --remaining;
                int x=xx>>8;
                xx+=step;
                ++col;
                if (index && x>=left && x<right) {
                    u32 pair=palette_entry(palette,index);
                    unsigned a=((pair&15u)*alpha+7u)/15u;
                    u16 *p=frame+(unsigned)yy*WIDTH+x;
                    *p=mix565(*p,(u16)(pair>>4),a);
                    if (repeat_row) p[WIDTH]=mix565(p[WIDTH],(u16)(pair>>4),a);
                    if ((xx>>8)>x+1 && x+1<right) {
                        p[1]=mix565(p[1],(u16)(pair>>4),a);
                        if (repeat_row) p[WIDTH+1]=mix565(p[WIDTH+1],(u16)(pair>>4),a);
                    }
                }
            }
        }
    }
}

static void sprite(u16 *frame, unsigned id, int dx, int dy, int stretch, unsigned alpha, int max_x)
{
    const CatSprite *art = &sprites[id];
    paint_sprite(frame,art,sprite_palette+3u*art->palette,dx,dy,stretch,alpha,max_x);
}

static void clip_sprite(u16 *frame, unsigned id, int dx, int dy, int stretch, unsigned alpha)
{
    if (!alpha) return;
    CatSprite art;
    const u8 *record=get_asset(CAT_CLIP_TABLE+id*sizeof art);
    if (!record) return;
    COPY_BYTES(&art,record,sizeof art);
    if (!art.palette_bytes) return;
    u8 palette[3*256];
    const u8 *colors=get_asset(art.start-art.palette_bytes);
    if (!colors) return;
    for (unsigned i=0;i<art.palette_bytes;++i) palette[i]=colors[i];
    paint_sprite(frame,&art,palette,dx,dy,stretch,alpha,WIDTH);
}

static void fill(u16 *frame, int x, int y, int w, int h, u16 color, unsigned alpha)
{
    int right=x+w, bottom=y+h;
    if (x<0) x=0;
    if (y<0) y=0;
    if (right>WIDTH) right=WIDTH;
    if (bottom>HEIGHT) bottom=HEIGHT;
    if (right<=x) return;
    for (int row=y;row<bottom;++row)
        color_span(frame+(unsigned)row*WIDTH+x,(unsigned)(right-x),color,alpha);
}

static void rounded(u16 *frame, int x, int y, int w, int h, int radius, u16 color)
{
    for (int row = 0; row < h; ++row) {
        int edge = row < h-row-1 ? row : h-row-1;
        int inset = edge >= radius ? 0 : (radius - edge + 1)/2;
        fill(frame,x+inset,y+row,w-2*inset,1,color,16);
    }
}

static void point_line(u16 *frame, int x, int y, int dx, int dy, unsigned n, u16 color, unsigned a)
{
    for (unsigned i = 0; i <= n; ++i)
        pixel(frame,x+(int)i*dx/(int)n,y+(int)i*dy/(int)n,color,a);
}

static const u16 ink = RGB(33,57,74), cream = RGB(251,252,247), top_ink = RGB(214,243,238);
static const u16 mint = RGB(132,216,183), gold = RGB(255,203,104);
static const u16 box_edge = RGB(84,110,126);

static unsigned to_decimal(char *out, u32 v, unsigned limit)
{
    int capped = v > limit;
    if (capped) v = limit;
    unsigned n = 0;
    do {out[n++] = (char)('0'+v%10u);v/=10u;} while(v);
    for (unsigned i=0; i<n/2; ++i) {char t=out[i];out[i]=out[n-i-1];out[n-i-1]=t;}
    if (capped) out[n++]='+';
    out[n]=0;
    return n;
}

static unsigned length(const char *s)
{
    unsigned n=0;
    while (s[n]) ++n;
    return n;
}

/* Render pixel-font glyphs into an explicitly bounded width. */
static void text(u16 *frame, const char *s, int x, int y, int sx, int height, int max_w, int centered, u16 fg)
{
    int n = (int)length(s);
    if (!n) return;
    int base = n*6-1, span = base*sx;
    if (span > max_w) span = max_w;
    if (centered) x -= span/2;
    int rows[8];
    for(int row=0; row<=7; ++row) rows[row]=(row*height+3)/7;
    for (int col=0; col<span; ++col) {
        int src = col*base/span, g=src/6, bit=src%6;
        if (bit==5) continue;
        for(int row=0; row<7; ++row) {
            if (cache_font[glyph_index((u8)s[g])][row] & (16u>>bit))
                fill(frame,x+col,y+rows[row],1,rows[row+1]-rows[row],fg,16);
        }
    }
}

static const char *history_abbreviation(unsigned key)
{
    switch (key) {
        case 40: return "ENT";
        case 41: return "ESC";
        case 42: return "BS";
        case 43: return "TAB";
        case 44: return "SPC";
        case 57: return "CAP";
        case 73: return "INS";
        case 74: return "HOM";
        case 75: return "PGU";
        case 76: return "DEL";
        case 77: return "END";
        case 78: return "PGD";
        case 224: return "CTL";
        case 225: return "SFT";
        case 226: return "ALT";
        case 227: return "WIN";
        case CAT_FN_KEY: return "FN";
        default: return 0;
    }
}

static void history_text(u16 *frame, const char *label, int center, int y)
{
    /* Three 3x5 glyphs with one-pixel gaps fit the 13-pixel inner keycap. */
    static const u8 font[26][5]={
        ['A'-'A']={2,5,7,5,5}, ['B'-'A']={6,5,6,5,6},
        ['C'-'A']={3,4,4,4,3}, ['D'-'A']={6,5,5,5,6},
        ['E'-'A']={7,4,6,4,7}, ['F'-'A']={7,4,6,4,4},
        ['G'-'A']={3,4,5,5,3}, ['H'-'A']={5,5,7,5,5},
        ['I'-'A']={7,2,2,2,7}, ['L'-'A']={4,4,4,4,7},
        ['M'-'A']={5,7,5,5,5}, ['N'-'A']={5,7,7,7,5},
        ['O'-'A']={2,5,5,5,2}, ['P'-'A']={6,5,6,4,4},
        ['S'-'A']={3,4,2,1,6}, ['T'-'A']={7,2,2,2,2},
        ['U'-'A']={5,5,5,5,7}, ['W'-'A']={5,5,5,7,5},
    };
    int x=center-((int)length(label)*4-1)/2;
    for (const char *c=label;*c;++c,x+=4) {
        const u8 *rows=font[*c-'A'];
        for (int row=0;row<5;++row) {
            for (int col=0;col<3;++col) {
                if (rows[row] & (4u>>col))
                    pixel(frame,x+col,y+1+row,ink,16);
            }
        }
    }
}

static void key_label(u16 *frame, unsigned key, unsigned shift, int center, int y, unsigned large)
{
    if (key >= 228 && key <= 231) key -= 4;
    if (!large) {
        const char *abbreviation=history_abbreviation(key);
        if (abbreviation) {
            history_text(frame,abbreviation,center,y);
            return;
        }
    }
    for (unsigned i=0; i<CAT_GLYPHS_COUNT; ++i) {
        if (glyphs[i].code == key) {
            unsigned id = large ? glyphs[i].large : glyphs[i].small;
            const CatSprite *s = &sprites[id];
            sprite(frame,id,center-s->x-s->w/2,y-s->y,0,16,WIDTH);
            return;
        }
    }
    char label[5] = {0,0,0,0,0};
    if (key >= 4 && key < 30) label[0]=(char)('A'+key-4);
    else if (key >= 30 && key < 40)
        label[0]=shift?"!@#$%^&*()"[key-30]:"1234567890"[key-30];
    else if (key>=45 && key<=56)
        label[0]=shift?"_+{}|~:\"~<>?"[key-45]:"-=[]\\#;'\x60,./"[key-45];
    else if (key >= 58 && key <= 69) {
        label[0]='F';
        (void)to_decimal(label+1,key-57,99);
    } else if (key == CAT_FN_KEY) {label[0]='F';label[1]='n';}
    else if (key) label[0]='?';
    else label[0]='-';
    text(frame,label,center,y,large ? 4 : 1,large ? 28 : 7,large ? 54 : 13,1,ink);
}

static void key_card(u16 *frame, u32 now)
{
    u32 age = cat.has_activity ? now-cat.last_at : 200u;
    unsigned down = age < 130u;
    unsigned depth = age <= 68u ? 5u : age < 126u ? (126u-age)*5u/58u : 0u;
    rounded(frame,19,33+(depth>3 ? depth-3 : 0),61,51,5,box_edge);
    rounded(frame,20,34+(depth>3 ? depth-3 : 0),59,49,5,RGB(166,190,203));
    rounded(frame,19,30+depth,61,51,5,box_edge);
    rounded(frame,20,31+depth,59,49,5,down ? RGB(255,233,173) : cream);
    fill(frame,24,72+depth,51,4,down ? gold : RGB(230,238,240),16);
    key_label(frame,cat.last,cat.last_shift,49,40+depth,1);
}

static void stats(u16 *frame, u32 now)
{
    key_card(frame,now);
    for (unsigned i=0; i<8; ++i) {
        int x=12u+(i*35u)/2u;
        unsigned active = i<cat.history_len;
        unsigned latest = active && i+1==cat.history_len;
        rounded(frame,x,95,15,13,2,RGB(151,179,191));
        rounded(frame,x,94,15,12,2,latest ? RGB(80,137,118) : RGB(122,151,166));
        rounded(frame,x+1,95,13,10,1,latest ? RGB(199,240,220) : active ? cream : RGB(209,229,238));
        if (active) key_label(frame,cat.history[i],cat.shifts[i],x+7,97,0);
    }
    const int stats_dx=-4, stats_dy=4;
    sprite(frame,CAT_STATS_LABELS,stats_dx,stats_dy,0,16,WIDTH);
    char label[8];
    to_decimal(label,cat.streak,9999);
    text(frame,label,40+stats_dx,119+stats_dy,2,14,30,0,cat.streak?RGB(133,68,33):ink);
    to_decimal(label,cat.best,9999);
    text(frame,label,102+stats_dx,119+stats_dy,2,14,34,0,ink);
    sprite(frame,CAT_PAWS_EMPTY,0,0,0,16,WIDTH);
    if (cat.total>=100) {
        int paws = cat.total >= 500 ? 5 : (int)(cat.total/100u);
        sprite(frame,CAT_PAWS_FULL,0,0,0,16,28+(paws-1)*18);
    }
}

static void battery_text(u16 *frame, const char *label)
{
    static const u8 digits[10][9]={
        {14,17,17,17,17,17,17,17,14}, {4,12,4,4,4,4,4,4,14},
        {14,17,1,1,2,4,8,16,31}, {30,1,1,1,14,1,1,1,30},
        {2,6,10,10,18,31,2,2,2}, {31,16,16,16,30,1,1,17,14},
        {14,17,16,16,30,17,17,17,14}, {31,1,1,2,2,4,4,8,8},
        {14,17,17,17,14,17,17,17,14}, {14,17,17,17,15,1,1,17,14},
    };
    static const u8 percent[9]={33,82,84,40,8,10,21,37,66};
    static const u8 dash[9]={0,0,0,0,31,0,0,0,0};
    int x=37+BATTERY_SHIFT;
    for (const char *c=label;*c;++c) {
        const int width=*c=='%' ? 7 : 5;
        const u8 *rows=*c=='%' ? percent : *c=='-' ? dash : digits[*c-'0'];
        for (int y=0;y<9;++y) {
            for (int col=0;col<width;++col) {
                if (rows[y] & (1u<<(width-col-1)))
                    pixel(frame,x+col,5+y,top_ink,16);
            }
        }
        x+=width+1;
    }
}

static unsigned coin_pose(u32 now)
{
    unsigned phase=(now-cat.last_at)/32u;
    return cat.total && phase<4 ? phase+1 : 0;
}

static void typing_counter(u16 *tile, unsigned stride, unsigned pose)
{
    static const char shape[15][12]={
        "...11111...",
        "..1444441..",
        ".144333321.",
        ".143333321.",
        "14335233321",
        "14335433321",
        "14335433321",
        "14335433321",
        "14335433321",
        "14335433321",
        "14335233321",
        ".123333321.",
        ".122333221.",
        "..1222221..",
        "...11111...",
    };
    static const u16 colors[]={RGB(176,81,12),RGB(245,153,17),
                               RGB(255,210,39),RGB(255,248,153),RGB(211,111,11)};
    static const u8 widths[]={11,9,5,0,11}, tops[]={2,1,0,0,2};
    for (unsigned y=0;y<COUNTER_H;++y) color_span(tile+y*stride,COUNTER_W,RGB(35,58,74),16);
    unsigned width=widths[pose];
    for (unsigned y=0;width && y<15;++y) {
        u16 *row=tile+(tops[pose]+y)*stride+10-width/2;
        for (unsigned x=0;x<width;++x) {
            char c=shape[y][x*10/(width-1)];
            if (c!='.') row[x]=colors[c-'1'];
        }
    }
    if (pose) {
        unsigned x=(cat.total&1u) ? 2 : 17;
        unsigned y=3u+pose;
        tile[y*stride+x]=colors[3];
        tile[y*stride+x-1]=tile[y*stride+x+1]=gold;
        tile[(y-1)*stride+x]=tile[(y+1)*stride+x]=gold;
        tile[(13u-pose)*stride+19u-x]=colors[2];
    }
    char label[7];
    unsigned count=to_decimal(label,cat.total,9999);
    for (unsigned i=0;i<count;++i) {
        const u8 *glyph=cache_font[glyph_index((u8)label[i])];
        for (unsigned y=0;y<7;++y) {
            u16 *row=tile+(6+y)*stride+23+6*i;
            for (unsigned x=0;x<(i==4?3u:5u);++x) {
                if (glyph[y] & (16u>>(i==4?2u*x:x))) row[x]=cream;
            }
        }
    }
    ui.counter_total=cat.total;
    ui.counter_pose=(u8)pose;
}

static void status(u16 *frame,u32 now)
{
    rounded(frame,0,0,320,20,0,RGB(35,58,74));
    fill(frame,0,19,320,1,RGB(28,47,61),16);
    rounded(frame,9+BATTERY_SHIFT,4,21,12,2,top_ink);
    rounded(frame,10+BATTERY_SHIFT,5,19,10,1,RGB(35,58,74));
    rounded(frame,30+BATTERY_SHIFT,7,3,6,1,top_ink);
    unsigned battery_fill=ui.battery*17u/100u;
    if (ui.known) fill(frame,11+BATTERY_SHIFT,6,battery_fill,8,ui.battery<=20 ? RGB(255,177,132) : mint,16);
    char label[9];
    if (ui.known) {
        unsigned n=to_decimal(label,ui.battery,100);
        label[n]='%';label[n+1]=0;
    } else {label[0]='-';label[1]='-';label[2]=0;}
    battery_text(frame,label);
    fill(frame,MODE_LEFT_LINE,4,1,12,RGB(103,129,142),16);
    fill(frame,MODE_RIGHT_LINE,4,1,12,RGB(103,129,142),16);
    if (ui.known && ui.mode<=4) {
        static const u8 icons[]={CAT_MODE_WIRELESS,CAT_MODE_WIRED,CAT_MODE_BLUETOOTH,CAT_MODE_BLUETOOTH,CAT_MODE_BLUETOOTH};
        unsigned id=icons[ui.mode];
        const CatSprite *mode=&sprites[id];
        int x=MODE_LEFT_LINE+1+(MODE_RIGHT_LINE-MODE_LEFT_LINE-1-mode->w)/2;
        sprite(frame,id,x-mode->x,0,0,16,WIDTH);
    }
    if (ui.known && ui.charge) {
        static const u8 bolt[]={3,7,14,31,63,14,28,48};
        for (unsigned y=0;y<N(bolt);++y) {
            for (unsigned x=0;x<6;++x) {
                if (bolt[y] & (32u>>x))
                    frame[(6+y)*WIDTH+16+BATTERY_SHIFT+x]=RGB(255,196,26);
            }
        }
    }
    typing_counter(frame+COUNTER_X,WIDTH,coin_pose(now));
    int bar_x=RATE_BAR_X+(cat.total>9999u ? 7 : cat.total>=1000u ? 1 : 0);
    int bar_width=(cat.caps?245:257)-RATE_SHIFT-bar_x;
    fill(frame,bar_x,8,bar_width,4,RGB(73,97,112),16);
    unsigned rate=cat.rate>300u ? 300u : cat.rate;
    unsigned extent=rate<=18u ? rate : 18u+((bar_width-18)*(rate-18u)+281u)/282u;
    fill(frame,bar_x,8,extent,4,rate>=260u?gold:mint,16);
    if(cat.caps) {
        const CatSprite *glyph=&sprites[CAT_CAPS];
        rounded(frame,247-RATE_SHIFT,4,13,11,2,RGB(211,242,223));
        sprite(frame,CAT_CAPS,247-RATE_SHIFT+(13-glyph->w)/2-glyph->x,
               4+(11-glyph->h)/2-glyph->y,0,16,WIDTH);
    }
    unsigned n=to_decimal(label,cat.rate,999);
    int rate_width=n==4 ? 22 : (int)n*6-1;
    text(frame,label,284-RATE_SHIFT-rate_width,5,2,11,rate_width,0,top_ink);
    /* The native pixel label for 次/分 from the approved preview. */
    static const u32 unit[]={0x0d80020u,0x0d98032u,0x18cc7f6u,0x706c63eu,0x3fe6258u,0x1fc60c4u,
                              0x19860e6u,0x18c31b6u,0x1ee333au,0x0e61a08u,0x0001800u};
    for (unsigned y=0;y<N(unit);++y)
        for (unsigned x=0;x<27;++x)
            if (unit[y] & (1u<<x)) frame[(5+y)*WIDTH+287-RATE_SHIFT+x]=top_ink;
}

static void rain(u16 *frame,u32 now,unsigned alpha,unsigned shelter)
{
    for (unsigned i=0;i<42;++i) {
        unsigned x=(8u+i*103u)%WIDTH, y=23u+(i*47u+now/5u)%112u;
        unsigned first=y-(i%3u?5u:8u);
        if (first<20u) first=20u;
        unsigned col=x-CAT_SHADE_X;
        if (shelter && col<N(rain_shade) && y>=rain_shade[col]) y=rain_shade[col]-1u;
        if (first<=y) fill(frame,(int)x,(int)first,1,(int)(y-first+1u),RGB(212,233,240),alpha);
    }
}

static void particles(u16 *frame, unsigned season, u32 now, unsigned alpha)
{
    unsigned step = now/17u;
    if (season==CAT_SUMMER || season==CAT_AUTUMN || season==CAT_DAY || season==CAT_RAIN) return;
    for (unsigned i=0; i<20u; ++i) {
        unsigned phase = (i*97u+13u)%251u;
        int x=(int)((i*127u+phase/7u+(season==CAT_NIGHT?0u:step/4u))%WIDTH);
        int y=25+(int)((i*47u+(season==CAT_NIGHT?0u:step/2u))%108u);
        if (season==CAT_NIGHT) pixel(frame,x,y,RGB(255,241,199),alpha*((phase+step/8)%10+5)/16);
        else if (season==CAT_WINTER) {
            int r=2+(int)(i%3u);
            u16 edge=RGB(100,138,166), snow=RGB(251,255,255);
            fill(frame,x-r,y,2*r+1,2,edge,alpha);
            fill(frame,x,y-r,2,2*r+1,edge,alpha);
            if (r>2) {
                point_line(frame,x-2,y-2,4,4,5,edge,alpha);
                point_line(frame,x-2,y+2,4,-4,5,edge,alpha);
            }
            fill(frame,x-r+1,y,2*r-1,1,snow,alpha);
            fill(frame,x,y-r+1,1,2*r-1,snow,alpha);
        } else {
            u16 petal=RGB(232,146,164);
            unsigned a=alpha*12/16;
            pixel(frame,x,y,petal,a);
            fill(frame,x+1,y,2,2,petal,a);
            pixel(frame,x+3,y+1,petal,a);
        }
    }
}

static unsigned scene_alpha(u32 elapsed)
{
    unsigned phase=elapsed%WEATHER_MS;
    if (elapsed<WEATHER_MS || phase>=WEATHER_FADE_MS) return 16;
    unsigned t=phase*256u/WEATHER_FADE_MS;
    return t*t*(768u-2u*t)>>20;
}

/* Separate the two weather layers so serial handling can run between them. */
static unsigned backdrop(u16 *frame, u32 elapsed, unsigned stage)
{
    unsigned slot=(elapsed/WEATHER_MS)%7u, alpha=scene_alpha(elapsed);
    if (alpha<16) {
        unsigned prior=(slot+6u)%7u;
        if (!stage) {
            sprite(frame,prior,0,0,0,16,WIDTH);
            particles(frame,prior,elapsed,16-alpha);
            return 1;
        }
        sprite(frame,slot,0,0,0,alpha,WIDTH);
        particles(frame,slot,elapsed,alpha);
    } else {
        sprite(frame,slot,0,0,0,16,WIDTH);
        particles(frame,slot,elapsed,16);
    }
    return 2;
}

static unsigned leaf_frame(unsigned i,unsigned age)
{
    unsigned n=age/CLIP_STEP_MS;
    if (n>=CAT_CLIP_AUTUMN1_COUNT) n=CAT_CLIP_AUTUMN1_COUNT-1;
    return 1u+(i?CAT_CLIP_AUTUMN2_BASE:CAT_CLIP_AUTUMN1_BASE)+n;
}

/* Input has already been applied to CatGame. Only independent scenery can
 * advance once a paw is active. Phase is independent of typing. */
static unsigned weather_actor(u32 now,u32 elapsed)
{
    u32 visit=elapsed/WEATHER_MS;
    unsigned slot=visit%7u, phase=elapsed%WEATHER_MS;
    if (!ui.scene_seen || visit!=ui.visit) {
        unsigned adjacent=ui.scene_seen && visit==ui.visit+1u;
        ui.outgoing_hat=adjacent && ui.worn;
        ui.outgoing_actor=adjacent && (slot==CAT_AUTUMN || slot==CAT_NIGHT || slot==CAT_SPRING) ?
            ui.shown_actor : 0;
        for (unsigned i=0;i<2;++i) {
            ui.outgoing_leaf[i]=adjacent && ui.leaf_at[i] ?
                (u16)(WEATHER_MS-ui.leaf_at[i]) : 0;
            ui.leaf_at[i]=0;
        }
        ui.scene_seen=1;
        ui.visit=visit;
        ui.worn=ui.action_done=0;
        ui.action_at=ui.bird_at=0;
        ui.bird_pass=0;
    }
    if (cat.paws[0].active || cat.paws[1].active || now-cat.activity_at<CAT_IDLE_FIRST_MS) {
        ui.action_at=0;
        ui.action_done=0;
        ui.outgoing_actor=0;
        return 0;
    }
    if (visit && phase<WEATHER_FADE_MS) {
        if (!ui.outgoing_actor) return 0;
        if (phase<120u) return ui.outgoing_actor;
        /* Put away the fan or umbrella, or wake up during the dissolve. */
        unsigned base=slot==CAT_AUTUMN?CAT_CLIP_SUMMER_BASE:
                      slot==CAT_NIGHT?CAT_CLIP_RAIN_BASE:CAT_CLIP_NIGHT_BASE;
        unsigned last=slot==CAT_SPRING?22u:11u;
        unsigned step=(phase-120u)/CLIP_STEP_MS;
        return step<=last?1u+base+last-step:0;
    }
    if (slot==CAT_AUTUMN) {
        for (unsigned i=0;i<2;++i) {
            if (!ui.leaf_at[i] && phase>=(i?14000u:3000u) &&
                (!i || (ui.leaf_at[0] && phase-ui.leaf_at[0]>=2880u)))
                ui.leaf_at[i]=(u16)phase;
        }
        return 0;
    }
    if (slot==CAT_SPRING) {
        static const u16 launch_at[]={3000u,10000u,17000u};
        if (ui.action_at && now-ui.action_at >= CAT_CLIP_SPRING_START+CAT_CLIP_SPRING_COUNT*CLIP_STEP_MS)
            ui.action_at=0;
        if (!ui.action_at) {
            if (ui.bird_pass>=N(launch_at) || phase<launch_at[ui.bird_pass] ||
                phase>WEATHER_MS-BIRD_FLIGHT_MS ||
                (ui.bird_pass && now-ui.bird_at<CAT_CLIP_BIRD_START+BIRD_FLIGHT_MS)) return 0;
            ui.bird_at=ui.action_at=now-CAT_CLIP_BIRD_START;
            ++ui.bird_pass;
        }
    }
    if (ui.action_done || (slot==CAT_WINTER && ui.worn && !ui.action_at)) return 0;
    if (!ui.action_at) ui.action_at=now;
    u32 age=now-ui.action_at;
    static const struct {u16 base, start, count, loop;} clips[]={
        {CAT_CLIP_SPRING_BASE,CAT_CLIP_SPRING_START,CAT_CLIP_SPRING_COUNT,0},
        {CAT_CLIP_SUMMER_BASE,CAT_CLIP_SUMMER_START,CAT_CLIP_SUMMER_COUNT,SUMMER_LOOP_FRAME},
        {0,0,0,0},
        {CAT_CLIP_WINTER_BASE,CAT_CLIP_WINTER_START,CAT_CLIP_WINTER_COUNT,0},
        {CAT_CLIP_DAY_BASE,CAT_CLIP_DAY_START,CAT_CLIP_DAY_COUNT,0},
        {CAT_CLIP_RAIN_BASE,CAT_CLIP_RAIN_START,CAT_CLIP_RAIN_COUNT,11u},
        {CAT_CLIP_NIGHT_BASE,CAT_CLIP_NIGHT_START,CAT_CLIP_NIGHT_COUNT,22u},
    };
    unsigned start=clips[slot].start, count=clips[slot].count;
    if (slot==CAT_WINTER && age>=2160u) ui.worn=1;
    if (age<start) return 0;
    unsigned n=(age-start)/CLIP_STEP_MS;
    if (n>=count) {
        unsigned loop=clips[slot].loop;
        if (loop) {
            n=loop+(n-loop)%(count-loop);
        } else {
            ui.action_at=0;
            ui.action_done=1;
            return 0;
        }
    }
    return 1u+clips[slot].base+n;
}

static unsigned eased(unsigned fraction)
{
    return (fraction*fraction*(768u-2u*fraction)+32768u)>>16;
}

/* A positive pose is a digit-row lean. A negative pose is an idle stretch. */
static int body_pose(u32 now)
{
    u32 age=now-cat.last_at;
    if (cat.last>=30 && cat.last<=39 && age<270u) {
        if (age<72u) return (int)eased(age*256u/72u);
        if (age<=112u) return 256;
        return (int)eased((270u-age)*256u/158u);
    }
    if (cat.paws[0].active || cat.paws[1].active) return 0;
    u32 phase=(now-cat.activity_at)%8400u;
    if (phase<6500u) return 0;
    phase-=6500u;
    unsigned strength=eased((phase<=950u?phase:1900u-phase)*256u/950u);
    return -(int)((strength*10u+128u)>>8);
}

static void copy_rect(u16 *row,u16 *packed,unsigned width,unsigned height,unsigned restore)
{
    for (unsigned y=0;y<height;++y) {
        if (restore) COPY_BYTES(row,packed,2u*width);
        else COPY_BYTES(packed,row,2u*width);
        row+=WIDTH;
        packed+=width;
    }
}

static u16 *card_transfer(void)
{
    return ui.surface+FRAME_PIXELS+PAW_PIXELS+CARD_PIXELS;
}

static int paws_fit(void)
{
    for (unsigned i=0;i<2;++i) {
        if (!cat.paws[i].active) continue;
        const CatKey *k=lookup_key(cat.paws[i].code);
        if (!k) continue;
        unsigned pose=i?k->right:k->left;
        if ((pose && sprites[pose-1].x<PAW_X) || sprites[k->cap].x<PAW_X) return 0;
    }
    return 1;
}

static void cat_scene(u16 *frame,u32 now,int pose,int quick,int shake,unsigned hat_alpha)
{
    const CatKey *key[2] = {lookup_key(cat.paws[0].code),lookup_key(cat.paws[1].code)};
    unsigned pressed[2] = {cat.paws[0].active&&key[0],cat.paws[1].active&&key[1]};
    unsigned backspace = pressed[1] && cat.paws[1].code==42 && (cat.paws[1].held || (int)(now-cat.paws[1].released)<0);
    int dx=backspace ? -9 : shake;
    int dy=0, stretch=-pose;
    if (pose>0) {
        const CatKey *digit=lookup_key(cat.last);
        int reach_x=(pose*4+128)>>8;
        dx=digit && digit->x>217 ? reach_x : -reach_x;
        dy=(pose*7+128)>>8;
        stretch=(((pose*11+128)>>8)<<8)|((pose*9+128)>>8);
    }
    if (!quick) {
        sprite(frame,cat.ear&&now-cat.ear_at<145?CAT_BODY_EAR:CAT_BODY,dx,dy,stretch,16,WIDTH);
        if (pose>0) for (unsigned i=0;i<2;++i) {
            unsigned other=i^1u;
            if (!pressed[i] && !(pressed[other] && (other?key[other]->hide_right:key[other]->hide_left)))
                sprite(frame,i?CAT_REST_RIGHT:CAT_REST_LEFT,dx,dy,stretch,16,WIDTH);
        }
        sprite(frame,CAT_DESK,0,0,0,16,WIDTH);
        if (ui.paw_cached) {
            copy_rect(frame+PAW_Y*WIDTH+PAW_X,frame+FRAME_PIXELS,PAW_W,PAW_H,0);
            copy_rect(frame+CARD_Y*WIDTH+CARD_X,frame+FRAME_PIXELS+PAW_PIXELS,CARD_W,CARD_H,0);
        }
    }
    for (unsigned i=0;i<2;++i) {
        if (pressed[i]) {
            CatPaw *p=&cat.paws[i];
            unsigned age=p->held||p->pending||(int)(now-p->released)<0?0u:now-p->released;
            sprite(frame,key[i]->cap,0,0,0,age>=CAT_REBOUND_MS?0:(CAT_REBOUND_MS-age)*16u/CAT_REBOUND_MS,WIDTH);
        }
    }
    if (cat.paws[0].held || cat.paws[1].held || pressed[0] || pressed[1])
        sprite(frame,CAT_TAP_MOUTH,dx,dy,stretch,16,WIDTH);
    if (cat.has_activity && cat.speed>=60 && now-cat.last_at<280u) {
        const CatKey *last=lookup_key(cat.last);
        if (last) {
            int off=last->x>267?-1:1;
            unsigned a=(280u-(now-cat.last_at))*16u/280u;
            for (int i=0;i<3;++i)
                point_line(frame,last->x+off*(5+i*3),last->y-5-i*2,off*(4+i),-8,8,gold,a);
        }
    }
    for (unsigned i=0;i<2;++i) {
        if (!pressed[i]) {
            unsigned other=i^1u;
            if (pose>0 || (pressed[other] && (other?key[other]->hide_right:key[other]->hide_left))) continue;
            sprite(frame,i?CAT_REST_RIGHT:CAT_REST_LEFT,dx,dy,stretch,16,WIDTH);
            continue;
        }
        CatPaw *p=&cat.paws[i];
        unsigned age=p->held||p->pending||(int)(now-p->released)<0?0u:now-p->released;
        unsigned paw_sprite=i?key[i]->right:key[i]->left;
        int lifting=!p->held&&!p->pending&&(int)(now-p->released)>=0;
        int rise=p->rebound_first==1u?-4:lifting?-2-(int)(age*10u/CAT_REBOUND_MS):0;
        u32 approach=now-p->stamp;
        if (!lifting && p->code>=30 && p->code<=39 && approach<72u)
            rise-=(int)((72u-approach)*7u/72u);
        if (paw_sprite&&age<CAT_REBOUND_MS)
            sprite(frame,paw_sprite-1,0,rise,0,
                   16u-age*16u/CAT_REBOUND_MS,WIDTH);
        if (age>32u && pose<=0) sprite(frame,i?CAT_REST_RIGHT:CAT_REST_LEFT,dx,dy,stretch,
                            (age-32u)*16u/(CAT_REBOUND_MS-32u),WIDTH);
    }
    if (cat.face) {
        static const u8 art[]={CAT_BLUSH,CAT_SWEAT,CAT_GLASSES};
        sprite(frame,art[cat.face-1],dx,dy,stretch,16,WIDTH);
    } else if (cat.blink) {
        sprite(frame,CAT_SLEEPING,dx,dy,stretch,16,WIDTH);
    } else if (cat.wink) {
        u32 age=now-cat.wink_at;
        sprite(frame,CAT_WINK_EYE,dx,dy,stretch,16,WIDTH);
        u32 progress=age*256u/CAT_HEART_MS;
        int rise=(int)((progress*(512u-progress)*22u+32768u)>>16);
        unsigned alpha=age<96u ? age/6u : age<640u ? 16u : (CAT_HEART_MS-age+31u)/32u;
        sprite(frame,CAT_HEART,dx,dy-rise,stretch,alpha,WIDTH);
    }
    if (cat.total>=500) sprite(frame,CAT_CROWN,dx,dy,stretch,16,WIDTH);
    if (!quick) clip_sprite(frame,CAT_CLIP_HAT_BASE,dx,dy,stretch,hat_alpha);
    if (cat.star) {
        unsigned age=now-cat.star_at;
        sprite(frame,CAT_STAR,0,-(int)(age*10u/1600u),0,(1600u-age)*16u/1600u,WIDTH);
    }
}

#define STOCK_GIF_SLOT R8(0x2003edb2u)
#define STOCK_TRANSITION R8(0x2003edb3u)
#define STOCK_PENDING_SLOT R8(0x2003edb7u)
#define STOCK_S1_SLOT 2u
#define STOCK_GIF_OBJECT R32(0x2003ede8u)
#define STOCK_GIF_PIXELS 0x166cu
#define VIDEO_RAM_END 0x2005f000u

/* The native GIF loader copies the global RGB palette to object + 0x340,
 * away from the RGB565 surface we repaint. Match the original S1 marker
 * colors in that immutable table instead of reading overwritten pixels. */
static u32 current_cat_object(void)
{
    if (STOCK_GIF_SLOT!=STOCK_S1_SLOT ||
        R16(0x2003edbau)!=WIDTH || R16(0x2003edbcu)!=HEIGHT ||
        R16(0x2003edbeu) || R16(0x2003edc0u)) return 0;
    u32 obj=STOCK_GIF_OBJECT;
    if ((obj&3u) || obj<0x20000000u ||
        obj>VIDEO_RAM_END-STOCK_GIF_PIXELS-3u*WIDTH*HEIGHT) return 0;
    if (R32(obj+0x658u)!=obj+STOCK_GIF_PIXELS ||
        R32(obj+0x65cu)!=obj+STOCK_GIF_PIXELS+2u*WIDTH*HEIGHT ||
        R32(obj+0x33cu)!=256u) return 0;
    static const u8 signature[]={255,0,255, 0,255,0, 255,255,0, 0,0,255};
    for (unsigned i=0;i<N(signature);++i) {
        if (R8(obj+0x340u+3u*250u+i)!=signature[i]) return 0;
    }
    return obj;
}

static int surface_matches(void)
{
    return !ui.suspended && ui.active && ui.object &&
           ui.object==current_cat_object();
}

static void original_draw(u16 x,u16 y,u16 w,u16 h,const u8 *p)
{
    ((void(*)(u16,u16,u16,u16,const u8*))0x0805d6f3)(x,y,w,h,p);
}

static u16 elapsed_ms(u32 now, u32 then)
{
    u32 age=now-then;
    return (u16)(age>65534u ? 65534u : age);
}

static void paint(u32 now)
{
    u16 *frame=ui.surface;
    open_assets(now);
    int quick=0;
    unsigned staged=ui.backdrop_stage==2 && !ui.input_dirty;
    if (ui.asset_ready) {
        cat_update(now);
        u32 elapsed=now-ui.weather_start;
        unsigned visit=elapsed/WEATHER_MS, slot=visit%7u, phase=elapsed%WEATHER_MS;
        int same_scene=ui.scene_seen && ui.visit==visit;
        unsigned actor=weather_actor(now,elapsed), alpha=scene_alpha(elapsed);
        ui.shown_actor=(u16)actor;
        unsigned bird=0;
        if (ui.bird_pass) {
            static const u16 bases[]={CAT_CLIP_BIRD_BASE,CAT_CLIP_BIRD2_BASE,CAT_CLIP_BIRD3_BASE};
            unsigned step=(now-ui.bird_at-CAT_CLIP_BIRD_START)/CLIP_STEP_MS;
            if (step<CAT_CLIP_BIRD_COUNT) bird=1u+bases[ui.bird_pass-1]+step;
        }
        /* The old wingtip can straddle the LCD band edge. Present the whole
         * flight frame together, including the first frame that clears it. */
        int flight_update=bird || ui.bird_on_frame;
        if (flight_update) staged=0;
        unsigned hat_alpha=ui.worn?16u:ui.outgoing_hat?16u-alpha:0;
        unsigned leaf[2]={0,0};
        int shake=0;
        for (unsigned i=0;i<2;++i) {
            if (!ui.leaf_at[i]) continue;
            unsigned age=phase-ui.leaf_at[i];
            leaf[i]=leaf_frame(i,age);
            if (age>=1530u && age<1970u && now-cat.activity_at>=CAT_IDLE_FIRST_MS) {
                static const signed char shake_steps[]={0,2,2,-3,-3,3,3,-2,-2,0};
                shake=shake_steps[(age-1530u)/44u];
            }
        }
        int pose=shake?0:body_pose(now);
        unsigned ear=cat.ear && now-cat.ear_at<145u;
        int usable=!flight_update && !actor && !shake && paws_fit()&&!cat.wink&&!cat.blink;
        quick=ui.input_dirty && same_scene && !pose && !ui.body_pose && ui.paw_cached && usable && cat.face==ui.last_face && ear==ui.last_ear &&
              (ui.drawn_total==cat.total || lookup_key(cat.last)) &&
              (int)(now-ui.next_frame)<48;
        if (quick) copy_rect(frame+PAW_Y*WIDTH+PAW_X,frame+FRAME_PIXELS,PAW_W,PAW_H,1);
        else {
            if (ui.backdrop_stage!=2) {
                u32 backdrop_time=ui.backdrop_stage?ui.backdrop_elapsed:elapsed;
                if (backdrop(frame,backdrop_time,ui.backdrop_stage)==1) backdrop(frame,backdrop_time,1);
            }
            ui.paw_cached=usable;
            ui.last_face=cat.face;
            ui.last_ear=(u8)ear;
            if (slot==CAT_RAIN) rain(frame,elapsed,alpha,actor>CAT_CLIP_RAIN_BASE+11u);
            if (slot==CAT_NIGHT && alpha<16)
                rain(frame,elapsed,16-alpha,actor>CAT_CLIP_RAIN_BASE+11u);
            if (bird) clip_sprite(frame,bird-1,0,0,0,alpha);
            ui.bird_on_frame=!!bird;
        }
        ui.clip_paw=(u8)quick;
        ui.body_pose=(short)pose;
        if (actor) {
            sprite(frame,CAT_DESK,0,0,0,16,WIDTH);
            clip_sprite(frame,actor-1,0,0,0,16);
        } else cat_scene(frame,now,pose,quick,shake,hat_alpha);
        for (unsigned i=0;i<2;++i) {
            if (leaf[i]) clip_sprite(frame,leaf[i]-1,0,0,0,alpha);
            if (ui.outgoing_leaf[i])
                clip_sprite(frame,leaf_frame(i,ui.outgoing_leaf[i]+phase)-1,0,0,0,16-alpha);
        }
        ui.clip_paw=0;
        if (!quick) {
            stats(frame,now);
            status(frame,now);
        }
    }
    ui.backdrop_stage=0;
    if (ui.asset_ready) {
        ui.input_dirty=(u8)cat_after_frame(now);
        if (quick) {
            if (ui.drawn_total!=cat.total) {
                u16 *row=frame+CARD_Y*WIDTH+CARD_X;
                copy_rect(row,frame+FRAME_PIXELS+PAW_PIXELS,CARD_W,CARD_H,1);
                key_card(frame,now);
                copy_rect(row,card_transfer(),CARD_W,CARD_H,0);
                ui.card_pending=1;
            }
            /* Pack lower-right rows at the start of the RGB surface. This
             * stays below the first source row and the cached base. */
            copy_rect(frame+PAW_Y*WIDTH+PAW_X,frame,PAW_W,PAW_H,0);
            original_draw(PAW_X,PAW_Y,PAW_W,PAW_H,(const u8*)frame);
        } else {
            ui.card_pending=0;
            ui.band_y=staged?FIRST_BAND:0;
            original_draw(0,0,WIDTH,staged?FIRST_BAND:HEIGHT,(const u8*)frame);
            ui.next_frame=now+(cat.wink||cat.blink||ui.body_pose ? 24u : 32u);
        }
        u32 submitted=clock_ms();
        ui.render_ms=elapsed_ms(submitted,now);
        if (ui.drawn_total!=cat.total) {
            ui.drawn_total=cat.total;
            ui.press_ms=elapsed_ms(submitted,cat.last_at);
            ui.press_pixels=quick?PAW_PIXELS:FRAME_PIXELS;
            ui.press_transfer_pending=1;
            ui.press_transfer_ms=65535u;
        }
    } else {
        ui.paw_cached=0;
        ui.card_pending=0;
        ui.band_y=0;
        ui.next_frame=ui.next_open;
    }
}


static void clear_game(void){
    if(cat_live){cat_init(0);CAT_FILE_FREE(cat_live);cat_live=0;}
}
void cat_owner_pause(void){
    unload_assets();clear_game();
    u8 known=ui.known,battery=ui.battery,charge=ui.charge,mode=ui.mode;
    for(unsigned i=0;i<sizeof ui;i++)((u8*)&ui)[i]=0;
    ui.known=known;ui.battery=battery;ui.charge=charge;ui.mode=mode;
}
int cat_owner_active(void){return surface_matches();}
int cat_owner_marked(void){return current_cat_object()!=0;}
void cat_owner_key(int key,unsigned raw5,unsigned raw6){
    (void)raw5;
    if(ui.active&&cat_live&&(u16)key){
        cat_preview_tap((u16)key,raw6&1u,clock_ms());
        ui.input_dirty=1;
    }
}
void cat_owner_status(unsigned battery,unsigned charge,unsigned mode){
    ui.battery=battery>100?100:(u8)battery;ui.charge=(u8)charge;
    ui.mode=(u8)mode;ui.known=1;
}
int cat_owner_step(void){
    if(LCD_BUSY)return ui.active;
    u32 obj=current_cat_object();
    int leaving=obj&&STOCK_TRANSITION==1u&&STOCK_PENDING_SLOT!=STOCK_S1_SLOT;
    if(!obj||leaving){cat_owner_pause();fault_object=0;return 0;}
    if(fault_object==obj)return 0;
    u32 now=clock_ms();
    if(!ui.active||ui.object!=obj){
        if(ui.object!=obj){cat_owner_pause();ui.next_open=0;ui.object=obj;}
        if(!ui.asset_ready){
            if((int)(now-ui.next_open)<0)return 0;
            open_assets(now);
            if(!ui.asset_ready)return 0;
        }
        if(!cat_live)cat_live=CAT_FILE_ALLOC(sizeof(CatGame));
        if(!cat_live){cat_owner_pause();ui.object=obj;ui.next_open=now+5000u;return 0;}
        cat_init(now);
        ui.active=1;ui.object=obj;ui.surface=(u16*)(obj+STOCK_GIF_PIXELS);
        ui.next_frame=now;ui.next_open=now;ui.paw_cached=0;
        ui.card_pending=0;ui.backdrop_stage=0;ui.band_y=0;
        ui.drawn_total=cat.total;ui.counter_total=cat.total;
        ui.counter_pose=(u8)coin_pose(now);ui.press_ms=65535u;
        ui.clock_started=1;ui.weather_start=now;
    }
    if(!ui.asset_ready){fault_object=obj;cat_owner_pause();return -1;}
    if(ui.press_transfer_pending){
        ui.press_transfer_ms=(u16)LCD_TRANSFER_MS;ui.press_transfer_pending=0;
    }
    /* Original upstream image worker scheduling; original painter is unchanged. */
    if(ui.input_dirty&&ui.asset_ready){paint(now);}
    else if(ui.card_pending){ui.card_pending=0;original_draw(CARD_X,CARD_Y,CARD_W,CARD_H,(const u8*)card_transfer());}
    else if(ui.band_y){
        unsigned y=ui.band_y;ui.band_y=y+NEXT_BAND<HEIGHT?(u8)(y+NEXT_BAND):0;
        original_draw(0,(u16)y,WIDTH,NEXT_BAND,(const u8*)(ui.surface+y*WIDTH));
    } else if((int)(now-ui.next_frame)>=0){
        if(ui.asset_ready&&ui.backdrop_stage<2){
            if(!ui.backdrop_stage)ui.backdrop_elapsed=now-ui.weather_start;
            ui.backdrop_stage=(u8)backdrop(ui.surface,ui.backdrop_elapsed,ui.backdrop_stage);
        }else paint(now);
    } else if(ui.asset_ready){
        unsigned pose=coin_pose(now);
        if(ui.counter_total!=cat.total||ui.counter_pose!=pose){
            u16 *tile=card_transfer()+CARD_PIXELS;
            typing_counter(tile,COUNTER_W,pose);
            original_draw(COUNTER_X,0,COUNTER_W,COUNTER_H,(const u8*)tile);
        }
    }
    return 1;
}
