#!/usr/bin/env python3
"""Kryla OLED screen: pictures, reference renderer and C header export.

The pictures here are the single source for the screen: `render()` draws
the reference frame, `header` exports the same bitmaps for the firmware
(keyboards/kryla/keymaps/default/oled_assets.h), `png` draws previews.

    python3 tools/oled_screen.py header --font <qmk_firmware>/drivers/oled/glcdfont.c
    python3 tools/oled_screen.py png --font <glcdfont.c> --out <dir>

Without --font the font path comes from the GLCDFONT environment variable.
"""

import argparse
import os
import re
from pathlib import Path

W, H = 128, 64
ROOT = Path(__file__).resolve().parent.parent
HEADER = ROOT / "keyboards/kryla/keymaps/default/oled_assets.h"

# Layer index = keymap enum: DEF, SYM, NAV, NUM, FN, ADJ
LAYER_NAMES = ["DEFAULT", "SYMBOLS", "NAV", "NUMBERS", "KEYS", "ADJUST"]
FN_LAYER = 4

# Mod mask bits, Mac order of the tiles
MODS = ["ctrl", "alt", "shift", "gui"]

# Geometry (see docs/superpowers/specs/2026-12-02-oled-screen-design.md)
ICON = 24
GAP = 6
ICON_Y = 11
NAME_Y = 15
TILE_X, TILE_STEP, TILE_Y, TILE_W, TILE_H = 6, 30, 40, 26, 19
GLYPH = 11
LOCK_X = (110, 119)
LOCK_W, LOCK_H = 7, 9

MOD_GLYPHS = [
    [  # ctrl
        "...........",
        "...........",
        "...........",
        ".....X.....",
        "....X.X....",
        "...X...X...",
        "..X.....X..",
        ".X.......X.",
        "...........",
        "...........",
        "...........",
    ],
    [  # alt
        "...........",
        "...........",
        "XXX....XXXX",
        "..X........",
        "...X.......",
        "....X......",
        ".....X.....",
        "......X....",
        ".......XXXX",
        "...........",
        "...........",
    ],
    [  # shift
        ".....X.....",
        "....X.X....",
        "...X...X...",
        "..X.....X..",
        ".X.......X.",
        "XXXX...XXXX",
        "...X...X...",
        "...X...X...",
        "...X...X...",
        "...X...X...",
        "...XXXXX...",
    ],
    [  # gui
        ".XX.....XX.",
        "X..X...X..X",
        "X..X...X..X",
        ".XXXXXXXXX.",
        "...X...X...",
        "...X...X...",
        "...X...X...",
        ".XXXXXXXXX.",
        "X..X...X..X",
        "X..X...X..X",
        ".XX.....XX.",
    ],
]

TINY = [
    [".X.", "X.X", "XXX", "X.X", "X.X"],  # A: Caps Lock
    [".X.", "XX.", ".X.", ".X.", "XXX"],  # 1: Num Lock
]

_font = None


def load_font(path):
    raw = Path(path).read_text()
    body = re.sub(r"//.*", "", raw[raw.index("font[] PROGMEM = {"):])
    return [int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]{2})", body)]


def font():
    global _font
    if _font is None:
        _font = load_font(os.environ["GLCDFONT"])
    return _font


class Grid:
    """1-bit 128 x 64 canvas."""

    def __init__(self, w=W, h=H):
        self.w, self.h = w, h
        self.px = [[False] * w for _ in range(h)]

    def put(self, x, y, on=True):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y][x] = on

    def get(self, x, y):
        return self.px[y][x]

    def rect(self, x, y, w, h, fill):
        for j in range(h):
            for i in range(w):
                edge = i in (0, w - 1) or j in (0, h - 1)
                if fill or edge:
                    self.put(x + i, y + j)

    def line(self, x0, y0, x1, y1):
        """Horizontal or vertical line, ends included."""
        for y in range(min(y0, y1), max(y0, y1) + 1):
            for x in range(min(x0, x1), max(x0, x1) + 1):
                self.put(x, y)

    def to_bytes(self):
        """SSD1306 page order: buf[(y / 8) * 128 + x], bit y % 8."""
        buf = bytearray(self.w * self.h // 8)
        for y in range(self.h):
            for x in range(self.w):
                if self.px[y][x]:
                    buf[(y // 8) * self.w + x] |= 1 << (y % 8)
        return bytes(buf)


def draw_text(g, x, y, s, scale=1, on=True):
    f = font()
    for ch in s:
        base = ord(ch) * 6
        for cx in range(6):
            col = f[base + cx]
            for cy in range(8):
                if col >> cy & 1:
                    for dx in range(scale):
                        for dy in range(scale):
                            g.put(x + cx * scale + dx, y + cy * scale + dy, on)
        x += 6 * scale


def draw_rows(g, x, y, rows, on=True):
    for j, row in enumerate(rows):
        for i, c in enumerate(row):
            if c == "X":
                g.put(x + i, y + j, on)


def rrect(g, x, y, w, h, fill):
    """Rectangle with one pixel cut from each corner."""
    g.rect(x, y, w, h, fill)
    for cx, cy in [(x, y), (x + w - 1, y), (x, y + h - 1), (x + w - 1, y + h - 1)]:
        g.put(cx, cy, False)


def draw_icon(g, x, y, layer):
    """24 x 24 layer icon; FN has none (its "Fn" is text)."""
    if layer == 0:
        draw_text(g, x, y + 4, "Aa", 2)
    elif layer == 1:
        draw_text(g, x, y + 4, "{}", 2)
    elif layer == 2:
        c = 11
        for k in range(4):
            g.line(x + c - k, y + 1 + k, x + c + k, y + 1 + k)
            g.line(x + c - k, y + 21 - k, x + c + k, y + 21 - k)
            g.line(x + 1 + k, y + c - k, x + 1 + k, y + c + k)
            g.line(x + 21 - k, y + c - k, x + 21 - k, y + c + k)
        g.rect(x + 9, y + 9, 5, 5, False)
    elif layer == 3:
        for i in range(3):
            for j in range(3):
                rrect(g, x + 1 + i * 8, y + 1 + j * 8, 6, 6, (i, j) == (1, 1))
    elif layer == 5:
        for i, knob in enumerate([7, 14, 3]):
            cx = x + 4 + i * 8
            g.line(cx, y + 1, cx, y + 22)
            g.rect(cx - 2, y + knob, 5, 5, True)


def icon_rows(layer):
    """The icon as 24 strings of 'X'/'.', for the header."""
    g = Grid(ICON, ICON)
    draw_icon(g, 0, 0, layer)
    return ["".join("X" if g.get(i, j) else "." for i in range(ICON)) for j in range(ICON)]


def render(layer, held, sticky, caps, num):
    if layer not in range(len(LAYER_NAMES)):
        layer = 0
    held &= ~sticky
    g = Grid()

    draw_text(g, 1, 1, "kryla")
    for x, rows, on in [(LOCK_X[0], TINY[0], caps), (LOCK_X[1], TINY[1], num)]:
        g.rect(x, 0, LOCK_W, LOCK_H, on)
        draw_rows(g, x + 2, 2, rows, not on)

    name = LAYER_NAMES[layer]
    x0 = (W - (ICON + GAP + len(name) * 12)) // 2
    if layer == FN_LAYER:
        draw_text(g, x0, NAME_Y, "Fn", 2)
    else:
        draw_rows(g, x0, ICON_Y, icon_rows(layer))
    draw_text(g, x0 + ICON + GAP, NAME_Y, name, 2)

    for i in range(4):
        bit = 1 << i
        x = TILE_X + i * TILE_STEP
        active = bool((held | sticky) & bit)
        rrect(g, x, TILE_Y, TILE_W, TILE_H, active)
        draw_rows(g, x + (TILE_W - GLYPH) // 2, TILE_Y + (TILE_H - GLYPH) // 2, MOD_GLYPHS[i], not active)
        if sticky & bit:
            g.line(x + 3, TILE_Y + TILE_H + 1, x + TILE_W - 4, TILE_Y + TILE_H + 1)
    return g.to_bytes()


def rows_to_ints(rows):
    """Row strings -> ints, leftmost pixel in the highest bit."""
    return [int(row.replace("X", "1").replace(".", "0"), 2) for row in rows]


def write_header(path=HEADER):
    f = font()
    out = [
        "// Copyright 2026 Anzood",
        "// SPDX-License-Identifier: GPL-2.0-or-later",
        "// Generated by tools/oled_screen.py, do not edit.",
        "#pragma once",
        "",
        "#include <stdint.h>",
        "",
        "// ASCII 0x20..0x7E from QMK glcdfont: 6 columns, LSB = top",
        "static const uint8_t oled_font[95][6] PROGMEM = {",
    ]
    for c in range(0x20, 0x7F):
        cols = ", ".join(f"0x{b:02X}" for b in f[c * 6:c * 6 + 6])
        out.append(f"    {{{cols}}}, // {chr(c)!r}")
    out += ["};", "", "// Mod glyphs 11 x 11, ctrl alt shift gui; bit 10 = leftmost pixel",
            "static const uint16_t oled_mod_glyphs[4][11] PROGMEM = {"]
    for name, rows in zip(MODS, MOD_GLYPHS):
        out.append(f"    {{{', '.join(f'0x{v:03X}' for v in rows_to_ints(rows))}}}, // {name}")
    out += ["};", "", "// Layer icons 24 x 24; bit 23 = leftmost pixel; FN has none",
            "static const uint32_t oled_layer_icons[6][24] PROGMEM = {"]
    for layer, name in enumerate(LAYER_NAMES):
        vals = rows_to_ints(icon_rows(layer))
        out.append(f"    {{ // {name}")
        for k in range(0, ICON, 6):
            out.append("        " + ", ".join(f"0x{v:06X}" for v in vals[k:k + 6]) + ",")
        out.append("    },")
    out += ["};", "", "// Lock badge letters 3 x 5, A and 1; bit 2 = leftmost pixel",
            "static const uint8_t oled_tiny[2][5] PROGMEM = {"]
    for rows in TINY:
        out.append(f"    {{{', '.join(str(v) for v in rows_to_ints(rows))}}},")
    out += ["};", ""]
    Path(path).write_text("\n".join(out))


def write_png(out_dir):
    from PIL import Image

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    states = [(layer, 0, 0, False, False) for layer in range(6)]
    states += [(2, 8, 4, True, False), (3, 0, 1, False, True)]
    for st in states:
        buf = render(*st)
        img = Image.new("L", (W, H), 0)
        for y in range(H):
            for x in range(W):
                if buf[(y // 8) * W + x] >> (y % 8) & 1:
                    img.putpixel((x, y), 255)
        name = "_".join(str(int(v)) for v in st)
        img.resize((W * 4, H * 4), Image.NEAREST).save(out / f"screen_{name}.png")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["header", "png"])
    p.add_argument("--font")
    p.add_argument("--out")
    a = p.parse_args()
    if a.font:
        os.environ["GLCDFONT"] = a.font
    if a.cmd == "header":
        write_header()
        print(HEADER.relative_to(ROOT))
    else:
        write_png(a.out)


if __name__ == "__main__":
    main()
