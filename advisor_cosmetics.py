"""Your cosmetics: a checklist built from your own account's "View microtransactions" page.

Nothing is downloaded. You open that page in your browser (it's behind your login, so Exile Advisor never
sees it), select all, copy, and import from the clipboard. Each entry on the page looks like:

    Divine Surge Character Effect
    Arbiter of Divinity Supporter Pack            <- where it came from (optional)
    pc - Dec 13, 2026, 1:30:07 AM

or, for something bought with points:

    Conquerors Of Wraeclast Mystery Box
    50
    pc - Dec 16, 2026, 1:32:19 AM

Cosmetics are shared by PoE1 and PoE2 on one account, so there's one list for both games.
"""
import json
import os
import re
import time

PLATFORMS = r"(?:pc|steam|epic|xbox|sony|playstation|ps4|ps5|console)"
DATE_LINE = re.compile(rf"^\s*(?P<plat>{PLATFORMS})\s*[-–]\s*(?P<date>[A-Z][a-z]{{2}} \d{{1,2}}, \d{{4}}"
                       r"(?:,\s*\d{1,2}:\d{2}(?::\d{2})?\s*[AP]M)?)\s*$", re.I)
PRICE_LINE = re.compile(r"^\s*\d[\d,]*\s*(?:points?|coins?)?\s*$", re.I)
CONSUMED = re.compile(r"^Consumed\s+\d+x\s+(.+)$", re.I)
NOISE = re.compile(r"^(search|«|<|>|»|overview|private leagues|season & events|achievements|challenges|"
                   r"characters|stash showcase|badges|change avatar|manage account|manage applications|"
                   r"rename character|restore character|refund mtx|merchant's tab upgrade|view transactions|"
                   r"view microtransactions|digital downloads|my designs|refer a friend|item filters|"
                   r"recent forum posts)$", re.I)

# (type, words that give it away), checked in order: the first match wins
TYPES = [
    ("Mystery boxes", ("mystery box",)),
    ("Supporter packs", ("supporter pack", " pack")),
    ("Stash & account", ("stash tab", "tab bundle", "character slot", "guild stash", "merchant", "tab upgrade",
                         "premium stash", "affliction", "unique stash", "currency stash", "map stash",
                         "tracking scroll", "league tracking")),
    ("Portals", ("portal",)),
    ("Portraits & frames", ("portrait", "frame", "avatar", "nameplate")),
    ("Dodge roll & movement", ("dodge roll", "movement effect", "dash effect", "blink")),
    ("Pets", ("pet",)),
    ("Footprints", ("footprint",)),
    ("Hideout", ("hideout", "decoration", "decor", "curio", "totem pole", "statue", "banner", "crate",
                 "animal", "lantern", "throne", "rug", "fountain")),
    ("Character effects", ("character effect", "aura effect", "buff effect", "spectral", "halo", "body effect")),
    ("Weapon effects", ("weapon effect", "weapon skin", "bow skin", "sword skin", "staff skin", "wand skin",
                        "quiver", "shield skin", "weapon", "bow", "sword", "axe", "mace", "staff", "dagger",
                        "claw", "wand", "sceptre", "spear", "flail", "crossbow", "quarterstaff")),
    ("Armour & attachments", ("armour set", "body armour", "helmet", "gloves", "boots", "cloak", "wings",
                              "back attachment", "attachment", "mask", "hood", "crown", "circlet", "shield",
                              "armour", "set")),
    ("Emotes & dances", ("dance", "emote", "gesture", "taunt")),
    ("Skill effects", ("effect",)),
]


def category(name, source=""):
    n = f" {name.lower()} "
    for t, words in TYPES:
        if any(w in n for w in words):
            return t
    return "Other"


def _date(text):
    for fmt in ("%b %d, %Y, %I:%M:%S %p", "%b %d, %Y, %I:%M %p", "%b %d, %Y"):
        try:
            return time.strftime("%Y-%m-%d %H:%M:%S", time.strptime(text.strip(), fmt))
        except ValueError:
            continue
    return text.strip()


SOURCE_HINT = re.compile(r"(^consumed\s+\d+x\s)|(\bpack\b)|(\bsupporter\b)|(\bgift\b)|(\breward\b)|(\btwitch\b)|"
                         r"(\bpromotion\b)|(\bbonus\b)|(\bpre-?order\b)", re.I)
TRAILING_PRICE = re.compile(r"^(?P<name>.*\S)(?:\t+|\s{2,})(?P<price>\d[\d,]*)\s*$")


def _entry(block, plat, date):
    """One entry from the lines just above its date line. Read from the bottom up, so page headers and menus
    above the first entry are ignored: [name], [name, price], [name, source] or [name, price, source]."""
    price = None
    lines = list(block)
    while lines and PRICE_LINE.match(lines[-1]):          # a price straight above the date
        price = int(re.sub(r"\D", "", lines.pop()))
    if not lines:
        return None
    source = ""
    if len(lines) >= 2 and SOURCE_HINT.search(lines[-1]):
        source = lines.pop()
        while lines and PRICE_LINE.match(lines[-1]):
            price = int(re.sub(r"\D", "", lines.pop()))
    if not lines:
        return None
    name = lines[-1]
    m = TRAILING_PRICE.match(name)                          # "Name<tab>50" on one line
    if m:
        name, price = m.group("name"), int(re.sub(r"\D", "", m.group("price")))
    c = CONSUMED.match(source)
    return {"name": name, "source": c.group(1) if c else source, "price": price, "platform": plat.lower(),
            "when": _date(date), "type": category(name, source)}


def parse_mtx(text):
    """Every entry on a copied 'View microtransactions' (or 'View transactions') page, newest first as on
    the page: [{name, source, price, platform, when, type}]."""
    out, block = [], []
    for l in (text or "").replace("\r", "").split("\n"):
        l = l.strip()
        m = DATE_LINE.match(l)
        if m:
            e = _entry(block, m.group("plat"), m.group("date"))
            if e:
                out.append(e)
            block = []
        elif l and not NOISE.match(l):
            block.append(l)
    return out


def key(e):
    return (e.get("name", "").lower(), e.get("when", ""))


def merge(have, new):
    """Add entries we don't have yet (same name and same time = the same entry). Returns (list, added)."""
    seen = {key(e) for e in have}
    added = 0
    out = list(have)
    for e in new:
        if key(e) not in seen:
            seen.add(key(e))
            e = dict(e)
            e.setdefault("status", "own")
            out.append(e)
            added += 1
    out.sort(key=lambda e: e.get("when", ""), reverse=True)
    return out, added


def find(entries, q):
    """'Do I own this?': entries whose name contains every word typed."""
    words = [w for w in (q or "").lower().split() if w]
    if not words:
        return list(entries)
    return [e for e in entries if all(w in e.get("name", "").lower() or w in e.get("source", "").lower()
                                      for w in words)]


def owned_names(entries):
    """Distinct cosmetics you own (mystery boxes and duplicates left out)."""
    names = {}
    for e in entries:
        if e.get("status", "own") == "own" and e.get("type") != "Mystery boxes":
            names.setdefault(e["name"].lower(), e["name"])
    return sorted(names.values(), key=str.lower)


def summary(entries):
    own = [e for e in entries if e.get("status", "own") == "own"]
    by = {}
    for e in own:
        if e.get("type") != "Mystery boxes":
            by[e.get("type", "Other")] = by.get(e.get("type", "Other"), 0) + 1
    boxes = sum(1 for e in own if e.get("type") == "Mystery boxes")
    points = sum(e.get("price") or 0 for e in own)
    want = sum(1 for e in entries if e.get("status") == "want")
    return {"by_type": by, "boxes": boxes, "points": points, "want": want, "distinct": len(owned_names(entries))}


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def save(path, entries):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=0)
    os.replace(tmp, path)
