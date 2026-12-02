// Copyright 2026 Anzood
// SPDX-License-Identifier: GPL-2.0-or-later

#include "screen.h"

#include <string.h>

#include "oled_assets.h"

#define W 128
#define H 64

#define ICON 24
#define GAP 6
#define ICON_Y 11
#define NAME_Y 15
#define TILE_X 6
#define TILE_STEP 30
#define TILE_Y 40
#define TILE_W 26
#define TILE_H 19
#define GLYPH 11
#define LOCK_W 7
#define LOCK_H 9
#define LAYERS 6
#define FN_LAYER 4

static const char *const layer_names[LAYERS] = {"DEFAULT", "SYMBOLS", "NAV", "NUMBERS", "KEYS", "ADJUST"};

static uint8_t *fb;

static void put(int x, int y, bool on) {
    if (x < 0 || x >= W || y < 0 || y >= H) return;
    uint8_t bit = 1 << (y % 8);
    if (on) {
        fb[(y / 8) * W + x] |= bit;
    } else {
        fb[(y / 8) * W + x] &= ~bit;
    }
}

static void rect(int x, int y, int w, int h, bool fill) {
    for (int j = 0; j < h; j++) {
        for (int i = 0; i < w; i++) {
            if (fill || i == 0 || i == w - 1 || j == 0 || j == h - 1) put(x + i, y + j, true);
        }
    }
}

// Rectangle with one pixel cut from each corner
static void rrect(int x, int y, int w, int h, bool fill) {
    rect(x, y, w, h, fill);
    put(x, y, false);
    put(x + w - 1, y, false);
    put(x, y + h - 1, false);
    put(x + w - 1, y + h - 1, false);
}

static void hline(int x0, int x1, int y) {
    for (int x = x0; x <= x1; x++) put(x, y, true);
}

static void text(int x, int y, const char *s, int scale) {
    for (; *s; s++, x += 6 * scale) {
        uint8_t c = (uint8_t)*s;
        if (c < 0x20 || c > 0x7E) continue;
        for (int cx = 0; cx < 6; cx++) {
            uint8_t col = pgm_read_byte(&oled_font[c - 0x20][cx]);
            for (int cy = 0; cy < 8; cy++) {
                if (!(col >> cy & 1)) continue;
                for (int dx = 0; dx < scale; dx++) {
                    for (int dy = 0; dy < scale; dy++) put(x + cx * scale + dx, y + cy * scale + dy, true);
                }
            }
        }
    }
}

// Bitmap rows, leftmost pixel in bit (w - 1); only set pixels are drawn
static void bits(int x, int y, uint32_t row, int w, bool on) {
    for (int i = 0; i < w; i++) {
        if (row >> (w - 1 - i) & 1) put(x + i, y, on);
    }
}

static void lock_badge(int x, uint8_t letter, bool on) {
    rect(x, 0, LOCK_W, LOCK_H, on);
    for (int j = 0; j < 5; j++) bits(x + 2, 2 + j, pgm_read_byte(&oled_tiny[letter][j]), 3, !on);
}

void screen_render(const screen_state_t *s, uint8_t buf[SCREEN_BUF_SIZE]) {
    fb = buf;
    memset(buf, 0, SCREEN_BUF_SIZE);

    uint8_t layer  = s->layer < LAYERS ? s->layer : 0;
    uint8_t sticky = s->sticky & 0x0F;
    uint8_t held   = s->held & 0x0F & ~sticky;

    text(1, 1, "kryla", 1);
    lock_badge(110, 0, s->caps);
    lock_badge(119, 1, s->num);

    const char *name = layer_names[layer];
    int         x0   = (W - (ICON + GAP + (int)strlen(name) * 12)) / 2;
    if (layer == FN_LAYER) {
        text(x0, NAME_Y, "Fn", 2);
    } else {
        for (int j = 0; j < ICON; j++) bits(x0, ICON_Y + j, pgm_read_dword(&oled_layer_icons[layer][j]), ICON, true);
    }
    text(x0 + ICON + GAP, NAME_Y, name, 2);

    for (int i = 0; i < 4; i++) {
        uint8_t bit    = 1 << i;
        int     x      = TILE_X + i * TILE_STEP;
        bool    active = (held | sticky) & bit;
        rrect(x, TILE_Y, TILE_W, TILE_H, active);
        int gx = x + (TILE_W - GLYPH) / 2, gy = TILE_Y + (TILE_H - GLYPH) / 2;
        for (int j = 0; j < GLYPH; j++) bits(gx, gy + j, pgm_read_word(&oled_mod_glyphs[i][j]), GLYPH, !active);
        if (sticky & bit) hline(x + 3, x + TILE_W - 4, TILE_Y + TILE_H + 1);
    }
}
