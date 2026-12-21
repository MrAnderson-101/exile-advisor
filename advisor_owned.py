"""What I have: counts of uncut gems, runes, soul cores and other socketables you own.

The game doesn't let any tool read your stash, so the counts come from you: click a cell in the grid,
or turn on a stash sweep and press Ctrl+C on each item in a stash tab. Kept per character in the
character's build file (build.owned), so backups include it.

Gem level limits (checked Dec 2026, PoE2 1.0): Uncut Skill Gems drop at levels 1-20, Uncut Spirit Gems
at 4-20, Uncut Support Gems at 1-5. They live in GEM_ROWS only, so a patch that changes them is one line.
"""
import re

# kind -> (row title, lowest level, highest level)
GEM_ROWS = {
    "skill": ("Uncut Skill Gem", 1, 20),
    "spirit": ("Uncut Spirit Gem", 4, 20),
    "support": ("Uncut Support Gem", 1, 5),
}
# Item classes the game uses for runes, soul cores, talismans and similar (Ctrl+C "Item Class:" line)
SOCKETABLE_CLASSES = ("Socketables", "Augments", "Soul Cores", "Runes")
SOCKETABLE_WORDS = re.compile(r"\b(Rune|Soul Core|Talisman|Idol)\b", re.I)


def empty() -> dict:
    return {"gems": {k: {} for k in GEM_ROWS}, "items": {}}


def ensure(build) -> dict:
    """build.owned, filled in with the empty structure where missing."""
    o = getattr(build, "owned", None)
    if not isinstance(o, dict):
        o = {}
    o.setdefault("gems", {})
    for k in GEM_ROWS:
        o["gems"].setdefault(k, {})
    o.setdefault("items", {})
    build.owned = o
    return o


def levels(kind: str) -> list:
    _t, lo, hi = GEM_ROWS[kind]
    return list(range(lo, hi + 1))


def gem_count(owned: dict, kind: str, level: int) -> int:
    return int(owned.get("gems", {}).get(kind, {}).get(str(level), 0) or 0)


def add_gem(owned: dict, kind: str, level: int, n: int = 1) -> int:
    """Add (or with n<0 remove) uncut gems of one level. Returns the new count. Levels outside the game's
    range are clamped to it, so a typo can't make a level-25 cell."""
    if kind not in GEM_ROWS:
        return 0
    _t, lo, hi = GEM_ROWS[kind]
    level = max(lo, min(hi, int(level)))
    row = owned.setdefault("gems", {}).setdefault(kind, {})
    new = max(0, int(row.get(str(level), 0) or 0) + n)
    if new:
        row[str(level)] = new
    else:
        row.pop(str(level), None)
    return new


def add_item(owned: dict, name: str, n: int = 1) -> int:
    items = owned.setdefault("items", {})
    new = max(0, int(items.get(name, 0) or 0) + n)
    if new:
        items[name] = new
    else:
        items.pop(name, None)
    return new


def best_gem(owned: dict, kind: str) -> int:
    """Highest level of uncut gem of this kind you have (0 if none)."""
    row = owned.get("gems", {}).get(kind, {})
    have = [int(k) for k, v in row.items() if int(v or 0) > 0]
    return max(have) if have else 0


def gems_at_least(owned: dict, kind: str, level: int) -> int:
    """Lowest level you own that is >= level (the cheapest gem that can make it), 0 if none."""
    row = owned.get("gems", {}).get(kind, {})
    ok = sorted(int(k) for k, v in row.items() if int(v or 0) > 0 and int(k) >= level)
    return ok[0] if ok else 0


def total(owned: dict) -> int:
    g = sum(int(v or 0) for row in owned.get("gems", {}).values() for v in row.values())
    return g + sum(int(v or 0) for v in owned.get("items", {}).values())


def clear(owned: dict, what: str = "all"):
    if what in ("all", "gems"):
        owned["gems"] = {k: {} for k in GEM_ROWS}
    if what in ("all", "items"):
        owned["items"] = {}


# ---------------------------------------------------------------- copied items
_STACK = re.compile(r"^Stack Size:\s*([\d,.]+)\s*/", re.M)
_UNCUT = re.compile(r"Uncut (Skill|Support|Spirit) Gem\s*\((?:Level|level)\s*(\d+)\)")


def read_copy(text: str):
    """A Ctrl+C'd item -> ('gem', kind, level, count) or ('item', name, count), or None if it isn't something
    the grid counts. Works on the game's own clipboard text."""
    if not text or "Item Class:" not in text:
        return None
    head = text.split("--------")[0]
    m = _UNCUT.search(head) or _UNCUT.search(text)
    stack = _STACK.search(text)
    try:
        n = int(stack.group(1).replace(",", "").replace(".", "")) if stack else 1
    except ValueError:
        n = 1
    if m:
        return ("gem", m.group(1).lower(), int(m.group(2)), max(1, n))
    cls = re.search(r"Item Class:\s*(.+)", head)
    cls = cls.group(1).strip() if cls else ""
    lines = [ln.strip() for ln in head.splitlines() if ln.strip() and ":" not in ln]
    name = lines[-1] if lines else ""
    if not name:
        return None
    if cls in SOCKETABLE_CLASSES or (cls.startswith("Stackable Currency") and SOCKETABLE_WORDS.search(name)):
        return ("item", name, max(1, n))
    return None


def apply_copy(owned: dict, got, n_sign: int = 1):
    """Add what read_copy() found. Returns a short description: 'Uncut Skill Gem (level 9) ×1'."""
    if not got:
        return ""
    if got[0] == "gem":
        _k, kind, lvl, n = got
        add_gem(owned, kind, lvl, n * n_sign)
        return f"{GEM_ROWS[kind][0]} (level {lvl}) ×{n}"
    _k, name, n = got
    add_item(owned, name, n * n_sign)
    return f"{name} ×{n}"


# ---------------------------------------------------------------- stash sweep
class Sweep:
    """Stash sweep: while on, each Ctrl+C on a countable item adds it, quietly. It stays on until you click
    Done (no timer). It pauses itself while you're in a combat area, so a copy out in a map isn't swept."""

    def __init__(self):
        self.on = False
        self.count = 0
        self.last = ""
        self.added = {}          # this sweep: 'Uncut Skill Gem (level 9)' / 'Glacial Rune' -> how many
        self.currency = {}       # this sweep: currency name -> how many (not kept: just for the totals)
        self.gear = {}           # this sweep: slot -> (upgrade %, item name) for gear worth wearing

    def start(self, owned: dict, fresh: bool = False):
        if fresh:
            clear(owned)
        self.on, self.count, self.last = True, 0, ""
        self.added, self.currency, self.gear = {}, {}, {}

    def stop(self) -> int:
        self.on = False
        return self.count

    def take(self, owned: dict, text: str, in_combat: bool = False):
        """Returns the description of what was added, '' if not countable, None if paused or off."""
        if not self.on or in_combat:
            return None
        got = read_copy(text)
        if not got:
            cur = read_currency(text)
            if not cur:
                return ""
            name, n = cur
            self.currency[name] = self.currency.get(name, 0) + n
            self.last = f"{name} ×{n}"
            self.count += n
            return self.last
        self.last = apply_copy(owned, got)
        key = self.last.rsplit(" ×", 1)[0]
        self.added[key] = self.added.get(key, 0) + got[-1]
        self.count += got[-1]
        return self.last

    def note_gear(self, slot: str, pct: float, name: str):
        """A piece of gear copied during the sweep that beats what you wear: keep the best one per slot."""
        if slot and pct and (slot not in self.gear or pct > self.gear[slot][0]):
            self.gear[slot] = (round(pct), name)


def read_currency(text: str):
    """A copied stackable currency (orbs, shards, omens...) -> (name, stack size), or None. Runes, soul cores
    and uncut gems are counted by read_copy() instead."""
    if not text or "Item Class:" not in text:
        return None
    head = text.split("--------")[0]
    cls = re.search(r"Item Class:\s*(.+)", head)
    cls = cls.group(1).strip() if cls else ""
    if not (cls.startswith("Stackable Currency") or cls in ("Omen", "Omens", "Distilled Emotions", "Catalysts",
                                                            "Splinters", "Breach Splinters")):
        return None
    lines = [ln.strip() for ln in head.splitlines() if ln.strip() and ":" not in ln]
    name = lines[-1] if lines else ""
    if not name or SOCKETABLE_WORDS.search(name):
        return None
    stack = _STACK.search(text)
    try:
        n = int(stack.group(1).replace(",", "").replace(".", "")) if stack else 1
    except ValueError:
        n = 1
    return name, max(1, n)
