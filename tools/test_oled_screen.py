#!/usr/bin/env python3
"""Tests for tools/oled_screen.py (the reference screen renderer).

    GLCDFONT=<qmk_firmware>/drivers/oled/glcdfont.c python3 tools/test_oled_screen.py
"""

import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import oled_screen as scr  # noqa: E402

CTRL, ALT, SHIFT, GUI = 1, 2, 4, 8
LAYERS = range(6)


def pixel(buf, x, y):
    return bool(buf[(y // 8) * 128 + x] >> (y % 8) & 1)


def rows(buf, y0, y1, x0=0, x1=127):
    return [[pixel(buf, x, y) for x in range(x0, x1 + 1)] for y in range(y0, y1 + 1)]


def text_grid(x, y, s, scale):
    g = scr.Grid()
    scr.draw_text(g, x, y, s, scale)
    return g.to_bytes()


def r(layer=0, held=0, sticky=0, caps=False, num=False):
    return scr.render(layer, held, sticky, caps, num)


class ScreenTest(unittest.TestCase):
    def test_frame_size(self):
        self.assertEqual(len(r()), 1024)

    def test_kryla_text(self):
        self.assertEqual(rows(r(), 1, 8, 1, 30), rows(text_grid(1, 1, "kryla", 1), 1, 8, 1, 30))

    def test_lock_badges(self):
        on = r(caps=True)
        self.assertTrue(pixel(on, 110, 0))
        self.assertTrue(pixel(on, 116, 8))
        self.assertFalse(pixel(on, 113, 2))
        off = r(caps=False)
        self.assertTrue(pixel(off, 113, 2))
        self.assertFalse(pixel(off, 111, 4))
        num = r(num=True)
        self.assertTrue(pixel(num, 119, 0))
        self.assertTrue(pixel(num, 125, 8))

    def test_tiles_states(self):
        off = r()
        self.assertTrue(pixel(off, 97, 40))
        self.assertFalse(pixel(off, 101, 45))
        self.assertFalse(pixel(off, 99, 60))
        self.assertTrue(pixel(r(held=GUI), 101, 45))
        self.assertFalse(pixel(r(held=GUI), 99, 60))
        sticky = r(sticky=GUI)
        self.assertTrue(pixel(sticky, 101, 45))
        self.assertTrue(pixel(sticky, 99, 60))
        self.assertEqual(r(held=GUI, sticky=GUI), sticky)

    def test_tile_order(self):
        # ctrl, alt, shift, gui -> tiles at x 6, 36, 66, 96
        for bit, x in [(CTRL, 6), (ALT, 36), (SHIFT, 66), (GUI, 96)]:
            self.assertTrue(pixel(r(held=bit), x + 5, 45), bit)
            for other in (6, 36, 66, 96):
                if other != x:
                    self.assertFalse(pixel(r(held=bit), other + 5, 45), (bit, other))

    def test_corners_cut(self):
        for state in (r(), r(held=15), r(sticky=15)):
            for i in range(4):
                x = 6 + 30 * i
                self.assertFalse(pixel(state, x, 40))
                self.assertFalse(pixel(state, x + 25, 58))

    def test_group_centered(self):
        for layer in LAYERS:
            lit = [x for x in range(128) for y in range(11, 35) if pixel(r(layer), x, y)]
            left, right = min(lit), max(lit)
            self.assertLessEqual(abs(left - (127 - right)), 6, (layer, left, right))
            self.assertGreaterEqual(left, 0)
            self.assertLessEqual(right, 127)

    def test_long_names_fit(self):
        # NUMBERS / SYMBOLS: icon 24 + gap 6 + 7 * 12 = 114 points
        for layer in (1, 3):
            lit = [x for x in range(128) for y in range(11, 35) if pixel(r(layer), x, y)]
            self.assertGreaterEqual(min(lit), 6)
            self.assertLessEqual(max(lit), 121)

    def test_fn_label(self):
        # "Fn" fills the icon slot, "KEYS" sits where every layer name sits
        x0 = (128 - (24 + 6 + 4 * 12)) // 2
        g = scr.Grid()
        scr.draw_text(g, x0, 15, "Fn", 2)
        scr.draw_text(g, x0 + 30, 15, "KEYS", 2)
        self.assertEqual(rows(r(4), 11, 34), rows(g.to_bytes(), 11, 34))

    def test_layer_names(self):
        for layer, name in [(0, "DEFAULT"), (1, "SYMBOLS"), (2, "NAV"), (3, "NUMBERS"), (5, "ADJUST")]:
            x0 = (128 - (24 + 6 + len(name) * 12)) // 2
            want = rows(text_grid(x0 + 30, 15, name, 2), 15, 30, x0 + 30, 127)
            self.assertEqual(rows(r(layer), 15, 30, x0 + 30, 127), want, name)

    def test_unknown_layer(self):
        self.assertEqual(r(7), r(0))


def host_states():
    states = [(layer, 0, 0, False, False) for layer in (*LAYERS, 7)]
    states += [(0, m, 0, False, False) for m in (1, 2, 4, 8, 15)]
    states += [(0, 0, m, False, False) for m in (1, 2, 4, 8, 15)]
    states += [(0, GUI, GUI, False, False)]
    states += [(2, 0, 0, c, n) for c in (False, True) for n in (False, True)]
    return states


class HostTest(unittest.TestCase):
    """The C renderer (screen.c) draws the same frames as render()."""

    def test_c_matches_python(self):
        root = Path(__file__).resolve().parent.parent
        states = host_states()
        stdin = "".join(f"{l} {h} {s} {int(c)} {int(n)}\n" for l, h, s, c, n in states)
        cmd = [
            "docker", "run", "--rm", "-i", "-v", f"{root}:/src", "-w", "/src",
            "ghcr.io/qmk/qmk_cli:latest", "sh", "-c",
            "gcc -std=c11 -Wall -Wextra -Werror -Ikeyboards/kryla/keymaps/default"
            " -o /tmp/screen_host tools/screen_host.c"
            " keyboards/kryla/keymaps/default/screen.c && /tmp/screen_host",
        ]
        out = subprocess.run(cmd, input=stdin, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        lines = out.stdout.split()
        self.assertEqual(len(lines), len(states))
        for st, line in zip(states, lines):
            self.assertEqual(bytes.fromhex(line), r(*st), st)


if __name__ == "__main__":
    unittest.main()
