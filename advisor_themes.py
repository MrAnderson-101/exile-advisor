"""
Exile Advisor - colour themes for the app window, panels and popups.

Built-in themes live here. Your own themes are small JSON files in
%APPDATA%\\ExileAdvisor\\themes\\ : any key you leave out falls back to Grim Iron,
so a theme file can be as short as {"name": "Mine", "accent": "#00ff88"}.
Item rarity colours and UPGRADE/DOWNGRADE colours stay the same in every theme,
because they mean the same thing as in the game.
"""
from __future__ import annotations

import json
import os
import re

# What each key colours
KEYS = {
    "bg": "panel background",
    "bg2": "raised panels, selected tab",
    "bg3": "buttons and tabs",
    "field": "text boxes and lists",
    "trim": "frame trim and borders",
    "trim_dim": "separators",
    "heading": "headings and button text",
    "text": "body text",
    "dim": "hints and secondary text",
    "faint": "small print",
    "rule": "divider lines",
    "mods": "item mod lines",
    "accent": "accent: diamonds, highlights",
    "accent_soft": "accent text (potential, goals)",
    "accent_dim": "accent shadows",
    "band": "title band behind panel names",
    "title": "panel title text",
    "title_glow": "glow behind titles",
    "hover": "menu item under the mouse",
}

THEMES = {
    # Default: sampled from the reference mock-up. Near-black brown inside, dark iron trim, peach-gold
    # titles, parchment text, soft lavender mod lines, copper accents instead of magenta.
    "Grim Iron": {
        "bg": "#141210", "bg2": "#1c1915", "bg3": "#26211b", "field": "#0d0c0a", "trim": "#6b6052",
        "trim_dim": "#38322a", "heading": "#c9b48e", "text": "#e0d6c2", "dim": "#a69a8a", "faint": "#6f665a",
        "rule": "#35302a", "mods": "#aeaae6", "accent": "#b9824a", "accent_soft": "#d0a273",
        "accent_dim": "#4f3820", "band": "#1e160e", "title": "#eec59d", "title_glow": "#5c3312",
        "hover": "#2c241b",
    },
    "Exile Magenta": {
        "bg": "#0d0b09", "bg2": "#1a1510", "bg3": "#241d15", "field": "#080706", "trim": "#7a6141",
        "trim_dim": "#4a3b28", "heading": "#c8a96b", "text": "#d6ccb4", "dim": "#8a7f6a", "faint": "#5a4f40",
        "rule": "#3b3226", "mods": "#8888ff", "accent": "#e03ce0", "accent_soft": "#c968d6",
        "accent_dim": "#5e1d60", "band": "#1a0c1b", "title": "#e3ad7e", "title_glow": "#7a3a10",
        "hover": "#2a1830",
    },
    "Ember Gold": {
        "bg": "#0e0a06", "bg2": "#1c140b", "bg3": "#2a1d10", "field": "#090604", "trim": "#8a6233",
        "trim_dim": "#4f3820", "heading": "#f0c070", "text": "#e6d6b8", "dim": "#9a8466", "faint": "#635240",
        "rule": "#40301e", "mods": "#9a9aff", "accent": "#ff8a2a", "accent_soft": "#f0a860",
        "accent_dim": "#6a3410", "band": "#21130a", "title": "#ffd08a", "title_glow": "#8a4a10",
        "hover": "#3a2410",
    },
    "Ember Tide": {
        "bg": "#0e0a06", "bg2": "#1c140b", "bg3": "#2a1d10", "field": "#090604", "trim": "#8a6233",
        "trim_dim": "#4f3820", "heading": "#f0c070", "text": "#e6d6b8", "dim": "#9a8466", "faint": "#635240",
        "rule": "#40301e", "mods": "#9a9aff", "accent": "#2ec4b6", "accent_soft": "#6cc8bc",
        "accent_dim": "#10504a", "band": "#21130a", "title": "#ffd08a", "title_glow": "#8a4a10",
        "hover": "#143a36",
    },
    "Frost Cyan": {
        "bg": "#080c10", "bg2": "#101820", "bg3": "#16222c", "field": "#05080b", "trim": "#4f7a8c",
        "trim_dim": "#2c4450", "heading": "#9fd8ec", "text": "#d6e4ec", "dim": "#7f94a0", "faint": "#4c5e68",
        "rule": "#24343e", "mods": "#9aa8ff", "accent": "#3cd6ff", "accent_soft": "#7ccbe4",
        "accent_dim": "#0f4252", "band": "#0a1a22", "title": "#c4f0ff", "title_glow": "#10506a",
        "hover": "#12303e",
    },
    "Verdant Toxic": {
        "bg": "#080c07", "bg2": "#111a0f", "bg3": "#182515", "field": "#050804", "trim": "#5e7a3e",
        "trim_dim": "#344628", "heading": "#b8dc78", "text": "#dbe6c8", "dim": "#87957a", "faint": "#55604a",
        "rule": "#28361f", "mods": "#9a9aff", "accent": "#7cff3c", "accent_soft": "#9ad66c",
        "accent_dim": "#2a5212", "band": "#0f1a0a", "title": "#d4f5a0", "title_glow": "#3a6a14",
        "hover": "#1c3412",
    },
    "Blood Crimson": {
        "bg": "#0e0707", "bg2": "#1c0e0e", "bg3": "#2a1414", "field": "#090404", "trim": "#8a3a34",
        "trim_dim": "#4e2420", "heading": "#e8a090", "text": "#e8d4cc", "dim": "#9a7e76", "faint": "#644a44",
        "rule": "#3e2420", "mods": "#9a9aff", "accent": "#ff3040", "accent_soft": "#e0606a",
        "accent_dim": "#5e1014", "band": "#200a0a", "title": "#ffb4a0", "title_glow": "#7a1410",
        "hover": "#3a1416",
    },
    "Void Violet": {
        "bg": "#0a0810", "bg2": "#14101e", "bg3": "#1e182c", "field": "#06050a", "trim": "#5e4f8c",
        "trim_dim": "#342c50", "heading": "#b8a8f0", "text": "#ddd6ee", "dim": "#8a82a4", "faint": "#56506c",
        "rule": "#2c2640", "mods": "#a8b0ff", "accent": "#8a6bff", "accent_soft": "#a894f0",
        "accent_dim": "#2e2068", "band": "#120e22", "title": "#d8ccff", "title_glow": "#3a2a80",
        "hover": "#241c44",
    },
    "Ashen Silver": {
        "bg": "#0b0b0b", "bg2": "#161616", "bg3": "#212121", "field": "#070707", "trim": "#6e6e6e",
        "trim_dim": "#3c3c3c", "heading": "#d8d8d8", "text": "#d0d0d0", "dim": "#8c8c8c", "faint": "#5a5a5a",
        "rule": "#303030", "mods": "#9a9aff", "accent": "#e8e8e8", "accent_soft": "#b8b8c8",
        "accent_dim": "#444444", "band": "#181818", "title": "#f0f0f0", "title_glow": "#505050",
        "hover": "#2c2c2c",
    },
    "Sekhema Sand": {
        "bg": "#0f0c08", "bg2": "#1d1810", "bg3": "#2a2216", "field": "#0a0805", "trim": "#9a8050",
        "trim_dim": "#54462c", "heading": "#e8cc8c", "text": "#eadfc6", "dim": "#a0927a", "faint": "#6a5e4a",
        "rule": "#433826", "mods": "#9a9aff", "accent": "#2ec4b6", "accent_soft": "#6cc8bc",
        "accent_dim": "#10504a", "band": "#1a1610", "title": "#f5dca0", "title_glow": "#6a5020",
        "hover": "#143a36",
    },
    "High Contrast": {
        "bg": "#000000", "bg2": "#101010", "bg3": "#1c1c1c", "field": "#000000", "trim": "#ffffff",
        "trim_dim": "#808080", "heading": "#ffd700", "text": "#ffffff", "dim": "#d0d0d0", "faint": "#a0a0a0",
        "rule": "#606060", "mods": "#a0a0ff", "accent": "#ffff00", "accent_soft": "#ffe066",
        "accent_dim": "#665c00", "band": "#141400", "title": "#ffffff", "title_glow": "#555500",
        "hover": "#333300",
    },
    # Mike's theme: the Steam friends list in game. Body #17191e, header navy #1b232c / #263a43, gunmetal bar
    # #434953, friend-name lime #d5f4b1, in-game green #94b82e, list text #b7ccd5, icons #718492, avatar code
    # green #3be9b1 (sampled from a screenshot). Comes with its own frame: gunmetal, skulls made of code.
    "Fuzz": {
        "bg": "#17191e", "bg2": "#1b232c", "bg3": "#2c333c", "field": "#0a0b0d", "trim": "#5b7f8f",
        "trim_dim": "#2a3d48", "heading": "#94b82e", "text": "#b7ccd5", "dim": "#718492", "faint": "#4a5662",
        "rule": "#263038", "mods": "#8fb4ff", "accent": "#3be9b1", "accent_soft": "#a9d86a",
        "accent_dim": "#14473a", "band": "#263a43", "title": "#d5f4b1", "title_glow": "#12506a",
        "hover": "#434953", "frame": "fuzz", "banner": "matrix",
    },
    # Fuzz's cousins with hot pink (Dec 2026): a gloss-black frame whose skulls glow in the theme's colours
    # (only Fuzz has the code skulls and the falling-code banner). "rain"/"rain2": the spoon's falling-code colours when they differ
    # from the accent (and the banner's, if you pick falling code in Settings).
    "Synthwave": {   # pink headings, teal code, purple trim, Fuzz's lime title
        "bg": "#17191e", "bg2": "#1b232c", "bg3": "#2c333c", "field": "#0a0b0d", "trim": "#7a5a8f",
        "trim_dim": "#2a3d48", "heading": "#ff4fb0", "text": "#b7ccd5", "dim": "#718492", "faint": "#4a5662",
        "rule": "#263038", "mods": "#8fb4ff", "accent": "#3be9b1", "accent_soft": "#ff8fd0",
        "accent_dim": "#14473a", "band": "#2b1d3a", "title": "#d5f4b1", "title_glow": "#6a1048",
        "hover": "#3a2433", "frame": "synthwave", "rain2": "#ff4fb0",
    },
    "Toxic": {   # acid lime headings, hot pink titles and code, skulls lime fading into pink
        "bg": "#17191e", "bg2": "#1b232c", "bg3": "#2c333c", "field": "#0a0b0d", "trim": "#9a4a8a",
        "trim_dim": "#3a1f36", "heading": "#c6ff3d", "text": "#b7ccd5", "dim": "#718492", "faint": "#4a5662",
        "rule": "#263038", "mods": "#8fb4ff", "accent": "#ff3ea5", "accent_soft": "#c6ff3d",
        "accent_dim": "#5a1238", "band": "#2a2030", "title": "#ff3ea5", "title_glow": "#5a1238",
        "hover": "#3a2433", "frame": "toxic", "rain2": "#c6ff3d",
    },
    "Obsidian": {   # gloss-black frame (polished black, white highlights, plain skulls), greens on near-black
        "bg": "#0b0b0e", "bg2": "#101014", "bg3": "#1b1b20", "field": "#050506", "trim": "#7a7e88",
        "trim_dim": "#26272d", "heading": "#94b82e", "text": "#c4c8d0", "dim": "#7a7f8c", "faint": "#474a55",
        "rule": "#1e1f24", "mods": "#8fb4ff", "accent": "#3be9b1", "accent_soft": "#a9d86a",
        "accent_dim": "#103a30", "band": "#141519", "title": "#d5f4b1", "title_glow": "#2a2c33",
        "hover": "#24252b", "frame": "obsidian",
    },
    "The Void": {   # black volcanic glass with a blue-purple-pink sheen, like an oil-slick weapon camo
        "bg": "#0b0b0e", "bg2": "#101014", "bg3": "#1b1a21", "field": "#050506", "trim": "#6c5a8e",
        "trim_dim": "#2a2236", "heading": "#b48cff", "text": "#c9c6d6", "dim": "#7d7a8c", "faint": "#4a4758",
        "rule": "#1f1d26", "mods": "#8fb4ff", "accent": "#6a8cff", "accent_soft": "#c49bff",
        "accent_dim": "#1c2450", "band": "#15131c", "title": "#e6dcff", "title_glow": "#3a2a5a",
        "hover": "#26232e", "frame": "oilslick", "rain": "#6a8cff", "rain2": "#ff4fc8",
    },
    # Christmas (Dec 2026): pine green and gold with cranberry red, snow-white text. "festive": the frame is
    # wrapped in twinkling lights (far too many of them, and one bulb that won't behave), every page gets a
    # string of lights along its top, and the Home banner is one of the Christmas pictures in falling snow ("xmas").
    "Christmas": {
        "bg": "#0f1f17", "bg2": "#13281d", "bg3": "#1e3a2a", "field": "#08140d", "trim": "#c9a227",
        "trim_dim": "#4d3d14", "heading": "#f2c14e", "text": "#f4f1e8", "dim": "#a8bcae", "faint": "#61786a",
        "rule": "#24442f", "mods": "#9fd3ff", "accent": "#e63946", "accent_soft": "#ffd166",
        "accent_dim": "#5c1a20", "band": "#1b3a29", "title": "#fff3d6", "title_glow": "#a3122a",
        "hover": "#2b4d38", "frame": "christmas", "banner": "xmas", "festive": True,
        "rain": "#ffffff", "rain2": "#e63946",
    },
}
DEFAULT = "Grim Iron"
RENAMED = {"Fuzz Synth": "Synthwave", "Fuzz Synthwave": "Synthwave", "Fuzz Obsidian": "Obsidian",
           "Fuzz Toxic Duo": "Toxic", "Fuzz Toxic": "Toxic", "Oil Slick": "The Void"}      # old saved theme names -> current ones
# Themes that bring their own frame art (assets/frames/<name>). Others use the game's frame.
def frame_of(palette: dict) -> str:
    f = palette.get("frame", "")   # a palette may also carry "rain"/"rain2" (its falling-code colours, used by
    # the spoon and the falling-code banner) and "banner" (the Home banner it comes with: "matrix" for falling code; else the battle art)
    return f if isinstance(f, str) and re.fullmatch(r"[a-z0-9_]+", f or "") else ""
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def theme_dir(app_dir: str) -> str:
    return os.path.join(app_dir, "themes")


def load_custom(app_dir: str) -> dict:
    """{name: palette} for every valid theme file. Bad colours are ignored, missing ones use the default."""
    out = {}
    d = theme_dir(app_dir)
    if not os.path.isdir(d):
        return out
    for f in sorted(os.listdir(d)):
        if not f.lower().endswith(".json"):
            continue
        try:
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        name = str(data.get("name") or os.path.splitext(f)[0]).strip()[:40]
        if not name or name in THEMES:
            name = f"{name or 'Theme'} (mine)"
        pal = dict(THEMES[DEFAULT])
        pal.update({k: v for k, v in data.items() if k in KEYS and isinstance(v, str) and _HEX.match(v)})
        out[name] = pal
    return out


def all_themes(app_dir: str) -> dict:
    t = dict(THEMES)
    t.update(load_custom(app_dir))
    return t


def write_template(app_dir: str, base_name: str, palette: dict) -> str:
    """Save an editable copy of a theme, with a guide to every key. Returns the file path."""
    d = theme_dir(app_dir)
    os.makedirs(d, exist_ok=True)
    n, i = "My theme", 1
    while os.path.exists(os.path.join(d, f"{n}.json")):
        i += 1
        n = f"My theme {i}"
    data = {"name": n, "_how_to": f"Copied from '{base_name}'. Change any colour (#rrggbb), save, then pick "
                                  "this theme in Exile Advisor's Settings (press Reload themes first). "
                                  "Keys you delete fall back to Grim Iron.",
            "_what_each_key_colours": KEYS}
    data.update({k: palette[k] for k in KEYS})
    path = os.path.join(d, f"{n}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return path
