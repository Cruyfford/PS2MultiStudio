/*
 * Cruyfford PS2 Launcher (CRLAUNCH.ELF)
 * Multi-game disc menu with background music, three layouts and
 * pre-rendered (any language, incl. Arabic) text.
 *
 * Everything visual is prepared on the PC by PS2 Multi-Game Studio:
 *   cdrom0:\CRLN\MENU.CFG   - settings + item list
 *   cdrom0:\CRLN\*.TEX      - RGBA textures ("CRTX" header)
 *   cdrom0:\CRLN\MUSIC.PCM  - raw signed 16-bit PCM (optional)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <malloc.h>
#include <math.h>

#include <kernel.h>
#include <sifrpc.h>
#include <loadfile.h>
#include <iopcontrol.h>
#include <sbv_patches.h>
#include <libpad.h>
#include <audsrv.h>
#include <gsKit.h>
#include <dmaKit.h>

/* Embedded IOP modules (bin2c) */
extern unsigned char sio2man_irx[];
extern unsigned int size_sio2man_irx;
extern unsigned char padman_irx[];
extern unsigned int size_padman_irx;
extern unsigned char libsd_irx[];
extern unsigned int size_libsd_irx;
extern unsigned char audsrv_irx[];
extern unsigned int size_audsrv_irx;

#define BASE "cdrom0:\\CRLN\\"
#define MAX_ITEMS 128
#define SCR_W 640.0f
#define SCR_H 448.0f

enum { LAYOUT_CAROUSEL = 0, LAYOUT_GRID = 1, LAYOUT_LIST = 2 };

typedef struct {
    char path[96];
    GSTEXTURE cover, title, desc;
    int has_cover, has_title, has_desc;
} Item;

static GSGLOBAL *gs;
static Item items[MAX_ITEMS];
static int n_items = 0;
static int layout = LAYOUT_CAROUSEL;
static int rtl = 0;
static int pal = 0;
static u32 accent = 0x7C5CFF;
static int volume = 80;
static char music_name[32] = "";
static int music_rate = 22050, music_ch = 2;
static GSTEXTURE t_bg, t_header, t_hint, t_frame, t_loading;
static int has_bg, has_header, has_hint, has_frame, has_loading;

/* ------------------------------------------------------------------ */
/* Files                                                               */
/* ------------------------------------------------------------------ */
static void make_path(char *out, const char *name)
{
    sprintf(out, BASE "%s;1", name);
}

static int load_tex(const char *name, GSTEXTURE *t)
{
    char p[128];
    unsigned char hdr[12];
    FILE *f;
    u32 w, h, size;

    memset(t, 0, sizeof(*t));
    if (!name || !name[0])
        return 0;
    make_path(p, name);
    f = fopen(p, "rb");
    if (!f)
        return 0;
    if (fread(hdr, 1, 12, f) != 12 || memcmp(hdr, "CRTX", 4) != 0) {
        fclose(f);
        return 0;
    }
    w = hdr[4] | (hdr[5] << 8);
    h = hdr[6] | (hdr[7] << 8);
    if (w == 0 || h == 0 || w > 1024 || h > 1024) {
        fclose(f);
        return 0;
    }
    size = w * h * 4;
    t->Mem = memalign(128, size);
    if (!t->Mem) {
        fclose(f);
        return 0;
    }
    if (fread(t->Mem, 1, size, f) != size) {
        fclose(f);
        free(t->Mem);
        t->Mem = NULL;
        return 0;
    }
    fclose(f);
    t->Width = w;
    t->Height = h;
    t->PSM = GS_PSM_CT32;
    t->Filter = GS_FILTER_LINEAR;
    t->Delayed = 1;
    t->Vram = 0;
    gsKit_setup_tbw(t);
    return 1;
}

static u32 parse_hex(const char *s)
{
    return (u32)strtoul(s, NULL, 16);
}

static char *trim(char *s)
{
    char *e;
    while (*s == ' ' || *s == '\t')
        s++;
    e = s + strlen(s);
    while (e > s && (e[-1] == '\r' || e[-1] == '\n' || e[-1] == ' ' || e[-1] == '\t'))
        *--e = 0;
    return s;
}

static int load_config(void)
{
    char p[128], line[256];
    FILE *f;

    make_path(p, "MENU.CFG");
    f = fopen(p, "rb");
    if (!f)
        return 0;
    while (fgets(line, sizeof(line), f)) {
        char *l = trim(line), *v;
        if (!*l || *l == '#')
            continue;
        v = strchr(l, '=');
        if (!v)
            continue;
        *v++ = 0;
        if (!strcmp(l, "LAYOUT"))
            layout = !strcmp(v, "grid") ? LAYOUT_GRID : (!strcmp(v, "list") ? LAYOUT_LIST : LAYOUT_CAROUSEL);
        else if (!strcmp(l, "RTL"))
            rtl = atoi(v);
        else if (!strcmp(l, "VMODE"))
            pal = !strcmp(v, "PAL");
        else if (!strcmp(l, "ACCENT"))
            accent = parse_hex(v);
        else if (!strcmp(l, "VOLUME"))
            volume = atoi(v);
        else if (!strcmp(l, "MUSIC"))
            strncpy(music_name, v, sizeof(music_name) - 1);
        else if (!strcmp(l, "RATE"))
            music_rate = atoi(v);
        else if (!strcmp(l, "CHANNELS"))
            music_ch = atoi(v);
        else if (!strcmp(l, "ITEM") && n_items < MAX_ITEMS) {
            /* ITEM=<elf path>|<cover>|<title>|<desc> */
            char *fld[4] = {v, "", "", ""};
            int k;
            for (k = 1; k < 4; k++) {
                char *bar = strchr(fld[k - 1], '|');
                if (!bar)
                    break;
                *bar = 0;
                fld[k] = bar + 1;
            }
            strncpy(items[n_items].path, fld[0], sizeof(items[n_items].path) - 1);
            items[n_items].cover.Mem = NULL;
            /* store texture names temporarily in a static table */
            {
                static char names[MAX_ITEMS][3][16];
                strncpy(names[n_items][0], fld[1], 15);
                strncpy(names[n_items][1], fld[2], 15);
                strncpy(names[n_items][2], fld[3], 15);
                items[n_items].has_cover = load_tex(names[n_items][0], &items[n_items].cover);
                items[n_items].has_title = load_tex(names[n_items][1], &items[n_items].title);
                items[n_items].has_desc = load_tex(names[n_items][2], &items[n_items].desc);
            }
            n_items++;
        }
    }
    fclose(f);
    return 1;
}

/* ------------------------------------------------------------------ */
/* IOP / pad / audio                                                   */
/* ------------------------------------------------------------------ */
static char padbuf[256] __attribute__((aligned(64)));
static int audio_ok = 0;
static int audsrv_up = 0;
static FILE *music_f = NULL;
static int fill_sema = -1;
static unsigned char music_chunk[4096] __attribute__((aligned(64)));

static void reset_iop(void)
{
    SifInitRpc(0);
    while (!SifIopReset("", 0)) {
    }
    while (!SifIopSync()) {
    }
    SifInitRpc(0);
    sbv_patch_enable_lmb();
    sbv_patch_disable_prefix_check();
}

static void load_modules(void)
{
    int ret;
    SifExecModuleBuffer(sio2man_irx, size_sio2man_irx, 0, NULL, &ret);
    SifExecModuleBuffer(padman_irx, size_padman_irx, 0, NULL, &ret);
    if (SifExecModuleBuffer(libsd_irx, size_libsd_irx, 0, NULL, &ret) < 0)
        SifLoadModule("rom0:LIBSD", 0, NULL);
    if (SifExecModuleBuffer(audsrv_irx, size_audsrv_irx, 0, NULL, &ret) >= 0)
        audio_ok = 1;
}

static void pad_init(void)
{
    int tries = 0;
    padInit(0);
    padPortOpen(0, 0, padbuf);
    while (tries++ < 300) {
        int st = padGetState(0, 0);
        if (st == PAD_STATE_STABLE || st == PAD_STATE_FINDCTP1)
            break;
        gsKit_vsync_wait();
    }
}

static u32 pad_old = 0;
static int repeat_cnt = 0;

static u32 pad_poll(void)
{
    struct padButtonStatus b;
    u32 now = 0, pressed;
    int st = padGetState(0, 0);
    if ((st == PAD_STATE_STABLE || st == PAD_STATE_FINDCTP1) && padRead(0, 0, &b) != 0)
        now = 0xffff ^ b.btns;
    pressed = now & ~pad_old;
    /* auto-repeat for directions */
    if (now & (PAD_LEFT | PAD_RIGHT | PAD_UP | PAD_DOWN)) {
        if (now == pad_old) {
            if (++repeat_cnt > 22 && (repeat_cnt % 6) == 0)
                pressed |= now & (PAD_LEFT | PAD_RIGHT | PAD_UP | PAD_DOWN);
        } else
            repeat_cnt = 0;
    } else
        repeat_cnt = 0;
    pad_old = now;
    return pressed;
}

static int fill_cb(void *arg)
{
    iSignalSema((int)(u32)arg);
    return 0;
}

static void music_start(void)
{
    char p[128];
    struct audsrv_fmt_t fmt;
    ee_sema_t sema;

    if (!audio_ok || !music_name[0])
        return;
    if (audsrv_init() != 0) {
        audio_ok = 0;
        return;
    }
    audsrv_up = 1;
    make_path(p, music_name);
    music_f = fopen(p, "rb");
    if (!music_f)
        return;
    fmt.bits = 16;
    fmt.freq = music_rate;
    fmt.channels = music_ch;
    audsrv_set_format(&fmt);
    audsrv_set_volume(volume > MAX_VOLUME ? MAX_VOLUME : volume);
    sema.init_count = 1;
    sema.max_count = 1;
    sema.option = 0;
    fill_sema = CreateSema(&sema);
    audsrv_on_fillbuf(sizeof(music_chunk), fill_cb, (void *)(u32)fill_sema);
}

static void music_pump(void)
{
    int i;
    if (!music_f || fill_sema < 0)
        return;
    for (i = 0; i < 4; i++) {
        int n;
        if (PollSema(fill_sema) != fill_sema)
            break;
        n = fread(music_chunk, 1, sizeof(music_chunk), music_f);
        if (n < (int)sizeof(music_chunk)) { /* loop */
            fseek(music_f, 0, SEEK_SET);
            if (n <= 0)
                n = fread(music_chunk, 1, sizeof(music_chunk), music_f);
        }
        if (n > 0)
            audsrv_play_audio((char *)music_chunk, n);
    }
}

static void music_stop(void)
{
    if (music_f) {
        audsrv_stop_audio();
        fclose(music_f);
        music_f = NULL;
    }
    if (audsrv_up) {
        audsrv_quit();
        audsrv_up = 0;
    }
}

/* ------------------------------------------------------------------ */
/* Drawing helpers                                                     */
/* ------------------------------------------------------------------ */
#define RGBA(r, g, b, a) GS_SETREG_RGBAQ((r), (g), (b), (a), 0x00)
#define WHITE(a) RGBA(0x80, 0x80, 0x80, (a))

static float mx(float x, float w)
{
    return rtl ? (SCR_W - x - w) : x;
}

static void draw_tex(GSTEXTURE *t, float x, float y, float w, float h, int alpha)
{
    if (!t->Mem)
        return;
    gsKit_TexManager_bind(gs, t);
    gsKit_prim_sprite_texture(gs, t, x, y, 0.0f, 0.0f, x + w, y + h, (float)t->Width, (float)t->Height, 1, WHITE(alpha));
}

/* draw at native size, x is the anchor: 0=left 1=center 2=right */
static void draw_tex_at(GSTEXTURE *t, float x, float y, float scale, int anchor, int alpha)
{
    float w, h;
    if (!t->Mem)
        return;
    w = t->Width * scale;
    h = t->Height * scale;
    if (anchor == 1)
        x -= w / 2;
    else if (anchor == 2)
        x -= w;
    draw_tex(t, x, y, w, h, alpha);
}

static void rect(float x, float y, float w, float h, u64 col)
{
    gsKit_prim_sprite(gs, x, y, x + w, y + h, 1, col);
}

static u64 accent_col(int a)
{
    return RGBA(((accent >> 16) & 0xff) >> 1, ((accent >> 8) & 0xff) >> 1, (accent & 0xff) >> 1, a);
}

static void frame(float x, float y, float w, float h, int a)
{
    if (has_frame) {
        float pad = 14;
        draw_tex(&t_frame, x - pad, y - pad, w + pad * 2, h + pad * 2, a);
    } else {
        float b = 4;
        rect(x - b, y - b, w + 2 * b, b, accent_col(a));
        rect(x - b, y + h, w + 2 * b, b, accent_col(a));
        rect(x - b, y, b, h, accent_col(a));
        rect(x + w, y, b, h, accent_col(a));
    }
}

static void draw_cover(Item *it, float x, float y, float w, float h, int a)
{
    if (it->has_cover)
        draw_tex(&it->cover, x, y, w, h, a);
    else
        rect(x, y, w, h, RGBA(0x18, 0x14, 0x30, a));
}

/* ------------------------------------------------------------------ */
/* Layouts                                                             */
/* ------------------------------------------------------------------ */
static float scroll = 0.0f; /* animated selection position */

static void draw_info(int sel, float y)
{
    Item *it = &items[sel];
    if (it->has_title)
        draw_tex_at(&it->title, SCR_W / 2, y, 1.0f, 1, 0x80);
    if (it->has_desc)
        draw_tex_at(&it->desc, SCR_W / 2, y + it->title.Height - 2, 1.0f, 1, 0x70);
}

static void layout_carousel(int sel)
{
    const float cw = 120, ch = 142, gap = 148;
    int i;
    float cx = SCR_W / 2, cy = 188;
    /* draw farthest first so the selected one is on top */
    int order[MAX_ITEMS], n = 0, k;
    for (i = 0; i < n_items; i++) {
        float d = fabsf(i - scroll);
        if (d < 3.6f)
            order[n++] = i;
    }
    for (k = 0; k < n; k++) { /* simple sort by distance desc */
        int j;
        for (j = k + 1; j < n; j++)
            if (fabsf(order[j] - scroll) > fabsf(order[k] - scroll)) {
                int t = order[k];
                order[k] = order[j];
                order[j] = t;
            }
    }
    for (k = 0; k < n; k++) {
        float d, s, w, h, x, y;
        int a;
        i = order[k];
        d = i - scroll;
        s = 1.0f + 0.42f * fmaxf(0.0f, 1.0f - fabsf(d));
        w = cw * s;
        h = ch * s;
        x = cx + d * gap * (rtl ? -1 : 1) - w / 2;
        y = cy - h / 2;
        a = (int)(0x80 - fminf(fabsf(d), 3.0f) * 0x18);
        rect(x + 6, y + 8, w, h, RGBA(0, 0, 0, 0x30)); /* shadow */
        draw_cover(&items[i], x, y, w, h, a);
        if (i == sel)
            frame(x, y, w, h, 0x80);
    }
    /* page dots */
    if (n_items > 1 && n_items <= 40) {
        float dw = 8, dg = 6, total = n_items * dw + (n_items - 1) * dg, x0 = (SCR_W - total) / 2;
        for (i = 0; i < n_items; i++) {
            float x = mx(x0 + i * (dw + dg), dw);
            rect(x, 308, dw, 4, i == sel ? accent_col(0x80) : RGBA(0x40, 0x40, 0x48, 0x60));
        }
    }
    draw_info(sel, 316);
}

static void layout_grid(int sel)
{
    const int cols = 5;
    const float cw = 86, ch = 102, gx = 104, gy = 118;
    float x0 = (SCR_W - (cols - 1) * gx - cw) / 2, y0 = 84;
    float top = scroll / cols - 1.0f; /* two visible rows, selected row kept on screen */
    int i;
    if (top < 0.0f)
        top = 0.0f;
    for (i = 0; i < n_items; i++) {
        int r = i / cols, c = i % cols;
        float y = y0 + (r - top) * gy, x;
        float s = (i == sel) ? 1.12f : 1.0f, w = cw * s, h = ch * s;
        if (y < 40 || y > 215)
            continue;
        x = mx(x0 + c * gx, cw) - (w - cw) / 2;
        y -= (h - ch) / 2;
        rect(x + 4, y + 6, w, h, RGBA(0, 0, 0, 0x28));
        draw_cover(&items[i], x, y, w, h, i == sel ? 0x80 : 0x68);
        if (i == sel)
            frame(x, y, w, h, 0x80);
    }
    draw_info(sel, 330);
}

static void layout_list(int sel)
{
    const float row_h = 40, list_w = 330;
    float lx = rtl ? SCR_W - 40 - list_w : 40, ly = 96;
    float big_w = 190, big_h = 225, bx = rtl ? 50 : SCR_W - 50 - big_w, by = 100;
    int first, i;
    first = (int)(scroll + 0.5f) - 3;
    if (first > n_items - 7)
        first = n_items - 7;
    if (first < 0)
        first = 0;
    /* highlight bar (animated) */
    rect(lx - 8, ly + (scroll - first) * row_h - 4, list_w + 16, row_h, accent_col(0x50));
    for (i = first; i < n_items && i < first + 7; i++) {
        Item *it = &items[i];
        float y = ly + (i - first) * row_h;
        if (it->has_title) {
            float sc = (row_h - 8) / (float)it->title.Height;
            float w = it->title.Width * sc;
            if (w > list_w) {
                sc *= list_w / w;
                w = list_w;
            }
            draw_tex(&it->title, rtl ? lx + list_w - w : lx, y, w, it->title.Height * sc, i == sel ? 0x80 : 0x58);
        }
    }
    rect(bx + 8, by + 10, big_w, big_h, RGBA(0, 0, 0, 0x30));
    draw_cover(&items[sel], bx, by, big_w, big_h, 0x80);
    frame(bx, by, big_w, big_h, 0x80);
    if (items[sel].has_desc)
        draw_tex_at(&items[sel].desc, bx + big_w / 2, by + big_h + 22, 0.8f, 1, 0x70);
}

/* ------------------------------------------------------------------ */
/* Launch                                                              */
/* ------------------------------------------------------------------ */
static void render_frame(int sel, int fade);

static void launch(int sel)
{
    int f;
    char path[96];
    strcpy(path, items[sel].path);
    for (f = 0; f <= 0x80; f += 8) {
        music_pump();
        if (music_f)
            audsrv_set_volume(volume * (0x80 - f) / 0x80);
        render_frame(sel, f);
    }
    music_stop();
    padPortClose(0, 0);
    padEnd();
    gsKit_vram_clear(gs);
    /* clean IOP like a fresh boot, then let the BIOS load the game */
    SifIopReset("", 0);
    while (!SifIopSync()) {
    }
    SifInitRpc(0);
    SifExitRpc();
    LoadExecPS2(path, 0, NULL);
}

/* ------------------------------------------------------------------ */
/* Main loop                                                           */
/* ------------------------------------------------------------------ */
static void render_frame(int sel, int fade)
{
    gsKit_clear(gs, RGBA(0x08, 0x08, 0x10, 0x80));
    if (has_bg)
        draw_tex(&t_bg, 0, 0, SCR_W, SCR_H, 0x80);
    if (has_header)
        draw_tex_at(&t_header, SCR_W / 2, 26, 1.0f, 1, 0x80);
    if (n_items > 0) {
        if (layout == LAYOUT_GRID)
            layout_grid(sel);
        else if (layout == LAYOUT_LIST)
            layout_list(sel);
        else
            layout_carousel(sel);
    }
    if (has_hint)
        draw_tex_at(&t_hint, SCR_W / 2, SCR_H - t_hint.Height - 18, 1.0f, 1, 0x70);
    if (fade > 0) {
        rect(0, 0, SCR_W, SCR_H, RGBA(0, 0, 0, fade > 0x80 ? 0x80 : fade));
        if (has_loading && fade >= 0x60)
            draw_tex_at(&t_loading, SCR_W / 2, SCR_H / 2 - t_loading.Height / 2.0f, 1.0f, 1, 0x80);
    }
    gsKit_queue_exec(gs);
    gsKit_sync_flip(gs);
    gsKit_TexManager_nextFrame(gs);
}

int main(int argc, char *argv[])
{
    int sel = 0, fade_in = 0x80;

    reset_iop();
    load_modules();

    gs = gsKit_init_global();
    load_config(); /* needs to run before mode setup for VMODE */
    gs->Mode = pal ? GS_MODE_PAL : GS_MODE_NTSC;
    gs->Interlace = GS_INTERLACED;
    gs->Field = GS_FIELD;
    gs->Width = 640;
    gs->Height = 448;
    gs->PSM = GS_PSM_CT16S;
    gs->PSMZ = GS_PSMZ_16S;
    gs->ZBuffering = GS_SETTING_OFF;
    gs->DoubleBuffering = GS_SETTING_ON;
    gs->PrimAlphaEnable = GS_SETTING_ON;
    gs->Dithering = GS_SETTING_ON;

    dmaKit_init(D_CTRL_RELE_OFF, D_CTRL_MFD_OFF, D_CTRL_STS_UNSPEC, D_CTRL_STD_OFF, D_CTRL_RCYC_8, 1 << DMA_CHANNEL_GIF);
    dmaKit_chan_init(DMA_CHANNEL_GIF);
    gsKit_set_primalpha(gs, GS_SETREG_ALPHA(0, 1, 0, 1, 0), 0);
    gsKit_set_clamp(gs, GS_CMODE_CLAMP);
    gsKit_vram_clear(gs);
    gsKit_init_screen(gs);
    gsKit_TexManager_init(gs);
    gsKit_mode_switch(gs, GS_ONESHOT);

    has_bg = load_tex("BG.TEX", &t_bg);
    has_header = load_tex("HEADER.TEX", &t_header);
    has_hint = load_tex("HINT.TEX", &t_hint);
    has_frame = load_tex("FRAME.TEX", &t_frame);
    has_loading = load_tex("LOADING.TEX", &t_loading);

    pad_init();
    music_start();

    while (1) {
        u32 p = pad_poll();
        int step = 1, prev = sel;
        int next_key = rtl ? PAD_LEFT : PAD_RIGHT, prev_key = rtl ? PAD_RIGHT : PAD_LEFT;

        music_pump();
        if (layout == LAYOUT_GRID) {
            if (p & next_key) sel++;
            if (p & prev_key) sel--;
            if (p & PAD_DOWN) sel += 5;
            if (p & PAD_UP) sel -= 5;
        } else if (layout == LAYOUT_LIST) {
            if (p & PAD_DOWN) sel++;
            if (p & PAD_UP) sel--;
            if (p & next_key) sel += 7;
            if (p & prev_key) sel -= 7;
        } else {
            if (p & next_key) sel += step;
            if (p & prev_key) sel -= step;
            if (p & PAD_DOWN) sel += 5;
            if (p & PAD_UP) sel -= 5;
        }
        if (n_items > 0) {
            if (sel < 0) sel = (prev == 0) ? n_items - 1 : 0;
            if (sel >= n_items) sel = (prev == n_items - 1) ? 0 : n_items - 1;
        } else
            sel = 0;
        scroll += (sel - scroll) * 0.22f;
        if (fabsf(sel - scroll) < 0.002f)
            scroll = sel;

        if (n_items > 0 && (p & (PAD_CROSS | PAD_START | PAD_CIRCLE)))
            launch(sel);

        render_frame(sel, fade_in);
        if (fade_in > 0)
            fade_in -= 6;
        if (fade_in < 0)
            fade_in = 0;
    }
    return 0;
}
