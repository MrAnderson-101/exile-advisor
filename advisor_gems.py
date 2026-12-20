"""Skills and supports: what to cut an Uncut Gem into, and which supports go with which skill.

All from the game's own data (assets/gems/poe2_gems.json, built by tools/build_gem_data.py from the RePoE
export, MIT). Nothing is guessed from build guides: a support is only offered if the game's own rules let
it support that skill, and "recommended" means the game itself lists it for that skill.

Your skills are kept in build.gems["skills"] (names) and build.gems["main_skill"].
"""
import json
import os
import re
from urllib.parse import quote, quote_plus

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(HERE, "assets", "gems", "poe2_gems.json")
_DATA = None

# Weapon item class (from your saved weapon) -> the gem groups the gem-cutting window uses
WEAPON_GROUPS = {
    "Bows": "Bow", "Crossbows": "Crossbow", "Quarterstaves": "Quarterstaff", "Spears": "Spear",
    "One Hand Maces": "Mace", "Two Hand Maces": "Mace", "One Hand Swords": "Sword", "Two Hand Swords": "Sword",
    "One Hand Axes": "Axe", "Two Hand Axes": "Axe", "Flails": "Flail", "Daggers": "Dagger & Trap",
    "Claws": "Dagger & Trap", "Talismans": "Primal", "Wands": "Elemental", "Staves": "Elemental",
    "Sceptres": "Occult",
}
COLOR_ATTR = {"r": "Strength", "g": "Dexterity", "b": "Intelligence", "w": ""}
CLASS_COLOR = {"Ranger": "g", "Deadeye": "g", "Pathfinder": "g", "Huntress": "g", "Amazon": "g", "Ritualist": "g",
               "Warrior": "r", "Titan": "r", "Warbringer": "r", "Smith of Kitava": "r",
               "Sorceress": "b", "Stormweaver": "b", "Chronomancer": "b", "Disciple of Varashta": "b",
               "Witch": "b", "Infernalist": "b", "Blood Mage": "b", "Lich": "b", "Abyssal Lich": "b",
               "Mercenary": "", "Witchhunter": "", "Gemling Legionnaire": "", "Tactician": "",
               "Monk": "", "Invoker": "", "Acolyte of Chayula": "", "Druid": "", "Oracle": "", "Shaman": "",
               "Duelist": "", }
ROLE_SHORT = {"damage": "damage skill", "mobility": "movement skill", "buff": "buff", "empower": "empowering skill",
              "mark": "mark", "curse": "curse", "warcry": "warcry", "minion": "minion", "totem": "totem",
              "trap": "trap", "grenade": "grenade", "trigger": "trigger skill", "other": "utility skill"}
ELEMENTS = ("fire", "cold", "lightning", "chaos", "physical")
ROLE_ORDER = ("damage", "mobility", "buff", "empower", "mark", "curse", "warcry", "minion", "totem", "trap", "grenade",
              "trigger", "other")
ROLE_NAME = {"damage": "a damage skill", "mobility": "a movement skill", "buff": "a buff (uses Spirit)", "empower": "a skill that powers up your next attacks",
             "mark": "a mark", "curse": "a curse", "warcry": "a warcry", "minion": "a minion",
             "totem": "a totem", "trap": "a trap", "grenade": "a grenade", "trigger": "a trigger (casts other skills)",
             "other": "a utility skill"}


def load(path: str = DATA_PATH) -> dict:
    global _DATA
    if _DATA is None or path != DATA_PATH:
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {"skills": {}, "supports": {}, "version": ""}
        d["skills"] = {k: v for k, v in d.get("skills", {}).items() if not k.startswith("[")}
        d["supports"] = {k: v for k, v in d.get("supports", {}).items() if not k.startswith("[")}
        if path != DATA_PATH:
            return d
        _DATA = d
    return _DATA


def data_version() -> str:
    return load().get("version", "")


# ---------------------------------------------------------------- lookups
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def find(name: str):
    """(name, entry, 'skill'|'support') for a gem name, or (None, None, None)."""
    d = load()
    n = _norm(name)
    for kind, table in (("skill", d["skills"]), ("support", d["supports"])):
        for k, v in table.items():
            if _norm(k) == n:
                return k, v, kind
    return None, None, None


def search(text: str, kind: str = "all", limit: int = 60) -> list:
    """Gem names matching what you typed: names that start with it first, then names that contain it,
    then tag matches ('lightning', 'bow'). Includes skills that come from items (weapon, runes, uniques):
    you can't cut those, but you can use them."""
    d = load()
    n = _norm(text)
    tables = [("skill", d["skills"]), ("support", d["supports"])]
    if kind in ("skill", "support"):
        tables = [t for t in tables if t[0] == kind]
    first, second, third = [], [], []
    for k_, table in tables:
        for name, v in table.items():
            if not v.get("tier") and (k_ == "support" or not v.get("types")):
                continue
            nn = _norm(name)
            if not n or nn.startswith(n):
                first.append(name)
            elif n in nn:
                second.append(name)
            elif any(n == _norm(t) for t in v.get("tags", []) + v.get("weapons", [])):
                third.append(name)
    return (sorted(first) + sorted(second) + sorted(third))[:limit]


def role(skill: dict) -> str:
    t = set(skill.get("types", []))
    if t & {"Movement", "Travel", "Jumping"} and not t & {"Herald"}:
        return "mobility"
    if "AppliesCurse" in t:
        return "curse"
    if "Mark" in t:
        return "mark"
    if t & {"Herald", "Aura"} or ({"Buff", "Persistent"} <= t) or skill.get("spirit"):
        return "buff"
    if "Warcry" in t:
        return "warcry"
    if "EmpowersOtherSkill" in t:
        return "empower"
    if t & {"CreatesMinion", "CreatesCompanion", "CreatesPackCompanion", "CreatesSkeletonMinion",
            "CreatesUndeadMinion"}:
        return "minion"
    if "SummonsTotem" in t:
        return "totem"
    if "ThrowsTrap" in t:
        return "trap"
    if "Grenade" in t:
        return "grenade"
    if t & {"Meta", "TriggersOtherSkill"} and not t & {"Attack", "Spell"}:
        return "trigger"
    if t & {"Attack", "Spell"} and "Hit" in t or "DamageOverTime" in t:
        return "damage"
    return "other"


def elements(entry: dict) -> set:
    return {e for e in ELEMENTS if e in entry.get("tags", [])}


# ---------------------------------------------------------------- support rules
def _rpn(expr: list, types: set) -> bool:
    """The game's support rules: a list of skill types, OR'd, with optional AND / OR / NOT in postfix order."""
    if not expr:
        return False
    stack = []
    for tok in expr:
        if tok == "AND" and len(stack) >= 2:
            b, a = stack.pop(), stack.pop()
            stack.append(a and b)
        elif tok == "OR" and len(stack) >= 2:
            b, a = stack.pop(), stack.pop()
            stack.append(a or b)
        elif tok == "NOT" and stack:
            stack.append(not stack.pop())
        else:
            stack.append(tok in types)
    return any(stack)


def can_support(sup: dict, skill: dict) -> bool:
    types = set(skill.get("types", []))
    if not types:
        return False
    if sup.get("excluded") and _rpn(sup["excluded"], types):
        return False
    return _rpn(sup.get("allowed") or [], types) if sup.get("allowed") else True


def family(name: str) -> str:
    """'Chain II' -> 'Chain' (tiers of one support share a family)."""
    return re.sub(r"\s+(I{1,3}|IV|V)$", "", name)


# ---------------------------------------------------------------- your build
def profile(build) -> dict:
    """What the gem advice needs from your build: weapon groups, attribute colour, elements, skills."""
    groups, colour = set(), ""
    slots = getattr(build, "slots", {}) or {}
    for slot in ("Weapon", "Weapon 1", "Main Hand", "Off Hand", "Weapon 2"):
        it = slots.get(slot)
        if it is not None and getattr(it, "item_class", "") in WEAPON_GROUPS:
            groups.add(WEAPON_GROUPS[it.item_class])
    if not groups:
        for it in slots.values():
            if getattr(it, "item_class", "") in WEAPON_GROUPS:
                groups.add(WEAPON_GROUPS[it.item_class])
    cls = getattr(build, "char_class", "") or ""
    colour = CLASS_COLOR.get(cls, "")
    if not colour and "Bow" in groups:
        colour = "g"
    prof = getattr(build, "profile", {}) or {}
    store = getattr(build, "gems", {}) or {}
    mine = [s for s in store.get("skills", []) if find(s)[0]]
    main = store.get("main_skill") or (mine[0] if mine else "")
    els = set()
    if main:
        n, e, k = find(main)
        if e:
            els |= elements(e)
    if str(prof.get("element", "")).lower() in ELEMENTS:
        els.add(str(prof["element"]).lower())
    return {"groups": groups, "colour": colour, "elements": els, "skills": mine, "main": main}


def add_skill(build, name: str, main: bool = False) -> bool:
    """Remember a skill you use (copying a cut skill gem does this). True if it was new."""
    n, e, kind = find(name)
    if not n or kind != "skill":
        return False
    prof = build.gems
    mine = prof.setdefault("skills", [])
    new = n not in mine
    if new:
        mine.append(n)
    if main or not prof.get("main_skill"):
        if role(e) == "damage" or main:
            prof["main_skill"] = n
    return new


def remove_skill(build, name: str):
    prof = build.gems
    prof["skills"] = [s for s in prof.get("skills", []) if s != name]
    if prof.get("main_skill") == name:
        dmg = [s for s in prof["skills"] if role(find(s)[1] or {}) == "damage"]
        prof["main_skill"] = dmg[0] if dmg else ""


# ---------------------------------------------------------------- advice
def supports_for(skill_name: str, build=None, limit: int = 10, max_tier: int = 5) -> list:
    """The best supports for a skill, best first. Each: name, tier, recommended, why, lines, others.
    One entry per support family (Chain I/II/III), showing the tiers there are."""
    d = load()
    n, skill, kind = find(skill_name)
    if not skill or kind != "skill":
        return []
    rec = skill.get("rec", [])
    rec_fam = {}
    for i, r in enumerate(rec):
        rec_fam.setdefault(family(r), i)
    prof = profile(build) if build is not None else {"groups": set(), "elements": set()}
    els = elements(skill) | prof["elements"]
    fams = {}
    for sname, sup in d["supports"].items():
        if not sup.get("tier") or sup["tier"] > max_tier or not can_support(sup, skill):
            continue
        fams.setdefault(family(sname), []).append((sup["tier"], sname, sup))
    out = []
    for fam, tiers in fams.items():
        tiers.sort()
        tier, sname, sup = tiers[0]
        score = 0.0
        reasons = []
        if fam in rec_fam:
            score += 100 - rec_fam[fam] * 3
            reasons.append("the game recommends it for this skill")
        sup_els = elements(sup)
        if sup_els & els:
            score += 12
            reasons.append(f"{'/'.join(sorted(sup_els & els))} like your skill")
        elif sup_els and els and not sup_els & els:
            score -= 20                       # e.g. a fire support on a lightning skill: works, but rarely wise
        shared = set(sup.get("tags", [])) & set(skill.get("tags", [])) - set(ELEMENTS)
        if shared:
            score += 2 * len(shared)
        if prof["groups"] and sup.get("weapons") and set(sup["weapons"]) & prof["groups"]:
            score += 3
        cap_txt, cap_state = capacity_note(sup, build) if build is not None else ("", None)
        if cap_state == "full":
            score -= 25                       # no room for another support of this colour right now
        penalty = [ln for ln in sup.get("lines", []) if re.search(r"\bless\b|\breduced\b|Cannot|cannot", ln)]
        if penalty:
            score -= 2 * len(penalty)
        out.append({"name": sname, "family": fam, "tier": tier, "tiers": [(t, nm) for t, nm, _ in tiers],
                     "recommended": fam in rec_fam, "why": "; ".join(reasons), "text": sup.get("text", ""),
                     "lines": sup.get("lines", []), "costs": penalty, "score": score,
                     "attr": COLOUR_STAT.get(sup.get("color", ""), ""), "capacity": cap_txt, "cap_state": cap_state})
    out.sort(key=lambda x: -x["score"])
    return out[:limit]


def _skill_score(name: str, e: dict, prof: dict) -> tuple:
    """(score, reasons) for how well a skill fits your build."""
    score, why = 0.0, []
    weapons = set(e.get("weapons", []))
    if prof["groups"]:
        if weapons & prof["groups"]:
            score += 10
            why.append(f"uses your {'/'.join(sorted(weapons & prof['groups'])).lower()}")
        elif weapons and role(e) == "damage":
            score -= 12
            why.append(f"needs a {'/'.join(sorted(weapons)).lower()}, not your weapon")
    if prof["colour"] and e.get("color") == prof["colour"]:
        score += 3
    els = elements(e)
    if prof["elements"] and els & prof["elements"]:
        score += 4
        why.append(f"{'/'.join(sorted(els & prof['elements']))} like your main skill")
    r = role(e)
    have_roles = {role(find(s)[1] or {}) for s in prof["skills"]}
    if r != "damage" and r not in have_roles:
        score += 5
        why.append(f"you have no {ROLE_SHORT[r]} yet")
    elif r == "damage" and "damage" in have_roles:
        score -= 2                          # another damage skill: fine, but less urgent than utility
    return score + e.get("tier", 0) * 0.5, why


def cut_options(level: int, gem: str = "skill", build=None, limit: int = 6) -> dict:
    """What to cut an Uncut Gem of this level into.
    gem: 'skill' (Uncut Skill Gem), 'spirit' (Uncut Spirit Gem) or 'support' (Uncut Support Gem).
    Returns {'now': [...], 'later': [...], 'verdict': str, 'owned': [...]}"""
    d = load()
    prof = profile(build) if build is not None else {"groups": set(), "colour": "", "elements": set(),
                                                        "skills": [], "main": ""}
    if gem == "support":
        return _support_options(level, dict(prof, _build=build), limit)
    kinds = {"skill": ("active",), "spirit": ("spirit",)}.get(gem, ("active",))
    now, later, owned = [], [], []
    for name, e in d["skills"].items():
        if e.get("kind") not in kinds or not e.get("tier"):
            continue
        if name in prof["skills"]:
            if e["tier"] <= level:
                owned.append(name)
            continue
        score, why = _skill_score(name, e, prof)
        row = {"name": name, "tier": e["tier"], "role": role(e), "why": why, "score": score,
               "desc": e.get("desc", ""), "spirit": e.get("spirit")}
        if e["tier"] <= level:
            now.append(row)
        elif e["tier"] <= level + 4 and score >= 8:
            later.append(row)
    now.sort(key=lambda r: -r["score"])
    later.sort(key=lambda r: (r["tier"], -r["score"]))
    good = [r for r in now if r["score"] >= 8]
    if good:
        verdict = f"Best pick for you: {good[0]['name']}"
    elif now:
        verdict = "Nothing here really fits your build: consider keeping the gem for a higher-level cut."
    else:
        verdict = "No gems of this kind at this level."
    if later and (not good or later[0]["score"] > good[0]["score"] + 4):
        verdict += f" {later[0]['name']} (level {later[0]['tier']}) would fit better if you can wait."
    return {"now": now[:limit], "later": later[:3], "verdict": verdict, "owned": owned}


def _support_options(level: int, prof: dict, limit: int) -> dict:
    d = load()
    targets = [s for s in ([prof["main"]] if prof["main"] else []) + prof["skills"] if s]
    targets = list(dict.fromkeys(targets))
    if not targets:
        return _general_supports(level, prof, limit)
    rows = {}
    for i, sk in enumerate(targets[:5]):
        for r in supports_for(sk, prof.get("_build"), limit=40, max_tier=level):
            fam_tiers = [t for t, _ in r["tiers"] if t <= level]
            best_t = max(fam_tiers) if fam_tiers else r["tier"]
            name = next(nm for t, nm in r["tiers"] if t == best_t)
            score = r["score"] - i * 15 + best_t
            prev = rows.get(r["family"])
            if not prev or score > prev["score"]:
                why = r["why"]
                if r.get("cap_state") == "full":
                    why = (why + "; " if why else "") + r["capacity"]
                rows[r["family"]] = {"name": name, "tier": best_t, "for": sk, "why": why,
                                     "score": score, "desc": r["text"], "lines": r["lines"]}
    now = sorted(rows.values(), key=lambda r: -r["score"])[:limit]
    verdict = f"Best pick: {now[0]['name']} for {now[0]['for']}" if now else "No supports at this level fit your skills."
    return {"now": now, "later": [], "verdict": verdict, "owned": []}


def _general_supports(level: int, prof: dict, limit: int) -> dict:
    """No skills known yet: supports of this level that work with the most skills for your weapon and
    attribute colour, so the card is still useful. Marked as general picks."""
    d = load()
    groups, colour = prof.get("groups") or set(), prof.get("colour") or ""
    pool = [(n, e) for n, e in d["skills"].items() if e.get("kind") == "active" and e.get("tier")
            and (not groups or not e.get("weapons") or set(e["weapons"]) & groups)
            and (not colour or e.get("color") in (colour, "w"))]
    # how often the game itself recommends each support family for skills you could use
    rec_count = {}
    for _n, e in pool:
        for r in set(family(x) for x in e.get("rec", [])):
            rec_count[r] = rec_count.get(r, 0) + 1
    fams = {}
    for sname, sup in d["supports"].items():
        t = sup.get("tier") or 0
        if not t or t > level or sup.get("lineage"):
            continue
        fit = sum(1 for _n, e in pool if can_support(sup, e))
        recs = rec_count.get(family(sname), 0)
        if not fit or not recs:
            continue
        score = recs * 10 + fit * 0.2 + t * 3 + (4 if groups and set(sup.get("weapons", [])) & groups else 0)
        if colour and sup.get("color") == colour:
            score += 3
        fam = family(sname)
        if fam not in fams or score > fams[fam]["score"]:
            fams[fam] = {"name": sname, "tier": t, "for": "", "score": score, "desc": sup.get("text", ""),
                         "lines": sup.get("lines", []),
                         "why": f"the game recommends it for {recs} skill{'s' if recs != 1 else ''}"
                                + (" for your weapon" if groups else "")}
    now = sorted(fams.values(), key=lambda r: -r["score"])[:limit]
    verdict = ("Good all-round picks for your weapon" if groups else "Good all-round picks") + \
        " (Ctrl+C your skill gems for picks made for them)"
    return {"now": now, "later": [], "owned": [], "verdict": verdict if now else
            "Copy (Ctrl+C) the skill gems you use first, so I know what to support.", "general": True}


# ---------------------------------------------------------------- copied gem text
_LEVEL = re.compile(r"(?:^|\n)Level:\s*(\d+)", re.I)
_UNCUT = re.compile(r"Uncut (Skill|Support|Spirit) Gem(?:\s*\(Level (\d+)\))?", re.I)


def parse_gem_text(text: str):
    """A copied gem (Ctrl+C) -> {'uncut': 'skill'|'support'|'spirit', 'level': n}
    or {'gem': name, 'kind': 'skill'|'support', 'level': n}. None if it isn't a gem."""
    if not text or "Item Class:" not in text:
        return None
    head = text.split("--------")[0]
    cls = re.search(r"Item Class:\s*(.+)", head)
    cls = cls.group(1).strip() if cls else ""
    m = _UNCUT.search(head) or (_UNCUT.search(text) if "Uncut" in cls else None)
    if m:
        lvl = m.group(2) or (_LEVEL.search(text).group(1) if _LEVEL.search(text) else "")
        if not lvl:
            m2 = re.search(r"Level\s*(\d+)", text)
            lvl = m2.group(1) if m2 else "1"
        return {"uncut": m.group(1).lower(), "level": int(lvl)}
    if "Gem" not in cls:
        return None
    lines = [ln.strip() for ln in head.splitlines() if ln.strip() and ":" not in ln]
    for ln in lines:
        n, e, kind = find(ln)
        if n:
            lv = _LEVEL.search(text)
            return {"gem": n, "kind": kind, "level": int(lv.group(1)) if lv else 0}
    return None


# ---------------------------------------------------------------- Spirit and build plans
def _spare_spirit(build):
    v = ((getattr(build, "player_stats", None) or {}).get("SpareSpirit"))
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def spirit_note(entry: dict, build, owned: bool = False):
    """One line on whether a buff's Spirit cost fits, or None if it reserves no Spirit.
    Uses 'Spare Spirit' from My gear → Advanced (what's left at the top of the Skills panel in game)."""
    cost = entry.get("spirit")
    if not cost:
        return None
    spare = _spare_spirit(build) if build is not None else None
    if spare is None:
        return (f"Reserves {cost} Spirit. Type your spare Spirit on My gear → Advanced and I'll say if it fits.",
                "info")
    if owned:
        return (f"Reserves {cost} Spirit (already counted in your spare {spare:g}).", "info")
    if spare >= cost:
        return (f"Reserves {cost} Spirit: fits (you have {spare:g} spare).", "ok")
    return (f"Reserves {cost} Spirit but you have {spare:g} spare: drop another buff or get more Spirit "
            "(body armour, amulet, sceptre, passives).", "warn")


def spirit_used(build) -> int:
    """Spirit your saved buffs reserve (from the game data; supports on them can change it)."""
    total = 0
    for s in profile(build)["skills"]:
        e = find(s)[1] or {}
        total += int(e.get("spirit") or 0)
    return total


GEAR_STATS = [
    ({"attack"}, ["attack speed", "accuracy", "critical hit chance"]),
    ({"spell"}, ["spell damage", "cast speed", "+ levels to spell skills"]),
    ({"projectile", "attack"}, ["+ levels to projectile skills (bows, quivers)"]),
    ({"minion"}, ["minion damage", "+ levels to minion skills"]),
    ({"duration"}, ["skill effect duration"]),
    ({"area"}, ["area of effect"]),
]


def gear_stats(entry: dict) -> list:
    """Stats worth looking for on gear for this skill, from its tags."""
    tags = set(entry.get("tags", []))
    out = []
    for need, stats in GEAR_STATS:
        if need <= tags:
            out += [s for s in stats if s not in out]
    for el in sorted(elements(entry)):
        if el == "physical":
            line = "physical damage (and added physical damage)" if "attack" in tags else "physical damage"
        else:
            line = f"{el} damage" + (f" and added {el} damage to attacks" if "attack" in tags else "")
        out.insert(0, line)
    return out[:6]


def build_plan(skill_name: str, build=None) -> dict:
    """A starter setup around one skill: its supports, one skill per useful role, and gear stats.
    {'main', 'supports': [...], 'companions': [(role, row)], 'gear': [...], 'spirit': int}"""
    n, e, kind = find(skill_name)
    if not n or kind != "skill":
        return {}
    prof = profile(build) if build is not None else {"groups": set(), "colour": "", "elements": set(),
                                                        "skills": [], "main": ""}
    prof = dict(prof, main=n, elements=elements(e) or prof["elements"], skills=list(prof["skills"]) + [n])
    if not prof["groups"] and e.get("weapons"):
        prof["groups"] = set(e["weapons"])
    if not prof["colour"]:
        prof["colour"] = e.get("color", "")
    sups = supports_for(n, build, limit=5)
    d = load()
    best = {}
    for name, x in d["skills"].items():
        if not x.get("tier") or name == n:
            continue
        have = name in prof["skills"]
        r = role(x)
        if r not in ("mobility", "buff", "mark", "curse", "empower", "warcry"):
            continue
        score, why = _skill_score(name, x, prof)
        if x.get("weapons") and prof["groups"] and not set(x["weapons"]) & prof["groups"]:
            continue
        score -= x["tier"] * 0.8                   # earlier is better for a starter
        if have:
            score += 100                           # one you already use wins its role
        if r not in best or score > best[r][0]:
            best[r] = (score, {"name": name, "tier": x["tier"], "why": why, "spirit": x.get("spirit"),
                               "have": have})
    order = ("buff", "mobility", "mark", "curse", "empower", "warcry")
    comps = [(r, best[r][1]) for r in order if r in best][:4]
    spirit = sum(int(c.get("spirit") or 0) for _, c in comps if _ == "buff")
    return {"main": n, "supports": sups, "companions": comps, "gear": gear_stats(e), "spirit": spirit}


# ---------------------------------------------------------------- outside references (opened in your browser)
def links(name: str) -> list:
    """(label, url) pairs for reading more about a gem: guides and databases. Exile Advisor never downloads
    these pages; clicking opens them in your own browser."""
    q = lambda site: "https://www.google.com/search?q=" + quote_plus(f'"{name}" PoE2 build site:{site}')  # noqa: E731
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")
    return [("Maxroll guides", q("maxroll.gg")),
            ("Mobalytics guides", q("mobalytics.gg")),
            ("poe2db", "https://poe2db.tw/us/" + quote(name.replace(" ", "_"))),
            ("Mobalytics gem page", "https://mobalytics.gg/poe-2/database/gems/" + slug)]


TRUST_NOTE = ("Works = the game's rules allow it.  Game's pick = GGG itself lists it for this skill. "
              "Neither means proven strongest: check a guide or the ladder for that.")
SUPPORT_RULE = ("In game you can't socket two of the same support at once, or two tiers of one support "
                "(like Chain I and Chain II) in one skill.")


# ---------------------------------------------------------------- support gem capacity (1.0)
# The top of the game's Skills panel shows "Support Gem Capacity: Str (4/7), Dex (3/5), Int (1/6)": each
# support uses capacity of its colour's attribute. Typed on My gear → Advanced (the panel can't be copied).
COLOUR_STAT = {"r": "Str", "g": "Dex", "b": "Int"}


def parse_capacity(text: str) -> dict:
    """'Str (4/7), Dex (3/5), Int (1/6)' or '4/7 3/5 1/6' -> {'Str': (4, 7), ...}. {} if it can't tell."""
    out = {}
    named = re.findall(r"(Str|Dex|Int)\w*\D{0,6}?(\d+)\s*/\s*(\d+)", text or "", re.I)
    if named:
        for k, u, t in named:
            out[k[:3].title()] = (int(u), int(t))
        return out
    pairs = re.findall(r"(\d+)\s*/\s*(\d+)", text or "")
    if len(pairs) == 3:
        for k, (u, t) in zip(("Str", "Dex", "Int"), pairs):
            out[k] = (int(u), int(t))
    return out


def capacity(build) -> dict:
    ps = getattr(build, "player_stats", None) or {}
    out = {}
    for k in ("Str", "Dex", "Int"):
        u, t = ps.get(f"Cap{k}Used"), ps.get(f"Cap{k}Max")
        if u is not None and t is not None:
            out[k] = (int(u), int(t))
    return out


def set_capacity(build, cap: dict):
    for k in ("Str", "Dex", "Int"):
        for suffix in ("Used", "Max"):
            build.player_stats.pop(f"Cap{k}{suffix}", None)
        if k in cap:
            build.player_stats[f"Cap{k}Used"], build.player_stats[f"Cap{k}Max"] = cap[k]


def capacity_text(build) -> str:
    cap = capacity(build)
    return "  ·  ".join(f"{k} {u}/{t}" for k, (u, t) in cap.items()) if cap else ""


def capacity_note(sup: dict, build):
    """(text, 'ok'|'full'|None) for whether there's room for this support's colour."""
    stat = COLOUR_STAT.get(sup.get("color", ""))
    cap = capacity(build) if build is not None else {}
    if not stat:
        return ("", None)
    if stat not in cap:
        return (stat, None)
    u, t = cap[stat]
    if u >= t:
        return (f"{stat} full ({u}/{t})", "full")
    return (f"{stat} {u}/{t}: room for {t - u}", "ok")
