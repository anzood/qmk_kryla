#!/usr/bin/env python3
"""Draw every layer of the Kryla keymap with keymap-drawer.

Parses keyboards/kryla/keymaps/default/keymap.c (no QMK tools needed),
writes images/kryla.yaml and one SVG per layer into images/.

    pip install keymap-drawer
    python3 tools/draw_keymap.py
"""

import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
KEYMAP_C = ROOT / "keyboards/kryla/keymaps/default/keymap.c"
INFO_JSON = ROOT / "keyboards/kryla/rev1/keyboard.json"
CONFIG = ROOT / "keymap_drawer.config.yaml"
OUT = ROOT / "images"

# Layer enum name -> title on the picture (same as the ZMK display names)
TITLES = {
    "DEF": "DEFAULT",
    "SYM": "SYMBOLS",
    "NAV": "NAV",
    "NUM": "NUMBERS",
    "FN": "FN KEYS",
    "ADJ": "ADJUST",
}

# Keys held to reach a layer: layer -> layers whose activator keys are held
REACHED_BY = {
    "SYM": ["SYM"],
    "NAV": ["NAV"],
    "NUM": ["NUM"],
    "FN": ["FN"],
    "ADJ": ["SYM", "NAV"],
}

# Mac modifier order: Control, Option, Shift, Command
MOD_ORDER = "⌃⌥⇧⌘"
MOD_FN = {"C": "⌃", "A": "⌥", "S": "⇧", "G": "⌘", "LCTL": "⌃", "LALT": "⌥",
          "LSFT": "⇧", "LGUI": "⌘", "SGUI": "⇧⌘"}
MOD_BITS = {"LCTL": "⌃", "LALT": "⌥", "LSFT": "⇧", "LGUI": "⌘",
            "RCTL": "R⌃", "RALT": "R⌥", "RSFT": "R⇧", "RGUI": "R⌘"}
MOD_TAP = {"LSFT_T": "⇧", "LGUI_T": "⌘", "LCTL_T": "⌃", "LALT_T": "⌥"}

KEYS = {
    "MINS": "-", "EQL": "=", "LBRC": "[", "RBRC": "]", "BSLS": "\\",
    "SCLN": ";", "QUOT": "'", "GRV": "`", "COMM": ",", "DOT": ".",
    "SLSH": "/", "NUBS": "NUBS", "NUHS": "NUHS",
    "AT": "@", "PLUS": "+", "CIRC": "^", "DLR": "$", "PERC": "%",
    "EXLM": "!", "AMPR": "&", "HASH": "#", "LCBR": "{", "RCBR": "}",
    "UNDS": "_", "LPRN": "(", "RPRN": ")", "ASTR": "*",
    "PSLS": "/", "PAST": "*", "PMNS": "-", "PPLS": "+", "PDOT": ".",
    "PENT": "↵",
    "BSPC": "⌫", "DEL": "⌦", "ESC": "Esc", "ENT": "↵", "TAB": "⇥",
    "SPC": "␣", "LEFT": "←", "RGHT": "→", "UP": "↑", "DOWN": "↓",
    "HOME": "Home", "END": "End", "PGUP": "PgUp", "PGDN": "PgDn",
    "INS": "Ins", "PAUS": "Pause", "SCRL": "ScrLk", "NUM": "NumLk",
    "CAPS": "Caps",
    "MUTE": "Mute", "VOLU": "Vol+", "VOLD": "Vol−", "MSTP": "Stop",
    "MPLY": "Play", "MPRV": "Prev", "MNXT": "Next",
    "LSFT": "⇧", "LCTL": "⌃", "LALT": "⌥", "LGUI": "⌘",
    "RSFT": "R⇧", "RCTL": "R⌃", "RALT": "R⌥", "RGUI": "R⌘",
}

CUSTOM = {
    "KC_TRNS": {"t": "▽", "type": "trans"},
    "KC_NO": "",
    "QK_BOOT": {"t": "Boot", "s": "flash"},
    "GLOBE": "🌐",
    "APP_NEXT": {"t": "⌘⇥", "s": "apps"},
    "APP_PREV": {"t": "⌘⇧⇥", "s": "apps"},
    "WIN_NEXT": {"t": "⌥⇥", "s": "windows"},
    "TAB_NEXT": {"t": "⌃⇥", "s": "tabs"},
    "TAB_PREV": {"t": "⌃⇧⇥", "s": "tabs"},
    "HYP": {"t": "⌃", "s": "sticky", "h": "Hyper"},
    "FNK": {"t": "⌘⇧␣", "h": "FN KEYS"},
}


def split_args(s):
    """Split on top-level commas."""
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def call(tok):
    m = re.fullmatch(r"(\w+)\((.*)\)", tok, re.S)
    return (m.group(1), split_args(m.group(2))) if m else (None, None)


def sort_mods(mods):
    return "".join(sorted(mods, key=MOD_ORDER.index))


def mods_of(expr):
    """MOD_LSFT | MOD_LGUI -> ⇧⌘ (right mods keep their R prefix)."""
    names = re.findall(r"MOD_(\w+)", expr)
    syms = [MOD_BITS[n] for n in names]
    if all(len(s) == 1 for s in syms):
        return sort_mods(syms)
    return "".join(syms)


def basic(tok):
    """KC_X or a mod function like G(C(KC_V)) -> plain legend string."""
    mods = []
    while True:
        fn, args = call(tok)
        if fn in MOD_FN:
            mods += list(MOD_FN[fn])
            tok = args[0]
        else:
            break
    if fn == "HY":
        return None
    key = tok.removeprefix("KC_")
    key = KEYS.get(key, key)
    return sort_mods(mods) + key


def legend(tok, layer_names):
    if tok in CUSTOM:
        return CUSTOM[tok]
    fn, args = call(tok)
    if fn == "LT":
        return {"t": basic(args[1]), "h": layer_names[args[0]]}
    if fn in MOD_TAP:
        return {"t": basic(args[0]), "h": MOD_TAP[fn]}
    if fn == "SMOD":
        return {"t": mods_of(args[0]), "s": "sticky", "h": "hold"}
    if fn == "OSM":
        return {"t": mods_of(args[0]), "s": "sticky"}
    if fn == "HY":
        return {"t": basic(args[0]), "s": "Hyper"}
    return basic(tok)


def parse_layers(src):
    layers = {}
    for m in re.finditer(r"\[(\w+)\]\s*=\s*LAYOUT\(", src):
        depth, i = 1, m.end()
        while depth:
            depth += {"(": 1, ")": -1}.get(src[i], 0)
            i += 1
        body = re.sub(r"//.*|/\*.*?\*/", "", src[m.end():i - 1], flags=re.S)
        layers[m.group(1)] = split_args(body)
    return layers


def main():
    src = KEYMAP_C.read_text()
    raw = parse_layers(src)
    names = {k: TITLES.get(k, k) for k in raw}

    # #define NAME LT(...) in the keymap, e.g. FNK
    macros = dict(re.findall(r"^#define (\w+) (LT\(.*\))$", src, re.M))
    activator = {}  # layer -> key index of its LT key
    for i, tok in enumerate(raw["DEF"]):
        fn, args = call(macros.get(tok, tok))
        if fn == "LT":
            activator[args[0]] = i

    layers = {}
    for name, toks in raw.items():
        assert len(toks) == 42, f"{name}: {len(toks)} keys"
        keys = [legend(t, names) for t in toks]
        for held in REACHED_BY.get(name, []):
            keys[activator[held]] = {"type": "held"}
        layers[names[name]] = keys

    OUT.mkdir(exist_ok=True)
    keymap_yaml = OUT / "kryla.yaml"
    keymap_yaml.write_text(yaml.safe_dump({"layers": layers}, allow_unicode=True, sort_keys=False))

    for title in layers:
        svg = OUT / f"kryla_{title.lower().replace(' ', '_')}.svg"
        subprocess.run(
            ["keymap", "-c", str(CONFIG), "draw", str(keymap_yaml),
             "-j", str(INFO_JSON), "-s", title, "-o", str(svg)],
            check=True,
        )
        print(svg.relative_to(ROOT))


if __name__ == "__main__":
    sys.exit(main())
