"""
Exile Advisor - the coach.

Three things, all from what you've copied (Ctrl+C) and what you've typed in from your character sheet:
  - coach_steps(build):           your few most important next steps, in order ("what do I do now?")
  - boss_readiness(build, card):  before a boss, are your resistances ready for what it hits with?
  - compare_charm_flask(item, build): charms and flasks compared like for like

It never reads the game itself. Everything comes from Ctrl+C text and numbers you type in, which is why
some checks say "type this in on My gear → Advanced" when they can't know it.
"""
from __future__ import annotations

import re

import advisor_engine as eng
import advisor_guide as guide

ELEMENTS = {"fire": "fire_res", "cold": "cold_res", "lightning": "lightning_res", "chaos": "chaos_res"}
# Ring bases that come with a resistance built in (the implicit line)
RING_BASE_RES = {"Ruby Ring": "fire", "Sapphire Ring": "cold", "Topaz Ring": "lightning"}
# Charms that guard against an element, by base
CHARM_ELEMENT = {"Ruby Charm": "fire", "Sapphire Charm": "cold", "Topaz Charm": "lightning"}
RUNE_FOR = {"fire": "Desert Rune", "cold": "Glacial Rune", "lightning": "Storm Rune"}
READY_RES = 50          # below this a boss's element really hurts


# ---------------------------------------------------------------- resistances
def resistances(build) -> tuple[dict, bool]:
    """{'fire': 68, ...} and whether they're from your character sheet (exact) or added up from gear."""
    res, entered = guide._res_status(build)
    out = {}
    for key, _label, cur in res:
        for el, k in ELEMENTS.items():
            if k == key:
                out[el] = cur
    return out, entered


# ---------------------------------------------------------------- boss readiness
def boss_readiness(build, card: dict) -> list[tuple[bool, str]]:
    """[(ok, line)]: one line per element the boss hits with, plus its weakness."""
    lines = []
    if build is None:
        return lines
    res, entered = resistances(build)
    src = "" if entered else " (from your gear; type your character sheet numbers in for exact ones)"
    for el in card.get("damage", []):
        if el not in res:
            continue
        cur = res[el]
        if cur >= eng.ELE_CAP:
            lines.append((True, f"{el.title()} resistance {cur:g}%: capped."))
        elif cur >= READY_RES:
            lines.append((True, f"{el.title()} resistance {cur:g}%: OK, {eng.ELE_CAP - cur:g}% short of the cap{src}."))
        else:
            lines.append((False, f"{el.title()} resistance {cur:g}%: this boss hits with {el}. "
                                 f"Get it to {READY_RES}%+ first ({RUNE_FOR.get(el, 'gear')}, rings, belt, "
                                 f"boots, gloves){src}."))
    w1 = build.slots.get("Weapon 1")
    if w1 and w1.req_level and build.level and build.level - w1.req_level >= 10:
        lines.append((False, f"Your weapon is from level {w1.req_level}: a newer one is the biggest damage jump."))
    weak = card.get("weak", [])
    if weak:
        lines.append((True, "Weak to " + ", ".join(weak) + ": a skill of that type hits harder."))
    return lines


# ---------------------------------------------------------------- coach
def _num(build, key):
    v = (build.player_stats or {}).get(key)
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def charm_slots(build) -> int | None:
    """Charm slots your belt gives, from its Ctrl+C text ('Has 2 Charm Slots')."""
    belt = build.slots.get("Belt")
    if not belt:
        return None
    m = re.search(r"Has (\d+) Charm Slots?", belt.raw or "\n".join(belt.mod_lines))
    return int(m.group(1)) if m else None


def coach_steps(build, card: dict | None = None, limit: int = 5) -> list[tuple[str, str]]:
    """Your most important next steps, best first: [(kind, text)], kind = 'fix' or 'tip'.
    Ordered by what usually costs players the most: resistances, then free power, then gear."""
    if build is None or not build.slots:
        return [("tip", "Hover each item you're wearing and press Ctrl+C so I can see your gear.")]
    steps = []
    res, entered = resistances(build)
    boss_els = set(card.get("damage", [])) if card else set()
    # 1. resistances, worst first, the boss's elements ahead of the rest
    short = sorted(((el, v) for el, v in res.items() if el != "chaos" and v < eng.ELE_CAP),
                   key=lambda x: (x[0] not in boss_els, x[1]))
    for el, v in short[:2]:
        if el not in boss_els and (v >= 60 or (boss_els and v >= 20)):
            continue          # before a boss, its elements come first; others only if very low
        if eng.GAME == "poe1":
            steps.append(("fix", f"{el.title()} resistance is {v:g}%: get it toward 75% (resistance on rings, belt, "
                                 "boots, gloves and helmet; a crafting bench craft fills an open suffix)."))
            continue
        how = f"{RUNE_FOR[el]} in an armour socket, a {'Topaz' if el == 'lightning' else 'Ruby' if el == 'fire' else 'Sapphire'} Ring, or crafted on rings/belt/boots/gloves"
        steps.append(("fix", f"{el.title()} resistance is {v:g}%: get it toward 75% ({how})."))
    if res and not entered:
        steps.append(("tip", "Type your resistances from the character sheet (C) on My gear → Advanced: "
                             + ("passives and flasks count too" if eng.GAME == "poe1" else
                                "runes, charms and passives count too") + ", so the sheet is exact."))
    # 2. free power you can claim right now
    unspent = _num(build, "UnspentPoints")
    if unspent and unspent > 0:
        steps.append(("fix", f"You have {unspent:g} unspent passive point{'s' if unspent != 1 else ''}: free power. "
                             "Resistance or life nodes near your path are a great use."))
    spare = _num(build, "SpareSpirit") if eng.GAME == "poe2" else None
    if spare and spare >= 30:
        steps.append(("fix", f"{spare:g} Spirit unused: turn on another aura or herald (most cost 30)."))
    # 3. weapon age
    w1 = build.slots.get("Weapon 1")
    if w1 and w1.req_level and build.level and build.level - w1.req_level >= 10:
        steps.append(("fix", f"Your weapon is from level {w1.req_level}: a newer one is your biggest damage jump. "
                             "Check vendors after every level-up."))
    # 4. ring bases working against you
    need = [el for el, v in short if el in RING_BASE_RES.values() and (v < 60 or el in boss_els)]
    for s in ("Ring 1", "Ring 2"):
        r = build.slots.get(s)
        has = RING_BASE_RES.get(r.base) if r else None
        if has and has not in need and need and res.get(has, 0) >= 60:
            want = need[0]
            base = next(b for b, e in RING_BASE_RES.items() if e == want)
            steps.append(("tip", f"Your {r.base} gives {has} resistance you have plenty of. "
                                 f"A {base} gives {want} instead."))
            break
    # 5. charms (PoE2 only)
    if eng.GAME == "poe1":
        steps.sort(key=lambda s: s[0] != "fix")
        return steps[:limit]
    slots = charm_slots(build)
    have = sum(1 for s in build.slots if s.startswith("Charm"))
    if slots and have < slots:
        steps.append(("tip", f"Your belt has {slots} charm slot{'s' if slots != 1 else ''} and I know of {have} "
                             f"charm{'s' if have != 1 else ''}: fill any empty slot (Ctrl+C your charms so I know)."))
    for el in sorted(boss_els):
        if res.get(el, 0) >= eng.ELE_CAP:
            continue
        base = next((b for b, e in CHARM_ELEMENT.items() if e == el), None)
        if base and not any(it.base == base for s, it in build.slots.items() if s.startswith("Charm")):
            steps.append(("tip", f"A {base} helps against {el} hits in this fight."))
    # fixes before tips, keep order otherwise
    steps.sort(key=lambda s: s[0] != "fix")
    return steps[:limit]


# ---------------------------------------------------------------- charms and flasks
_LASTS = re.compile(r"Lasts ([\d.]+) Seconds?", re.I)
_CONSUMES = re.compile(r"Consumes (\d+) of (\d+) Charges on use", re.I)
_RECOVERS = re.compile(r"Recovers (\d+) (Life|Mana) over ([\d.]+) Seconds?", re.I)
_PCT = lambda word: re.compile(r"(\d+)% (increased|reduced) " + word + r"$", re.I)
LOCAL = {"gain": _PCT("Charges gained"), "duration": _PCT("Duration"), "amount": _PCT("Amount Recovered"),
         "rate": _PCT("Recovery rate")}
_INSTANT = re.compile(r"(\d+)% of Recovery applied Instantly", re.I)


def charm_flask_stats(it) -> dict:
    """What a charm or flask does, from its Ctrl+C text. Property lines already include its own mods."""
    text = it.raw or "\n".join(it.mod_lines)
    # a flask with mods shows its changed numbers as "Recovers 180 (augmented) Mana over 2.50 Seconds"
    text = re.sub(r"\s*\((?:augmented|unmet)\)", "", text, flags=re.I)
    d = {}
    if m := _LASTS.search(text):
        d["duration"] = float(m.group(1))
    if m := _CONSUMES.search(text):
        d["per_use"], d["max"] = int(m.group(1)), int(m.group(2))
        d["uses"] = d["max"] // max(1, d["per_use"])
    if m := _RECOVERS.search(text):
        d["recover"], d["over"] = int(m.group(1)), float(m.group(3))
        d["speed"] = d["recover"] / max(0.1, d["over"])
    for line in text.splitlines():
        line = line.strip()
        if m := LOCAL["gain"].match(line):
            d["gain"] = int(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
        if m := _INSTANT.search(line):
            d["instant"] = int(m.group(1))
    return d


def _vs(a, b, key, better="more"):
    x, y = a.get(key), b.get(key)
    if x is None and y is None:
        return 0
    x, y = x or 0, y or 0
    if x == y:
        return 0
    return (1 if x > y else -1) * (1 if better == "more" else -1)


def compare_charm_flask(it, build):
    """A Verdict comparing a charm/flask with the one you have of the same kind, or None to fall back."""
    if it.item_class not in ("Charms", "Life Flasks", "Mana Flasks"):
        return None
    mine = None
    if build:
        if it.item_class == "Charms":
            same = [e for s, e in build.slots.items() if s.startswith("Charm") and e.base == it.base]
            mine = same[0] if same else None
            if mine is None:
                kinds = sorted({e.base for s, e in build.slots.items() if s.startswith("Charm")})
                el = CHARM_ELEMENT.get(it.base)
                tip = (f"Guards against {el} hits: worth a slot if {el} damage is what hurts you."
                       if el else "Pick charms by what keeps hurting or stopping you.")
                warns = [tip] + ([f"Your charms: {', '.join(kinds)}. Different charms do different jobs."] if kinds else
                                 ["Ctrl+C your charms so I can compare like for like."])
                return eng.Verdict("INFO", f"{it.base}: different charm", None, [], [], warns)
        else:
            mine = build.slots.get("Flask 1" if it.item_class == "Life Flasks" else "Flask 2")
    if mine is None:
        return eng.Verdict("INFO", f"{it.base}: nothing to compare with yet", None, [], [],
                           ["Ctrl+C the one you're using (or Ctrl+Alt+C to save it) and I'll compare like for like."])
    a, b = charm_flask_stats(it), charm_flask_stats(mine)
    gains, losses, score = [], [], 0
    checks = [("uses", "more", "uses before it's empty", 2), ("gain", "more", "% faster refill", 2),
              ("duration", "more", "s longer each time", 1)]
    if it.item_class != "Charms":
        checks = [("recover", "more", " more recovered", 2), ("speed", "more", "/s faster recovery", 1),
                  ("uses", "more", "uses before it's empty", 2), ("instant", "more", "% instant", 1),
                  ("gain", "more", "% faster refill", 1)]
    for key, better, words, wt in checks:
        r = _vs(a, b, key, better)
        if not r:
            continue
        diff = abs((a.get(key) or 0) - (b.get(key) or 0))
        txt = f"{diff:g}{'' if words.startswith(('%', 's', '/')) else ' '}{words}".replace("  ", " ")
        (gains if r > 0 else losses).append(txt)
        score += r * wt
    if not gains and not losses:
        return eng.Verdict("SIDEGRADE", "About the same as yours", 0.0, [], [], [], compared_to=mine.display)
    label = "UPGRADE" if score > 0 else "DOWNGRADE" if score < 0 else "SIDEGRADE"
    head = {"UPGRADE": "Better than yours", "DOWNGRADE": "Yours is better", "SIDEGRADE": "A trade-off"}[label]
    warns = []
    if gains and losses:
        warns.append("Firing more often usually beats lasting longer for boss fights."
                     if it.item_class == "Charms" else "Bigger, faster recovery usually wins.")
    return eng.Verdict(label, head, None, gains, losses, warns, compared_to=mine.display)
