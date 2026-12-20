"""
Exile Advisor - zero-setup detection.

Everything here comes from two sources the player never has to touch:
  1. Item text the game copies when YOU press Ctrl+C (one read per key press).
  2. The game's own log file (Client.txt): your level, class, current area, area level and
     deaths. The log is checked every few seconds and only new lines are read, the
     same way other log-based overlays work. Turn it off in Settings and the log is read only when you
     press the hotkey.
GGG's third-party policy allows apps to use information from "the screen, the
clipboard, or the game's logs" as long as the user knows what's read. Nothing
here sends anything to the game.
"""
from __future__ import annotations

import os
import re


# ---------------------------------------------------------------------------
# Game log (Client.txt)
# ---------------------------------------------------------------------------
_LEVEL_RE = re.compile(r"\] : (.+?) \(([A-Za-z ]+)\) is now level (\d+)")
_AREA_RE = re.compile(r"\] : You have entered (.+?)\.\s*$", re.M)
_GEN_RE = re.compile(r'Generating level (\d+) area "([^"]+)"')
_SLAIN_RE = re.compile(r"\] : (.+?) has been slain\.")


GAME_FOLDER = {"poe2": "Path of Exile 2", "poe1": "Path of Exile"}
GAME_NAME = {"poe2": "Path of Exile 2", "poe1": "Path of Exile 1"}
GAME_SHORT = {"poe2": "PoE2", "poe1": "PoE1"}


def candidate_log_paths(game: str = "poe2") -> list[str]:
    """Common install locations, plus every Steam library listed in libraryfolders.vdf."""
    folder = GAME_FOLDER.get(game, GAME_FOLDER["poe2"])
    roots = []
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    steam_dirs = [os.path.join(pf86, "Steam"), os.path.join(pf, "Steam")]
    for sd in steam_dirs:
        roots.append(os.path.join(sd, "steamapps", "common", folder))
        vdf = os.path.join(sd, "steamapps", "libraryfolders.vdf")
        try:
            with open(vdf, encoding="utf-8", errors="ignore") as f:
                for p in re.findall(r'"path"\s+"([^"]+)"', f.read()):
                    roots.append(os.path.join(p.replace("\\\\", "\\"), "steamapps", "common", folder))
        except OSError:
            pass
    for drive in "CDEFG":
        roots.append(os.path.join(f"{drive}:\\", "SteamLibrary", "steamapps", "common", folder))
        roots.append(os.path.join(f"{drive}:\\", "Games", folder))
    roots.append(os.path.join(pf86, "Grinding Gear Games", folder))
    roots.append(os.path.join(pf, "Grinding Gear Games", folder))
    docs = os.path.join(os.path.expanduser("~"), "Documents", "My Games", folder)
    roots.append(docs)
    out, seen = [], set()
    for r in roots:
        names = ["Client.txt"]
        try:   # some installs write a differently named client log (e.g. KakaoClient.txt)
            names += [n for n in os.listdir(os.path.join(r, "logs")) if "client" in n.lower() and n.endswith(".txt")]
        except OSError:
            pass
        for n in names:
            p = os.path.join(r, "logs", n)
            if p.lower() not in seen:
                seen.add(p.lower())
                out.append(p)
    return out


def game_of_log(path: str) -> str:
    """'poe2' or 'poe1' from where a client log lives ('' if the path doesn't say)."""
    parts = [x.lower() for x in re.split(r"[\\/]+", path or "")]
    if "path of exile 2" in parts or any(x.startswith("path of exile 2") for x in parts):
        return "poe2"
    if "path of exile" in parts or "pathofexile" in parts:
        return "poe1"
    return ""


def detect_game(saved: dict | None = None) -> str:
    """The game whose log was written to most recently: the one you're playing ('' if no log found).
    saved: {game: hand-picked log path} so a log in an unusual folder still counts."""
    best, when = "", -1.0
    for g in ("poe2", "poe1"):
        extra = [(saved or {}).get(g, "")]
        for p in [x for x in extra if x] + candidate_log_paths(g):
            try:
                t = os.path.getmtime(p)
            except OSError:
                continue
            if t > when:
                best, when = g, t
    return best


def find_log(saved: str = "", game: str = "poe2") -> str:
    """The client log the game wrote to most recently (a saved pick wins unless another log is newer)."""
    found = [p for p in ([saved] if saved else []) + candidate_log_paths(game) if p and os.path.isfile(p)]
    if not found:
        return ""
    return max(found, key=lambda p: os.path.getmtime(p))


def log_age_minutes(path: str) -> float:
    try:
        import time
        return (time.time() - os.path.getmtime(path)) / 60
    except OSError:
        return -1


def _scan_back(path: str, regex, chunk: int = 4_000_000, limit: int = 400_000_000):
    """Last match of regex in the file, reading backwards a chunk at a time (big logs are fine)."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            end = size
            while end > 0 and size - end < limit:
                start = max(0, end - chunk)
                f.seek(start)
                data = f.read(end - start + 400)          # small overlap so a line on the boundary isn't lost
                text = data.decode("utf-8", "ignore")
                last = None
                for m in regex.finditer(text):
                    last = m
                if last:
                    return last
                end = start
    except OSError:
        pass
    return None


def read_character(log_path: str, prev: dict | None = None) -> dict:
    """Newest 'X (Class) is now level N' line in the log (searching back as far as needed). {} if none.
    Pass the previous result as prev and only the part of the log written since then is read."""
    if not log_path:
        return {}
    try:
        size = os.path.getsize(log_path)
    except OSError:
        return {}
    if prev and prev.get("_pos") and prev["_pos"] <= size:
        try:
            with open(log_path, "rb") as f:
                f.seek(max(0, prev["_pos"] - 400))
                text = f.read().decode("utf-8", "ignore")
        except OSError:
            return prev
        out = dict(prev, _pos=size)
        for m in _LEVEL_RE.finditer(text):
            out.update(name=m.group(1).strip(), cls=m.group(2).strip(), level=int(m.group(3)))
        for m in _AREA_RE.finditer(text):
            out["area"] = m.group(1)
        return out
    last = _scan_back(log_path, _LEVEL_RE)
    if not last:
        return {}
    area = _scan_back(log_path, _AREA_RE, limit=20_000_000)
    return {"name": last.group(1).strip(), "cls": last.group(2).strip(), "level": int(last.group(3)),
            "area": area.group(1) if area else None, "_pos": size}


def last_level_line(log_path: str) -> str:
    """For Self-check: the newest raw line that mentions a level-up, even if its format is new to me."""
    m = _scan_back(log_path, re.compile(r"[^\n]*is now level[^\n]*"), limit=100_000_000) if log_path else None
    return m.group(0).strip() if m else ""


def read_events(log_path: str, pos: int | None):
    """Lines the game wrote since byte pos, as events, plus the new pos.
    pos None = start watching now (nothing is replayed). Only whole lines are read; a half-written
    last line waits for the next call. If the log was cleared or replaced, reading starts over."""
    try:
        size = os.path.getsize(log_path)
    except OSError:
        return [], pos
    if pos is None:
        return [], size
    if size < pos:                 # log was cleared / rotated
        pos = 0
    if size == pos:
        return [], pos
    try:
        with open(log_path, "rb") as f:
            f.seek(pos)
            data = f.read(min(size - pos, 8_000_000))
    except OSError:
        return [], pos
    cut = data.rfind(b"\n")
    if cut < 0:
        return [], pos
    text = data[:cut + 1].decode("utf-8", "ignore")
    events = []
    for line in text.splitlines():
        m = _AREA_RE.search(line)
        if m:
            events.append(("area", m.group(1)))
            continue
        m = _GEN_RE.search(line)
        if m:
            events.append(("area_level", int(m.group(1)), m.group(2)))
            continue
        m = _LEVEL_RE.search(line)
        if m:
            events.append(("level", m.group(1).strip(), m.group(2).strip(), int(m.group(3))))
            continue
        m = _SLAIN_RE.search(line)
        if m:
            events.append(("death", m.group(1).strip()))
    return events, pos + cut + 1


def current_zone(log_path: str) -> tuple:
    """(area name, area level) from the newest lines of the log, for when the tool starts mid-session."""
    if not log_path:
        return None, None
    a = _scan_back(log_path, _AREA_RE, limit=20_000_000)
    g = _scan_back(log_path, _GEN_RE, limit=20_000_000)
    return (a.group(1) if a else None), (int(g.group(1)) if g else None)


class Session:
    """What happened since the tool started: built only from the log and the tool's own checks."""

    def __init__(self, now: float | None = None):
        import time
        self.start = now if now is not None else time.time()
        self.start_level = None
        self.level = None
        self.deaths = {}           # area -> count
        self.areas = []            # in order, no repeats
        self.checks = 0
        self.upgrades = 0
        self.best = None           # (pct, item display)

    def on_level(self, lvl: int):
        if self.start_level is None:
            self.start_level = lvl
        self.level = lvl

    def on_area(self, area: str):
        if area and area not in self.areas:
            self.areas.append(area)

    def on_death(self, area: str) -> int:
        k = area or "?"
        self.deaths[k] = self.deaths.get(k, 0) + 1
        return self.deaths[k]

    def on_check(self, label: str, pct, display: str):
        self.checks += 1
        if (label or "").startswith("UPGRADE"):
            self.upgrades += 1
            if pct is not None and (self.best is None or pct > self.best[0]):
                self.best = (pct, display)

    def summary(self, now: float | None = None) -> list:
        import time
        mins = int(((now if now is not None else time.time()) - self.start) // 60)
        dur = f"{mins // 60}h {mins % 60:02d}m" if mins >= 60 else f"{mins} min"
        out = [f"Time with the tool open: {dur}"]
        if self.level is not None:
            gained = self.level - (self.start_level or self.level)
            out.append(f"Level {self.level}" + (f"  (+{gained} this session)" if gained else ""))
        out.append(f"Areas visited: {len(self.areas)}")
        d = sum(self.deaths.values())
        out.append(f"Deaths: {d}" + (f"  (most in {max(self.deaths, key=self.deaths.get)})" if d > 1 else ""))
        out.append(f"Items checked: {self.checks}   Upgrades found: {self.upgrades}")
        if self.best:
            out.append(f"Best find: {self.best[1]}  (+{self.best[0]:.0f}%)")
        return out


# ---------------------------------------------------------------------------
# Build detection from captured gear
# ---------------------------------------------------------------------------
STYLE_BY_WEAPON = {
    "Bows": "Bow / projectile", "Crossbows": "Bow / projectile",
    "Wands": "Spells", "Staves": "Spells", "Sceptres": "Spells",
    "Quarterstaves": "Melee", "One Hand Maces": "Melee", "Two Hand Maces": "Melee", "One Hand Swords": "Melee",
    "Two Hand Swords": "Melee", "One Hand Axes": "Melee", "Two Hand Axes": "Melee", "Daggers": "Melee",
    "Claws": "Melee", "Flails": "Melee", "Spears": "Melee", "Talismans": "Melee",
}


def _gear_totals(build) -> dict:
    t = {}
    for s, it in build.slots.items():
        if s.startswith(("Flask", "Charm")):
            continue
        for k, v in it.stats.items():
            t[k] = t.get(k, 0) + v
    return t


def detect_profile(build, log_info: dict | None = None) -> dict:
    """Class / style / element / defence worked out from what the player is wearing."""
    t = _gear_totals(build)
    w1 = build.slots.get("Weapon 1")
    style = STYLE_BY_WEAPON.get(w1.item_class, "") if w1 else ""
    if t.get("minion_levels", 0) or t.get("minion_damage", 0) >= 20:
        style = "Minions"
    if not style:
        style = "Spells" if (t.get("spell_damage", 0) or t.get("spell_levels", 0) or t.get("cast_speed", 0)) else "Melee"

    score = {
        "Fire": t.get("added_fire", 0) + 0.3 * t.get("fire_damage", 0),
        "Cold": t.get("added_cold", 0) + 0.3 * t.get("cold_damage", 0),
        "Lightning": t.get("added_lightning", 0) + 0.3 * t.get("lightning_damage", 0),
        "Chaos": t.get("added_chaos", 0) + 0.3 * t.get("chaos_damage", 0),
        "Physical": t.get("added_phys", 0) + 0.2 * t.get("phys_damage_pct", 0),
    }
    elem_total = score["Fire"] + score["Cold"] + score["Lightning"] + 3 * t.get("extra_gain", 0) / 10
    top = max(score, key=score.get)
    if not any(score.values()):
        element = "Mixed / not sure"
    elif top == "Physical" and score["Physical"] > 1.5 * elem_total:
        element = "Physical"
    else:
        others = sorted((v for k, v in score.items() if k not in (top, "Physical")), reverse=True)
        if top != "Physical" and (not others or score[top] > 2 * others[0]):
            element = top
        else:
            element = "Mixed / not sure"

    import advisor_guide as guide  # local import: guide imports engine, not this module
    defence = guide.infer_defence(build) or "Hybrid"
    cls = (log_info or {}).get("cls") or ""
    return {"cls": cls, "style": style, "element": element, "defence": defence, "auto": True}


def estimated_level(build) -> int:
    reqs = [it.req_level for s, it in build.slots.items() if it.req_level]
    return (max(reqs) + 2) if reqs else 1


def describe(build) -> str:
    p = build.profile or {}
    bits = [p.get("cls") or None, p.get("style"),
            None if (p.get("element") or "").startswith("Mixed") else p.get("element"),
            "Elemental" if (p.get("element") or "").startswith("Mixed") and p.get("style") != "Minions" else None,
            p.get("defence_resolved") or p.get("defence")]
    return " · ".join(b for b in bits if b)


# ---------------------------------------------------------------- safe areas (towns and hideouts)
# Pop-ups that need a click only stay up in these; out in a combat area they shrink to a fading notice.
TOWNS = {
    # PoE2
    "Clearfell Encampment", "The Ardura Caravan", "Ziggurat Encampment", "Kingsmarch", "The Ziggurat Refuge",
    "Ziggurat Refuge", "The Refuge",
    # PoE1
    "Lioneye's Watch", "The Forest Encampment", "The Sarn Encampment", "Highgate", "Overseer's Tower",
    "The Bridge Encampment", "Oriath Docks", "Oriath", "Karui Shores", "The Rogue Harbour", "Kingsmarch",
}
_SAFE = re.compile(r"Hideout|Encampment|Refuge|Caravan|Menagerie|Rogue Harbour", re.I)


def is_safe_area(area: str) -> bool:
    """True for towns and hideouts (no monsters), False for anything else, including unknown areas.
    No area yet (the log hasn't said) counts as safe: you're most likely in town after logging in."""
    if not area:
        return True
    return area in TOWNS or bool(_SAFE.search(area))
