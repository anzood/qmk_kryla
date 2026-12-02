# OLED Screen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the four text lines on the Kryla OLED with the approved
layout: layer icon and 2× name, Mac modifier tiles, tiny lock badges.

**Architecture:** A Python module is the single source of the pictures
and the reference renderer: it renders a 1024-byte SSD1306 frame for a
given state and exports the bitmaps into a C header. A pure C renderer
draws the same frame into a buffer; a host test compiled with `gcc`
compares it byte for byte with the Python reference. The keymap feeds
the state to the C renderer and pushes the buffer with `oled_write_raw`.

**Tech Stack:** QMK (RP2040, OLED driver), C, Python 3 with Pillow (only
for PNG previews), `gcc` from the `ghcr.io/qmk/qmk_cli` Docker image.

**Spec:** `docs/superpowers/specs/2026-12-02-oled-screen-design.md`

## Global Constraints

- Screen 128 × 64, frame = 1024 bytes, SSD1306 page order:
  `buf[(y / 8) * 128 + x]`, bit `y % 8`, LSB = top.
- Geometry from the spec, exactly:
  - `kryla` at (1, 1), standard 6 × 8 font.
  - Lock badges 7 × 9 at x 110 (`A`, Caps Lock) and x 119 (`1`, Num
    Lock), y 0; filled when on.
  - Icon 24 × 24 at y 11, gap 6, name in 2× font at y 15; icon and
    name centred as one group: `x0 = (128 - (24 + 6 + 12 * len)) / 2`.
  - FN: no icon, `Fn` in 2× font fills the icon slot, name `KEYS`.
  - Mod tiles 26 × 19 at x `6 + 30 * i`, y 40, order ⌃ ⌥ ⇧ ⌘, glyphs
    11 × 11 centred; corners cut (one pixel each).
  - Off: outline, light glyph. Active: filled, dark glyph. Sticky:
    filled plus a bar at y 60 from `x + 3` to `x + 22`.
- Left and right mods are merged. Active = `get_mods() | switcher_mod`;
  sticky = `get_oneshot_mods()`; a mod both active and sticky is drawn
  sticky.
- Layer index = keymap enum: DEF 0, SYM 1, NAV 2, NUM 3, FN 4, ADJ 5.
- Pictures must match the approved mockups (scratchpad
  `oled_mock.py`, function `layout_a_icon` and `icon24`).
- No firmware build and no commits until the user asks (user rule).
- Generated Markdown passes `markdownlint-cli2@0.18.1` with zero
  warnings.

## Review Focus

- Long names: `NUMBERS` and `SYMBOLS` (7 chars, group width 114) stay
  inside the screen with no clipping; test renders every layer.
- A mod both held and one-shot: drawn sticky, not doubled; test state
  `held=gui, sticky=gui`.
- Layer above ADJ (reserved index 6+): renders as DEFAULT, no crash;
  test state `layer=7`.
- Nothing changed between scans: the keymap does not rewrite the buffer
  every scan (state compare); covered by code review, no host test.
- OLED timeout: after 60 s idle the driver turns the screen off and
  back on with the same picture; covered by hardware check in Task 3.

---

### Task 1: Python pictures, reference renderer and header export

**Files:**

- Create: `tools/oled_screen.py`
- Create: `tools/test_oled_screen.py`
- Create (generated): `keyboards/kryla/keymaps/default/oled_assets.h`

**Interfaces:**

- Produces: `render(layer: int, held: int, sticky: int, caps: bool,
  num: bool) -> bytes` (1024 bytes, page order). Mod mask bits:
  `1` ctrl, `2` alt, `4` shift, `8` gui.
- Produces: CLI `python3 tools/oled_screen.py header --font <glcdfont.c>`
  writes `oled_assets.h`; `python3 tools/oled_screen.py png --font
  <glcdfont.c> --out <dir>` writes previews of all layers.
- Produces in `oled_assets.h` (all `static const ... PROGMEM`):
  `oled_font[95][6]` (ASCII 0x20–0x7E from glcdfont),
  `oled_mod_glyphs[4][11]` (`uint16_t` rows, bit 10 = leftmost pixel),
  `oled_layer_icons[6][24]` (`uint32_t` rows, bit 23 = leftmost; FN row
  set all zero), `oled_tiny[2][5]` (`uint8_t` rows for `A` and `1`, bit
  2 = leftmost).

- [ ] **Step 1: Write the failing tests** in `tools/test_oled_screen.py`
  (`unittest`), with a helper `pixel(buf, x, y)`:
  - `test_frame_size`: `len(render(0, 0, 0, False, False)) == 1024`.
  - `test_kryla_text`: rows 1–8, x 1–30 equal 1× text `kryla` drawn
    at (1, 1) on an empty grid.
  - `test_lock_badges`: with `caps=True`, pixels (110, 0) and (116, 8)
    on and (113, 2) off (top of `A` cut out); with `caps=False`,
    (113, 2) on and (111, 4) off.
  - `test_tiles_states`: tile 3 (⌘, x 96): off → (96 + 1, 40) on,
    (96 + 5, 45) off; `held=8` → (101, 45) on; `sticky=8` → bar pixel
    (99, 60) on; `held=8, sticky=8` → same frame as `sticky=8`.
  - `test_corners_cut`: (6, 40) and (31, 58) off for every tile state.
  - `test_group_centered`: for each layer the leftmost and rightmost lit
    column of rows 11–34 are within one pixel of symmetric around 64,
    and no lit pixel in rows 11–34 at x < 0 or x > 127.
  - `test_fn_label`: layer 4 frame equals text `Fn` at 2× in the icon
    slot plus `KEYS` (render `Fn KEYS` as 2× text from the same `x0` and
    compare rows 15–30).
  - `test_unknown_layer`: `render(7, ...) == render(0, ...)`.

- [ ] **Step 2: Run tests to verify they fail**

  Run: `python3 tools/test_oled_screen.py`
  Expected: errors, `oled_screen` has no `render`.

- [ ] **Step 3: Implement `tools/oled_screen.py`.** Move the glyphs,
  `icon24`, `rrect`, `mod_tile`, `lock_badge`, 2× text and
  `layout_a_icon` from the scratchpad mock into pure functions over a
  1-bit 128 × 64 grid (no Pillow in `render`; Pillow only in `png`).
  The font is read from the `--font` path, comments stripped before
  parsing hex. Rename layer FN's name to `KEYS` with `Fn` in the icon
  slot.

- [ ] **Step 4: Run tests to verify they pass**

  Run: `python3 tools/test_oled_screen.py`
  Expected: `OK`.

- [ ] **Step 5: Generate the header and previews**

  Run: `python3 tools/oled_screen.py header --font <qmk>/drivers/oled/glcdfont.c`
  and `... png --out <scratchpad>/oled_png`.
  Expected: `oled_assets.h` exists; the PNGs look the same as the
  approved mockups (check by eye, show the user).

### Task 2: C renderer checked against the Python reference

**Files:**

- Create: `keyboards/kryla/keymaps/default/screen.h`
- Create: `keyboards/kryla/keymaps/default/screen.c`
- Create: `tools/screen_host.c` (test harness)
- Modify: `tools/test_oled_screen.py` (add host comparison)

**Interfaces:**

- Consumes: `oled_assets.h` from Task 1.
- Produces in `screen.h`:

  ```c
  typedef struct {
      uint8_t layer;  // keymap layer index
      uint8_t held;   // bit 0 ctrl, 1 alt, 2 shift, 3 gui
      uint8_t sticky; // same bits
      bool    caps;
      bool    num;
  } screen_state_t;

  #define SCREEN_BUF_SIZE 1024
  void screen_render(const screen_state_t *s, uint8_t buf[SCREEN_BUF_SIZE]);
  ```

  `screen.h` defines `PROGMEM` as empty when it is not defined, so the
  same files compile on the host.

- [ ] **Step 1: Write the failing test** `test_c_matches_python` in
  `tools/test_oled_screen.py`: build `tools/screen_host.c` with
  `screen.c` inside `docker run ghcr.io/qmk/qmk_cli gcc`, feed it states
  on stdin (`layer held sticky caps num` per line), read 1024 bytes per
  state as hex, compare with `render(...)`. States: every layer 0–5 and
  7; `held` and `sticky` each 0, 1, 2, 4, 8, 15; `held=8, sticky=8`;
  `caps`/`num` all four combinations on layer 2.

- [ ] **Step 2: Run it to verify it fails**

  Run: `python3 tools/test_oled_screen.py`
  Expected: the host build fails, `screen.c` missing.

- [ ] **Step 3: Implement `screen_render`** in `screen.c` with pixel
  helpers over `buf` (clear the buffer first); `screen_host.c` only
  parses stdin and prints hex.

- [ ] **Step 4: Run the tests to verify they pass**

  Run: `python3 tools/test_oled_screen.py`
  Expected: `OK`, every state identical.

### Task 3: Wire the renderer into the keymap

**Files:**

- Modify: `keyboards/kryla/keymaps/default/keymap.c` (replace
  `layer_name` and `oled_task_user`)
- Create: `keyboards/kryla/keymaps/default/rules.mk` (`SRC += screen.c`)
- Modify: `keyboards/kryla/readme.md` (one line about the screen)

**Interfaces:**

- Consumes: `screen_render`, `screen_state_t`, `SCREEN_BUF_SIZE`.

- [ ] **Step 1: Implement** `oled_task_user`: build `screen_state_t`
  from `get_highest_layer(layer_state)`, mods merged left/right into
  the 4-bit masks (held from `get_mods() | switcher_mod`, sticky from
  `get_oneshot_mods()`), `host_keyboard_led_state()`. Render and call
  `oled_set_cursor(0, 0); oled_write_raw(buf, SCREEN_BUF_SIZE)` only
  when the state differs from the last drawn one (first call always
  draws). Return `false`.

- [ ] **Step 2: Lint**

  Run in Docker: `qmk lint -kb kryla/rev1 -km default`
  Expected: `Lint check passed!`. Markdown lint on changed `.md` files:
  zero errors.

- [ ] **Step 3: Hand over.** Report to the user; the firmware build
  (`qmk compile`), flashing, the hardware check (every layer, mods held
  and sticky, Caps Lock, screen off after 60 s and back on) and the
  commit happen when the user asks.
