"""Crafting & Selling: spot items worth crafting or selling, say how to craft them, and price-check them.

Everything comes from the game's own data (assets/craft/poe2_craft.json, built by tools/build_craft_data.py
from RePoE, MIT; trade site stat ids from Exiled Exchange 2, MIT). From a plain Ctrl+C it works out each
mod's tier (T1 = best), whether it's a prefix or suffix, how many open slots are left, and whether the base
and item level can still roll the best tiers.

It never contacts the trade site itself: "Price check" opens the official trade site in your browser with a
search for items like this one. You see the prices there.
"""
import json
import os
import re
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(HERE, "assets", "craft", "poe2_craft.json")
DEFAULT_LEAGUE = "Conquerors of Wraeclast"
DEFAULT_LEAGUES = {"poe2": DEFAULT_LEAGUE, "poe1": "Covens"}     # each game's current trade league
TRADE_SEARCH = {"poe2": "https://www.pathofexile.com/trade2/search/poe2/",
                "poe1": "https://www.pathofexile.com/trade/search/"}
TRADE_URL = "https://www.pathofexile.com/trade2/search/poe2/"
_DATA = None
_PATTERNS = None

# Item class (as the game copies it) -> the data's class name
CLASS_MAP = {
    "Body Armours": "Body Armour", "Helmets": "Helmet", "Gloves": "Gloves", "Boots": "Boots",
    "Shields": "Shield", "Bucklers": "Buckler", "Foci": "Focus", "Rings": "Ring", "Amulets": "Amulet",
    "Belts": "Belt", "Quivers": "Quiver", "Bows": "Bow", "Crossbows": "Crossbow", "Wands": "Wand",
    "Staves": "Staff", "Quarterstaves": "Warstaff", "Sceptres": "Sceptre", "Spears": "Spear", "Flails": "Flail",
    "Talismans": "Talisman", "Claws": "Claw", "Daggers": "Dagger", "One Hand Maces": "One Hand Mace",
    "Two Hand Maces": "Two Hand Mace", "One Hand Swords": "One Hand Sword", "Two Hand Swords": "Two Hand Sword",
    "One Hand Axes": "One Hand Axe", "Two Hand Axes": "Two Hand Axe", "Traps": "TrapTool"}
SHIELD_CLASSES = {"Shield", "TowerShield", "Targe", "CrestShield"}
DEFENCE_TAGS = ("str_armour", "dex_armour", "int_armour", "str_dex_armour", "str_int_armour", "dex_int_armour",
                "str_dex_int_armour")

# Mods buyers pay for, by family. A rough market sense, the same for everyone: no prices are fetched.
VALUED = re.compile(
    r"^(IncreasedLife|MaximumLife|LocalIncreasedEnergyShield|LocalEnergyShield|MovementVelocity|"
    r"GlobalIncrease\w*SkillGemLevel|IncreaseSocketedGemLevel|LocalPhysicalDamagePercent|LocalPhysicalDamage$|"
    r"Local(Fire|Cold|Lightning|Chaos)Damage$|LocalIncreasedAttackSpeed|IncreasedAttackSpeed|"
    r"(Spell)?CriticalStrike(Chance|Multiplier)|LocalCriticalStrike|SpellDamage|IncreasedCastSpeed|"
    r"\w*Spirit\w*|(Fire|Cold|Lightning|Chaos)Resistance|AllResistances|DamageGainedAs\w+|"
    r"ItemFoundRarity\w*|IncreasedWeaponElementalDamagePercent|Projectile\w*|AdditionalArrow\w*|"
    r"MinionDamage|LocalEvasionRating|LocalPhysicalDamageReductionRating)", re.I)
NUM = r"([+-]?\d+(?:\.\d+)?)"


def load(path=DATA_PATH):
    global _DATA, _PATTERNS
    if _DATA is None or path != DATA_PATH:
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {"bases": {}, "mods": [], "version": ""}
        _DATA, _PATTERNS = d, None
    return _DATA


def data_version():
    return load().get("version", "")


# ---------------------------------------------------------------- mod text -> pattern
def _pattern(line):
    """'+(100-119) to maximum Life' -> regex with one group per number, plus each number's (min, max)."""
    ranges, out, pos = [], [], 0
    for m in re.finditer(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)|(-?\d+(?:\.\d+)?)", line):
        out.append(re.escape(line[pos:m.start()]))
        if m.group(1) is not None:
            ranges.append((float(m.group(1)), float(m.group(2))))
        else:
            v = float(m.group(3))
            ranges.append((v, v))
        out.append(NUM)
        pos = m.end()
    out.append(re.escape(line[pos:]))
    pat = "".join(out).replace(r"\+" + NUM, NUM).replace(r"\-" + NUM, NUM)   # sign is part of the number
    return re.compile("^" + pat + "$", re.I), ranges


def _patterns():
    global _PATTERNS
    if _PATTERNS is None:
        _PATTERNS = []
        for m in load()["mods"]:
            for i, ln in enumerate(m["text"].split("\n")):
                rx, ranges = _pattern(ln.strip())
                _PATTERNS.append((rx, ranges, m, i))
    return _PATTERNS


# ---------------------------------------------------------------- bases
def find_base(item):
    """(base name, base data) for an item, also for magic items whose name wraps the base in affixes."""
    bases = load()["bases"]
    for cand in (item.base, item.name):
        if cand in bases:
            return cand, bases[cand]
    best = ""
    for cand in (item.name, item.base):
        for b in bases:
            if len(b) > len(best) and b in (cand or ""):
                best = b
    return (best, bases[best]) if best else ("", None)


def can_roll(mod, tags):
    """The game's rule: the first spawn tag the item has decides whether the mod can roll on it."""
    tagset = set(tags) | {"default"}
    for tag, weight in mod["spawn"]:
        if tag in tagset:
            return weight > 0
    return False


def base_rank(name, base):
    """(is a top base, the best drop level in its group). 'Top' = among the highest-level bases of its kind."""
    bases = load()["bases"]
    cls = base["class"]
    group = {cls} | (SHIELD_CLASSES if cls in SHIELD_CLASSES else set())
    dt = [t for t in base["tags"] if t in DEFENCE_TAGS]
    same = [b["drop"] for b in bases.values() if b["class"] in group and [t for t in b["tags"] if t in DEFENCE_TAGS] == dt]
    top = max(same) if same else base["drop"]
    if cls in ("Ring", "Amulet", "Belt"):
        return True, top                     # jewellery bases are picked for their implicit, not their level
    return base["drop"] >= top - 6, top


# ---------------------------------------------------------------- reading an item's mods
_TAG = re.compile(r"\s*\((implicit|rune|enchant|crafted|desecrated|fractured|augmented|unmet)\)\s*$", re.I)


def explicit_lines(item):
    out = []
    for ln in getattr(item, "mod_lines", []) or []:
        m = _TAG.search(ln)
        tag = (m.group(1).lower() if m else "")
        if tag in ("implicit", "rune", "enchant", "augmented", "unmet"):
            continue
        out.append((_TAG.sub("", ln).strip(), tag))
    return out


def read_mods(item):
    """Each explicit mod: line, side, tier, tiers, mod name, roll quality (0..1), fractured, valued."""
    name, base = find_base(item)
    if not base:
        return [], None
    tags = base["tags"]
    mods = load()["mods"]
    pats = _patterns()
    lines = explicit_lines(item)
    used, out = set(), []
    for li, (line, flag) in enumerate(lines):
        if li in used:
            continue
        best = None
        for rx, ranges, m, part in pats:
            mm = rx.match(line)
            if not mm or not can_roll(m, tags):
                continue
            vals = [float(x) for x in mm.groups()]
            if len(vals) != len(ranges):
                continue
            inside = all(min(a, b) - 0.01 <= v <= max(a, b) + 0.01 for v, (a, b) in zip(vals, ranges))
            if not inside:
                continue
            parts = m["text"].split("\n")
            if len(parts) > 1 and part != 0:
                continue                       # hybrids are matched from their first line
            if len(parts) > 1:                 # a hybrid needs its other line(s) on the item too
                others = [p for i, p in enumerate(parts) if i != 0]
                hits = []
                for p in others:
                    prx, _r = _pattern(p.strip())
                    hit = next((j for j, (l2, _f) in enumerate(lines) if j != li and j not in used and prx.match(l2)),
                               None)
                    hits.append(hit)
                if None in hits:
                    continue
            score = len(parts)
            if best is None or score > best[0]:
                rolls = [(v - min(a, b)) / (abs(b - a) or 1) for v, (a, b) in zip(vals, ranges) if a != b]
                best = (score, m, (sum(rolls) / len(rolls)) if rolls else 1.0,
                        hits if len(parts) > 1 else [])
        if best is None:
            out.append({"line": line, "side": "", "tier": 0, "tiers": 0, "name": "", "roll": None,
                        "fractured": flag == "fractured", "valued": False, "type": ""})
            continue
        _s, m, roll, hits = best
        for h in hits:
            used.add(h)
        family = sorted((x for x in mods if x["type"] == m["type"] and x["side"] == m["side"] and can_roll(x, tags)),
                        key=lambda x: -x["ilvl"])
        names = []
        for x in family:                       # tiers by distinct item level, best first
            if x["ilvl"] not in names:
                names.append(x["ilvl"])
        tier = names.index(m["ilvl"]) + 1 if m["ilvl"] in names else 0
        reach = [lv for lv in names if lv <= max(1, getattr(item, "item_level", 0) or 1)]
        out.append({"line": line, "side": m["side"], "tier": tier, "tiers": len(names), "name": m["name"],
                    "roll": roll, "fractured": flag == "fractured", "valued": bool(VALUED.match(m["type"])),
                    "type": m["type"], "mod": m, "best_reachable": (names.index(reach[0]) + 1) if reach else 0})
    return out, (name, base)


# ---------------------------------------------------------------- the assessment
# How easily an item counts as "worth a price check" (Settings → value alerts). Strict was the only rule
# before 1.18: three top-tier mods buyers want. Normal and Generous show more candidates.
STRICTNESS = ("Strict", "Normal", "Generous")


def _worth_selling(strong, decent, strictness="Normal"):
    s, d = len(strong), len(decent)
    if strictness == "Strict":
        return s >= 3 or (s >= 2 and d >= 4)
    if strictness == "Generous":
        return s >= 2 or (s >= 1 and d >= 3)
    return s >= 3 or (s >= 2 and d >= 3)


def assess(item, ssf=False, league=DEFAULT_LEAGUE, strictness="Normal"):
    """{'kind': 'sell'|'craft'|'base'|'', 'headline', 'reasons', 'steps', 'trade_url', 'mods', ...}"""
    res = {"kind": "", "headline": "", "reasons": [], "steps": [], "trade_url": "", "mods": [], "base": ""}
    rarity = (getattr(item, "rarity", "") or "").lower()
    if rarity not in ("normal", "magic", "rare") or not getattr(item, "identified", True):
        return res
    if getattr(item, "item_class", "") not in CLASS_MAP:
        return res
    mods, bi = read_mods(item)
    if not bi:
        return res
    bname, base = bi
    res["mods"], res["base"] = mods, bname
    ilvl = getattr(item, "item_level", 0) or 0
    top, _best = base_rank(bname, base)
    known = all(m["side"] for m in mods)
    pre = sum(1 for m in mods if m["side"] == "prefix")
    suf = sum(1 for m in mods if m["side"] == "suffix")
    cap = 1 if rarity == "magic" else 3
    open_pre, open_suf = (max(0, cap - pre), max(0, cap - suf)) if known else (None, None)
    res.update(prefixes=pre, suffixes=suf, open_prefix=open_pre, open_suffix=open_suf, top_base=top, ilvl=ilvl)
    strong = [m for m in mods if m["tier"] and m["tier"] <= 2 and m["valued"]]
    decent = [m for m in mods if m["tier"] and m["tier"] <= 3 and m["valued"]]
    corrupted = getattr(item, "corrupted", False)
    open_any = known and ((open_pre or 0) + (open_suf or 0)) > 0
    hi_ilvl = ilvl >= 75

    if rarity == "rare" and _worth_selling(strong, decent, strictness):
        res["kind"] = "sell"
        res["headline"] = "Worth a price check: strong mods buyers want" if not ssf else "A strong item: keep it"
    elif not corrupted and rarity == "rare" and len(strong) >= 2 and open_any:
        res["kind"] = "craft"
        res["headline"] = "Crafting project: strong mods with room for more"
    elif not corrupted and rarity == "magic" and (len(strong) >= 2 or (len(strong) == 1 and top and hi_ilvl)):
        res["kind"] = "craft"
        res["headline"] = "Crafting project: a strong start"
    elif not corrupted and rarity == "normal" and top and hi_ilvl:
        res["kind"] = "base"
        res["headline"] = "Crafting base: top base, high item level"
    else:
        return res

    if strong:
        res["reasons"].append(f"{len(strong)} top-tier mod{'s' if len(strong) > 1 else ''} buyers want: "
                              + ", ".join(f"T{m['tier']} {short(m)}" for m in strong[:4]))
    if top:
        res["reasons"].append(f"{bname} is one of the best {base['class'].lower()} bases")
    if ilvl:
        res["reasons"].append(f"item level {ilvl}: " + ("can roll the very best tiers" if ilvl >= 81 else
                              "can roll near-top tiers" if ilvl >= 75 else "too low for the best tiers"))
    if known and rarity in ("magic", "rare"):
        res["reasons"].append(f"open slots: {open_pre} prefix, {open_suf} suffix")
    if corrupted:
        res["reasons"].append("corrupted: it can't be crafted any more")
    res["steps"] = steps_for(item, res, ssf)
    res["trade_url"] = "" if ssf else trade_url(item, res, league)
    return res


def short(m):
    """'+112 to maximum Life' -> 'life'. Short label for a mod."""
    t = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", m.get("type", "")).lower()
    t = t.replace("local ", "").replace("increased ", "").replace("global increase ", "+ levels: ")
    return t.strip() or m["line"]


def steps_for(item, res, ssf=False):
    """The crafting order for this item, 1.0 rules. Short, in the order you'd do them."""
    rarity = (item.rarity or "").lower()
    s = []
    if res["kind"] == "sell" and ssf:
        s.append("Wear it if it fits your build, or stash it for another character: items like this are rare.")
        if (res.get("open_prefix") or 0) + (res.get("open_suffix") or 0) > 0 and not item.corrupted:
            s.append(_exalt_step(res))
        return s
    if res["kind"] == "sell":
        s.append("Don't craft on it first: a bad slam can lower its price. Price-check it as it is.")
        if any(m["roll"] is not None and m["roll"] < 0.5 for m in res["mods"] if m["tier"] and m["tier"] <= 2):
            s.append("Some top mods rolled low in their range: a Divine Orb rerolls the numbers (can go down too).")
        if (res.get("open_prefix") or 0) + (res.get("open_suffix") or 0) > 0 and not item.corrupted:
            s.append(_exalt_step(res) + " Only if the price check says it's worth more finished.")
        s.append("List it: price it a little under similar items on the trade site.")
        return s
    if rarity == "normal":
        s += ["Orb of Transmutation: makes it magic with 1 mod.",
              "Orb of Augmentation: adds a 2nd mod.",
              "Check the two mods: you want T1–T2 of something buyers want (life, resistances, + skill levels, "
              "movement speed on boots...). If not, it's cheap to start again on another base.",
              "Have an Essence for a mod you want? Use it on the magic item instead: it becomes rare with that "
              "mod guaranteed."]
    if rarity in ("normal", "magic"):
        s.append("Regal Orb: makes it rare and adds a 3rd mod.")
    s.append(_exalt_step(res))
    s += ["A bad mod landed? An Orb of Annulment removes a random mod. An Omen of Sinistral or Dextral "
          "Annulment limits it to prefixes or suffixes.",
          "A mod you can't lose? A Fracturing Orb locks one mod in place for good (do it before risky steps).",
          "Finished but numbers are low? A Divine Orb rerolls the values inside each mod's tier.",
          "Price-check, then list it. Corrupting (Vaal Orb) is a final gamble: after that it can't be crafted."]
    return s


def _exalt_step(res):
    op, os_ = res.get("open_prefix"), res.get("open_suffix")
    side = ""
    if op is not None and os_ is not None:
        if op and not os_:
            side = " You only have room for prefixes: use an Omen of Sinistral Exaltation so it lands there."
        elif os_ and not op:
            side = " You only have room for suffixes: use an Omen of Dextral Exaltation so it lands there."
    return "Exalted Orb: adds 1 random mod (up to 3 prefixes and 3 suffixes)." + side


# ---------------------------------------------------------------- price check link
def trade_url(item, res, league=DEFAULT_LEAGUE):
    """The official trade site, searching for the same base with the strongest mods at about this item's values.
    Opened in your browser; Exile Advisor never calls the site itself."""
    filters = []
    for m in sorted(res["mods"], key=lambda x: (x["tier"] or 99)):
        if not m.get("mod") or not m["valued"] or not m["tier"] or m["tier"] > 3:
            continue
        st = m["mod"]["stats"]
        if not st or not st[0].get("trade"):
            continue
        mm = re.findall(r"[+-]?\d+(?:\.\d+)?", m["line"])
        if not mm:
            continue
        val = float(mm[-1] if "Adds" in m["line"] else mm[0])
        filters.append({"id": st[0]["trade"], "value": {"min": round(val * 0.85, 1) if val % 1 else int(val * 0.85)}})
        if len(filters) >= 4:
            break
    cls = CLASS_MAP.get(item.item_class, "")
    q = {"query": {"status": {"option": "online"}, "stats": [{"type": "and", "filters": filters}],
                   "filters": {"type_filters": {"filters": {"rarity": {"option": "nonunique"}}}}},
         "sort": {"price": "asc"}}
    if res.get("base") and cls not in ("Ring", "Amulet", "Belt"):
        q["query"]["type"] = res["base"]
    elif res.get("base"):
        q["query"]["type"] = res["base"]
    return TRADE_URL + quote(league or DEFAULT_LEAGUE) + "?q=" + quote(json.dumps(q, separators=(",", ":")))


# ---------------------------------------------------------------- the guide (How to page and quick menu)
GUIDE = [
    ("1. Spot it", [
        "Ctrl+C items as you loot. Exile Advisor reads every mod's tier (T1 = best) and flags:",
        "  💰 Worth a price check: 3+ top-tier mods buyers want.",
        "  ⚒ Crafting project: strong mods with room for more, or a strong magic start.",
        "  ⚒ Crafting base: a top base with a high item level (75+, best is 81+).",
        "A crafting card opens with the reasons, the steps and a Price check link."]),
    ("2. Pick the base", [
        "Item level decides which tiers can roll: the best tiers of most mods need 75–82.",
        "Higher-level bases have better defences or damage. Jewellery is picked for its implicit.",
        "White bases are cheap: start many, keep the good ones."]),
    ("3. Craft in this order", [
        "Transmutation (1 mod) → Augmentation (2nd mod) → check both are T1–T2 of something wanted.",
        "Or an Essence on the magic item: rare with that mod guaranteed.",
        "Regal Orb: rare, adds a 3rd mod. Exalted Orbs: add mods up to 3 prefixes + 3 suffixes.",
        "Omens steer the next orb: Sinistral = prefixes only, Dextral = suffixes only. Activate the omen in your "
        "inventory first.",
        "Bad mod: Orb of Annulment removes one at random (omens can limit it to one side).",
        "Fracturing Orb locks a mod you can't lose. Divine Orb rerolls numbers within their tiers.",
        "Vaal Orb last, if at all: a corrupted item can't be crafted again."]),
    ("4. Sell it", [
        "Price check opens the official trade site with a search for items like yours. Look at the cheapest few "
        "that match, and price a little under them.",
        "Big trades are priced in Divine Orbs, everyday ones in Exalted Orbs.",
        "Playing SSF? Turn on Settings → I play SSF: the same flags tell you what's worth keeping instead."]),
    ("5. Gambling (gold)", [
        "Each town has a gambler who sells unidentified items of a random rarity for gold.",
        "What you can gamble is limited by unique monsters you've killed in the current act, and the price "
        "rises with your level.",
        "Rings, amulets and wands are popular gambles: good ones are rare drops. Weapons and armour cost less.",
        "An Omen of Gambling gives the next gamble a 50% chance to cost no gold (and the omen is kept then).",
        "Ctrl+C what you get: the same flags show if it's worth crafting or selling."]),
]


def unique_trade_url(item, league, game="poe2"):
    """The official trade site searching for this unique by name and base, cheapest first. Opened in your
    browser; Exile Advisor never calls the site itself."""
    q = {"query": {"status": {"option": "online"}, "name": item.name, "type": item.base},
         "sort": {"price": "asc"}}
    league = league or DEFAULT_LEAGUES.get(game, DEFAULT_LEAGUE)
    return TRADE_SEARCH.get(game, TRADE_URL) + quote(league) + "?q=" + quote(json.dumps(q, separators=(",", ":")))
