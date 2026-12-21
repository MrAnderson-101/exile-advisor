"""
Exile Advisor - guide layer for newer players.

Turns a few simple choices (class, how you deal damage, which element, how you
stay alive) into stat priorities, per-slot "what to look for" goals, and
plain-English build basics. Nothing here reads the game: it works only from
what you tell it and the gear you captured with Ctrl+C.
"""
from __future__ import annotations

import re

import advisor_engine as eng

CLASSES = ["Warrior", "Sorceress", "Ranger", "Monk", "Mercenary", "Witch", "Huntress", "Druid", "Shadow", "Duelist", "Other"]

STYLES = {
    "Spells":            "You cast spells (e.g. fireballs, lightning, frost).",
    "Minions":           "Your summons do the fighting.",
    "Bow / projectile":  "Bows, crossbows, spears thrown or other projectile attacks.",
    "Melee":             "You hit things up close with a weapon or fists.",
}
ELEMENTS = ["Physical", "Fire", "Cold", "Lightning", "Chaos", "Mixed / not sure"]
DEFENCES = {
    "Auto (from my gear)": "Worked out from the armour you captured.",
    "Life + Armour":       "Tanky, strength-based. Big life, Armour bases.",
    "Life + Evasion":      "Dodgy, dexterity-based. Big life, Evasion bases.",
    "Energy Shield":       "Intelligence-based. Energy Shield bases, less life.",
    "Hybrid":              "Mixed bases (e.g. Armour/Evasion). Life plus a bit of each.",
}

# Class -> sensible defaults so a brand-new player can just click through.
CLASS_DEFAULTS = {
    "Warrior":   ("Melee", "Physical", "Life + Armour"),
    "Sorceress": ("Spells", "Lightning", "Energy Shield"),
    "Ranger":    ("Bow / projectile", "Mixed / not sure", "Life + Evasion"),
    "Monk":      ("Melee", "Cold", "Hybrid"),
    "Mercenary": ("Bow / projectile", "Physical", "Hybrid"),
    "Witch":     ("Minions", "Chaos", "Energy Shield"),
    "Huntress":  ("Bow / projectile", "Physical", "Life + Evasion"),
    "Shadow":    ("Melee", "Chaos", "Hybrid"),          # daggers and stealth, dexterity/intelligence
    "Duelist":   ("Melee", "Physical", "Hybrid"),       # swords and stances, strength/dexterity
    "Druid":     ("Melee", "Physical", "Hybrid"),
    "Other":     ("Spells", "Mixed / not sure", "Auto (from my gear)"),
}

ELEM_KEY = {"Fire": "fire", "Cold": "cold", "Lightning": "lightning", "Chaos": "chaos"}


def profile_weights(p: dict) -> dict:
    """Stat weights from the player's choices. 1 = normal, 2 = top priority."""
    style, elem, dfn = p.get("style"), p.get("element"), p.get("defence_resolved") or p.get("defence")
    w = {}
    ek = ELEM_KEY.get(elem)
    if style == "Spells":
        w.update(spell_damage=1.2, cast_speed=1.0, spell_levels=2.0, crit_chance=0.6, crit_damage=0.6,
                 mana=0.5, mana_regen=0.6, int=0.5)
        if ek:
            w[f"{ek}_damage"] = 1.2
    elif style == "Minions":
        w.update(minion_levels=2.0, minion_damage=1.3, spirit=1.5, int=0.4)
    elif style == "Bow / projectile":
        w.update(attack_speed=1.3, phys_damage_pct=1.2, added_phys=1.2, crit_chance=0.8, crit_damage=0.8,
                 accuracy=0.7, attack_levels=1.8, dex=0.5, elem_attack_pct=0.7)
        if ek and ek != "chaos":
            w[f"added_{ek}"] = 1.2; w["elem_attack_pct"] = 1.1
    elif style == "Melee":
        w.update(attack_speed=1.2, phys_damage_pct=1.3, added_phys=1.3, crit_chance=0.6, crit_damage=0.6,
                 accuracy=0.6, attack_levels=1.8, str=0.5, life_leech=0.8)
        if ek and ek != "chaos":
            w[f"added_{ek}"] = 1.2; w["elem_attack_pct"] = 1.0
    if elem == "Chaos":
        w["chaos_damage"] = 1.2
    if style in ("Bow / projectile", "Melee") and (elem or "").startswith("Mixed"):
        # elemental attack builds: every element's flat damage counts, physical a bit less
        w.update(added_fire=1.1, added_cold=1.1, added_lightning=1.1, elem_attack_pct=1.0,
                 added_phys=0.8, phys_damage_pct=0.8)
    if elem != "Physical":
        w["extra_gain"] = 1.2
    if style == "Bow / projectile":
        # extra arrows (Dualstring Bow and similar): about +25% damage at 50% chance, since not every
        # extra arrow hits the same target
        w.update(pierce=0.5, chain=0.6, extra_arrow=0.5)
    w["life_on_kill"] = 0.4
    w["life_on_hit"] = 0.4
    w["block"] = 0.5                 # shields, bucklers and quarterstaves
    w["block_pct"] = 0.3
    w["max_res"] = 1.0               # +1% to all maximum resistances is a big defensive stat
    if style == "Minions":
        w["minion_life"] = 0.6
    w["life_pct"] = max(w.get("life", 1.0), 1.0)
    w["life_recoup"] = 0.6
    w["skill_speed"] = 1.0 if style != "Minions" else 0.3
    w["global_def_pct"] = 0.6
    w["mana_on_kill"] = 0.3
    w["proj_speed"] = 0.3 if style == "Bow / projectile" else 0.0
    w["stun_threshold"] = 0.3
    w["spirit_pct"] = w.get("spirit", 0.3)
    if style in ("Bow / projectile", "Melee"):
        w["attack_damage"] = 1.0
    if elem not in ("Physical", "Chaos"):
        w["elem_damage"] = 0.9
    if dfn == "Energy Shield":
        w.update(es=1.3, es_pct=1.2, def_pct=1.0, life=0.4)
    elif dfn == "Life + Armour":
        w.update(life=1.4, armour=0.9, def_pct=0.8, str=max(w.get("str", 0), 0.4))
    elif dfn == "Life + Evasion":
        w.update(life=1.4, evasion=0.9, def_pct=0.8, dex=max(w.get("dex", 0), 0.4))
    elif dfn == "Hybrid":
        w.update(life=1.3, armour=0.5, evasion=0.5, es=0.5, def_pct=0.8)
    w["move_speed"] = 0.4   # boots get their own bonus in scoring
    # item totals follow the defence style; attack builds care about weapon DPS most
    w["armour_total"] = max(w.get("armour", 0), 0.3)
    w["evasion_total"] = max(w.get("evasion", 0), 0.3)
    w["es_total"] = max(w.get("es", 0), 0.3)
    if style in ("Bow / projectile", "Melee"):
        w["weapon_dps"] = 2.0
    return w


def infer_defence(build) -> str:
    """Look at captured armour bases (the defence lines on the item) to guess the defence style."""
    counts = {"Armour": 0, "Evasion Rating": 0, "Energy Shield": 0}
    for it in build.slots.values():
        if it.item_class in eng.ARMOUR_CLASSES:
            for k in counts:
                if k in it.props:
                    counts[k] += 1
    if not any(counts.values()):
        return ""
    top = max(counts, key=counts.get)
    many = [k for k, v in counts.items() if v >= max(1, counts[top] - 1) and v]
    if len(many) > 1:
        return "Hybrid"
    return {"Armour": "Life + Armour", "Evasion Rating": "Life + Evasion", "Energy Shield": "Energy Shield"}[top]


def my_weapon_class(build) -> str:
    w = build.slots.get("Weapon 1")
    return w.item_class if w else ""


# What each slot can roll (approximate, kept general on purpose so it survives patches).
SLOT_STATS = {
    "Weapon 1":    ["spell_levels", "minion_levels", "attack_levels", "spell_damage", "fire_damage", "cold_damage",
                    "lightning_damage", "chaos_damage", "cast_speed", "minion_damage", "phys_damage_pct",
                    "added_phys", "added_fire", "added_cold", "added_lightning", "attack_speed", "crit_chance",
                    "crit_damage", "spirit", "accuracy", "life_leech", "mana_regen"],
    "Weapon 2":    ["es", "armour", "evasion", "def_pct", "life", "mana", "fire_res", "cold_res", "lightning_res",
                    "chaos_res", "spell_damage", "cast_speed", "spell_levels", "minion_levels", "spirit",
                    "str", "dex", "int"],
    "Helmet":      ["life", "es", "armour", "evasion", "def_pct", "mana", "fire_res", "cold_res", "lightning_res",
                    "chaos_res", "accuracy", "rarity", "str", "dex", "int"],
    "Body Armour": ["life", "es", "armour", "evasion", "def_pct", "mana", "spirit", "fire_res", "cold_res",
                    "lightning_res", "chaos_res", "life_regen", "str", "dex", "int"],
    "Gloves":      ["life", "es", "armour", "evasion", "def_pct", "attack_speed", "added_phys", "added_fire",
                    "added_cold", "added_lightning", "accuracy", "life_leech", "mana_leech", "fire_res", "cold_res",
                    "lightning_res", "chaos_res", "rarity", "str", "dex", "int"],
    "Boots":       ["move_speed", "life", "es", "armour", "evasion", "def_pct", "mana", "fire_res", "cold_res",
                    "lightning_res", "chaos_res", "rarity", "str", "dex", "int"],
    "Belt":        ["life", "armour", "mana", "fire_res", "cold_res", "lightning_res", "chaos_res", "str",
                    "life_regen", "mana_regen"],
    "Amulet":      ["spirit", "life", "es", "es_pct", "mana",
                    "crit_chance", "crit_damage", "cast_speed", "fire_res", "cold_res", "lightning_res",
                    "chaos_res", "rarity", "str", "dex", "int", "mana_regen", "accuracy"],
    "Ring 1":      ["life", "mana", "es", "fire_res", "cold_res", "lightning_res", "chaos_res", "added_phys",
                    "added_fire", "added_cold", "added_lightning", "cast_speed", "attack_speed", "accuracy",
                    "crit_chance", "rarity", "str", "dex", "int", "mana_regen"],
}
SLOT_STATS["Ring 2"] = SLOT_STATS["Ring 1"]
QUIVER_STATS = ["attack_levels", "added_phys", "added_fire", "added_cold", "added_lightning", "attack_speed",
                "accuracy", "crit_chance", "crit_damage", "phys_damage_pct", "elem_attack_pct", "pierce", "chain",
                "life", "life_on_kill", "str", "dex"]
GEAR_SLOTS = ["Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Belt", "Amulet", "Ring 1", "Ring 2"]
RES_FRIENDLY = ["Ring 1", "Ring 2", "Belt", "Boots", "Gloves", "Helmet", "Amulet", "Body Armour", "Weapon 2"]


def _res_status(build):
    """[(key, label, current_uncapped)] for elemental res and whether they came from the
    character sheet (True) or were added up from captured gear (False)."""
    out = []
    entered = all(build.player_stats.get(eng.RES_KEYS[k]) is not None
                  for k in ("fire_res", "cold_res", "lightning_res"))
    gear = {}
    for s, it in build.slots.items():
        if not s.startswith(("Flask", "Charm")):
            for k in eng.RES_KEYS:
                gear[k] = gear.get(k, 0) + it.stats.get(k, 0)
    for k, pob in eng.RES_KEYS.items():
        if k == "chaos_res":
            continue
        if entered:
            cur = build.player_stats.get(pob) + build.player_stats.get(pob + "OverCap", 0)
        else:
            cur = gear.get(k, 0)
        out.append((k, eng.STATS[k]["label"], cur))
    return out, entered


def slot_goals(build) -> dict:
    """Everything the Gear Goals panel shows."""
    w = build.weights or {}
    alerts = []
    res, entered = _res_status(build)
    if entered:
        res_short = [(k, lab, cur) for k, lab, cur in res if cur < eng.ELE_CAP]
        for k, lab, cur in res_short:
            alerts.append(f"{lab} is {cur:g}% — need +{eng.ELE_CAP - cur:g}%. Easiest on rings, belt, boots, gloves.")
    else:
        # Not entered: work from gear totals. Flag the weakest resistance and anything far behind.
        res_short = []
        if res and build.slots:
            weakest = min(res, key=lambda r: r[2])
            strongest = max(r[2] for r in res)
            res_short = [weakest]
            if strongest - weakest[2] >= 8 or weakest[2] < 15 + (build.level or 1) // 2:
                alerts.append(f"{weakest[1]} is your weakest ({weakest[2]:g}% from gear). "
                              "Pick it up on rings, belt, boots or gloves.")

    alerts.extend(socket_tips(build)[:2])
    w1 = build.slots.get("Weapon 1")
    if w1 and w1.req_level and build.level and build.level - w1.req_level >= 10:
        alerts.insert(0, f"Your weapon is from level {w1.req_level}, {build.level - w1.req_level} levels ago. "
                         "A new weapon is usually your biggest damage jump: check vendors.")
    slots = []
    for s in GEAR_SLOTS:
        if s == "Weapon 2" and s not in build.slots:
            w1 = build.slots.get("Weapon 1")
            if w1 and w1.item_class in {"Bows", "Staves", "Quarterstaves", "Two Hand Swords", "Two Hand Axes",
                                        "Two Hand Maces", "Crossbows", "Spears"}:
                continue   # two-handers / bows: off-hand may not apply
        it = build.slots.get(s)
        possible = (QUIVER_STATS if (it and it.item_class == "Quivers") else
                    SLOT_STATS["Weapon 1"] if (it and it.item_class in eng.WEAPON_CLASSES) else SLOT_STATS.get(s, []))
        ranked = sorted((k for k in possible if w.get(k, 0) > 0.25), key=lambda k: -w.get(k, 0))
        # missing resists jump to the front on res-friendly slots
        if s in RES_FRIENDLY and res_short and any(r[0] in possible for r in res_short):
            # only the single worst gap goes first; the "Fix first" box covers the rest
            worst = min((r for r in res_short if r[0] in possible), key=lambda r: r[2])[0]
            if worst in ranked:
                ranked.remove(worst)
            ranked.insert(0, worst)
        # Boots without movement speed: that's the first thing to fix, whatever the weights say.
        if s == "Boots" and (not it or it.stats.get("move_speed", 0) < 20):
            if "move_speed" in ranked:
                ranked.remove("move_speed")
            ranked.insert(0, "move_speed")
        # Targets scale with level: a level-20 roll is much smaller than an endgame one.
        lvl_f = min(1.0, 0.3 + (build.level or 1) / 80)
        wants = []
        for k in ranked[:4]:
            have = it.stats.get(k, 0) if it else 0
            norm = eng.STATS[k]["norm"]
            aim = max(round(have * 1.25), round(norm * 0.6 * lvl_f))
            if k == "move_speed":
                aim = max(have + 5, 10 if build.level < 15 else 15 if build.level < 40 else 25)
            wants.append({"stat": k, "label": eng.STATS[k]["label"], "have": have, "aim": aim})
        if it:
            sc = eng.score_item(it, w)
            ideal = sum(sorted((w.get(k, 0) * 0.8 for k in possible), reverse=True)[:4]) or 1
            quality = sc / ideal
        else:
            sc, quality = 0.0, 0.0
        slots.append({"slot": s, "item": it, "score": sc, "quality": quality, "wants": wants})

    for rank, d in enumerate(sorted(slots, key=lambda d: d["quality"])):
        d["priority"] = rank + 1
    slots.sort(key=lambda d: d["priority"])
    return {"alerts": alerts, "slots": slots}


def build_basics(p: dict, build=None) -> list[tuple[str, list[str]]]:
    """Plain-English checklist. General on purpose: true across patches."""
    style, elem = p.get("style", ""), p.get("element", "")
    dfn = p.get("defence_resolved") or p.get("defence", "")
    sec = []
    sec.append(("Always", [
        "Keep Fire, Cold and Lightning resistance at 75% (check the character sheet with C). "
        "The game lowers them as you progress, so re-check after each act.",
        "Life (or Energy Shield) and resistances first, then damage. Dying costs more time than slow kills.",
        "Replace your weapon often while levelling. It's the biggest damage jump you can get.",
        "Boots with movement speed save more time than almost any other stat.",
        "Use all your Spirit: it powers persistent buffs. Unused Spirit is wasted power.",
        "Put support gems on your MAIN skill first. That's where most of your damage comes from.",
    ]))
    if style == "Spells":
        tips = ["Best weapon stats: '+ to Level of all Spell Skills', then spell damage and cast speed.",
                "Amulets can roll + spell levels too: a huge upgrade.",
                "Watch your mana. If you keep running dry, add mana regeneration or mana."]
        if elem in ELEM_KEY:
            tips.append(f"Stack '{elem} Damage' and anything that says {elem.lower()}. Ignore other elements.")
        sec.append(("Your damage: spells", tips))
    elif style == "Minions":
        sec.append(("Your damage: minions", [
            "'+ to Level of all Minion Skills' is the #1 stat: weapon, off-hand, amulet.",
            "Spirit lets you keep more minions/buffs up. Grab it whenever you see it.",
            "Your own damage stats (spell damage, attack speed) do NOT help minions. Skip them.",
            "Stay back and stay alive; minions die when you do."]))
    elif style == "Bow / projectile":
        sec.append(("Your damage: projectiles", [
            "Your weapon decides almost all your damage. Check every weapon drop of your type.",
            "Look for: % increased Physical Damage, Adds X to Y damage, Attack Speed, +Projectile skill levels.",
            "Gloves and rings can add flat damage to attacks. That counts a lot early on.",
            "Accuracy matters: if you see lots of 'miss', add accuracy."]))
    elif style == "Melee":
        sec.append(("Your damage: melee", [
            "Your weapon decides almost all your damage. Check every weapon drop of your type.",
            "Look for: % increased Physical Damage, Adds X to Y damage, Attack Speed, +Melee skill levels.",
            "Life leech or life on hit keeps you alive in the middle of packs.",
            "Armour and stun resistance help you not get knocked around."]))
    if dfn == "Energy Shield":
        sec.append(("Staying alive: Energy Shield", [
            "Wear Energy Shield bases (Int armour). Ignore pure Armour or Evasion pieces.",
            "Big Energy Shield numbers on body armour and helmet matter most.",
            "A bit of life still helps, but ES is your main health bar."]))
    elif dfn == "Life + Armour":
        sec.append(("Staying alive: Life + Armour", [
            "Wear Armour bases (Str armour). Life on every piece you can.",
            "Armour is great against hits; keep resists capped for elemental hits."]))
    elif dfn == "Life + Evasion":
        sec.append(("Staying alive: Life + Evasion", [
            "Wear Evasion bases (Dex armour). Life on every piece you can.",
            "Evasion dodges attacks, but not everything, so keep life high and resists capped."]))
    elif dfn == "Hybrid":
        sec.append(("Staying alive: Hybrid", [
            "Hybrid bases (two defence types) are fine. Pick one family and stick to it.",
            "Life on every piece; resists capped."]))
    if build is not None:
        wc = my_weapon_class(build)
        if wc:
            sec.append(("Your gear", [f"You use {wc}. I'll flag other weapon types as 'not your weapon'."]))
    return sec


_DEF_NICE = {"Armour": "Armour", "Evasion Rating": "Evasion", "Energy Shield": "Energy Shield"}


def defence_types(it) -> set:
    """Which defences an armour piece's base gives (Armour, Evasion Rating, Energy Shield)."""
    return {k for k in _DEF_NICE if k in (it.props or {})} if it else set()


def defence_clash_with_worn(item, worn) -> str:
    """'Armour base: your Boots are Evasion/Energy Shield', when they share no defence type ('' otherwise).
    Catches hybrid builds that defence_mismatch can't judge."""
    if (not worn or item.item_class not in eng.ARMOUR_CLASSES or item.item_class in {"Foci", "Shields", "Bucklers"}
            or worn.item_class != item.item_class):
        return ""
    has, mine = defence_types(item), defence_types(worn)
    if has and mine and not (has & mine):
        return (f"{'/'.join(_DEF_NICE[h] for h in sorted(has))} base: the one you wear is "
                f"{'/'.join(_DEF_NICE[h] for h in sorted(mine))}, so its defence isn't your kind")
    return ""


def defence_mismatch(item, p: dict) -> str | None:
    """Warn a new player who picks up the wrong armour family."""
    if item.item_class not in eng.ARMOUR_CLASSES or item.item_class in {"Foci", "Shields", "Bucklers"}:
        return None
    dfn = p.get("defence_resolved") or p.get("defence")
    want = {"Energy Shield": {"Energy Shield"}, "Life + Armour": {"Armour"},
            "Life + Evasion": {"Evasion Rating"}}.get(dfn)
    if not want:
        return None
    has = {k for k in ("Armour", "Evasion Rating", "Energy Shield") if k in item.props}
    if has and not (has & want):
        nice = {"Armour": "Armour", "Evasion Rating": "Evasion", "Energy Shield": "Energy Shield"}
        return f"{'/'.join(nice[h] for h in sorted(has))} base — your build wants {dfn.split('+')[-1].strip()}"
    return None


# ---------------------------------------------------------------------------
# Tiered loot filter
# ---------------------------------------------------------------------------
def recompute_weights(build) -> dict:
    """Weights from profile + gear. Fills profile['defence_resolved'] when defence is Auto."""
    p = build.profile or {}
    if not p or p.get("auto", False):
        import advisor_auto as auto
        keep = {k: p.get(k) for k in ("level_source", "cls") if p.get(k)}
        p = auto.detect_profile(build)
        p.update(keep)
        build.profile = p
    if p:
        if p.get("defence", "").startswith("Auto"):
            p["defence_resolved"] = infer_defence(build) or ""
        else:
            p["defence_resolved"] = p.get("defence", "")
        build.weights = eng.derive_weights(build, profile_w=profile_weights(p))
    else:
        build.weights = eng.derive_weights(build)
    apply_guide_weights(build)
    return build.weights


GUIDE_WEIGHTS_ON = True        # Settings → "Lean item scores toward my guide's gear"


def apply_guide_weights(build) -> dict:
    """Lean item scores toward what your Build Plan's guide wears at your level: a stat its gear has gets at
    least that weight (1.0 when 2+ of its items have it, else 0.6). Never lowers a weight. Returns what was
    raised, {stat: (old, new)}."""
    plan = getattr(build, "plan", None)
    if not GUIDE_WEIGHTS_ON or not plan or not plan.get("guides"):
        return {}
    try:
        import advisor_plan as plan_mod
        gw = plan_mod.guide_weights(plan, int(getattr(build, "level", 1) or 1))
    except Exception:
        return {}
    raised = {}
    for k, w in gw.items():
        old = float(build.weights.get(k, 0) or 0)
        if w > old:
            build.weights[k] = w
            raised[k] = (old, w)
    return raised


_SHORT = {"Life": "life", "Weapon DPS": "weapon damage", "Evasion (item)": "evasion", "Armour (item)": "armour",
          "Energy Shield (item)": "energy shield", "Movement Speed": "movement speed", "Spirit": "spirit",
          "Gain % as extra elemental": "elemental damage", "Attack Speed": "attack speed", "Cast Speed": "cast speed"}


def _word(label):
    if label in _SHORT:
        return _SHORT[label]
    lab = label.replace(" (avg)", "").replace(" (flat)", "").replace("% inc ", "").replace(" /s", "")
    if lab.endswith(" Res"):
        lab = lab[:-4] + " resistance"
    if lab.startswith("Added "):
        lab = lab + " damage"
    return lab if lab.startswith("+") else lab.lower()


def _join(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def explain(v, build) -> str:
    """One sentence a new player can act on."""
    if v.label == "INFO" or not v.rows:
        return ""
    gains = [r for r in v.rows if r[3] > 0.02][:2]
    losses = [r for r in v.rows if r[3] < -0.02][:2]
    pct = v.pct or 0
    if v.label.startswith("UPGRADE"):
        size = "Big upgrade" if pct >= 40 else "Solid upgrade" if pct >= 12 else "Small upgrade"
    elif v.label == "DOWNGRADE":
        size = "Worse than yours" if pct > -40 else "Much worse than yours"
    else:
        size = "About even"
    out = size
    if gains:
        out += ": more " + _join([_word(r[0]) for r in gains])
    if losses:
        out += (", but " if gains else ": ") + "you'd lose " + _join([_word(r[0]) for r in losses])
    out += "."
    res, _entered = _res_status(build) if build and build.slots else ([], False)
    if res:
        weakest = min(res, key=lambda r: r[2])
        if any(r[0] == weakest[1] for r in losses):
            out += f" Careful: {_word(weakest[1])} is already your weakest."
    if v.label == "SIDEGRADE" and gains and losses:
        out += " Take it only if you need what it adds."
    return out


OFFHANDS = {"Shields", "Bucklers", "Foci", "Quivers"}
TWO_HANDED = {"Bows", "Crossbows", "Staves", "Quarterstaves", "Two Hand Maces", "Two Hand Swords", "Two Hand Axes"}


def offhand_clash(item, build) -> str:
    """Why this off-hand can't go with your weapon ('' if it can). Bows take only a quiver; other two-handed
    weapons take nothing; a quiver is only for bows."""
    if not build or item.item_class not in OFFHANDS:
        return ""
    w1 = build.slots.get("Weapon 1")
    wc = w1.item_class if w1 else ""
    if not wc:
        return ""
    weapon = wc[:-1].lower() if wc.endswith("s") else wc.lower()
    weapon = {"stave": "staff", "quarterstave": "quarterstaff"}.get(weapon, weapon)
    kind = item.item_class[:-1].lower() if item.item_class != "Foci" else "focus"
    if item.item_class == "Quivers":
        return "" if wc == "Bows" else f"Quivers only work with a bow, and you use a {weapon}."
    if wc == "Bows":
        return f"A bow needs a quiver in your other hand, so a {kind} can't go with it."
    if wc in TWO_HANDED:
        return (f"Your {weapon} takes both hands, so there's no room for a {kind} "
                "(unless your ascendancy lets you hold two-handed weapons in one hand).")
    return ""


def evaluate(item, build):
    """Engine verdict plus beginner warnings (wrong armour family)."""
    clash = offhand_clash(item, build) if item.identified else ""
    if clash:
        # comparing it with your quiver/off-hand would say "UPGRADE, wear it" for something you can't wear
        v = eng.Verdict("INFO", "Can't use this with your weapon", None, [], [], [])
        v.summary = clash
        v.tag, v.tag_reason = "SELL", "Sell it for gold, or stash it for a character who can use it"
        v.potential, v.craft = "", ""
        return v
    v = eng.evaluate(item, build)
    if build and item.identified:
        mm = defence_mismatch(item, build.profile or {}) or defence_clash_with_worn(
            item, build.slots.get(eng.weakest_slot(build, item) or ""))
        if mm:
            v.warnings.append(mm)
            if v.label == "UPGRADE":
                v.label = "UPGRADE*"
                v.headline = v.headline.replace("UPGRADE", "UPGRADE*", 1)
    wt = next((w for w in v.warnings if w.startswith("Not your weapon type")), "")
    if wt and (item.rarity or "").lower() == "unique" and v.label in ("DOWNGRADE", "SIDEGRADE"):
        # a % against a different weapon type means little; what matters for a unique is what it's worth
        v.label, v.pct = "INFO", None
        v.headline = f"Not your weapon: {item.item_class.rstrip('s').lower()}"
    v.summary = explain(v, build)
    v.potential = potential(item, build, v)
    v.tag, v.tag_reason = action_tag(item, build, v)
    v.craft = craft_hint(item, build, v)
    return v


# ---------------------------------------------------------------------------
# Crafting hints: which currency to use on this item next (or "don't")
# ---------------------------------------------------------------------------
MAX_MODS = {"magic": 2, "rare": 6}
QUALITY_ITEM = {"armour": "Armourer's Scrap", "martial": "Blacksmith's Whetstone", "caster": "Arcanist's Etcher"}


def _quality_currency(item):
    if item.item_class in CASTER_WEAPONS:
        return QUALITY_ITEM["caster"], "its spell damage"
    if item.item_class in eng.WEAPON_CLASSES:
        return QUALITY_ITEM["martial"], "its physical damage"
    if item.item_class in eng.ARMOUR_CLASSES:
        return QUALITY_ITEM["armour"], "its armour/evasion/energy shield"
    return "", ""


def craft_hint(item, build, v) -> str:
    """One or two short lines: the next currency to use on this item, or a warning not to bother."""
    if not build or not build.slots or not eng.CLASS_TO_SLOTS.get(item.item_class):
        return ""
    if item.item_class in ("Life Flasks", "Mana Flasks", "Charms"):
        return ""
    rarity = (item.rarity or "").lower()
    if rarity == "unique" or not item.identified:
        return ""
    wanted = (v.label.startswith(("UPGRADE", "SIDEGRADE")) or v.tag in ("WEAR", "KEEP")
              or "Strong base" in (v.potential or ""))
    close = v.pct is not None and v.pct > -15
    worn = build.slots.get(eng.weakest_slot(build, item) or "")
    if ("Not your weapon type" in " ".join(v.warnings) or defence_mismatch(item, build.profile or {})
            or defence_clash_with_worn(item, worn)):
        return ""
    if item.corrupted:
        return "Corrupted: it can't be crafted, so don't spend currency on it." if wanted else ""
    tips = []
    exact = item.prefixes >= 0
    n = item.explicit
    if rarity == "normal" and (wanted or close):
        tips.append("White base worth crafting: Orb of Transmutation makes it magic (1 mod), then Orb of "
                    "Augmentation adds a 2nd. Got an Orb of Alchemy? That makes it rare with 4 mods in one go.")
    elif rarity == "magic" and (wanted or close):
        if n <= 1:
            tips.append("1 free mod slot: use an Orb of Augmentation (cheap) to add a 2nd mod.")
        else:
            tips.append("Both magic slots used: a Regal Orb makes it rare and adds a 3rd mod. Worth it if the two "
                        "mods it has are ones you want.")
    elif rarity == "rare" and (wanted or close):
        free = MAX_MODS["rare"] - n
        if exact:
            open_ = []
            if item.prefixes < 3:
                open_.append(f"{3 - item.prefixes} prefix")
            if item.suffixes < 3:
                open_.append(f"{3 - item.suffixes} suffix")
            where = " and ".join(open_)
        else:
            where = ""
        if free > 0 and v.label.startswith("UPGRADE") or (free > 0 and v.tag == "KEEP"):
            tips.append(f"{free} free mod slot{'s' if free > 1 else ''}{f' ({where})' if where else ''}: an Exalted "
                        "Orb adds a random mod. Exalts are also money, so only use one on gear you'll keep a while.")
        elif free > 0 and close:
            tips.append(f"{free} free mod slot{'s' if free > 1 else ''}: an Exalted Orb could push it into an "
                        "upgrade, but it's a gamble. Fine if you have spares.")
    if (wanted or v.label.startswith("UPGRADE")) and item.quality < 20:
        cur, what = _quality_currency(item)
        if cur:
            tips.append(f"Quality {item.quality}%: each {cur} adds quality (up to 20%), boosting {what}.")
    if wanted and item.sockets == 0 and (item.item_class in eng.ARMOUR_CLASSES or item.item_class in MARTIAL):
        tips.append("No rune socket: an Artificer's Orb adds one, then put a rune in it.")
    if not tips and rarity in ("magic", "rare") and v.pct is not None and v.pct < -30:
        return "Not worth any currency: keep your orbs for a better base."
    return " ".join(tips[:2])


# ---------------------------------------------------------------------------
# Potential: empty rune sockets and strong white/blue bases
# ---------------------------------------------------------------------------
RUNE_NAMES = {"fire_res": "Desert", "cold_res": "Glacial", "lightning_res": "Storm", "life": "Body"}
MARTIAL = {"Bows", "Crossbows", "Quarterstaves", "One Hand Maces", "Two Hand Maces", "Spears", "Flails",
           "One Hand Swords", "Two Hand Swords", "One Hand Axes", "Two Hand Axes", "Daggers", "Claws", "Talismans"}


def _rune_tier(level):
    """(resistance %, life, avg added damage) for the runes a player of this level is likely to have."""
    if level < 31:
        return 10, 20, 5.0       # lesser runes
    if level < 60:
        return 12, 25, 9.0       # regular runes
    return 18, 40, 14.5          # greater runes


def best_rune(item, build):
    """Best single rune for this item and how much it adds to the build score. (description, score)"""
    w = build.weights or {}
    res_pct, life, dmg = _rune_tier(build.level or 1)
    if item.item_class in MARTIAL:
        aps = 0
        try:
            aps = float(re.findall(r"[\d.]+", item.props.get("Attacks per Second", "0"))[0])
        except (IndexError, ValueError):
            pass
        if aps and w.get("weapon_dps", 0):
            gain = dmg * aps
            return (f"a Desert/Glacial/Storm rune (about +{gain:.0f} weapon DPS)",
                    w["weapon_dps"] * gain / eng.STATS["weapon_dps"]["norm"])
        return ("", 0.0)
    if item.item_class not in eng.ARMOUR_CLASSES:
        return ("", 0.0)
    res, _entered = _res_status(build) if build.slots else ([], False)
    options = [(f"a {RUNE_NAMES['life']} rune (+{life} life)", w.get("life", 1.0) * life / eng.STATS["life"]["norm"])]
    for k, lab, cur in (res or []):
        bonus = 1.6 if res and cur == min(r[2] for r in res) else 1.0      # weakest resistance first
        options.append((f"a {RUNE_NAMES[k]} rune (+{res_pct}% {lab.replace(' Res', '').lower()} resistance)",
                        bonus * w.get(k, 0.8) * res_pct / eng.STATS[k]["norm"]))
    return max(options, key=lambda o: o[1])


def potential(item, build, v):
    """Plain-English 'what it could become' note, or ''."""
    if not build or not build.slots or not item.identified:
        return ""
    empty = max(0, item.sockets - item.runes)
    worn = build.slots.get(eng.weakest_slot(build, item) or "")
    if not worn:
        return ""
    old_sc = eng.score_item(worn, build.weights)
    new_sc = eng.score_item(item, build.weights)
    notes = []
    if empty:
        desc, per = best_rune(item, build)
        if desc and per > 0:
            pot = new_sc + per * empty
            pct = 100 * (pot - old_sc) / old_sc if old_sc > 0 else 100
            if pct > 5 and not (v.label.startswith("UPGRADE") and (v.pct or 0) >= pct - 1):
                notes.append(f"Has {empty} empty socket{'s' if empty > 1 else ''}: with {desc} in "
                             f"{'each' if empty > 1 else 'it'} it would be UPGRADE +{pct:.0f}%.")
    # White/blue item whose base outclasses yours: good crafting base (only if it's your kind of defence:
    # armour boots aren't a "strong base" for an evasion character)
    if ((item.rarity or "").lower() in ("normal", "magic") and item.item_class == worn.item_class
            and not defence_clash_with_worn(item, worn)
            and not defence_mismatch(item, build.profile or {})):
        def base_power(it):
            st = it.stats
            return (build.weights.get("armour_total", 0) * st.get("armour_total", 0) / 200
                    + build.weights.get("evasion_total", 0) * st.get("evasion_total", 0) / 200
                    + build.weights.get("es_total", 0) * st.get("es_total", 0) / 80
                    + build.weights.get("weapon_dps", 0) * st.get("weapon_dps", 0) / 30
                    + build.weights.get("extra_arrow", 0) * st.get("extra_arrow", 0) / 50)
        bp, wp = base_power(item), base_power(worn)
        newer = ((item.item_class in eng.WEAPON_CLASSES or item.item_class in eng.ARMOUR_CLASSES)
                 and item.req_level and worn.req_level
                 and item.req_level >= worn.req_level + 8 and wp > 0 and bp >= wp * 0.6)
        if wp > 0 and bp > wp * 1.2:
            more = f"{100 * (bp - wp) / wp:.0f}% more" if bp < wp * 4 else "far more"
            notes.append(f"Strong base: {more} defence/damage than yours before any mods. "
                         "Worth crafting into a rare, or filling its sockets with runes.")
        elif newer:
            # yours has mods on top of an older base; this plain base is already close with none
            notes.append(f"Much newer base (needs level {item.req_level}; yours needs {worn.req_level}): with "
                         f"no mods it's already {100 * bp / wp:.0f}% as strong as yours, so a few good mods "
                         "should make it an upgrade. Worth crafting (see ⚒).")
    return " ".join(notes)


def socket_tips(build) -> list[str]:
    """Gear Goals: empty sockets on things you already wear are free upgrades."""
    tips = []
    for s, it in build.slots.items():
        empty = max(0, it.sockets - it.runes)
        if empty and not s.startswith(("Flask", "Charm")):
            desc, per = best_rune(it, build)
            if desc:
                tips.append(f"Your {s} has {empty} empty socket{'s' if empty > 1 else ''}: put {desc} in "
                            f"{'them' if empty > 1 else 'it'}.")
    return tips


# ---------------------------------------------------------------------------
# Keep or dump: one action per item
# ---------------------------------------------------------------------------
CASTER_WEAPONS = {"Wands", "Staves", "Sceptres"}


def _salvage_reason(item):
    gets = []
    if item.quality > 0:
        if item.item_class in CASTER_WEAPONS:
            gets.append("Arcanist's Etcher")
        elif item.item_class in eng.WEAPON_CLASSES:
            gets.append("Blacksmith's Whetstone")
        elif item.item_class in eng.ARMOUR_CLASSES:
            gets.append("Armourer's Scrap")
    if item.sockets > 0:
        gets.append("Artificer's Shards")
    return gets


def action_tag(item, build, v):
    """(tag, reason) answering 'what do I do with this?'"""
    tag, why = _action_tag(item, build, v)
    if item.unknown and tag in ("SELL", "DISENCHANT", "SALVAGE") and (item.rarity or "").lower() != "unique":
        why += " (but first check the line I couldn't score, see ⚠)"
    return tag, why


def _action_tag(item, build, v):
    if item.item_class in ("Life Flasks", "Mana Flasks", "Charms"):
        return "", ""
    if not eng.CLASS_TO_SLOTS.get(item.item_class):
        return "", ""
    rarity = (item.rarity or "").lower()
    if not item.identified:
        same_base = any("Same base" in w for w in v.warnings)
        if same_base:
            return "IDENTIFY", "Same base as yours: identify it and Ctrl+C again"
        return "DISENCHANT", "Not your base. Disenchant it at a vendor (no need to identify)"
    needs_lvl = next((w for w in v.warnings if w.startswith("Needs level")), "")
    if v.label.startswith("UPGRADE"):
        if needs_lvl:
            return "KEEP", f"Upgrade once you can wear it ({needs_lvl.lower()})"
        if "Not your weapon type" in " ".join(v.warnings):
            return "KEEP", "Scores well, but it's not your weapon type"
        return "WEAR", "Better than what you have: put it on"
    if rarity == "unique":
        return "KEEP", "Unique: price-check it before you sell (some sell well even if you can't use them)"
    if v.potential:
        return "KEEP", "Has potential (see ✦): runes or crafting could make it an upgrade"
    salv = _salvage_reason(item)
    if salv:
        return "SALVAGE", "Salvage Bench gives " + " and ".join(salv)
    if rarity == "rare":
        return "DISENCHANT", "Disenchant at a vendor for a Regal Shard (or stash it for an alt)"
    if rarity == "magic":
        return "DISENCHANT", "Disenchant at a vendor for a Transmutation Shard"
    return "SELL", "Sell to a vendor for gold"


# ---------------------------------------------------------------------------
# Vendor / stash search line, following what Gear Goals asks for
# ---------------------------------------------------------------------------
SEARCH_WORDS = {
    "life": "maximum life", "life_pct": "maximum life", "fire_res": "fire res", "cold_res": "cold res",
    "lightning_res": "lightning res", "chaos_res": "chaos res", "all_res": "all elemental",
    "move_speed": "movement speed", "attack_speed": "attack speed", "cast_speed": "cast speed",
    "es": "energy shield", "es_pct": "energy shield", "es_total": "energy shield",
    "evasion": "evasion", "evasion_total": "evasion", "armour": "armour", "def_pct": "increased defences",
    "spell_damage": "spell damage", "spell_levels": "level of all", "attack_levels": "level of all",
    "minion_levels": "minion skills", "minion_damage": "minions deal", "phys_damage_pct": "physical damage",
    "crit_chance": "critical hit chance", "crit_damage": "critical damage", "spirit": "spirit",
    "added_phys": "physical damage", "added_fire": "fire damage", "added_cold": "cold damage",
    "added_lightning": "lightning damage", "proj_speed": "projectile speed", "accuracy": "accuracy",
    "mana": "maximum mana",
}
WEAPON_WORD = {"Bows": "bow", "Crossbows": "crossbow", "Wands": "wand", "Staves": "staff", "Sceptres": "sceptre",
               "Quarterstaves": "quarterstaff", "Spears": "spear", "One Hand Maces": "mace",
               "Two Hand Maces": "mace", "One Hand Swords": "sword", "Two Hand Swords": "sword",
               "One Hand Axes": "axe", "Two Hand Axes": "axe", "Daggers": "dagger", "Claws": "claw",
               "Flails": "flail"}


def _level_word(build) -> str:
    style = (build.profile or {}).get("style", "")
    return {"Bow / projectile": "projectile skills", "Spells": "spell skills", "Melee": "melee skills",
            "Minions": "minion skills"}.get(style, "level of all")


def vendor_search(build, max_terms: int = 7) -> str:
    """Search-box text that lights up what Gear Goals asks for: weakest resistance first, then the stats your
    weakest slots want, plus your weapon type when the weapon is old. | means 'or'; see SEARCH_LIMIT."""
    if not build or not build.slots:
        return _quoted(eng.vendor_search_string(build)) if build else ""
    terms = []

    def add(word):
        if word and word not in terms:
            terms.append(word)
    goals = slot_goals(build)
    res, _ = _res_status(build)
    for k, _lab, _cur in sorted(res, key=lambda r: r[2])[:2]:          # two weakest resistances
        add(SEARCH_WORDS.get(k))
    w1 = build.slots.get("Weapon 1")
    if w1 and w1.req_level and build.level and build.level - w1.req_level >= 10:
        add(WEAPON_WORD.get(w1.item_class))
    score = {}
    for d in goals["slots"][:5]:                                        # the slots that need it most
        for i, want in enumerate(d["wants"][:3]):
            word = SEARCH_WORDS.get(want["stat"])
            if word == "level of all":
                word = _level_word(build)
            if word:
                score[word] = score.get(word, 0) + (6 - d["priority"]) * (3 - i)
    for word, _ in sorted(score.items(), key=lambda kv: -kv[1]):
        add(word)
    return _quoted(terms[:max_terms])


SEARCH_PRESETS = [
    ("smart", "Smart", "follows your gear goals"),
    ("res", "Resistances", "weakest first"),
    ("defence", "Life & defence", "life plus your armour type"),
    ("damage", "Damage", "for how you fight"),
    ("weapon", "Weapon upgrade", "your weapon type and its best stats"),
    ("speed", "Speed", "movement, attack and cast speed"),
    ("custom", "My own search", "set it in Settings"),
]
_ELEMENT_WORDS = {"Fire": "fire damage", "Cold": "cold damage", "Lightning": "lightning damage",
                  "Chaos": "chaos damage", "Physical": "physical damage"}


# The game's search box takes about 50 characters (guides expect 250 one day), so searches use short pieces
# of the item text, the way regex guides do ("m li" matches "+40 to maximum Life"). Settings can raise it.
SEARCH_LIMIT = 50
SHORT = {
    "fire res": "fire r", "cold res": "cold r", "lightning res": "ning r", "chaos res": "aos r",
    "all elemental": "l ele", "maximum life": "m li", "maximum mana": "m ma", "energy shield": "y sh",
    "evasion": "evas", "armour": "armo", "increased defences": "defen", "life regeneration": "fe reg",
    "movement speed": "movem", "attack speed": "ck sp", "cast speed": "st sp", "skill speed": "ill sp",
    "spell damage": "ell da", "level of all": "l of a", "projectile skills": "ile sk", "spell skills": "ell sk",
    "melee skills": "lee sk", "minion skills": "ion sk", "minions deal": "ns de", "minions have": "ns ha",
    "physical damage": "phys", "critical hit chance": "it ch", "critical damage": "ge bo",
    "projectile speed": "le sp", "projectile": "proj", "accuracy": "accu", "spirit": "spiri",
    "fire damage": "fire d", "cold damage": "cold d", "lightning damage": "ning d",
    # weapon types: "[^s]bow" keeps crossbows out, "[^r]staff" keeps quarterstaves out
    "bow": "[^s]bow", "crossbow": "crossb", "staff": "[^r]staff", "quarterstaff": "quart", "sceptre": "scept",
    "dagger": "dagg",
}


def short(word: str) -> str:
    return SHORT.get(word, word)


def _quoted(terms, limit=None):
    """Most important first; drops terms from the end until it fits the search box."""
    limit = limit or SEARCH_LIMIT
    out = []
    for t in terms:
        t = short(t)
        if t and t not in out:
            out.append(t)
    while out and len('"' + "|".join(out) + '"') > limit:
        out.pop()
    return '"' + "|".join(out) + '"' if out else ""


def vendor_search_preset(build, preset: str = "smart", custom: str = "") -> str:
    """Search text for the vendor/stash search box, for the focus you picked."""
    if preset == "custom":
        return custom.strip()
    if preset == "smart" or not build:
        return vendor_search(build) if build else ""
    p = build.profile or {}
    style, element = p.get("style", ""), p.get("element", "")
    w1 = build.slots.get("Weapon 1")
    if preset == "res":
        res, _ = _res_status(build)
        return _quoted([SEARCH_WORDS[k] for k, _l, _c in sorted(res, key=lambda r: r[2])] +
                       ["all elemental", "chaos res"])
    if preset == "defence":
        totals = {}
        for s, it in build.slots.items():
            for k in ("armour_total", "evasion_total", "es_total"):
                totals[k] = totals.get(k, 0) + it.stats.get(k, 0)
        words = ["maximum life"]
        for k, word in (("es_total", "energy shield"), ("evasion_total", "evasion"), ("armour_total", "armour")):
            if totals.get(k, 0) > 0:
                words.append(word)
        return _quoted(words + ["increased defences", "life regeneration"])
    if preset == "damage":
        if style == "Spells":
            words = ["spell damage", "cast speed", "spell skills", "critical hit chance"]
        elif style == "Minions":
            words = ["minions deal", "minion skills", "spirit", "minions have"]
        else:
            words = ["attack speed", _level_word(build), "critical hit chance", "critical damage"]
        if element and not element.startswith("Mixed"):
            words.insert(1, _ELEMENT_WORDS.get(element, ""))
        elif style not in ("Minions",):
            words += ["fire damage", "cold damage", "lightning damage"]
        return _quoted(words)
    if preset == "weapon":
        word = WEAPON_WORD.get(w1.item_class, "") if w1 else ""
        extra = [_level_word(build), "attack speed", "physical damage", "critical hit chance"]
        if style == "Spells":
            extra = ["spell skills", "spell damage", "cast speed"]
        if element and not element.startswith("Mixed"):
            extra.insert(1, _ELEMENT_WORDS.get(element, ""))
        return _quoted([word] + extra)
    if preset == "speed":
        return _quoted(["movement speed", "attack speed", "cast speed", "skill speed"])
    return vendor_search(build)


# ---------------------------------------------------------------------------
# Basic strategy and class overviews (Tips tab). General on purpose, so they stay true across patches;
# class details are refreshed after major releases.
# ---------------------------------------------------------------------------
STRATEGY = [
    ("Getting through the campaign", [
        "Dodge roll (Space by default) through big attacks. Most boss attacks are telegraphed: watch, roll, punish.",
        "Stuck on a boss? Don't keep throwing yourself at it. Check resistances, swap in a better weapon, "
        "then try again. Gear fixes most walls.",
        "Check every vendor on each town visit. Paste your vendor search and buy anything that lights up, "
        "especially weapons and movement-speed boots.",
        "Pick up rares early on and Ctrl+C them. Plenty of early upgrades are lying on the ground.",
        "Spend passive points as soon as you get them. Respecs cost gold and are cheap early.",
        "If a zone suddenly feels much harder, it's usually your weapon. Replace it before grinding levels.",
    ]),
    ("Skills and gems", [
        "Run one main damage skill and put your best support gems in it. Spread supports thin and nothing is strong.",
        "Keep your main skill gem at the highest level you can: uncut skill gems let you level it up.",
        "Use Spirit for persistent buffs or minions. Unused Spirit is wasted power.",
        "A movement skill and a defensive or utility skill alongside your main one cover most situations.",
    ]),
    ("Currency in brief", [
        "Orbs of Transmutation and Augmentation are cheap: use them on good white and blue bases.",
        "Regal and Exalted Orbs are worth more: save them for gear you'll keep a while. Exalts are also "
        "the common trade currency.",
        "Divine Orbs are high-value: hold on to them early.",
        "Gold buys from vendors and pays for respecs. Spend it.",
        "The Salvage Bench turns quality and socketed gear into crafting materials. The ⚒ line tells you what to use.",
    ]),
    ("Staying alive", [
        "Cap fire, cold and lightning resistance at 75%. The game lowers them as you progress, so re-check "
        "after each act (character sheet: C).",
        "Life (or Energy Shield) and resistances first, then damage. Dying costs more time than slow kills.",
        "Keep a life flask equipped at all times; flasks refill as you kill monsters.",
        "Chaos resistance starts to matter later on: pick it up where it's easy.",
    ]),
    ("After the campaign", [
        "Crafting gets serious here: Ctrl+C your drops and the gold banner shows which are worth crafting or "
        "selling. The Crafting & Trade tab keeps them, with today's orb prices.",
        "In the Conquerors of Wraeclast league the factions fight over castles: the Castle War tab shows the map.",
        "Make your loot filter stricter as you go: 'Make my loot filter' does it by level automatically.",
    ]),
]

CLASS_OVERVIEWS = [
    # (class, attributes, main weapon, playstyle, what to look for early)
    ("Warrior", "Strength", "Maces", "Heavy slams, warcries and a big armour pool. Ascendancies: Titan, Warbringer, Smith of Kitava.",
     "Physical damage on your mace, Armour, life, resistances."),
    ("Mercenary", "Strength / Dexterity", "Crossbows", "Ranged ammo and grenade skills with armour and evasion. Ascendancies: Witchhunter, Gemling Legionnaire, Tactician.",
     "Crossbow damage, attack speed, life, armour/evasion."),
    ("Ranger", "Dexterity", "Bows", "Fast, mobile archer that kites and clears packs from range. Ascendancies: Deadeye, Pathfinder.",
     "Bow damage, +projectile skill levels, attack speed, evasion, life."),
    ("Huntress", "Dexterity", "Spears", "Mobile spear fighter mixing throws and close-range strikes. Ascendancies: Amazon, Ritualist, Spirit Walker.",
     "Spear damage, attack speed, evasion, life."),
    ("Monk", "Dexterity / Intelligence", "Quarterstaves", "Fast martial artist with combos and elemental hits. Ascendancies: Invoker, Acolyte of Chayula, Martial Artist.",
     "Quarterstaff damage, attack speed, evasion/energy shield."),
    ("Sorceress", "Intelligence", "Staves and wands", "Elemental spellcaster with big area damage. Ascendancies: Stormweaver, Chronomancer, Disciple of Varashta.",
     "+spell skill levels, spell damage, cast speed, energy shield, mana."),
    ("Witch", "Intelligence", "Sceptres and wands", "Minions, chaos and fire spells. Ascendancies: Infernalist, Blood Mage, Lich.",
     "+minion skill levels, Spirit, energy shield; spell damage for caster builds."),
    ("Druid", "Strength / Intelligence", "Talismans", "Shapeshifting and nature magic. Ascendancies: Shaman, Oracle.",
     "+skill levels, life/energy shield, resistances."),
    ("Shadow", "Dexterity / Intelligence", "Daggers and traps",
     "Stealth keeps enemies from spotting you until they're close; traps set in Stealth go off when you attack. "
     "Ascendancies: Assassin, Infiltrator.",
     "Dagger damage, attack speed, evasion/energy shield, life."),
    ("Duelist", "Strength / Dexterity", "Swords (one- and two-handed)",
     "Fast, precise sword combos driven by stances: Ready Stance powers up each sword skill, Sand Stance "
     "follows stuns, Blood Stance follows parries. Ascendancies: Master-at-Arms, Knight.",
     "Sword damage, attack speed, armour/evasion, life."),
]


ASCENDANCY_CLASS = {
    "deadeye": "ranger", "pathfinder": "ranger", "stormweaver": "sorceress", "chronomancer": "sorceress",
    "infernalist": "witch", "blood mage": "witch", "lich": "witch", "titan": "warrior", "warbringer": "warrior",
    "smith of kitava": "warrior", "witchhunter": "mercenary", "gemling legionnaire": "mercenary",
    "tactician": "mercenary", "invoker": "monk", "acolyte of chayula": "monk", "martial artist": "monk",
    "amazon": "huntress", "ritualist": "huntress", "spirit walker": "huntress", "disciple of varashta": "sorceress",
    "oracle": "druid", "shaman": "druid", "assassin": "shadow", "infiltrator": "shadow",
    "master-at-arms": "duelist", "knight": "duelist",
}
for _k in list(ASCENDANCY_CLASS):            # the game log writes "Master at Arms": accept every spelling
    ASCENDANCY_CLASS.setdefault(_k.replace("-", " "), ASCENDANCY_CLASS[_k])


def class_overviews(my_class: str = ""):
    """Class cards, the player's own class first (the log reports ascendancies, e.g. 'Deadeye' -> Ranger)."""
    c = (my_class or "").strip().lower()
    mine = ASCENDANCY_CLASS.get(c, c.split()[0] if c else "")
    cards = sorted(CLASS_OVERVIEWS, key=lambda c: 0 if mine and c[0].lower().startswith(mine) else 1)
    return cards
