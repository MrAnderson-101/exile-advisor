"""
Exile Advisor - PoE2 build-aware upgrade overlay + loot filter generator.

How it works in game:
  Hover any item (ground, inventory, stash, VENDOR) and press Ctrl+C - the game
  copies the item text. Exile Advisor sees it and pops a small verdict window
  next to your cursor: UPGRADE / SIDEGRADE / DOWNGRADE vs the gear in that slot.

Run PoE2 in "Windowed Fullscreen" so the overlay can draw on top.
"""
import os
import re
import json
import math
import queue
import random
import sys
import threading
import time
import webbrowser
import zipfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import tkinter.font as tkfont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advisor_engine as eng  # noqa: E402
import advisor_guide as guide  # noqa: E402
import advisor_auto as auto  # noqa: E402
import advisor_filter as lf  # noqa: E402
import advisor_themes as th  # noqa: E402
import advisor_bosses as bosses  # noqa: E402
import advisor_update as upd  # noqa: E402
import advisor_i18n as i18n  # noqa: E402
import advisor_coach as coach
import advisor_gems as gems
import advisor_craft as craft  # noqa: E402
import advisor_market as market  # noqa: E402
import advisor_cosmetics as cos  # noqa: E402
import advisor_owned as owned_mod  # noqa: E402
import advisor_plan as plan_mod  # noqa: E402
import advisor_lookup as lookup  # noqa: E402

try:
    import keyboard  # passive global hotkey listener (never sends keys)
except ImportError:
    keyboard = None

# COMPLIANCE NOTES (GGG third-party policy, pathofexile.com/developer/docs#policy):
#  - Clipboard is read exactly ONCE, and only after YOU press the hotkey. Until then only Windows' clipboard
#    change counter is watched (for about a second), never the clipboard's contents.
#  - The hotkey is observed, never suppressed or replayed. This app sends no keys or clicks to the game.
#  - No game memory or game-file access. In the game's folders it writes only its own separate .filter file.
#  - The game's log (Client.txt) is read for level, class, area and deaths: only new lines, every few seconds.
#  - No calls to GGG's APIs or trade site.
CLIP_DELAY_MS = 180   # gives the game time to put the item text on the clipboard after Ctrl+C

APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "ExileAdvisor")
BUILD_PATH = os.path.join(APP_DIR, "build.json")
SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")
MARKET_PATH = os.path.join(APP_DIR, "market_poe2.json")      # last hour's prices from GGG's exchange
COSMETICS_PATH = os.path.join(APP_DIR, "cosmetics.json")      # your cosmetics checklist (both games)
FLAGS_PATH = os.path.join(APP_DIR, "flagged_poe2.json")       # items flagged for crafting/selling (last 50)
def _documents_dir():
    if sys.platform == "win32":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)   # CSIDL_PERSONAL
            if buf.value:
                return buf.value
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "Documents")


GAME_DIR = os.path.join(_documents_dir(), "My Games", "Path of Exile 2")   # the game's filter folder
GAME = "poe2"                   # which game: 'poe2' (default) or 'poe1'; set once at start-up by set_game()
GAME_SHORT = "PoE2"
GAME_NAME = "Path of Exile 2"
# Settings that belong to one game (each game keeps its own); everything else (size, theme, keys, overlay
# places) is shared.
GAME_KEYS = {"characters": None, "current_char": None, "log_path": "", "base_filter": "", "extra_bases": "", "min_ilvl": 1, "f_base": None, "f_strict": None,
             "f_style": None, "f_theme": None, "search_preset": None, "custom_search": None, "ns_checked": None,
             "weights_locked": None, "level_override": None, "trade_league": None, "ssf": None}
GAME_KEYS_ADDED = ("trade_league", "ssf")     # once shared, now per game: older settings were PoE2's
SETUP_MINUTES = 10       # first-time setup: a plain Ctrl+C fills empty gear slots (each save adds 5 more)
# Extra hotkeys: every one of them acts only on Exile Advisor itself, never on the game.
EXTRA_HOTKEYS = [
    ("app_hotkey", "ctrl+shift+e", "Quick menu (goals, hide, move, filter, vendor search…)", "menu"),
    ("hideall_hotkey", "", "Hide all overlays (clean screen)", "hideall"),
    ("undo_hotkey", "ctrl+shift+z", "Undo last gear change", "undo"),
    ("search_hotkey", "ctrl+shift+v", "Copy my vendor search text (then Ctrl+V in a vendor's search box)", "search"),
    ("filter_hotkey", "ctrl+shift+f", "Update my loot filter", "filter"),
    ("move_hotkey", "", "Move overlays on / off", "move"),
    ("window_hotkey", "", "Show / hide the Exile Advisor window", "window"),
]
VERSION = "1.21.0-beta"
INSTANCE_PORT = 47819           # a local-only port used to stop two copies running at once
ERROR_LOG = os.path.join(APP_DIR, "error.log")
# NeverSink's many versions live in my own folder, so the game's filter list only shows 'ExileAdvisor'
NS_DIR = os.path.join(APP_DIR, "neversink")
UNKNOWN_LOG = os.path.join(APP_DIR, "unknown_mods.txt")


def set_game(game, frame_style=None):
    """Switch everything game-specific: saved gear, filter folder, NeverSink's filter, log search, frame."""
    global GAME, GAME_SHORT, GAME_NAME, GAME_DIR, BUILD_PATH, NS_DIR
    GAME = "poe1" if game == "poe1" else "poe2"
    GAME_SHORT, GAME_NAME = auto.GAME_SHORT[GAME], auto.GAME_NAME[GAME]
    GAME_DIR = os.path.join(_documents_dir(), "My Games", auto.GAME_FOLDER[GAME])
    # PoE2 keeps the file names it always had, so nothing saved before is lost
    BUILD_PATH = os.path.join(APP_DIR, "build.json" if GAME == "poe2" else "build_poe1.json")
    NS_DIR = os.path.join(APP_DIR, "neversink" if GAME == "poe2" else "neversink_poe1")
    eng.GAME = GAME
    lf.set_game(GAME)
    set_frame_style(frame_style or GAME)


ASCENDANCY_BASE = {
    "Deadeye": "Ranger", "Pathfinder": "Ranger", "Amazon": "Huntress", "Ritualist": "Huntress",
    "Titan": "Warrior", "Warbringer": "Warrior", "Smith of Kitava": "Warrior",
    "Stormweaver": "Sorceress", "Chronomancer": "Sorceress", "Disciple of Varashta": "Sorceress",
    "Infernalist": "Witch", "Blood Mage": "Witch", "Lich": "Witch", "Abyssal Lich": "Witch",
    "Witchhunter": "Mercenary", "Gemling Legionnaire": "Mercenary", "Tactician": "Mercenary",
    "Invoker": "Monk", "Acolyte of Chayula": "Monk", "Martial Artist": "Monk", "Oracle": "Druid", "Shaman": "Druid",
    "Spirit Walker": "Huntress", "Master-at-Arms": "Duelist", "Knight": "Duelist", "Assassin": "Shadow",
    "Infiltrator": "Shadow"}
_ASC_NORM = {re.sub(r"[^a-z]", "", k.lower()): v for k, v in ASCENDANCY_BASE.items()}


def same_class(a, b):
    """Same character class family ('Deadeye' and 'Ranger' match). Unknown ascendancies only match by name."""
    # "Master at Arms", "Master-at-Arms" and "master-at-arms" are the same ascendancy
    base = lambda c: _ASC_NORM.get(re.sub(r"[^a-z]", "", (c or "").lower()), (c or "").strip())  # noqa: E731
    return base(a).lower() == base(b).lower()


def split_game_settings(settings, game):
    """Each game keeps its own log, filter and search settings in settings['per_game'][game].
    Moves the given game's values to the top level (where the app reads them)."""
    pg = settings.setdefault("per_game", {})
    if "poe2" not in pg:                       # first run with game select: what's there now was PoE2's
        pg["poe2"] = {k: settings[k] for k in GAME_KEYS if k in settings}
    for k in GAME_KEYS_ADDED:                  # settings that used to be shared belonged to PoE2
        if k in settings and k not in pg["poe2"] and not any(k in v for v in pg.values()):
            pg["poe2"][k] = settings[k]
    for k in GAME_KEYS:
        settings.pop(k, None)
    for k, v in pg.get(game, {}).items():
        settings[k] = v
    for k, v in GAME_KEYS.items():
        if v is not None:
            settings.setdefault(k, v)
    return settings


def keep_game_settings(settings, game):
    """The reverse of split_game_settings, done on every save."""
    settings.setdefault("per_game", {})[game] = {k: settings[k] for k in GAME_KEYS if k in settings}
    return settings


def choose_game(settings):
    """Settings → Game decides; on Auto, the game whose log was written last (the one you're playing)."""
    pick = settings.get("game", "auto")
    if pick in ("poe1", "poe2"):
        return pick
    saved = {g: v.get("log_path", "") for g, v in settings.get("per_game", {}).items()}
    return auto.detect_game(saved) or settings.get("last_game") or "poe2"


def log_error(where, exc_text):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(redact_paths(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')}  v{VERSION}  {where}\n{exc_text}\n"))
    except OSError:
        pass


def log_unknown(lines):
    """Remember item lines I couldn't read, so they can be added in a later version. Returns how many were new."""
    if not lines:
        return 0
    try:
        seen = set()
        if os.path.exists(UNKNOWN_LOG):
            with open(UNKNOWN_LOG, encoding="utf-8") as f:
                seen = {l.strip() for l in f}
        new = [l for l in lines if l.strip() and l.strip() not in seen]
        if new:
            with open(UNKNOWN_LOG, "a", encoding="utf-8") as f:
                f.write("\n".join(new) + "\n")
        return len(new)
    except OSError:
        pass
    return 0


def clip_seq():
    """Windows' clipboard change counter. It says *whether* the clipboard changed, not what's on it."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        return int(ctypes.windll.user32.GetClipboardSequenceNumber())
    except Exception:
        return None


def foreground_title():
    if sys.platform != "win32":
        return ""
    try:
        import ctypes
        u = ctypes.windll.user32
        hwnd = u.GetForegroundWindow()
        n = u.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value
    except Exception:
        return ""


def open_folder(path):
    try:
        if sys.platform == "win32":
            os.startfile(path)
        else:
            import subprocess
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass
MILESTONES = {
    5: "★ Level 5! Ctrl+C anything you pick up: early upgrades are everywhere. Spend your passive points.",
    15: "★ Level 15! Visit every vendor in town: paste your vendor search (Ctrl+Shift+V) and look for what lights up.",
    25: "★ Level 25! Around now most players do their first Ascendancy trial: a big jump in power.",
    35: "★ Level 35! Check you have a movement skill and that your main skill's gem is levelled up.",
    10: "★ Level 10! Make sure your main skill has support gems in it, and check every weapon that drops.",
    20: "★ Level 20! Check your resistances on the character sheet (C). Boots with movement speed are a big win.",
    30: "★ Level 30! If your weapon is 10+ levels old, replacing it is your biggest damage boost. Use all your Spirit.",
    40: "★ Level 40! Resistance penalties grow as you progress: keep fire, cold and lightning close to 75%.",
    50: "★ Level 50! Re-check resistances and life. Glance at the Tips tab for your build.",
    60: "★ Level 60! Endgame is close: press 'Make my loot filter' again, it switches to a stricter filter for you.",
    70: "★ Level 70! Start adding chaos resistance where you can.",
    80: "★ Level 80! Big upgrades now usually come from trading or crafting: Gear Goals shows what to look for.",
    90: "★ Level 90! Nice. Every point of life and resistance still counts.",
}

# ---------------------------------------------------------------------------
# PoE2-style look: near-black tooltip panels, bronze trim, parchment-gold text,
# rarity-coloured item names, blue mod lines, serif type.
# ---------------------------------------------------------------------------
BG = "#0d0b09"          # tooltip black
BG2 = "#1a1510"         # raised panel
BG3 = "#241d15"         # buttons / tabs
BRONZE = "#7a6141"      # frame trim
BRONZE_DIM = "#4a3b28"  # separators
GOLD = "#c8a96b"        # headings
TEXT = "#d6ccb4"        # parchment body text
DIM = "#8a7f6a"
MOD_BLUE = "#8888ff"    # mod lines, like the game
FG = TEXT
RARITY = {"Normal": "#c8c8c8", "Magic": "#8888ff", "Rare": "#ffff77", "Unique": "#af6025",
          "Gem": "#1ba29b", "Currency": "#aa9e82"}
COLORS = {"UPGRADE": "#8fcf7f", "UPGRADE*": "#e2c46a", "SIDEGRADE": "#bdb4a4",
          "DOWNGRADE": "#d9645a", "INFO": GOLD, "WORN": "#9cc3e6"}
UP, DOWN, WARN = "#8fcf7f", "#d9645a", "#e2c46a"
TAG_COLORS = {"WEARING": ("#14202c", "#9cc3e6"), "WEAR": ("#0f2a0f", "#7fd36b"), "KEEP": ("#2a220c", "#e6c25a"), "IDENTIFY": ("#2a220c", "#e6c25a"),
              "SALVAGE": ("#0c2229", "#6fd0e6"), "DISENCHANT": ("#24121a", "#d98aa8"), "SELL": ("#241414", "#c98a7a")}


def tag_badge(parent, v, wrap):
    """Coloured action badge: WEAR / KEEP / SALVAGE / DISENCHANT / SELL, with the reason under it."""
    if not v.tag:
        return
    bg, fg = TAG_COLORS.get(v.tag, (BG2, TEXT))
    row = tk.Frame(parent, bg=BG)
    row.pack(pady=(6, 0))
    tk.Label(row, text=f"  {v.tag}  ", fg=fg, bg=bg, font=(F, 10, "bold"),
             highlightthickness=1, highlightbackground=fg).pack(side="left")
    tk.Label(row, text="  " + v.tag_reason, fg=fg, bg=BG, font=(F, 9), wraplength=wrap, justify="left").pack(side="left")
FIELD = "#080706"       # text boxes
RULE = "#3b3226"        # divider lines
FAINT = "#5a4f40"       # small print
HOVER = "#2a1830"       # menu row under the mouse
# Overlay accent (popup + panel): magenta
MAGENTA = "#e03ce0"
MAGENTA_SOFT = "#c968d6"
MAGENTA_DIM = "#5e1d60"
OV_BAND = "#1a0c1b"     # magenta-tinted name plate / title band

F = "Georgia"           # replaced at start-up by the best serif installed
MONO = "Consolas"
SERIF_CHOICES = ["Fontin SmallCaps", "Fontin", "Palatino Linotype", "Book Antiqua", "Georgia", "Times New Roman"]


_PALETTE_MAP = {"bg": "BG", "bg2": "BG2", "bg3": "BG3", "field": "FIELD", "trim": "BRONZE", "trim_dim": "BRONZE_DIM",
                "heading": "GOLD", "text": "TEXT", "dim": "DIM", "faint": "FAINT", "rule": "RULE", "mods": "MOD_BLUE",
                "accent": "MAGENTA", "accent_soft": "MAGENTA_SOFT", "accent_dim": "MAGENTA_DIM", "band": "OV_BAND",
                "title": "TITLE_COL", "title_glow": "TITLE_GLOW", "hover": "HOVER"}


RAIN_COLS = ()          # the theme's falling-code colours (the spoon and the banner); empty = the accent
THEME_BANNER = "example"   # "example" = the default battle art
FESTIVE = False            # the theme strings lights on the frame and pages (Christmas)
XMAS_BULBS = ("#ff3b3b", "#ffd23f", "#3bd16f", "#3b9bff", "#ff8c2b", "#ff5ed1")   # big old-fashioned bulbs


def apply_palette(pal: dict):
    """Switch every themeable colour. Windows built after this use the new colours."""
    g = globals()
    for k, name in _PALETTE_MAP.items():
        if k in pal:
            g[name] = pal[k]
    g["FG"] = g["TEXT"]
    COLORS["INFO"] = g["GOLD"]
    g["RAIN_COLS"] = tuple(c for c in (pal.get("rain") or g["MAGENTA"], pal.get("rain2")) if c)
    g["THEME_BANNER"] = pal.get("banner", "example")
    g["FESTIVE"] = bool(pal.get("festive"))


def pick_fonts(root):
    global F
    from tkinter import font as tkfont
    have = set(tkfont.families(root))
    F = next((f for f in SERIF_CHOICES if f in have), "TkDefaultFont")


def rarity_color(item):
    return RARITY.get((item.rarity or "").title(), TEXT)


def separator(parent, padx=12, pady=(8, 4)):
    """Thin rule with a small diamond in the middle, like the game's tooltip dividers."""
    row = tk.Frame(parent, bg=BG)
    row.pack(fill="x", padx=padx, pady=pady)
    tk.Frame(row, bg=RULE, height=1).pack(side="left", fill="x", expand=True, pady=6)
    tk.Label(row, text="◆", fg=MAGENTA, bg=BG, font=(F, 6)).pack(side="left", padx=4)
    tk.Frame(row, bg=RULE, height=1).pack(side="left", fill="x", expand=True, pady=6)


# ---------------------------------------------------------------------------
# Ornate gothic frame: iron moulding, amber title plate, skull crests top and bottom.
# Frame corners, edge strips and skull crests come from tools/extract_frame_art.py (assets/, several sizes);
# title glow and corner brackets are drawn so they stretch to any size.
# ---------------------------------------------------------------------------
ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
# One look per game: PoE2 = bronze with a blood-red stain on the skulls and corners, PoE1 = steel-blue with
# silver. 'bronze' is the original frame (Settings → Classic bronze frame).
FRAME_STYLES = ("poe2", "poe1", "bronze", "fuzz", "synthwave", "toxic", "obsidian", "oilslick", "christmas")
FRAME_DIR = os.path.join(ASSET_DIR, "frames", "poe2")
EXAMPLE_BG = os.path.join(ASSET_DIR, "backgrounds", "default_battle.png")   # the default banner (see NOTICES)
RUINS_BG = os.path.join(ASSET_DIR, "backgrounds", "example_ruins.png")      # original art, made by tools/
BG_CHOICES = {"theme": "Theme's default (battle art; code for Fuzz; Christmas pictures for Christmas)",
              "example": "Sorcerer battle", "ruins": "Ruins at dusk", "matrix": "Falling code (animated)",
              "xmas": "Christmas pictures in falling snow (a different one each start)",
              "snow": "Snowy night (animated)", "mine": "My own picture…", "none": "None"}
# Christmas pictures, one picked at random each start; snow falls over them. The battle is the default banner.
XMAS_BGS = [os.path.join(ASSET_DIR, "backgrounds", n) for n in ("xmas_cabin.png", "xmas_ruins.png")]
_XMAS_PICK = []


def xmas_picture():
    """This run's Christmas banner picture (chosen once per start)."""
    if not _XMAS_PICK:
        have = [p for p in XMAS_BGS + [EXAMPLE_BG] if os.path.isfile(p)]
        _XMAS_PICK.append(random.choice(have) if have else "")
    return _XMAS_PICK[0]


def set_frame_style(style):
    global FRAME_DIR
    style = style if style in FRAME_STYLES else "poe2"
    d = os.path.join(ASSET_DIR, "frames", style)
    FRAME_DIR = d if os.path.isdir(d) else ASSET_DIR
    _IMG.clear()
    _FRAME_META.clear()
    _BULBS_OFF.clear()
KEY = "#030201"                 # colour made fully transparent on Windows
_IMG = {}
# moulding profile, outside -> inside (dark iron)
MOULD = ["#0a0805", "#2a2620", "#7a7266", "#4c463b", "#26231c", "#0b0906", "#3a3428", "#14110c"]
CORNER_PLATE = 18
SCALE = 1.0                      # set at start-up from the screen's DPI


BASE_SCALE = 1.0                 # from the screen's DPI
BASE_TK_SCALING = None
UI_SIZE = 100                    # the Size setting, in %


def px(n):
    return int(round(n * SCALE))


def set_ui_size(root, pct):
    """Scale everything (text, panels, frame art) by the Size setting on top of Windows' display scaling."""
    global SCALE, BASE_TK_SCALING, UI_SIZE
    UI_SIZE = max(70, min(160, int(pct)))
    if BASE_TK_SCALING is None:
        BASE_TK_SCALING = float(root.tk.call("tk", "scaling"))
    SCALE = BASE_SCALE * UI_SIZE / 100
    root.tk.call("tk", "scaling", BASE_TK_SCALING * UI_SIZE / 100)
    _IMG.clear()


TITLE_H = 30
TITLE_COL = "#e3ad7e"           # peach-gold title text
TITLE_GLOW = "#7a3a10"


_IMG_ERR = {}
ART_FILES = ["crest_top.png", "crest_bottom.png", "frame_tl.png", "frame_tr.png", "frame_bl.png", "frame_br.png",
             "edge_t.png", "edge_b.png", "edge_l.png", "edge_r.png", "frame.json"]


ART_SIZES = [100, 125, 150, 175, 200, 250, 300]
_FRAME_META = {}


def _art_pct():
    want = SCALE * 100
    return min(ART_SIZES, key=lambda p: abs(p - want))


def ims_ok():
    return all(_img(f"frame_{k}.png") for k in ("bl", "br"))


def frame_metrics():
    """Measurements of the frame art at the size in use (from assets/frame.json)."""
    pct = _art_pct()
    if "sizes" not in _FRAME_META:
        try:
            with open(os.path.join(FRAME_DIR, "frame.json"), encoding="utf-8") as f:
                _FRAME_META.update(json.load(f))
        except (OSError, ValueError):
            _FRAME_META["sizes"] = {}
    fm = _FRAME_META["sizes"].get(str(pct))
    if fm:
        return fm
    return {"margin": px(12), "side_l": px(8), "side_r": px(8), "side_t": px(9), "side_b": px(8),
            "corner": px(58), "crest_top": {"anchor_x": 0, "anchor_y": 0}, "crest_bottom": {"anchor_x": 0, "anchor_y": 0}}


def _art_file(name):
    """The pre-drawn size of an art file closest to the current scale (crisp at any display scaling)."""
    pct = _art_pct()
    stem = name[:-4]
    path = os.path.join(FRAME_DIR, f"{stem}@{pct}.png") if pct != 100 else os.path.join(FRAME_DIR, name)
    return path if os.path.exists(path) else os.path.join(FRAME_DIR, name)


def _img(name):
    if name not in _IMG:
        try:
            _IMG[name] = tk.PhotoImage(file=_art_file(name))
        except (tk.TclError, OSError) as e:
            _IMG[name] = None
            _IMG_ERR[name] = str(e)
    return _IMG[name]


def check_art():
    """Returns a list of problems loading the frame art (empty list = all good)."""
    probs = []
    if not os.path.isdir(FRAME_DIR):
        return [f"The 'assets' folder is missing. It must sit next to exile_advisor.py:\n{ASSET_DIR}"]
    rel = os.path.relpath(FRAME_DIR, os.path.dirname(ASSET_DIR))
    for n in ART_FILES:
        if not os.path.exists(os.path.join(FRAME_DIR, n)):
            probs.append(f"Missing file: {rel}\\{n}")
        elif n.endswith(".png") and _img(n) is None:
            probs.append(f"Couldn't load {rel}\\{n}: {_IMG_ERR.get(n, '?')}")
    return probs


def overlay_alpha(settings, floor=0.25):
    try:
        a = float(settings.get("overlay_alpha", 0.7))
    except (TypeError, ValueError):
        a = 0.7
    return max(floor, min(1.0, a))


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class OrnateWindow:
    """Borderless always-on-top window. Fill .body, then call finalize()."""

    def __init__(self, root):
        self.root = root
        self.w = tk.Toplevel(root)
        self.w.overrideredirect(True)
        self.w.attributes("-topmost", True)
        self.w.configure(bg=KEY)
        try:
            self.w.attributes("-transparentcolor", KEY)   # Windows: everything outside the frame is see-through
        except tk.TclError:
            pass
        self.c = tk.Canvas(self.w, bg=KEY, highlightthickness=0, bd=0)
        self.c.pack()
        self.body = tk.Frame(self.c, bg=BG)
        self._win_id = None

    def clear(self):
        for ch in self.body.winfo_children():
            ch.destroy()

    def enable_drag(self, on_moved, on_click=None):
        """Drag the window by its frame/title. on_moved(x, y) is called when you let go."""
        start = {}

        def press(e):
            start["dx"], start["dy"] = e.x_root - self.w.winfo_x(), e.y_root - self.w.winfo_y()
            start["x0"], start["y0"] = e.x_root, e.y_root
            self.moved = False
            self.pressed = e.widget

        def move(e):
            if start:
                if abs(e.x_root - start["x0"]) + abs(e.y_root - start["y0"]) > 4:
                    self.moved = True
                self.w.geometry(f"+{e.x_root - start['dx']}+{e.y_root - start['dy']}")

        def release(e):
            if start:
                if self.moved:
                    on_moved(self.w.winfo_x(), self.w.winfo_y())
                elif on_click:
                    on_click()
                start.clear()
        # Bound on the window itself: every label inside (even ones added later) carries the window's
        # binding tag, so you can grab the panel anywhere, not just its frame.
        self.w.bind("<ButtonPress-1>", press)
        self.w.bind("<B1-Motion>", move)
        self.w.bind("<ButtonRelease-1>", release)

    def finalize(self, title, sub="", title_color=None, min_w=320, center=False):
        """Lay the window out: frame corners and stretched edge strips from the art, skull crests top and
        bottom, a dark title bar, then the body inside."""
        title_color = title_color or TITLE_COL
        c = self.c
        self.body.update_idletasks()
        fm = frame_metrics()
        m, L, R, T, B = fm["margin"], fm["side_l"], fm["side_r"], fm["side_t"], fm["side_b"]
        ct, cb = _img("crest_top.png"), _img("crest_bottom.png")
        cta, cba = fm["crest_top"], fm["crest_bottom"]
        TOP_PAD = max(m, cta["anchor_y"] if ct else m)
        BOT_PAD = max(m, (cb.height() - cba["anchor_y"]) if cb else m)
        bw = max(self.body.winfo_reqwidth(), min_w - 2 * m - L - R)
        bh = self.body.winfo_reqheight()
        W = bw + 2 * m + L + R
        has_plate = "title_y0" in fm                # new art: the title plate is part of the top strip
        photo = photo_frame()
        TH = 0 if has_plate else (fm.get("title_band", px(TITLE_H)) if photo else px(TITLE_H))
        # leave room above the bottom edge for the bottom skull's dome (the body would cover it)
        dome = fm["crest_bottom"].get("dome", 0) if cb else 0
        # ...and for the web ornament inside both bottom corners (the body is opaque and would hide it)
        web = fm.get("web_h", 0) if ims_ok() else 0
        bottom_room = max(px(8), dome - B + px(3), web + px(6))
        H = TOP_PAD + T + TH + bh + bottom_room + B + BOT_PAD
        c.delete("all")
        c.configure(width=W, height=H)
        x0, y0 = m, TOP_PAD                          # outer edge of the frame
        x1, y1 = W - m, H - BOT_PAD                  # first pixel past the frame
        ix0, iy0, ix1, iy1 = x0 + L, y0 + T, x1 - R, y1 - B
        # inside
        c.create_rectangle(ix0, iy0, ix1, iy1, fill=BG, outline="")
        if has_plate:
            ty0, ty1 = y0 + fm["title_y0"], y0 + fm["title_y1"]
            tx0, tx1 = x0 + fm["title_x_l"], x1 - fm["title_x_r"]
            body_y = iy0 + px(4)
        else:                                        # older art: draw a title bar
            ty0, ty1 = iy0, iy0 + TH
            tx0, tx1 = ix0, ix1
            for i in range(0 if photo else TH):
                t = i / max(1, TH - 1)
                glow = 0.85 * (1 - abs(t - 0.62) / 0.62) ** 1.4
                c.create_line(ix0, ty0 + i, ix1, ty0 + i, fill=_mix(BG2, TITLE_GLOW, max(0.0, glow)))
            c.create_line(ix0, ty1, ix1, ty1, fill=BRONZE_DIM)
            body_y = ty1 + px(4)
        # frame: edge strips stretched along each side, corners on top
        self._keep = []
        ims = {k: _img(f"{k}.png") for k in ("edge_t", "edge_b", "edge_l", "edge_r",
                                               "frame_tl", "frame_tr", "frame_bl", "frame_br")}
        old_tw = getattr(self, "_twinkle", None)
        if old_tw is not None:
            old_tw.stop()
            self._twinkle = None
        if photo:
            keep, lights = draw_photo_frame(c, W, x0, y0, x1, y1, m, tags=())
            self._keep += keep or []
            self.w._ea_images = self._keep
            if lights:
                self._twinkle = PhotoTwinkle(c, lights, tag="tw")
            ct = cb = None
        elif all(ims.values()):
            span_w, span_h = max(1, x1 - x0), max(1, y1 - y0)
            et, eb = ims["edge_t"].zoom(span_w, 1), ims["edge_b"].zoom(span_w, 1)
            el, er = ims["edge_l"].zoom(1, span_h), ims["edge_r"].zoom(1, span_h)
            self._keep += [et, eb, el, er]
            self.w._ea_images = self._keep        # the window must hold these, or Python frees them
            c.create_image(x0, y0 - m, image=et, anchor="nw")
            c.create_image(x0, y1 + m, image=eb, anchor="sw")
            c.create_image(x0 - m, y0, image=el, anchor="nw")
            c.create_image(x1 + m, y0, image=er, anchor="ne")
            c.create_image(x0 - m, y0 - m, image=ims["frame_tl"], anchor="nw")
            c.create_image(x1 + m, y0 - m, image=ims["frame_tr"], anchor="ne")
            c.create_image(x0 - m, y1 + m, image=ims["frame_bl"], anchor="sw")
            c.create_image(x1 + m, y1 + m, image=ims["frame_br"], anchor="se")
        else:                                        # art missing: a plain iron border
            for i, col in enumerate(MOULD):
                c.create_rectangle(x0 + i, y0 + i, x1 - i - 1, y1 - i - 1, outline=col)
        # skull crests
        if ct:
            c.create_image(W // 2 - cta["anchor_x"], y0 - cta["anchor_y"], image=ct, anchor="nw")
        if cb:
            c.create_image(W // 2 - cba["anchor_x"], y1 - cba["anchor_y"], image=cb, anchor="nw")
        # title: left-aligned caps with the subtitle on the right, or centred (popups, menus)
        ty = (ty0 + ty1) // 2
        if center:
            c.create_text(W // 2 + 1, ty + 1, text=title, fill="#000000", font=(F, 11, "bold"))
            c.create_text(W // 2, ty, text=title, fill=title_color, font=(F, 11, "bold"))
        else:
            c.create_text(tx0 + px(9), ty + 1, text=title, anchor="w", fill="#000000", font=(F, 12, "bold"))
            c.create_text(tx0 + px(8), ty, text=title, anchor="w", fill=title_color, font=(F, 12, "bold"))
            if sub:
                c.create_text(tx1 - px(8), ty, text=sub, anchor="e", fill=TEXT, font=(F, 9))
        c.create_window(ix0, body_y, window=self.body, anchor="nw", width=bw)
        c.configure(height=H)
        return W, H


class Overlay:
    """Small verdict box next to the cursor."""

    def __init__(self, root, settings):
        self.root = root
        self.settings = settings
        self.win = None
        self.hide_job = None

    def show(self, item, v: eng.Verdict):
        self.hide()
        ow = OrnateWindow(self.root)
        w, b = ow.w, ow.body
        try:
            w.attributes("-alpha", overlay_alpha(self.settings, floor=0.7))   # popup stays readable
        except tk.TclError:
            pass
        flag = getattr(v, "craft_flag", None)
        if not flag and (item.rarity or "").lower() == "unique" and item.identified \
                and self.settings.get("craft_alerts", True) and not self.settings.get("ssf", False):
            flag = ("unique", "Unique: price check this before you sell it")
        self.pulse_job = None
        if flag:
            # a glowing, pulsing banner you can't miss: gold = sell, teal = craft, orange = unique
            icon = {"sell": "💰", "unique": "💎"}.get(flag[0], "⚒")
            bright, dark = VALUE_GLOW.get(flag[0], VALUE_GLOW["sell"])
            ban = tk.Frame(b, bg=bright, padx=3, pady=3)
            ban.pack(fill="x", padx=10, pady=(8, 0))
            lab = tk.Label(ban, text=f"{icon}  {flag[1]}", fg=bright, bg=dark, font=(F, 12, "bold"),
                           wraplength=px(360), justify="center", padx=8, pady=5)
            lab.pack(fill="x")

            def pulse(on=True, n=0):
                if self.win is None or n > 40:
                    return
                try:
                    ban.configure(bg=bright if on else dark)
                    lab.configure(fg="#fff6d8" if on else bright)
                except tk.TclError:
                    return
                self.pulse_job = self.root.after(450, lambda: pulse(not on, n + 1))
            self.root.after(10, pulse)
            chime(self.settings)
        if flag and flag[0] in ("sell", "unique") and v.tag in ("DISENCHANT", "SALVAGE", "SELL", "DUMP"):
            # never "vendor it" under a "worth a price check" banner
            v.tag, v.tag_reason = "KEEP", "price check it on the trade site before you sell or vendor it"
        tk.Label(b, text=v.headline, fg=COLORS.get(v.label, TEXT), bg=BG, justify="center",
                 wraplength=px(380), font=(F, 15, "bold")).pack(padx=12, pady=(8, 0))
        if v.summary:
            tk.Label(b, text=v.summary, fg=TEXT, bg=BG, font=(F, 10, "italic"), wraplength=px(380),
                     justify="center").pack(padx=12, pady=(2, 0))
        for pn in getattr(v, "plan_needs", None) or []:
            tk.Label(b, text="📜 " + pn, fg=TITLE_COL, bg=BG, font=(F, 10, "bold"), wraplength=px(380),
                     justify="center").pack(padx=12, pady=(4, 0))
        tag_badge(b, v, px(300))
        if v.potential:
            tk.Label(b, text="✦ " + v.potential, fg=MAGENTA_SOFT, bg=BG, font=(F, 9, "bold"), wraplength=px(380),
                     justify="center").pack(padx=12, pady=(4, 0))
        if getattr(v, "craft", ""):
            tk.Label(b, text="⚒ " + v.craft, fg=GOLD, bg=BG, font=(F, 9), wraplength=px(380),
                     justify="center").pack(padx=12, pady=(4, 0))
        if v.compared_to:
            tk.Label(b, text=f"compared with what I think you wear: {v.compared_to}", fg=DIM, bg=BG,
                     font=(F, 8, "italic"), wraplength=px(380)).pack(padx=12)
        if v.gains or v.losses:
            separator(b, pady=(6, 2))
            for g in v.gains:
                tk.Label(b, text="▲ " + g, fg=UP, bg=BG, font=(F, 10)).pack(padx=16, anchor="w")
            for l in v.losses:
                tk.Label(b, text="▼ " + l, fg=DOWN, bg=BG, font=(F, 10)).pack(padx=16, anchor="w")
        if v.warnings:
            separator(b, pady=(6, 2))
            for wa in v.warnings:
                tk.Label(b, text="⚠ " + wa, fg=WARN, bg=BG, font=(F, 9, "bold"),
                         wraplength=px(380), justify="left").pack(padx=16, anchor="w")
        tk.Label(b, text="click to close", fg=FAINT, bg=BG, font=(F, 8)).pack(pady=(6, 2))
        W, H = ow.finalize(item.display[:46], title_color=VALUE_GLOW[flag[0]][0] if flag and flag[0] in VALUE_GLOW
                           else rarity_color(item), min_w=px(340), center=True)
        # drag it anywhere to move it; a plain click closes it
        ow.enable_drag(lambda x, y: None, on_click=self.hide)
        w.update_idletasks()
        x = self.root.winfo_pointerx() + 24
        y = self.root.winfo_pointery() - 40
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        if x + W > sw:
            x = self.root.winfo_pointerx() - W - 24
        y = max(0, min(y, sh - H - 40))
        w.geometry(f"+{x}+{y}")
        no_focus_steal(w)   # don't pull focus away from the game
        self.win = w
        secs = int(self.settings.get("overlay_seconds", 8))
        self.hide_job = self.root.after(secs * 1000, self.hide)

    def hide(self):
        if self.hide_job:
            self.root.after_cancel(self.hide_job)
            self.hide_job = None
        if getattr(self, "pulse_job", None):
            self.root.after_cancel(self.pulse_job)
            self.pulse_job = None
        if self.win is not None:
            self.win.destroy()
            self.win = None


def gem_skill_lines(name, build):
    """Card lines for one skill or support: what it is, how it fits you, its best supports."""
    n, e, kind = gems.find(name)
    if not n:
        return [(f"I don't know a gem called {name}.", WARN)]
    out = []
    tier = f"cut from an Uncut {'Support' if kind == 'support' else 'Spirit' if e.get('kind') == 'spirit' else 'Skill'} " \
           f"Gem of level {e['tier']}+" if e.get("tier") else "can't be cut: it comes from an item or an Ascendancy"
    weap = ", ".join(e.get("weapons", [])) or "any weapon"
    if kind == "support":
        out.append((e.get("text") or "", TEXT))
        for ln in e.get("lines", []):
            out.append(("  · " + ln, MOD_BLUE))
        out.append((f"Group: {weap}  ·  {tier}", DIM))
        mine = [s_ for s_ in gems.profile(build)["skills"] if gems.can_support(e, gems.find(s_)[1] or {})]
        out.append("---")
        if mine:
            out.append(("Works with your " + ", ".join(mine), UP, True))
        elif gems.profile(build)["skills"]:
            out.append(("Doesn't work with any skill you use.", WARN, True))
        else:
            out.append(("Ctrl+C your skill gems and I'll say which ones this works with.", DIM))
        return out
    prof = gems.profile(build)
    out.append((e.get("desc") or "", TEXT))
    extra = f"  ·  reserves {e['spirit']} Spirit" if e.get("spirit") else ""
    rn = gems.ROLE_NAME[gems.role(e)]
    out.append((f"{rn[:1].upper() + rn[1:]}  ·  {weap}  ·  {tier}{extra}", DIM))
    score, why = gems._skill_score(n, e, prof)
    if why:
        out.append(("For you: " + "; ".join(why), UP if score >= 8 else WARN))
    sn = gems.spirit_note(e, build, owned=n in prof["skills"])
    if sn:
        out.append((sn[0], {"ok": UP, "warn": WARN}.get(sn[1], DIM)))
    sups = gems.supports_for(n, build, limit=6)
    if sups:
        out.append("---")
        out.append(("Best supports, best first", GOLD, True))
        ct = gems.capacity_text(build) if build is not None else ""
        out.append((f"Your support capacity: {ct}" if ct else
                    "Tip: type your Support Gem Capacity (top of the Skills panel, G) on My gear → Advanced, "
                    "and I'll steer picks to colours you have room for.", DIM))
        for i, r in enumerate(sups, 1):
            tiers = " / ".join(f"{nm.split()[-1] if nm != r['family'] else nm} (lvl {t})" for t, nm in r["tiers"]) \
                if len(r["tiers"]) > 1 else f"Uncut Support level {r['tier']}"
            badge = "★ Game's pick" if r["recommended"] else "✔ Works"
            attr = f"  ·  {r['attr']}" if r.get("attr") else ""
            out.append((f"{i}. {r['family'] if len(r['tiers']) > 1 else r['name']}  ·  {tiers}{attr}  ·  {badge}",
                        TEXT, i == 1, r["name"]))
            if r.get("cap_state") == "full":
                out.append((f"     no room: {r['capacity']}", WARN))
            if r["why"]:
                out.append(("     " + r["why"], DIM))
            for c in r["costs"][:1]:
                out.append(("     trade-off: " + c, WARN))
        out.append((gems.TRUST_NOTE, DIM))
    out.append("---")
    out.append(("Read more (opens your browser)", GOLD, True))
    for label, url in gems.links(n):
        out.append(("  ↗ " + label, MOD_BLUE, False, url))
    return out


def _no_urls(lines):
    """Cards can't click a line: leave the browser links to the Skills & Builds tab."""
    out = []
    for ln in lines:
        if ln != "---" and len(ln) > 3 and str(ln[3]).startswith("http"):
            continue
        out.append(ln)
    while out and (out[-1] == "---" or (out[-1][0] or "").startswith("Read more")):
        out.pop()
    return out


def craft_lines(cr):
    """Card lines for a flagged item: why, each mod's tier, the steps."""
    out = []
    for r in cr["reasons"]:
        out.append(("• " + r, TEXT))
    if cr["mods"]:
        out.append("---")
        out.append(("Its mods (T1 = best tier)", GOLD, True))
        for m in cr["mods"]:
            if m["tier"]:
                side = "P" if m["side"] == "prefix" else "S"
                roll = f"  ·  rolled {round(100 * m['roll'])}% of range" if m.get("roll") is not None else ""
                col = UP if m["tier"] <= 2 and m["valued"] else (TEXT if m["tier"] <= 3 else DIM)
                out.append((f"{side} T{m['tier']}/{m['tiers']}  {m['line']}{roll}" + ("  (fractured)" if m["fractured"]
                            else ""), col))
            else:
                out.append((f"?  {m['line']}", DIM))
    if cr["steps"]:
        out.append("---")
        out.append(("What to do", GOLD, True))
        for i, st in enumerate(cr["steps"], 1):
            out.append((f"{i}. {st}", TEXT))
    return out


def gem_plan_lines(name, build):
    """'Plan a build around this skill': supports, a skill for each missing role, Spirit, gear stats."""
    p = gems.build_plan(name, build)
    if not p:
        return [(f"{name} is a support: pick a skill gem to plan around.", WARN)]
    out = [(f"A starter setup around {p['main']}, all from the game's rules and your weapon. Adjust to taste.",
            DIM), "---", (f"Main skill: {p['main']}", GOLD, True, p["main"])]
    for i, r in enumerate(p["supports"], 1):
        tiers = " / ".join(nm.split()[-1] for t, nm in r["tiers"]) if len(r["tiers"]) > 1 else ""
        out.append((f"  {i}. {r['family']}" + (f"  ({tiers})" if tiers else ""), TEXT, False, r["name"]))
    if p["companions"]:
        out.append("---")
        out.append(("Add alongside it", GOLD, True))
        for role_, c in p["companions"]:
            extra = f"  ·  {c['spirit']} Spirit" if c.get("spirit") else ""
            have = "  ✔ you have it" if c.get("have") else f"  ·  gem level {c['tier']}"
            out.append((f"  {gems.ROLE_SHORT[role_].capitalize()}: {c['name']}{have}{extra}",
                        UP if c.get("have") else TEXT, False, c["name"]))
    if p["spirit"]:
        spare = gems._spare_spirit(build) if build is not None else None
        txt = f"Buffs above reserve {p['spirit']} Spirit"
        txt += f" (you have {spare:g} spare)." if spare is not None else \
            ". Your spare Spirit shows at the top of the game's Skills panel: type it on My gear → Advanced."
        out.append((txt, WARN if spare is not None and spare < p["spirit"] else DIM))
    if p["gear"]:
        out.append("---")
        out.append(("Look for on gear", GOLD, True))
        out.append(("  " + "  ·  ".join(p["gear"]), TEXT))
    out.append((gems.SUPPORT_RULE, DIM))
    out.append((gems.TRUST_NOTE, DIM))
    out.append(("Not a damage calculator: for exact numbers, use Path of Building. Found a guide you like? "
                "The game's Build Planner can import it.", DIM))
    out.append("---")
    out.append((f"Proven builds with {p['main']} (opens your browser)", GOLD, True))
    for label, url in gems.links(p["main"])[:2]:
        out.append(("  ↗ " + label, MOD_BLUE, False, url))
    return out


def gem_cut_lines(level, kind, build):
    """Card lines for 'what should I cut this Uncut Gem into?'"""
    o = gems.cut_options(level, kind, build)
    good = o["now"] and ("Best" in o["verdict"] or o.get("general"))
    out = [(o["verdict"], UP if good else WARN, True)]
    if kind != "support" and not gems.profile(build)["skills"]:
        out.append(("Tip: Ctrl+C the skill gems you already use so I can match them.", DIM))
    # a reason every option shares ("you have no buff yet") is said once, not under each one
    rows = [r for r in o["now"] if isinstance(r.get("why"), list)]
    common = set(rows[0]["why"]) if len(rows) > 1 else set()
    for r in rows[1:]:
        common &= set(r["why"])
    if common:
        out.append(("All of these: " + "; ".join(sorted(common)) + ".", DIM))
    out.append("---")
    for i, r in enumerate(o["now"], 1):
        label = r["name"] + (f"  ·  for {r['for']}" if r.get("for") else "")
        if r.get("spirit"):
            label += f"  ·  {r['spirit']} Spirit"
        out.append((f"{i}. {label}", TEXT, i == 1, r["name"]))
        why = [w for w in r["why"] if w not in common] if isinstance(r.get("why"), list) else r.get("why")
        if why:
            out.append(("     " + "; ".join(why) if isinstance(why, list) else "     " + why, DIM))
        sn = gems.spirit_note(gems.find(r["name"])[1] or {}, build) if r.get("spirit") else None
        if sn and sn[1] == "warn":
            out.append(("     " + sn[0], WARN))
    if o["later"]:
        out.append("---")
        out.append(("Worth waiting for (higher-level gems)", GOLD, True))
        for r in o["later"]:
            why = [w for w in r["why"] if w not in common]
            out.append((f"{r['name']}  ·  level {r['tier']}" + ("  ·  " + "; ".join(why) if why else ""), DIM))
    if o["owned"]:
        out.append((f"Already yours: {', '.join(o['owned'][:6])}", DIM))
    out.append(("Copying a gem never cuts it. Cut it in the Gemcutting window when you're sure.", DIM))
    return out


class Card:
    """A small framed note that isn't about an item: boss cards, death hints, the session summary.
    It opens where you last dragged it (top middle at first), never takes focus, and closes on a
    click or after a while. A line marked as a link opens in your browser when clicked."""

    def __init__(self, root, settings, save_cb=None):
        self.root = root
        self.settings = settings
        self.save_cb = save_cb
        self.win = None
        self.job = None

    def show(self, title, lines, sub="", secs=14, link=None, choices=None):
        """lines: (text, colour) or (text, colour, bold); "---" is a divider. link: (text, url or function).
        choices: [(text, function, selected)] shown as a row of buttons; clicking one runs it."""
        self.hide()
        ow = OrnateWindow(self.root)
        w, b = ow.w, ow.body
        try:
            w.attributes("-alpha", overlay_alpha(self.settings, floor=0.75))
        except tk.TclError:
            pass
        wl = px(380)
        for ln in lines:
            if ln == "---" or ln[0] == "---":
                separator(b, pady=(6, 2))
                continue
            text, fg, *bold = ln
            tk.Label(b, text=text, fg=fg, bg=BG, font=(F, 10, "bold") if bold and bold[0] else (F, 10),
                     wraplength=wl, justify="left", anchor="w").pack(fill="x", padx=16, pady=(2, 0))
        link_lab = None
        if link:
            link_lab = tk.Label(b, text="↗ " + link[0], fg=MOD_BLUE, bg=BG, font=(F, 9, "underline"), cursor="hand2")
            link_lab.pack(pady=(8, 0))
        choice_labs = []
        if choices:
            row = tk.Frame(b, bg=BG)
            row.pack(pady=(8, 0))
            for text, fn, sel in choices:
                lab = tk.Label(row, text=("● " if sel else "") + text, fg=BG if sel else GOLD,
                               bg=GOLD if sel else BG3, font=(F, 10, "bold"), padx=10, pady=4, cursor="hand2",
                               highlightthickness=1, highlightbackground=BRONZE)
                lab.pack(side="left", padx=4)
                choice_labs.append((lab, fn))
        tk.Label(b, text="click to close · drag to move", fg=FAINT, bg=BG, font=(F, 8)).pack(pady=(6, 2))
        ow.finalize(title, sub, min_w=px(340), center=True)

        def clicked():
            pressed = getattr(ow, "pressed", None)
            hit = link_lab is not None and pressed is link_lab
            pick = next((fn for lab, fn in choice_labs if pressed is lab), None)
            self.hide()
            if hit:
                link[1]() if callable(link[1]) else webbrowser.open(link[1])
            elif pick:
                pick()

        def moved(x, y):
            self.settings["pos_card"] = [x, y]
            if self.save_cb:
                self.save_cb()
        ow.enable_drag(moved, on_click=clicked)
        w.update_idletasks()
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        pos = self.settings.get("pos_card")
        if pos:
            x, y = int(pos[0]), int(pos[1])
        else:
            x, y = (sw - w.winfo_width()) // 2, int(sh * 0.08)
        x, y = max(0, min(x, sw - 80)), max(0, min(y, sh - 80))
        w.geometry(f"+{x}+{y}")
        no_focus_steal(w)
        self.win = w
        self.job = self.root.after(int(secs * 1000), self.hide) if secs else None

    def hide(self):
        if self.job:
            self.root.after_cancel(self.job)
            self.job = None
        if self.win is not None:
            self.win.destroy()
            self.win = None


class Notice:
    """A slim one-line note at the top of the screen that fades on its own. Used instead of a card while
    you're in a combat area, so nothing that needs a click ever sits over a fight. Click it to open."""

    def __init__(self, root):
        self.root = root
        self.win = None
        self.job = None

    def show(self, text, on_click=None, secs=6):
        self.hide()
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        lab = tk.Label(w, text="◆ " + text + ("   (click to open)" if on_click else ""), fg=GOLD, bg=BG,
                       font=(F, 10, "bold"), padx=14, pady=5, highlightthickness=1, highlightbackground=BRONZE,
                       cursor="hand2" if on_click else "")
        lab.pack()
        w.update_idletasks()
        sw = w.winfo_screenwidth()
        w.geometry(f"+{(sw - w.winfo_width()) // 2}+{px(6)}")
        no_focus_steal(w)
        self.win = w

        def clicked(_e=None):
            self.hide()
            if on_click:
                on_click()
        lab.bind("<Button-1>", clicked)
        steps = 12

        def fade(i=0):
            if self.win is not w:
                return
            if i >= steps:
                self.hide()
                return
            try:
                if i > steps // 2:
                    w.attributes("-alpha", max(0.1, 1 - (i - steps // 2) / (steps // 2)))
            except tk.TclError:
                pass
            self.job = self.root.after(int(secs * 1000 / steps), lambda: fade(i + 1))
        fade()

    def hide(self):
        if self.job:
            self.root.after_cancel(self.job)
            self.job = None
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None


# Colour names used by the plain-data modules (advisor_lookup, advisor_market) -> the theme's colours
def colour_lines(lines):
    names = {"gold": GOLD, "text": TEXT, "dim": DIM, "up": UP, "warn": WARN, "blue": MOD_BLUE}
    out = []
    for ln in lines:
        if ln == "---" or (isinstance(ln, (tuple, list)) and ln and ln[0] == "---"):
            out.append("---")
            continue
        text, fg, *rest = ln
        out.append((text, names.get(fg, fg), *rest))
    return out


VALUE_GLOW = {"sell": ("#ffd24a", "#6a4a0c"), "craft": ("#3fd8c8", "#0c4a46"), "base": ("#3fd8c8", "#0c4a46"),
              "unique": ("#ff9a3c", "#5a2c08")}


def chime(settings):
    """A short Windows sound for a valuable find, if turned on in Settings."""
    if not settings.get("value_chime", False) or sys.platform != "win32":
        return
    try:
        import winsound
        winsound.MessageBeep(0x40)       # MB_ICONASTERISK: the gentle one
    except Exception:
        pass


def no_focus_steal(win, click_through=False):
    """Windows: show the window without taking focus away from the game.
    click_through=True also lets mouse clicks pass through to the game."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        win.update_idletasks()
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        GWL_EXSTYLE = -20
        WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x00000080, 0x08000000
        WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x00080000, 0x00000020
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE) | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        if click_through:
            style |= WS_EX_LAYERED | WS_EX_TRANSPARENT
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    except Exception:
        pass


def _L(parent, text, fg=TEXT, font=None, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=kw.pop("bg", BG), font=font or (F, 9),
                    anchor="w", justify="left", **kw)


def _section(b, title):
    separator(b, padx=14, pady=(8, 0))
    tk.Label(b, text=title, fg=MAGENTA_SOFT, bg=BG, font=(F, 10, "bold")).pack(padx=14)


def _default_pos(w, which):
    sh = w.winfo_screenheight()
    if which == "goals":
        return (px(12), int(sh * 0.12))
    return (px(12) + px(GoalsPanel.WIDTH) + px(40), int(sh * 0.12))


def _place(panel, key, default):
    x, y = panel.settings.get(key) or default
    sw, sh = panel.ow.w.winfo_screenwidth(), panel.ow.w.winfo_screenheight()
    x, y = max(0, min(int(x), sw - 80)), max(0, min(int(y), sh - 80))
    panel.ow.w.geometry(f"+{x}+{y}")


def _finish_open(panel, key):
    """Opacity, click-through, and drag-to-move when 'Move overlays' is ticked."""
    w = panel.ow.w
    try:
        w.attributes("-alpha", overlay_alpha(panel.settings))
    except tk.TclError:
        pass
    moving = panel.settings.get("move_mode", False) or not panel.settings.get("panel_clickthrough", False)
    if moving:
        def saved(x, y):
            panel.settings[key] = [x, y]
            if panel.save_cb:
                panel.save_cb()
        panel.ow.enable_drag(saved)
    no_focus_steal(w, click_through=not moving)


class Dashboard:
    """Full see-through panel, toggled by its own hotkey. Shows the WHY behind a verdict."""
    WIDTH = 470

    def __init__(self, root, settings):
        self.root = root
        self.settings = settings
        self.ow = None
        self.save_cb = None
        self.best = {}             # slot -> (pct, item display, rarity colour) for the current area
        self.history = []          # (label, pct, item display, rarity colour)
        self.last = None           # (item, verdict)

    @property
    def win(self):
        return self.ow.w if self.ow else None

    @property
    def visible(self):
        return self.ow is not None

    def toggle(self, build):
        if self.visible:
            self.ow.w.destroy()
            self.ow = None
        else:
            self._open(build)

    def record(self, item, v, build):
        self.last = (item, v)
        self.history.insert(0, (v.label, v.pct, item.display, rarity_color(item), v.tag))
        del self.history[10:]
        if self.visible:
            self._render(build)

    def _open(self, build):
        self.ow = OrnateWindow(self.root)
        self._render(build)
        _finish_open(self, "pos_panel")

    def _render(self, build):
        ow = self.ow
        ow.clear()
        b = ow.body
        wl = px(self.WIDTH - 60)
        if not self.last:
            _L(b, "Hover an item in game and press Ctrl+C.\nThe full breakdown appears here.",
               DIM, (F, 11, "italic")).pack(fill="x", padx=14, pady=14)
        else:
            item, v = self.last
            _L(b, item.display, rarity_color(item), (F, 12, "bold"), wraplength=wl).pack(fill="x", padx=14, pady=(6, 0))
            _L(b, v.headline, COLORS.get(v.label, TEXT), (F, 16, "bold"), wraplength=wl).pack(fill="x", padx=14)
            if v.summary:
                _L(b, v.summary, TEXT, (F, 10, "italic"), wraplength=wl).pack(fill="x", padx=14, pady=(2, 0))
            tag_badge(b, v, wl - px(110))
            if v.potential:
                _L(b, "✦ " + v.potential, MAGENTA_SOFT, (F, 9, "bold"), wraplength=wl).pack(fill="x", padx=14, pady=(4, 0))
            if getattr(v, "craft", ""):
                _L(b, "⚒ Crafting: " + v.craft, GOLD, (F, 9), wraplength=wl).pack(fill="x", padx=14, pady=(4, 0))
            if v.compared_to:
                _L(b, f"Build score {v.new_score:g} against {v.old_score:g} — yours: {v.compared_to}",
                   DIM, (F, 8, "italic"), wraplength=wl).pack(fill="x", padx=14)
            if v.rows:
                _section(b, "Why")
                grid = tk.Frame(b, bg=BG); grid.pack(fill="x", padx=14)
                for col, h in enumerate(["Stat", "This", "Yours", "Impact", ""]):
                    _L(grid, h, DIM, (F, 8, "italic")).grid(row=0, column=col, sticky="w", padx=(0, 6))
                maxabs = max(abs(r[3]) for r in v.rows) or 1
                for i, (lab, new, old, imp) in enumerate(v.rows[:12], start=1):
                    c = UP if imp > 0 else (DOWN if imp < 0 else DIM)
                    bar = "▰" * max(1, int(round(8 * abs(imp) / maxabs))) if imp else "·"
                    cells = [(lab, MOD_BLUE, 9), (f"{new:g}", TEXT, 9), (f"{old:g}", DIM, 9),
                             (f"{imp:+.2f}", c, 9), (bar, c, 8)]
                    for col, (txt, fg, size) in enumerate(cells):
                        _L(grid, txt, fg, (F, size)).grid(row=i, column=col, sticky="w", padx=(0, 6))
            if v.res_after:
                _section(b, "Resistances after swap")
                rf = tk.Frame(b, bg=BG); rf.pack(fill="x", padx=14)
                for i, (lab, cur, after) in enumerate(v.res_after):
                    cap = 75 if "Chaos" not in lab else None
                    bad = (cap and after < cap) or (cap is None and after < cur - 10)
                    fg = DOWN if bad else (UP if after > cur else TEXT)
                    _L(rf, lab, MOD_BLUE, (F, 9)).grid(row=i // 2, column=(i % 2) * 2, sticky="w")
                    _L(rf, f"{cur}% → {after}%", fg, (F, 9, "bold")).grid(
                        row=i // 2, column=(i % 2) * 2 + 1, sticky="w", padx=(6, 22))
            if v.warnings:
                _section(b, "Warnings")
                for wa in v.warnings:
                    _L(b, "⚠ " + wa, WARN, (F, 9, "bold"), wraplength=wl).pack(fill="x", padx=14)
            if v.item_lines:
                _section(b, "Item modifiers")
                for ml in v.item_lines[:10]:
                    tk.Label(b, text=ml, fg=MOD_BLUE, bg=BG, font=(F, 9)).pack(padx=14)
        if self.best:
            _section(b, "Best finds in this area")
            bf = tk.Frame(b, bg=BG); bf.pack(fill="x", padx=14)
            for i, (slot, (pct, disp, rc)) in enumerate(sorted(self.best.items(), key=lambda kv: -kv[1][0])[:6]):
                _L(bf, slot, GOLD, (F, 8, "bold")).grid(row=i, column=0, sticky="w")
                _L(bf, f"+{pct:.0f}%", UP, (F, 8, "bold")).grid(row=i, column=1, sticky="e", padx=6)
                _L(bf, disp[:42], rc, (F, 8)).grid(row=i, column=2, sticky="w")
        if self.history:
            _section(b, "Recent checks")
            hf = tk.Frame(b, bg=BG); hf.pack(fill="x", padx=14)
            for i, (lab, pct, disp, rc, tg) in enumerate(self.history[:8]):
                p = f"{pct:+.0f}%" if pct is not None else ""
                _L(hf, tg or lab, TAG_COLORS.get(tg, (None, COLORS.get(lab, TEXT)))[1], (F, 8, "bold")).grid(
                    row=i, column=0, sticky="w")
                _L(hf, p, COLORS.get(lab, TEXT), (F, 8)).grid(row=i, column=1, sticky="e", padx=6)
                _L(hf, disp[:44], rc, (F, 8)).grid(row=i, column=2, sticky="w")
        hk = self.settings.get("panel_hotkey", "ctrl+shift+space")
        _L(b, f"{hk} to hide", FAINT, (F, 8)).pack(pady=(8, 2))
        sub = "◆ drag me ◆" if self.settings.get("move_mode") else (build.name if build else "no build loaded")
        W, H = ow.finalize("EXILE ADVISOR", sub, min_w=px(self.WIDTH))
        _place(self, "pos_panel", default=_default_pos(self.ow.w, "panel"))


class GoalsPanel:
    """Always-on 'what to look for' panel. Reads nothing from the game: it's built only
    from your profile and the gear you captured."""
    WIDTH = 420
    copy_cb = None
    search_cb = None

    def _copied(self, lab, text):
        """Click on the search line: copy it (only if you didn't just drag the panel)."""
        if self.ow and getattr(self.ow, "moved", False):
            return                          # that was a drag, not a click
        self.copy_cb(text)
        try:
            lab.configure(text="✔ Copied! Click the vendor's search box and press Ctrl+V", fg=UP)
            lab.after(2500, lambda: lab.winfo_exists() and lab.configure(text=self._search_label, fg=GOLD))
        except tk.TclError:
            pass

    def __init__(self, root, settings):
        self.root = root
        self.settings = settings
        self.ow = None
        self.save_cb = None
        self.zone_text = ""         # current area, from the game log

    @property
    def visible(self):
        return self.ow is not None

    def toggle(self, build):
        if self.visible:
            self.ow.w.destroy()
            self.ow = None
        else:
            self._open(build)

    def refresh(self, build):
        if self.visible:
            self._render(build)

    def _open(self, build):
        self.ow = OrnateWindow(self.root)
        self._render(build)
        _finish_open(self, "pos_goals")

    def _render(self, build):
        ow = self.ow
        ow.clear()
        b = ow.body
        wl = px(self.WIDTH - 60)
        if self.zone_text:
            _L(b, "◆ " + self.zone_text, DIM, (F, 9, "italic"), wraplength=wl).pack(fill="x", padx=14, pady=(4, 0))
        p = build.profile if build else {}
        sub = " · ".join(x for x in [p.get("cls"), p.get("style"), p.get("element") if p.get("element") and
                                     not p.get("element", "").startswith("Mixed") else None] if x)
        if not build or not build.slots:
            _L(b, "Capture your gear first (Build tab → Start capturing,\nthen Ctrl+C each equipped item).",
               DIM, (F, 10, "italic")).pack(fill="x", padx=14, pady=12)
        else:
            G = guide.slot_goals(build)
            if G["alerts"]:
                _section(b, "Fix first")
                for a in G["alerts"][:4]:
                    _L(b, "⚠ " + a, WARN, (F, 9, "bold"), wraplength=wl).pack(fill="x", padx=14)
            _section(b, "Upgrade order")
            for d in G["slots"][:int(self.settings.get("goals_rows", 6))]:
                row = tk.Frame(b, bg=BG); row.pack(fill="x", padx=14, pady=(4, 0))
                star = "★ " if d["priority"] <= 2 else ""
                _L(row, f"{star}{d['slot']}", MAGENTA if d["priority"] <= 2 else GOLD, (F, 10, "bold")).pack(side="left")
                it = d["item"]
                if it:
                    _L(row, it.display[:30], rarity_color(it), (F, 8)).pack(side="right")
                else:
                    _L(row, "EMPTY — anything helps", DOWN, (F, 8, "italic")).pack(side="right")
                wants = "  ·  ".join(
                    f"{x['label']} {x['aim']:g}+" + (f" (have {x['have']:g})" if x["have"] else "")
                    for x in d["wants"][:3])
                if wants:
                    _L(b, "look for: " + wants, MOD_BLUE, (F, 8), wraplength=wl).pack(fill="x", padx=22)
        if build and build.slots:
            separator(b, pady=(8, 2))
            name, search = self.search_cb() if self.search_cb else ("Smart", guide.vendor_search(build))
            clickable = not self.settings.get("panel_clickthrough", False)
            how = "click to copy" if clickable else "Ctrl+Shift+V to copy"
            self._search_label = f"🔍 Vendor search · {name}: {how}, then Ctrl+V in the vendor's search box"
            lab = _L(b, self._search_label, GOLD, (F, 9, "bold"), wraplength=wl)
            lab.pack(fill="x", padx=14)
            txt = _L(b, search, DIM, (F, 8), wraplength=wl)
            txt.pack(fill="x", padx=14)
            _L(b, "other searches (resistances, damage, weapon, speed, your own): Ctrl+Shift+E → Vendor search",
               FAINT, (F, 8, "italic"), wraplength=wl).pack(fill="x", padx=14)
            if clickable and self.copy_cb:
                for wid in (lab, txt):
                    wid.bind("<ButtonRelease-1>", lambda e, t=search: self._copied(lab, t), add="+")
        hk = self.settings.get("goals_hotkey", "")
        _L(b, f"{hk or 'Ctrl+Shift+E menu'} to hide  ·  updates when you capture gear", FAINT, (F, 8)).pack(pady=(8, 2))
        if self.settings.get("move_mode"):
            sub = "◆ drag me ◆"
        ow.finalize("GEAR GOALS", sub or "Ctrl+C your gear", min_w=px(self.WIDTH))
        _place(self, "pos_goals", default=_default_pos(self.ow.w, "goals"))


def apply_main_theme(root):
    """Dark bronze-and-gold theme for the main window (ttk + classic widgets)."""
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    root.configure(bg=BG)
    base = {"background": BG, "foreground": TEXT, "font": (F, 10)}
    st.configure(".", **base, bordercolor=BRONZE_DIM, lightcolor=BG2, darkcolor=BG,
                 troughcolor=BG2, fieldbackground=FIELD, insertcolor=TEXT, selectbackground=BRONZE,
                 selectforeground="#fff3d6")
    st.configure("TFrame", background=BG)
    st.configure("TLabel", background=BG, foreground=TEXT)
    st.configure("Gold.TLabel", foreground=GOLD, font=(F, 12, "bold"))
    st.configure("Big.TLabel", foreground=TEXT, font=(F, 11))
    st.configure("Dim.TLabel", foreground=DIM, font=(F, 9, "italic"))
    st.configure("Status.TLabel", foreground=UP, font=(F, 10, "italic"))
    st.configure("TLabelframe", background=BG, bordercolor=BRONZE, relief="solid")
    st.configure("TLabelframe.Label", background=BG, foreground=GOLD, font=(F, 10, "bold"))
    st.configure("TButton", background=BG3, foreground=GOLD, bordercolor=BRONZE, padding=(10, 4),
                 font=(F, 10, "bold"), focuscolor=BG3)
    st.map("TButton", background=[("active", HOVER), ("pressed", FIELD)],
           foreground=[("active", TITLE_COL)])
    st.configure("TCheckbutton", background=BG, foreground=TEXT, indicatorbackground=FIELD,
                 indicatorforeground=GOLD)
    st.map("TCheckbutton", background=[("active", BG)], indicatorbackground=[("selected", FIELD)])
    st.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, bordercolor=BRONZE_DIM)
    st.configure("TCombobox", fieldbackground=FIELD, background=BG3, foreground=TEXT, arrowcolor=GOLD)
    st.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)])
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", BRONZE)
    st.configure("Horizontal.TScale", background=BG3, troughcolor=FIELD, bordercolor=BRONZE_DIM)
    st.configure("TNotebook", background=BG, bordercolor=BRONZE_DIM, tabmargins=(4, 4, 4, 0))
    st.configure("TNotebook.Tab", background=BG3, foreground=DIM, padding=(11, 6), font=(F, 10, "bold"),
                 bordercolor=BRONZE_DIM)
    st.map("TNotebook.Tab", background=[("selected", BG2)], foreground=[("selected", GOLD)])
    st.configure("TSeparator", background=BRONZE_DIM)
    # Row height from the font's real height, so rows fit at any Windows display scaling and Size setting
    try:
        row_h = tkfont.Font(root=root, family=F, size=10).metrics("linespace") + 6
    except tk.TclError:
        row_h = 24
    st.configure("EA.Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT, bordercolor=BRONZE_DIM,
                 rowheight=max(20, row_h), font=(F, 10))
    st.map("EA.Treeview", background=[("selected", BRONZE)], foreground=[("selected", "#fff3d6")])
    st.configure("EA.Treeview.Heading", background=BG3, foreground=GOLD, font=(F, 10, "bold"), bordercolor=BRONZE_DIM)
    st.map("EA.Treeview.Heading", background=[("active", BG2)])
    for sb_ in ("TScrollbar", "Vertical.TScrollbar"):
        st.configure(sb_, background=BRONZE, troughcolor=FIELD, bordercolor=BRONZE_DIM, arrowcolor=GOLD,
                     lightcolor=BRONZE, darkcolor=BRONZE_DIM, gripcount=0, arrowsize=14)
        st.map(sb_, background=[("active", GOLD), ("pressed", GOLD)])


def blend(fg, bg, amount):
    """Mix two #rrggbb colours: amount 0 = bg, 1 = fg (Tk has no see-through fills)."""
    try:
        f = [int(fg[i:i + 2], 16) for i in (1, 3, 5)]
        b = [int(bg[i:i + 2], 16) for i in (1, 3, 5)]
    except (ValueError, TypeError, IndexError):
        return bg
    return "#" + "".join(f"{round(b_ + (f_ - b_) * amount):02x}" for f_, b_ in zip(f, b))


def add_scrollbar(text, after=False):
    """A scrollbar you can grab, beside a Text box that's already packed (the mouse wheel still works)."""
    sb = ttk.Scrollbar(text.master, orient="vertical", command=text.yview)
    text.configure(yscrollcommand=sb.set)
    if after:                       # the text sits in a row of other widgets: put the bar right after it
        sb.pack(side="left", fill="y", after=text)
    else:
        sb.pack(side="right", fill="y", before=text)
    return sb


def key_cap(parent, text):
    """A keyboard key drawn as a small raised cap."""
    return tk.Label(parent, text=text, bg=FIELD, fg=TITLE_COL, font=(F, 9, "bold"), padx=px(6), pady=0,
                    highlightthickness=1, highlightbackground=BRONZE, bd=0)


def style_text(widget, mono=False):
    """Classic Tk Text/Listbox in the same palette."""
    opts = dict(bg=FIELD, fg=TEXT, selectbackground=BRONZE, selectforeground="#fff3d6",
                highlightthickness=1, highlightbackground=BRONZE_DIM, highlightcolor=BRONZE,
                relief="flat", font=(MONO, 9) if mono else (F, 10))
    if isinstance(widget, tk.Text):
        opts["insertbackground"] = GOLD
    for k, v in opts.items():          # set one by one so an unsupported option can't crash start-up
        try:
            widget.configure(**{k: v})
        except tk.TclError:
            pass


class QuickMenu:
    """Ctrl+Shift+E: a small clickable menu at the mouse. Clicking never sends anything to the game, and
    the menu doesn't take focus, so the game keeps your keyboard."""

    ITEMS = [("coach", "What do I do now?", "your next steps, best first"),
             ("plan", "Build Plan", "the next steps from your guide"),
             ("lookup", "Look it up", "this area, quest items, how things work"),
             ("gems", "My skill's supports", "best supports for your main skill"),
             ("craftguide", "Crafting & selling", "spot it, craft it, price it, gamble"),
             ("prices", "Currency prices", "GGG's Currency Exchange, last hour"),
             ("castles", "Castle War", "factions, captures, your castles"),
             ("goals", "Gear goals", "what to look for next"),
             ("panel", "Full breakdown", "last item checked, in detail"),
             ("hideall", "Hide / show overlays", "clean screen for a fight"),
             ("move", "Move overlays", "drag them, open the menu again to save"),
             ("searchmenu", "Vendor search ›", "pick what to light up, then Ctrl+V in the vendor's search box"),
             ("filter", "Update loot filter", "after big gear changes"),
             ("undo", "Undo last gear change", ""),
             ("session", "This session", "levels, deaths and upgrades since you started"),
             ("cosmeticsmenu", "Cosmetics ›", "your cosmetics, the shop and your watchlist"),
             ("window", "Exile Advisor window", "settings, level, Self-check"),
             ("exitmenu", "Exit Exile Advisor", "close the tool (asks first)"),
             ("close", "Close menu", "")]

    def __init__(self, app):
        self.app = app
        self.win = None
        self.job = None

    def toggle(self):
        if self.win is not None:
            self.hide()
        else:
            self.show()

    def hide(self):
        if self.job:
            self.app.root.after_cancel(self.job)
            self.job = None
        if self.win is not None:
            self.win.destroy()
            self.win = None

    def show(self, mode="main"):
        a = self.app
        a.overlay.hide()
        self.hide()
        ow = OrnateWindow(a.root)
        w, b = ow.w, ow.body
        try:
            w.attributes("-alpha", max(0.9, overlay_alpha(a.settings)))
        except tk.TclError:
            pass
        items = list(self.ITEMS)
        if GAME != "poe2":
            items = [it for it in items if it[0] not in ("plan", "lookup")]
        if mode == "cosmetics":
            items = [("cos:owned", "My cosmetics", "your checklist: what you own and want"),
                     ("cos:shop", "Browse the shop", "opens pathofexile.com/shop in your browser"),
                     ("cos:watch", "My shop watchlist", "opens your watchlist in your browser"),
                     ("back", "‹ Back", "")]
        elif mode == "exit":
            items = [("exit:yes", "Yes, close Exile Advisor", "your gear and settings are saved"),
                     ("back", "‹ No, go back", "")]
        elif mode == "search":
            cur = a.settings.get("search_preset", "smart")
            items = []
            for key, name, sub in guide.SEARCH_PRESETS:
                text = a.search_text(key)
                if key == "custom" and not text:
                    continue
                items.append(("search:" + key, ("✔ " if key == cur else "") + name,
                              (text[:60] + "…") if len(text) > 60 else (text or sub)))
            items.append(("back", "‹ Back", ""))
        elif a.settings.get("move_mode"):
            mi = next(i for i, it in enumerate(items) if it[0] == "move")
            items[mi] = ("move", "✔ Done moving", "save overlay positions")
        elif not a.settings.get("panel_clickthrough", False):
            items = [it for it in items if it[0] != "move"]   # panels can be dragged any time: no move mode needed
        if mode == "main" and a._update_ready():
            items.insert(0, ("update", "⬆ Update to " + a._update_ready()["tag"].lstrip("vV"),
                             "downloads from GitHub, checks it, restarts"))
        if mode == "main":
            here = bosses.for_area(a.boss_cards, a.area)
            if here:
                items.insert(2, ("boss", "Boss card: " + here[0]["name"], "what to watch for in this area"))
        for act, text, sub in items:
            row = tk.Frame(b, bg=BG)
            row.pack(fill="x", padx=6, pady=1)
            t = tk.Label(row, text=text, fg=(DIM if act in ("close", "back") else WARN if act in ("exitmenu", "exit:yes") else GOLD), bg=BG,
                         font=(F, 11, "bold"), anchor="w")
            t.pack(fill="x", padx=8, pady=(3, 0))
            parts = [row, t]
            if sub:
                d = tk.Label(row, text=sub, fg=DIM, bg=BG, font=(F, 8), anchor="w")
                d.pack(fill="x", padx=8, pady=(0, 3))
                parts.append(d)

            def enter(e, ps=parts):
                for p_ in ps:
                    p_.configure(bg=HOVER)
            def leave(e, ps=parts):
                for p_ in ps:
                    p_.configure(bg=BG)
            for p_ in parts:
                p_.bind("<Enter>", enter)
                p_.bind("<Leave>", leave)
                p_.bind("<ButtonRelease-1>", lambda e, x=act: None if getattr(ow, "moved", False) else self.pick(x))
        W, H = ow.finalize({"search": "Vendor search", "cosmetics": "Cosmetics"}.get(mode, "Exile Advisor"),
                           title_color=TITLE_COL,
                           min_w=px(300), center=True)
        w.update_idletasks()
        x, y = a.root.winfo_pointerx() + 16, a.root.winfo_pointery() - 20
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        if x + W > sw:
            x = a.root.winfo_pointerx() - W - 16
        y = max(0, min(y, sh - H - 40))
        w.geometry(f"+{x}+{y}")
        ow.enable_drag(lambda x, y: None)   # drag the menu anywhere; a click (no drag) picks an item
        no_focus_steal(w)            # clicks work, but the game keeps the keyboard
        self.win = w
        self.job = a.root.after(12000, self.hide)

    def pick(self, act):
        self.hide()
        a = self.app
        if act == "close":
            return
        if act == "searchmenu":
            self.show("search")
            return
        if act == "cosmeticsmenu":
            self.show("cosmetics")
            return
        if act == "exitmenu":
            self.show("exit")                # a second click confirms, so a stray click can't close it
            return
        if act == "exit:yes":
            a.quit_app()
            return
        if act.startswith("cos:"):
            what = act[4:]
            if what == "owned":
                a.show_main()
                try:
                    a.nb.select(a.cos_tab)
                except (tk.TclError, AttributeError):
                    pass
            else:
                url = {"shop": "https://www.pathofexile.com/shop",
                       "watch": "https://www.pathofexile.com/shop/watchlist"}[what]
                webbrowser.open(url)        # the browser handles any log-in; the tool never sees it
            return
        if act == "back":
            self.show()
            return
        if act == "plan":
            a.show_plan_card()
            return
        if act == "lookup":
            a.show_lookup()
            return
        if act.startswith("search:"):
            a.settings["search_preset"] = act.split(":", 1)[1]
            a._save_settings()
            a._extra_action("search")
            if a.goals.visible:
                a.goals.toggle(a.build); a.goals.toggle(a.build)     # its search line follows your pick
            return
        if act == "goals":
            a.goals.toggle(a.build)
        elif act == "coach":
            a.show_coach()
        elif act == "gems":
            a.show_skill_card()
        elif act == "craftguide":
            a.show_craft_guide()
        elif act == "prices":
            a.show_prices()
        elif act == "castles":
            a.show_castles()
        elif act == "session":
            a.show_session()
        elif act == "update":
            a.start_update()
        elif act == "boss":
            here = bosses.for_area(a.boss_cards, a.area)
            if here:
                a.show_boss_card(here[0])
        elif act == "panel":
            a.dashboard.toggle(a.build)
        else:
            a._extra_action(act)


WELCOME_TEXT = [
    ("lead", "Made by a Path of Exile fan, for new and returning players."),
    ("p", "The early acts are forgiving. The wall comes later: a boss that suddenly flattens you, resistances "
          "that quietly fell behind, a stash full of rares you can't tell apart. That's where a lot of players "
          "put the game down."),
    ("p", "Exile Advisor is built for that moment. It shows what's holding you back and what to look for next, "
          "so you can push through the wall and enjoy everything this game has to offer."),
    ("h", "A learning aid, not an oracle"),
    ("p", "Verdicts are estimates built from the item's text and a simplified picture of your build, so Exile "
          "Advisor can be wrong, especially with unusual items, uniques and right after a game patch. When it "
          "can't score a line it says so (⚠). Use it to learn what to look for, and trust your own judgment "
          "for big decisions."),
    ("h", "How it stays within Grinding Gear Games' rules"),
    ("li", "It only reads what you copy: one clipboard read each time you press Ctrl+C on an item."),
    ("li", "It reads the game's own log file for your level, current area and deaths."),
    ("li", "It never sends key presses or clicks to the game, never reads the game's memory, and never "
           "changes game files."),
    ("li", "It isn't a keylogger: it only watches for its own hotkeys, and nothing you type is saved or sent."),
    ("li", "No accounts, no tracking, no ads. It never asks for your login. From GGG it only downloads two public "
           "feeds anyone can open (currency prices and the castle war), and Settings can turn them off."),
    ("li", "The only file it writes for the game is its own loot filter, which you choose in the game's options."),
    ("p", "It's built to follow GGG's third-party tool policy. GGG doesn't approve or endorse tools, so use it "
          "knowing that, as with any third-party tool."),
    ("small", "This product isn't affiliated with or endorsed by Grinding Gear Games in any way. Exile Advisor is a free, fan-made tool. "
              "Free to use and to show on stream; it may not be sold (see LICENSE)."),
]


class Welcome:
    """The startup welcome / About window."""

    def __init__(self, app):
        self.app = app
        w = self.win = tk.Toplevel(app.root)
        w.title("Welcome to Exile Advisor")
        w.configure(bg=BG)
        w.transient(app.root)
        tk.Label(w, text="Welcome to Exile Advisor", fg=TITLE_COL, bg=BG, font=(F, 17, "bold")).pack(
            padx=px(24), pady=(px(18), px(2)))
        ver = tk.Label(w, text=f"version {VERSION}", fg=DIM, bg=BG, font=(F, 9, "italic"))
        ver.pack()
        clicks = [0]

        def _ver_click(_e=None):
            clicks[0] += 1
            if clicks[0] == 5:
                ver.configure(text=f"version {VERSION}  ·  conceived by Apocalyptic_  ·  forged in Wraeclast",
                              fg=GOLD)
        ver.bind("<Button-1>", _ver_click)
        body = tk.Frame(w, bg=BG); body.pack(padx=px(26), pady=px(10), fill="x")
        wl = px(520)
        for kind, text in WELCOME_TEXT:
            if kind == "lead":
                tk.Label(body, text=text, fg=GOLD, bg=BG, font=(F, 12, "bold"), wraplength=wl,
                         justify="left").pack(anchor="w", pady=(0, px(4)))
            elif kind == "h":
                tk.Label(body, text=text, fg=GOLD, bg=BG, font=(F, 11, "bold"), wraplength=wl,
                         justify="left").pack(anchor="w", pady=(px(10), px(2)))
            elif kind == "li":
                tk.Label(body, text="◆  " + text, fg=TEXT, bg=BG, font=(F, 10), wraplength=wl,
                         justify="left").pack(anchor="w", padx=(px(6), 0), pady=1)
            elif kind == "small":
                tk.Label(body, text=text, fg=DIM, bg=BG, font=(F, 9, "italic"), wraplength=wl,
                         justify="left").pack(anchor="w", pady=(px(10), 0))
            else:
                tk.Label(body, text=text, fg=TEXT, bg=BG, font=(F, 10), wraplength=wl,
                         justify="left").pack(anchor="w", pady=(px(2), px(2)))
        bottom = tk.Frame(w, bg=BG); bottom.pack(fill="x", padx=px(24), pady=(px(4), px(16)))
        self.show_var = tk.BooleanVar(value=not app.settings.get("welcome_off", False))
        ttk.Checkbutton(bottom, text="Show this when Exile Advisor starts", variable=self.show_var,
                        command=self._toggle).pack(side="left")
        ttk.Button(bottom, text="Get started", command=self.close).pack(side="right")
        ttk.Button(bottom, text="How to use it", command=self._howto).pack(side="right", padx=px(8))
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.update_idletasks()
        x = app.root.winfo_rootx() + max(0, (app.root.winfo_width() - w.winfo_width()) // 2)
        y = app.root.winfo_rooty() + px(40)
        w.geometry(f"+{max(0, x)}+{max(0, y)}")
        w.lift()

    def _toggle(self):
        self.app.settings["welcome_off"] = not self.show_var.get()
        self.app._save_settings()

    def _howto(self):
        self.close()
        try:
            self.app.nb.select(len(self.app.nb.tabs()) - 1)
        except tk.TclError:
            pass

    def close(self):
        self.app.welcome = None
        self.win.destroy()


def redact_paths(text: str) -> str:
    """Swap your user folder for %USERPROFILE% so shared reports don't show your Windows user name."""
    home = os.path.expanduser("~")
    if home and len(home) > 3:
        for h in {home, home.replace("\\", "/")}:
            text = re.sub(re.escape(h), "%USERPROFILE%", text, flags=re.I)
    return text


class SelfCheck:
    """A checklist window: automatic checks plus 'press each hotkey' ticks.
    While it's open, hotkeys are only ticked off (Ctrl+C still checks items, Ctrl+Alt+C changes nothing)."""

    def __init__(self, app):
        self.app = app
        g = lambda k, d: app.settings.get(k, d).title()
        self.LIVE = [("item", f"{g('hotkey', 'ctrl+c')} on any item in the game"),
                     ("equip", "Ctrl+Alt+C on any item (only ticks here: your gear isn't changed)"),
                     ("panel", f"{g('panel_hotkey', 'ctrl+shift+space')}  (full panel)"),
                     ] + ([("goals", f"{g('goals_hotkey', '')}  (gear goals)")] if app.settings.get("goals_hotkey") else []) + \
            [(act, f"{g(k, d)}  ({label.split(' (')[0].lower()})") for k, d, label, act in EXTRA_HOTKEYS
             if app.settings.get(k, d)]
        self.seen = {}
        self.double = False
        self.win = tk.Toplevel(app.root)
        self.win.title("Exile Advisor - Self-check")
        self.win.configure(bg=BG)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        tk.Label(self.win, text="Self-check", fg=GOLD, bg=BG, font=(F, 14, "bold")).pack(pady=(10, 0))
        tk.Label(self.win, text="Leave this open, go into the game and press each key below. Each one ticks when "
                 "it reaches Exile Advisor. Also watch that the game itself doesn't do something on the same key.",
                 fg=DIM, bg=BG, font=(F, 9), wraplength=px(520), justify="left").pack(padx=14, pady=(2, 6))
        self.txt = tk.Text(self.win, width=72, height=26, wrap="word")
        style_text(self.txt)
        self.txt.pack(padx=(12, 0), pady=(0, 6), fill="both", expand=True)
        add_scrollbar(self.txt)
        for tag, col in (("ok", "#7fc46a"), ("bad", "#e06a5a"), ("wait", DIM), ("head", GOLD)):
            self.txt.tag_configure(tag, foreground=col)
        bf = tk.Frame(self.win, bg=BG); bf.pack(pady=(0, 10))
        ttk.Button(bf, text="Copy results", command=self.copy).pack(side="left", padx=6)
        ttk.Button(bf, text="Close", command=self.close).pack(side="left", padx=6)
        self.static = self.auto_checks()
        self.render()

    def auto_checks(self):
        a, out = self.app, []

        def chk(ok, good, bad):
            out.append((ok, good if ok else bad))
        chk(sys.platform == "win32", "Running on Windows", "Not running on Windows: hotkeys and overlays need Windows")
        chk(keyboard is not None and a.hotkey_handle is not None, "Hotkeys are switched on",
            "Hotkeys aren't on (the 'keyboard' package is missing or a hotkey is invalid): run 'Run Exile Advisor.bat' again")
        log = auto.find_log(a.settings.get("log_path", ""), GAME)
        chk(bool(log), f"Found the game log: {log}",
            "Couldn't find the game's Client.txt: level and area tracking are off (Settings → pick it by hand)")
        if log:
            info = auto.read_character(log)
            raw = auto.last_level_line(log)
            age = auto.log_age_minutes(log)
            chk(0 <= age < 30, f"The game wrote to this log {age:.0f} min ago",
                f"The game hasn't written to this log for {age / 60:.1f} hours: it may be using another one "
                "(Settings → pick Client.txt by hand)")
            if info:
                when = raw[:16] if raw[:4].isdigit() else ""
                chk(True, f"Level from the log: {info['name']} ({info['cls']}) level {info['level']}"
                    + (f"  (levelled up {when})" if when else ""), "")
                ov = int(a.settings.get("level_override", 0) or 0)
                if ov:
                    chk(True, f"Using the level you set: {ov} (until you level up on this PC)", "")
                else:
                    out.append((None, "Level wrong? (e.g. you played on console) → Home → Set my level…"))
            elif raw:
                chk(False, "", f"Level-up line in a format I don't know yet: {raw[-120:]}")
            else:
                chk(False, "", "No level-up lines in the log yet: level up once and it will show")
            if not a.settings.get("watch_log", True):
                out.append((None, "Following the log as you play is off (Settings): no boss cards or death hints"))
            else:
                chk(bool(a.area), f"Area from the log: {a._zone_text()}",
                    "No area in the log yet: change area once in game and press Re-check")
        chk(os.path.isdir(GAME_DIR), f"Found {GAME_SHORT}'s filter folder", f"No {GAME_SHORT} folder at {GAME_DIR}: start the game once")
        folder = GAME_DIR if os.path.isdir(GAME_DIR) else APP_DIR
        has_ns = any(lf.is_neversink_file(f) for f in (os.listdir(NS_DIR) if os.path.isdir(NS_DIR) else []))
        chk(has_ns, "NeverSink's filter is downloaded", "NeverSink isn't downloaded yet: Home → Make my loot filter")
        chk(os.path.isfile(os.path.join(folder, "ExileAdvisor.filter")), "Your loot filter is written",
            "No ExileAdvisor.filter yet: Home → Make my loot filter")
        chk(not check_art(), "Frame art (frame and skulls) loaded", "Frame art missing: unzip the whole ExileAdvisor.zip")
        n = a._gear_count()
        chk(n >= 8, f"{n} gear slots captured", f"Only {n} gear slots captured: Ctrl+C the items you're wearing")
        return out

    def pressed(self, name):
        now = time.monotonic()
        other = "equip" if name == "item" else "item" if name == "equip" else None
        if other and other in self.seen and now - self.seen[other] < 0.6:
            self.double = True
        self.seen[name] = now
        self.render()
        if name != "item":        # Ctrl+C shows its own item popup; for the rest, confirm in game
            label = dict(self.LIVE).get(name, name)
            done = sum(1 for n, _l in self.LIVE if n in self.seen)
            v = eng.Verdict("INFO", f"Self-check: {label.split('  (')[0]} works", None, [], [],
                            [f"{done} of {len(self.LIVE)} keys ticked. Keep going, then 'Copy results'."])
            self.app.overlay.show(eng.Item(name="Self-check", base="Self-check"), v)

    def lines(self):
        yield ("head", "Automatic checks")
        for ok, text in self.static:
            if ok is None:
                yield ("wait", "    " + text)
                continue
            yield ("ok" if ok else "bad", ("  ✔ " if ok else "  ✘ ") + text)
        yield ("head", "\nPress each key (in the game)")
        for name, label in self.LIVE:
            ok = name in self.seen
            yield ("ok" if ok else "wait", ("  ✔ " if ok else "  … ") + label)
        if self.double:
            yield ("bad", "  ✘ Ctrl+Alt+C also set off a normal Ctrl+C check. Please report it (Settings → Report a problem).")
        elif "equip" in self.seen:
            yield ("ok", "  ✔ Ctrl+Alt+C didn't also set off a normal check")

    def render(self):
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        for tag, line in self.lines():
            self.txt.insert("end", line + "\n", tag)
        self.txt.configure(state="disabled")

    def copy(self):
        txt = f"Exile Advisor {VERSION} self-check\n" + "\n".join(l for _t, l in self.lines())
        txt = redact_paths(txt)          # safe to paste in a public bug report: no Windows user name
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(txt)
        self.app._flash("Self-check results copied (your Windows user name is hidden): paste them into your bug report")

    def close(self):
        self.app.selfcheck = None
        self.win.destroy()


def dark_title_bar(root):
    """Windows 10/11: draw the title bar dark (and in the theme's colours on Windows 11) instead of white."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        dwm = ctypes.windll.dwmapi
        on = ctypes.c_int(1)
        for attr in (20, 19):                    # DWMWA_USE_IMMERSIVE_DARK_MODE (newer, then older builds)
            if dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(on), ctypes.sizeof(on)) == 0:
                break

        def colorref(hx):
            hx = hx.lstrip("#")
            return ctypes.c_int(int(hx[4:6], 16) << 16 | int(hx[2:4], 16) << 8 | int(hx[0:2], 16))
        cap, txt, brd = colorref(BG), colorref(GOLD), colorref(BRONZE_DIM)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap), 4)   # caption colour (Windows 11)
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(txt), 4)   # caption text
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(brd), 4)   # border
    except Exception:
        pass


def _english_only_note():
    """A warning for players on a non-English game client: vendor searches use English words."""
    lang = getattr(i18n, "last_language", "English")
    if lang == "English":
        return ""
    return (f"⚠ Vendor searches use English words, so they won't light anything up in a {lang} game client "
            "(item checks work in your language).")


def _blend(c1, c2, t):
    """Colour t of the way from c1 to c2 (both "#rrggbb")."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


class _Both:
    """Stop several animations as one."""
    def __init__(self, *parts):
        self.parts = parts

    @property
    def alive(self):
        return any(p.alive for p in self.parts)

    def stop(self):
        for p in self.parts:
            p.stop()


class Snowfall:
    """Gentle snow over a box on a canvas: small flakes of a few sizes, drifting side to side as they fall,
    the big near ones faster than the small far ones. Items are tagged 'rain' (kept across banner refreshes)."""
    TICK = 60

    def __init__(self, canvas, box, count=None, on_top="", pause_when=None):
        self.c, self.box, self.on_top, self.pause_when = canvas, box, on_top, pause_when
        self.alive, self._job, self.t = True, None, 0
        x0, y0, x1, y1 = box
        n = count or max(30, int((x1 - x0) / 9))
        self.flakes = []
        for _ in range(n):
            size = random.choice((1.2, 1.6, 1.6, 2.2, 2.2, 3.0))
            x, y = random.uniform(x0, x1), random.uniform(y0, y1)
            col = _blend("#ffffff", "#9fb4c8", 0.0 if size >= 2.2 else 0.35)
            it = canvas.create_oval(x - size, y - size, x + size, y + size, fill=col, outline="",
                                    tags=("rain", "snow"))
            self.flakes.append({"it": it, "x": x, "y": y, "s": size, "v": 0.35 + size * 0.32,
                                "ph": random.uniform(0, 6.28), "amp": random.uniform(0.2, 0.7)})
        if on_top and canvas.find_withtag(on_top):
            canvas.tag_raise(on_top)
        self._job = canvas.after(self.TICK, self._step)

    def _step(self):
        self._job = None
        if not self.alive:
            return
        c = self.c
        try:
            if not c.winfo_exists() or not c.find_withtag("snow"):
                self.alive = False
                return
            if self.pause_when and self.pause_when():
                self._job = c.after(400, self._step)
                return
            x0, y0, x1, y1 = self.box
            self.t += 1
            for f in self.flakes:
                f["y"] += f["v"]
                f["x"] += math.sin(self.t * 0.05 + f["ph"]) * f["amp"]
                if f["y"] > y1 + 4:
                    f["y"], f["x"] = y0 - 4, random.uniform(x0, x1)
                s_ = f["s"]
                c.coords(f["it"], f["x"] - s_, f["y"] - s_, f["x"] + s_, f["y"] + s_)
            if self.on_top and c.find_withtag(self.on_top):
                c.tag_raise(self.on_top)
        except tk.TclError:
            self.alive = False
            return
        self._job = c.after(self.TICK, self._step)

    def stop(self):
        self.alive = False
        if self._job:
            try:
                self.c.after_cancel(self._job)
            except (tk.TclError, ValueError):
                pass
            self._job = None


_BULBS = {}


def bulb_images():
    """The Christmas bulbs at the size in use, cut from assets/lights/bulbs@<size>.png (no Pillow needed):
    {(colour index, lit, angle index): PhotoImage}, plus 'cell' (px) and 'n' (colours). {} if missing."""
    pct = _art_pct()
    if pct in _BULBS:
        return _BULBS[pct]
    out = {}
    try:
        with open(os.path.join(ASSET_DIR, "lights", "bulbs.json"), encoding="utf-8") as f:
            meta = json.load(f)
        sheet = tk.PhotoImage(file=os.path.join(ASSET_DIR, "lights", f"bulbs@{pct}.png"))
        nc, na = len(meta["colours"]), len(meta["angles"])
        cell = sheet.width() // na
        for ci in range(nc):
            for li, lit in enumerate((True, False)):
                for ai in range(na):
                    im = tk.PhotoImage(width=cell, height=cell)
                    x, y = ai * cell, (ci * 2 + li) * cell
                    im.tk.call(im, "copy", sheet, "-from", x, y, x + cell, y + cell, "-to", 0, 0)
                    out[(ci, lit, ai)] = im
        out["cell"], out["n"], out["angles"] = cell, nc, meta["angles"]
    except (OSError, ValueError, KeyError, tk.TclError, ZeroDivisionError):
        out = {}
    _BULBS[pct] = out
    return out


class BulbString:
    """Real-looking Christmas lights: glass C9 bulbs in green sockets on a dark green cord. `cords` are
    polylines (drawn smooth, with a thin highlight so the cord looks round); `bulbs` are (x, y, angle): the
    point where the socket meets the cord and the way the bulb points (0 = up, 90 = right, in steps of 45).
    The bulbs twinkle now and then, and one is a dud with a mind of its own."""
    TICK = 600

    def __init__(self, canvas, cords, bulbs, tag="lights", dud=True, start=0):
        self.c, self.tag, self.alive, self.items, self._job = canvas, tag, True, [], None
        imgs = bulb_images()
        w = max(3, px(4))
        for pts in cords:
            if len(pts) >= 4:
                canvas.create_line(*[v + max(1, w // 2) for v in pts], fill="#000000", width=w, smooth=True,
                                   capstyle="round", stipple="gray50", tags=(tag,))        # its shadow
                canvas.create_line(*pts, fill="#14302a", width=w, smooth=True, capstyle="round", tags=(tag,))
                canvas.create_line(*[v - max(1, w // 4) for v in pts], fill="#2f5c4f", width=max(1, w // 3),
                                   smooth=True, capstyle="round", tags=(tag,))          # light along its top
        if not imgs:
            self.imgs = None
            return
        self.imgs = imgs
        cell, angles = imgs["cell"], imgs["angles"]
        k = start
        for (x, y, ang) in bulbs:
            ai = min(range(len(angles)), key=lambda i: abs(((angles[i] - ang + 180) % 360) - 180))
            a = math.radians(angles[ai])
            # the socket's end sits 0.27 of a cell behind the cell's centre, along the bulb's direction
            ox, oy = -math.sin(a) * cell * 0.27, math.cos(a) * cell * 0.27
            ci = k % imgs["n"]
            k += 1
            it = canvas.create_image(x - ox, y - oy, image=imgs[(ci, True, ai)], tags=(tag,))
            self.items.append({"it": it, "ci": ci, "ai": ai, "on": True})
        self.dud = random.choice(self.items) if (dud and len(self.items) > 6) else None
        self._job = canvas.after(self.TICK, self._tick)

    def _set(self, b, on):
        b["on"] = on
        self.c.itemconfigure(b["it"], image=self.imgs[(b["ci"], on, b["ai"])])

    def _tick(self):
        self._job = None
        if not self.alive:
            return
        try:
            if not self.c.winfo_exists() or not self.c.find_withtag(self.tag):
                self.alive = False
                return
            if self.c.winfo_ismapped():
                for b in self.items:
                    if b is self.dud:
                        continue
                    if not b["on"]:
                        self._set(b, True)
                    elif random.random() < 0.06:
                        self._set(b, False)
                if self.dud is not None:
                    self._set(self.dud, random.random() < 0.4)
        except tk.TclError:
            self.alive = False
            return
        self._job = self.c.after(random.choice((160, 300, 600, 900)) if self.dud else self.TICK, self._tick)

    def stop(self):
        self.alive = False
        if self._job:
            try:
                self.c.after_cancel(self._job)
            except (tk.TclError, ValueError):
                pass
            self._job = None


def wrap_rail(a0, a1, near, far, period, horizontal, outward, tilts=(-30, 30)):
    """A cord wound round a rail of the frame, running from a0 to a1 along it. `near`..`far` is the rail's
    depth (far = just inside its outer edge). Each turn, the cord comes out from behind the rail at the outer
    edge, where a bulb is plugged in (pointing `outward`, tilted a little one way, then the other), crosses
    the front of the rail on a slant and tucks behind its inner edge. The part behind the rail isn't drawn.
    Returns (cords, bulbs)."""
    cords, bulbs = [], []
    n = max(1, int((a1 - a0) // period))
    step = (a1 - a0) / n
    side = 1 if far > near else -1          # +1: the outer edge is further along the axis than the inner one
    depth = far - near
    for i in range(n + 1):
        s0 = a0 + i * step
        tilt = tilts[i % len(tilts)]
        bx, by = (s0, far) if horizontal else (far, s0)
        bulbs.append((bx, by, (outward + tilt) % 360))
        if i == n:
            break
        pts = [(s0 - step * 0.06, far - side * depth * 0.06),          # out from behind the outer edge ...
               (s0, far),                                               # ... past the bulb's socket ...
               (s0 + step * 0.40, near + depth * 0.48),                 # ... across the front on a slant ...
               (s0 + step * 0.78, near + side * depth * 0.06),          # ... to the inner edge ...
               (s0 + step * 0.86, near - side * depth * 0.02)]          # ... and round behind it
        coords = []
        for (u, v) in pts:
            coords += [u, v] if horizontal else [v, u]
        cords.append(coords)
    return cords, bulbs


def swag(x0, x1, y, period, sag, outward=180, tilts=(-35, 0, 35, 0)):
    """A string of lights hung in loops between hooks along y, from x0 to x1: the cord dips `sag` between
    hooks, and bulbs hang off it, mostly pointing down. Returns (cords, bulbs)."""
    n = max(1, int((x1 - x0) // period))
    step = (x1 - x0) / n
    coords, bulbs, k = [], [], 0
    for i in range(n):
        for j in range(9):
            t = j / 8
            coords += [x0 + (i + t) * step, y + sag * 4 * t * (1 - t)]
        for t in (0.25, 0.5, 0.75):
            bulbs.append((x0 + (i + t) * step, y + sag * 4 * t * (1 - t), (outward + tilts[k % len(tilts)]) % 360))
            k += 1
    return [coords], bulbs


class LightString:
    """Old-fashioned Christmas lights strung along lines on a canvas: a dark green wire that sags between
    bulbs, big coloured bulbs with a soft glow, and a slow twinkle. One bulb is a dud that flickers on its
    own schedule, because there's always one. Items carry `tag`; stop() ends the twinkle."""
    TICK = 520

    def __init__(self, canvas, runs, spacing, size, tag="lights", glow_bg=None, dud=True, start=0):
        self.c, self.tag, self.alive, self.bulbs, self._job = canvas, tag, True, [], None
        bg = glow_bg or BG
        r = max(2, size)
        k = start
        for (x0, y0, x1, y1) in runs:
            length = max(1.0, ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5)
            n = max(1, int(length // spacing))
            dx, dy = (x1 - x0) / length, (y1 - y0) / length
            nx, ny = -dy, dx                                  # bulbs hang to this side of the wire
            if ny < 0 or (ny == 0 and nx < 0):
                nx, ny = -nx, -ny
            pts = []
            for i in range(n + 1):
                t = i / n
                px_, py_ = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                pts.append((px_, py_))
            # the wire, sagging a little between bulbs
            wire = []
            for i, (ax, ay) in enumerate(pts):
                wire += [ax, ay]
                if i < len(pts) - 1:
                    bx, by = pts[i + 1]
                    wire += [(ax + bx) / 2 + nx * r * 0.9, (ay + by) / 2 + ny * r * 0.9]
            if len(wire) >= 4:
                canvas.create_line(*wire, fill="#0d2a16", width=max(1, r // 2), smooth=True, tags=(tag,))
            for (ax, ay) in pts[1:-1] if n > 1 else pts:
                col = XMAS_BULBS[k % len(XMAS_BULBS)]
                k += 1
                cx, cy = ax + nx * r * 1.3, ay + ny * r * 1.3
                halo = canvas.create_oval(cx - r * 2.3, cy - r * 2.3, cx + r * 2.3, cy + r * 2.3,
                                          fill=_blend(col, bg, 0.72), outline="", tags=(tag,))
                bulb = canvas.create_oval(cx - r * 0.75, cy - r, cx + r * 0.75, cy + r, fill=col,
                                          outline=_blend(col, "#000000", 0.45), tags=(tag,))
                shine = canvas.create_oval(cx - r * 0.35, cy - r * 0.6, cx - r * 0.05, cy - r * 0.15,
                                           fill=_blend(col, "#ffffff", 0.6), outline="", tags=(tag,))
                canvas.create_rectangle(ax + nx * r * 0.2 - r * 0.3, ay + ny * r * 0.2 - r * 0.3,
                                        ax + nx * r * 0.2 + r * 0.3, ay + ny * r * 0.2 + r * 0.3,
                                        fill="#1a3a22", outline="", tags=(tag,))       # the socket
                self.bulbs.append({"col": col, "halo": halo, "bulb": bulb, "shine": shine, "on": True,
                                   "dim": _blend(col, "#000000", 0.55), "dimhalo": _blend(col, bg, 0.93)})
        self.dud = random.choice(self.bulbs) if (dud and len(self.bulbs) > 6) else None
        self._job = canvas.after(self.TICK, self._tick)

    def _set(self, b, on):
        b["on"] = on
        c = self.c
        c.itemconfigure(b["bulb"], fill=b["col"] if on else b["dim"])
        c.itemconfigure(b["halo"], fill=_blend(b["col"], BG, 0.72) if on else b["dimhalo"])
        c.itemconfigure(b["shine"], state="normal" if on else "hidden")

    def _tick(self):
        self._job = None
        if not self.alive:
            return
        try:
            if not self.c.winfo_exists() or not self.c.find_withtag(self.tag):
                self.alive = False
                return
            if self.c.winfo_ismapped():
                for b in self.bulbs:
                    if b is self.dud:
                        continue
                    if not b["on"]:
                        self._set(b, True)
                    elif random.random() < 0.09:
                        self._set(b, False)              # a twinkle: off for one beat
                if self.dud is not None:
                    self._set(self.dud, random.random() < 0.35)
        except tk.TclError:
            self.alive = False
            return
        self._job = self.c.after(self.TICK if self.dud is None else random.choice((140, 260, 520, 900)),
                                 self._tick)

    def stop(self):
        self.alive = False
        if self._job:
            try:
                self.c.after_cancel(self._job)
            except (tk.TclError, ValueError):
                pass
            self._job = None


class MatrixRain:
    """There is no spoon. Falling code drawn on `canvas` inside `box` (x0, y0, x1, y1), in the theme's accent
    colour, until you click it. The code sits just above the item tagged `above` (the window's dark background),
    so the frame art, skulls and title plate stay in front of it."""
    KANA = "ｦｧｨｩｪｫｬｭｮｯｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ"
    PLAIN = "0123456789ABCDEFZ:.=*+-<>¦|"
    SHADES, TRAIL, TICK = 5, 18, 55

    def __init__(self, canvas, box, accent=None, above="", on_stop=None, accent2=None, click_stops=True,
                 on_top="", pause_when=None, calm=False):
        self.c, self.box, self.above, self.on_stop = canvas, box, above, on_stop
        # calm: for the short Home banner. Every other column, slower, shorter trails and gaps between
        # streams, so it reads as falling code and not a wall of characters.
        self.calm = calm
        if calm:
            self.TRAIL, self.TICK = 8, 95
        self.on_top = on_top            # items tagged this stay in front of the code (the banner's name)
        self.pause_when = pause_when    # a function: True = don't draw this tick (say, the window is hidden)
        accent = accent if (accent or "").startswith("#") and len(accent) == 7 else "#7cff3c"
        ok2 = (accent2 or "").startswith("#") and len(accent2) == 7
        have = set(tkfont.families(canvas))
        jp = next((f for f in ("MS Gothic", "Yu Gothic", "Meiryo", "Noto Sans CJK JP", "IPAGothic") if f in have), None)
        self.font = (jp or MONO, 12, "bold")
        self.chars = self.KANA + "0123456789" if jp else self.PLAIN
        self.head = _blend(accent, "#ffffff", 0.75)                       # the bright leading character
        self.shades = [_blend(accent, "#000000", i / (self.SHADES + 0.5)) for i in range(self.SHADES)]
        # a theme with two code colours (Toxic): some streams in the second one
        self.heads2 = _blend(accent2, "#ffffff", 0.75) if ok2 else self.head
        self.shades2 = [_blend(accent2, "#000000", i / (self.SHADES + 0.5)) for i in range(self.SHADES)] \
            if ok2 else self.shades
        x0, y0, x1, y1 = box
        self.h = max(50, y1 - y0)
        canvas.create_rectangle(x0, y0, x1, y1, fill="#000000", outline="", tags="rain")
        f = tkfont.Font(family=self.font[0], size=12, weight="bold")
        self.cw, self.ch = max(8, f.measure("ﾊ" if jp else "W")), max(10, f.metrics("linespace"))
        self.cols = []
        gap = 2 if calm else 1
        rows0 = self.h // self.ch
        for i in range(max(1, (x1 - x0) // (self.cw * gap))):
            two = ok2 and random.random() < 0.4
            start = -random.randint(0, rows0 * 3) if calm else -random.randint(0, rows0)
            self.cols.append({"x": x0 + i * self.cw * gap + self.cw // 2, "row": start,
                              "speed": self._speed(), "wait": 0, "items": [],
                              "head": self.heads2 if two else self.head,
                              "shades": self.shades2 if two else self.shades})
        if click_stops:
            canvas.tag_bind("rain", "<ButtonRelease-1>", lambda e: self.stop())
        self.alive = True
        self.settle()
        self._job = canvas.after(self.TICK, self._step)

    def _speed(self):
        return random.choice((2, 2, 3)) if self.calm else random.choice((1, 1, 1, 2))

    def settle(self):
        """Put the code just above the background, under the frame art (and under `on_top`)."""
        if self.above and self.c.find_withtag(self.above):
            self.c.tag_raise("rain", self.above)
        if self.on_top and self.c.find_withtag(self.on_top):
            self.c.tag_raise(self.on_top)

    def _step(self):
        self._job = None
        try:
            if not self.c.winfo_exists():
                self.alive = False
                return
            if self.pause_when and self.pause_when():
                self._job = self.c.after(400, self._step)
                return
        except tk.TclError:
            self.alive = False
            return
        y0 = self.box[1]
        rows = self.h // self.ch
        for col in self.cols:
            col["wait"] += 1
            if col["wait"] < col["speed"]:
                continue
            col["wait"] = 0
            col["row"] += 1
            items = col["items"]
            if items and items[-1]:
                self.c.itemconfigure(items[-1], fill=col["shades"][0])
            if 0 <= col["row"] < rows:
                items.append(self.c.create_text(col["x"], y0 + col["row"] * self.ch, text=random.choice(self.chars),
                                                fill=col["head"], font=self.font, anchor="n", tags="rain"))
            else:
                items.append(None)                                        # head is off the bottom
            step = max(1, self.TRAIL // self.SHADES)
            for k in range(1, self.SHADES):                               # older characters get darker
                i = len(items) - 1 - k * step
                if 0 <= i < len(items) and items[i]:
                    self.c.itemconfigure(items[i], fill=col["shades"][k])
            while len(items) > self.TRAIL:
                old = items.pop(0)
                if old:
                    self.c.delete(old)
            if random.random() < (0.03 if self.calm else 0.08) and len(items) > 2:   # a character flickers
                pick = items[random.randrange(len(items) - 1)]
                if pick:
                    self.c.itemconfigure(pick, text=random.choice(self.chars))
            if col["row"] >= rows and not any(items):                    # trail gone: start again at the top
                col.update(row=-random.randint(rows, rows * 4) if self.calm else -random.randint(0, rows // 2),
                           speed=self._speed(), items=[])
        self.settle()
        self._job = self.c.after(self.TICK, self._step)

    def stop(self):
        if not self.alive:
            return
        self.alive = False
        if self._job:
            self.c.after_cancel(self._job)
            self._job = None
        try:
            self.c.delete("rain")
        except tk.TclError:
            pass
        if self.on_stop:
            self.on_stop()


def _tile_img(src, w, h, end=False):
    """`src` repeated to fill w x h (Tk tiles a copy into a bigger area by itself). With end=True the
    copies line up with the right-hand end instead of the left, so that end joins its neighbour cleanly."""
    w, h = max(1, int(w)), max(1, int(h))
    out = tk.PhotoImage(width=w, height=h)
    sw = src.width()
    off = (-w) % sw if end else 0
    if off:
        tmp = tk.PhotoImage(width=w + off, height=h)
        tmp.tk.call(tmp, "copy", src, "-to", 0, 0, w + off, h)
        out.tk.call(out, "copy", tmp, "-from", off, 0, off + w, h, "-to", 0, 0)
    else:
        out.tk.call(out, "copy", src, "-to", 0, 0, w, h)
    return out, off


_BULBS_OFF = {}


def _bulbs_off_sheet():
    pct = _art_pct()
    if pct not in _BULBS_OFF:
        try:
            _BULBS_OFF[pct] = tk.PhotoImage(file=_art_file("bulbs_col.png"))
        except (tk.TclError, OSError):
            _BULBS_OFF[pct] = None
    return _BULBS_OFF[pct]


def draw_photo_frame(c, W, x0, y0, x1, y1, m, tags="frame"):
    """The photo frame (the Christmas one): corner and skull pieces cut from one picture, with sections of
    rail between them that repeat to fit the window. Returns (images to keep, bulbs that can twinkle)."""
    fm = frame_metrics()
    names = ("frame_tl", "frame_tr", "frame_bl", "frame_br", "crest_top", "crest_bottom",
             "edge_t", "edge_t2", "edge_b", "edge_b2", "edge_l", "edge_r")
    ims = {n: _img(f"{n}.png") for n in names}
    if not all(ims.values()):
        return None, []
    tl, tr, bl, br, ct, cb = (ims[n] for n in names[:6])
    L0, T0, R1, B1 = x0 - m, y0 - m, x1 + m, y1 + m
    mid = W // 2
    cta, cba = fm["crest_top"], fm["crest_bottom"]
    places = {                                         # piece -> top-left corner on the canvas
        "frame_tl": (L0, T0), "frame_tr": (R1 - tr.width(), T0),
        "frame_bl": (L0, B1 - bl.height()), "frame_br": (R1 - br.width(), B1 - br.height()),
        "crest_top": (mid - cta["anchor_x"], y0 - cta["anchor_y"]),
        "crest_bottom": (mid - cba["anchor_x"], y1 - cba["anchor_y"]),
    }
    covers = [(x, y, x + ims[n].width(), y + ims[n].height()) for n, (x, y) in places.items()]
    et, et2, eb, eb2, el, er = (ims[n] for n in names[6:])
    runs = [  # name, x, y, w, h, line up with the far end
        ("edge_t", L0 + tl.width(), T0, mid - L0 - tl.width(), et.height(), False),
        ("edge_t2", mid, T0, R1 - tr.width() - mid, et2.height(), True),
        ("edge_b", L0 + bl.width(), B1 - eb.height(), mid - L0 - bl.width(), eb.height(), False),
        ("edge_b2", mid, B1 - eb2.height(), R1 - br.width() - mid, eb2.height(), True),
        ("edge_l", L0, T0 + tl.height(), el.width(), B1 - bl.height() - T0 - tl.height() + px(12), False),
        ("edge_r", R1 - er.width(), T0 + tr.height(), er.width(), B1 - br.height() - T0 - tr.height() + px(12), False),
    ]
    keep, lights = [], []
    bulbs = _FRAME_META.get("bulbs", {}).get(str(_art_pct()), {})

    def hidden(bx, by, bw, bh):
        return any(bx < c1 and bx + bw > c0 and by < d1 and by + bh > d0 for c0, d0, c1, d1 in covers)
    for name, x, y, w, h, end in runs:
        if w <= 0 or h <= 0:
            continue
        src = ims[name]
        img, off = _tile_img(src, w, h, end and name in ("edge_t2", "edge_b2"))
        keep.append(img)
        c.create_image(x, y, image=img, anchor="nw", tags=tags)
        horiz = name in ("edge_t", "edge_t2", "edge_b", "edge_b2")
        P = src.width() if horiz else src.height()
        span = w if horiz else h
        for bx, by, bw, bh, sx in bulbs.get(name, []):
            k = 0
            while True:
                pos = (bx if horiz else by) - off + k * P
                k += 1
                if pos + (bw if horiz else bh) > span:
                    break
                if pos < 0:
                    continue
                gx, gy = (x + pos, y + by) if horiz else (x + bx, y + pos)
                if not hidden(gx, gy, bw, bh):
                    lights.append((gx, gy, bw, bh, sx))
    for n, (x, y) in places.items():
        c.create_image(x, y, image=ims[n], anchor="nw", tags=tags)
        for bx, by, bw, bh, sx in bulbs.get(n, []):
            lights.append((x + bx, y + by, bw, bh, sx))
    # mix the colours up: the picture repeats, but its bulbs don't all keep their colour. Each bulb gets a
    # colour of its own, never the same as the one before it, laid over it from the sheet of colours.
    sheet, rh = _bulbs_off_sheet(), _FRAME_META.get("bulb_row", {}).get(str(_art_pct()), 0)
    ncol = len(_FRAME_META.get("colours", []))
    if sheet and rh and ncol:
        rnd, last = random.Random(), -1
        for gx, gy, bw, bh, sx in lights:
            ci = rnd.choice([i for i in range(ncol) if i != last])
            last = ci
            im = tk.PhotoImage(width=bw, height=bh)
            try:
                im.tk.call(im, "copy", sheet, "-from", sx, ci * rh, sx + bw, ci * rh + bh, "-to", 0, 0)
            except tk.TclError:
                continue
            keep.append(im)
            c.create_image(gx, gy, image=im, anchor="nw", tags=tags)
    return keep, lights


class PhotoTwinkle:
    """Makes the bulbs in the photo frame twinkle: now and then a few dim for a moment (their unlit picture
    is laid over them), and one dud keeps flickering."""
    TICK = 650

    def __init__(self, c, lights, tag="frame"):
        self.c, self.alive, self._job = c, True, None
        sheet = _bulbs_off_sheet()
        self.items, self._imgs = [], []
        if not sheet or not lights:
            self.alive = False
            return
        off = len(_FRAME_META.get("colours", [])) * _FRAME_META.get("bulb_row", {}).get(str(_art_pct()), 0)
        for x, y, w, h, sx in lights:
            im = tk.PhotoImage(width=w, height=h)
            try:
                im.tk.call(im, "copy", sheet, "-from", sx, off, sx + w, off + h, "-to", 0, 0)
            except tk.TclError:
                continue
            self._imgs.append(im)
            self.items.append(c.create_image(x, y, image=im, anchor="nw", state="hidden", tags=(tag, "twinkle")))
        rnd = random.Random(len(self.items))
        self.dud = rnd.randrange(len(self.items)) if self.items else -1
        self.off = {}
        self._rnd = rnd
        self._job = c.after(self.TICK, self._tick)

    def _tick(self):
        self._job = None
        if not self.alive:
            return
        try:
            r = self._rnd
            for i in list(self.off):
                self.off[i] -= 1
                if self.off[i] <= 0:
                    del self.off[i]
                    self.c.itemconfigure(self.items[i], state="hidden")
            if r.random() < 0.55 and len(self.off) < 3:
                i = r.randrange(len(self.items))
                if i != self.dud and i not in self.off:
                    self.off[i] = r.randint(1, 3)
                    self.c.itemconfigure(self.items[i], state="normal")
            if self.dud >= 0:
                self.c.itemconfigure(self.items[self.dud], state="normal" if r.random() < 0.45 else "hidden")
            self._job = self.c.after(self.TICK, self._tick)
        except tk.TclError:
            self.alive = False

    def stop(self):
        self.alive = False
        if self._job:
            try:
                self.c.after_cancel(self._job)
            except (tk.TclError, ValueError):
                pass
            self._job = None


def photo_frame():
    frame_metrics()
    return bool(_FRAME_META.get("tile"))


class MainFrame:
    """The main window wrapped in the same frame art as the overlays: corners, edges, the skull crests and
    the title plate, redrawn to fit whenever the window is resized. Widgets go in .inner."""

    def __init__(self, root, title="EXILE ADVISOR", frameless=False, on_close=None, on_min=None, on_resized=None):
        self.root = root
        self.title, self.sub, self.status = title, "", ""
        self.frameless = frameless
        self.on_close, self.on_min, self.on_resized = on_close, on_min, on_resized
        self.c = tk.Canvas(root, bg=KEY if frameless else BG, highlightthickness=0, bd=0)
        self.c.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.c, bg=BG)
        self.win = self.c.create_window(0, 0, window=self.inner, anchor="nw")
        self._keep, self._job = [], None
        self._title_bottom = 0
        self.c.bind("<Configure>", lambda e: self._later())
        if frameless:
            self._drag = {}
            self.c.bind("<ButtonPress-1>", self._press)
            self.c.bind("<B1-Motion>", self._motion)
            self.c.bind("<ButtonRelease-1>", lambda e: self._drag.clear())

    # ---- frameless window: drag by the title plate, buttons in the plate, resize grip in the corner
    def _press(self, e):
        cur = self.c.find_withtag("current")
        tags = self.c.gettags(cur[0]) if cur else ()
        if "btn_close" in tags or "btn_min" in tags:
            return
        if "grip" in tags:
            self._drag = {"mode": "size", "x": e.x_root, "y": e.y_root,
                          "w": self.root.winfo_width(), "h": self.root.winfo_height()}
        elif e.y <= self._title_bottom:
            self._drag = {"mode": "move", "dx": e.x_root - self.root.winfo_x(), "dy": e.y_root - self.root.winfo_y()}

    def _motion(self, e):
        d = self._drag
        if d.get("mode") == "move":
            self.root.geometry(f"+{e.x_root - d['dx']}+{e.y_root - d['dy']}")
        elif d.get("mode") == "size":
            w = max(px(700), d["w"] + e.x_root - d["x"])
            h = max(px(450), d["h"] + e.y_root - d["y"])
            self.root.geometry(f"{w}x{h}")
            if self.on_resized:
                self.on_resized()

    def _button(self, x, y, text, tag, cmd):
        t = self.c.create_text(x, y, text=text, anchor="e", fill=DIM, font=(F, 13, "bold"), tags=("frame", tag))
        self.c.tag_bind(tag, "<Enter>", lambda e: self.c.itemconfigure(tag, fill=GOLD))
        self.c.tag_bind(tag, "<Leave>", lambda e: self.c.itemconfigure(tag, fill=DIM))
        self.c.tag_bind(tag, "<ButtonRelease-1>", lambda e: cmd() if cmd else None)
        return self.c.bbox(t)

    def chrome(self):
        """(width, height) the frame adds around .inner."""
        fm = frame_metrics()
        m, L, R, T, B = fm["margin"], fm["side_l"], fm["side_r"], fm["side_t"], fm["side_b"]
        ct, cb = _img("crest_top.png"), _img("crest_bottom.png")
        top = max(m, fm["crest_top"]["anchor_y"] if ct else m)
        bot = max(m, (cb.height() - fm["crest_bottom"]["anchor_y"]) if cb else m)
        return (2 * m + L + R + px(16),
                top + T + fm.get("title_band", 0) + px(6) + self._bottom_room(fm, cb) + B + bot)

    def _bottom_room(self, fm, cb):
        dome = fm["crest_bottom"].get("dome", 0) if cb else 0
        web = fm.get("web_h", 0) if ims_ok() else 0
        return max(px(8), dome - fm["side_b"] + px(3), web + px(6))

    def set_sub(self, text):
        if text != self.sub:
            self.sub = text
            self._later()

    def set_status(self, text):
        """A short message shown in the title plate (in place of your character) until it's cleared."""
        if text != self.status:
            self.status = text
            self._later()

    def _later(self):
        if self._job:
            self.c.after_cancel(self._job)
        self._job = self.c.after(30, self._draw)

    # ---- calling card: a small bent spoon, bottom left. Hover: "There is no spoon." Click: falling code.
    def _draw_spoon(self, right, ty):
        """The bent spoon, right-aligned at `right` in the title plate. Returns its left edge."""
        c, k = self.c, SCALE * 0.72
        hot = getattr(self, "_spoon_hot", False)
        col = MAGENTA if hot else BRONZE
        x, y = right - 19 * k, ty + 13.5 * k                                # handle end; the bowl is up-right
        c.create_rectangle(x - 4 * k, y - 32 * k, x + 22 * k, y + 4 * k, fill="", outline="",
                           tags=("frame", "spoon"))                         # the area you hover and click

        def oval(cx, cy, rx, ry, deg):
            r, pts = math.radians(deg), []
            for i in range(20):
                t = 2 * math.pi * i / 20
                ex, ey = rx * math.cos(t), ry * math.sin(t)
                pts += [cx + ex * math.cos(r) - ey * math.sin(r), cy + ex * math.sin(r) + ey * math.cos(r)]
            return pts
        # handle rises at 45 degrees, then the neck bends it upright: the bent spoon
        c.create_line(x, y, x + 11 * k, y - 11 * k, x + 13.5 * k, y - 15 * k, x + 14.5 * k, y - 18 * k,
                      smooth=True, fill=col, width=max(2, round(2.4 * k)), capstyle="round",
                      tags=("frame", "spoon", "spoon_ink"))
        c.create_oval(x - 1.6 * k, y - 1.6 * k, x + 1.6 * k, y + 1.6 * k, fill=col, outline="",
                      tags=("frame", "spoon", "spoon_ink"))                 # rounded handle end
        c.create_polygon(oval(x + 15.5 * k, y - 23.5 * k, 3.8 * k, 6 * k, 8), smooth=True, fill=col, outline="",
                         tags=("frame", "spoon", "spoon_ink"))              # the bowl
        c.create_polygon(oval(x + 16 * k, y - 24.5 * k, 2 * k, 3.8 * k, 8), smooth=True,
                         fill=_blend(col, "#000000", 0.45), outline="",
                         tags=("frame", "spoon", "spoon_hollow"))           # its hollow
        if not getattr(self, "_spoon_bound", False):
            self._spoon_bound = True
            c.tag_bind("spoon", "<Enter>", lambda e: self._spoon_hover(True))
            c.tag_bind("spoon", "<Leave>", lambda e: self._spoon_hover(False))
            c.tag_bind("spoon", "<ButtonRelease-1>", lambda e: self.no_spoon())
        return x - 4 * k

    def _frame_lights(self, c, W, x0, y0, x1, y1, m, ct, cta, cb, cba):
        """Christmas: a string of real-looking bulbs wound round the frame's outer rail, between the corner
        pieces, leaving the two skulls clear. Bulbs hang off the cord where it comes round the outer edge:
        pointing up off the top, down off the bottom, and hanging down along the sides (there's no room
        outside those)."""
        fm = frame_metrics()
        corner, per = fm.get("corner", px(120)), px(46)
        gap = px(8)
        cords, bulbs = [], []

        def add(res):
            cords.extend(res[0])
            bulbs.extend(res[1])
        top_far, top_near = y0 - m + px(5), y0 + fm.get("title_y0", px(10)) - px(1)
        bot_far, bot_near = y1 + m - px(5), y1 - fm.get("side_b", px(8)) + px(1)
        lx0, lx1 = x0 - m + corner * 0.75, x1 + m - corner * 0.75
        tops = [(lx0, lx1)]
        if ct:
            c0, c1 = W // 2 - cta["anchor_x"] - gap, W // 2 - cta["anchor_x"] + ct.width() + gap
            tops = [(lx0, c0), (c1, lx1)]
        for a0, a1 in tops:
            if a1 - a0 > per:
                add(wrap_rail(a0, a1, top_near, top_far, per, True, 0))
        bots = [(lx0, lx1)]
        if cb:
            c0, c1 = W // 2 - cba["anchor_x"] - gap, W // 2 - cba["anchor_x"] + cb.width() + gap
            bots = [(lx0, c0), (c1, lx1)]
        for a0, a1 in bots:
            if a1 - a0 > per:
                add(wrap_rail(a0, a1, bot_near, bot_far, per, True, 180))
        ly0, ly1 = y0 - m + corner * 0.75, y1 + m - corner * 0.75
        if ly1 - ly0 > per:
            add(wrap_rail(ly0, ly1, x0 + fm.get("side_l", px(8)), x0 - m + px(5), per, False, 180, tilts=(0, -45)))
            add(wrap_rail(ly0, ly1, x1 - fm.get("side_r", px(8)), x1 + m - px(5), per, False, 180, tilts=(0, 45)))
        return BulbString(c, cords, bulbs, tag="frame")

    def _spoon_hover(self, on):
        """Light the spoon and show its line in the title plate, where messages go (no redraw, so no flicker)."""
        self._spoon_hot = on
        c = self.c
        c.configure(cursor="hand2" if on else "")
        col = MAGENTA if on else BRONZE
        c.itemconfigure("spoon_ink", fill=col)
        c.itemconfigure("spoon_hollow", fill=_blend(col, "#000000", 0.45))
        self._plate_text(on)

    def _plate_text(self, spoon=False):
        """The message at the right of the title plate: your character, a status line, or the spoon's line."""
        c = self.c
        c.delete("plate_msg")
        right, ty, left, msg, col, italic = getattr(self, "_plate", (0, 0, 0, "", TEXT, False))
        if spoon:
            msg, col, italic = "There is no spoon.", MAGENTA, True
        if not msg or not right:
            return
        fnt = tkfont.Font(family=F, size=10, slant="italic" if italic else "roman")
        room = right - left
        if fnt.measure(msg) > room > 40:          # too long for the plate: trim it
            while msg and fnt.measure(msg + "…") > room:
                msg = msg[:-1]
            msg = msg.rstrip() + "…"
        c.create_text(right, ty, text=msg, anchor="e", fill=col, font=fnt, tags=("frame", "plate_msg"))

    def no_spoon(self):
        rain = getattr(self, "_rain", None)
        if rain and rain.alive:
            return
        box = getattr(self, "_interior", None)
        if not box:
            return
        self.c.itemconfigure(self.win, state="hidden")                     # tabs out of the way
        rc = RAIN_COLS or (MAGENTA,)
        self._rain = MatrixRain(self.c, box, rc[0], above="body", accent2=rc[1] if len(rc) > 1 else None,
                                on_stop=lambda: self.c.itemconfigure(self.win, state="normal"))

    def _draw(self):
        self._job = None
        c = self.c
        W, H = c.winfo_width(), c.winfo_height()
        if W < 50 or H < 50:
            return
        c.delete("frame")
        fm = frame_metrics()
        m, L, R, T, B = fm["margin"], fm["side_l"], fm["side_r"], fm["side_t"], fm["side_b"]
        ct, cb = _img("crest_top.png"), _img("crest_bottom.png")
        cta, cba = fm["crest_top"], fm["crest_bottom"]
        top = max(m, cta["anchor_y"] if ct else m)
        bot = max(m, (cb.height() - cba["anchor_y"]) if cb else m)
        x0, y0, x1, y1 = m, top, W - m, H - bot
        ix0, iy0, ix1, iy1 = x0 + L, y0 + T, x1 - R, y1 - B
        c.create_rectangle(ix0, iy0, ix1, iy1, fill=BG, outline="", tags=("frame", "body"))
        ims = {k: _img(f"{k}.png") for k in ("edge_t", "edge_b", "edge_l", "edge_r",
                                               "frame_tl", "frame_tr", "frame_bl", "frame_br")}
        self._keep = []
        old_tw = getattr(self, "_twinkle", None)
        if old_tw is not None:
            old_tw.stop()
        self._twinkle = None
        photo = photo_frame()
        if photo:
            keep, lights = draw_photo_frame(c, W, x0, y0, x1, y1, m)
            self._keep = keep or []
            if lights:
                self._twinkle = PhotoTwinkle(c, lights)
            ct = cb = None                                    # the skulls are part of the picture
        elif all(ims.values()):
            sw, sh = max(1, x1 - x0), max(1, y1 - y0)
            et, eb = ims["edge_t"].zoom(sw, 1), ims["edge_b"].zoom(sw, 1)
            el, er = ims["edge_l"].zoom(1, sh), ims["edge_r"].zoom(1, sh)
            self._keep = [et, eb, el, er]
            c.create_image(x0, y0 - m, image=et, anchor="nw", tags="frame")
            c.create_image(x0, y1 + m, image=eb, anchor="sw", tags="frame")
            c.create_image(x0 - m, y0, image=el, anchor="nw", tags="frame")
            c.create_image(x1 + m, y0, image=er, anchor="ne", tags="frame")
            c.create_image(x0 - m, y0 - m, image=ims["frame_tl"], anchor="nw", tags="frame")
            c.create_image(x1 + m, y0 - m, image=ims["frame_tr"], anchor="ne", tags="frame")
            c.create_image(x0 - m, y1 + m, image=ims["frame_bl"], anchor="sw", tags="frame")
            c.create_image(x1 + m, y1 + m, image=ims["frame_br"], anchor="se", tags="frame")
        else:
            for i, col in enumerate(MOULD):
                c.create_rectangle(x0 + i, y0 + i, x1 - i - 1, y1 - i - 1, outline=col, tags="frame")
        if ct:
            c.create_image(W // 2 - cta["anchor_x"], y0 - cta["anchor_y"], image=ct, anchor="nw", tags="frame")
        if cb:
            c.create_image(W // 2 - cba["anchor_x"], y1 - cba["anchor_y"], image=cb, anchor="nw", tags="frame")
        old = getattr(self, "_lights", None)
        if old is not None:
            old.stop()
        self._lights = None
        if FESTIVE and not photo:
            self._lights = self._frame_lights(c, W, x0, y0, x1, y1, m, ct, cta, cb, cba)
        band = fm.get("title_band", 0)
        if band:                                      # title sits just inside the opening, under the bulbs
            ty, tx0, tx1 = iy0 + band // 2, ix0, ix1
        elif "title_y0" in fm:
            ty = y0 + (fm["title_y0"] + fm["title_y1"]) // 2
            tx0, tx1 = x0 + fm["title_x_l"], x1 - fm["title_x_r"]
        else:
            ty, tx0, tx1 = iy0 - T // 2, ix0, ix1
        c.create_text(tx0 + px(13), ty + 1, text=self.title, anchor="w", fill="#000000",
                      font=(F, 14, "bold"), tags="frame")
        c.create_text(tx0 + px(12), ty, text=self.title, anchor="w", fill=TITLE_COL, font=(F, 14, "bold"),
                      tags="frame")
        right = tx1 - px(12)
        if self.frameless:
            bb = self._button(right, ty, "✕", "btn_close", self.on_close)
            bb2 = self._button((bb[0] if bb else right - px(20)) - px(14), ty, "–", "btn_min", self.on_min)
            right = (bb2[0] if bb2 else right - px(50)) - px(18)
        right = self._draw_spoon(right, ty) - px(16)
        msg, col = (self.status, UP) if self.status else (self.sub, TEXT)
        self._plate = (right, ty, tx0 + px(12) + tkfont.Font(family=F, size=14, weight="bold").measure(self.title)
                       + px(30), msg, col, bool(self.status))
        self._plate_text(getattr(self, "_spoon_hot", False))
        self._title_bottom = iy0 + band
        if band:
            c.create_line(ix0 + px(10), iy0 + band - px(3), ix1 - px(10), iy0 + band - px(3),
                          fill=_blend(BRONZE, BG, 0.55), tags="frame")
        room = self._bottom_room(fm, cb)
        if self.frameless:                     # resize grip, just inside the corner web
            gx, gy = ix1 - fm.get("web_w", 0) - px(6), iy1 - px(5)
            g = px(14)
            c.create_rectangle(gx - g - px(4), gy - g - px(4), gx + px(2), gy + px(2), fill=BG, outline="",
                               tags=("frame", "grip"))              # the area you grab
            for i in range(3):                                     # three diagonal lines, like a resize corner
                d = g - i * px(5)
                c.create_line(gx - d, gy, gx, gy - d, fill=BRONZE, width=max(1, px(1.5)), tags=("frame", "grip"))
            c.tag_bind("grip", "<Enter>", lambda e: c.configure(cursor="size_nw_se"))
            c.tag_bind("grip", "<Leave>", lambda e: c.configure(cursor=""))
        self._interior = (ix0, iy0 + band, ix1, iy1)
        cx0, cy0 = ix0 + px(8), iy0 + band + px(6)
        c.coords(self.win, cx0, cy0)
        c.itemconfigure(self.win, width=max(10, ix1 - px(8) - cx0), height=max(10, iy1 - room - cy0))
        c.tag_lower("frame")
        rain = getattr(self, "_rain", None)
        if rain and rain.alive:
            if rain.box != self._interior:             # window resized: wake up
                rain.stop()
            else:
                rain.settle()


class App:
    def __init__(self, root):
        self.root = root
        root.geometry(f"{px(900)}x{px(800)}")         # refitted to the contents once they're built
        root.minsize(px(820), px(600))
        os.makedirs(APP_DIR, exist_ok=True)
        self.settings = self._load_json(SETTINGS_PATH, {"overlay_seconds": 8, "watch": True, "min_ilvl": 1,
                                                         "base_filter": "", "extra_bases": "",
                                                         "hotkey": "ctrl+c",
                                                         "panel_hotkey": "ctrl+shift+space",
                                                         "panel_alpha": 0.5, "panel_clickthrough": False,
                                                         "goals_hotkey": "", "goals_alpha": 0.6,
                                                         "equip_hotkey": "ctrl+alt+c"})
        split_game_settings(self.settings, "poe2")       # moves old single-game settings into PoE2's place
        game = choose_game(self.settings)
        if self.settings.get("theme") in th.RENAMED:
            self.settings["theme"] = th.RENAMED[self.settings["theme"]]
        if not self.settings.get("theme_reset_120"):
            # 1.20: everyone starts this version on Grim Iron, the default, with the new banner. After this
            # the theme you pick is remembered as before.
            self.settings["theme_reset_120"] = True
            self.settings["theme"] = th.DEFAULT
            self.settings["background"] = "theme"
        if not self.settings.get("bg_wheel_fixed"):
            # 1.20 test builds let the mouse wheel flip the Background picture dropdown while scrolling
            # Settings; "ruins" only existed in those builds, so put it back to the theme's own once.
            self.settings["bg_wheel_fixed"] = True
            if self.settings.get("background") == "ruins":
                self.settings["background"] = "theme"
        _tf = th.frame_of(th.all_themes(APP_DIR).get(self.settings.get("theme", th.DEFAULT), {}))
        set_game(game, _tf or ("bronze" if self.settings.get("classic_frame") else None))
        split_game_settings(self.settings, GAME)
        self.settings["last_game"] = GAME
        cur, chars = self.settings.get("current_char"), self.settings.get("characters") or {}
        if cur and cur in chars:
            global BUILD_PATH
            BUILD_PATH = os.path.join(APP_DIR, chars[cur])
        root.title(f"Exile Advisor {VERSION} - {GAME_SHORT}")
        try:
            guide.SEARCH_LIMIT = max(30, min(250, int(self.settings.get("search_limit", 50))))
        except (TypeError, ValueError):
            pass
        self.build = None
        if os.path.exists(BUILD_PATH):
            try:
                self.build = eng.load_build(BUILD_PATH)
            except Exception:
                self.build = None
        self.overlay = Overlay(root, self.settings)
        self.dashboard = Dashboard(root, self.settings)
        self.goals = GoalsPanel(root, self.settings)
        self.dashboard.save_cb = self.goals.save_cb = self._save_settings
        self.quickmenu = QuickMenu(self)
        self.card = Card(root, self.settings, self._save_settings)
        self.notice = Notice(root)
        self._started_at = time.time()
        guide.GUIDE_WEIGHTS_ON = bool(self.settings.get("guide_weights", True))
        self.sweep = owned_mod.Sweep()
        self._waiting_card = None      # an explainer held back while you were in a combat area
        self._area_noted = set()       # areas whose notes card was shown this session
        self.prices, self.prices_busy, self.prices_next_try = None, False, 0.0
        self.castles, self.castles_busy, self.castles_next_try = None, False, 0.0
        self.flags = self._load_flags() if GAME == "poe2" else []
        self.session = auto.Session()
        self.boss_cards = bosses.load(APP_DIR) if GAME == "poe2" else []     # PoE1's cards come later
        self.zone_level = None
        self.char_name = None
        self._watch_pos = None         # byte position in the log the live watcher has read up to
        self._watch_path = ""
        self._watch_ticks = 0
        self._boss_shown = {}          # area -> time a card was last shown (no repeats on every respawn)
        self._death_hinted = set()
        self.goals.copy_cb = self._copy_text
        self.goals.search_cb = self.current_search
        self.last_copy = None          # (text, time) for the copy-twice-to-equip gesture
        self.area = None               # last area seen in the game log
        self.last_check = 0.0
        self.pending_tip = None        # level milestone tip shown with the next verdict
        self.undo_stack = []           # [(slot, previous Item or None)]
        self._log_cache = (None, None, {})
        self.setup_until = (time.monotonic() + SETUP_MINUTES * 60) if self._gear_count() < 6 else 0
        self.settings["move_mode"] = False
        if self.settings.get("ui_version", 1) < 3:
            self.settings["overlay_alpha"] = 0.5
            self.settings.pop("pos_panel", None)
            self.settings.pop("pos_goals", None)
            self.settings["ui_version"] = 3
            self._save_settings()
        if self.settings.get("ui_version", 1) < 4:
            # older versions asked for a profile by hand; switch everyone to automatic detection
            if self.build and self.build.profile is not None:
                self.build.profile["auto"] = True
                self.settings["weights_locked"] = False
                guide.recompute_weights(self.build)
                eng.save_build(self.build, BUILD_PATH)
            self.settings["ui_version"] = 4
            self._save_settings()
        if self.settings.get("ui_version", 1) < 5:
            if float(self.settings.get("overlay_alpha", 0.5)) <= 0.5:
                self.settings["overlay_alpha"] = 0.7     # 50% read too light over bright areas
            self.settings["ui_version"] = 5
            self._save_settings()
        if self.settings.get("ui_version", 1) < 6:
            # PoE2 reacts to G, H and M even with Ctrl+Shift held (skills, challenges, store): move those keys
            for key, old, new in (("goals_hotkey", "ctrl+shift+g", ""),
                                  ("hideall_hotkey", "ctrl+shift+h", "ctrl+shift+f7"),
                                  ("move_hotkey", "ctrl+shift+m", "ctrl+shift+f8")):
                if self.settings.get(key, old) == old:
                    self.settings[key] = new
            self.settings["ui_version"] = 6
            self._save_settings()
        if self.settings.get("ui_version", 1) < 8:
            self.settings["panel_clickthrough"] = False     # panels can be dragged any time now
        if self.settings.get("ui_version", 1) < 7:
            # PoE2 also reacts to F-keys (F8 = screenshot): these now live in the Ctrl+Shift+E quick menu
            for key, olds in (("goals_hotkey", ("ctrl+shift+g", "ctrl+shift+f6")),
                              ("hideall_hotkey", ("ctrl+shift+h", "ctrl+shift+f7")),
                              ("move_hotkey", ("ctrl+shift+m", "ctrl+shift+f8"))):
                if self.settings.get(key, olds[0]) in olds:
                    self.settings[key] = ""
            self.settings["ui_version"] = 7
            self._save_settings()
        if self.settings.get("ui_version", 1) < 8:
            self.settings["ui_version"] = 8
            self._save_settings()
        if self.settings.get("ui_version", 1) < 9:
            # the darker PoE2 look becomes the default; a theme someone picked on purpose stays
            if self.settings.get("theme", "Exile Magenta") == "Exile Magenta":
                self.settings["theme"] = "Grim Iron"
            self.settings["ui_version"] = 9
            self._save_settings()
        self.presses = queue.Queue()
        self.hotkey_handle = None
        self.panel_handle = None
        self.goals_handle = None
        self.equip_handle = None
        self.extra_handles = []
        self.last_press = 0.0
        self._apply_theme_setting()
        if "ui_size" not in self.settings:
            # small screens (e.g. 1366x768 laptops) start a little smaller so Gear Goals fits
            logical_h = self.root.winfo_screenheight() / max(BASE_SCALE, 1.0)
            self.settings["ui_size"] = 100 if logical_h >= 900 else 85
        set_ui_size(self.root, self.settings.get("ui_size", 100))
        self._ui()
        if self.build:
            self._dedupe_slots()
            self._update_from_log()      # one read at start-up so Home shows your level straight away
            guide.recompute_weights(self.build) if not self.settings.get("weights_locked") else None
        self._refresh_build_view()
        self._fit_window()
        if self._frameless():
            self.root.after(100, self._keep_on_taskbar)
        else:
            dark_title_bar(self.root)
        self._set_main_alpha(save=False)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_button)
        self._listen_for_second_copy()
        self._arm_hotkey()
        self._drain()
        self.root.after(800, self._check_art)
        self.session_unknown = 0
        self.selfcheck = None
        self._tidy_filter_folder()
        self.welcome = None
        if not self.settings.get("welcome_off", False):
            self.root.after(600, self._open_welcome)
        self._auto_backup()
        self.root.after(6000, self._patch_check)
        self.root.after(2500, self._watch_log)
        self.root.after(15000, self._update_check)
        self.root.after(8000, self._prices)          # last hour's prices, if the GGG feeds are on (PoE2)

    # ---- live log watching: area, area level, deaths (only new lines, every few seconds)
    WATCH_MS = 3000

    def _watch_log(self):
        try:
            if self.settings.get("watch_log", True):
                self._watch_ticks += 1
                if self._watch_ticks % 20 == 0 and self._other_game_started():
                    return
                if not self._watch_path or self._watch_ticks % 20 == 0:   # re-find the log about once a minute
                    path = auto.find_log(self.settings.get("log_path", ""), GAME)
                    if path != self._watch_path:
                        self._watch_path, self._watch_pos = path, None
                        if path:
                            area, lvl = auto.current_zone(path)
                            self.zone_level = lvl
                            if area:
                                self.area = None
                                self._enter_area(area, quiet=True)
                if self._watch_path:
                    events, self._watch_pos = auto.read_events(self._watch_path, self._watch_pos)
                    self._on_log_events(events)
        except Exception:
            pass                       # a log hiccup must never stop the tool
        self.root.after(self.WATCH_MS, self._watch_log)

    def _on_log_events(self, events):
        for ev in events:
            kind = ev[0]
            if kind == "area_level":
                self.zone_level = ev[1]
            elif kind == "area":
                self._enter_area(ev[1])
            elif kind == "level":
                self._seen_character(ev[1], ev[2])
                self.char_name = ev[1]
                self.session.on_level(ev[3])
                self._plan_level_check(ev[3])
            elif kind == "death":
                if self.char_name and ev[1] != self.char_name:
                    continue           # a party member, not you
                n = self.session.on_death(self.area)
                if n >= 3 and self.area not in self._death_hinted and self.settings.get("death_hints", True):
                    self._death_hinted.add(self.area)
                    self.card.show("A tough spot", [
                        (f"{n} deaths in {self.area}.", WARN, True),
                        ("Check Gear Goals: missing resistances or low life are the usual cause.", TEXT),
                        ("It's fine to go back a zone, pick up a few upgrades and a level or two, then return.", TEXT),
                        ("Boss fights: watch for its big attacks, dodge (Space), then punish.", DIM)], secs=16)

    def _enter_area(self, area, quiet=False):
        if area == self.area:
            return
        if self.area is not None:
            self.dashboard.best.clear()          # new area: fresh vendor / drop sweep
        self.area = area
        self.session.on_area(area)
        self._draw_banner()
        self.goals.zone_text = self._zone_text()
        self.goals.refresh(self.build)
        if self.sweep.on and not auto.is_safe_area(area):
            self._flash("Stash sweep paused while you're out of town")
        if not quiet and auto.is_safe_area(area) and self._waiting_card:
            held, self._waiting_card = self._waiting_card, None
            self.root.after(1500, lambda: self.card.show(*held[:3], secs=None, link=held[3]))
        if not quiet and GAME == "poe2" and self.settings.get("look_it_up", True):
            mk = lookup.mechanic_for_area(area)
            if mk and area not in self._area_noted:
                self._area_noted.add(area)
                self.show_mechanic(mk)
            elif lookup.bonuses_left(area, self._bonuses_done()) and area not in self._area_noted:
                self._area_noted.add(area)
                n = lookup.bonuses_left(area, self._bonuses_done())
                self.explain(area, colour_lines(lookup.area_lines(area, self._bonuses_done())), sub="worth doing here",
                             link=("Where each one is (opens your browser)", lookup.SRC_PERMANENT[1]),
                             note=f"{area}: {n} permanent bonus{'es' if n > 1 else ''} here")
                self._refresh_plan_view()
        if quiet or not self.settings.get("boss_cards", True):
            return
        cards = bosses.for_area(self.boss_cards, area)
        last = self._boss_shown.get(area, 0)
        if cards and time.time() - last > 15 * 60:
            self._boss_shown[area] = time.time()
            self.show_boss_card(cards[0])

    def _plan_level_check(self, new):
        """You levelled up: if your Build Plan changes at this level (next stage, guide switch, a new step),
        say so in a slim fading note (never a card: you're probably mid-fight). Click it for the plan."""
        try:
            new = int(new)
        except (TypeError, ValueError):
            return
        old = getattr(self, "_plan_level_seen", None)
        self._plan_level_seen = new
        if old is None or new <= old or GAME != "poe2" or not self.settings.get("level_toasts", True) \
                or self.build is None or not getattr(self.build, "plan", None):
            return
        try:
            news = plan_mod.level_news(self.build.plan, self.build, owned_mod.ensure(self.build), old, new)
        except Exception:
            return
        if news:
            more = f"  (+{len(news) - 1} more)" if len(news) > 1 else ""
            self.notice.show(news[0] + more, on_click=lambda: self._open_tab("plan_tab"), secs=8)
            self._refresh_plan_view()

    def _bonuses_done(self):
        """Permanent bonuses you've ticked on Look it up, kept per character."""
        if not self.build:
            return []
        return plan_mod.ensure(self.build).setdefault("bonuses", [])

    def _toggle_bonus(self, key):
        self._ensure_build()
        done = self._bonuses_done()
        if key in done:
            done.remove(key)
        else:
            done.append(key)
        eng.save_build(self.build, BUILD_PATH)

    def in_combat(self):
        """Out in a combat area (by the game log). Unknown or no log = treated as town."""
        return not auto.is_safe_area(self.area)

    def explain(self, title, lines, sub="", link=None, note=None):
        """An explainer card that stays until clicked, but only in town or your hideout. In a combat area you
        get a slim fading notice instead; the card opens when you click it or when you're next in town."""
        if self.in_combat():
            self._waiting_card = (title, lines, sub, link)
            self.notice.show(note or title, on_click=lambda: self.card.show(title, lines, sub=sub, secs=None,
                                                                             link=link))
            return
        self.card.show(title, lines, sub=sub, secs=None, link=link)

    def show_mechanic(self, key):
        m = lookup.MECHANICS[key]
        src = m["sources"][0] if m.get("sources") else None
        self.explain(m["title"], colour_lines(lookup.mechanic_lines(key)), sub="how this works",
                     link=(f"Read more: {src[0]}", src[1]) if src else None, note=f"{m['title']}: how it works")

    def _zone_text(self):
        if not self.area:
            return ""
        return self.area + (f"  ·  area level {self.zone_level}" if self.zone_level else "")

    def show_boss_card(self, c):
        lines = []
        ready = coach.boss_readiness(self.build, c) if self.build and self.build.slots else []
        if ready:
            for ok, t in ready:
                lines.append((("✔ " if ok else "⚠ ") + t, UP if ok else WARN, not ok))
            lines.append("---")
        for w_ in c["watch"]:
            lines.append(("◆ " + w_, TEXT))
        if c["bring"]:
            lines.append("---")
            lines.append(("Bring: " + ", ".join(c["bring"]), GOLD, True))
        sub = f"Act {c['act']} boss" if c.get("act") else "Boss"
        self.card.show(c["name"], lines, sub=sub, secs=max(14, int(self.settings.get("overlay_seconds", 8)) + 6),
                       link=("Full fight on the wiki", bosses.wiki_url(c)))

    def _here_card(self):
        here = bosses.for_area(self.boss_cards, self.area)
        return here[0] if here else None

    def show_coach(self):
        """'What do I do now?': your next steps, best first."""
        card = self._here_card()
        steps = coach.coach_steps(self.build, card)
        lines = []
        if card:
            lines.append((f"Next boss: {card['name']}", GOLD, True))
            for ok, t in coach.boss_readiness(self.build, card):
                lines.append((("✔ " if ok else "⚠ ") + t, UP if ok else WARN))
            lines.append("---")
            steps = [s_ for s_ in steps if not s_[1].startswith("Your weapon is from")]   # already said above
        if not steps:
            lines.append(("Nothing urgent: you're in good shape. Keep checking vendors as you level.", UP))
        for i, (kind, t) in enumerate(steps, 1):
            lines.append((f"{i}. {t}", WARN if kind == "fix" else TEXT, kind == "fix" and i == 1))
        lines.append("---")
        lines.append(("Unspent passive points and spare Spirit: type them on My gear → Advanced.", DIM))
        self.card.show("What to do next", lines, sub=self.char_name or "", secs=30)

    def _refresh_session_card(self, again=True):
        """Home's 'This session' line, kept up to date every 30 seconds and after each check."""
        try:
            self.sess_text.set("   ·   ".join(self.session.summary()))
        except Exception:
            pass
        if again:
            self.root.after(30000, self._refresh_session_card)

    def show_session(self):
        lines = [(t, GOLD if i == 0 else TEXT, i == 0) for i, t in enumerate(self.session.summary())]
        self.card.show("This session", lines, sub=self.char_name or "", secs=20)

    def _check_art(self):
        probs = check_art()
        if probs:
            self._flash("Frame art missing - skulls won't show. See the message box.")
            messagebox.showwarning("Exile Advisor - frame art",
                                   "The overlay frames will work, but without the frame and skull art:\n\n"
                                   + "\n".join(probs) +
                                   "\n\nFix: unzip the WHOLE ExileAdvisor.zip (right-click → Extract All) "
                                   "so the 'assets' folder is next to exile_advisor.py.")

    # ---------------- persistence
    @staticmethod
    def _load_json(path, default):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            default.update(d)
        except Exception:
            pass
        return default

    def _save_settings(self):
        keep_game_settings(self.settings, GAME)
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, indent=2)

    # ---------------- UI
    def _ui(self):
        apply_main_theme(self.root)
        self._apply_frame_mode()
        self.shell = MainFrame(self.root, title=f"EXILE ADVISOR · {GAME_SHORT.upper()}", frameless=self._frameless(), on_close=self._on_close_button,
                               on_min=self._minimize, on_resized=lambda: setattr(self, "_user_sized", True))
        host = self.shell.inner
        nb = ttk.Notebook(host)
        self.nb = nb
        stf = self._scroll_tab(nb, 10)          # Settings: hotkeys, opacity, positions
        ttk.Label(stf, text="You don't need to change anything here. It's for tweaking hotkeys and how the "
                            "overlays look.", style="Dim.TLabel").pack(anchor="w", pady=(0, 8))
        top = ttk.Frame(stf, padding=6)
        top.pack(fill="x")
        self.status = tk.StringVar(value="")
        self.watch_var = tk.BooleanVar(value=self.settings.get("watch", True))
        ttk.Checkbutton(top, text="Overlay ON", variable=self.watch_var,
                        command=self._toggle_watch).pack(side="left")
        ttk.Label(top, text="   Hotkey:").pack(side="left")
        self.hotkey_var = tk.StringVar(value=self.settings.get("hotkey", "ctrl+c"))
        ttk.Entry(top, textvariable=self.hotkey_var, width=14).pack(side="left", padx=2)
        ttk.Button(top, text="Set", command=self._set_hotkey).pack(side="left")
        ttk.Button(top, text="Test with clipboard item", command=self._test_clipboard).pack(side="right")
        top2 = ttk.Frame(stf, padding=(6, 0))
        top2.pack(fill="x")
        ttk.Label(top2, text="Full panel hotkey:").pack(side="left")
        self.panel_hk_var = tk.StringVar(value=self.settings.get("panel_hotkey", "ctrl+shift+space"))
        ttk.Entry(top2, textvariable=self.panel_hk_var, width=18).pack(side="left", padx=2)
        ttk.Button(top2, text="Set", command=self._set_hotkey).pack(side="left")
        ttk.Label(top2, text="   Overlay opacity:").pack(side="left")
        self.alpha_var = tk.DoubleVar(value=overlay_alpha(self.settings))
        ttk.Scale(top2, from_=0.3, to=1.0, variable=self.alpha_var, length=110,
                  command=lambda _=None: self._save_panel_opts()).pack(side="left")
        self.ct_var = tk.BooleanVar(value=self.settings.get("panel_clickthrough", False))
        ttk.Checkbutton(top2, text="Clicks pass through panels (then drag them with Move overlays)", variable=self.ct_var,
                        command=self._save_panel_opts).pack(side="left", padx=8)
        ttk.Button(top2, text="Show/hide panel", command=lambda: self.dashboard.toggle(self.build)).pack(side="right")
        top3 = ttk.Frame(stf, padding=(6, 4))
        top3.pack(fill="x")
        ttk.Label(top3, text="Gear goals hotkey:").pack(side="left")
        self.goals_hk_var = tk.StringVar(value=self.settings.get("goals_hotkey", ""))
        ttk.Entry(top3, textvariable=self.goals_hk_var, width=18).pack(side="left", padx=2)
        ttk.Button(top3, text="Set", command=self._set_hotkey).pack(side="left")
        top4 = ttk.LabelFrame(stf, text=" More hotkeys (they only control Exile Advisor, never the game) ", padding=6)
        top4.pack(fill="x", pady=(8, 0))
        self.extra_hk_vars = {}
        for i, (key, default, label, _act) in enumerate(EXTRA_HOTKEYS):
            ttk.Label(top4, text=label).grid(row=i, column=0, sticky="w", pady=2)
            var = tk.StringVar(value=self.settings.get(key, default))
            ttk.Entry(top4, textvariable=var, width=18).grid(row=i, column=1, sticky="w", padx=6)
            self.extra_hk_vars[key] = var
        ttk.Button(top4, text="Save hotkeys", command=self._set_hotkey).grid(row=len(EXTRA_HOTKEYS), column=1,
                                                                            sticky="w", padx=6, pady=(4, 0))
        ttk.Button(top3, text="Show/hide gear goals", command=lambda: self.goals.toggle(self.build)).pack(side="right")
        self.move_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(top3, text="Move overlays (drag by the frame)", variable=self.move_var,
                        command=self._toggle_move).pack(side="right", padx=10)
        # messages show in the title plate, so nothing below moves when they come and go
        def _status_changed(*_):
            try:
                self.shell.set_status(self.status.get().strip())
            except (tk.TclError, AttributeError):
                pass
        self.status.trace_add("write", _status_changed)

        nb.pack(fill="both", expand=True, padx=2, pady=(0, 2))
        nb.bind("<<NotebookTabChanged>>", lambda e: self._fit_window(follow_tab=True))
        self.root.after(0, _status_changed)

        # --- Home tab: everything a new player needs, nothing to fill in
        sh = self._scroll_tab(nb, 14)
        nb.add(sh._host, text="★ Home")
        self.update_bar = ttk.Frame(sh)
        self.update_text = tk.StringVar()
        ttk.Label(self.update_bar, textvariable=self.update_text, style="Gold.TLabel").pack(side="left")
        ttk.Button(self.update_bar, text="Update now…", command=self.start_update).pack(side="left", padx=10)
        ttk.Button(self.update_bar, text="What's new",
                   command=lambda: webbrowser.open((self._update_ready() or {}).get("url") or upd.RELEASES_PAGE)
                   ).pack(side="left")
        # banner picture (Settings → Background): the example art, your own picture, or none
        self.banner = tk.Canvas(sh, height=px(150), bg=BG, highlightthickness=1, highlightbackground=BRONZE_DIM, bd=0)
        self.banner.bind("<Configure>", lambda e: self._draw_banner())
        self.banner.bind("<Map>", lambda e: self._draw_banner())       # first show (Configure can come before it)
        if self._bg_pick() != "none":
            self.banner.pack(fill="x", pady=(0, px(10)))
        # cards: your character (with ✔/⚠ marks) and the keys, then what to do next
        cards = ttk.Frame(sh)
        cards.pack(fill="x")
        self.home_first = cards
        cc = self._card(cards, "Your character")
        cc.pack(side="left", fill="both", expand=True, padx=(0, px(10)))
        self.home_rows = []
        for _ in range(4):
            r = tk.Frame(cc.body, bg=BG2); r.pack(fill="x", pady=2)
            mk = tk.Label(r, text="", bg=BG2, fg=DIM, font=(F, 11, "bold"), width=2, anchor="w")
            mk.pack(side="left", anchor="n")
            tv = tk.StringVar()
            tk.Label(r, textvariable=tv, bg=BG2, fg=TEXT, font=(F, 10), justify="left", anchor="w",
                     wraplength=px(560)).pack(side="left", fill="x")
            self.home_rows.append((mk, tv))
        kc = self._card(cards, "Quick keys")
        kc.pack(side="left", fill="both")
        for keys, what in (("Ctrl C", "check any item"), ("Ctrl Alt C", "I put this on"),
                           ("Ctrl Shift E", "quick menu at your mouse"), ("Ctrl Shift Space", "full breakdown"),
                           ("Ctrl Shift V", "copy vendor search")):
            r = tk.Frame(kc.body, bg=BG2); r.pack(fill="x", pady=2)
            for i, k in enumerate(keys.split()):
                if i:
                    tk.Label(r, text="+", bg=BG2, fg=DIM, font=(F, 9)).pack(side="left")
                key_cap(r, k).pack(side="left")
            tk.Label(r, text="  " + what, bg=BG2, fg=TEXT, font=(F, 10)).pack(side="left")
        tk.Label(kc.body, text="change any key in Settings", bg=BG2, fg=FAINT, font=(F, 8, "italic")
                 ).pack(anchor="w", pady=(4, 0))
        self.next_card = self._card(sh, "Next up: what to upgrade")
        self.next_card.pack(fill="x", pady=(px(10), 0))
        self.sess_card = self._card(sh, "This session")
        self.sess_card.pack(fill="x", pady=(px(10), 0))
        self.sess_text = tk.StringVar()
        tk.Label(self.sess_card.body, textvariable=self.sess_text, bg=BG2, fg=TEXT, font=(F, 10), justify="left",
                 anchor="w", wraplength=px(820)).pack(anchor="w")
        self.root.after(1000, self._refresh_session_card)
        hb = ttk.Frame(sh); hb.pack(fill="x", pady=10)
        ttk.Button(hb, text="Make my loot filter", command=self._one_click_filter).pack(side="left")
        ttk.Button(hb, text="All next steps", command=self.show_coach).pack(side="left", padx=(8, 0))
        ttk.Button(hb, text="Show gear goals", command=lambda: self.goals.toggle(self.build)).pack(side="left", padx=8)
        ttk.Button(hb, text="Find game log…", command=self._pick_log).pack(side="left")
        ttk.Button(hb, text="Set my level…", command=self._set_level).pack(side="left", padx=8)
        ttk.Button(hb, text="Correct my build ▸", command=self._toggle_override).pack(side="right")
        orow_ = ttk.Frame(sh); orow_.pack(fill="x", pady=(0, 6))
        ttk.Label(orow_, text="Overlays:", style="Gold.TLabel").pack(side="left")
        self.move_btn = ttk.Button(orow_, text="Move overlays", command=self._home_move)
        self.move_btn.pack(side="left", padx=8)
        ttk.Label(orow_, text="      This window:", style="Gold.TLabel").pack(side="left")
        ttk.Label(orow_, text="  see-through").pack(side="left")
        self.main_alpha_var = tk.DoubleVar(value=float(self.settings.get("main_alpha", 1.0)))
        # a classic slider: drag it smoothly, or click beside the knob to nudge it a little.
        # Left = see-through, right = solid, the same way round as the overlay slider.
        tk.Scale(orow_, from_=0.6, to=1.0, resolution=0.01, orient="horizontal", showvalue=0,
                 variable=self.main_alpha_var, length=px(200), sliderlength=px(22), width=px(12),
                 bg=BG3, troughcolor=FIELD, activebackground=HOVER, highlightthickness=0, bd=1,
                 relief="flat", command=lambda _=None: self._set_main_alpha()).pack(side="left", padx=6)
        ttk.Label(orow_, text="solid").pack(side="left")

        # Optional override, hidden unless asked for
        self.override_frame = ttk.LabelFrame(sh, text=" Only if I guessed wrong ", padding=8)
        prof = (self.build.profile if self.build else {}) or {}
        grid = ttk.Frame(self.override_frame); grid.pack(fill="x")
        self.p_cls = tk.StringVar(value=prof.get("cls", ""))
        self.p_style = tk.StringVar(value=prof.get("style", ""))
        self.p_elem = tk.StringVar(value=prof.get("element", ""))
        self.p_def = tk.StringVar(value=prof.get("defence", "Auto (from my gear)"))
        rows = [("Class", self.p_cls, guide.CLASSES, None),
                ("How you deal damage", self.p_style, list(guide.STYLES), guide.STYLES),
                ("Main element", self.p_elem, guide.ELEMENTS, None),
                ("How you stay alive", self.p_def, list(guide.DEFENCES), guide.DEFENCES)]
        for i, (lab, var, vals, hints) in enumerate(rows):
            ttk.Label(grid, text=lab).grid(row=i, column=0, sticky="w", pady=3)
            cb = ttk.Combobox(grid, textvariable=var, values=vals, state="readonly", width=24)
            cb.grid(row=i, column=1, sticky="w", padx=8)
            hint = ttk.Label(grid, text="", style="Dim.TLabel")
            hint.grid(row=i, column=2, sticky="w")
            if hints:
                cb.bind("<<ComboboxSelected>>", lambda e, v=var, h=hint, hs=hints: h.configure(text=hs.get(v.get(), "")))
        orow = ttk.Frame(self.override_frame); orow.pack(fill="x", pady=(8, 0))
        ttk.Button(orow, text="Save my correction", command=self._save_profile).pack(side="left")
        ttk.Button(orow, text="Go back to automatic", command=self._auto_profile).pack(side="left", padx=8)

        # --- My gear tab: the gear list first; everything else tucked under Advanced
        bt = self._scroll_tab(nb, 8)
        nb.add(bt._host, text="My gear")
        crow = ttk.Frame(bt); crow.pack(fill="x", pady=(0, 6))
        ttk.Label(crow, text="Character:").pack(side="left")
        self.char_var = tk.StringVar()
        self.char_cb = ttk.Combobox(crow, textvariable=self.char_var, state="readonly", width=30)
        self.char_cb.pack(side="left", padx=6)
        self.char_cb.bind("<<ComboboxSelected>>", lambda e: (
            self.char_var.get() in (self.settings.get("characters") or {})
            and self.char_var.get() != self.settings.get("current_char")
            and self._switch_character(self.char_var.get())))
        ttk.Label(crow, text="Each character keeps its own gear, skills and stats. Switches by itself when the "
                             "game log shows you on another character.", style="Dim.TLabel").pack(side="left")
        self._chars_refresh()
        ck = ttk.LabelFrame(bt, text=" Gear checklist ", padding=6)
        ck.pack(fill="x", pady=(0, 6))
        self.check_text = tk.StringVar()
        ttk.Label(ck, textvariable=self.check_text, wraplength=px(860), justify="left").pack(anchor="w")
        cr = ttk.Frame(ck); cr.pack(fill="x", pady=(4, 0))
        self.setup_text = tk.StringVar()
        ttk.Label(cr, textvariable=self.setup_text, style="Dim.TLabel").pack(side="left")
        self.setup_btn = ttk.Button(cr, text="Start setup", command=self._toggle_setup)
        self.setup_btn.pack(side="left", padx=8)
        ttk.Button(cr, text="How to import from Path of Building", command=self._pob_how).pack(side="right")
        ttk.Button(cr, text="Import from Path of Building (paste)", command=self._pob_import).pack(side="right", padx=6)
        self.root.after(1000, self._refresh_checklist)
        grow = ttk.Frame(bt); grow.pack(fill="x")
        ttk.Label(grow, text="What you're wearing", style="Gold.TLabel").pack(side="left")
        ttk.Button(grow, text="Remove selected", command=self._remove_slot).pack(side="right")
        self.move_btn = ttk.Button(grow, text="Move weapon to set…", command=self._move_weapon_menu)
        self.move_btn.pack(side="right", padx=(6, 0))
        ttk.Button(grow, text="Undo last gear change", command=self._undo_gear).pack(side="right", padx=6)
        ttk.Label(bt, text="✓ = up to date.   ⟳ = saved by an older version: Ctrl+C it once in game to refresh.   "
                           "Weapon sets: switch to set II or III in game and Ctrl+Alt+C that weapon.",
                  style="Dim.TLabel").pack(anchor="w", pady=(2, 4))
        self.slots_list = tk.Listbox(bt, height=14)
        style_text(self.slots_list, mono=True)
        self.slots_list.pack(fill="both", expand=True)
        ttk.Button(bt, text="Advanced ▸", command=self._toggle_advanced).pack(anchor="e", pady=8)

        adv = self.adv_frame = ttk.Frame(bt)
        # Manual capture
        cap = ttk.LabelFrame(adv, text=" Capture gear manually ", padding=6)
        cap.pack(fill="x")
        ttk.Label(cap, text="Not needed normally: Start setup (Gear checklist) fills empty slots, and Ctrl+Alt+C saves an item "
                            "as worn. Start/Stop force-saves every item you copy.",
                  justify="left", style="Dim.TLabel", wraplength=px(820)).pack(anchor="w")
        crow = ttk.Frame(cap); crow.pack(fill="x", pady=4)
        self.capture_var = tk.BooleanVar(value=False)
        self.capture_btn = ttk.Button(crow, text="▶ Start capturing gear", command=self._toggle_capture)
        self.capture_btn.pack(side="left")
        self.preset = tk.StringVar(value="Auto (from my gear)")
        ttk.Button(crow, text="Clear all gear", command=self._clear_gear).pack(side="right")

        # Character sheet numbers
        st = ttk.LabelFrame(adv, text=" Character sheet numbers (only for exact resistance-cap warnings) ", padding=6)
        st.pack(fill="x", pady=6)
        self.stat_vars = {}
        ps = self.build.player_stats if self.build else {}
        def val(pob, over=None):
            v = ps.get(pob)
            if v is None:
                return ""
            return f"{v + ps.get(over, 0):g}" if over else f"{v:g}"
        lvl_entered = self.build and (self.build.profile or {}).get("level_source") == "entered"
        fields = [("Level", "level", str(self.build.level) if lvl_entered else ""),
                  ("Fire res %", "fire_res", val("FireResist", "FireResistOverCap")),
                  ("Cold res %", "cold_res", val("ColdResist", "ColdResistOverCap")),
                  ("Lightning res %", "lightning_res", val("LightningResist", "LightningResistOverCap")),
                  ("Chaos res %", "chaos_res", val("ChaosResist")),
                  ("Str", "str", val("Str")), ("Dex", "dex", val("Dex")), ("Int", "int", val("Int"))]
        for i, (lab, key, v) in enumerate(fields):
            ttk.Label(st, text=lab).grid(row=0, column=i, padx=4, sticky="w")
            var = tk.StringVar(value=v)
            ttk.Entry(st, textvariable=var, width=8).grid(row=1, column=i, padx=4, sticky="w")
            self.stat_vars[key] = var
        extra = [("Unspent passive points", "unspent", val("UnspentPoints")),
                 ("Spare Spirit (top of Skills)", "spirit", val("SpareSpirit")),
                 ("Support capacity, e.g. 4/7 3/5 1/6", "capacity",
                  " ".join(f"{u}/{t}" for u, t in gems.capacity(self.build).values()) if self.build else "")]
        for i, (lab, key, v) in enumerate(extra):
            ttk.Label(st, text=lab).grid(row=2, column=i * 2, columnspan=2, padx=4, pady=(6, 0), sticky="w")
            var = tk.StringVar(value=v)
            ttk.Entry(st, textvariable=var, width=14 if key == "capacity" else 8).grid(
                row=3, column=i * 2, columnspan=2 if key == "capacity" else 1, padx=4, sticky="w")
            self.stat_vars[key] = var
        ttk.Label(st, text="These power 'What do I do now?' (Ctrl+Shift+E) and the Skills & Builds tab. "
                           "Capacity is Str Dex Int, as shown at the top of the game's Skills panel (G).",
                  style="Dim.TLabel", wraplength=px(420)).grid(row=3, column=6, columnspan=4, sticky="w")
        ttk.Button(st, text="Save stats", command=self._save_stats).grid(row=1, column=len(fields), padx=8)

        # PoB import, kept for guide builds
        pob = ttk.LabelFrame(adv, text=" Compare against a guide build's PoB code instead ", padding=6)
        pob.pack(fill="x")
        prow = ttk.Frame(pob); prow.pack(fill="x")
        self.code_txt = tk.Text(prow, height=2, wrap="char", width=70)
        style_text(self.code_txt, mono=True)
        self.code_txt.pack(side="left", fill="x", expand=True)
        ttk.Button(prow, text="Load code", command=self._load_build).pack(side="left", padx=4)

        wrow = ttk.Frame(adv)
        wrow.pack(fill="x", pady=(8, 2))
        ttk.Label(wrow, text="Stat priorities (worked out for you; 0 = ignore, 2 = top priority):").pack(side="left")
        ttk.Button(wrow, text="Save weights", command=self._save_weights).pack(side="right")
        ttk.Button(wrow, text="Auto weights", command=self._auto_weights).pack(side="right", padx=4)
        wf = ttk.Frame(adv)
        wf.pack(fill="both", expand=True)
        self.weights_txt = tk.Text(wf, height=8)
        style_text(self.weights_txt, mono=True)
        self.weights_txt.pack(side="left", fill="both", expand=True)

        # --- Loot filter tab
        ft = self._scroll_tab(nb, 10)
        nb.add(ft._host, text="Loot filter")
        ttk.Label(ft, text="Your build's loot filter", style="Gold.TLabel").pack(anchor="w")
        ttk.Label(ft, text="NeverSink's filter (the most popular one) as the base, with your build's gear lit up on top. "
                           "One button does it all.", style="Dim.TLabel").pack(anchor="w", pady=(0, 8))
        fr = ttk.Frame(ft); fr.pack(fill="x")
        self.f_base = tk.StringVar(value=self.settings.get("f_base", "NeverSink (recommended)"))
        self.f_strict = tk.StringVar(value=self.settings.get("f_strict", "Auto (by my level)"))
        self.f_style = tk.StringVar(value=self.settings.get("f_style", "Default"))
        self.f_theme = tk.StringVar(value=self.settings.get("f_theme", "Exile Magenta"))
        if self.f_base.get() == "My own filter file" and self.settings.get("base_filter"):
            self.f_base.set("Your filter: " + os.path.splitext(os.path.basename(self.settings["base_filter"]))[0])
        rows = [("Base filter", self.f_base, self._base_filter_choices()),
                ("NeverSink strictness", self.f_strict, list(lf.STRICT_LABELS)),
                ("NeverSink colour style", self.f_style, lf.STYLES),
                ("Your build's highlight colours", self.f_theme, list(lf.THEMES))]
        for i, (lab, var, vals) in enumerate(rows):
            ttk.Label(fr, text=lab).grid(row=i, column=0, sticky="w", pady=3)
            cb = ttk.Combobox(fr, textvariable=var, values=vals, state="readonly", width=26)
            cb.grid(row=i, column=1, sticky="w", padx=8)
            cb.bind("<<ComboboxSelected>>", lambda e: self._filter_opts_changed())
        self.base_filter = tk.StringVar(value=self.settings.get("base_filter", ""))
        ttk.Button(fr, text="Pick a filter file…", command=self._pick_filter).grid(row=0, column=2, sticky="w")
        ttk.Label(ft, text="Prefer another filter, like Cyberion's or Pecham's (both on the PoE forums)? Download it into "
                           f"your {GAME_SHORT} folder ({GAME_DIR}), then pick it as the Base filter: "
                           "Exile Advisor adds your build's highlights on top of it. Your own custom filters work the same way.",
                  style="Dim.TLabel", wraplength=px(840), justify="left").pack(anchor="w", pady=(6, 0))
        self.strict_hint = ttk.Label(fr, text="", style="Dim.TLabel")
        self.strict_hint.grid(row=1, column=2, sticky="w")
        # theme preview: how your build's drops will look on the ground
        self.theme_prev = tk.Canvas(ft, height=px(64), bg="#1a1712", highlightthickness=1,
                                    highlightbackground=BRONZE_DIM)
        self.theme_prev.pack(fill="x", pady=8)
        opts = ttk.Frame(ft); opts.pack(fill="x")
        self.f_sounds = tk.BooleanVar(value=self.settings.get("f_sounds", True))
        self.f_hide = tk.BooleanVar(value=self.settings.get("f_hide", True))
        self.unid_var = tk.BooleanVar(value=self.settings.get("use_unid_tier", True))
        self.f_plan = tk.BooleanVar(value=self.settings.get("f_plan", True))
        rows = [("Play sounds for my build's drops", self.f_sounds),
                ("Hide white/blue gear my build can't use (rares and uniques always show)", self.f_hide),
                ("Extra-loud chase tier for top-tier rares on my bases", self.unid_var)]
        if GAME == "poe2":
            rows.append(("Highlight what my Build Plan needs (its uniques, bases and uncut gem levels)", self.f_plan))
        for txt, var in rows:
            ttk.Checkbutton(opts, text=txt, variable=var, command=self._filter_opts_changed).pack(anchor="w")
        br = ttk.Frame(ft); br.pack(fill="x", pady=10)
        ttk.Button(br, text="Write my loot filter", command=self._one_click_filter).pack(side="left")
        ttk.Button(br, text="Download / update NeverSink", command=lambda: self._download_neversink(True)).pack(
            side="left", padx=8)
        self.ns_status = ttk.Label(br, text="", style="Dim.TLabel")
        self.ns_status.pack(side="left", padx=8)
        ttk.Label(ft, text="In game: Options → Game → Item Filter → pick 'ExileAdvisor'. It rewrites itself when "
                           "you change gear; re-pick it in the menu to load the newest version.",
                  style="Dim.TLabel", wraplength=px(840), justify="left").pack(anchor="w")
        ttk.Label(ft, text="Game filters can't change the font itself, only size, colours, beams, map icons and sounds.",
                  style="Dim.TLabel").pack(anchor="w", pady=(2, 0))

        ttk.Separator(ft).pack(fill="x", pady=10)
        ttk.Label(ft, text="Vendor / stash search (paste into the search box to highlight your stats):").pack(anchor="w")
        self.vendor_var = tk.StringVar()
        vr = ttk.Frame(ft); vr.pack(fill="x", pady=4)
        ttk.Entry(vr, textvariable=self.vendor_var, width=80).pack(side="left")
        ttk.Button(vr, text="Copy", command=self._copy_vendor).pack(side="left", padx=4)
        pr = ttk.Frame(ft); pr.pack(fill="x", pady=2)
        ttk.Label(pr, text="Search for:").pack(side="left")
        names = [n for _k, n, _s in guide.SEARCH_PRESETS]
        cur = dict((k, n) for k, n, _ in guide.SEARCH_PRESETS).get(self.settings.get("search_preset", "smart"), "Smart")
        self.preset_var = tk.StringVar(value=cur)
        cb = ttk.Combobox(pr, textvariable=self.preset_var, values=names, state="readonly", width=16)
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self._preset_changed())
        ttk.Label(pr, text="   My own search:").pack(side="left")
        self.custom_search_var = tk.StringVar(value=self.settings.get("custom_search", ""))
        ce = ttk.Entry(pr, textvariable=self.custom_search_var, width=34)
        ce.pack(side="left", padx=4)
        ce.bind("<FocusOut>", lambda e: self._preset_changed())
        ce.bind("<Return>", lambda e: self._preset_changed())
        lr = ttk.Frame(ft); lr.pack(fill="x", pady=(2, 0))
        ttk.Label(lr, text="The game's search box holds").pack(side="left")
        self.search_limit_var = tk.IntVar(value=int(self.settings.get("search_limit", 50)))
        sl = ttk.Spinbox(lr, from_=30, to=250, increment=10, width=5, textvariable=self.search_limit_var,
                         command=self._search_limit_changed)
        sl.pack(side="left", padx=4)
        sl.bind("<FocusOut>", lambda e: self._search_limit_changed())
        ttk.Label(lr, text="characters (50 today; raise it if a patch allows more and the search fits more goals)",
                  style="Dim.TLabel").pack(side="left")
        ttk.Label(ft, text='Own search tip: short pieces of item text joined with | for "or", e.g.  "m li|movem|'
                           'cold r"  (life, movement speed, cold res).', style="Dim.TLabel").pack(anchor="w")
        self.root.after(200, self._filter_opts_changed)

        self._build_skills_tab(nb)
        if GAME == "poe2":
            self._build_plan_tab(nb)
            self._build_owned_tab(self.plan_nb)
            self._build_lookup_tab(nb)
            self._build_trade_tab(nb)
            self._build_castle_tab(nb)
        self._build_cosmetics_tab(nb)

        # --- Build basics tab
        bb = self._scroll_tab(nb, 8)
        nb.add(bb._host, text="Tips")
        self.basics_txt = tk.Text(bb, wrap="word", height=20)
        style_text(self.basics_txt)
        self.basics_txt.configure(padx=12, pady=10)
        self.basics_txt.tag_configure("h", foreground=GOLD, font=(F, 12, "bold"), spacing1=10, spacing3=4)
        self.basics_txt.tag_configure("b", foreground=TEXT, font=(F, 10), lmargin1=12, lmargin2=26, spacing3=3)
        self.basics_txt.tag_configure("title", foreground=TITLE_COL, font=(F, 15, "bold"), spacing1=6, spacing3=2)
        self.basics_txt.tag_configure("dim", foreground=DIM, font=(F, 9, "italic"), lmargin1=12, spacing3=2)
        self.basics_txt.pack(fill="both", expand=True)
        add_scrollbar(self.basics_txt)

        ttk.Separator(stf).pack(fill="x", pady=10)
        ex = ttk.Frame(stf, padding=6); ex.pack(fill="x")
        ttk.Label(ex, text="Popup stays for").pack(side="left")
        self.popup_secs = tk.StringVar(value=str(self.settings.get("overlay_seconds", 8)))
        sp = ttk.Spinbox(ex, from_=3, to=30, textvariable=self.popup_secs, width=4, command=self._save_popup_secs)
        sp.pack(side="left", padx=4)
        sp.bind("<FocusOut>", lambda e: self._save_popup_secs())
        ttk.Label(ex, text="seconds").pack(side="left")
        ex2 = ttk.Frame(stf, padding=6); ex2.pack(fill="x")
        self.startup_var = tk.BooleanVar(value=os.path.exists(self._startup_path()) if sys.platform == "win32" else False)
        ttk.Checkbutton(ex2, text="Start Exile Advisor with Windows", variable=self.startup_var,
                        command=self._toggle_startup).pack(side="left")
        ttk.Button(ex2, text="Put a shortcut on my desktop", command=self._desktop_shortcut).pack(side="left", padx=10)
        self.twice_var = tk.BooleanVar(value=self.settings.get("copy_twice_equip", False))
        ttk.Checkbutton(ex2, text="Ctrl+C twice on an upgrade = I put it on", variable=self.twice_var,
                        command=lambda: (self.settings.__setitem__("copy_twice_equip", self.twice_var.get()),
                                         self._save_settings())).pack(side="left", padx=10)
        gr = ttk.Frame(stf, padding=6); gr.pack(fill="x")
        ttk.Label(gr, text="Game:").pack(side="left")
        game_names = {"auto": "Auto (the one I'm playing)", "poe2": "Path of Exile 2", "poe1": "Path of Exile 1"}
        self.game_var = tk.StringVar(value=game_names.get(self.settings.get("game", "auto"), game_names["auto"]))
        gcb = ttk.Combobox(gr, textvariable=self.game_var, values=list(game_names.values()), state="readonly", width=26)
        gcb.pack(side="left", padx=6)
        gcb.bind("<<ComboboxSelected>>", lambda e: self._set_game(
            next(k for k, v in game_names.items() if v == self.game_var.get())))
        ttk.Label(gr, text=f"now: {GAME_NAME}. Each game keeps its own gear and filter.",
                  foreground=DIM).pack(side="left", padx=6)
        self.classic_var = tk.BooleanVar(value=self.settings.get("classic_frame", False))
        ttk.Checkbutton(gr, text="Classic bronze frame", variable=self.classic_var,
                        command=lambda: (self.settings.__setitem__("classic_frame", self.classic_var.get()),
                                         self._save_settings(), self._restart())).pack(side="right")
        cf = ttk.Frame(stf, padding=6); cf.pack(fill="x")
        self.craft_var = tk.BooleanVar(value=self.settings.get("craft_alerts", True))
        ttk.Checkbutton(cf, text="Flag items worth crafting or selling" + (" (PoE2)" if GAME == "poe2" else
                        ": price-check uniques"), variable=self.craft_var,
                        command=lambda: (self.settings.__setitem__("craft_alerts", self.craft_var.get()),
                                         self._save_settings())).pack(side="left")
        self.ssf_var = tk.BooleanVar(value=self.settings.get("ssf", False))
        ttk.Checkbutton(cf, text="I play SSF (no trading)", variable=self.ssf_var,
                        command=lambda: (self.settings.__setitem__("ssf", self.ssf_var.get()),
                                         self._save_settings())).pack(side="left", padx=12)
        ttk.Label(cf, text="Trade league:").pack(side="left")
        self.league_var = tk.StringVar(value=self._trade_league())
        le = ttk.Entry(cf, textvariable=self.league_var, width=24)
        le.pack(side="left", padx=4)
        le.bind("<FocusOut>", lambda e: (self.settings.__setitem__("trade_league", self.league_var.get().strip()),
                                         self._save_settings()))
        bgf = ttk.Frame(stf, padding=6); bgf.pack(fill="x")
        ttk.Label(bgf, text="Background picture (Home banner):").pack(side="left")
        self.bg_var = tk.StringVar(value=BG_CHOICES.get(self.settings.get("background", "theme"), BG_CHOICES["theme"]))
        bcb = ttk.Combobox(bgf, textvariable=self.bg_var, values=list(BG_CHOICES.values()), state="readonly", width=46)
        bcb.pack(side="left", padx=4)
        bcb.bind("<<ComboboxSelected>>", lambda e: self._set_background(
            next(k for k, v in BG_CHOICES.items() if v == self.bg_var.get())))
        ttk.Label(bgf, text="Your own picture stays on your PC (a GGG wallpaper is fine for personal use; it isn't "
                            "shipped with the tool).", foreground=DIM).pack(side="left", padx=6)
        vf = ttk.Frame(stf, padding=6); vf.pack(fill="x")
        ttk.Label(vf, text="Value alerts:").pack(side="left")
        self.strict_var = tk.StringVar(value=self.settings.get("value_strictness", "Normal"))
        scb = ttk.Combobox(vf, textvariable=self.strict_var, values=list(craft.STRICTNESS), state="readonly", width=9)
        scb.pack(side="left", padx=4)
        scb.bind("<<ComboboxSelected>>", lambda e: (self.settings.__setitem__("value_strictness", self.strict_var.get()),
                                                     self._save_settings()))
        ttk.Label(vf, text="(Generous shows more items worth a price check, Strict only the best)",
                  foreground=DIM).pack(side="left", padx=(0, 12))
        self.chime_var = tk.BooleanVar(value=self.settings.get("value_chime", False))
        ttk.Checkbutton(vf, text="Chime on a valuable find", variable=self.chime_var,
                        command=lambda: (self.settings.__setitem__("value_chime", self.chime_var.get()),
                                         self._save_settings())).pack(side="left")
        pf = ttk.Frame(stf, padding=6); pf.pack(fill="x")
        ttk.Label(pf, text="Build Plan (PoE2):").pack(side="left")
        self.plan_opt_vars = {}
        for key, label in (("plan_hints", "“Your plan needs this” on items and gems"),
                           ("level_toasts", "A note when my plan changes as I level"),
                           ("guide_weights", "Lean item scores toward my guide's gear")):
            var = tk.BooleanVar(value=self.settings.get(key, True))
            self.plan_opt_vars[key] = var
            ttk.Checkbutton(pf, text=label, variable=var,
                            command=lambda k=key, v=var: self._set_plan_option(k, v.get())).pack(side="left", padx=4)
        gf = ttk.Frame(stf, padding=6); gf.pack(fill="x")
        self.feeds_var = tk.BooleanVar(value=self.settings.get("ggg_feeds", True))
        ttk.Checkbutton(gf, text="Prices and castle war from GGG's public feeds (PoE2)", variable=self.feeds_var,
                        command=lambda: (self.settings.__setitem__("ggg_feeds", self.feeds_var.get()),
                                         self._save_settings())).pack(side="left")
        ttk.Label(gf, text="Your account (castles):").pack(side="left", padx=(12, 0))
        self.acct_var = tk.StringVar(value=self.settings.get("castle_account", ""))
        ae = ttk.Entry(gf, textvariable=self.acct_var, width=20)
        ae.pack(side="left", padx=4)
        ae.bind("<FocusOut>", lambda e: (self.settings.__setitem__("castle_account", self.acct_var.get().strip()),
                                         self._save_settings()))
        ex4 = ttk.Frame(stf, padding=6); ex4.pack(fill="x")
        for i, (key, label) in enumerate((("watch_log", "Follow the game log as I play"),
                                          ("boss_cards", "Boss card when I enter a boss area"),
                                          ("death_hints", "A hint after 3 deaths in one area"),
                                          ("check_updates", "Tell me when a new version is out"),
                                          ("ns_auto_update", "Keep NeverSink's filter up to date"),
                                          ("x_hides", "Keep running in the background when I press ✕ (hotkeys keep "
                                                      "working; Exit is in the quick menu)"),
                                          ("frameless", "Frame art as the window border (untick: classic Windows border)"))):
            var = tk.BooleanVar(value=self.settings.get(key, key != "x_hides"))
            ttk.Checkbutton(ex4, text=label, variable=var,
                            command=lambda k=key, v=var: (self.settings.__setitem__(k, v.get()),
                                                          self._save_settings(),
                                                          k == "frameless" and self.root.after(
                                                              10, self._frame_mode_changed))).grid(
                row=i // 3, column=i % 3, sticky="w", padx=(0, 18), pady=1)
            setattr(self, key + "_var", var)
        ex3 = ttk.Frame(stf, padding=6); ex3.pack(fill="x")
        ttk.Button(ex3, text="Report a problem…", command=self._report_problem).pack(side="left")
        ttk.Button(ex3, text="Open my data folder", command=lambda: open_folder(APP_DIR)).pack(side="left", padx=8)
        ttk.Button(ex3, text="Back up my setup…", command=self._backup).pack(side="left")
        ttk.Button(ex3, text="Restore…", command=self._restore).pack(side="left", padx=8)
        ttk.Button(ex3, text="Check for updates now", command=lambda: self._update_check(force=True)).pack(side="left")
        ttk.Button(ex3, text="Reset everything…", command=self._reset_all).pack(side="right")
        self._theme_ui(stf)
        ttk.Label(stf, text=f"Exile Advisor {VERSION}", style="Dim.TLabel").pack(anchor="e", pady=(10, 0))
        nb.add(stf._host, text="Settings")

        # --- How to tab
        ht = self._scroll_tab(nb, 8)
        nb.add(ht._host, text="How to")
        help_txt = tk.Text(ht, wrap="word", height=20)
        style_text(help_txt)
        help_txt.configure(padx=10, pady=8)
        self._fill_howto(help_txt)
        help_txt.configure(state="disabled")
        hb = ttk.Frame(ht); hb.pack(fill="x", pady=(0, 6))
        ttk.Button(hb, text="Run Self-check…", command=self._open_selfcheck).pack(side="left")
        ttk.Button(hb, text="About Exile Advisor", command=self._open_welcome).pack(side="right")
        ttk.Label(hb, text="  Checks that everything works on your PC (takes a minute in game).",
                  style="Dim.TLabel").pack(side="left")
        help_txt.pack(fill="both", expand=True)
        add_scrollbar(help_txt)

    # ---------------- actions
    # ---------------- background picture
    def _bg_pick(self):
        """The banner to show: your pick in Settings, or (the default) the theme's own."""
        pick = self.settings.get("background", "theme")
        return THEME_BANNER if pick == "theme" else pick

    def _banner_source(self):
        """Path of the picture to show, or '' for none. Your own picture is a copy kept in your data folder."""
        pick = self._bg_pick()
        if pick == "none":
            return ""
        if pick == "mine":
            for n in ("background.png", "background.gif"):
                if os.path.isfile(os.path.join(APP_DIR, n)):
                    return os.path.join(APP_DIR, n)
        if pick == "ruins" and os.path.isfile(RUINS_BG):
            return RUINS_BG
        if pick == "xmas" and xmas_picture():
            return xmas_picture()
        return EXAMPLE_BG if os.path.isfile(EXAMPLE_BG) else ""

    # Christmas: lines that take turns in the banner's corner. A few nod to two holiday films: a kid with his
    # heart set on a BB gun, and a dad who covers his house in far too many lights. Our own words.
    XMAS_LINES = (
        "Merry Christmas, Exile. The Beast can wait till the 26th.",
        "Careful with that bow, kid. You'll put an eye out.",
        "Every bulb on this frame works. Well, all but one.",
        "Twenty-five thousand lights, give or take a few.",
        "It's a major upgrade! Must be from Wraeclast.",
        "No orbs in my stocking. Just a Scroll of Wisdom.",
        "Fragile. Must be a Soul Core.",
        "Peace on earth, and capped resistances.",
    )

    def _xmas_line(self, cv, x, y):
        """One of XMAS_LINES in the banner's corner; the next one comes along every 15 seconds."""
        i = getattr(self, "_xmas_i", None)
        if i is None:
            i = self._xmas_i = random.randrange(len(self.XMAS_LINES))
        cv.delete("xmas")
        text = self.XMAS_LINES[i % len(self.XMAS_LINES)]
        hf = (F, 10, "italic")
        for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1), (2, 2)):
            cv.create_text(x + dx, y + dy, text=text, anchor="se", fill="#000000", font=hf, tags=("label", "xmas"))
        cv.create_text(x, y, text=text, anchor="se", fill=TITLE_COL, font=hf, tags=("label", "xmas"))
        if not getattr(self, "_xmas_job", None):
            def nxt():
                self._xmas_job = None
                if not FESTIVE:
                    return
                self._xmas_i = (self._xmas_i or 0) + 1
                try:
                    if cv.winfo_exists() and not cv.find_withtag("hint"):
                        self._xmas_line(cv, x, y)
                    else:
                        self._xmas_job = self.root.after(15000, nxt)
                except tk.TclError:
                    pass
            self._xmas_job = self.root.after(15000, nxt)

    HINT_SECS = 30

    def _hint_showing(self):
        """True during the first HINT_SECS seconds the banner is on screen this run; then it clears itself."""
        until = getattr(self, "_hint_until", None)
        if until is None:
            self._hint_until = until = time.time() + self.HINT_SECS
            self.root.after(self.HINT_SECS * 1000 + 200, self._hint_off)
        return time.time() < until

    def _hint_off(self):
        cv = getattr(self, "banner", None)
        try:
            if cv is not None and cv.winfo_exists():
                cv.delete("hint")
                if FESTIVE:
                    self._draw_banner()
        except tk.TclError:
            pass

    def _draw_banner(self):
        cv = getattr(self, "banner", None)
        if cv is None or not cv.winfo_exists() or cv.winfo_width() <= 1:
            return
        bd = int(cv.cget("highlightthickness") or 0)
        w, h = max(1, cv.winfo_width() - 2 * bd), max(1, cv.winfo_height() - 2 * bd)
        path = self._banner_source()
        pick = self._bg_pick()
        live = pick in ("matrix", "snow", "xmas")         # animated banners: kept running across refreshes
        if live and getattr(self, "_rain_on", None) == (cv, w, h, pick):
            for it in cv.find_all():                      # keep the animation, redraw only the labels
                if "rain" not in cv.gettags(it):
                    cv.delete(it)
        else:
            cv.delete("all")
        if pick == "matrix":
            self._banner_rain(cv, bd, w, h)
            path = ""
        elif pick == "snow":
            self._banner_snow(cv, bd, w, h)
            path = ""
        elif pick == "xmas":
            self._banner_flakes(cv, bd, w, h)
        else:
            self._stop_banner_rain()
        if not path and not live:
            return
        try:
            self._banner_img = self._fit_picture(path, w, h) if path else None
        except Exception:
            self._banner_img = None
        if self._banner_img is not None:
            pic = cv.create_image(bd + w // 2, bd + h // 2, image=self._banner_img, anchor="center")
            cv.tag_lower(pic)                         # under the falling snow, if any
        # your character, bottom left, on a dark band so it reads on any picture
        b = self.build
        name = self.settings.get("current_char") or (b.name if b and self._gear_count() else "")
        line = ""
        if b and (b.char_class or self._gear_count()):
            line = f"Level {b.level} {b.char_class}".strip()
        where = self.area or ""
        x, y = bd + px(14), bd + h - px(22)
        title = name or "Exile Advisor"

        def shadowed(xx, yy, text, colour, font):
            for dx, dy in ((2, 2), (1, 1), (-1, 1), (1, -1), (-1, -1)):      # a soft dark halo reads on any picture
                cv.create_text(xx + dx, yy + dy, text=text, anchor="w", fill="#000000", font=font, tags="label")
            cv.create_text(xx, yy, text=text, anchor="w", fill=colour, font=font, tags="label")
        shadowed(x, y, title, GOLD, (F, 15, "bold"))
        # where to change the picture: small, bottom right, on its own dark backing. Shown for the first
        # 30 seconds the banner is on screen at each start, until you change the picture in Settings.
        hint_on = self.settings.get("background", "theme") == "theme" and self._hint_showing()
        if FESTIVE and not hint_on:
            self._xmas_line(cv, bd + w - px(10), bd + h - px(9))
        if hint_on:
            hint = "Change this picture: Settings → Background picture"
            hf = (F, 9, "italic")
            hw = tkfont.Font(font=hf).measure(hint)
            hx, hy = bd + w - px(10), bd + h - px(9)
            cv.create_rectangle(hx - hw - px(8), hy - px(17), hx + px(4), hy + px(2), fill="#000000", outline="",
                                stipple="gray50", tags=("label", "hint"))
            for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
                cv.create_text(hx + dx, hy + dy, text=hint, anchor="se", fill="#000000", font=hf,
                               tags=("label", "hint"))
            cv.create_text(hx, hy, text=hint, anchor="se", fill=TEXT, font=hf, tags=("label", "hint"))
        sub = "   ·   ".join(t for t in (line, where) if t)
        if sub:
            tx = x + tkfont.Font(font=(F, 15, "bold")).measure(title) + px(14)
            shadowed(tx, y + 1, sub, TEXT, (F, 10))
        cv.tag_raise("label")

    def _stop_banner_rain(self):
        r = getattr(self, "_banner_matrix", None)
        if r is not None:
            r.on_stop = None
            r.stop()
        self._banner_matrix = None
        for a in ("_banner_snowfall", "_banner_lights"):
            o = getattr(self, a, None)
            if o is not None:
                o.stop()
            setattr(self, a, None)
        self._rain_on = None

    def _banner_flakes(self, cv, bd, w, h):
        """Snow falling over a picture banner (the Christmas pictures)."""
        sf = getattr(self, "_banner_snowfall", None)
        if sf is not None and sf.alive and getattr(self, "_rain_on", None) == (cv, w, h, "xmas"):
            return
        self._stop_banner_rain()
        self._rain_on = (cv, w, h, "xmas")
        self._banner_snowfall = Snowfall(cv, (bd, bd, bd + w, bd + h), on_top="label",
                                         pause_when=lambda: self.root.state() == "withdrawn"
                                         or not cv.winfo_ismapped())

    def _banner_snow(self, cv, bd, w, h):
        """Christmas: a snowy night. Sky, a moon, snowy hills, a row of pines, one little house lit up with
        far too many lights, a string of lights along the top, and snow falling over it all."""
        sf = getattr(self, "_banner_snowfall", None)
        if sf is not None and sf.alive and getattr(self, "_rain_on", None) == (cv, w, h, "snow"):
            return
        self._stop_banner_rain()
        self._rain_on = (cv, w, h, "snow")
        x0, y0 = bd, bd
        rnd = random.Random(1225)                      # the same scene every time
        tg = ("rain", "scene")
        bands = 28                                      # night sky: deep navy down to a pine-tinted haze
        for i in range(bands):
            t = i / (bands - 1)
            cv.create_rectangle(x0, y0 + h * i / bands, x0 + w, y0 + h * (i + 1) / bands + 1, outline="",
                                fill=_blend("#050b18", "#163246", t), tags=tg)
        for _ in range(int(w / 14)):                    # stars
            sx, sy = x0 + rnd.random() * w, y0 + rnd.random() * h * 0.55
            cv.create_oval(sx, sy, sx + 1.5, sy + 1.5, fill=_blend("#ffffff", "#163246", rnd.random() * 0.6),
                           outline="", tags=tg)
        mx, my, mr = x0 + w * 0.86, y0 + h * 0.30, max(8, h * 0.13)      # the moon and its glow
        for i in range(14):                             # a soft glow: many faint rings, big to small
            k = 3.4 - i * (2.3 / 13)
            a = 0.975 - (i / 13) ** 1.6 * 0.2
            cv.create_oval(mx - mr * k, my - mr * k, mx + mr * k, my + mr * k, outline="",
                           fill=_blend("#fff6d8", _blend("#050b18", "#163246", 0.3), a), tags=tg)
        cv.create_oval(mx - mr, my - mr, mx + mr, my + mr, fill="#fff3cf", outline="", tags=tg)

        def hills(base, amp, col, n=7):
            pts = [x0, y0 + h]
            for i in range(n + 1):
                pts += [x0 + w * i / n, y0 + base - amp * rnd.random()]
            pts += [x0 + w, y0 + h]
            cv.create_polygon(*pts, smooth=True, fill=col, outline="", tags=tg)
        hills(h * 0.66, h * 0.12, "#6d8197")
        hills(h * 0.78, h * 0.10, "#a9bccd")

        def pine(px_, base, ht, col):
            wd = ht * 0.42
            for i, f in enumerate((1.0, 0.78, 0.55)):
                top = base - ht * (0.38 + 0.25 * i) - ht * 0.25
                cv.create_polygon(px_, top, px_ - wd * f, base - ht * 0.22 * i, px_ + wd * f,
                                  base - ht * 0.22 * i, fill=col, outline="", tags=tg)
                cv.create_polygon(px_, top, px_ - wd * f * 0.35, top + ht * 0.12, px_ + wd * f * 0.35,
                                  top + ht * 0.12, fill="#e8f0f6", outline="", tags=tg)        # snow on the tips
            cv.create_rectangle(px_ - ht * 0.04, base, px_ + ht * 0.04, base + ht * 0.08, fill="#1b130c",
                                outline="", tags=tg)
        hx = x0 + w * 0.64                              # the house that went overboard on lights
        hb = y0 + h * 0.86
        hw_, hh = h * 0.42, h * 0.24
        for i in range(int(w / 60)):                    # back row of pines
            tx = x0 + (i + rnd.random() * 0.6) * w / int(w / 60)
            if abs(tx - hx) < hw_ * 0.9:
                continue
            pine(tx, y0 + h * 0.80, h * (0.22 + rnd.random() * 0.12), "#163a26")
        cv.create_rectangle(x0, y0 + h * 0.86, x0 + w, y0 + h, fill="#dfe8f0", outline="", tags=tg)  # snow
        cv.create_rectangle(hx - hw_ / 2, hb - hh, hx + hw_ / 2, hb, fill="#3a2418", outline="", tags=tg)
        cv.create_polygon(hx - hw_ / 2 - hh * 0.25, hb - hh, hx, hb - hh * 1.9, hx + hw_ / 2 + hh * 0.25,
                          hb - hh, fill="#2a1a12", outline="", tags=tg)
        cv.create_polygon(hx - hw_ / 2 - hh * 0.25, hb - hh, hx, hb - hh * 1.9, hx + hw_ / 2 + hh * 0.25,
                          hb - hh, hx + hw_ / 2 + hh * 0.1, hb - hh * 1.05, hx, hb - hh * 1.75,
                          hx - hw_ / 2 - hh * 0.1, hb - hh * 1.05, fill="#eef4f8", outline="", tags=tg)  # snowy roof
        for wx in (-0.28, 0.28):
            cv.create_rectangle(hx + hw_ * wx - hh * 0.16, hb - hh * 0.72, hx + hw_ * wx + hh * 0.16,
                                hb - hh * 0.36, fill="#ffcf6b", outline="#5a3a20", tags=tg)
        cv.create_rectangle(hx - hh * 0.13, hb - hh * 0.62, hx + hh * 0.13, hb, fill="#5c1a20", outline="",
                            tags=tg)
        for i in range(int(w / 110)):                   # front row of pines
            tx = x0 + (i + 0.2 + rnd.random() * 0.6) * w / int(w / 110)
            if abs(tx - hx) < hw_ * 0.8:
                continue
            pine(tx, y0 + h * 0.93, h * (0.32 + rnd.random() * 0.14), "#0c2416")
        lr = max(2, px(3))
        roof = [(hx - hw_ / 2 - hh * 0.25, hb - hh, hx, hb - hh * 1.9), (hx, hb - hh * 1.9,
                hx + hw_ / 2 + hh * 0.25, hb - hh), (hx - hw_ / 2, hb - hh, hx - hw_ / 2, hb),
                (hx + hw_ / 2, hb - hh, hx + hw_ / 2, hb), (hx - hw_ / 2, hb - hh * 0.98, hx + hw_ / 2, hb - hh * 0.98)]
        tc, tb = swag(x0 + px(4), x0 + w - px(4), y0 + px(2), px(150), px(9))
        self._banner_lights = _Both(LightString(cv, roof, spacing=px(9), size=max(2, lr - 1), tag="rain",
                                                glow_bg="#2a1a12"),
                                    BulbString(cv, tc, tb, tag="rain", start=2))
        self._banner_snowfall = Snowfall(cv, (x0, y0, x0 + w, y0 + h), on_top="label",
                                         pause_when=lambda: self.root.state() == "withdrawn"
                                         or not cv.winfo_ismapped())

    def _banner_rain(self, cv, bd, w, h):
        """Falling code behind your character's name: the very same code as the spoon (same characters, font,
        size and fading trails), in the theme's code colours. It pauses while the window is hidden."""
        r = getattr(self, "_banner_matrix", None)
        if r is not None and r.alive and getattr(self, "_rain_on", None) == (cv, w, h, "matrix"):
            return                                   # already falling: a refresh doesn't restart it
        self._stop_banner_rain()
        self._rain_on = (cv, w, h, "matrix")
        rc = RAIN_COLS or (MAGENTA,)
        self._banner_matrix = MatrixRain(
            cv, (bd, bd, bd + w, bd + h), rc[0], accent2=rc[1] if len(rc) > 1 else None, click_stops=False, calm=True,
            on_top="label", pause_when=lambda: self.root.state() == "withdrawn" or not cv.winfo_ismapped())

    def _fit_picture(self, path, w, h):
        """The picture cropped (and, with Pillow installed, scaled) to fill w×h. Plain Tk reads PNG and GIF."""
        try:
            from PIL import Image, ImageTk
            im = Image.open(path).convert("RGB")
            sc = max(w / im.width, h / im.height)
            if abs(sc - 1) > 0.02:
                im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.LANCZOS)
            x0, y0 = (im.width - w) // 2, (im.height - h) // 2
            return ImageTk.PhotoImage(im.crop((x0, y0, x0 + w, y0 + h)))
        except ImportError:
            pass
        src = tk.PhotoImage(file=path)
        sw, sh_ = src.width(), src.height()
        k = 1                                                     # shrink big pictures by a whole factor
        while sw // (k + 1) >= w and sh_ // (k + 1) >= h * 0.97:
            k += 1
        if k > 1:
            src = src.subsample(k)
            sw, sh_ = src.width(), src.height()
        cw, ch = min(w, sw), min(h, sh_)
        x0, y0 = (sw - cw) // 2, (sh_ - ch) // 2
        out = tk.PhotoImage(width=cw, height=ch)
        out.tk.call(out, "copy", src, "-from", x0, y0, x0 + cw, y0 + ch, "-to", 0, 0)
        return out

    def _set_background(self, pick):
        if pick == "mine":
            f = filedialog.askopenfilename(title="Pick a picture for the banner",
                                           filetypes=[("Pictures", "*.png *.gif *.jpg *.jpeg *.webp"), ("All", "*.*")])
            if not f:
                self.bg_var.set(BG_CHOICES.get(self.settings.get("background", "theme"), BG_CHOICES["theme"]))
                return
            ext = os.path.splitext(f)[1].lower()
            dest = os.path.join(APP_DIR, "background.png")
            try:
                try:
                    from PIL import Image
                    Image.open(f).convert("RGB").save(dest)
                except ImportError:
                    if ext not in (".png", ".gif"):
                        messagebox.showinfo("Exile Advisor", "Without the Pillow add-on only PNG and GIF pictures "
                                            "work. Save it as PNG first, or run: py -m pip install pillow")
                        self.bg_var.set(BG_CHOICES.get(self.settings.get("background", "theme"), BG_CHOICES["theme"]))
                        return
                    import shutil
                    for n in ("background.png", "background.gif"):
                        try:
                            os.remove(os.path.join(APP_DIR, n))
                        except OSError:
                            pass
                    dest = os.path.join(APP_DIR, "background" + ext)
                    shutil.copyfile(f, dest)
            except Exception as e:
                messagebox.showerror("Exile Advisor", f"Couldn't use that picture:\n{e}")
                return
        self.settings["background"] = pick
        self._save_settings()
        if pick == "none":
            self.banner.pack_forget()
        else:
            if not self.banner.winfo_ismapped():
                self.banner.pack(fill="x", pady=(0, px(10)), before=self.home_first)
            self.root.after(50, self._draw_banner)
        self._flash("Background: " + BG_CHOICES[pick].rstrip("…"))

    def _card(self, parent, title):
        """A framed panel with a gold heading, for the Home tab. Put widgets in card.body."""
        outer = tk.Frame(parent, bg=BG2, highlightthickness=1, highlightbackground=BRONZE_DIM, bd=0)
        hdr = tk.Frame(outer, bg=BG2); hdr.pack(fill="x", padx=px(12), pady=(px(8), 0))
        tk.Label(hdr, text=title, bg=BG2, fg=GOLD, font=(F, 12, "bold")).pack(side="left")
        tk.Frame(outer, bg=BRONZE_DIM, height=1).pack(fill="x", padx=px(12), pady=(px(4), px(8)))
        outer.body = tk.Frame(outer, bg=BG2)
        outer.body.pack(fill="both", expand=True, padx=px(12), pady=(0, px(10)))
        return outer

    def _flash(self, msg, secs=6):
        """Show a message for a few seconds. A newer message is never cleared early by an older one's timer."""
        self.status.set(msg)
        self._flash_id = getattr(self, "_flash_id", 0) + 1
        mine = self._flash_id
        self.root.after(int(secs * 1000), lambda: self._flash_id == mine and self.status.set(""))

    def _toggle_watch(self):
        self.settings["watch"] = self.watch_var.get()
        self._save_settings()
        self._arm_hotkey()

    # ---- settings extras
    def _save_popup_secs(self):
        try:
            self.settings["overlay_seconds"] = max(3, min(30, int(self.popup_secs.get())))
            self._save_settings()
        except ValueError:
            pass

    @staticmethod
    def _startup_path():
        return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs",
                            "Startup", "Exile Advisor.cmd")

    @staticmethod
    def _launcher_text():
        here = os.path.dirname(os.path.abspath(__file__))
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        exe = f'"{pyw}"' if os.path.exists(pyw) else "pythonw"
        return f'@echo off\r\ncd /d "{here}"\r\nstart "" {exe} "{os.path.join(here, "exile_advisor.py")}"\r\n'

    def _toggle_startup(self):
        path = self._startup_path()
        try:
            if self.startup_var.get():
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(self._launcher_text())
                self._flash("Exile Advisor will start with Windows")
            elif os.path.exists(path):
                os.remove(path)
                self._flash("Exile Advisor won't start with Windows any more")
        except OSError as e:
            messagebox.showerror("Exile Advisor", f"Couldn't change the startup setting:\n{e}")

    def _desktop_shortcut(self):
        desk = os.path.join(os.path.expanduser("~"), "Desktop")
        if sys.platform == "win32":
            try:
                import ctypes
                buf = ctypes.create_unicode_buffer(260)
                ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)   # CSIDL_DESKTOPDIRECTORY
                desk = buf.value or desk
            except Exception:
                pass
        try:
            with open(os.path.join(desk, "Exile Advisor.cmd"), "w", encoding="utf-8") as f:
                f.write(self._launcher_text())
            messagebox.showinfo("Exile Advisor", "Shortcut added to your desktop: 'Exile Advisor'.")
        except OSError as e:
            messagebox.showerror("Exile Advisor", f"Couldn't create the shortcut:\n{e}")

    def _report_problem(self):
        messagebox.showinfo("Exile Advisor", "Opening your Exile Advisor folder.\n\nSend these with a screenshot:\n"
                            "  • error.log  (anything that went wrong)\n"
                            "  • unknown_mods.txt  (item lines I couldn't read yet)\n\n"
                            "Nothing personal is in them: just item text and error details.")
        open_folder(APP_DIR)

    # ---------------- patch-day refresh, unknown lines
    def _note_unknown(self, item):
        n = log_unknown(item.unknown)
        self.session_unknown = getattr(self, "session_unknown", 0) + n
        if self.session_unknown >= 3 and not getattr(self, "_warned_unknown", False):
            self._warned_unknown = True
            self.pending_tip = ("Some item lines are new to me (maybe a game patch), so a few verdicts may "
                                "undercount. Settings → Report a problem has the list so they can be added.")

    # ---- updates: a daily look at GitHub Releases; installing only happens when you click Update now
    def _update_check(self, force=False):
        """Once a day: is there a newer Exile Advisor on GitHub? Only says so; never downloads by itself."""
        if not self.settings.get("check_updates", True) and not force:
            return
        today = time.strftime("%Y-%m-%d")
        if self.settings.get("update_checked") == today and not force:
            self._show_update_bar()
            return
        box = {}

        def work():
            try:
                box["r"] = upd.latest_release()
            except Exception:
                box["r"] = None              # offline or no releases yet: try again tomorrow
        threading.Thread(target=work, daemon=True).start()

        def poll(tries=0):
            if "r" not in box:
                if tries < 60:
                    self.root.after(500, lambda: poll(tries + 1))
                return
            if box["r"] is None:
                if force:
                    self._flash("Couldn't reach GitHub to check for updates. Try again later.")
                return
            self.settings["update_checked"] = today
            rel = box["r"]
            if rel.get("tag") and upd.version_key(rel["tag"]) > upd.version_key(VERSION):
                self.settings["update_available"] = rel
            else:
                self.settings.pop("update_available", None)
                if force:
                    self._flash(f"You have the latest version ({VERSION}).")
            self._save_settings()
            self._show_update_bar()
            rel = self.settings.get("update_available")
            if rel and self.settings.get("update_seen") != rel["tag"]:
                self.settings["update_seen"] = rel["tag"]
                self._save_settings()
                self.card.show("New version", [
                    (f"Exile Advisor {rel['tag'].lstrip('vV')} is out (you have {VERSION}).", GOLD, True),
                    ("Click Update now: it downloads from GitHub, checks it, and restarts. Your gear and settings stay.",
                     TEXT),
                    ("You can also update later from the quick menu or the Home tab.", DIM)],
                    secs=20, link=("Update now…", self.start_update))
        poll()

    def _update_ready(self):
        rel = self.settings.get("update_available")
        if rel and upd.version_key(rel.get("tag", "")) > upd.version_key(VERSION):
            return rel
        return None

    def _show_update_bar(self):
        bar = getattr(self, "update_bar", None)
        if bar is None:
            return
        rel = self._update_ready()
        if rel:
            self.update_text.set(f"⬆  Exile Advisor {rel['tag'].lstrip('vV')} is out (you have {VERSION}).")
            if not bar.winfo_ismapped():
                bar.pack(fill="x", pady=(0, 10), before=self.home_first)
        elif bar.winfo_ismapped():
            bar.pack_forget()

    def start_update(self):
        """Only ever runs from your click. Confirms, then downloads, verifies, installs and restarts."""
        rel = self._update_ready()
        if not rel:
            self._flash("No update waiting. Settings → Check for updates now.")
            return
        if getattr(self, "_updating", False):
            return
        self._extra_action("window") if not self.root.winfo_viewable() else None
        tag = rel["tag"].lstrip("vV")
        if not messagebox.askyesno(
                "Update Exile Advisor",
                f"Update from {VERSION} to {tag}?\n\n"
                "Exile Advisor will download the new version from its GitHub page, check it against the "
                "published checksum, save a copy of your current version, install the new one and restart.\n\n"
                "Your gear, settings and themes are kept. Nothing in the game is touched.",
                parent=self.root):
            return
        self._updating = True
        box = {}
        install_dir = os.path.dirname(os.path.abspath(__file__))
        work_dir = os.path.join(APP_DIR, "updates")

        def work():
            try:
                box["err"] = upd.update_to(rel, install_dir, work_dir,
                                           progress=lambda m: box.__setitem__("msg", m))
            except Exception as e:
                box["err"] = f"couldn't download it ({str(e)[:80]})"

        threading.Thread(target=work, daemon=True).start()

        def poll():
            if "msg" in box:
                self.status.set("Updating: " + box["msg"])
            if "err" not in box:
                self.root.after(300, poll)
                return
            self._updating = False
            if box["err"]:
                self.status.set("")
                if messagebox.askyesno("Update stopped",
                                       f"The update was stopped: {box['err']}.\n\nYour current version still "
                                       "works. Open the release page to update by hand?", parent=self.root):
                    webbrowser.open(rel.get("url") or upd.RELEASES_PAGE)
                return
            self.settings.pop("update_available", None)
            self._save_settings()
            messagebox.showinfo("Updated", f"Exile Advisor {tag} is installed. It will restart now.\n\n"
                                "(A copy of your previous version is in your data folder, under updates.)",
                                parent=self.root)
            self._restart()
        poll()

    def _other_game_started(self):
        """Game on Auto and the other game's log is now the newer one: you switched games, so switch with you."""
        if self.settings.get("game", "auto") != "auto":
            return False
        saved = {g: v.get("log_path", "") for g, v in self.settings.get("per_game", {}).items()}
        other = auto.detect_game(saved)
        if not other or other == GAME:
            return False
        self._flash(f"You're playing {auto.GAME_NAME[other]}: switching…")
        self.settings["last_game"] = other
        self._save_settings()
        self.root.after(1500, self._restart)
        return True

    def _set_game(self, pick):
        """Settings → Game: Auto, PoE2 or PoE1. Restarts so every part loads for that game."""
        if pick == self.settings.get("game", "auto"):
            return
        self.settings["game"] = pick
        self._save_settings()
        if choose_game(self.settings) != GAME:
            self._restart()

    def _restart(self):
        try:
            if keyboard is not None:
                keyboard.unhook_all()
        except Exception:
            pass
        try:
            self.root._instance_lock.close()       # let the new copy start
        except Exception:
            pass
        script = os.path.abspath(__file__)
        try:
            import subprocess
            exe = sys.executable
            if exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
                exe = exe[:-10] + "pythonw.exe"
            subprocess.Popen([exe, script], cwd=os.path.dirname(script), close_fds=True)
        except Exception as e:
            log_error("restart", str(e))
            messagebox.showinfo("Exile Advisor", "Updated. Please start Exile Advisor again.", parent=self.root)
        self.root.destroy()

    def quit_app(self):
        """Close Exile Advisor cleanly (quick menu → Exit). Settings are already saved as you change them."""
        try:
            self._save_settings()
        except OSError:
            pass
        try:
            if keyboard is not None:
                keyboard.unhook_all()
        except Exception:
            pass
        try:
            self.root._instance_lock.close()
        except Exception:
            pass
        try:
            self._stop_banner_rain()
        except Exception:
            pass
        try:
            if self.build is not None:
                eng.save_build(self.build, BUILD_PATH)
        except Exception:
            pass
        # Leave without tearing the window down. On Windows with Python 3.15's Tcl/Tk 9, destroying the
        # window ends in Tcl's "Fatal Error: alloc: invalid block" box. Everything is saved by now, and the
        # system closes the window and frees the memory when the process ends.
        try:
            self.root.withdraw()
        except Exception:
            pass
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
        if getattr(self, "_quit_for_tests", None):
            self._quit_for_tests()
            return
        os._exit(0)

    def _patch_check(self):
        """Once a day: has NeverSink published a new filter (usually right after a game patch)?"""
        if not self.settings.get("ns_auto_update", True) or not self.settings.get("filter_made"):
            return
        if not self.settings.get("f_base", "NeverSink").startswith("NeverSink"):
            return
        today = time.strftime("%Y-%m-%d")
        if self.settings.get("ns_checked") == today:
            return
        self._ns_result = None

        def work():
            try:
                latest = lf.latest_neversink_sha()
                have = lf.installed_neversink_sha(NS_DIR)
                if latest and latest != have:
                    lf.download_neversink(NS_DIR)
                    self._ns_result = "updated"
                else:
                    self._ns_result = "same"
            except Exception as e:          # offline: try again tomorrow
                self._ns_result = "error:" + str(e)[:80]
        threading.Thread(target=work, daemon=True).start()
        self._poll_patch(today)

    def _poll_patch(self, today, tries=0):
        r = getattr(self, "_ns_result", None)
        if r is None and tries < 240:
            self.root.after(500, lambda: self._poll_patch(today, tries + 1))
            return
        if r and not r.startswith("error"):
            self.settings["ns_checked"] = today
            self._save_settings()
        if r == "updated":
            self._one_click_filter(quiet=True)
            msg = ("NeverSink released a new filter (often after a game patch), so I rebuilt your loot filter. "
                   "Re-pick 'ExileAdvisor' in Options → Game → Item Filter to load it.")
            self.pending_tip = msg
            self._flash(msg)
            if hasattr(self, "ns_status"):
                self.ns_status.configure(text="NeverSink: updated today")

    # ---------------- backup / restore
    BACKUP_FILES = ("build.json", "settings.json", "cosmetics.json", "flagged_poe2.json", "background.png",
                    "background.gif")

    @staticmethod
    def _is_backup_name(n):
        """Your own data: settings, every character's gear (both games), cosmetics and flagged items."""
        return n in App.BACKUP_FILES or bool(re.fullmatch(r"build(_poe1)?(_[\w-]+)?\.json", n))

    def _backup_names(self):
        try:
            return sorted(n for n in os.listdir(APP_DIR) if self._is_backup_name(n))
        except OSError:
            return []

    def _write_backup(self, path):
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for n in self._backup_names():
                fp = os.path.join(APP_DIR, n)
                if os.path.isfile(fp):
                    z.write(fp, n)
            z.writestr("exile_advisor_backup.txt", f"Exile Advisor {VERSION} backup {time.strftime('%Y-%m-%d %H:%M')}")

    def _tidy_filter_folder(self):
        """Older versions saved every NeverSink version into the game's filter folder, cluttering the game's
        filter list. Move the ones I downloaded (marked by the licence file I saved) into my own folder."""
        if not os.path.isdir(GAME_DIR):
            return
        markers = [m for m in ("NeverSink-LICENSE.txt", "NeverSink-version.txt") if os.path.isfile(os.path.join(GAME_DIR, m))]
        if not markers:
            return              # never touch NeverSink files you put there yourself
        try:
            os.makedirs(NS_DIR, exist_ok=True)
            moved = 0
            for f in os.listdir(GAME_DIR):
                if lf.is_neversink_file(f) or f in markers:
                    dst = os.path.join(NS_DIR, f)
                    if os.path.exists(dst):
                        os.remove(dst)
                    os.replace(os.path.join(GAME_DIR, f), dst)
                    moved += f.endswith(".filter")
            if moved:
                self._flash(f"Tidied the game's filter list: moved {moved} NeverSink versions into my own folder")
        except OSError as e:
            log_error("tidy filter folder", str(e))

    def _auto_backup(self):
        """A quiet daily copy of your gear, settings and cosmetics (keeps the last 7 days) in your data folder."""
        if not os.path.isfile(BUILD_PATH) and not os.path.isfile(COSMETICS_PATH):
            return
        try:
            bdir = os.path.join(APP_DIR, "backups")
            os.makedirs(bdir, exist_ok=True)
            path = os.path.join(bdir, time.strftime("%Y-%m-%d") + ".zip")
            if not os.path.exists(path):
                self._write_backup(path)
            for old in sorted(f for f in os.listdir(bdir) if f.endswith(".zip"))[:-7]:
                os.remove(os.path.join(bdir, old))
        except OSError:
            pass

    def _backup(self):
        path = filedialog.asksaveasfilename(title="Save Exile Advisor backup", defaultextension=".zip",
                                            initialfile=f"ExileAdvisor-backup-{time.strftime('%Y-%m-%d')}.zip",
                                            filetypes=[("Exile Advisor backup", "*.zip")])
        if not path:
            return
        try:
            self._write_backup(path)
        except OSError as e:
            messagebox.showerror("Exile Advisor", f"Couldn't save the backup:\n{e}")
            return
        messagebox.showinfo("Exile Advisor", "Backed up your gear (every character), settings and cosmetics list.\n\n"
                            "To bring them back (new PC, Windows reinstall): Settings → Restore… and pick this file.")

    def _restore(self, path=None):
        path = path or filedialog.askopenfilename(
            title="Pick an Exile Advisor backup",
            initialdir=os.path.join(APP_DIR, "backups") if os.path.isdir(os.path.join(APP_DIR, "backups")) else None,
            filetypes=[("Exile Advisor backup", "*.zip")])
        if not path:
            return False
        try:
            with zipfile.ZipFile(path) as z:
                names = set(z.namelist())
                if "exile_advisor_backup.txt" not in names:
                    raise ValueError("That isn't an Exile Advisor backup file.")
                data = {n: z.read(n) for n in names if self._is_backup_name(n)}
            new_settings = json.loads(data["settings.json"]) if "settings.json" in data else None
            if "build.json" in data:
                json.loads(data["build.json"])          # make sure it's valid before replacing anything
        except Exception as e:
            messagebox.showerror("Exile Advisor", f"Couldn't restore that file:\n{e}")
            return False
        self._write_backup(os.path.join(APP_DIR, "before-restore.zip"))     # safety net
        for n, raw in data.items():
            with open(os.path.join(APP_DIR, n), "wb") as f:
                f.write(raw)
        if new_settings is not None:
            self.settings.clear()            # overlays share this dict, so update it in place
            self.settings.update(new_settings)
            self.settings["move_mode"] = False
        self.build = eng.load_build(BUILD_PATH) if os.path.isfile(BUILD_PATH) else None
        if self.build:
            self._dedupe_slots()
        self.undo_stack = []
        if hasattr(self, "cos_tree"):
            self.cos = cos.load(COSMETICS_PATH)
            self._cos_fill()
        self.flags = self._load_flags() if GAME == "poe2" else []
        self._trade_fill_flags()
        self._refresh_build_view()
        self._arm_hotkey()
        self._flash("Restored your gear, settings and cosmetics from the backup")
        return True

    def _preset_changed(self):
        by_name = dict((n, k) for k, n, _ in guide.SEARCH_PRESETS)
        self.settings["search_preset"] = by_name.get(self.preset_var.get(), "smart")
        self.settings["custom_search"] = self.custom_search_var.get().strip()
        self._save_settings()
        self.vendor_var.set(self.current_search()[1])
        if self.goals.visible:
            self.goals.toggle(self.build); self.goals.toggle(self.build)

    def _search_limit_changed(self):
        try:
            n = max(30, min(250, int(self.search_limit_var.get())))
        except (tk.TclError, ValueError):
            return
        self.settings["search_limit"] = n
        guide.SEARCH_LIMIT = n
        self._save_settings()
        self._preset_changed()

    def search_text(self, preset):
        return guide.vendor_search_preset(self.build, preset, self.settings.get("custom_search", ""))

    def current_search(self):
        key = self.settings.get("search_preset", "smart")
        text = self.search_text(key)
        if not text:                     # 'My own' picked but empty: fall back to Smart
            key, text = "smart", self.search_text("smart")
        return dict((k, n) for k, n, _ in guide.SEARCH_PRESETS).get(key, "Smart"), text

    def _copy_text(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._flash(_english_only_note() or "Vendor search copied: click the vendor's search box and press Ctrl+V",
                    secs=10 if _english_only_note() else 6)

    def _fill_howto(self, t):
        """Contents at the top (click to jump), then each 'How do I…' section with a gold heading."""
        t.tag_configure("h", foreground=GOLD, font=(F, 13, "bold"), spacing1=px(10), spacing3=px(2))
        t.tag_configure("toc", foreground=MAGENTA_SOFT, font=(F, 10, "underline"))
        t.tag_configure("title", foreground=TITLE_COL, font=(F, 15, "bold"))
        t.tag_configure("body", foreground=TEXT, font=(F, 10), lmargin1=px(8), lmargin2=px(8))
        t.insert("end", "How to use Exile Advisor\n", "title")
        t.insert("end", "Click a topic to jump to it.\n\n", "body")
        for i, (head, _body) in enumerate(HOWTO):
            tag = f"toc{i}"
            t.insert("end", f"  {head}\n", ("toc", tag))
            t.tag_bind(tag, "<Button-1>", lambda e, m=f"sec{i}": t.see(m) or t.yview(m))
        for i, (head, body) in enumerate(HOWTO):
            t.insert("end", "\n")
            t.mark_set(f"sec{i}", "end-1c")
            t.mark_gravity(f"sec{i}", "left")
            t.insert("end", head + "\n", "h")
            t.insert("end", body.strip("\n") + "\n", "body")

    # ---------------- themes
    def _apply_theme_setting(self):
        self.themes = th.all_themes(APP_DIR)
        name = self.settings.get("theme", th.DEFAULT)
        if name not in self.themes:
            name = th.DEFAULT
        apply_palette(self.themes[name])
        return name

    def _theme_ui(self, parent):
        tf = ttk.LabelFrame(parent, text=" Look: theme and size (this window, the panels and popups) ", padding=6)
        tf.pack(fill="x", pady=(8, 0))
        row = ttk.Frame(tf); row.pack(fill="x")
        self.theme_var = tk.StringVar(value=self.settings.get("theme", th.DEFAULT)
                                      if self.settings.get("theme", th.DEFAULT) in self.themes else th.DEFAULT)
        self.theme_cb = ttk.Combobox(row, textvariable=self.theme_var, values=list(self.themes), state="readonly",
                                     width=22)
        self.theme_cb.pack(side="left")
        self.theme_cb.bind("<<ComboboxSelected>>", lambda e: self._set_theme(self.theme_var.get()))
        ttk.Button(row, text="Make my own…", command=self._make_theme).pack(side="left", padx=(10, 4))
        ttk.Button(row, text="Load a theme file…", command=self._load_theme_file).pack(side="left", padx=4)
        ttk.Button(row, text="Reload themes", command=self._reload_themes).pack(side="left", padx=4)
        srow = ttk.Frame(tf); srow.pack(fill="x", pady=(6, 0))
        ttk.Label(srow, text="Size:").pack(side="left")
        self.size_var = tk.StringVar(value=f"{UI_SIZE}%")
        scb = ttk.Combobox(srow, textvariable=self.size_var, state="readonly", width=7,
                           values=[f"{p}%" for p in (80, 85, 90, 100, 110, 125, 140, 150)])
        scb.pack(side="left", padx=4)
        scb.bind("<<ComboboxSelected>>", lambda e: self._set_size(int(self.size_var.get().rstrip("%"))))
        ttk.Label(srow, text="  bigger for a TV or couch, smaller for a laptop.", style="Dim.TLabel").pack(side="left")

        self.swatch = tk.Canvas(tf, height=px(26), bg=BG, highlightthickness=0)
        self.swatch.pack(fill="x", pady=(6, 0))
        self.swatch.bind("<Configure>", lambda e: self._draw_swatch())
        ttk.Label(tf, text="Item rarity and UPGRADE/DOWNGRADE colours stay as in the game. "
                           "Your loot filter has its own colours on the Loot filter tab.",
                  style="Dim.TLabel").pack(anchor="w", pady=(4, 0))

    def _draw_swatch(self):
        c = self.swatch
        c.delete("all")
        pal = self.themes.get(self.theme_var.get(), th.THEMES[th.DEFAULT])
        keys = ["bg", "bg3", "trim", "heading", "text", "dim", "mods", "accent", "accent_soft", "title", "hover"]
        w = max(1, c.winfo_width()) / len(keys)
        for i, k in enumerate(keys):
            c.create_rectangle(i * w, 0, (i + 1) * w - 2, px(26), fill=pal[k], outline=pal["trim_dim"])

    def _set_size(self, pct):
        self.settings["ui_size"] = pct
        self._save_settings()
        set_ui_size(self.root, pct)
        self._rebuild_ui()
        self._fit_window()
        self._flash(f"Size: {pct}%")

    def _set_theme(self, name):
        if name not in self.themes:
            return
        self.settings["theme"] = name
        self._save_settings()
        apply_palette(self.themes[name])
        style = th.frame_of(self.themes[name]) or ("bronze" if self.settings.get("classic_frame") else GAME)
        if os.path.basename(FRAME_DIR) != style:
            set_frame_style(style)          # a theme with its own frame art (Fuzz) swaps the frame too, no restart
        self._rebuild_ui()
        self._flash(f"Theme: {name}")

    def _rebuild_ui(self):
        """Redraw this window and any open panels in the current colours."""
        tab = self.nb.index(self.nb.select()) if hasattr(self, "nb") else 0
        for w in list(self.root.winfo_children()):
            if not isinstance(w, tk.Toplevel):
                w.destroy()
        self._ui()
        try:
            self.nb.select(tab)
        except tk.TclError:
            pass
        self._refresh_build_view()
        for pnl in (self.dashboard, self.goals):
            if pnl.visible:
                pnl.toggle(self.build); pnl.toggle(self.build)
        self.overlay.hide()
        self.quickmenu.hide()
        if not self._frameless():
            dark_title_bar(self.root)        # Windows 11 title bar in the new theme's colours

    def _set_main_alpha(self, save=True):
        """See-through main window, so you can keep it open over the game. Never below 60%, to stay readable."""
        try:
            a = max(0.6, min(1.0, float(self.main_alpha_var.get() if save else self.settings.get("main_alpha", 1.0))))
            self.root.attributes("-alpha", a)
        except (tk.TclError, ValueError, AttributeError):
            return
        if save:
            self.settings["main_alpha"] = round(a, 2)
            self._save_settings()

    def _frame_mode_changed(self):
        self._rebuild_ui()
        self._apply_frame_mode()
        self._fit_window()

    def _scroll_tab(self, nb, padding=8):
        """A tab page that scrolls when its content is taller than the window (mouse wheel or the bar). Build
        into the frame this returns and add `frame._host` to the notebook. When everything fits there's no
        bar, and boxes that stretch still fill the page."""
        host = ttk.Frame(nb)
        cv = tk.Canvas(host, bg=BG, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(host, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(cv, padding=padding)
        win = cv.create_window((0, 0), window=inner, anchor="nw")
        if FESTIVE:
            self._page_lights(inner)
        inner._host, host._inner = host, inner
        if not hasattr(self, "_scrollers"):
            self._scrollers = []
        self._scrollers = [s_ for s_ in self._scrollers if s_[0].winfo_exists()]
        self._scrollers.append((host, cv, sb, inner, win))

        def sync(_e=None):
            try:
                cw, ch = cv.winfo_width(), cv.winfo_height()
                if cw <= 1 or ch <= 1:
                    return
                rh = inner.winfo_reqheight()
                cv.itemconfigure(win, width=cw, height=max(ch, rh))
                cv.configure(scrollregion=(0, 0, cw, max(ch, rh)))
                need = rh > ch + 2
                if need and not sb.winfo_ismapped():
                    sb.pack(side="right", fill="y", before=cv)
                elif not need and sb.winfo_ismapped():
                    sb.pack_forget()
                    cv.yview_moveto(0)
            except tk.TclError:
                pass
        inner.bind("<Configure>", lambda e: cv.after_idle(sync), add="+")
        cv.bind("<Configure>", sync, add="+")
        if not getattr(self, "_scroll_wheel_on", False):          # once: a theme change rebuilds the tabs
            self._scroll_wheel_on = True
            for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.root.bind_all(ev, self._page_wheel, add="+")
                # the wheel must never change a dropdown (theme, banner, game...) as you scroll past it:
                # Tk's combobox turns the wheel into "pick the next value". Scroll the page instead.
                self.root.bind_class("TCombobox", ev, self._combo_wheel)
        return inner

    def _page_lights(self, page):
        """Christmas: a string of twinkling lights along the top of a page (drawn again when it's resized)."""
        strip = tk.Canvas(page, height=px(38), bg=BG, highlightthickness=0, bd=0)
        strip.pack(side="top", fill="x", pady=(0, px(2)))
        state = {"w": 0, "lights": None}

        def draw(e=None):
            w = strip.winfo_width()
            if w <= 20 or w == state["w"]:
                return
            state["w"] = w
            if state["lights"] is not None:
                state["lights"].stop()
            strip.delete("all")
            cords, bulbs = swag(px(4), w - px(4), px(3), px(120), px(6))
            state["lights"] = BulbString(strip, cords, bulbs, tag="pl", start=random.randint(0, 5))
        strip.bind("<Configure>", draw)

    def _size_scrollers(self):
        """Ask for each page's full size (so the window can fit it), capped to the screen: past that, it scrolls."""
        max_h = max(px(360), int(self.root.winfo_screenheight() * 0.9) - self.shell.chrome()[1] - px(40))
        for host, cv, _sb, inner, _win in getattr(self, "_scrollers", []):
            try:
                if host.winfo_exists():
                    cv.configure(width=inner.winfo_reqwidth(), height=min(inner.winfo_reqheight(), max_h))
            except tk.TclError:
                pass

    def _combo_wheel(self, e):
        self._page_wheel(e, over_combo=True)
        return "break"

    def _page_wheel(self, e, over_combo=False):
        """Mouse wheel over a page that scrolls: scroll it. Boxes that scroll themselves (text, lists) keep
        the wheel, except dropdowns, which never change value from the wheel."""
        try:
            w = self.root.winfo_containing(e.x_root, e.y_root)
            if w is None or (w.winfo_class() in ("Text", "Listbox", "TSpinbox", "Spinbox", "Treeview")
                             and not over_combo):
                return
            path = str(w)
            for host, cv, sb, _inner, _win in getattr(self, "_scrollers", []):
                if path.startswith(str(cv)) and sb.winfo_ismapped():
                    cv.yview_scroll(int(-e.delta / 120) if e.delta else (-1 if e.num == 4 else 1), "units")
                    return
        except (tk.TclError, KeyError, AttributeError, ValueError):
            pass

    def _fit_window(self, follow_tab=False):
        """Size the window to the tab you're on (Settings is taller than Home), within the screen. Once you
        resize the window yourself, it stays the size you chose."""
        try:
            self.root.update_idletasks()
            if follow_tab and getattr(self, "_user_sized", False):
                return
            self._size_scrollers()
            self.root.update_idletasks()
            cw, ch = self.shell.chrome()
            inner = self.shell.inner
            tabs = [self.nb.nametowidget(t) for t in self.nb.tabs()]
            tallest = max(t.winfo_reqheight() for t in tabs)
            here = self.nb.nametowidget(self.nb.select()).winfo_reqheight()
            home = tabs[0].winfo_reqheight()
            ih = inner.winfo_reqheight() - tallest + max(here, home)    # text tabs get at least Home's height
            iw = inner.winfo_reqwidth()
            sw, shh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            W = self.root.winfo_width() if follow_tab else min(max(px(900), iw + cw), int(sw * 0.95))
            H = min(ih + ch, int(shh * 0.9))
            if follow_tab:
                self.root.geometry(f"{W}x{H}")
            else:
                self.root.geometry(f"{W}x{H}")
                self.root.minsize(min(W, px(820)), min(H, px(500)))
            self._fit_size = (W, H)
            if not getattr(self, "_watch_resize", False):
                self._watch_resize = True

                def resized(e):
                    if e.widget is self.root and getattr(self, "_fit_size", None):
                        fw, fh = self._fit_size
                        if abs(e.width - fw) > 4 or abs(e.height - fh) > 4:
                            self._user_sized = True          # you dragged the edge: leave your size alone
                self.root.after(500, lambda: self.root.bind("<Configure>", resized, add="+"))
        except tk.TclError:
            pass

    def _reload_themes(self):
        self.themes = th.all_themes(APP_DIR)
        self.theme_cb.configure(values=list(self.themes))
        cur = self.settings.get("theme", th.DEFAULT)
        if cur in self.themes:
            self._set_theme(cur)          # picks up edits to the file you're using
        self._flash(f"{len(self.themes)} themes available")

    def _make_theme(self):
        base = self.theme_var.get()
        path = th.write_template(APP_DIR, base, self.themes.get(base, th.THEMES[th.DEFAULT]))
        messagebox.showinfo("Exile Advisor", f"Saved an editable copy of '{base}':\n{path}\n\n"
                            "Open it in Notepad and change any colour (#rrggbb). The file says what each one "
                            "colours. Save it, then click 'Reload themes' and pick it from the list.\n\n"
                            "To share a theme, send someone that .json file: they use 'Load a theme file…'.")
        open_folder(th.theme_dir(APP_DIR))
        self._reload_themes()

    def _load_theme_file(self):
        path = filedialog.askopenfilename(title="Pick an Exile Advisor theme", filetypes=[("Theme", "*.json")])
        if not path:
            return
        import shutil
        os.makedirs(th.theme_dir(APP_DIR), exist_ok=True)
        dst = os.path.join(th.theme_dir(APP_DIR), os.path.basename(path))
        try:
            shutil.copyfile(path, dst)
        except OSError as e:
            messagebox.showerror("Exile Advisor", f"Couldn't copy the theme:\n{e}")
            return
        before = set(self.themes)
        self._reload_themes()
        new = [n for n in self.themes if n not in before]
        if new:
            self._set_theme(new[0])
        else:
            messagebox.showwarning("Exile Advisor", "That file didn't contain a usable theme "
                                   "(it needs colours like \"accent\": \"#ff8800\").")

    def _open_welcome(self):
        if self.welcome is not None:
            self.welcome.win.lift()
            return
        self.welcome = Welcome(self)

    # ---------------- self-check
    def _open_selfcheck(self):
        if self.selfcheck is not None:
            self.selfcheck.win.lift()
            return
        self.selfcheck = SelfCheck(self)

    def _reset_all(self):
        if not messagebox.askyesno("Exile Advisor", "Forget your saved gear, overlay positions and settings?\n"
                                   "(Your loot filter files stay.) Exile Advisor will close; start it again after."):
            return
        for fpath in (BUILD_PATH, SETTINGS_PATH):
            try:
                os.remove(fpath)
            except OSError:
                pass
        self.root.destroy()

    def _home_move(self):
        self.move_var.set(not self.move_var.get())
        self._toggle_move()

    def _toggle_move(self):
        self.settings["move_mode"] = self.move_var.get()
        if self.move_var.get():
            # open both so you can place them
            for pnl in (self.dashboard, self.goals):
                if pnl.visible:
                    pnl.toggle(self.build)
                pnl.toggle(self.build)
            self._flash("Drag the overlays by their frame or title bar. Click 'Done moving' when they're where you want.")
            if hasattr(self, "move_btn"):
                self.move_btn.configure(text="✔ Done moving")
        else:
            for pnl in (self.dashboard, self.goals):
                if pnl.visible:   # reopen with click-through back on
                    pnl.toggle(self.build); pnl.toggle(self.build)
            self._save_settings()
            self._flash("Overlay positions saved")
            if hasattr(self, "move_btn"):
                self.move_btn.configure(text="Move overlays")

    def _save_panel_opts(self):
        a = round(self.alpha_var.get(), 2)
        ct_changed = self.settings.get("panel_clickthrough", False) != self.ct_var.get()
        self.settings["overlay_alpha"] = a
        self.settings["panel_clickthrough"] = self.ct_var.get()
        self._save_settings()
        # opacity applies live to whatever is open
        for pnl in (self.dashboard, self.goals):
            if pnl.visible:
                try:
                    pnl.ow.w.attributes("-alpha", overlay_alpha(self.settings))
                except tk.TclError:
                    pass
        if ct_changed:   # click-through needs the window recreated
            for pnl in (self.dashboard, self.goals):
                if pnl.visible:
                    pnl.toggle(self.build); pnl.toggle(self.build)

    def _set_hotkey(self):
        for key, default, _l, _a in EXTRA_HOTKEYS:
            self.settings[key] = self.extra_hk_vars[key].get().strip().lower() or (default if key == "app_hotkey" else "")
        self.settings["goals_hotkey"] = self.goals_hk_var.get().strip().lower()
        self.settings["panel_hotkey"] = self.panel_hk_var.get().strip().lower() or "ctrl+shift+space"
        self.settings["hotkey"] = self.hotkey_var.get().strip().lower() or "ctrl+c"
        self._save_settings()
        self._arm_hotkey()

    # ---- hotkey: one manual press -> one clipboard read. Nothing else.
    def _arm_hotkey(self):
        if keyboard is None:
            self._flash("Hotkey library missing - run 'Run Exile Advisor.bat' once to install it.")
            return
        for h in [self.hotkey_handle, self.panel_handle, self.goals_handle, self.equip_handle] + self.extra_handles:
            if h is not None:
                try:
                    keyboard.remove_hotkey(h)
                except (KeyError, ValueError):
                    pass
        self.hotkey_handle = self.panel_handle = self.goals_handle = self.equip_handle = None
        self.extra_handles = []
        for key, default, _label, act in EXTRA_HOTKEYS:
            hk = self.settings.get(key, default)
            if not hk:
                continue
            try:
                self.extra_handles.append(keyboard.add_hotkey(hk, lambda a=act: self.presses.put(a), suppress=False))
            except ValueError as e:
                self._flash(f"Bad hotkey '{hk}': {e}")
        ehk = self.settings.get("equip_hotkey", "ctrl+alt+c")
        try:
            # The game's own advanced-copy key: the game copies the item, I read it once and save it as worn.
            self.equip_handle = keyboard.add_hotkey(ehk, self._on_equip_press, suppress=False)
        except ValueError as e:
            self._flash(f"Bad 'wearing this' hotkey '{ehk}': {e}")
        ghk = self.settings.get("goals_hotkey", "")
        try:
            if ghk:
                self.goals_handle = keyboard.add_hotkey(ghk, lambda: self.presses.put("goals"), suppress=False)
        except ValueError as e:
            self._flash(f"Bad goals hotkey '{ghk}': {e}")
        phk = self.settings.get("panel_hotkey", "ctrl+shift+space")
        try:
            # Opening our own window never touches the game, and it doesn't read the clipboard.
            self.panel_handle = keyboard.add_hotkey(phk, lambda: self.presses.put("panel"), suppress=False)
        except ValueError as e:
            self._flash(f"Bad panel hotkey '{phk}': {e}")
        if self.watch_var.get():
            hk = self.settings.get("hotkey", "ctrl+c")
            try:
                # suppress=False: the game still receives the key exactly as you pressed it.
                self.hotkey_handle = keyboard.add_hotkey(hk, self._on_press, suppress=False)
                self._flash(f"Overlay armed: hover an item and press {hk}")
            except ValueError as e:
                self._flash(f"Bad hotkey '{hk}': {e}")

    def _on_equip_press(self):
        now = time.monotonic()
        if now - self.last_press < 0.4:
            return
        self.last_press = now
        self.presses.put(("equip", clip_seq()))

    def _on_press(self):
        # Runs on the keyboard-hook thread: only record the press, the Tk thread does the rest.
        try:
            if keyboard.is_pressed("alt"):      # Ctrl+Alt+C is the "I'm wearing this" key, not a check
                return
        except Exception:
            pass
        now = time.monotonic()
        if now - self.last_press < 0.4:   # ignore key-repeat from holding the keys down
            return
        self.last_press = now
        self.presses.put(("item", clip_seq()))

    def _drain(self):
        try:
            while True:
                kind = self.presses.get_nowait()
                if self.selfcheck is not None:
                    name = kind if isinstance(kind, str) else kind[0]
                    self.selfcheck.pressed(name)
                    if name not in ("item", "equip"):
                        continue          # during Self-check other hotkeys are only ticked off, not run
                    if name == "equip":
                        continue          # don't change your gear while testing
                if kind in ("panel", "goals") and not self._game_or_me_active():
                    continue
                if kind == "panel":
                    self.dashboard.toggle(self.build)
                elif kind == "goals":
                    self.goals.toggle(self.build)
                elif isinstance(kind, str):
                    self._extra_action(kind)
                else:
                    self._wait_for_copy(kind[1], time.monotonic(), kind[0])
        except queue.Empty:
            pass
        self.root.after(30, self._drain)

    @staticmethod
    def _game_or_me_active():
        """Only react to Exile Advisor hotkeys while PoE2 or Exile Advisor is the active window, so
        shortcuts like Ctrl+Shift+Z (redo) keep working normally in other programs."""
        t = foreground_title().lower()
        return not t or "path of exile" in t or "exile advisor" in t

    def _main_in_front(self):
        if sys.platform != "win32":
            return self.root.focus_displayof() is not None
        try:
            import ctypes
            u = ctypes.windll.user32
            mine = u.GetAncestor(self.root.winfo_id(), 2)        # GA_ROOT: the top-level window
            return u.GetForegroundWindow() == mine
        except Exception:
            return True

    def _frameless(self):
        if os.environ.get("EA_FRAMELESS") == "1":          # lets the look be tested off Windows
            return True
        return sys.platform == "win32" and self.settings.get("frameless", True)

    def _hwnd(self):
        import ctypes
        return ctypes.windll.user32.GetParent(self.root.winfo_id())

    def _apply_frame_mode(self):
        """Frame art as the window's border (no Windows title bar), or the classic Windows border."""
        want = self._frameless()
        try:
            if bool(self.root.overrideredirect()) == want:
                return
            mapped = self.root.winfo_ismapped()
            if mapped:
                self.root.withdraw()
            self.root.overrideredirect(want)
            try:
                self.root.attributes("-transparentcolor", KEY if want else "")
            except tk.TclError:
                pass
            self.root.configure(bg=KEY if want else BG)
            if mapped:
                self.root.deiconify()
            if want:
                self.root.after(50, self._keep_on_taskbar)
            else:
                self.root.after(50, lambda: dark_title_bar(self.root))
        except tk.TclError:
            pass

    def _keep_on_taskbar(self):
        """A window without a Windows border drops off the taskbar and Alt+Tab; this puts it back."""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            u = ctypes.windll.user32
            hwnd = self._hwnd()
            st = u.GetWindowLongW(hwnd, -20)                         # GWL_EXSTYLE
            st = (st & ~0x00000080) | 0x00040000                     # drop TOOLWINDOW, add APPWINDOW
            u.SetWindowLongW(hwnd, -20, st)
            if self.root.state() != "withdrawn":
                self.root.withdraw()
                self.root.after(10, self.root.deiconify)
        except Exception:
            pass

    def _minimize(self):
        if sys.platform == "win32" and self._frameless():
            try:
                import ctypes
                ctypes.windll.user32.ShowWindow(self._hwnd(), 6)    # SW_MINIMIZE: down to the taskbar
                return
            except Exception:
                pass
        try:
            self.root.iconify()
        except tk.TclError:
            self.hide_main()

    def show_main(self):
        if sys.platform == "win32":
            try:
                import ctypes
                if ctypes.windll.user32.IsIconic(self._hwnd()):
                    ctypes.windll.user32.ShowWindow(self._hwnd(), 9)    # SW_RESTORE
            except Exception:
                pass
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(150, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()

    def hide_main(self):
        """Hide the window; the tool keeps running (hotkeys, overlays, log)."""
        self.root.withdraw()                    # Windows hands focus back to the window behind (the game)

    def _on_close_button(self):
        """The window's ✕ closes Exile Advisor. Settings can make it keep running in the background instead
        (hidden, hotkeys still on). Since 1.20 closing is the default: a hidden copy kept Python running."""
        if not self.settings.get("x_hides", False):
            self.quit_app()
            return
        self.hide_main()
        if not self.settings.get("x_hides_told"):
            self.settings["x_hides_told"] = True
            self._save_settings()
            self.card.show("Still running", [
                ("Exile Advisor is still running in the background.", GOLD, True),
                ("Bring the window back: Ctrl+Shift+E → Exile Advisor window, or start Exile Advisor again.", TEXT),
                ("Close it completely: Ctrl+Shift+E → Exit Exile Advisor.", TEXT),
                ("Settings can make ✕ close it instead.", DIM)], secs=14)

    def _listen_for_second_copy(self):
        """Starting Exile Advisor again while it's running (say, from the desktop shortcut) shows this window
        instead of a second copy. Only listens on this PC (127.0.0.1)."""
        lock = getattr(self.root, "_instance_lock", None)
        if lock is None:
            return
        q = queue.Queue()

        def accept():
            while True:
                try:
                    conn, _ = lock.accept()
                    with conn:
                        msg = conn.recv(1024)
                        if not msg.startswith(b"show"):
                            continue
                        other = msg[5:].decode("utf-8", "replace").strip()
                        if other and os.path.normcase(other) != os.path.normcase(os.path.abspath(__file__)):
                            conn.sendall(b"bye")          # a copy from another folder (a newer version):
                            q.put("handover")              # step aside so it can start
                        else:
                            q.put("show")
                except OSError:
                    return                      # lock closed: the tool is quitting or restarting
        threading.Thread(target=accept, daemon=True).start()

        def poll():
            try:
                while True:
                    if q.get_nowait() == "handover":
                        self.quit_app()
                        return
                    self.show_main()
            except queue.Empty:
                pass
            try:
                self.root.after(500, poll)
            except tk.TclError:
                pass
        poll()

    def _extra_action(self, act):
        if act not in ("app", "window") and not self._game_or_me_active():
            return
        if act == "menu":
            self.quickmenu.toggle()
        elif act in ("app", "window"):
            # Hide it only if it's already the window in front; otherwise (hidden, minimised, or just
            # behind the game) bring it to the front. One click always does what you expect.
            if (self.root.state() in ("withdrawn", "iconic") or not self.root.winfo_viewable()
                    or not self._main_in_front()):
                self.show_main()
            else:
                self.hide_main()
        elif act == "hideall":
            any_open = self.dashboard.visible or self.goals.visible or self.overlay.win is not None
            if any_open:
                self._overlays_were = (self.dashboard.visible, self.goals.visible)
                if self.dashboard.visible:
                    self.dashboard.toggle(self.build)
                if self.goals.visible:
                    self.goals.toggle(self.build)
                self.overlay.hide()
            else:                               # press again: bring back what was open
                d, g_ = getattr(self, "_overlays_were", (False, False))
                if d:
                    self.dashboard.toggle(self.build)
                if g_:
                    self.goals.toggle(self.build)
        elif act == "undo":
            self._undo_gear()
            if self.build and self.undo_stack is not None:
                v = eng.Verdict("INFO", "Undid your last gear change", None, [], [], [self.status.get() or "Done"])
                self.overlay.show(eng.Item(name="Exile Advisor", base="Exile Advisor"), v)
        elif act == "search":
            name, text = self.current_search()
            if text:
                self.root.clipboard_clear()
                self.root.clipboard_append(text)
                v = eng.Verdict("INFO", f"Vendor search copied: {name}", None, [], [],
                                ([_english_only_note()] if _english_only_note() else []) +
                                ["Click the vendor's search box and press Ctrl+V: matching items light up.",
                                 text, "Other searches: Ctrl+Shift+E → Vendor search"])
                self.overlay.show(eng.Item(name="Exile Advisor", base="Exile Advisor"), v)
        elif act == "move":
            self._home_move()
            on = self.move_var.get()
            hk = (self.settings.get("move_hotkey") or "").title()
            again = f"Press {hk} again" if hk else "Open the menu (Ctrl+Shift+E) → Done moving"
            v = eng.Verdict("INFO", "Move mode ON" if on else "Overlay positions saved", None, [], [],
                            [f"Drag the overlays by their frame. {again} when they're placed."] if on
                            else ["Overlays let clicks through to the game again."])
            self.overlay.show(eng.Item(name="Exile Advisor", base="Exile Advisor"), v)
        elif act == "filter":
            self._one_click_filter(quiet=True)
            v = eng.Verdict("INFO", "Loot filter updated", None, [], [],
                            ["Re-pick 'ExileAdvisor' in Options → Game → Item Filter to load it."])
            self.overlay.show(eng.Item(name="Exile Advisor", base="Exile Advisor"), v)

    def _wait_for_copy(self, seq0, t0, mode="item"):
        """After your key press, wait until the game has actually put the new item on the clipboard
        (watching only Windows' change counter), then read it once. Never re-reads old text."""
        seq = clip_seq()
        if seq is None:                     # not Windows: fall back to a fixed short wait
            self.root.after(CLIP_DELAY_MS, lambda: self._read_once(mode))
            return
        if seq != seq0:
            self._read_once(mode)
            return
        if time.monotonic() - t0 > 1.2:
            self._nothing_copied()
            return
        self.root.after(25, lambda: self._wait_for_copy(seq0, t0, mode))

    def _nothing_copied(self):
        title = foreground_title()
        if title and "path of exile" not in title.lower():
            msg = (f"Ctrl+C went to '{title[:40]}', not the game. Click the game window once, "
                   "then hover the item and press Ctrl+C again.")
        else:
            msg = "Nothing new was copied. Hover right over an item, then press Ctrl+C."
        self._flash(msg)
        if title and "path of exile" not in title.lower():
            v = eng.Verdict("INFO", "Click the game first", None, [], [], [msg])
            self.overlay.show(eng.Item(name="Exile Advisor", base="Exile Advisor"), v)

    def _read_once(self, mode="item"):
        clip = self._read_clip()          # the single read for this key press
        if clip.startswith("Item Class:"):
            try:
                if mode == "equip":
                    self._handle_equip(clip)
                else:
                    self._handle(clip)
            except Exception as e:
                import traceback
                log_error("item", traceback.format_exc() + "\n--- item text ---\n" + clip[:3000])
                self._flash(f"Couldn't read that item ({e}). It's been logged: Settings → Report a problem.")

    def _load_build(self):
        code = self.code_txt.get("1.0", "end").strip()
        if not code:
            messagebox.showinfo("Exile Advisor", "Paste a PoB code or link first.")
            return
        try:
            self.build = eng.load_build_from_pob(code, self.preset.get())
        except Exception as e:
            messagebox.showerror("Exile Advisor", f"Couldn't read that PoB code:\n{e}")
            return
        eng.save_build(self.build, BUILD_PATH)
        self._refresh_build_view()
        self._flash(f"Loaded {self.build.name} - {len(self.build.slots)} slots")

    def _list_weapon_sets(self):
        for s_ in eng.WEAPON_SET_SLOTS:
            it = self.build.weapon_sets.get(s_)
            if it:
                self.slots_list.insert("end", f" {'✓' if it.raw else '⟳'} {s_:<14} {it.display[:44]:<44} "
                                              f"score {eng.score_item(it, self.build.weights):.2f}")

    def _refresh_build_view(self):
        self.slots_list.delete(0, "end")
        self.weights_txt.delete("1.0", "end")
        if not self.build:
            self.slots_list.insert("end", "(nothing yet - Ctrl+C the items you're wearing in game)")
            self._refresh_basics()
            self._refresh_home()
            return
        order = guide.GEAR_SLOTS + ["Flask 1", "Flask 2", "Charm 1", "Charm 2", "Charm 3"]
        for s in order:
            it = self.build.slots.get(s)
            if it is None:
                if s == "Weapon 2":
                    self.slots_list.insert("end", f"   {s:<12} (empty: only if you use an off hand)")
                elif s in guide.GEAR_SLOTS:
                    self.slots_list.insert("end", f"   {s:<12} (empty: Ctrl+Alt+C the item you wear here)")
                if s == "Weapon 2":
                    self._list_weapon_sets()
                continue
            mark = "✓" if it.raw else "⟳"
            if s.startswith(("Flask", "Charm")):
                shown = ""
            else:
                shown = f"score {eng.score_item(it, self.build.weights):.2f}"
            self.slots_list.insert("end", f" {mark} {s:<12} {it.display[:46]:<46} {shown}")
            if s == "Weapon 2":
                self._list_weapon_sets()
        lines = [f"{k:<18} {v:<5}  # {eng.STATS[k]['label']}" for k, v in
                 sorted(self.build.weights.items(), key=lambda kv: -kv[1]) if k in eng.STATS]
        self.weights_txt.insert("1.0", "\n".join(lines))
        self.vendor_var.set(self.current_search()[1])
        self._refresh_basics()
        self._refresh_home()
        if getattr(self, "check_text", None) is not None:
            self._refresh_checklist(again=False)
        self._refresh_plan_view()        # a new level, character or gear can change the plan
        self._refresh_owned_grid()

    # ---- own gear capture
    def _ensure_build(self):
        if self.build is None:
            self.build = eng.Build(name="My character", level=1)
        return self.build

    def _toggle_capture(self):
        on = not self.capture_var.get()
        self.capture_var.set(on)
        self.capture_btn.configure(text="■ Stop capturing" if on else "▶ Start capturing gear")
        self._flash("CAPTURE MODE: hover each equipped item in game and press Ctrl+C" if on
                    else "Capture finished")

    def _capture(self, item, auto_setup=False):
        b = self._ensure_build()
        if not item.identified:
            self._flash("That item is unidentified - can't save it as gear")
            return
        slots = eng.slots_for(b, item, wearing=True)
        before = {s: b.slots.get(s) for s in slots}
        slot = eng.capture_slot(b, item)
        if slot is None:
            self._flash(f"{item.item_class}: not a gear slot")
            return
        self.undo_stack.append((slot, before.get(slot)))
        if auto_setup:
            self.setup_until = max(self.setup_until, time.monotonic() + 5 * 60)
        self._recalc_and_save()
        miss = self._missing_slots()
        n = len(guide.GEAR_SLOTS) - 1 - len(miss)
        note = (f"{n} of {len(guide.GEAR_SLOTS) - 1} saved. Still to do: {', '.join(miss)}." if miss
                else "All gear saved. You're set: Ctrl+C anything to compare.")
        if not miss:
            self.setup_until = 0         # setup's done: from now on Ctrl+C only compares
        v = eng.Verdict("INFO", f"Saved as your {slot}", None, [], [], [note])
        self.overlay.show(item, v)
        if slot == "Weapon 1" and item.item_class in eng.WEAPON_CLASSES:
            self._weapon_set_card(item, slot)

    def _auto_filter(self):
        if self.settings.get("filter_made"):
            try:
                self._one_click_filter(quiet=True)
            except Exception:
                pass

    def _handle_equip(self, text):
        """Ctrl+Alt+C: 'I'm wearing this item now.'"""
        item = eng.parse_game_item(text)
        if item is None:
            return
        self._note_unknown(item)
        self._ensure_build()
        self._update_from_log()
        if not item.identified:
            self._flash("That item is unidentified: identify it first")
            return
        if not eng.CLASS_TO_SLOTS.get(item.item_class):
            self._flash(f"{item.item_class}: not something you wear")
            return
        if self._already_worn(item):
            slot = self._refresh_if_worn(item) or self._worn_slot(item)
            v = eng.Verdict("INFO", f"Already saved as your {slot}", None, [], [], ["Up to date."])
            self.overlay.show(item, v)
            return
        if eng.is_set_weapon(self.build, item):
            self._capture_set_weapon(item)
            return
        if self._slot_empty_for(item, wearing=True):
            self._capture(item)
            return
        self._equip(item, note="Saved with Ctrl+Alt+C. Wrong slot or item? Undo it on the My gear tab.")

    def _capture_set_weapon(self, item):
        """Ctrl+Alt+C on a weapon that isn't your main one: it's one of your other weapon sets (II, III)."""
        slot, prev = eng.capture_weapon_set(self.build, item)
        self.undo_stack.append(("set:" + slot, prev))
        self._recalc_and_save()
        main = self.build.slots.get("Weapon 1")
        notes = [f"Your main weapon (set I) stays {main.display if main else 'empty'}."]
        if prev:
            notes.append(f"Replaced {prev.display} in {slot}. Wrong one? Undo on the My gear tab.")
        v = eng.Verdict("INFO", f"Saved as your {slot}", None, [], [], notes)
        self.overlay.show(item, v)
        self._weapon_set_card(item, slot)

    def _weapon_set_card(self, item, slot):
        """Which weapon set is it in? The game doesn't say, so we guess and you can fix it with one click."""
        names = {"Weapon 1": "Set I (main)", "Weapon set II": "Set II", "Weapon set III": "Set III"}
        self.card.show(item.display[:46], [
            (f"Saved in {names[slot]}. Wrong set? Click the right one. Comparisons use the weapon of the "
             "same type, so a new spear is checked against your spear.", TEXT)],
            sub="Which weapon set is it in?", secs=20,
            choices=[(names[p], (lambda p=p: self._move_weapon(slot, p)), p == slot) for p in eng.WEAPON_PLACES])

    def _move_weapon(self, src, dst):
        if src == dst or not self.build:
            return
        if eng.swap_weapon_places(self.build, src, dst):
            self.undo_stack.append((f"swap:{src}|{dst}", None))
            self._recalc_and_save()
            moved = self.build.slots.get("Weapon 1") if dst == "Weapon 1" else self.build.weapon_sets.get(dst)
            self._flash(f"{moved.display if moved else 'Weapon'} is now in "
                        f"{'set I (main)' if dst == 'Weapon 1' else dst.replace('Weapon s', 's')}")

    def _move_weapon_menu(self, event=None):
        """My gear → Move weapon to…: put the selected weapon in set I, II or III."""
        if not self.build:
            return
        sel = self.slots_list.curselection()
        line = self.slots_list.get(sel[0])[3:] if sel else ""
        src = next((p for p in sorted(eng.WEAPON_PLACES, key=len, reverse=True) if line.startswith(p)), None)
        if src is None:
            self._flash("Pick Weapon 1 or a Weapon set line in the list first")
            return
        m = tk.Menu(self.root, tearoff=0, bg=BG2, fg=TEXT, activebackground=BRONZE, activeforeground="#fff3d6")
        for p, label in zip(eng.WEAPON_PLACES, ("Set I (main weapon)", "Set II", "Set III")):
            m.add_command(label=("● " if p == src else "   ") + label, command=lambda p=p: self._move_weapon(src, p))
        w = self.move_btn
        m.tk_popup(w.winfo_rootx(), w.winfo_rooty() + w.winfo_height())

    def _equip(self, item, note=None):
        b = self.build
        slot = eng.weakest_slot(b, item)
        if not slot:
            return
        self.undo_stack.append((slot, b.slots.get(slot)))
        b.slots[slot] = item
        self.dashboard.best.pop(slot, None)
        self._recalc_and_save()
        self._auto_filter()
        v = eng.Verdict("INFO", f"Now wearing it: saved as your {slot}", None, [], [],
                        [note or "Copied the same upgrade twice, so I took that as 'equipped'. "
                                 "Wrong? Undo it on the My gear tab."])
        self.overlay.show(item, v)

    def _undo_gear(self):
        if not self.undo_stack or not self.build:
            self._flash("Nothing to undo")
            return
        slot, prev = self.undo_stack.pop()
        if slot.startswith("swap:"):                     # undo moving a weapon between sets: swap back
            a_, b_ = slot[5:].split("|")
            eng.swap_weapon_places(self.build, a_, b_)
            slot = "weapon sets"
        elif slot.startswith("set:"):
            slot = slot[4:]
            if prev is None:
                self.build.weapon_sets.pop(slot, None)
            else:
                self.build.weapon_sets[slot] = prev
        elif prev is None:
            self.build.slots.pop(slot, None)
        else:
            self.build.slots[slot] = prev
        self._recalc_and_save()
        self._flash(f"Undone: {slot} restored")

    def _dedupe_slots(self):
        """Older versions could save the same charm/ring into several slots. Keep the first."""
        seen = []
        for s_ in ["Ring 1", "Ring 2", "Charm 1", "Charm 2", "Charm 3", "Flask 1", "Flask 2"]:
            it = self.build.slots.get(s_)
            if not it:
                continue
            key = (it.item_class, it.name, it.base) if it.item_class == "Charms" else \
                (it.item_class, it.name, it.base, tuple(it.mod_lines))
            if key in seen and it.rarity.lower() != "normal":
                del self.build.slots[s_]
            elif key in seen and it.item_class == "Charms":
                del self.build.slots[s_]
            else:
                seen.append(key)

    def _gear_count(self):
        if not self.build:
            return 0
        return sum(1 for s in self.build.slots if not s.startswith(("Flask", "Charm")))

    def _missing_slots(self):
        """Gear slots not saved yet. The off hand only counts if you use one (one-handed weapon, shield, quiver)."""
        have = self.build.slots if self.build else {}
        return [s_ for s_ in guide.GEAR_SLOTS if s_ != "Weapon 2" and s_ not in have]

    def _refresh_checklist(self, again=True):
        """My gear → Gear checklist: what's saved, what's missing, and whether setup is on."""
        if getattr(self, "check_text", None) is None:
            return
        miss = self._missing_slots()
        total = len(guide.GEAR_SLOTS) - 1
        if not miss:
            txt = f"✔ All {total} saved for this character."
        else:
            txt = f"Saved {total - len(miss)} of {total}. Still need: " + ", ".join(miss) + "."
        if self.build and "Weapon 2" not in self.build.slots:
            txt += "   Off hand (shield, quiver, second weapon): only if you use one."
        self.check_text.set(txt)
        left = int(self.setup_until - time.monotonic())
        if left > 0:
            self.setup_text.set(f"Setup is on: a plain Ctrl+C on what you're wearing fills an empty slot "
                                f"({max(1, left // 60)} min left).")
            self.setup_btn.configure(text="Done")
        else:
            self.setup_text.set("Ctrl+Alt+C on an item you're wearing saves it. Or start setup to fill the list "
                                "with plain Ctrl+C.")
            self.setup_btn.configure(text="Start setup")
        if again:
            self.root.after(15000, self._refresh_checklist)

    def _toggle_setup(self):
        if time.monotonic() < self.setup_until:
            self.setup_until = 0
            self._flash("Setup done: Ctrl+C now only compares. Ctrl+Alt+C saves what you wear.")
        else:
            self.setup_until = time.monotonic() + SETUP_MINUTES * 60
            self._flash("Setup on: hover each item you're wearing and press Ctrl+C. Don't check other items "
                        "until you click Done.", secs=8)
        self._refresh_checklist(again=False)

    def _pob_how(self):
        self.card.show("Import your gear from Path of Building", [
            ("1. Open Path of Building (the PoE2 version for PoE2, the original for PoE1).", TEXT),
            ("2. Import/Export Build → Import from: your account name → pick this character → Import "
             "(your character must be public in your account's privacy settings).", TEXT),
            ("3. Import/Export Build → Generate (or Share) → Copy the build code.", TEXT),
            ("4. Here: My gear → Import from Path of Building (paste).", TEXT),
            "---",
            ("All your gear is saved in one go. Do it again after big gear changes, or just Ctrl+Alt+C the new "
             "piece.", DIM),
            ("A pobb.in link to a build works too.", DIM)],
            sub="every slot at once", secs=90)

    def _pob_import(self):
        try:
            code = self.root.clipboard_get().strip()
        except tk.TclError:
            code = ""
        if not code or code.startswith("Item Class:") or len(code) < 40:
            self._pob_how()
            self._flash("Copy your build code in Path of Building first, then click Import again")
            return
        who = self.settings.get("current_char") or "this character"
        if self.build and self.build.slots and not messagebox.askyesno(
                "Exile Advisor", f"Replace {who}'s saved gear with the build you copied from Path of Building?"):
            return
        try:
            nb_ = eng.load_build_from_pob(code, getattr(self, "preset", None) and self.preset.get() or "Auto (from my gear)")
        except Exception as e:
            messagebox.showerror("Exile Advisor", f"That doesn't look like a Path of Building code or link:\n{e}")
            return
        if self.build:
            nb_.gems = self.build.gems or nb_.gems       # keep the skills you've already told us about
            nb_.plan, nb_.owned = self.build.plan, self.build.owned   # and your guides and counts
        self.build = nb_
        eng.save_build(self.build, BUILD_PATH)
        self.undo_stack = []
        self.setup_until = 0
        self._refresh_build_view()
        self._refresh_checklist(again=False)
        self._flash(f"Imported from Path of Building: {len(self.build.slots)} items saved for {who}")

    def _setup_active(self):
        """First-time setup: for a while after you start (or switch to) a character with little gear saved,
        a plain Ctrl+C on an item for an empty slot saves it as worn. After that only Ctrl+Alt+C saves gear,
        so checking items in your inventory or stash never changes what you wear."""
        return time.monotonic() < self.setup_until

    def _slot_empty_for(self, item, wearing=False):
        """Is there an empty slot this item would fill? wearing=True (Ctrl+Alt+C, "I'm wearing this") lets a
        one-handed weapon fill an empty off hand; a plain Ctrl+C only does that for the same weapon type."""
        slots = eng.slots_for(self.build, item, wearing=True)
        if not wearing and "Weapon 2" in slots and "Weapon 2" not in self.build.slots:
            w1 = self.build.slots.get("Weapon 1")
            if not w1 or w1.item_class != item.item_class:
                slots = [s_ for s_ in slots if s_ != "Weapon 2"]
        return bool(slots) and any(s not in self.build.slots for s in slots)

    def _already_worn(self, item):
        return self._worn_slot(item) is not None

    def _worn_slot(self, item):
        """The slot holding this exact item, or None. Same name and base isn't enough on its own (a second
        copy of a unique rolls differently), so the item's lines must match too, unless the saved copy is from an
        old version that didn't keep the full text."""
        for s_, it in list(self.build.slots.items()) + list(self.build.weapon_sets.items()):
            if (it.base == item.base and it.name == item.name and it.item_class == item.item_class
                    and (not it.raw or it.mod_lines == item.mod_lines)):
                return s_
        return None

    def _refresh_if_worn(self, item):
        """Copying an item you're wearing re-reads it, so items saved by older versions get updated."""
        for s_, it in self.build.slots.items():
            if (it.base == item.base and it.name == item.name and it.item_class == item.item_class
                    and (not it.raw or it.stats != item.stats)):
                self.build.slots[s_] = item
                self._recalc_and_save()
                return s_
        return None

    # ---- game log: level + class (also read when you press the hotkey)
    def _update_from_log(self):
        b = self.build
        path = auto.find_log(self.settings.get("log_path", ""), GAME)
        if path and path != self.settings.get("log_path"):
            self.settings["log_path"] = path
            self._save_settings()
        info = {}
        if path:
            try:
                st_ = os.stat(path)
                key = (st_.st_size, st_.st_mtime)
            except OSError:
                key = None
            if key and key == self._log_cache[:2]:
                info = self._log_cache[2]
            else:
                prev = self._log_cache[2] if self._log_cache[2] and self._log_cache[2].get("_path") == path else None
                info = auto.read_character(path, prev)
                if info:
                    info["_path"] = path
                self._log_cache = (key[0] if key else None, key[1] if key else None, info)
        if info and info.get("name") and self._seen_character(info["name"], info.get("cls", "")):
            if self.build:
                self._update_from_log()          # now for the character you're playing
            return
        p = b.profile if b.profile else {"auto": True}
        if info:
            if info.get("area") and info["area"] != self.area and not self.settings.get("watch_log", True):
                self._enter_area(info["area"], quiet=True)     # when the live watcher is on, it handles areas
            self.char_name = info.get("name") or self.char_name
            self.session.on_level(info["level"])
            last = int(self.settings.get("last_level_seen", 0) or 0)
            if last and info["level"] > last:
                crossed = [m for m in MILESTONES if last < m <= info["level"]]
                if crossed:
                    self.pending_tip = MILESTONES[max(crossed)]
            if info["level"] != last and int(self.settings.get("level_override", 0) or 0) <= info["level"]:
                self.settings["last_level_seen"] = info["level"]
                self._save_settings()
            b.level = info["level"]
            p["cls"] = info["cls"]
            p["level_source"] = "log"
            b.name = f"{info['name']} · {info['cls']} lvl {info['level']}"
            self._apply_level_override(b, info)
        elif p.get("level_source") != "entered":
            seen = int(self.settings.get("last_level_seen", 0) or 0)
            if seen:                  # the log was rotated or cleared: use the last level I read from it
                b.level = seen
                p["level_source"] = "log"
            else:
                b.level = auto.estimated_level(b)
                p["level_source"] = "estimate"
            self._apply_level_override(b, {})
        b.profile = p

    def _apply_level_override(self, b, info):
        """A level you set by hand (e.g. you levelled on console, which this PC's log never sees) wins until
        the log shows a higher level from playing here."""
        ov = int(self.settings.get("level_override", 0) or 0)
        if not ov:
            return
        if info.get("level", 0) >= ov:
            self.settings.pop("level_override", None)       # caught up: the log is right again
            self._save_settings()
            return
        b.level = ov
        b.profile = b.profile or {"auto": True}
        b.profile["level_override"] = True
        name = info.get("name")
        b.name = f"{name} · {info.get('cls', '')} lvl {ov}" if name else b.name

    def _set_level(self):
        cur = self.build.level if self.build else 1
        lvl = simpledialog.askinteger(
            "Exile Advisor", "Your character's level (as shown in the game's Character panel).\n\n"
            "Only needed if you levelled somewhere this PC's log can't see, like on console.\n"
            "Once you level up here, I go back to reading it from the game.",
            initialvalue=cur, minvalue=1, maxvalue=100, parent=self.root)
        if not lvl:
            return
        self.settings["level_override"] = lvl
        self.settings["last_level_seen"] = max(int(self.settings.get("last_level_seen", 0) or 0), lvl)
        self._save_settings()
        if self.build:
            self._log_cache = (None, None, self._log_cache[2])
            self._update_from_log()
            if not self.settings.get("weights_locked"):
                guide.recompute_weights(self.build)
            eng.save_build(self.build, BUILD_PATH)
        self._refresh_build_view()
        self._flash(f"Level set to {lvl}. Your loot filter strictness and gear targets follow it.")
        if self.settings.get("filter_made"):
            self._one_click_filter(quiet=True)

    def _pick_log(self):
        path = filedialog.askopenfilename(title=f"Find {GAME_NAME}'s logs\\Client.txt",
                                          filetypes=[("Client.txt", "Client.txt"), ("Text", "*.txt")])
        if path:
            self.settings["log_path"] = path
            self._save_settings()
            self._ensure_build()
            self._log_cache = (None, None, {})
            self._update_from_log()
            self._recalc_and_save()

    def _toggle_advanced(self):
        if self.adv_frame.winfo_ismapped():
            self.adv_frame.pack_forget()
        else:
            self.adv_frame.pack(fill="both", expand=True)

    def _toggle_override(self):
        if self.override_frame.winfo_ismapped():
            self.override_frame.pack_forget()
        else:
            p = (self.build.profile if self.build else {}) or {}
            self.p_cls.set(p.get("cls", "")); self.p_style.set(p.get("style", ""))
            self.p_elem.set(p.get("element", "")); self.p_def.set(p.get("defence_resolved") or p.get("defence", ""))
            self.override_frame.pack(fill="x", pady=6)

    def _auto_profile(self):
        b = self._ensure_build()
        keep = {k: b.profile.get(k) for k in ("level_source", "cls") if (b.profile or {}).get(k)}
        b.profile = {"auto": True, **keep}
        self.settings["weights_locked"] = False
        self._recalc_and_save()
        self._flash("Back to automatic detection")

    def _base_filter_choices(self):
        """NeverSink, then every filter already in the game's folder (other than ours and NeverSink's), then
        'pick a file' and 'none'."""
        found = []
        if os.path.isdir(GAME_DIR):
            for f in sorted(os.listdir(GAME_DIR), key=str.lower):
                if f.lower().endswith(".filter") and f.lower() != "exileadvisor.filter" \
                        and not f.startswith("NeverSink's filter"):
                    found.append("Your filter: " + f[:-7])
        return ["NeverSink (recommended)"] + found + ["Another filter file…", "None"]

    def _filter_opts_changed(self):
        base = self.f_base.get()
        if base == "Another filter file…":
            self.f_base.set(self.settings.get("f_base", "NeverSink (recommended)"))
            self._pick_filter()
            return
        if base.startswith("Your filter: "):
            cand = os.path.join(GAME_DIR, base[len("Your filter: "):] + ".filter")
            if os.path.isfile(cand):        # a file picked from elsewhere keeps its own path
                self.settings["base_filter"] = cand
        for k, var in (("f_base", self.f_base), ("f_strict", self.f_strict), ("f_style", self.f_style),
                       ("f_theme", self.f_theme), ("f_sounds", self.f_sounds), ("f_hide", self.f_hide),
                       ("use_unid_tier", self.unid_var), ("f_plan", self.f_plan)):
            self.settings[k] = var.get()
        self._save_settings()
        lvl = self.build.level if self.build else 1
        chosen = lf.STRICT_LABELS.get(self.f_strict.get()) or lf.auto_strictness(lvl)
        self.strict_hint.configure(text=f"→ {chosen.split('-', 1)[1].title()}"
                                        + ("  (picked for your level)" if self.f_strict.get().startswith("Auto") else ""))
        have = lf.find_neversink(NS_DIR, "1-REGULAR", "Default")
        self.ns_status.configure(text="NeverSink: downloaded" if have else "NeverSink: not downloaded yet")
        self._draw_theme_preview()

    def _draw_theme_preview(self):
        c = self.theme_prev
        c.delete("all")
        c.update_idletasks()
        theme = lf.THEMES.get(self.f_theme.get(), lf.THEMES["Exile Magenta"])
        samples = ["Chase: your base, top tier", "Your weapon type", "Your armour type", "Crafting base"]
        x = px(10)
        for (text, border, bg, beam, icon), label, size in zip(theme, samples, (12, 11, 10, 9)):
            col = lambda t: "#%02x%02x%02x" % t[:3]  # noqa: E731
            item = c.create_text(0, 0, text=label, font=(F, size, "bold"), fill=col(text), anchor="w")
            x0, y0, x1, y1 = c.bbox(item)
            w = x1 - x0 + px(16)
            c.delete(item)
            y = px(32)
            c.create_rectangle(x, y - px(14), x + w, y + px(14), fill=col(bg), outline=col(border), width=2)
            c.create_text(x + px(8), y, text=label, font=(F, size, "bold"), fill=col(text), anchor="w")
            x += w + px(12)

    def _download_neversink(self, announce=False):
        self.ns_status.configure(text="Downloading NeverSink from GitHub…")
        self.root.update_idletasks()
        try:
            saved = lf.download_neversink(NS_DIR)
        except Exception as e:
            self.ns_status.configure(text="Download failed")
            messagebox.showerror("Exile Advisor", f"Couldn't download NeverSink's filter:\n{e}\n\n"
                                 "You can get it from filterblade.xyz and pick it with 'Pick my own file…'.")
            return False
        self.ns_status.configure(text=f"NeverSink: downloaded ({len(saved)} files)")
        if announce:
            messagebox.showinfo("Exile Advisor", f"Got NeverSink's latest filter ({len(saved)} versions).")
        return True

    def _one_click_filter(self, quiet=False):
        b = self._ensure_build()
        if self._gear_count() == 0:
            if not quiet:
                messagebox.showinfo("Exile Advisor", "Ctrl+C a few of the items you're wearing first, so I know your build.")
            return
        mode = self.settings.get("f_base", "NeverSink (recommended)")
        folder = GAME_DIR if os.path.isdir(GAME_DIR) else APP_DIR
        base_path = ""
        if mode.startswith("NeverSink"):
            strict = lf.STRICT_LABELS.get(self.settings.get("f_strict", "Auto (by my level)")) or \
                lf.auto_strictness(b.level or 1)
            style = self.settings.get("f_style", "Default")
            base_path = lf.find_neversink(NS_DIR, strict, style)
            if not base_path and not quiet:
                if self._download_neversink():
                    base_path = lf.find_neversink(NS_DIR, strict, style)
            elif not base_path and quiet and not getattr(self, "_ns_bg", False):
                # written from a hotkey or a gear change: fetch NeverSink in the background, then redo it
                self._ns_bg = True
                self._ns_result = None

                def work():
                    try:
                        lf.download_neversink(NS_DIR)
                        self._ns_result = "updated"
                    except Exception as e:
                        self._ns_result = "error:" + str(e)[:80]
                threading.Thread(target=work, daemon=True).start()
                self._poll_patch(time.strftime("%Y-%m-%d"))
        elif mode.startswith("My own") or mode.startswith("Your filter"):
            base_path = self.settings.get("base_filter", "")
            if os.path.basename(base_path).lower() == "exileadvisor.filter":
                base_path = ""
        base_text = ""
        if base_path and os.path.isfile(base_path):
            with open(base_path, encoding="utf-8", errors="replace") as f:
                base_text = f.read()
        out = os.path.join(folder, "ExileAdvisor.filter")
        lf.write_filter(out, b, b.profile, base_text, os.path.basename(base_path) if base_path else "",
                        theme=self.settings.get("f_theme", "Exile Magenta"),
                        sounds=self.settings.get("f_sounds", True), hide_offbuild=self.settings.get("f_hide", True),
                        use_unid_tier=self.settings.get("use_unid_tier", True), plan_wants=self._plan_filter_wants())
        self.settings["filter_made"] = True
        self._save_settings()
        if not quiet:
            on_top = f"on top of {os.path.basename(base_path)}" if base_path else "(build rules only)"
            messagebox.showinfo("Exile Advisor", f"Loot filter written {on_top}.\n\n"
                                "In game: Options → Game → Item Filter → pick 'ExileAdvisor'.")
        else:
            self._flash("Loot filter updated for your new gear (re-pick it in the game's filter menu to load it)")

    def _refresh_home(self):
        if not hasattr(self, "home_rows"):
            return
        self._draw_banner()
        OK, BAD, INFO = ("✔", UP), ("⚠", WARN), ("◆", DIM)
        b = self.build
        rows = []
        if not b or not self._gear_count():
            rows = [(INFO, "Hover each item you're wearing in game and press Ctrl+C. I'll work out your "
                           "build, level and what to upgrade from that."), (INFO, ""), (INFO, ""), (INFO, "")]
        else:
            p = b.profile or {}
            src = "from your gear" if p.get("auto", True) else "your correction"
            rows.append((OK, f"{auto.describe(b)}   ({src})"))
            if self.settings.get("level_override"):
                rows.append((OK, f"{b.name}   (level you set; the game's log takes over when you level up here)"))
            elif p.get("level_source") == "log":
                rows.append((OK, f"{b.name}   (from the game's log)"))
            else:
                rows.append((BAD, f"Level about {b.level}, estimated from gear: use Find game log… or Set my level…"))
            missing = self._missing_slots()
            total = len(guide.GEAR_SLOTS) - 1
            stale = [s_ for s_, it in b.slots.items() if not it.raw and not s_.startswith(("Flask", "Charm"))]
            if missing:
                rows.append((BAD, f"Gear: {total - len(missing)} of {total} saved. Ctrl+Alt+C your "
                                  f"{', '.join(missing)} to add {'it' if len(missing) == 1 else 'them'}."))
            elif stale:
                rows.append((BAD, f"Gear: {total} of {total}. Ctrl+C your {', '.join(stale[:3])}"
                                  f"{'…' if len(stale) > 3 else ''} once to refresh."))
            else:
                rows.append((OK, f"Gear: all {total} saved"))
            res, entered = guide._res_status(b)
            if res:
                k, lab, cur = min(res, key=lambda r: r[2])
                rows.append((BAD if cur < 40 else OK,
                             f"Weakest resistance: {lab} {cur:g}%   ({'character sheet' if entered else 'from gear'})"))
            else:
                rows.append((INFO, ""))
        for (mk, tv), ((mark, col), text) in zip(self.home_rows, rows):
            mk.configure(text=mark if text else "", fg=col)
            tv.set(text)
        self._refresh_next_up()
        if hasattr(self, "shell"):
            sub = f"{b.name}  ·  v{VERSION}" if b and self._gear_count() else f"v{VERSION}"
            self.shell.set_sub(sub)

    def _refresh_next_up(self):
        """Home's 'Next up' card: the same fix-first items and top slots as Gear Goals, in short."""
        card = getattr(self, "next_card", None)
        if card is None:
            return
        for w in card.body.winfo_children():
            w.destroy()
        b = self.build
        wl = px(820)
        if not b or self._gear_count() < 3:
            tk.Label(card.body, text="First time? Hover each item you're wearing and press Ctrl+C (the first 10 "
                                     "minutes fill empty slots), or import your gear from Path of Building on the "
                                     "My gear tab. This card then fills in with what to fix first.",
                     bg=BG2, fg=TEXT, font=(F, 10), wraplength=wl, justify="left").pack(anchor="w")
            return
        G = guide.slot_goals(b)
        for kind, a in coach.coach_steps(b, self._here_card(), limit=3):
            tk.Label(card.body, text=("⚠  " if kind == "fix" else "◆  ") + a, bg=BG2,
                     fg=WARN if kind == "fix" else TEXT, font=(F, 10, "bold" if kind == "fix" else "normal"),
                     wraplength=wl, justify="left").pack(anchor="w", pady=1)
        for d in G["slots"][:5]:
            r = tk.Frame(card.body, bg=BG2); r.pack(fill="x", pady=(3, 0))
            tk.Label(r, text=("★ " if d["priority"] <= 2 else "◆ ") + d["slot"], bg=BG2,
                     fg=MAGENTA if d["priority"] <= 2 else GOLD, font=(F, 10, "bold")).pack(side="left")
            wants = "  ·  ".join(f"{x['label']} {x['aim']:g}+" for x in d["wants"][:3])
            if wants:
                tk.Label(r, text="   look for: " + wants, bg=BG2, fg=MOD_BLUE, font=(F, 9)).pack(side="left")
        tk.Label(card.body, text="Full list: Show gear goals, or Ctrl+Shift+E → Gear goals", bg=BG2, fg=FAINT,
                 font=(F, 8, "italic")).pack(anchor="w", pady=(4, 0))

    def _recalc_and_save(self):
        b = self.build
        self.settings["preset"] = self.preset.get()
        self._save_settings()
        if not self.settings.get("weights_locked"):
            guide.recompute_weights(b)
        eng.save_build(b, BUILD_PATH)
        self._refresh_build_view()
        self.goals.refresh(b)

    def _save_stats(self):
        b = self._ensure_build()
        def num(k):
            t = self.stat_vars[k].get().strip().replace("%", "")
            try:
                return float(t) if t else None
            except ValueError:
                return None
        eng.set_manual_stats(b, num("level"),
                             {k: num(k) for k in ("fire_res", "cold_res", "lightning_res", "chaos_res")},
                             {k: num(k) for k in ("str", "dex", "int")})
        for key, pob in (("unspent", "UnspentPoints"), ("spirit", "SpareSpirit")):
            v = num(key)
            if v is None:
                b.player_stats.pop(pob, None)
            else:
                b.player_stats[pob] = v
        if "capacity" in self.stat_vars:
            raw = self.stat_vars["capacity"].get().strip()
            cap = gems.parse_capacity(raw)
            if raw and not cap:
                self._flash("Support capacity: type it like 4/7 3/5 1/6 (Str Dex Int)")
            gems.set_capacity(b, cap)
        if num("level"):
            b.profile = {**(b.profile or {"auto": True}), "level_source": "entered"}
        b.name = f"My character lvl {b.level}"
        self._recalc_and_save()
        self._flash("Stats saved")

    def _remove_slot(self):
        if not self.build or not self.slots_list.curselection():
            return
        line = self.slots_list.get(self.slots_list.curselection()[0])[3:]
        for s in eng.WEAPON_SET_SLOTS:
            if line.startswith(s) and s in self.build.weapon_sets:
                self.undo_stack.append(("set:" + s, self.build.weapon_sets.pop(s)))
                self._recalc_and_save()
                return
        for s in list(self.build.slots):
            if line.startswith(s.ljust(12)):
                self.undo_stack.append((s, self.build.slots[s]))
                del self.build.slots[s]
                break
        self._recalc_and_save()

    def _clear_gear(self):
        if self.build and messagebox.askyesno("Exile Advisor", "Remove all captured gear?"):
            self.build.slots.clear()
            self._recalc_and_save()

    def _auto_weights(self):
        self.settings["weights_locked"] = False
        if self.build:
            self._recalc_and_save()
        self._flash("Weights recalculated from your gear")

    # ---- profile (Start here tab)
    def _save_profile(self):
        if not self.p_cls.get() or not self.p_style.get():
            messagebox.showinfo("Exile Advisor", "Pick at least a class and how you deal damage.")
            return
        b = self._ensure_build()
        old = b.profile or {}
        b.profile = {"cls": self.p_cls.get(), "style": self.p_style.get(),
                     "element": self.p_elem.get() or "Mixed / not sure",
                     "defence": self.p_def.get() or "Auto (from my gear)", "auto": False,
                     "level_source": old.get("level_source", "estimate")}
        b.char_class = b.profile["cls"]
        self.settings["weights_locked"] = False
        self._recalc_and_save()
        self._flash("Profile saved - stat priorities, goals and build basics updated")

    def _refresh_basics(self):
        t = self.basics_txt
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not self.build or not self.build.profile:
            t.insert("end", "Hover each item you're wearing in game and press Ctrl+C: tips for your build appear here.\n", "b")
        else:
            t.insert("end", "Your build\n", "title")
            for head, tips in guide.build_basics(self.build.profile, self.build):
                t.insert("end", head + "\n", "h")
                for tip in tips:
                    t.insert("end", "◆  " + tip + "\n", "b")
        t.insert("end", "\nBasic strategy\n", "title")
        for head, tips in guide.STRATEGY:
            t.insert("end", head + "\n", "h")
            for tip in tips:
                t.insert("end", "◆  " + tip + "\n", "b")
        t.insert("end", "\nClasses at a glance\n", "title")
        t.insert("end", "PoE2 1.0: ten classes. Any class can use any weapon; these are each class's natural fit.\n",
                 "dim")
        my_cls = (self.build.profile or {}).get("cls", "") if self.build else ""
        for name, attrs, weapon, play, want in guide.class_overviews(my_cls):
            t.insert("end", name + "\n", "h")
            t.insert("end", f"{weapon}  ·  {attrs}\n", "dim")
            t.insert("end", "◆  " + play + "\n", "b")
            t.insert("end", "◆  Look for: " + want + "\n", "b")
        t.insert("end", "\nBosses\n", "title")
        if self.boss_cards:
            t.insert("end", "A card like this pops up when you enter the boss's area (Settings can turn it off).\n", "dim")
            for c in sorted(self.boss_cards, key=lambda c: (c.get("act") or 99, c["area"][0])):
                t.insert("end", c["name"] + "\n", "h")
                t.insert("end", (f"Act {c['act']}  ·  " if c.get("act") else "") + c["area"][0] + "\n", "dim")
                for w_ in c["watch"]:
                    t.insert("end", "◆  " + w_ + "\n", "b")
                if c["bring"]:
                    t.insert("end", "◆  Bring: " + ", ".join(c["bring"]) + "\n", "b")
        else:
            t.insert("end", "When you walk into a boss's area, a short card shows what to watch for and what to "
                            "bring. You can add your own in bosses.json in your data folder.\n", "dim")
        t.insert("end", "\nLevel reminders\n", "title")
        t.insert("end", "These pop up once as you reach each level.\n", "dim")
        for lvl in sorted(MILESTONES):
            t.insert("end", "◆  " + MILESTONES[lvl].lstrip("★ ") + "\n", "b")
        t.configure(state="disabled")

    def _save_weights(self):
        if not self.build:
            return
        w = {}
        for line in self.weights_txt.get("1.0", "end").splitlines():
            parts = line.split("#")[0].split()
            if len(parts) >= 2 and parts[0] in eng.STATS:
                try:
                    w[parts[0]] = float(parts[1])
                except ValueError:
                    pass
        self.build.weights = w
        self.settings["weights_locked"] = True   # keep your edits; "Auto weights" undoes this
        self._save_settings()
        eng.save_build(self.build, BUILD_PATH)
        self._refresh_build_view()
        self._flash("Weights saved")

    def _pick_filter(self):
        p = filedialog.askopenfilename(initialdir=GAME_DIR if os.path.isdir(GAME_DIR) else None,
                                       filetypes=[("PoE filter", "*.filter"), ("All", "*.*")])
        if p:
            self.base_filter.set(p)
            self.settings["base_filter"] = p
            self.f_base.set("Your filter: " + os.path.splitext(os.path.basename(p))[0])
            self._filter_opts_changed()

    def _copy_vendor(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.vendor_var.get())
        self._flash("Copied search string")

    def _read_clip(self):
        try:
            return self.root.clipboard_get()
        except tk.TclError:
            return ""

    def _quest_name(self, text):
        """The name on a copied quest item, or ''."""
        head = text.split("--------")[0]
        if not re.search(r"Item Class:\s*Quest Items", head):
            return ""
        names = [ln.strip() for ln in head.splitlines() if ln.strip() and ":" not in ln]
        return names[-1] if names else ""

    def _handle(self, text, force=False):
        if GAME == "poe2" and self.sweep.on and self.build is not None:
            got = self.sweep.take(owned_mod.ensure(self.build), text, in_combat=self.in_combat())
            if got:
                eng.save_build(self.build, BUILD_PATH)
                self._refresh_owned_grid()
                self._flash(f"Sweep: {self.sweep.count} counted · last: {got}", secs=4)
                return
            if got is None and self.in_combat():
                self._flash("Stash sweep is paused out of town: copies aren't counted", secs=4)
        q = self._quest_name(text) if GAME == "poe2" else ""
        if q:
            hit = lookup.quest_item(q)
            if hit:
                self.card.show(hit[0], colour_lines(lookup.quest_lines(*hit)), sub="quest item", secs=None,
                               link=("More on the wiki (opens your browser)", lookup.wiki_search(hit[0])))
            else:
                self.card.show(q, [("I don't have a note for this quest item yet.", TEXT)], sub="quest item",
                               secs=12, link=("Search the wiki (opens your browser)", lookup.wiki_search(q)))
            return
        g_ = gems.parse_gem_text(text) if GAME == "poe2" else None
        if g_:
            self._handle_gem(g_)
            return
        item = eng.parse_game_item(text)
        if item is not None:
            self._note_unknown(item)
        if item is None:
            if force:
                messagebox.showinfo("Exile Advisor", f"Clipboard doesn't hold a {GAME_SHORT} item.\n"
                                                     "Hover an item in game and press Ctrl+C.")
            return
        if not self.capture_var.get() and self._show_currency_value(item):
            return
        if GAME == "poe2" and not self.capture_var.get() and self._soul_core_card(item):
            return
        self._ensure_build()
        self._update_from_log()          # one read of the game log per key press
        if self.capture_var.get():
            self._capture(item)
            return
        # Something you already wear? Re-read it (fixes items saved by older versions), never duplicate it.
        worn = item.identified and self._already_worn(item)
        if worn:
            refreshed = self._refresh_if_worn(item)
            if refreshed:
                self._flash(f"Updated your saved {refreshed} with the full item details")
            self._show_worn(item)             # comparing it with itself would only say "SIDEGRADE"
            return
        # An empty slot means "this is what I'm wearing"
        elif item.identified and self._slot_empty_for(item) and self._setup_active() and (
                self._gear_count() < 10 or item.item_class in ("Life Flasks", "Mana Flasks", "Charms")):
            self._capture(item, auto_setup=True)
            return
        # Same UPGRADE item copied twice within 3 minutes = you equipped it
        now = time.monotonic()
        prev, self.last_copy = self.last_copy, (text, now, False)
        if (self.settings.get("copy_twice_equip", False)                 # off by default: re-checking an item
                and prev and prev[0] == text and prev[2] and now - prev[1] < 180 and item.identified
                and eng.CLASS_TO_SLOTS.get(item.item_class) and not self._already_worn(item)):
            self._equip(item)
            return
        v = guide.evaluate(item, self.build)
        if v.label.startswith("UPGRADE"):
            self.last_copy = (text, time.monotonic(), True)    # only upgrades can be "equipped" by copying twice
            again = " (or Ctrl+C it again)" if self.settings.get("copy_twice_equip", False) else ""
            v.warnings.append(f"Put it on? Then press Ctrl+Alt+C on it{again} and I'll save it as your gear.")
        now = time.monotonic()
        if not self.settings.get("log_path") and now - self.last_check > 20 * 60:
            self.dashboard.best.clear()          # no log: treat a long gap as a new area
        self.last_check = now
        if v.label.startswith("UPGRADE") and v.pct:
            slot = eng.weakest_slot(self.build, item)
            if self.sweep.on:
                self.sweep.note_gear(slot, v.pct, item.display)
            prev = self.dashboard.best.get(slot)
            if slot and (not prev or v.pct > prev[0]):
                self.dashboard.best[slot] = (v.pct, item.display, rarity_color(item))
                v.warnings.insert(0, f"Best {slot} you've found in this area so far")
        if self.pending_tip:
            v.warnings.insert(0, self.pending_tip)
            self.pending_tip = None
        cr = self._craft_check(item)
        if cr:
            v.craft_flag = (cr["kind"], cr["headline"])
        v.plan_needs = self._plan_needs(item)
        if v.plan_needs and v.tag in ("DISENCHANT", "SALVAGE", "SELL", "DUMP"):
            v.tag, v.tag_reason = "KEEP", "your Build Plan uses it"
        self.dashboard.record(item, v, self.build)
        self.session.on_check(v.label, v.pct, item.display)
        if hasattr(self, "sess_text"):
            self._refresh_session_card(again=False)
        if not self.dashboard.visible:   # panel open = it updates there, no extra popup
            self.overlay.show(item, v)
        if cr:
            self._show_craft_card(item, cr)
            self._remember_flag(item, cr)
        else:
            self._unique_card(item, v)

    # ---------------- Crafting & Selling
    def _plan_needs(self, item):
        """Lines from your Build Plan about this item ('Your plan uses this unique...'), or []."""
        if GAME != "poe2" or not self.settings.get("plan_hints", True) or self.build is None \
                or not getattr(self.build, "plan", None):
            return []
        try:
            return plan_mod.item_needs(self.build.plan, self.build, item, self._char_level())
        except Exception:
            import traceback
            log_error("plan needs", traceback.format_exc())
            return []

    def _craft_check(self, item):
        """Is this item worth crafting or selling? None if not (or if the alerts are off / PoE1)."""
        if GAME != "poe2" or not self.settings.get("craft_alerts", True):
            return None
        try:
            cr = craft.assess(item, ssf=self.settings.get("ssf", False),
                              league=self._trade_league(),
                              strictness=self.settings.get("value_strictness", "Normal"))
        except Exception:
            import traceback
            log_error("craft check", traceback.format_exc())
            return None
        return cr if cr.get("kind") else None

    def _show_craft_card(self, item, cr):
        lines = craft_lines(cr) + self._step_prices(cr.get("steps") or [])
        self.card.show(item.display[:46], lines, sub=cr["headline"], secs=60,
                       link=("💰 Price check on the trade site (opens your browser)", cr["trade_url"])
                       if cr.get("trade_url") else None)

    def show_craft_guide(self):
        lines = []
        for head, body in craft.GUIDE:
            if lines:
                lines.append("---")
            lines.append((head, GOLD, True))
            for ln in body:
                lines.append((ln, TEXT))
        self.card.show("Crafting & selling", lines, sub="spot it, craft it, price it, gamble", secs=120)

    # ---------------- GGG's public feeds: Currency Exchange prices and the castle war (PoE2)
    def _feeds_on(self):
        return GAME == "poe2" and self.settings.get("ggg_feeds", True)

    def _feed_league(self):
        return self._trade_league()

    def _trade_league(self):
        """This game's trade league (Settings), or its current league."""
        return (self.settings.get("trade_league") or craft.DEFAULT_LEAGUES.get(GAME, craft.DEFAULT_LEAGUE)).strip()

    def _unique_card(self, item, v):
        """A unique, wearable or not: say how to find out what it's worth (the trade site, in your browser)."""
        if (item.rarity or "").lower() != "unique" or not item.identified or not self.settings.get("craft_alerts", True):
            return
        if self.settings.get("ssf", False):
            lines = [("You play SSF, so no trading: keep it if another character could use it, otherwise sell it "
                      "to a vendor or disenchant it.", TEXT)]
            self.card.show(item.display[:46], lines, sub="Unique", secs=20)
            return
        lines = [("Uniques can be worth a lot even if you can't use them. See what it sells for before you "
                  "vendor it.", TEXT),
                 (f"Searches {self._trade_league()} for “{item.name}”, cheapest first. Ignore listings far "
                  "below the rest: compare a few.", DIM)]
        self.card.show(item.display[:46], lines, sub="Unique: worth a price check", secs=40,
                       link=("💰 Price check on the trade site (opens your browser)",
                             craft.unique_trade_url(item, self._trade_league(), GAME)))

    def _load_prices(self):
        """Last hour's prices saved on disk, so values show instantly after a restart."""
        try:
            with open(MARKET_PATH, encoding="utf-8") as f:
                r = json.load(f)
            return r if r.get("league") == self._feed_league() else None
        except (OSError, ValueError):
            return None

    def _prices(self, then=None, force=False):
        """The latest prices we have (may be None). Fetches a newer hour in the background, at most once per
        hour and only while the feeds are on; `then` runs on the UI thread when new prices arrive."""
        if not self._feeds_on():
            return None
        if self.prices is None:
            self.prices = self._load_prices()
        r = self.prices
        now = time.time()
        fresh = r and r.get("league") == self._feed_league() and r.get("hour", 0) >= market.last_hour(now)
        if (fresh and not force) or self.prices_busy or now < self.prices_next_try:
            return r
        self.prices_busy = True
        league, box = self._feed_league(), {}

        def work():
            try:
                box["r"] = market.fetch_rates(league, VERSION)
            except market.Busy as e:
                box["wait"] = e.retry_after
            except Exception as e:      # offline / GGG down: keep what we have, try again later
                box["err"] = str(e)
        threading.Thread(target=work, daemon=True).start()

        def poll(tries=0):
            if not box and tries < 120:
                self.root.after(500, lambda: poll(tries + 1))
                return
            self.prices_busy = False
            got = box.get("r")
            if got:
                self.prices = got
                self.prices_next_try = time.time() + 300
                try:
                    with open(MARKET_PATH, "w", encoding="utf-8") as f:
                        json.dump(got, f)
                except OSError:
                    pass
                if then:
                    then()
                if then != self._trade_refresh:
                    self._trade_refresh()
            else:
                self.prices_next_try = time.time() + (box.get("wait") or 600)
                if then and r is None:
                    then()
        poll()
        return r

    def _step_prices(self, steps):
        r = self._prices()
        if not r:
            return []
        out = []
        for name in market.currencies_in(steps):
            if name == "Exalted Orb":          # prices are in Exalts already
                continue
            p = market.item_price(r, name)
            if p:
                out.append((f"{name}: {market.value_text(p[0], r.get('div'))}", TEXT))
        if not out:
            return []
        return ["---", ("What those cost now (GGG's exchange, last hour)", GOLD, True)] + out

    def _soul_core_card(self, item):
        """A copied Soul Core (no price shown): what it's for, with an Add button. False if it isn't one."""
        got = owned_mod.read_copy(item.raw)
        sc = lookup.soul_core(got[1]) if got and got[0] == "item" else None
        if not sc:
            return False
        self._ensure_build()
        have = owned_mod.ensure(self.build)["items"].get(got[1], 0)
        self.card.show(sc[0], colour_lines(lookup.soul_core_lines(*sc)), sub="soul core", secs=20,
                       link=(lookup.SRC_CORE_LIST[0] + " (opens your browser)", lookup.SRC_CORE_LIST[1]),
                       choices=[(f"＋ Add {got[2]} to What I have ({have})", lambda g=got: self._owned_add_copy(g),
                                 False)])
        return True

    def _show_currency_value(self, item):
        """Copied a currency (or omen, rune, uncut gem...)? Show what it's worth. False if we can't price it."""
        if not self._feeds_on() or item.rarity not in ("Currency", "Normal", "Gem") or eng.CLASS_TO_SLOTS.get(item.item_class):
            return False
        r = self._prices()
        p = market.item_price(r, item.name or item.base)
        if not p:
            return False
        each, traded = p
        n = market.stack_size(item.raw)
        lines = []
        div = r.get("div") or 0
        if div and each * n >= div * float(self.settings.get("value_alert_div", 0.5)):
            lines.append(("💰 Valuable: keep it or sell it, don't vendor it", "#ffd24a", True))
            chime(self.settings)
        if n > 1:
            lines.append((f"Your stack of {n}: {market.value_text(each * n, r.get('div'))}", GOLD, True))
        lines.append((f"Each: {market.value_text(each, r.get('div'))}", TEXT if n > 1 else GOLD, n <= 1))
        if r.get("div") and each < r["div"] * 0.8 and r.get("chaos"):
            lines.append((f"= {each / r['chaos']:.2f} Chaos Orbs each".replace(".00 ", " "), DIM))
        lines.append("---")
        sc = lookup.soul_core(item.name or item.base) if GAME == "poe2" else None
        if sc:
            lines.append((f"Weapon: {sc[1][0]}  ·  armour: {sc[1][1]}", TEXT))
        lines.append((f"{traded:,} traded on the Currency Exchange, {market.hour_text(r['hour'])}.", DIM))
        lines.append(("An hour's average: real offers can be higher or lower.", DIM))
        got = owned_mod.read_copy(item.raw) if GAME == "poe2" else None
        choices = None
        if got and got[0] == "item" and self.build is not None:
            have = owned_mod.ensure(self.build)["items"].get(got[1], 0)
            choices = [(f"＋ Add {got[2]} to What I have ({have})", lambda g=got: self._owned_add_copy(g), False)]
        self.card.show(item.name or item.base, lines, sub=f"{r['league']} · GGG's Currency Exchange", secs=12,
                       choices=choices)
        return True

    def show_prices(self):
        if GAME != "poe2":
            self._flash("Currency prices are for PoE2 for now")
            return
        if not self.settings.get("ggg_feeds", True):
            self._flash("GGG's price and castle feeds are off (Settings)")
            return
        r = self._prices(then=self.show_prices)
        if not r:
            if self.prices_busy:
                self.card.show("Currency prices", [("Getting last hour's prices from GGG…", DIM)], secs=8)
            else:
                self.card.show("Currency prices", [("Couldn't get prices from GGG right now. Try again in a few minutes.", WARN)], secs=10)
            return
        col = {"gold": GOLD, "text": TEXT, "dim": DIM, "up": UP, "warn": WARN}
        lines = [x if x == "---" else (x[0], col[x[1]], x[2]) for x in market.price_lines(r)]
        lines.append("---")
        lines.append((f"Each hour's average price on the in-game Currency Exchange, {market.hour_text(r['hour'])}. "
                      "Copy any currency with Ctrl+C to see its value.", DIM))
        self.card.show("Currency prices", lines, sub=f"{r['league']} · from GGG's Currency Exchange", secs=90)

    def show_castles(self):
        if GAME != "poe2":
            self._flash("The castle war is PoE2 only")
            return
        if not self.settings.get("ggg_feeds", True):
            self._flash("GGG's price and castle feeds are off (Settings)")
            return
        now = time.time()
        if self.castles and now - self.castles[0] < 120 and self.castles[2] == self._feed_league():
            return self._castle_card(self.castles[1])
        if self.castles_busy:
            return
        if now < self.castles_next_try:
            self._flash("GGG asked for a short break: try the castle card again in a few minutes")
            return
        self.castles_busy = True
        league, box = self._feed_league(), {}
        self.card.show("Castle War", [("Getting the castle map from GGG…", DIM)], secs=8)

        def work():
            try:
                box["r"] = market.fetch_castles(league, VERSION)
            except market.Busy as e:
                box["wait"] = e.retry_after
            except Exception as e:
                box["err"] = str(e)
        threading.Thread(target=work, daemon=True).start()

        def poll(tries=0):
            if not box and tries < 60:
                self.root.after(500, lambda: poll(tries + 1))
                return
            self.castles_busy = False
            if box.get("r") and box["r"].get("data"):
                self.castles = (time.time(), box["r"], league)
                self._castle_card(box["r"])
            else:
                if box.get("wait"):
                    self.castles_next_try = time.time() + box["wait"]
                why = ("No castle war in this league (check Settings → Trade league)." if box.get("r") is not None
                       else "Couldn't reach GGG's castle feed. Try again in a few minutes.")
                self.card.show("Castle War", [(why, WARN)], secs=10)
        poll()

    def _castle_card(self, feed):
        acct = (self.settings.get("castle_account") or "").strip()
        s = market.castle_summary(feed, acct)
        col = {"gold": GOLD, "text": TEXT, "dim": DIM, "up": UP, "warn": WARN}
        lines = [x if x == "---" else (x[0], col[x[1]], x[2]) for x in market.castle_lines(s, acct)]
        if not acct:
            lines.append(("Type your account name in Settings to see your own castles.", DIM))
        self.card.show("Castle War", lines, sub=f"{self._feed_league()} · from GGG's castle feed", secs=90)

    # ---------------- Trade tab (PoE2): prices, converter, flagged items, crafting guide
    def _build_trade_tab(self, nb):
        tt = self._scroll_tab(nb, 8)
        nb.add(tt._host, text="Crafting & Trade")
        self.trade_tab = tt._host
        top = ttk.Frame(tt); top.pack(fill="x")
        self.rate_text = tk.StringVar(value="Prices: not loaded yet")
        ttk.Label(top, textvariable=self.rate_text, style="Gold.TLabel").pack(side="left")
        ttk.Button(top, text="Crafting guide", command=self.show_craft_guide).pack(side="right")
        ttk.Button(top, text="Refresh prices", command=lambda: self._prices(then=self._trade_refresh, force=True)
                   ).pack(side="right", padx=6)
        self.rate_sub = tk.StringVar(value="")
        ttk.Label(tt, textvariable=self.rate_sub, style="Dim.TLabel").pack(anchor="w")
        cv = ttk.LabelFrame(tt, text=" Convert ", padding=6); cv.pack(fill="x", pady=(6, 0))
        self.conv_qty = tk.StringVar(value="1")
        self.conv_item = tk.StringVar(value="Divine Orb")
        self.conv_out = tk.StringVar(value="")
        qe = ttk.Entry(cv, textvariable=self.conv_qty, width=8); qe.pack(side="left")
        self.conv_box = ttk.Combobox(cv, textvariable=self.conv_item, width=34)
        self.conv_box.pack(side="left", padx=6)
        ttk.Label(cv, text="=").pack(side="left")
        ttk.Label(cv, textvariable=self.conv_out, style="Big.TLabel").pack(side="left", padx=6)
        for w in (qe, self.conv_box):
            w.bind("<KeyRelease>", lambda e: self._trade_convert())
        self.conv_box.bind("<<ComboboxSelected>>", lambda e: self._trade_convert())

        body = ttk.Frame(tt); body.pack(fill="both", expand=True, pady=(8, 0))
        lf = ttk.LabelFrame(body, text=" Currency Exchange prices (last hour) ", padding=6)
        lf.pack(side="left", fill="both", expand=True)
        sr = ttk.Frame(lf); sr.pack(fill="x")
        ttk.Label(sr, text="Search:").pack(side="left")
        self.price_q = tk.StringVar()
        se = ttk.Entry(sr, textvariable=self.price_q, width=24); se.pack(side="left", padx=4)
        se.bind("<KeyRelease>", lambda e: self._trade_fill())
        cols = ("name", "value", "traded")
        tv = ttk.Treeview(lf, columns=cols, show="headings", height=14, style="EA.Treeview")
        fm = tkfont.Font(root=self.root, family=F, size=10)      # widths from the real text size
        for c, head, sample, anchor in (("name", "Item", "Zarokh's Reliquary Key: Against", "w"),
                                        ("value", "Worth", "1064.9 Divine (259,692 Exalted)  ", "w"),
                                        ("traded", "Traded", "Traded 0000", "e")):
            tv.heading(c, text=head, command=lambda c=c: self._trade_sort(c))
            tv.column(c, width=fm.measure(sample) + 16, minwidth=fm.measure(head) + 24, anchor=anchor,
                      stretch=c != "traded")
        sb = ttk.Scrollbar(lf, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True, pady=(4, 0)); sb.pack(side="left", fill="y", pady=(4, 0))
        tv.bind("<<TreeviewSelect>>", lambda e: self._trade_pick())
        self.price_tree, self.price_sort = tv, ("value", True)

        rf = ttk.LabelFrame(body, text=" Items flagged for crafting or selling ", padding=6)
        rf.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.flag_list = tk.Listbox(rf, height=6, exportselection=False)
        style_text(self.flag_list)
        self.flag_list.pack(fill="x")
        self.flag_list.bind("<<ListboxSelect>>", lambda e: self._trade_show_flag())
        self.flag_txt = tk.Text(rf, wrap="word", height=14, width=48)
        style_text(self.flag_txt)
        self.flag_txt.pack(fill="both", expand=True, pady=(6, 0))
        add_scrollbar(self.flag_txt)
        br = ttk.Frame(rf); br.pack(fill="x", pady=(6, 0))
        self.flag_link = ttk.Button(br, text="💰 Price check (opens your browser)", command=self._trade_price_check)
        self.flag_link.pack(side="left")
        ttk.Button(br, text="Clear list", command=self._trade_clear_flags).pack(side="right")
        ttk.Label(tt, text="Prices: each hour's average trades on the in-game Currency Exchange, from GGG's public "
                           "feed. Ctrl+C an item in game: if it's worth crafting or selling it's added here.",
                  style="Dim.TLabel", wraplength=px(860), justify="left").pack(anchor="w", pady=(6, 0))
        self._trade_refresh()
        self._trade_fill_flags()

    def _trade_refresh(self):
        if not hasattr(self, "price_tree"):
            return
        r = self.prices if self.prices is not None else self._prices(then=self._trade_refresh)
        if not self.settings.get("ggg_feeds", True):
            self.rate_text.set("Prices are off (Settings → GGG's public feeds)")
            self.rate_sub.set("")
        elif not r:
            self.rate_text.set("Getting last hour's prices from GGG…" if self.prices_busy
                               else "No prices yet: click Refresh prices")
            self.rate_sub.set("")
        else:
            bits = []
            if r.get("div"):
                bits.append(f"1 Divine = {market._n(r['div'])} Exalted")
            if r.get("chaos"):
                bits.append(f"1 Chaos = {market._n(r['chaos'])} Exalted")
            self.rate_text.set("   ·   ".join(bits) or "Prices loaded")
            self.rate_sub.set(f"{r['league']} · {market.hour_text(r['hour'])} · from GGG's Currency Exchange")
            names_ = [n for n, _, _ in market.all_prices(r)]
            first = [n for n in ("Divine Orb", "Exalted Orb", "Chaos Orb") if n in names_]
            self.conv_box.configure(values=first + sorted(n for n in names_ if n not in first))
        self._trade_fill()
        self._trade_convert()

    def _trade_fill(self):
        tv = getattr(self, "price_tree", None)
        if tv is None:
            return
        tv.delete(*tv.get_children())
        r = self.prices
        if not r:
            return
        q = self.price_q.get().strip().lower()
        rows = [t for t in market.all_prices(r) if q in t[0].lower()]
        key, desc = self.price_sort
        idx = {"name": 0, "value": 1, "traded": 2}[key]
        rows.sort(key=lambda t: t[idx].lower() if idx == 0 else t[idx], reverse=desc)
        for n, ex, traded in rows[:800]:
            tv.insert("", "end", values=(n, market.value_text(ex, r.get("div")), f"{traded:,}"))

    def _trade_sort(self, col):
        key, desc = self.price_sort
        self.price_sort = (col, not desc if key == col else col != "name")
        self._trade_fill()

    def _trade_pick(self):
        sel = self.price_tree.selection()
        if sel:
            self.conv_item.set(self.price_tree.item(sel[0], "values")[0])
            self._trade_convert()

    def _trade_convert(self):
        if not hasattr(self, "conv_out"):
            return
        r = self.prices
        res = market.convert(r, market.parse_qty(self.conv_qty.get()), self.conv_item.get().strip()) if r else None
        if not res:
            self.conv_out.set("?" if r else "")
            return
        ex, dv, ch = res
        parts = [f"{market._n(ex)} Exalted"]
        if dv is not None:
            parts.append(f"{dv:.2f} Divine")
        if ch is not None:
            parts.append(f"{market._n(ch)} Chaos")
        self.conv_out.set("  ·  ".join(parts))

    # flagged items: kept on disk (last 50), re-read when picked so tiers stay right after updates
    def _load_flags(self):
        try:
            with open(FLAGS_PATH, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return []

    def _remember_flag(self, item, cr):
        self.flags = [f_ for f_ in self.flags if f_.get("raw") != item.raw][-49:]
        self.flags.append({"t": time.time(), "name": item.display, "kind": cr["kind"], "headline": cr["headline"],
                           "raw": item.raw})
        try:
            with open(FLAGS_PATH, "w", encoding="utf-8") as f:
                json.dump(self.flags, f)
        except OSError:
            pass
        self._trade_fill_flags()

    def _trade_fill_flags(self):
        lb = getattr(self, "flag_list", None)
        if lb is None:
            return
        lb.delete(0, "end")
        for f_ in reversed(self.flags):
            lb.insert("end", ("💰 " if f_.get("kind") == "sell" else "⚒ ") + f_.get("name", "?"))
        if not self.flags:
            self.flag_txt.configure(state="normal"); self.flag_txt.delete("1.0", "end")
            self.flag_txt.insert("end", "Nothing flagged yet. Ctrl+C items as you loot: rares with top-tier mods, "
                                        "strong magic items and top crafting bases land here.")
            self.flag_txt.configure(state="disabled")
        self.flag_link.state(["disabled"])

    def _trade_selected_flag(self):
        sel = self.flag_list.curselection()
        if not sel:
            return None, None
        f_ = list(reversed(self.flags))[sel[0]]
        item = eng.parse_game_item(f_.get("raw", ""))
        cr = None
        if item is not None:
            try:
                cr = craft.assess(item, ssf=self.settings.get("ssf", False),
                                  league=self._trade_league(),
                                  strictness=self.settings.get("value_strictness", "Normal"))
            except Exception:
                cr = None
        return f_, cr

    def _trade_show_flag(self):
        f_, cr = self._trade_selected_flag()
        t = self.flag_txt
        t.configure(state="normal"); t.delete("1.0", "end")
        if not f_:
            t.configure(state="disabled"); return
        t.tag_configure("h", foreground=GOLD, font=(F, 11, "bold"))
        t.tag_configure("up", foreground=UP)
        t.tag_configure("dim", foreground=DIM)
        t.insert("end", f_.get("name", "") + "\n", "h")
        t.insert("end", (cr or f_).get("headline", "") + f"   ({market.ago(time.time() - f_.get('t', 0))})\n\n", "dim")
        if cr and cr.get("kind"):
            for ln in craft_lines(cr) + self._step_prices(cr.get("steps") or []):
                if ln == "---":
                    t.insert("end", "\n")
                else:
                    tag = "h" if len(ln) > 2 and ln[2] else ("up" if ln[1] == UP else ("dim" if ln[1] == DIM else None))
                    t.insert("end", ln[0] + "\n", tag)
        t.configure(state="disabled")
        self.flag_link.state(["!disabled"] if cr and cr.get("trade_url") else ["disabled"])

    def _trade_price_check(self):
        _f, cr = self._trade_selected_flag()
        if cr and cr.get("trade_url"):
            webbrowser.open(cr["trade_url"])

    def _trade_clear_flags(self):
        if self.flags and messagebox.askyesno("Exile Advisor", "Clear the list of flagged items?"):
            self.flags = []
            try:
                os.remove(FLAGS_PATH)
            except OSError:
                pass
            self._trade_fill_flags()

    # ---------------- Cosmetics tab: what you own, built from your account's "View microtransactions" page
    def _build_cosmetics_tab(self, nb):
        ct = self._scroll_tab(nb, 8)
        nb.add(ct._host, text="Cosmetics")
        self.cos_tab = ct._host
        self.cos = cos.load(COSMETICS_PATH)
        top = ttk.Frame(ct); top.pack(fill="x")
        ttk.Label(top, text="Do I own this?", style="Gold.TLabel").pack(side="left")
        self.cos_q = tk.StringVar()
        qe = ttk.Entry(top, textvariable=self.cos_q, width=30); qe.pack(side="left", padx=6)
        qe.bind("<KeyRelease>", lambda e: self._cos_fill())
        self.cos_answer = tk.StringVar()
        ttk.Label(top, textvariable=self.cos_answer, style="Big.TLabel").pack(side="left", padx=6)
        ttk.Button(top, text="Import from clipboard", command=self._cos_import).pack(side="right")
        ttk.Button(top, text="How to import", command=self._cos_how).pack(side="right", padx=6)
        fr = ttk.Frame(ct); fr.pack(fill="x", pady=(6, 0))
        ttk.Label(fr, text="Show:").pack(side="left")
        self.cos_type = tk.StringVar(value="Everything")
        self.cos_type_cb = ttk.Combobox(fr, textvariable=self.cos_type, state="readonly", width=22)
        self.cos_type_cb.pack(side="left", padx=4)
        self.cos_type_cb.bind("<<ComboboxSelected>>", lambda e: self._cos_fill())
        self.cos_status = tk.StringVar(value="Owned and wanted")
        sc = ttk.Combobox(fr, textvariable=self.cos_status, state="readonly", width=18,
                          values=["Owned and wanted", "Owned", "Wanted"])
        sc.pack(side="left", padx=4)
        sc.bind("<<ComboboxSelected>>", lambda e: self._cos_fill())
        self.cos_boxes = tk.BooleanVar(value=False)
        ttk.Checkbutton(fr, text="Include mystery boxes", variable=self.cos_boxes,
                        command=self._cos_fill).pack(side="left", padx=8)
        self.cos_sum = tk.StringVar()
        ttk.Label(fr, textvariable=self.cos_sum, style="Dim.TLabel").pack(side="right")

        body = ttk.Frame(ct); body.pack(fill="both", expand=True, pady=(6, 0))
        cols = ("st", "name", "type", "src", "when")
        tv = ttk.Treeview(body, columns=cols, show="headings", height=16, style="EA.Treeview")
        fm = tkfont.Font(root=self.root, family=F, size=10)
        for c, head, sample, anc in (("st", "", "✔📷 ", "center"), ("name", "Cosmetic", "Colossal Animal Decoration Bundle  ", "w"),
                                     ("type", "Type", "Armour & attachments ", "w"),
                                     ("src", "From", "Conquerors Of Wraeclast Mystery Box", "w"),
                                     ("when", "Added", "2026-12-16  ", "w")):
            tv.heading(c, text=head, command=lambda c=c: self._cos_sort(c))
            tv.column(c, width=fm.measure(sample) + 16, anchor=anc, stretch=c in ("name", "src"))
        sb = ttk.Scrollbar(body, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True); sb.pack(side="left", fill="y")
        tv.tag_configure("want", foreground=GOLD)
        tv.tag_configure("box", foreground=DIM)
        tv.bind("<Double-1>", lambda e: self._cos_toggle())
        self.cos_tree, self.cos_sort_by = tv, ("when", True)
        br = ttk.Frame(ct); br.pack(fill="x", pady=(6, 0))
        ttk.Button(br, text="✔ / ★ Own or want (double-click)", command=self._cos_toggle).pack(side="left")
        ttk.Button(br, text="Add by hand…", command=self._cos_add).pack(side="left", padx=6)
        ttk.Button(br, text="Find in shop", command=self._cos_shop).pack(side="left")
        ttk.Button(br, text="My picture…", command=self._cos_picture).pack(side="left", padx=6)
        ttk.Button(br, text="Remove", command=self._cos_remove).pack(side="right")
        ttk.Label(ct, text="✔ owned · ★ want · Import: open your account page in your browser → View "
                           "microtransactions → Ctrl+A, Ctrl+C on each page → Import from clipboard. Only new "
                           "items are added. One list for PoE1 and PoE2 (cosmetics are shared by your account).",
                  style="Dim.TLabel", wraplength=px(860), justify="left").pack(anchor="w", pady=(6, 0))
        self._cos_fill()

    def _cos_save(self):
        try:
            cos.save(COSMETICS_PATH, self.cos)
        except OSError:
            self._flash("Couldn't save your cosmetics list")

    def _cos_rows(self):
        q = self.cos_q.get()
        rows = cos.find(self.cos, q)
        t, st = self.cos_type.get(), self.cos_status.get()
        if t != "Everything":
            rows = [e for e in rows if e.get("type") == t]
        elif not self.cos_boxes.get():
            rows = [e for e in rows if e.get("type") != "Mystery boxes"]
        if st == "Owned":
            rows = [e for e in rows if e.get("status", "own") == "own"]
        elif st == "Wanted":
            rows = [e for e in rows if e.get("status") == "want"]
        return rows

    def _cos_fill(self):
        tv = getattr(self, "cos_tree", None)
        if tv is None:
            return
        types = sorted({e.get("type", "Other") for e in self.cos})
        self.cos_type_cb.configure(values=["Everything"] + types)
        tv.delete(*tv.get_children())
        rows = self._cos_rows()
        key, desc = self.cos_sort_by
        rows.sort(key=lambda e: str(e.get(key, "") or "").lower(), reverse=desc)
        for i, e in enumerate(rows):
            st = e.get("status", "own")
            mark = "★" if st == "want" else "✔"
            if e.get("picture"):
                mark += "📷"
            tv.insert("", "end", iid=str(self.cos.index(e)), values=(
                mark, e.get("name", ""), e.get("type", ""), e.get("source", ""), (e.get("when") or "")[:10]),
                tags=("want",) if st == "want" else (("box",) if e.get("type") == "Mystery boxes" else ()))
        q = self.cos_q.get().strip()
        if q:
            own = [e for e in cos.find(self.cos, q) if e.get("status", "own") == "own"
                   and e.get("type") != "Mystery boxes"]
            names = sorted({e["name"] for e in own})
            self.cos_answer.set(("✔ Yes: " + ", ".join(names[:2]) + (f" and {len(names) - 2} more" if len(names) > 2
                                                                     else "")) if names else "✘ Not in your list")
        else:
            self.cos_answer.set("")
        s = cos.summary(self.cos)
        self.cos_sum.set(f"{s['distinct']} cosmetics owned · {s['want']} wanted · {s['boxes']} mystery boxes opened"
                         + (f" · {s['points']:,} points spent (listed)" if s["points"] else ""))

    def _cos_sort(self, col):
        k = {"st": "status", "name": "name", "type": "type", "src": "source", "when": "when"}[col]
        key, desc = self.cos_sort_by
        self.cos_sort_by = (k, not desc if key == k else k == "when")
        self._cos_fill()

    def _cos_selected(self):
        return [self.cos[int(i)] for i in self.cos_tree.selection() if int(i) < len(self.cos)]

    def _cos_import(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            text = ""
        found = cos.parse_mtx(text)
        if not found:
            messagebox.showinfo("Exile Advisor", "The clipboard doesn't hold your microtransactions list.\n\n"
                                "On pathofexile.com: your account page → View microtransactions, then click the "
                                "page, press Ctrl+A and Ctrl+C, and come back here.")
            return
        self.cos, added = cos.merge(self.cos, found)
        self._cos_save()
        self._cos_fill()
        self._flash(f"Imported: {added} new, {len(found) - added} already in your list. "
                    "Next page? Copy it the same way and import again.", secs=10)

    def _cos_how(self):
        self.card.show("Import your cosmetics", [
            ("1. Open pathofexile.com in your browser and go to your account page.", TEXT),
            ("2. Click View microtransactions (right-hand menu).", TEXT),
            ("3. Click the page, press Ctrl+A, then Ctrl+C.", TEXT),
            ("4. Here: Import from clipboard. Repeat for each page (2, 3, …).", TEXT),
            "---",
            ("Only new items are added, so import again after you buy something. Your login and the page stay "
             "in your browser: Exile Advisor only reads what you copy.", DIM),
            ("Supporter packs: their items are listed one by one with the pack's name under them.", DIM)],
            sub="from your own account page", secs=60,
            link=("Open my account page (your browser)", "https://www.pathofexile.com/my-account"))

    def _cos_toggle(self):
        for e in self._cos_selected():
            e["status"] = "want" if e.get("status", "own") == "own" else "own"
        self._cos_save(); self._cos_fill()

    def _cos_add(self):
        name = simpledialog.askstring("Exile Advisor", "Cosmetic name (for example: Divine Surge Character Effect):",
                                      parent=self.root)
        if not name or not name.strip():
            return
        own = messagebox.askyesno("Exile Advisor", f"Do you own “{name.strip()}”?\n\nYes = owned, No = on your want list")
        e = {"name": name.strip(), "source": "added by hand", "price": None, "platform": "",
             "when": time.strftime("%Y-%m-%d %H:%M:%S"), "type": cos.category(name), "status": "own" if own else "want"}
        self.cos, _ = cos.merge(self.cos, [e])
        self._cos_save(); self._cos_fill()

    def _cos_shop(self):
        sel = self._cos_selected()
        if not sel:
            self._flash("Pick a cosmetic first")
            return
        self.root.clipboard_clear(); self.root.clipboard_append(sel[0]["name"])
        webbrowser.open("https://www.pathofexile.com/shop")
        self._flash("Shop opened in your browser: its name is copied, paste it into the shop's search")

    def _cos_picture(self):
        sel = self._cos_selected()
        if not sel:
            self._flash("Pick a cosmetic first")
            return
        e = sel[0]
        if e.get("picture") and os.path.exists(e["picture"]) and messagebox.askyesno(
                "Exile Advisor", "Open your picture of it?\n\nNo = pick a different picture"):
            try:
                os.startfile(e["picture"])        # Windows: your default image viewer
            except (AttributeError, OSError):
                webbrowser.open("file://" + e["picture"])
            return
        path = filedialog.askopenfilename(title="Your screenshot of " + e["name"],
                                          filetypes=[("Pictures", "*.png *.jpg *.jpeg *.bmp *.gif"), ("All files", "*.*")])
        if path:
            e["picture"] = path
            self._cos_save(); self._cos_fill()

    def _cos_remove(self):
        sel = self._cos_selected()
        if sel and messagebox.askyesno("Exile Advisor", f"Remove {len(sel)} item(s) from your list?"):
            self.cos = [e for e in self.cos if e not in sel]
            self._cos_save(); self._cos_fill()

    # ---------------- Castle War tab (PoE2): a live map while the tab is open
    def _build_castle_tab(self, nb):
        ct = self._scroll_tab(nb, 8)
        nb.add(ct._host, text="Castle War")
        self.castle_tab = ct._host
        top = ttk.Frame(ct); top.pack(fill="x")
        self.castle_head = tk.StringVar(value="Open this tab to load the castle map")
        ttk.Label(top, textvariable=self.castle_head, style="Gold.TLabel").pack(side="left")
        ttk.Button(top, text="Refresh", command=lambda: self._castle_load(force=True)).pack(side="right")
        self.castle_sub = tk.StringVar(value="")
        ttk.Label(ct, textvariable=self.castle_sub, style="Dim.TLabel").pack(anchor="w")
        body = ttk.Frame(ct); body.pack(fill="both", expand=True, pady=(6, 0))
        self.castle_cv = tk.Canvas(body, width=px(640), height=px(360), bg=FIELD, highlightthickness=1,
                                   highlightbackground=BRONZE_DIM)
        self.castle_cv.pack(side="left", fill="both", expand=True)
        self.castle_cv.bind("<Configure>", lambda e: self._castle_draw())
        side = ttk.Frame(body); side.pack(side="left", fill="both", padx=(8, 0))
        self.castle_txt = tk.Text(side, wrap="word", width=44, height=22)
        style_text(self.castle_txt)
        self.castle_txt.pack(fill="both", expand=True)
        add_scrollbar(self.castle_txt)
        lg = ttk.Frame(ct); lg.pack(fill="x", pady=(6, 0))
        for name, col in market.FACTION_COLOURS.items():
            tk.Label(lg, text="●", fg=col, bg=BG, font=(F, 12)).pack(side="left")
            ttk.Label(lg, text=name + "   ").pack(side="left")
        tk.Label(lg, text="◯", fg=market.YOURS, bg=BG, font=(F, 12)).pack(side="left")
        ttk.Label(lg, text="yours (outlined)   ").pack(side="left")
        tk.Label(lg, text="◯", fg=market.HAPPENING, bg=BG, font=(F, 12)).pack(side="left")
        ttk.Label(lg, text="something happening   ·   click a castle for details").pack(side="left")
        self.castle_pick = None
        self.castle_job = None
        nb.bind("<<NotebookTabChanged>>", lambda e: self._castle_tab_changed(), add="+")

    def _castle_tab_changed(self):
        try:
            on = self.nb.select() == str(self.castle_tab)
        except (tk.TclError, AttributeError):
            on = False
        if on:
            self._castle_load()
        elif self.castle_job:
            self.root.after_cancel(self.castle_job)
            self.castle_job = None

    def _castle_load(self, force=False):
        """Fetch the castle map (at most every 2 minutes), then again every 3 minutes while the tab stays open."""
        if not self.settings.get("ggg_feeds", True):
            self.castle_head.set("GGG's feeds are off (Settings)")
            return
        if self.castle_job:
            self.root.after_cancel(self.castle_job)
        self.castle_job = self.root.after(180000, self._castle_tab_changed)
        now = time.time()
        if (not force and self.castles and now - self.castles[0] < 120
                and self.castles[2] == self._feed_league()):
            return self._castle_draw()
        if self.castles_busy or now < self.castles_next_try:
            return
        self.castles_busy = True
        league, box = self._feed_league(), {}
        self.castle_head.set("Getting the castle map from GGG…")

        def work():
            try:
                box["r"] = market.fetch_castles(league, VERSION)
            except market.Busy as e:
                box["wait"] = e.retry_after
            except Exception as e:
                box["err"] = str(e)
        threading.Thread(target=work, daemon=True).start()

        def poll(tries=0):
            if not box and tries < 60:
                self.root.after(500, lambda: poll(tries + 1))
                return
            self.castles_busy = False
            if box.get("r") and box["r"].get("data"):
                self.castles = (time.time(), box["r"], league)
            elif box.get("wait"):
                self.castles_next_try = time.time() + box["wait"]
            self._castle_draw(failed=not (box.get("r") and box["r"].get("data")))
        poll()

    def _castle_draw(self, failed=False):
        cv = getattr(self, "castle_cv", None)
        if cv is None:
            return
        cv.delete("all")
        if not self.castles:
            if failed:
                self.castle_head.set("Couldn't load the castle map (check Settings → Trade league, or try later)")
            return
        feed = self.castles[1]
        data = feed.get("data") or []
        acct = (self.settings.get("castle_account") or "").strip()
        s = market.castle_summary(feed, acct)
        fac = s["factions"]
        self.castle_head.set("   ".join(f"{k} {v['castles']}" for k, v in
                                       sorted(fac.items(), key=lambda kv: -kv[1]["castles"])))
        self.castle_sub.set(f"{self._feed_league()} · {s['total']} castles · feed updated "
                            f"{market.ago(time.time() - s['updated']) if s.get('updated') else '?'} · "
                            "refreshes every 3 minutes while this tab is open")
        if not data:
            return
        w, h = max(cv.winfo_width(), 200), max(cv.winfo_height(), 150)
        xs, ys = [c["block_x"] for c in data], [c["block_y"] for c in data]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        pad = px(18)
        sc = min((w - 2 * pad) / max(1, x1 - x0), (h - 2 * pad) / max(1, y1 - y0))
        ox, oy = (w - sc * (x1 - x0)) / 2, (h - sc * (y1 - y0)) / 2
        pos = {c["index"]: (ox + (c["block_x"] - x0) * sc, oy + (c["block_y"] - y0) * sc) for c in data}
        by = {c["index"]: c for c in data}
        for c in data:
            for n in c.get("adjacent_castle_indices") or []:
                if n in pos and n > c["index"]:
                    enemy = by[n].get("faction") != c.get("faction")
                    cv.create_line(*pos[c["index"]], *pos[n], fill=BRONZE if enemy else BRONZE_DIM,
                                   dash=(3, 3) if enemy else None)
        mine = {c["index"] for c, _ in s["mine"]}
        flagged = {c["index"] for c, _ in s["flagged"]}
        r0 = max(4, min(px(9), sc * 0.45))
        for c in data:
            x, y = pos[c["index"]]
            r = r0 * (0.75 + 0.5 * (c.get("relative_strength") or 0))
            col = market.FACTION_COLOURS.get(c.get("faction"), DIM)
            tag = f"c{c['index']}"
            if c["index"] in flagged:
                cv.create_oval(x - r - 5, y - r - 5, x + r + 5, y + r + 5, outline=market.HAPPENING, width=2,
                               tags=tag)
            cv.create_oval(x - r, y - r, x + r, y + r, fill=col, tags=tag,
                           outline=market.YOURS if c["index"] in mine else BG,
                              width=3 if c["index"] in mine else 1)
            if c["index"] == self.castle_pick:
                cv.create_oval(x - r - 3, y - r - 3, x + r + 3, y + r + 3, outline=GOLD, width=2, tags=tag)
            cv.tag_bind(tag, "<Button-1>", lambda e, i=c["index"]: self._castle_select(i))
            cv.tag_bind(tag, "<Enter>", lambda e: cv.configure(cursor="hand2"))
            cv.tag_bind(tag, "<Leave>", lambda e: cv.configure(cursor=""))
        self._castle_text(s, acct, by)

    def _castle_select(self, i):
        self.castle_pick = None if self.castle_pick == i else i
        self._castle_draw()

    def _castle_text(self, s, acct, by):
        t = self.castle_txt
        t.configure(state="normal"); t.delete("1.0", "end")
        t.tag_configure("h", foreground=GOLD, font=(F, 11, "bold"))
        t.tag_configure("warn", foreground=WARN)
        t.tag_configure("up", foreground=UP)
        t.tag_configure("dim", foreground=DIM)
        if self.castle_pick is not None and self.castle_pick in by:
            for i, ln in enumerate(market.castle_details(by[self.castle_pick], by)):
                t.insert("end", ln + "\n", "h" if i == 0 else None)
            t.insert("end", "\n")
        for ln in market.castle_lines(s, acct):
            if ln == "---":
                t.insert("end", "\n")
            else:
                t.insert("end", ln[0] + "\n", "h" if ln[2] and ln[1] == "gold" else (ln[1] if ln[1] in ("warn", "up", "dim") else None))
        if not acct:
            t.insert("end", "\nType your account name in Settings to see your own castles.", "dim")
        t.configure(state="disabled")

    # ---------------- one setup per character
    def _seen_character(self, name, cls=""):
        """The game log names the character you're playing. A different one than before: switch to its own
        gear, skills and stats. True if it switched."""
        if not name:
            return False
        chars = self.settings.setdefault("characters", {})
        if name == self.settings.get("current_char"):
            return False
        if not chars:
            # The first time: does the gear saved so far belong to this character? (Same class family, or
            # nothing to tell.) If not, keep it under the old class name and start this one fresh.
            bcls = (self.build.char_class if self.build else "") or ""
            if not self.build or not self.build.slots or not bcls or not cls or same_class(bcls, cls):
                chars[name] = os.path.basename(BUILD_PATH)
                self.settings["current_char"] = name
                self._save_settings()
                return False
            chars[f"{bcls} (before {name})"] = os.path.basename(BUILD_PATH)
        self._switch_character(name, cls)
        return True

    def _switch_character(self, name, cls=""):
        global BUILD_PATH
        if self.build:
            eng.save_build(self.build, BUILD_PATH)
        chars = self.settings.setdefault("characters", {})
        if name not in chars and cls:
            # gear kept from before we knew names ("Deadeye (before X)"): it's this character's if the class fits
            for k in list(chars):
                m = re.match(r"(.+) \(before .+\)$", k)
                if m and same_class(m.group(1), cls):
                    chars = {(name if kk == k else kk): v for kk, v in chars.items()}
                    self.settings["characters"] = chars
                    break
        if name not in chars:
            slug = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:40] or "character"
            chars[name] = f"{'build' if GAME == 'poe2' else 'build_poe1'}_{slug}.json"
        BUILD_PATH = os.path.join(APP_DIR, chars[name])
        try:
            self.build = eng.load_build(BUILD_PATH) if os.path.isfile(BUILD_PATH) else None
        except Exception:
            self.build = None
        fresh = self.build is None
        if self.build:
            self._dedupe_slots()
        # little gear saved for this character: the next half hour is setup (Ctrl+C fills empty slots)
        self.setup_until = (time.monotonic() + SETUP_MINUTES * 60) if self._gear_count() < 6 else 0
        self.undo_stack = []
        self.settings["current_char"] = name
        self._save_settings()
        self._refresh_build_view()
        self._skills_refresh()
        if getattr(self, "skill_txt", None) is not None:
            main = self.build.gems.get("main_skill") if self.build else ""
            if main:
                self._skills_show(main)
            else:
                self._skills_render("Skills", [("Ctrl+C your main skill gem in game, or find it on the left.", DIM)])
        self._chars_refresh()
        self._flash(f"Now on {name}: " + ("a new character, Ctrl+C your gear to start" if fresh
                                           else "their own gear and skills"))

    def _chars_refresh(self):
        cb = getattr(self, "char_cb", None)
        if cb is None:
            return
        names = list((self.settings.get("characters") or {}).keys())
        cb.configure(values=names or ["(appears once the game log names you)"])
        self.char_var.set(self.settings.get("current_char") or (names[0] if names else ""))

    def _handle_gem(self, g_):
        """Ctrl+C on a gem: an Uncut Gem -> what to cut it into; a skill gem -> its best supports (and it's
        remembered as one of your skills); a support gem -> what it does and which of your skills it fits."""
        self._ensure_build()
        if "uncut" in g_:
            kind, lvl = g_["uncut"], g_["level"]
            have = owned_mod.gem_count(owned_mod.ensure(self.build), kind, lvl) if kind in owned_mod.GEM_ROWS else 0
            lines = gem_cut_lines(lvl, kind, self.build)
            want = plan_mod.gem_needs(self.build.plan, self.build, kind, lvl, self._char_level()) \
                if getattr(self.build, "plan", None) and self.settings.get("plan_hints", True) else []
            if want:
                lines = [("📜 Your Build Plan needs: " + ", ".join(want) + ". This gem can make "
                          + ("it." if len(want) == 1 else "any of them."), TITLE_COL, True)] + lines
            self.card.show(f"Uncut {kind.title()} Gem (level {lvl})", lines,
                           sub="what to cut it into", secs=40,
                           choices=[(f"＋ Add to What I have ({have})", lambda: self._owned_add_gem(kind, lvl), False)]
                           if kind in owned_mod.GEM_ROWS else None)
            self._skills_show_cut(lvl, kind)
            return
        name = g_["gem"]
        sub = ""
        if g_["kind"] == "skill":
            if gems.add_skill(self.build, name):
                eng.save_build(self.build, BUILD_PATH)
                sub = "added to your skills"
                self._skills_refresh()
                self._refresh_plan_view()
        self.card.show(name, _no_urls(gem_skill_lines(name, self.build)), sub=sub or "skill gem", secs=40,
                       link=("Guides and more: Skills & Builds tab", lambda n=name: self._open_skills(n)))
        self._skills_show(name)

    def _open_skills(self, name):
        try:
            self.root.deiconify()
            self.root.lift()
            self.nb.select(self.skills_tab)
        except (tk.TclError, AttributeError):
            pass
        self._skills_show(name)

    def show_skill_card(self):
        main = (self.build.gems.get("main_skill") if self.build else "") or ""
        if GAME != "poe2":
            self.card.show("Skill gems", [("Skill gem help is PoE2-only for now.", DIM)], secs=10)
        elif not main:
            self.card.show("Skill gems", [("Ctrl+C your main skill gem in game first: I'll remember it and show "
                                           "its best supports here.", TEXT)], secs=15)
        else:
            self.card.show(main, _no_urls(gem_skill_lines(main, self.build)), sub="your main skill", secs=40,
                           link=("Guides and more: Skills & Builds tab", lambda n=main: self._open_skills(n)))

    # ---------------- Build Plan tab
    def _plan(self):
        self._ensure_build()
        return plan_mod.ensure(self.build)

    def _char_level(self):
        try:
            return int(self.build.level or 1) if self.build else 1
        except (TypeError, ValueError):
            return 1

    def _build_plan_tab(self, nb):
        outer = self._scroll_tab(nb, 4)
        nb.add(outer._host, text="Build Plan")
        self.plan_tab = outer._host
        inner = ttk.Notebook(outer)
        inner.pack(fill="both", expand=True)
        self.plan_nb = inner
        pt = ttk.Frame(inner, padding=8)
        inner.add(pt, text="Do this now")
        self.plan_page = pt
        ttk.Label(pt, text="Paste a guide's Path of Building code and I'll turn it into what to do next. Most guides "
                           "(Maxroll, Mobalytics) have a Copy PoB / Export button: copy it, then click Paste guide. "
                           "Up to two guides per character, for example levelling and endgame.",
                  style="Dim.TLabel", wraplength=px(880), justify="left").pack(anchor="w", pady=(0, 6))
        r1 = ttk.Frame(pt); r1.pack(fill="x")
        ttk.Button(r1, text="Paste guide 1", command=lambda: self._plan_paste(0)).pack(side="left")
        ttk.Button(r1, text="Paste guide 2", command=lambda: self._plan_paste(1)).pack(side="left", padx=4)
        ttk.Button(r1, text="Paste my build (optional)", command=self._plan_paste_mine).pack(side="left", padx=4)
        fg = ttk.Menubutton(r1, text="Find a guide ▾")
        m = tk.Menu(fg, tearoff=False)
        for label, url in plan_mod.GUIDE_SITES:
            m.add_command(label=f"{label} (opens your browser)", command=lambda u=url: webbrowser.open(u))
        fg["menu"] = m
        fg.pack(side="left", padx=4)
        ttk.Button(r1, text="How do I copy a PoB code?", command=self._plan_how).pack(side="left", padx=4)
        ttk.Button(r1, text="Remove a guide…", command=self._plan_remove).pack(side="right")
        r2 = ttk.Frame(pt); r2.pack(fill="x", pady=(6, 0))
        ttk.Label(r2, text="Follow").pack(side="left")
        self.plan_follow = tk.StringVar(value="Auto")
        fcb = ttk.Combobox(r2, textvariable=self.plan_follow, values=["Auto", "Guide 1", "Guide 2"],
                           state="readonly", width=8)
        fcb.pack(side="left", padx=4)
        fcb.bind("<<ComboboxSelected>>", lambda e: self._plan_follow_changed())
        ttk.Label(r2, text="switch to guide 2 at level").pack(side="left", padx=(8, 0))
        self.plan_switch = tk.IntVar(value=0)
        sp = ttk.Spinbox(r2, from_=1, to=100, width=4, textvariable=self.plan_switch,
                         command=self._plan_switch_changed)
        sp.pack(side="left", padx=4)
        sp.bind("<FocusOut>", lambda e: self._plan_switch_changed())
        ttk.Label(r2, text="Stage").pack(side="left", padx=(12, 0))
        self.plan_stage = tk.StringVar(value="Auto (by level)")
        self.plan_stage_cb = ttk.Combobox(r2, textvariable=self.plan_stage, state="readonly", width=30)
        self.plan_stage_cb.pack(side="left", padx=4)
        self.plan_stage_cb.bind("<<ComboboxSelected>>", lambda e: self._plan_stage_changed())
        self.plan_info = ttk.Label(pt, text="", style="Dim.TLabel")
        self.plan_info.pack(anchor="w", pady=(6, 0))
        self.plan_txt = tk.Text(pt, wrap="word", height=20)
        style_text(self.plan_txt)
        self.plan_txt.configure(padx=12, pady=10, cursor="arrow")
        self.plan_txt.pack(fill="both", expand=True, pady=(4, 0))
        add_scrollbar(self.plan_txt, after=True)
        for tag, fg_, font in (("title", GOLD, (F, 13, "bold")), ("h", GOLD, (F, 11, "bold")), ("t", TEXT, (F, 10)),
                               ("tb", TEXT, (F, 10, "bold")), ("d", DIM, (F, 9)), ("w", WARN, (F, 10, "bold")),
                               ("u", UP, (F, 10)), ("btn", GOLD, (F, 9, "bold"))):
            self.plan_txt.tag_configure(tag, foreground=fg_, font=font)
        self.plan_txt.tag_configure("btn", underline=True)
        self.plan_txt.tag_bind("btn", "<Enter>", lambda e: self.plan_txt.configure(cursor="hand2"))
        self.plan_txt.tag_bind("btn", "<Leave>", lambda e: self.plan_txt.configure(cursor="arrow"))
        self._refresh_plan_view()

    def _plan_how(self):
        self.card.show("Copying a Path of Building code", [
            ("From a guide", GOLD, True),
            ("Open the guide on Maxroll or Mobalytics and click its Copy PoB / Export to PoB button "
             "(a pobb.in link works too). Then click Paste guide 1 here.", TEXT),
            "---",
            ("Your own character (optional: lets the plan compare passive trees)", GOLD, True),
            ("1. Install Path of Building Community for PoE2 (free, from its GitHub releases page).", TEXT),
            ("2. On pathofexile.com, make your characters public: My Account → Privacy Settings → untick "
             "Hide Characters.", TEXT),
            ("3. In PoB: Import/Export Build → Import from website: your account name → pick this character → "
             "Import passive tree and jewels, and items and skills.", TEXT),
            ("4. Import/Export Build → Generate → Copy. Then click Paste my build here.", TEXT),
            "---",
            ("The code is read here on your PC. I never open the guide sites myself.", DIM)],
            sub="build codes", secs=None)

    def _plan_code(self):
        try:
            return self.root.clipboard_get().strip()
        except tk.TclError:
            return ""

    def _plan_paste(self, slot):
        try:
            g = plan_mod.guide_from_code(self._plan_code())
        except Exception as e:
            self._plan_how()
            self._flash(f"Couldn't read a build: {e}", secs=10)
            return
        p = self._plan()
        plan_mod.add_guide(p, g, slot)
        self._plan_reweigh()
        eng.save_build(self.build, BUILD_PATH)
        self._refresh_plan_view()
        self._flash(f"Guide {min(slot, len(p['guides']) - 1) + 1}: {g['title']} ({plan_mod.summary(g)})")

    def _plan_filter_wants(self):
        """What the loot filter should highlight for your Build Plan (PoE2 only; None without a plan)."""
        if GAME != "poe2" or not self.settings.get("f_plan", True) or self.build is None \
                or not getattr(self.build, "plan", None):
            return None
        try:
            return plan_mod.filter_wants(self.build.plan, self.build, owned_mod.ensure(self.build), self._char_level())
        except Exception:
            return None

    def _set_plan_option(self, key, on):
        self.settings[key] = bool(on)
        self._save_settings()
        if key == "guide_weights":
            guide.GUIDE_WEIGHTS_ON = bool(on)
            self._plan_reweigh()

    def _plan_reweigh(self):
        """Item scores lean toward the guide's gear (see guide.apply_guide_weights), unless weights are locked."""
        if not self.settings.get("weights_locked"):
            try:
                guide.recompute_weights(self.build)
            except Exception:
                pass

    def _plan_paste_mine(self):
        try:
            g = plan_mod.guide_from_code(self._plan_code())
        except Exception as e:
            self._plan_how()
            self._flash(f"Couldn't read a build: {e}", secs=10)
            return
        self._plan()["mine"] = g
        eng.save_build(self.build, BUILD_PATH)
        self._refresh_plan_view()
        self._flash("Your own build is saved: the plan now compares passive trees")

    def _plan_remove(self):
        p = self._plan()
        if not p["guides"]:
            return
        names = [f"{i + 1}. {g['title']}" for i, g in enumerate(p["guides"])]
        pick = simpledialog.askinteger("Exile Advisor", "Remove which guide?\n" + "\n".join(names),
                                       minvalue=1, maxvalue=len(names), parent=self.root)
        if pick:
            plan_mod.remove_guide(p, pick - 1)
            self._plan_reweigh()
            eng.save_build(self.build, BUILD_PATH)
            self._refresh_plan_view()

    def _plan_follow_changed(self):
        p = self._plan()
        v = self.plan_follow.get()
        p["active"] = {"Guide 1": 0, "Guide 2": 1}.get(v, "auto")
        p.pop("stage_pick", None)
        eng.save_build(self.build, BUILD_PATH)
        self._refresh_plan_view()

    def _plan_switch_changed(self):
        try:
            v = int(self.plan_switch.get())
        except (tk.TclError, ValueError):
            return
        p = self._plan()
        if v != p.get("switch_level"):
            p["switch_level"] = v
            eng.save_build(self.build, BUILD_PATH)
            self._refresh_plan_view()

    def _plan_stage_changed(self):
        p = self._plan()
        vals = list(self.plan_stage_cb["values"])
        i = vals.index(self.plan_stage.get()) if self.plan_stage.get() in vals else 0
        if i == 0:
            p.pop("stage_pick", None)
        else:
            p["stage_pick"] = i - 1
        eng.save_build(self.build, BUILD_PATH)
        self._refresh_plan_view()

    def _plan_mark(self, sid, how):
        plan_mod.mark(self._plan(), sid, how, self._char_level())
        eng.save_build(self.build, BUILD_PATH)
        self._refresh_plan_view()

    def _plan_result(self):
        if not self.build:
            return None
        p = plan_mod.ensure(self.build)
        return plan_mod.all_steps(p, self.build, owned_mod.ensure(self.build), self._char_level())

    def _refresh_plan_view(self):
        t = getattr(self, "plan_txt", None)
        if t is None:
            return
        try:
            p = self._plan()
            res = self._plan_result()
        except Exception:
            import traceback
            log_error("build plan", traceback.format_exc())
            return
        gl = p["guides"]
        self.plan_follow.set({0: "Guide 1", 1: "Guide 2"}.get(p.get("active"), "Auto"))
        self.plan_switch.set(int(p.get("switch_level") or 0))
        g = res["guide"]
        stages = (g or {}).get("stages") or []
        self.plan_stage_cb["values"] = ["Auto (by level)"] + [
            f"{i + 1}. {s['title']}" + (f" (lvl {s['from_level']}+)" if s.get("from_level") else "")
            for i, s in enumerate(stages)]
        sp = p.get("stage_pick")
        self.plan_stage.set(self.plan_stage_cb["values"][sp + 1] if sp is not None and sp + 1 < len(
            self.plan_stage_cb["values"]) else "Auto (by level)")
        info = "  ·  ".join(f"Guide {i + 1}: {x['title']} ({plan_mod.summary(x)})" for i, x in enumerate(gl))
        if p.get("mine"):
            info += "  ·  your build saved"
        self.plan_info.configure(text=info or "No guide yet.")
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not g:
            t.insert("end", "No guide yet\n", "title")
            t.insert("end", "1. Find a build you like (Find a guide ▾ opens Maxroll or Mobalytics).\n", "t")
            t.insert("end", "2. Click its Copy PoB / Export to PoB button.\n", "t")
            t.insert("end", "3. Click Paste guide 1 here.\n\n", "t")
            t.insert("end", "Meanwhile, Skills & Builds → Plan a build around it makes a starter plan from the game's "
                            "own data.", "d")
            t.configure(state="disabled")
            return
        st = res["stage"]
        t.insert("end", f"Following: {g['title']}", "title")
        if st:
            t.insert("end", f"   ·   stage: {st['title']}", "d")
        t.insert("end", f"\nYou: level {self._char_level()}" + (f", main skill {res['main']}" if res["main"] else "")
                 + "\n\n", "d")
        t.insert("end", "Do this now\n", "h")
        if not res["now"]:
            t.insert("end", "Nothing urgent. You're on track with the guide.\n", "u")
        for i, s in enumerate(res["now"], 1):
            t.insert("end", f"{i}. ", "tb")
            t.insert("end", s["text"] + "\n", "w" if s["kind"] == "danger" else "tb")
            if s.get("why"):
                t.insert("end", "     " + s["why"] + "\n", "d")
            for label, how in (("✔ Done", "done"), ("Not now", "notnow")):
                tag = f"b_{how}_{i}"
                t.tag_bind(tag, "<Button-1>", lambda e, sid=s["id"], h=how: self._plan_mark(sid, h))
                t.insert("end", "     " if how == "done" else "   ", "d")
                t.insert("end", label, ("btn", tag))
            t.insert("end", "\n\n", "d")
        if res["coming"]:
            t.insert("end", "Coming up\n", "h")
            for s in res["coming"]:
                t.insert("end", "• " + s["text"] + "\n", "t")
                if s.get("why"):
                    t.insert("end", "     " + s["why"] + "\n", "d")
            t.insert("end", "\n", "d")
        if st:
            t.insert("end", "The guide at this stage\n", "h")
            for grp in st.get("skills", []):
                names = [x["name"] for x in grp["gems"]]
                t.insert("end", ("★ " if grp.get("main") else "• ") + " + ".join(names) + "\n",
                         "tb" if grp.get("main") else "t")
            uniq = [f"{sl}: {it['name']}" for sl, it in (st.get("items") or {}).items()
                    if (it.get("rarity") or "").lower() == "unique"]
            if uniq:
                t.insert("end", "Uniques: " + ", ".join(uniq) + "\n", "d")
        t.insert("end", "\nTicked steps stay hidden. Not now hides a step until you've gained 3 levels.", "d")
        t.configure(state="disabled")

    def show_plan_card(self):
        res = self._plan_result() if GAME == "poe2" else None
        if not res or not res["guide"]:
            self.card.show("Build Plan", [("No guide yet: open the Build Plan tab and paste a guide's Path of "
                                           "Building code.", TEXT)], secs=15,
                           link=("Open the Build Plan tab", lambda: self._open_tab("plan_tab")))
            return
        lines = []
        for i, s in enumerate(res["now"], 1):
            lines.append((f"{i}. {s['text']}", WARN if s["kind"] == "danger" else TEXT, i == 1))
        if not res["now"]:
            lines.append(("Nothing urgent. You're on track with the guide.", UP, True))
        if res["coming"]:
            lines.append("---")
            lines.append(("Coming up: " + "; ".join(c["text"] for c in res["coming"][:3]), DIM))
        self.card.show("Build Plan", lines, sub=res["guide"]["title"], secs=40,
                       link=("Tick steps off on the Build Plan tab", lambda: self._open_tab("plan_tab")))

    def _open_tab(self, attr):
        try:
            self.show_main()
            if attr == "owned_tab":
                self.nb.select(self.plan_tab)
                self.plan_nb.select(self.owned_tab)
                return
            self.nb.select(getattr(self, attr))
        except (tk.TclError, AttributeError):
            pass

    # ---------------- What I have tab
    def _build_owned_tab(self, nb):
        ot = ttk.Frame(nb, padding=8)
        nb.add(ot, text="What I have")
        self.owned_tab = ot
        ttk.Label(ot, text="Your uncut gems, runes and soul cores, so the Build Plan knows what you can cut and socket. "
                           "Left click a cell adds one, right click removes one. Tip: the game's Gems stash tab → "
                           "Uncut sorts them by level, so you can count each row there.",
                  style="Dim.TLabel", wraplength=px(880), justify="left").pack(anchor="w", pady=(0, 6))
        sw = ttk.Frame(ot); sw.pack(fill="x", pady=(0, 6))
        self.sweep_btn = ttk.Button(sw, text="Start stash sweep", command=self._sweep_toggle)
        self.sweep_btn.pack(side="left")
        self.sweep_fresh = tk.BooleanVar(value=False)
        ttk.Checkbutton(sw, text="start from zero", variable=self.sweep_fresh).pack(side="left", padx=6)
        self.sweep_lbl = ttk.Label(sw, text="Sweep: open a stash tab, hover each item (gems, runes, currency, gear) and "
                                            "press Ctrl+C. Click Done "
                                            "when finished. At the end you get totals.", style="Dim.TLabel",
                                   wraplength=px(620), justify="left")
        self.sweep_lbl.pack(side="left", padx=6)
        grid = tk.Frame(ot, bg=BG)
        grid.pack(fill="x")
        self.owned_cells = {}
        cw = max(3, px(3))
        for r, (kind, (title, lo, hi)) in enumerate(owned_mod.GEM_ROWS.items()):
            tk.Label(grid, text=title, fg=GOLD, bg=BG, font=(F, 10, "bold"), anchor="w").grid(
                row=r * 2, column=0, sticky="w", padx=(0, 8), pady=(6, 0), rowspan=2)
            for lvl in range(lo, hi + 1):
                c = lvl
                tk.Label(grid, text=str(lvl), fg=DIM, bg=BG, font=(F, 8)).grid(row=r * 2, column=c, pady=(6, 0))
                cell = tk.Label(grid, text="", width=cw, fg=TEXT, bg=BG3, font=(F, 10, "bold"), cursor="hand2",
                                highlightthickness=1, highlightbackground=BRONZE_DIM)
                cell.grid(row=r * 2 + 1, column=c, padx=1, pady=1)
                cell.bind("<Button-1>", lambda e, k=kind, l=lvl: self._owned_add_gem(k, l))
                cell.bind("<Button-3>", lambda e, k=kind, l=lvl: self._owned_add_gem(k, l, -1))
                self.owned_cells[(kind, lvl)] = cell
        low = ttk.Frame(ot); low.pack(fill="both", expand=True, pady=(10, 0))
        ttk.Label(low, text="Runes, soul cores and other socketables", style="Gold.TLabel").pack(anchor="w")
        ib = ttk.Frame(low); ib.pack(fill="x", pady=(2, 2))
        ttk.Button(ib, text="+1", width=4, command=lambda: self._owned_item_step(1)).pack(side="left")
        ttk.Button(ib, text="−1", width=4, command=lambda: self._owned_item_step(-1)).pack(side="left", padx=4)
        ttk.Button(ib, text="Add by name…", command=self._owned_item_new).pack(side="left")
        ttk.Button(ib, text="Clear everything…", command=self._owned_clear).pack(side="right")
        self.owned_items = tk.Listbox(low, height=8, exportselection=False)
        style_text(self.owned_items)
        self.owned_items.pack(fill="both", expand=True)
        ttk.Label(low, text="Ctrl+C a rune or soul core in game: its card has an Add button. During a sweep they're "
                            "counted straight away.", style="Dim.TLabel").pack(anchor="w", pady=(4, 0))
        self._refresh_owned_grid()

    def _refresh_owned_grid(self):
        cells = getattr(self, "owned_cells", None)
        if not cells or not self.build:
            return
        o = owned_mod.ensure(self.build)
        for (kind, lvl), cell in cells.items():
            n = owned_mod.gem_count(o, kind, lvl)
            try:
                cell.configure(text=str(n) if n else "", bg=blend(GOLD, BG3, 0.35) if n else BG3)
            except tk.TclError:
                pass
        lb = getattr(self, "owned_items", None)
        if lb is not None:
            lb.delete(0, "end")
            for name, n in sorted(o["items"].items()):
                lb.insert("end", f"{name}  ×{n}")
        if self.sweep.on and getattr(self, "sweep_lbl", None) is not None:
            self.sweep_lbl.configure(text=f"Sweeping: {self.sweep.count} counted"
                                     + (f" · last: {self.sweep.last}" if self.sweep.last else ""))

    def _sweep_summary_lines(self):
        """The card after a sweep: what was counted, your currency (with GGG's hourly prices when the feeds
        are on) and the best gear you passed over that beats what you wear."""
        sw = self.sweep
        out = []
        if sw.added:
            out.append(("Counted into What I have", GOLD, True))
            for name, n in sorted(sw.added.items()):
                out.append((f"  {name} ×{n}", TEXT))
        if sw.currency:
            if out:
                out.append("---")
            out.append(("Currency you swept", GOLD, True))
            r = self._prices() if self._feeds_on() else None
            total, rows = 0.0, []
            for name, n in sw.currency.items():
                p_ = market.item_price(r, name) if r else None
                val = p_[0] * n if p_ else 0.0
                total += val
                rows.append((val, name, n, p_ is not None))
            for val, name, n, priced in sorted(rows, key=lambda x: (-x[0], x[1])):
                worth = f"  ≈ {market.value_text(val, r.get('div'))}" if priced and val else ""
                out.append((f"  {name} ×{n:,}{worth}", TEXT))
            if total and r:
                out.append((f"About {market.value_text(total, r.get('div'))} in all, at last hour's Currency "
                            "Exchange prices.", UP, True))
            elif not r:
                out.append(("Turn on GGG's price feed in Settings to see what it's worth.", DIM))
        if sw.gear:
            if out:
                out.append("---")
            out.append(("Gear in your stash worth wearing", GOLD, True))
            for slot, (pct, name) in sorted(sw.gear.items(), key=lambda x: -x[1][0]):
                out.append((f"  {slot}: {name}  (+{pct}%)", UP))
            out.append(("Put it on, then Ctrl+Alt+C it so I save it as your gear.", DIM))
        if not out:
            out.append(("Nothing was counted. Hover each item and press Ctrl+C while the sweep is on.", DIM))
        return out

    def _owned_changed(self):
        eng.save_build(self.build, BUILD_PATH)
        self._refresh_owned_grid()
        self._refresh_plan_view()

    def _owned_add_gem(self, kind, lvl, n=1):
        self._ensure_build()
        new = owned_mod.add_gem(owned_mod.ensure(self.build), kind, lvl, n)
        self._owned_changed()
        self._flash(f"{owned_mod.GEM_ROWS[kind][0]} level {lvl}: you have {new}", secs=3)

    def _owned_add_copy(self, got):
        self._ensure_build()
        desc = owned_mod.apply_copy(owned_mod.ensure(self.build), got)
        self._owned_changed()
        self._flash(f"Added to What I have: {desc}", secs=4)

    def _owned_item_step(self, n):
        sel = self.owned_items.curselection()
        if not sel:
            self._flash("Pick an item in the list first")
            return
        name = self.owned_items.get(sel[0]).rsplit("  ×", 1)[0]
        owned_mod.add_item(owned_mod.ensure(self.build), name, n)
        self._owned_changed()

    def _owned_item_new(self):
        self._ensure_build()
        name = simpledialog.askstring("Exile Advisor", "Name (as the game shows it, e.g. Glacial Rune):",
                                      parent=self.root)
        if name and name.strip():
            owned_mod.add_item(owned_mod.ensure(self.build), name.strip(), 1)
            self._owned_changed()

    def _owned_clear(self):
        if self.build and messagebox.askyesno("Exile Advisor", "Clear every count on What I have for this character?"):
            owned_mod.clear(owned_mod.ensure(self.build))
            self._owned_changed()

    def _sweep_toggle(self):
        self._ensure_build()
        if self.sweep.on:
            n = self.sweep.stop()
            self.sweep_btn.configure(text="Start stash sweep")
            self.sweep_lbl.configure(text=f"Sweep done: {n} counted.")
            self._owned_changed()
            if n or self.sweep.gear:
                self.card.show("Stash sweep: what you have", self._sweep_summary_lines(), sub=f"{n} counted",
                               secs=None, link=("Open What I have", lambda: self._open_tab("owned_tab")))
            return
        self.sweep.start(owned_mod.ensure(self.build), fresh=self.sweep_fresh.get())
        self.sweep_btn.configure(text="✔ Done")
        self.sweep_lbl.configure(text="Sweeping: hover each item in your stash and press Ctrl+C. Click Done when "
                                      "finished." + (" (Paused: you're out of town.)" if self.in_combat() else ""))
        self._owned_changed()

    # ---------------- Look it up tab
    def _build_lookup_tab(self, nb):
        lt = self._scroll_tab(nb, 8)
        nb.add(lt._host, text="Look it up")
        self.lookup_tab = lt._host
        ttk.Label(lt, text="Quest items, permanent bonuses by area, how league mechanics work, and every skill gem. "
                           "Ctrl+C a quest item in game for its note. Written in our own words, with links to the "
                           "sources.", style="Dim.TLabel", wraplength=px(880), justify="left").pack(anchor="w", pady=(0, 6))
        top = ttk.Frame(lt); top.pack(fill="x")
        self.lookup_q = tk.StringVar()
        e = ttk.Entry(top, textvariable=self.lookup_q, width=40)
        e.pack(side="left")
        self.lookup_q.trace_add("write", lambda *a: self._lookup_search())
        ttk.Button(top, text="This area", command=self._lookup_here).pack(side="left", padx=6)
        ttk.Button(top, text="Search the wiki", command=lambda: webbrowser.open(
            lookup.wiki_search(self.lookup_q.get() or "Path of Exile 2"))).pack(side="left")
        body = ttk.Frame(lt); body.pack(fill="both", expand=True, pady=(6, 0))
        self.lookup_list = tk.Listbox(body, width=34, exportselection=False)
        style_text(self.lookup_list)
        self.lookup_list.pack(side="left", fill="y")
        self.lookup_list.bind("<<ListboxSelect>>", lambda e: self._lookup_pick())
        self.lookup_txt = tk.Text(body, wrap="word", height=20)
        style_text(self.lookup_txt)
        self.lookup_txt.configure(padx=12, pady=10)
        self.lookup_txt.pack(side="left", fill="both", expand=True, padx=(8, 0))
        add_scrollbar(self.lookup_txt, after=True)
        for tag, fg_, font in (("title", GOLD, (F, 13, "bold")), ("gold", GOLD, (F, 10, "bold")),
                               ("text", TEXT, (F, 10)), ("dim", DIM, (F, 9)), ("up", UP, (F, 10)),
                               ("link", MOD_BLUE, (F, 9, "underline"))):
            self.lookup_txt.tag_configure(tag, foreground=fg_, font=font)
        self._lookup_rows = []
        self._lookup_search()

    def _lookup_search(self):
        lb = getattr(self, "lookup_list", None)
        if lb is None:
            return
        q = self.lookup_q.get().strip()
        if len(q) < 2:
            rows = [("mechanic", k, m["title"], "") for k, m in lookup.MECHANICS.items()]
            rows += [("soulcores", "", "Soul core list", "")]
            rows += [("area", a, a, "") for a in lookup.AREAS]
        else:
            rows = lookup.search(q, limit=60)
        self._lookup_rows = rows
        lb.delete(0, "end")
        icon = {"mechanic": "◆", "area": "⌖", "quest": "✉", "gem": "◇", "soulcore": "✧", "soulcores": "✧"}
        for kind, _k, title, _s in rows:
            lb.insert("end", f"{icon.get(kind, '•')} {title}")

    def _lookup_render(self, title, lines, link=None):
        t = self.lookup_txt
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("end", title + "\n", "title")
        for ln in lines:
            if ln == "---" or ln[0] == "---":
                t.insert("end", "\n")
                continue
            t.insert("end", ln[0] + "\n", ln[1] if ln[1] in ("gold", "text", "dim", "up") else "text")
        if link:
            t.insert("end", "\n")
            t.tag_bind("lk", "<Button-1>", lambda e, u=link[1]: webbrowser.open(u))
            t.insert("end", "↗ " + link[0], ("link", "lk"))
        t.configure(state="disabled")

    def _lookup_pick(self):
        sel = self.lookup_list.curselection()
        if not sel or sel[0] >= len(self._lookup_rows):
            return
        kind, key, title, _s = self._lookup_rows[sel[0]]
        if kind == "mechanic":
            m = lookup.MECHANICS[key]
            src = m["sources"][0] if m.get("sources") else None
            self._lookup_render(m["title"], lookup.mechanic_lines(key), src)
        elif kind == "area":
            self._lookup_area(key)
        elif kind == "quest":
            hit = lookup.quest_item(key)
            self._lookup_render(key, lookup.quest_lines(*hit), (hit[0] + " on the wiki", lookup.wiki_search(hit[0])))
        elif kind == "soulcores":
            self._lookup_render("Soul cores", lookup.soul_core_list_lines(), lookup.SRC_CORE_LIST)
        elif kind == "soulcore":
            hit = lookup.soul_core(key)
            self._lookup_render(key, lookup.soul_core_lines(*hit), lookup.SRC_CORE_LIST)
        else:
            self._open_skills(key)

    def _lookup_area(self, area):
        act = lookup.AREA_ACT.get(area)
        self._lookup_render(area + (f"  (Act {act})" if act else ""), lookup.area_lines(area, self._bonuses_done()),
                            lookup.SRC_PERMANENT)
        # click a bonus line to tick it off (kept per character)
        t = self.lookup_txt
        for i, (what, _how, _r) in enumerate(lookup.area_notes(area)):
            line = 3 + i * 2                     # title, heading, then two lines per bonus
            tag = f"bonus{i}"
            t.tag_add(tag, f"{line}.0", f"{line}.end")
            t.tag_configure(tag, underline=False)
            t.tag_bind(tag, "<Button-1>", lambda e, k=lookup.bonus_key(area, what): (
                self._toggle_bonus(k), self._lookup_area(area)))
            t.tag_bind(tag, "<Enter>", lambda e: t.configure(cursor="hand2"))
            t.tag_bind(tag, "<Leave>", lambda e: t.configure(cursor=""))
        t.configure(state="normal")
        t.insert("end", "\n\nClick a line to tick it off.", "dim")
        t.configure(state="disabled")

    def _lookup_here(self):
        a = self.area or ""
        mk = lookup.mechanic_for_area(a)
        if mk:
            m = lookup.MECHANICS[mk]
            self._lookup_render(m["title"], lookup.mechanic_lines(mk), m["sources"][0])
        elif lookup.area_notes(a):
            self._lookup_area(a)
        else:
            self._lookup_render(a or "No area yet", [("I have no notes for this area. The game log tells me where you "
                                                      "are once you change zones.", "dim")])

    def show_lookup(self):
        a = self.area or ""
        mk = lookup.mechanic_for_area(a)
        if mk:
            self.show_mechanic(mk)
        elif lookup.area_notes(a):
            self.card.show(a, colour_lines(lookup.area_lines(a, self._bonuses_done())), sub="worth doing here", secs=None,
                           link=("Where each one is (opens your browser)", lookup.SRC_PERMANENT[1]))
        else:
            self._open_tab("lookup_tab")

    # ---------------- Skills tab
    def _build_skills_tab(self, nb):
        sk = self._scroll_tab(nb, 8)
        nb.add(sk._host, text="Skills & Builds")
        self.skills_tab = sk._host
        if GAME != "poe2":
            ttk.Label(sk, text="Skill gem help is PoE2-only for now. PoE1's gems and links work differently: "
                               "it's planned.", style="Dim.TLabel").pack(anchor="w")
            self.skill_list = None
            return
        ttk.Label(sk, text="Pick a skill to see what it does, how it fits your build and its best supports. "
                           "Ctrl+C a skill gem in game and it's added to My skills. Ctrl+C an Uncut Gem to see "
                           "what to cut it into (copying never cuts it).", style="Dim.TLabel",
                  wraplength=px(860), justify="left").pack(anchor="w", pady=(0, 6))
        top = ttk.Frame(sk); top.pack(fill="x")
        ttk.Label(top, text="I have an Uncut").pack(side="left")
        self.uncut_kind = tk.StringVar(value="Skill")
        ttk.Combobox(top, textvariable=self.uncut_kind, values=["Skill", "Spirit", "Support"], state="readonly",
                     width=8).pack(side="left", padx=4)
        ttk.Label(top, text="Gem of level").pack(side="left")
        self.uncut_level = tk.IntVar(value=max(1, min(20, int(self.settings.get("uncut_level", 1)))))
        ttk.Spinbox(top, from_=1, to=20, width=4, textvariable=self.uncut_level).pack(side="left", padx=4)
        ttk.Button(top, text="What should I cut?", command=lambda: self._skills_show_cut(
            self.uncut_level.get(), self.uncut_kind.get().lower())).pack(side="left", padx=6)
        ttk.Label(top, text=f"game data {gems.data_version() or '?'}", style="Dim.TLabel").pack(side="right")
        body = ttk.Frame(sk); body.pack(fill="both", expand=True, pady=(6, 0))
        left = ttk.Frame(body); left.pack(side="left", fill="y")
        ttk.Label(left, text="My skills (★ = main)").pack(anchor="w")
        self.my_skills = tk.Listbox(left, height=6, width=30, exportselection=False)
        style_text(self.my_skills)
        self.my_skills.pack(fill="x")
        self.my_skills.bind("<<ListboxSelect>>", lambda e: self._skills_pick(self.my_skills))
        mb = ttk.Frame(left); mb.pack(fill="x", pady=(2, 6))
        ttk.Button(mb, text="★ Main", command=self._skills_make_main).pack(side="left")
        ttk.Button(mb, text="Remove", command=self._skills_remove).pack(side="left", padx=4)
        ttk.Button(mb, text="Add", command=self._skills_add).pack(side="left")
        self.spirit_lbl = ttk.Label(left, text="", style="Dim.TLabel")
        self.spirit_lbl.pack(anchor="w")
        ttk.Button(left, text="Plan a build around it", command=self._skills_plan).pack(fill="x", pady=(0, 6))
        fr = ttk.Frame(left); fr.pack(fill="x")
        ttk.Label(fr, text="Find").pack(side="left")
        self.skill_filter = tk.StringVar(value="All")
        fcb = ttk.Combobox(fr, textvariable=self.skill_filter, state="readonly", width=16,
                           values=["All", "Skills", "Supports", "Fits my weapon", "Fits my main skill"])
        fcb.pack(side="right")
        fcb.bind("<<ComboboxSelected>>", lambda e: self._skills_search())
        self.skill_q = tk.StringVar()
        q = ttk.Entry(left, textvariable=self.skill_q, width=30); q.pack(fill="x", pady=(2, 0))
        self.skill_q.trace_add("write", lambda *a: self._skills_search())
        self.skill_list = tk.Listbox(left, height=14, width=30, exportselection=False)
        style_text(self.skill_list)
        self.skill_list.pack(fill="both", expand=True, pady=(2, 0))
        self.skill_list.bind("<<ListboxSelect>>", lambda e: self._skills_pick(self.skill_list))
        self.skill_list.bind("<Double-Button-1>", lambda e: (self._skills_pick(self.skill_list), self._skills_add()))
        self.skill_txt = tk.Text(body, wrap="word", height=22)
        style_text(self.skill_txt)
        self.skill_txt.configure(padx=12, pady=10)
        self.skill_txt.pack(side="left", fill="both", expand=True, padx=(8, 0))
        add_scrollbar(self.skill_txt, after=True)
        for tag, fg, bold in (("h", GOLD, True), ("t", TEXT, False), ("tb", TEXT, True), ("d", DIM, False),
                              ("m", MOD_BLUE, False), ("u", UP, False), ("ub", UP, True), ("w", WARN, False),
                              ("wb", WARN, True)):
            self.skill_txt.tag_configure(tag, foreground=fg, font=(F, 10, "bold") if bold else (F, 10))
        self.skill_txt.tag_configure("title", foreground=GOLD, font=(F, 13, "bold"), spacing3=6)
        self.skill_txt.tag_configure("link", underline=True)
        self.skill_txt.tag_bind("link", "<Enter>", lambda e: self.skill_txt.configure(cursor="hand2"))
        self.skill_txt.tag_bind("link", "<Leave>", lambda e: self.skill_txt.configure(cursor=""))
        self._skill_links = {}
        self._skills_selected = ""
        self._skills_refresh()
        self._skills_search()
        main = self.build.gems.get("main_skill") if self.build else ""
        if main:
            self._skills_show(main)
        else:
            self._skills_render("Skills", [("Ctrl+C your main skill gem in game, or find it on the left.", DIM)])

    def _skills_render(self, title, lines):
        t = getattr(self, "skill_txt", None)
        if t is None:
            return
        cmap = {GOLD: "h", TEXT: "t", DIM: "d", MOD_BLUE: "m", UP: "u", WARN: "w"}
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("end", title + "\n", "title")
        for ln in lines:
            if ln == "---" or ln[0] == "---":
                t.insert("end", "\n")
                continue
            text, fg, *rest = ln
            bold = rest[0] if rest else False
            link = rest[1] if len(rest) > 1 else None
            tag = cmap.get(fg, "t")
            if bold and tag + "b" in ("tb", "ub", "wb"):
                tag += "b"
            if link:
                ltag = f"lnk{len(self._skill_links)}"
                self._skill_links[ltag] = link
                t.tag_bind(ltag, "<Button-1>", lambda e, n=link: webbrowser.open(n) if n.startswith("http")
                           else self._skills_show(n))
                t.insert("end", text + "\n", (tag, "link", ltag))
            else:
                t.insert("end", text + "\n", tag)
        t.configure(state="disabled")

    def _skills_show(self, name):
        if getattr(self, "skill_txt", None) is None or not name:
            return
        self._skills_selected = name
        self._skills_render(name, gem_skill_lines(name, self.build))

    def _skills_plan(self):
        n = self._skills_selected or (self.build.gems.get("main_skill") if self.build else "")
        if not n:
            self._flash("Pick a skill first")
            return
        self._skills_render(f"Build plan: {n}", gem_plan_lines(n, self.build))

    def _skills_show_cut(self, level, kind):
        if getattr(self, "skill_txt", None) is None:
            return
        self.settings["uncut_level"] = int(level)
        self._skills_render(f"Uncut {kind.title()} Gem, level {level}", gem_cut_lines(int(level), kind, self.build))

    def _skills_search(self):
        if getattr(self, "skill_list", None) is None:
            return
        self.skill_list.delete(0, "end")
        f = self.skill_filter.get()
        kind = {"Skills": "skill", "Supports": "support"}.get(f, "all")
        names = gems.search(self.skill_q.get(), kind, limit=400)
        if f == "Fits my weapon":
            grp = gems.profile(self.build)["groups"] if self.build else set()
            names = [n for n in names if grp & set((gems.find(n)[1] or {}).get("weapons", []))]
        elif f == "Fits my main skill":
            main = (self.build.gems.get("main_skill") if self.build else "") or ""
            ok = {r["name"] for r in gems.supports_for(main, self.build, limit=400)} if main else set()
            names = [n for n in names if n in ok]
        for n in names[:200]:
            self.skill_list.insert("end", n)

    def _skills_refresh(self):
        lb = getattr(self, "my_skills", None)
        if lb is None or not self.build:
            return
        lb.delete(0, "end")
        main = self.build.gems.get("main_skill", "")
        for n in self.build.gems.get("skills", []):
            lb.insert("end", ("★ " if n == main else "   ") + n)
        used = gems.spirit_used(self.build)
        if getattr(self, "spirit_lbl", None) is not None:
            self.spirit_lbl.configure(text=f"Your buffs reserve {used} Spirit (before supports)" if used else "")

    def _skills_pick(self, lb):
        sel = lb.curselection()
        if sel:
            self._skills_show(lb.get(sel[0]).replace("★", "").strip())

    def _skills_add(self):
        n = self._skills_selected
        self._ensure_build()
        if n and gems.add_skill(self.build, n):
            eng.save_build(self.build, BUILD_PATH)
            self._skills_refresh()
            self._skills_show(n)
        elif n and gems.find(n)[2] == "support":
            self._flash("That's a support gem: My skills holds skill gems")

    def _skills_make_main(self):
        n = self._skills_selected
        if n and self.build:
            gems.add_skill(self.build, n, main=True)
            eng.save_build(self.build, BUILD_PATH)
            self._skills_refresh()
            self._skills_show(n)

    def _skills_remove(self):
        n = self._skills_selected
        if n and self.build:
            gems.remove_skill(self.build, n)
            eng.save_build(self.build, BUILD_PATH)
            self._skills_refresh()

    def _show_worn(self, item):
        """Ctrl+C on something you're wearing: say so, and say how that slot is doing."""
        slot = self._worn_slot(item) or "that slot"
        lines, summary = [], "This is what you have on."
        try:
            G = guide.slot_goals(self.build)
            d = next((x for x in G["slots"] if x["slot"] == slot), None)
        except Exception:
            G, d = None, None
        if d:
            n = len(G["slots"])
            if d["priority"] <= 2:
                summary = f"Your {slot} is one of your weakest slots (#{d['priority']} of {n} on Gear Goals): " \
                          "a good place to upgrade next."
            elif d["priority"] >= n - 2:
                summary = f"Your {slot} is one of your strongest slots (#{d['priority']} of {n} on Gear Goals)."
            else:
                summary = f"Your {slot} is #{d['priority']} of {n} on Gear Goals (#1 needs an upgrade most)."
            for x in d["wants"][:3]:
                lines.append(f"{x['label']} {x['aim']:g}+" + (f" (have {x['have']:g})" if x["have"] else ""))
        v = eng.Verdict("WORN", f"You're wearing this ({slot})", None, [], [], [])
        v.summary = summary
        v.tag, v.tag_reason = "WEARING", "keep it on until something better turns up"
        if lines:
            v.potential = "Next upgrade here: look for " + "  ·  ".join(lines)
        v.item_lines = getattr(item, "mod_lines", []) or []
        self.dashboard.record(item, v, self.build)
        self.session.on_check(v.label, None, item.display)
        if not self.dashboard.visible:
            self.overlay.show(item, v)

    def _test_clipboard(self):
        self._handle(self._read_clip(), force=True)


HOWTO = [
("Get started (2 minutes, once)", """
1. Start PoE2 in Windowed Fullscreen (Options → Graphics). It looks like
   fullscreen, and the panels draw on top of it.
2. Open your inventory, hover each item you're wearing and press Ctrl+C.
   A popup confirms each one. For the first 10 minutes with a character, a
   plain Ctrl+C fills an empty slot; after that, Ctrl+Alt+C saves gear. My gear
   → Gear checklist shows what's still missing (Start setup turns it on again).
   Or: My gear → Import from Path of Building, for every slot at once.
   Weapon sets II and III: switch to the set in game and Ctrl+Alt+C its weapon.
   It's kept as Weapon set II/III (your main weapon stays); new weapons of
   that type are compared with it. Wrong set? Click the right one on the card, or My gear → Move weapon to set….
3. Home → Make my loot filter, then in the game: Options → Game → Item Filter
   → ExileAdvisor → Save.
4. Played on another platform (like PS5)? Home → Set my level… once.
That's it. Everything else is optional."""),

("Build Plan: follow a guide (PoE2)", """
1. Find a build (Build Plan → Find a guide opens Maxroll or Mobalytics in your
   browser) and click the guide's Copy PoB / Export to PoB button.
2. Build Plan → Paste guide 1. A second guide (say, endgame) goes in Guide 2;
   the plan switches to it at the level you pick.
3. "Do this now" lists up to five steps that matter, best first: low
   resistances, the gem to cut for the guide's skills, its supports, empty
   sockets, the uniques it uses. Tick ✔ Done, or Not now (back after 3 levels).
4. Optional: Paste my build (your own PoB export) to compare passive trees.
   "How do I copy a PoB code?" shows the steps.
The code is read here on your PC. Exile Advisor never opens the guide sites.
Quick menu → Build Plan shows the steps in game.
With a guide pasted, the plan follows you around:
- Items and uncut gems you Ctrl+C say "Your plan needs this" when the guide
  uses them (a unique it wears, its base for a slot, a skill the gem can make).
- Level up and a slim note says when the guide's next stage starts.
- Item scores lean toward the stats on the guide's gear.
- Your loot filter lights up the guide's uniques, bases and uncut gem levels.
Each one can be switched off in Settings (and on the Loot filter tab)."""),

("What I have: uncut gems, runes, soul cores (PoE2)", """
Build Plan → What I have. Left click a cell adds one, right click removes one.
Uncut Skill Gems go to level 20, Spirit 4-20, Support 1-5. The game's Gems
stash tab → Uncut sorts them by level, so you can count each row there.
Faster: Start stash sweep, hover each item in a stash tab and press Ctrl+C,
then click Done. It pauses while you're out of town. Ctrl+C on an uncut gem or
rune also shows an Add button on its card.
At Done you get totals: what was counted, the currency you swept (with its value
when GGG's price feed is on) and any gear you passed that beats what you wear."""),

("Look it up: quest items, areas, mechanics (PoE2)", """
Ctrl+C a quest item: what it's for and where to take it.
Entering an area with a permanent bonus (Spirit, resistances, passive points;
Acts 1-6) shows a short checklist; entering a league mechanic's hub shows how
it works. Explained: Atziri's Temple, Trial of Chaos, Breach, Delirium, Ritual,
Expedition, Abyss, uncut gems, sockets. Ctrl+C a soul core for what it's for.
Look it up tab: search anything (soul cores too), click a bonus to tick it off.
In town these cards stay until you click them. Out in a combat area you only
get a slim notice that fades; the card waits until you're back in town."""),

("Change the Home banner picture", """
Settings → Background picture: Theme's default, Sorcerer battle, Ruins at dusk,
Falling code (animated, in your theme's accent colour),
My own picture… (any PNG or GIF; with the Pillow add-on also JPG, scaled to fit),
or None. Your picture is copied into your data folder and included in backups.
A GGG wallpaper you downloaded is fine for your own use: it stays on your PC."""),

("Is this item better? (Ctrl+C)", """
Hover any item (on the ground, in your stash, at a vendor) and press Ctrl+C.
A popup by your cursor shows:
   UPGRADE (green)    better for your build than what you wear in that slot
   UPGRADE* (yellow)  better, but read the warning under it
   SIDEGRADE (grey)   about the same
   DOWNGRADE (red)    worse
Under it, one line says what to do with the item:
   WEAR · KEEP · SALVAGE · DISENCHANT · SELL · IDENTIFY
(Copy something you're already wearing and it says WEARING, with how that
slot ranks and what to look for in your next upgrade there.)
plus ✦ potential (what empty rune sockets could make it) and ⚒ crafting
(which orb to use next, or "don't waste orbs").
The small grey line says which of your items it compared against.
It can be wrong: verdicts are estimates from the item text and a simple
picture of your build. A ⚠ "Not scored" line means part of the item
wasn't counted, so judge that part yourself before selling."""),

("I put something on: tell the tool", """
Hover the item you're now wearing and press Ctrl+Alt+C. It's saved as worn.
Re-checking an item with Ctrl+C never changes your gear, so check as often as you like.
(Prefer the old shortcut? Settings → "Ctrl+C twice on an upgrade = I put it on".)
Changed your mind? Ctrl+Shift+Z, or the quick menu → Undo."""),

("Shop a vendor fast", """
1. Open the vendor. Keep Gear Goals open if you like.
2. Click the 🔍 Vendor search line on Gear Goals (or press Ctrl+Shift+V).
3. Click the vendor's "Type keywords here…" box and press Ctrl+V.
   Items with the stats you want light up, on every vendor tab.
4. Ctrl+C anything that lights up for the verdict.
Want a different focus? Ctrl+Shift+E → Vendor search and pick one:
   Smart (follows your goals) · Resistances · Life & defence · Damage ·
   Weapon upgrade · Speed · My own search (type it on the Loot filter tab).
Your pick is remembered for Ctrl+Shift+V and the Gear Goals line.
The game's search box only holds about 50 characters, so searches use
short pieces of item text: "cold r" lights up Cold Resistance, "m li"
maximum Life, "ck sp" Attack Speed. Anything with ANY of them lights up,
so Ctrl+C the highlighted items to see which are real upgrades.
The full breakdown (Ctrl+Shift+Space) keeps "Best finds in this area"."""),

("What should I upgrade next? (Gear Goals)", """
Ctrl+Shift+E → Gear goals. It lists what to fix first (weak resistances, an old
weapon, empty sockets), then your slots from weakest to strongest, each with
what to look for. It updates whenever you capture gear."""),

("Skill gems: supports and what to cut (PoE2)", """
Ctrl+C a skill gem in game: you get its best supports, best first, and it's added to Skills & Builds → My skills.
In the game's Skills panel (G), hover the round gem icon at the left of a skill and press Ctrl+C. Skills
whose icon is crossed swords come from your weapon or another item, not a gem, so they can't be copied:
find them on the Skills & Builds tab and click Add.
The first damage skill you copy becomes your main skill (★ Main changes it).

Ctrl+C an Uncut Skill, Spirit or Support Gem BEFORE you cut it: you get what to cut it into for your
build, and anything worth waiting for at a higher level. Copying never cuts a gem.

Supports are only suggested if the game's own rules let them support that skill. "The game recommends
it" means the game itself lists it for that skill. Trade-offs (like "less damage after chaining") are
shown so you can judge. Labels: "✔ Works" = the game's rules allow it; "★ Game's pick" = GGG lists
it for that skill. For proven builds, each skill links to Maxroll and Mobalytics guides
(opens your browser).

Skills & Builds tab → Plan a build around it: supports, a buff, a movement skill and a mark or curse that fit
your weapon, the Spirit they need and the gear stats to look for. Click any name to open it.

Support Gem Capacity: the top of the game's Skills panel shows e.g. "Str (4/7), Dex (3/5), Int (1/6)".
Type it on My gear → Advanced (as 4/7 3/5 1/6) and supports of a colour you're full on are flagged and
ranked down.

Quick menu (Ctrl+Shift+E) → My skill's supports shows your main skill's card any time.
"""),
("Several characters", """
Each character keeps its own gear, skills and stats. Exile Advisor switches by itself when the game log
shows you on another character (it notices when you level up), and My gear → Character switches by hand.

The first time, gear you saved before this existed stays with the class it was for, e.g.
"Deadeye (before Swordy)", and goes back to that character when it shows up in the log.
"""),
("Crafting & selling (PoE2)", """
Ctrl+C items as you loot. Exile Advisor reads each mod's tier (T1 = best) from the game's own data and
puts a gold banner on items worth your time, with a crafting card beside it:
  💰 Worth a price check: 3+ top-tier mods buyers want. Don't craft on it first.
  ⚒ Crafting project: strong mods with room for more, or a strong magic start.
  ⚒ Crafting base: a top base with item level 75+ (81+ rolls the very best tiers).

The card lists every mod's tier and side (P = prefix, S = suffix), what to do next in order, and a Price
check link that opens the official trade site with a search for items like yours.

Crafting order: Transmutation → Augmentation → (check the two mods) → Regal → Exalted Orbs, with Omens
of Sinistral/Dextral Exaltation to pick prefix or suffix. Annulment removes a bad mod, a Fracturing Orb
locks a good one, a Divine Orb rerolls the numbers. Vaal Orb last, if at all.

Gambling: each town's gambler sells unidentified items of random rarity for gold. What you can gamble is
limited by unique monsters killed in the current act. Rings, amulets and wands are the popular gambles.
Ctrl+C what you get.

Quick menu → Crafting & selling shows the whole guide. Settings: turn the flags off, mark yourself SSF
(no trade links, "keep it" instead of "sell it"), or change the trade league.
"""),
("Prices and the Castle War (PoE2)", """
Both come from Grinding Gear Games' own public feeds. No login, nothing about you is sent.

Crafting & Trade tab: every exchange price (search and sort), a converter (3 Divine = ? Exalted), and
the items flagged for crafting or selling, kept between sessions with their tiers and Price check link.
Castle War tab: a live map of every castle, coloured by faction, yours outlined in white; click one for
details. It refreshes every 3 minutes, only while the tab is open.

Currency prices: Quick menu → Currency prices shows 1 Divine in Exalts, 1 Chaos in Exalts and the
biggest markets of the last hour on the in-game Currency Exchange. Ctrl+C any currency, omen, rune or
soul core and a card shows what it's worth (your whole stack too). Crafting cards show what the orbs in
their steps cost right now. These are each hour's average trades, so real offers can be higher or lower.

Castle War: Quick menu → Castle War shows each faction's castles, commanders and strength, what's
happening now, and the latest captures. Type your account name (Name#1234, or just Name) in Settings to
see your own castles and how many enemy castles border each one.

Prices are downloaded at most once an hour; the castle map only when you open its card. Both use your
Trade league setting. Settings → untick "Prices and castle war from GGG's public feeds" to turn them off.
"""),
("Cosmetics", """
The Cosmetics tab keeps a checklist of what you own and what you want, for PoE1 and PoE2 together
(cosmetics belong to your account).

Fill it in one go: on pathofexile.com open your account page → View microtransactions. Click the page,
press Ctrl+A then Ctrl+C, and click Import from clipboard here. Do the same for each page (2, 3, …).
Import again after you buy something: only new items are added. Your login stays in your browser.

Do I own this? Type part of a name before you buy. Double-click an item to switch it between owned (✔)
and wanted (★). Find in shop copies its name and opens the shop in your browser. My picture… attaches
your own screenshot of it.
"""),
("The quick menu and keys", """
Ctrl+Shift+E opens a menu at your mouse. Click what you want:
   Gear goals · Crafting & selling · Currency prices · Castle War ·
   Full breakdown · Boss card (in a boss area) · Hide/show
   overlays · Vendor search · Update loot filter · Undo last gear change ·
   This session · Cosmetics · Exile Advisor window · Exit (asks first)
Direct keys:
   Ctrl+C          check an item          Ctrl+Alt+C     "I'm wearing this"
   Ctrl+Shift+Space full breakdown        Ctrl+Shift+V   copy vendor search
   Ctrl+Shift+Z    undo gear change       Ctrl+Shift+F   update loot filter
PoE2 reacts to most letters and F-keys even with Ctrl+Shift held, which is
why the rest live in the menu. You can set your own keys in Settings.
Keys only work while PoE2 or Exile Advisor is the active window."""),

("Move, hide or recolour the panels", """
Drag any window (panels, the item popup, the quick menu) by grabbing it anywhere.
Panels stay where you put them. A plain click still closes the popup or picks a menu item.
Hide everything for a fight: Ctrl+Shift+E → Hide / show overlays.
Cosmetics: Ctrl+Shift+E → Cosmetics › for where your cosmetics live in game, the shop and your
shop watchlist (those two open in your browser; Exile Advisor never handles your log-in).
Darker or lighter: Home → the Lighter/Darker slider.
Colours: Settings → Theme. 11 built in (Grim Iron, Exile Magenta, Ember Gold, Ember Tide, Frost Cyan,
Verdant Toxic, Blood Crimson, Void Violet, Ashen Silver, Sekhema Sand,
High Contrast). Make my own… saves an editable copy; Load a theme file…
adds one someone shared with you.
The Exile Advisor window: drag it by its title plate, resize it from the grip
in the bottom corner, and use – to minimise. Its ✕ closes the tool. To keep
it running for the hotkeys instead, minimise it, or tick "Keep running in
the background when I press ✕" in Settings. Then bring it back with
Ctrl+Shift+E → Exile Advisor window (or start Exile Advisor again), and close
it completely with Ctrl+Shift+E → Exit. You can also set a show/hide key for
the window in Settings → More hotkeys."""),

("Boss cards, deaths and your session", """
As you play, the tool follows the game's log: the area you're in and its level
(shown at the top of Gear Goals), and your deaths.
   Boss card   walk into a boss's area and a short card shows what to watch
               for and what to bring, with a link to the wiki for the full
               fight. Cards arrive with the 1.0 update. Ctrl+Shift+E shows
               the card again while you're in that area.
   Death hint  3 deaths in one area brings a short tip on what usually helps.
   Session     Ctrl+Shift+E → This session: time, levels gained, areas,
               deaths, items checked and the best upgrade you found.
Cards open at the top of the screen; drag one and the rest open there.
Turn any of these off in Settings."""),

("Loot filter", """
Home → Make my loot filter. It downloads NeverSink's filter the first time,
picks the strictness for your level and highlights your build's gear on top.
Options (colours, sounds, hiding gear you can't use) are on the Loot filter tab.
It rebuilds itself when you change gear and when NeverSink updates (checked
once a day). Each time, re-pick ExileAdvisor in Options → Game → Item Filter
to load the new version."""),

("Crafting and sockets", """
The ⚒ line tells you the next orb for an item worth keeping:
   white base → Transmutation, then Augmentation (or Alchemy for a rare)
   magic, 1 mod → Augmentation · magic, 2 good mods → Regal
   rare with free mod slots → Exalted Orb (only on gear you'll keep)
   quality → Armourer's Scrap (armour), Whetstone (weapons), Etcher (caster)
   no socket → Artificer's Orb, then a rune
The ✦ line shows what runes in empty sockets would do."""),

("Something's wrong", """
Run the Self-check (button below). It tests your keys, the game log, the
filter and the frame art, and Copy results gives you a report to share.
Wrong level? Home → Set my level…   Wrong build? Home → Correct my build.
Wrong item compared? Ctrl+Alt+C the item you really wear.
Settings → Report a problem opens the folder with error.log and
unknown_mods.txt. Settings → Back up my setup… / Restore… for a new PC."""),

("Is this safe? (keylogger, privacy, bans)", """
Bans: it follows GGG's third-party tool policy. It never touches the game,
its memory or its files, and never presses keys or clicks for you. GGG
doesn't approve any tool, so nobody can honestly promise "100% safe".
Not a keylogger: it watches only for its own hotkeys. Every other key is
ignored, nothing you type is saved or sent, and your keys still reach the
game unchanged. Hotkeys only work while PoE2 or this window is active.
What it reads: the clipboard once per Ctrl+C you press, the game's log
(level, class, area, deaths: only new lines), and its own files.
Never the screen, never other programs, never your other files.
Internet: GitHub once a day (NeverSink's filter and "is there a new
Exile Advisor?"; both can be turned off), PyPI once on first start (the
hotkey library), pobb.in only if you paste a Path of
Building link, and (PoE2) two public GGG feeds: last hour's Currency
Exchange prices (at most once an hour) and the castle war (only when you
open its card). Settings can turn the GGG feeds off. Nothing else.
Updates: only when you click Update now. It downloads from GitHub,
checks the published checksum (refuses if it doesn't match), keeps a
copy of your current version, then restarts. Your gear stays.
No accounts, no tracking: no analytics, no ads, no sign-in. It never asks
for your password or session, and never logs in to GGG.
Sharing a report? Self-check's Copy results hides your Windows user name.
Full details, how to check your download and how to uninstall: the
README's "Safety, privacy and trust" section.
This product isn't affiliated with or endorsed by Grinding Gear Games in
any way."""),
]


def main():
    global SCALE, BASE_SCALE
    if sys.platform == "win32":
        # Draw at the screen's real resolution instead of letting Windows stretch a blurry copy.
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    import socket
    import traceback
    def claim():
        s_ = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s_.bind(("127.0.0.1", INSTANCE_PORT))        # second copy can't bind: it's already running
        s_.listen(1)
        return s_
    try:
        lock = claim()
    except OSError:
        try:                                        # already running: ask it to show its window
            with socket.create_connection(("127.0.0.1", INSTANCE_PORT), timeout=2) as c:
                c.sendall(b"show " + os.path.abspath(__file__).encode("utf-8"))
                c.settimeout(3)
                try:
                    answer = c.recv(16)
                except OSError:
                    answer = b""
            if answer != b"bye":
                return                              # same copy: it shows its window
            lock = None                             # a copy from another folder is closing for us
            for _ in range(40):
                time.sleep(0.15)
                try:
                    lock = claim()
                    break
                except OSError:
                    continue
            if lock is None:
                raise OSError("the other copy didn't close")
        except OSError:
            r = tk.Tk(); r.withdraw()
            messagebox.showinfo("Exile Advisor", "Exile Advisor is already running (check your taskbar).")
            r.destroy()
            return
    sys.excepthook = lambda t, v, tb: log_error("crash", "".join(traceback.format_exception(t, v, tb)))
    root = tk.Tk()
    root._instance_lock = lock

    def on_tk_error(exc, val, tb):
        log_error("ui", "".join(traceback.format_exception(exc, val, tb)))
        try:
            root.nametowidget(".")  # still alive
            app_ = getattr(root, "_app", None)
            if app_:
                app_._flash("Something went wrong; it's been logged (Settings → Report a problem).")
        except Exception:
            pass
    root.report_callback_exception = on_tk_error
    try:
        SCALE = BASE_SCALE = max(1.0, root.winfo_fpixels("1i") / 96.0)
    except tk.TclError:
        SCALE = BASE_SCALE = 1.0
    pick_fonts(root)
    # Python's garbage collector can run on whichever thread happens to allocate memory: the keyboard hook,
    # a download. If it frees a Tk picture or variable there, Tcl (which wants everything freed on the thread
    # that made it) stops with "Fatal Error: alloc: invalid block". So the collector only ever runs here, on
    # the window's own thread, every 15 seconds (plain reference counting still frees most things at once).
    import gc
    gc.disable()

    def collect():
        try:
            gc.collect()
            root.after(15000, collect)
        except tk.TclError:
            pass
    root.after(15000, collect)
    root._app = App(root)
    root.mainloop()
    # Leave straight away. A normal Python exit tears Tcl down while background threads (the hotkey hook, the
    # second-copy listener, downloads) can still be running, and on Windows that ends in Tcl's "Fatal Error:
    # alloc: invalid block" box after you press ✕. Settings are already saved by now.
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except Exception:
        pass
    os._exit(0)


if __name__ == "__main__":
    main()
