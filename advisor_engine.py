"""
Exile Advisor - engine (no GUI).

Parses Path of Exile 2 item text (what the game puts on the clipboard when you
press Ctrl+C over an item), loads a build from a Path of Building 2 code, and
scores "is this an upgrade for my build?".

Read-only: never sends input to the game, never reads game memory.
"""
from __future__ import annotations

import base64
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
import zlib

GAME = "poe2"         # 'poe1' or 'poe2': set by the app at start-up
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Stat catalogue: regex -> stat key(s). "norm" = roughly one good roll, so a
# score of 1.0 means "about one solid mod's worth" of that stat.
# ---------------------------------------------------------------------------
STATS: dict[str, dict] = {
    "life":            {"label": "Life", "norm": 100},
    "mana":            {"label": "Mana", "norm": 100},
    "es":              {"label": "Energy Shield (flat)", "norm": 60},
    "es_pct":          {"label": "% inc max Energy Shield (global)", "norm": 30},
    "armour":          {"label": "Armour (flat)", "norm": 150},
    "evasion":         {"label": "Evasion (flat)", "norm": 150},
    "def_pct":         {"label": "% increased defences", "norm": 80},
    "fire_res":        {"label": "Fire Res", "norm": 40},
    "cold_res":        {"label": "Cold Res", "norm": 40},
    "lightning_res":   {"label": "Lightning Res", "norm": 40},
    "chaos_res":       {"label": "Chaos Res", "norm": 25},
    "str":             {"label": "Strength", "norm": 30},
    "dex":             {"label": "Dexterity", "norm": 30},
    "int":             {"label": "Intelligence", "norm": 30},
    "spirit":          {"label": "Spirit", "norm": 30},
    "move_speed":      {"label": "Movement Speed", "norm": 25},
    "move_speed_full": {"label": "Movement Speed (at full life)", "norm": 25},
    "def_pct_full":    {"label": "% Defences (at full life)", "norm": 80},
    "attack_speed":    {"label": "Attack Speed", "norm": 15},
    "cast_speed":      {"label": "Cast Speed", "norm": 20},
    "crit_chance":     {"label": "Crit Chance", "norm": 30},
    "crit_damage":     {"label": "Crit Damage Bonus", "norm": 30},
    "spell_damage":    {"label": "Spell Damage", "norm": 60},
    "phys_damage_pct": {"label": "% inc Physical Damage", "norm": 100},
    "elem_attack_pct": {"label": "% inc Elemental Dmg w/ Attacks", "norm": 40},
    "fire_damage":     {"label": "% inc Fire Damage", "norm": 50},
    "cold_damage":     {"label": "% inc Cold Damage", "norm": 50},
    "lightning_damage": {"label": "% inc Lightning Damage", "norm": 50},
    "chaos_damage":    {"label": "% inc Chaos Damage", "norm": 50},
    "added_phys":      {"label": "Added Physical (avg)", "norm": 25},
    "added_fire":      {"label": "Added Fire (avg)", "norm": 35},
    "added_cold":      {"label": "Added Cold (avg)", "norm": 35},
    "added_lightning": {"label": "Added Lightning (avg)", "norm": 40},
    "added_chaos":     {"label": "Added Chaos (avg)", "norm": 30},
    "spell_levels":    {"label": "+Levels to Spell Skills", "norm": 2},
    "minion_levels":   {"label": "+Levels to Minion Skills", "norm": 2},
    "attack_levels":   {"label": "+Levels to Melee/Projectile Skills", "norm": 2},
    "minion_damage":   {"label": "Minion Damage", "norm": 50},
    "mana_regen":      {"label": "Mana Regen", "norm": 40},
    "life_regen":      {"label": "Life Regen /s", "norm": 15},
    "accuracy":        {"label": "Accuracy", "norm": 200},
    "rarity":          {"label": "Item Rarity", "norm": 20},
    "life_leech":      {"label": "Life Leech", "norm": 8},
    "mana_leech":      {"label": "Mana Leech", "norm": 6},
    "extra_gain":      {"label": "Gain % as extra elemental", "norm": 15},
    "chain":           {"label": "Chain chance", "norm": 30},
    "extra_arrow":     {"label": "Chance for an extra arrow", "norm": 50},
    "block":           {"label": "Block chance", "norm": 10},
    "block_pct":       {"label": "% inc Block chance", "norm": 40},
    "max_res":         {"label": "Maximum resistances", "norm": 3},
    "minion_life":     {"label": "Minion Life", "norm": 30},
    "life_on_hit":     {"label": "Life per hit", "norm": 5},
    "pierce":          {"label": "Pierce chance", "norm": 30},
    "life_on_kill":    {"label": "Life per kill", "norm": 10},
    "thorns":          {"label": "Thorns (avg)", "norm": 10},
    "attack_damage":   {"label": "% inc Attack / Projectile Damage", "norm": 30},
    "elem_damage":     {"label": "% inc Elemental Damage", "norm": 30},
    "life_pct":        {"label": "% inc maximum Life", "norm": 8},
    "skill_speed":     {"label": "Skill Speed", "norm": 8},
    "global_def_pct":  {"label": "% inc Armour/Evasion/ES (global)", "norm": 25},
    "mana_on_kill":    {"label": "Mana per kill", "norm": 8},
    "life_recoup":     {"label": "Damage Recouped as Life", "norm": 10},
    "proj_speed":      {"label": "Projectile Speed", "norm": 25},
    "stun_threshold":  {"label": "Stun Threshold", "norm": 60},
    "spirit_pct":      {"label": "% inc Spirit", "norm": 10},
    # From the item's own numbers (already include its local mods)
    "weapon_dps":      {"label": "Weapon DPS", "norm": 30},
    "armour_total":    {"label": "Armour (item)", "norm": 200},
    "evasion_total":   {"label": "Evasion (item)", "norm": 200},
    "es_total":        {"label": "Energy Shield (item)", "norm": 80},
}
# Local mods already counted inside the item's shown numbers. When those numbers are
# present we score the numbers instead, so nothing is counted twice.
LOCAL_WEAPON_KEYS = {"added_phys", "added_fire", "added_cold", "added_lightning", "added_chaos",
                     "phys_damage_pct", "attack_speed", "crit_chance"}
LOCAL_ARMOUR_KEYS = {"armour", "evasion", "es", "def_pct"}
# Lines we recognise but deliberately score as 0 (so they don't show as "unknown").
IGNORED_PATTERNS = [re.compile(p, re.I) for p in (
    r"of elemental damage converted to", r"of physical damage converted to", r"recovery from flasks",
    r"flask (?:life|mana) recovery rate", r"has \d+ charm slot", r"reduced attribute requirements",
    r"increased mana recovered", r"increased amount recovered", r"increased charges",
    r"removes \d+% of mana recovered", r"grants immunity to", r"used when you",
    r"^can only be equipped", r"increased flask charges", r"increased light radius",
    r"reduced (?:duration of )?(?:ignite|shock|chill|freeze|bleed|poison)", r"increased stun recovery",
    r"increased rarity of items", r"increased charm", r"charges? gained", r"^grants skill:",
    r"^place into an", r"^right click", r"^can only hold", r"^used automatically",
    # utility lines that barely change a gear decision: recognised, scored 0, never shown as unknown
    r"increased stun buildup", r"increased stun threshold$", r"flask effect duration", r"flasks gain [\d.]+ charges",
    r"reduced flask charges used", r"slowing potency", r"elemental ailment threshold", r"to maximum quality",
    r"modifiers? allowed$", r"additional skill slot", r"^\d+% increased range$", r"reduced projectile range",
)]
# Lines with no numbers that are just status words, not modifiers
STATUS_WORDS = {"corrupted", "unidentified", "mirrored", "split", "unmodifiable", "sanctified", "fractured item",
                "synthesised item", "searing exarch item", "eater of worlds item", "desecrated", "unusable"}

_N = r"([+-]?\d+(?:\.\d+)?)"
# (regex, [stat keys], kind) kind: "single" | "avg" (adds X to Y) | "x100" / "x3" (multiplied) | a fixed number
MOD_PATTERNS: list[tuple[re.Pattern, list[str], str]] = [
    (re.compile(rf"^{_N} to maximum life$", re.I), ["life"], "single"),
    (re.compile(rf"^{_N} to maximum mana$", re.I), ["mana"], "single"),
    (re.compile(rf"^{_N} to maximum energy shield$", re.I), ["es"], "single"),
    (re.compile(rf"^{_N}% increased maximum energy shield$", re.I), ["es_pct"], "single"),
    (re.compile(rf"^{_N} to armour$", re.I), ["armour"], "single"),
    (re.compile(rf"^{_N} to evasion rating$", re.I), ["evasion"], "single"),
    (re.compile(rf"^{_N}% increased (?:armour|evasion rating|energy shield|evasion|armour and evasion|"
                rf"armour and energy shield|evasion and energy shield|armour, evasion and energy shield)$", re.I),
     ["def_pct"], "single"),
    (re.compile(rf"^{_N}% to fire resistance$", re.I), ["fire_res"], "single"),
    (re.compile(rf"^{_N}% to cold resistance$", re.I), ["cold_res"], "single"),
    (re.compile(rf"^{_N}% to lightning resistance$", re.I), ["lightning_res"], "single"),
    (re.compile(rf"^{_N}% to chaos resistance$", re.I), ["chaos_res"], "single"),
    (re.compile(rf"^{_N}% to fire and cold resistances$", re.I), ["fire_res", "cold_res"], "single"),
    (re.compile(rf"^{_N}% to fire and lightning resistances$", re.I), ["fire_res", "lightning_res"], "single"),
    (re.compile(rf"^{_N}% to cold and lightning resistances$", re.I), ["cold_res", "lightning_res"], "single"),
    (re.compile(rf"^{_N}% to all elemental resistances$", re.I), ["fire_res", "cold_res", "lightning_res"], "single"),
    (re.compile(rf"^{_N} to strength$", re.I), ["str"], "single"),
    (re.compile(rf"^{_N} to dexterity$", re.I), ["dex"], "single"),
    (re.compile(rf"^{_N} to intelligence$", re.I), ["int"], "single"),
    (re.compile(rf"^{_N} to strength and dexterity$", re.I), ["str", "dex"], "single"),
    (re.compile(rf"^{_N} to strength and intelligence$", re.I), ["str", "int"], "single"),
    (re.compile(rf"^{_N} to dexterity and intelligence$", re.I), ["dex", "int"], "single"),
    (re.compile(rf"^{_N} to all attributes$", re.I), ["str", "dex", "int"], "single"),
    (re.compile(rf"^{_N} to spirit$", re.I), ["spirit"], "single"),
    (re.compile(rf"^{_N}% increased movement speed$", re.I), ["move_speed"], "single"),
    # conditional bonuses (uniques like Foxshade): counted, at a discount, and labelled "at full life"
    (re.compile(rf"^{_N}% increased movement speed (?:when|while) on full life$", re.I), ["move_speed_full"], "single"),
    (re.compile(rf"^{_N}% increased (?:armour|evasion rating|evasion|energy shield|global defences) "
                rf"(?:when|while) on full life$", re.I), ["def_pct_full"], "single"),
    (re.compile(rf"^{_N}% increased attack speed$", re.I), ["attack_speed"], "single"),
    (re.compile(rf"^{_N}% increased cast speed$", re.I), ["cast_speed"], "single"),
    (re.compile(rf"^{_N}% increased critical hit chance(?: for (?:spells|attacks))?$", re.I), ["crit_chance"], "single"),
    (re.compile(rf"^{_N}% increased critical damage bonus(?: for (?:spells|attacks))?$", re.I), ["crit_damage"], "single"),
    (re.compile(rf"^{_N}% to critical damage bonus(?: for (?:spells|attacks))?$", re.I), ["crit_damage"], "single"),
    (re.compile(rf"^gain {_N}% of (?:elemental|physical|fire|cold|lightning) damage as extra (?:fire|cold|lightning|chaos|elemental) damage$", re.I), ["extra_gain"], "single"),
    (re.compile(rf"^{_N}% chance to chain an additional time$", re.I), ["chain"], "single"),
    (re.compile(rf"^{_N}% (?:surpassing )?chance to fire an additional arrow$", re.I), ["extra_arrow"], "single"),
    (re.compile(r"^bow attacks fire an additional arrow$", re.I), ["extra_arrow"], 100.0),
    (re.compile(rf"^bow attacks fire {_N} additional arrows$", re.I), ["extra_arrow"], "x100"),
    (re.compile(rf"^gain {_N}% of damage as extra (?:fire|cold|lightning|chaos) damage$", re.I), ["extra_gain"], "single"),
    (re.compile(rf"^{_N}% to block chance$", re.I), ["block"], "single"),
    (re.compile(rf"^{_N}% increased block chance$", re.I), ["block_pct"], "single"),
    (re.compile(rf"^{_N}% to all maximum resistances$", re.I), ["max_res"], "x3"),
    (re.compile(rf"^{_N}% to maximum (?:fire|cold|lightning) resistance$", re.I), ["max_res"], "single"),
    (re.compile(rf"^minions have {_N}% increased maximum life$", re.I), ["minion_life"], "single"),
    (re.compile(rf"^gain {_N} life per enemy hit with attacks$", re.I), ["life_on_hit"], "single"),
    (re.compile(rf"^{_N}% chance to pierce an enemy$", re.I), ["pierce"], "single"),
    (re.compile(rf"^gain {_N} life per enemy killed$", re.I), ["life_on_kill"], "single"),
    (re.compile(rf"^gain {_N} mana per enemy killed$", re.I), ["mana_on_kill"], "single"),
    (re.compile(rf"^{_N}% increased (?:projectile damage|attack damage|damage with (?:bows|crossbows|spears|"
                rf"quarterstaves|maces|one handed weapons|two handed weapons))$", re.I), ["attack_damage"], "single"),
    (re.compile(rf"^{_N}% increased elemental damage$", re.I), ["elem_damage"], "single"),
    (re.compile(rf"^{_N}% increased maximum life$", re.I), ["life_pct"], "single"),
    (re.compile(rf"^{_N}% increased skill speed$", re.I), ["skill_speed"], "single"),
    (re.compile(rf"^{_N}% increased (?:global defences|armour, evasion and energy shield)$", re.I), ["global_def_pct"], "single"),
    (re.compile(rf"^{_N}% of damage taken recouped as life$", re.I), ["life_recoup"], "single"),
    (re.compile(rf"^{_N}% increased projectile speed$", re.I), ["proj_speed"], "single"),
    (re.compile(rf"^{_N} to stun threshold$", re.I), ["stun_threshold"], "single"),
    (re.compile(rf"^{_N}% increased spirit$", re.I), ["spirit_pct"], "single"),
    (re.compile(rf"^{_N}% increased accuracy rating$", re.I), ["accuracy"], "single"),
    (re.compile(rf"^{_N}% increased mana regeneration rate$", re.I), ["mana_regen"], "single"),
    (re.compile(rf"^{_N} to {_N} physical thorns damage$", re.I), ["thorns"], "avg"),
    (re.compile(rf"^{_N}% increased spell damage$", re.I), ["spell_damage"], "single"),
    (re.compile(rf"^{_N}% increased physical damage$", re.I), ["phys_damage_pct"], "single"),
    (re.compile(rf"^{_N}% increased elemental damage with attacks$", re.I), ["elem_attack_pct"], "single"),
    (re.compile(rf"^{_N}% increased fire damage$", re.I), ["fire_damage"], "single"),
    (re.compile(rf"^{_N}% increased cold damage$", re.I), ["cold_damage"], "single"),
    (re.compile(rf"^{_N}% increased lightning damage$", re.I), ["lightning_damage"], "single"),
    (re.compile(rf"^{_N}% increased chaos damage$", re.I), ["chaos_damage"], "single"),
    (re.compile(rf"^adds {_N} to {_N} physical damage(?: to attacks)?$", re.I), ["added_phys"], "avg"),
    (re.compile(rf"^adds {_N} to {_N} fire damage(?: to attacks)?$", re.I), ["added_fire"], "avg"),
    (re.compile(rf"^adds {_N} to {_N} cold damage(?: to attacks)?$", re.I), ["added_cold"], "avg"),
    (re.compile(rf"^adds {_N} to {_N} lightning damage(?: to attacks)?$", re.I), ["added_lightning"], "avg"),
    (re.compile(rf"^adds {_N} to {_N} chaos damage(?: to attacks)?$", re.I), ["added_chaos"], "avg"),
    (re.compile(rf"^{_N} to level of all (?:[a-z]+ )?spell skills$", re.I), ["spell_levels"], "single"),
    (re.compile(rf"^{_N} to level of all minion skills$", re.I), ["minion_levels"], "single"),
    (re.compile(rf"^{_N} to level of all (?:melee|projectile|attack) skills$", re.I), ["attack_levels"], "single"),
    (re.compile(rf"^minions deal {_N}% increased damage$", re.I), ["minion_damage"], "single"),
    (re.compile(rf"^{_N}% increased mana regeneration rate$", re.I), ["mana_regen"], "single"),
    (re.compile(rf"^{_N} life regeneration per second$", re.I), ["life_regen"], "single"),
    (re.compile(rf"^{_N} to accuracy rating$", re.I), ["accuracy"], "single"),
    (re.compile(rf"^{_N}% increased rarity of items found$", re.I), ["rarity"], "single"),
    (re.compile(rf"^leeches {_N}% of physical damage as life$", re.I), ["life_leech"], "single"),
    (re.compile(rf"^leeches {_N}% of physical damage as mana$", re.I), ["mana_leech"], "single"),
]

# Local-only mods on armour pieces/weapons are already folded into the item's
# shown defences, but we still score them so in-game and PoB items compare
# like-for-like (PoB item text doesn't carry the final defence numbers).

ARMOUR_CLASSES = {"Body Armours", "Helmets", "Gloves", "Boots", "Shields", "Bucklers", "Foci"}
CLASS_TO_SLOTS = {
    "Body Armours": ["Body Armour"], "Helmets": ["Helmet"], "Gloves": ["Gloves"],
    "Boots": ["Boots"], "Belts": ["Belt"], "Amulets": ["Amulet"], "Rings": ["Ring 1", "Ring 2"],
    "Shields": ["Weapon 2"], "Bucklers": ["Weapon 2"], "Foci": ["Weapon 2"], "Quivers": ["Weapon 2"],
    "Life Flasks": ["Flask 1"], "Mana Flasks": ["Flask 2"],
    "Charms": ["Charm 1", "Charm 2", "Charm 3"],
}
WEAPON_CLASSES = {
    "One Hand Maces", "Two Hand Maces", "One Hand Swords", "Two Hand Swords", "One Hand Axes",
    "Two Hand Axes", "Daggers", "Claws", "Spears", "Flails", "Quarterstaves", "Staves", "Wands",
    "Sceptres", "Bows", "Crossbows", "Talismans", "Traps",
}
for _w in WEAPON_CLASSES:
    CLASS_TO_SLOTS[_w] = ["Weapon 1"]
# One-handed weapons can also go in the other hand (dual wielding: two swords, sword and dagger...)
ONE_HANDED_WEAPONS = {"One Hand Maces", "One Hand Swords", "One Hand Axes", "Daggers", "Claws", "Flails",
                      "Spears", "Wands", "Sceptres"}


def dual_wielding(build) -> bool:
    """A weapon is saved in the off-hand slot."""
    w2 = build.slots.get("Weapon 2") if build else None
    return bool(w2 and w2.item_class in WEAPON_CLASSES)


def slots_for(build, it, wearing=False) -> list:
    """The slots an item can go in for this build. A one-handed weapon can be your off-hand weapon when you
    dual wield, or (wearing=True: you said you're wearing it) when your main hand is one-handed too and your
    off-hand is empty."""
    base = CLASS_TO_SLOTS.get(it.item_class, [])
    if it.item_class in ONE_HANDED_WEAPONS and build is not None:
        w1, w2 = build.slots.get("Weapon 1"), build.slots.get("Weapon 2")
        if dual_wielding(build) or (wearing and w1 is not None and w1.item_class in ONE_HANDED_WEAPONS
                                    and w2 is None):
            return ["Weapon 1", "Weapon 2"]
    return base

RES_KEYS = {"fire_res": "FireResist", "cold_res": "ColdResist",
            "lightning_res": "LightningResist", "chaos_res": "ChaosResist"}
ELE_CAP = 75

# Baseline weights every build cares about; build-specific stats get added on top.
BASE_WEIGHTS = {
    "life": 1.0, "fire_res": 0.8, "cold_res": 0.8, "lightning_res": 0.8, "chaos_res": 0.5,
    "move_speed": 0.0, "str": 0.2, "dex": 0.2, "int": 0.2, "spirit": 0.3,
}
MOVE_SPEED_BOOTS_WEIGHT = 1.5

PRESETS = {
    "Auto (from my gear)": {},
    "Spell caster": {"spell_damage": 1, "cast_speed": 1, "spell_levels": 1.5, "crit_chance": 0.5,
                     "crit_damage": 0.5, "mana": 0.4, "mana_regen": 0.4, "es": 0.6, "int": 0.4},
    "Attack / weapon": {"phys_damage_pct": 1, "added_phys": 1, "attack_speed": 1, "crit_chance": 0.6,
                        "crit_damage": 0.6, "accuracy": 0.5, "attack_levels": 1.2, "elem_attack_pct": 0.6},
    "Minion": {"minion_levels": 1.5, "minion_damage": 1, "spirit": 1.0, "es": 0.4},
    "Energy Shield defence": {"es": 1, "es_pct": 1, "def_pct": 0.8, "life": 0.2},
}


# ---------------------------------------------------------------------------
# Item model + parsing
# ---------------------------------------------------------------------------
@dataclass
class Item:
    item_class: str = ""
    rarity: str = ""
    name: str = ""
    base: str = ""
    item_level: int = 0
    req_level: int = 0
    req_attr: dict = field(default_factory=dict)   # {"str": 79}
    props: dict = field(default_factory=dict)      # {"Energy Shield": "450"}
    stats: dict = field(default_factory=dict)      # stat key -> total value
    mod_lines: list = field(default_factory=list)  # raw mod lines
    unknown: list = field(default_factory=list)
    identified: bool = True
    corrupted: bool = False
    raw: str = ""                                  # original Ctrl+C text, re-read on every start
    quality: int = 0
    sockets: int = 0                               # rune sockets on the item
    runes: int = 0                                 # how many of them are filled
    explicit: int = 0                              # explicit mod lines (hybrid mods can count twice)
    prefixes: int = -1                             # exact counts when the text has advanced-copy {…} lines
    suffixes: int = -1

    @property
    def display(self) -> str:
        return f"{self.name} ({self.base})" if self.name and self.base and self.name != self.base else (self.base or self.name)


_RANGE_INLINE = re.compile(r"(\d+(?:\.\d+)?)\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\)")
_TRAILING_TAG = re.compile(r"\s*\((?:implicit|rune|enchant|crafted|desecrated|fractured|augmented|unmet|"
                           r"augmented|scourge|bonded|mutated|sanctified)\)\s*$", re.I)
_BRACE = re.compile(r"\{[^}]*\}")


def _apply_mod(item: Item, line: str) -> bool:
    clean = _TRAILING_TAG.sub("", _RANGE_INLINE.sub(r"\1", line)).strip()
    for pat, keys, kind in MOD_PATTERNS:
        m = pat.match(clean)
        if not m:
            continue
        if kind == "avg":
            val = (float(m.group(1)) + float(m.group(2))) / 2
        elif isinstance(kind, float):        # fixed value for a line with no number in it
            val = kind
        elif kind in ("x100", "x3"):         # "fire 2 additional arrows" = 200%, "+1% to all max res" = 3 res
            val = float(m.group(1)) * (100 if kind == "x100" else 3)
        else:
            val = float(m.group(1))
        for k in keys:
            item.stats[k] = item.stats.get(k, 0) + val
        return True
    if any(p.search(clean) for p in IGNORED_PATTERNS):
        return True
    return False


_TAGGED = re.compile(r"\((implicit|rune|enchant)\)\s*$", re.I)


def _looks_like_mod(it, line: str) -> bool:
    """A line with no number can still be a real modifier ("Always Hits", "Loads an additional bolt"), so
    outside a unique's lore block it's treated as a modifier we can't score (and said so), never dropped."""
    low = _TRAILING_TAG.sub("", line).strip().lower()
    if low in STATUS_WORDS or low.startswith(("note:", "~")):
        return False
    return True


def parse_game_item(text: str) -> Item | None:
    """Parse the text PoE2 copies with Ctrl+C (or Ctrl+Alt+C). Non-English clients are converted first."""
    original = text
    if text and not text.lstrip().startswith("Item Class:") and GAME == "poe2":   # translations are PoE2 data
        try:
            import advisor_i18n
            text = advisor_i18n.to_english(text)
        except Exception:      # a translation problem must never stop an English read
            pass
    if not text or not text.lstrip().startswith("Item Class:"):
        return None
    blocks = [[l.strip() for l in b.strip().splitlines() if l.strip()] for b in text.split("--------")]
    blocks = [b for b in blocks if b]
    it = Item(raw=original)
    header = blocks[0]
    names = []
    for l in header:
        if l.startswith("Item Class:"):
            it.item_class = l.split(":", 1)[1].strip()
        elif l.startswith("Rarity:"):
            it.rarity = l.split(":", 1)[1].strip()
        else:
            names.append(l)
    if len(names) >= 2:
        it.name, it.base = names[0], names[1]
    elif names:
        it.name = it.base = names[0]

    # a unique's lore text is its own block of plain sentences, normally the last one
    flavour = len(blocks) - 1 if ((it.rarity or "").lower() == "unique" and len(blocks) > 2 and not any(
        ch.isdigit() for l in blocks[-1] for ch in l) and not any(_TAGGED.search(l) for l in blocks[-1])
        and not any(l.lower() in STATUS_WORDS for l in blocks[-1])) else -1
    for bi, block in enumerate(blocks[1:], 1):
        for l in block:
            low = l.lower()
            if l.startswith("{"):          # advanced-copy annotation line
                if "Prefix Modifier" in l:
                    it.prefixes = max(it.prefixes, 0) + 1
                elif "Suffix Modifier" in l:
                    it.suffixes = max(it.suffixes, 0) + 1
                continue
            if low == "unidentified":
                it.identified = False; continue
            if low == "corrupted":
                it.corrupted = True; continue
            if low.startswith("item level:"):
                it.item_level = int(re.sub(r"\D", "", l) or 0); continue
            if low.startswith("requires") or low.startswith("requirements"):
                for num, attr in re.findall(r"(\d+)\s*(Str|Dex|Int)", l):
                    it.req_attr[attr.lower()] = int(num)
                m = re.search(r"Level:?\s*(\d+)", l)
                if m:
                    it.req_level = int(m.group(1))
                continue
            m = re.match(r"^(Level|Str|Dex|Int):\s*(\d+)", l)
            if m:  # old multi-line requirement style
                if m.group(1) == "Level":
                    it.req_level = int(m.group(2))
                else:
                    it.req_attr[m.group(1).lower()] = int(m.group(2))
                continue
            if l.lower().rstrip().endswith("(rune)"):
                it.runes += 1
            explicit = not _TAGGED.search(l)
            if _apply_mod(it, l):
                it.mod_lines.append(l)
                it.explicit += explicit
                continue
            if ": " in l and not l[0] in "+-0123456789":
                k, v = l.split(": ", 1)
                it.props[k] = _TRAILING_TAG.sub("", v)
                continue
            if len(l) < 90 and (any(ch.isdigit() for ch in l) or (bi != flavour and _looks_like_mod(it, l))):
                it.unknown.append(l)
                it.explicit += explicit
    if "Quality" in it.props:
        m = re.search(r"\d+", it.props["Quality"])
        it.quality = int(m.group(0)) if m else 0
    if "Sockets" in it.props:
        it.sockets = len(re.findall(r"\bS\b", it.props["Sockets"]))
    it.runes = min(it.runes, it.sockets)
    if it.prefixes >= 0 or it.suffixes >= 0:
        it.prefixes, it.suffixes = max(it.prefixes, 0), max(it.suffixes, 0)
        it.explicit = it.prefixes + it.suffixes
    _add_item_numbers(it)
    return it


def _avg_ranges(text: str) -> float:
    return sum((float(a) + float(b)) / 2 for a, b in re.findall(r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)", text))


def _add_item_numbers(it: Item):
    """Weapon DPS and armour totals from the lines the game prints at the top of the item."""
    p = it.props
    if it.item_class in WEAPON_CLASSES and "Attacks per Second" in p:
        try:
            aps = float(re.findall(r"[\d.]+", p["Attacks per Second"])[0])
        except (IndexError, ValueError):
            aps = 0
        dmg = sum(_avg_ranges(p.get(k, "")) for k in ("Physical Damage", "Elemental Damage", "Chaos Damage",
                                                       "Fire Damage", "Cold Damage", "Lightning Damage"))
        if aps and dmg:
            it.stats["weapon_dps"] = round(dmg * aps, 1)
    if it.item_class in ARMOUR_CLASSES:
        for prop, key in (("Armour", "armour_total"), ("Evasion Rating", "evasion_total"),
                          ("Energy Shield", "es_total")):
            if prop in p:
                m = re.search(r"\d+", p[prop])
                if m:
                    it.stats[key] = float(m.group(0))


def scored_stats(it: Item) -> dict:
    """Stats used for scoring: drop local mods when the item's own totals already include them."""
    st = it.stats
    if "weapon_dps" in st:
        st = {k: v for k, v in st.items() if k not in LOCAL_WEAPON_KEYS}
    if any(k in st for k in ("armour_total", "evasion_total", "es_total")):
        st = {k: v for k, v in st.items() if k not in LOCAL_ARMOUR_KEYS}
    return st


def parse_pob_item(text: str) -> Item:
    """Parse an <Item> body from a Path of Building export."""
    it = Item()
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return it
    i = 0
    if lines[0].lower().startswith("rarity:"):
        it.rarity = lines[0].split(":", 1)[1].strip().title()
        i = 1
    # name/base lines are those without "key: value" before props start
    names = []
    while i < len(lines) and ": " not in lines[i] and not lines[i].startswith("{") and len(names) < 2:
        names.append(lines[i]); i += 1
    if len(names) == 2:
        it.name, it.base = names
    elif names:
        it.name = it.base = names[0]
    implicits_seen = False
    for l in lines[i:]:
        if not implicits_seen:
            if l.startswith("Implicits:"):
                implicits_seen = True
                continue
            if l.startswith("Item Level:"):
                it.item_level = int(re.sub(r"\D", "", l) or 0)
            elif l.startswith("LevelReq:"):
                it.req_level = int(re.sub(r"\D", "", l) or 0)
            elif ": " in l:
                k, v = l.split(": ", 1)
                it.props[k] = v
            continue
        rng = 0.5
        m = re.search(r"\{range:([\d.]+)\}", l)
        if m:
            rng = float(m.group(1))
        body = _BRACE.sub("", l).strip()
        body = re.sub(r"\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)",
                      lambda mm: f"{float(mm.group(1)) + (float(mm.group(2)) - float(mm.group(1))) * rng:g}", body)
        if _apply_mod(it, body):
            it.mod_lines.append(body)
        else:
            it.unknown.append(body)
    return it


# ---------------------------------------------------------------------------
# Build loading
# ---------------------------------------------------------------------------
@dataclass
class Build:
    name: str = "My build"
    level: int = 100
    char_class: str = ""
    player_stats: dict = field(default_factory=dict)
    slots: dict = field(default_factory=dict)        # slot name -> Item
    weights: dict = field(default_factory=dict)
    profile: dict = field(default_factory=dict)      # class / style / element / defence the player picked
    gems: dict = field(default_factory=dict)         # {"skills": [names], "main_skill": name}: advisor_gems
    weapon_sets: dict = field(default_factory=dict)  # "Weapon set II"/"Weapon set III" -> Item (swap sets)
    plan: dict = field(default_factory=dict)         # Build Plan guides and ticked steps: advisor_plan
    owned: dict = field(default_factory=dict)        # What I have: uncut gems, runes...: advisor_owned

    def to_json(self) -> dict:
        return {"name": self.name, "level": self.level, "char_class": self.char_class,
                "player_stats": self.player_stats, "weights": self.weights, "profile": self.profile,
                "gems": self.gems, "plan": self.plan, "owned": self.owned,
                "slots": {k: v.__dict__ for k, v in self.slots.items()},
                "weapon_sets": {k: v.__dict__ for k, v in self.weapon_sets.items()}}

    @classmethod
    def from_json(cls, d: dict) -> "Build":
        b = cls(name=d.get("name", "My build"), level=d.get("level", 100), char_class=d.get("char_class", ""),
                player_stats=d.get("player_stats", {}), weights=d.get("weights", {}),
                profile=d.get("profile", {}), gems=d.get("gems", {}), plan=d.get("plan", {}) or {},
                owned=d.get("owned", {}) or {})
        fields = set(Item.__dataclass_fields__)
        for k, v in d.get("slots", {}).items():
            it = Item(**{f: val for f, val in v.items() if f in fields})
            if it.raw:                       # re-read with today's parser so fixes apply to saved gear
                fresh = parse_game_item(it.raw)
                if fresh:
                    it = fresh
            b.slots[k] = it
        for k, v in d.get("weapon_sets", {}).items():
            it = Item(**{f: val for f, val in v.items() if f in fields})
            if it.raw:
                fresh = parse_game_item(it.raw)
                if fresh:
                    it = fresh
            b.weapon_sets[k] = it
        return b


def decode_pob_code(code: str) -> str:
    code = code.strip()
    if code.startswith("http"):
        code = fetch_pob_link(code)
    code = code.replace("-", "+").replace("_", "/")
    code += "=" * (-len(code) % 4)
    return zlib.decompress(base64.b64decode(code)).decode("utf-8", "replace")


def fetch_pob_link(url: str) -> str:
    """Supports pobb.in links by fetching their raw code. Any other link: paste the build code itself."""
    url = url.strip().rstrip("/")
    m = re.match(r"https?://pobb\.in/(?:u/[^/]+/)?([\w-]+)", url)
    if not m:
        raise ValueError("Only pobb.in links can be loaded. For other sites, copy the build code itself "
                         "(Path of Building: Import/Export → Generate) and paste that.")
    url = f"https://pobb.in/{m.group(1)}/raw"
    req = urllib.request.Request(url, headers={"User-Agent": "ExileAdvisor/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read().decode().strip()


def load_build_from_pob(code: str, preset: str = "Auto (from my gear)") -> Build:
    root = ET.fromstring(decode_pob_code(code))
    b = Build()
    be = root.find("Build")
    if be is not None:
        b.level = int(be.get("level", 100) or 100)
        b.char_class = be.get("ascendClassName") or be.get("className") or ""
        for ps in be.findall("PlayerStat"):
            try:
                b.player_stats[ps.get("stat")] = float(ps.get("value"))
            except (TypeError, ValueError):
                pass
    b.name = f"{b.char_class or 'Build'} lvl {b.level}"
    items_el = root.find("Items")
    if items_el is not None:
        items = {i.get("id"): parse_pob_item(i.text or "") for i in items_el.findall("Item")}
        sets = items_el.findall("ItemSet")
        active = items_el.get("activeItemSet", "1")
        slot_parent = next((s for s in sets if s.get("id") == active), sets[0] if sets else items_el)
        for s in slot_parent.findall("Slot"):
            iid = s.get("itemId")
            if iid and iid != "0" and iid in items:
                b.slots[s.get("name")] = items[iid]
    b.weights = derive_weights(b, preset)
    return b


def derive_weights(b: Build, preset: str = "Auto (from my gear)", profile_w: dict | None = None) -> dict:
    """Base weights, overridden by the player's profile, plus what the gear shows they've invested in."""
    w = dict(BASE_WEIGHTS)
    w.update(profile_w or {})
    totals: dict[str, float] = {}
    for it in b.slots.values():
        for k, v in it.stats.items():
            totals[k] = totals.get(k, 0) + v
    for k, v in totals.items():
        if k in w:
            continue
        # how many "good rolls" of it you're wearing, capped. With a profile set, random
        # stats on gear the build doesn't care about only get a small weight.
        learned = round(min(1.5, 0.5 + 0.25 * v / STATS[k]["norm"]), 2)
        w[k] = min(learned, 0.4) if profile_w else learned
    for k, v in PRESETS.get(preset, {}).items():
        w[k] = max(w.get(k, 0), v)
    # ES vs life: if the build is mostly ES, lean that way
    es_total = b.player_stats.get("EnergyShield", 0)
    life_total = b.player_stats.get("Life", 0)
    if not profile_w and es_total and life_total and es_total > 2 * life_total:
        w["es"] = max(w.get("es", 0), 1.0); w["life"] = 0.4
    # overcapped resists matter less
    for k, pob in RES_KEYS.items():
        over = b.player_stats.get(pob + "OverCap", 0)
        if over >= 30:
            w[k] = round(w.get(k, 0) * 0.35, 2)
        elif over >= 15:
            w[k] = round(w.get(k, 0) * 0.6, 2)
    return w


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------
# Bonuses that only apply sometimes count for part of their plain value
CONDITIONAL = {"move_speed_full": ("move_speed", 0.6), "def_pct_full": ("def_pct", 0.5)}


def stat_weight(k: str, weights: dict) -> float:
    """How much one stat is worth to this build. Movement speed is always worth having, on any slot."""
    if k in CONDITIONAL:
        base, part = CONDITIONAL[k]
        return part * stat_weight(base, weights)
    wt = weights.get(k, 0)
    if k == "move_speed":
        wt = max(wt, MOVE_SPEED_BOOTS_WEIGHT)
    return wt


def score_item(it: Item, weights: dict) -> float:
    s = 0.0
    for k, v in scored_stats(it).items():
        s += stat_weight(k, weights) * v / STATS[k]["norm"]
    return round(s, 2)


@dataclass
class Verdict:
    label: str            # UPGRADE / SIDEGRADE / DOWNGRADE / INFO
    headline: str
    pct: float | None
    gains: list
    losses: list
    warnings: list
    compared_to: str = ""
    # detail for the full panel: (stat label, new value, old value, score change)
    rows: list = field(default_factory=list)
    # (res label, current, after swap)
    res_after: list = field(default_factory=list)
    new_score: float = 0.0
    old_score: float = 0.0
    item_lines: list = field(default_factory=list)
    summary: str = ""                                # one plain-English sentence
    potential: str = ""                              # what it could become with runes / crafting
    tag: str = ""                                    # WEAR / KEEP / SALVAGE / DISENCHANT / SELL / IDENTIFY
    tag_reason: str = ""
    craft: str = ""                                  # what currency to use on it next


def _fmt(k: str, v: float) -> str:
    v = round(v, 1)
    sign = "+" if v > 0 else ""
    return f"{sign}{v:g} {STATS[k]['label']}"


def evaluate(it: Item, build: Build | None) -> Verdict:
    if not it.identified:
        msg = f"Unidentified {it.rarity} {it.base} (ilvl {it.item_level})"
        warn = []
        if build:
            same = [s for s, e in build.slots.items() if _base_key(e.base) == _base_key(it.base)]
            if same:
                warn.append(f"Same base as your {', '.join(same)} - worth identifying")
        return Verdict("INFO", msg, None, [], [], warn or ["Identify it, then Ctrl+C again"])
    if build is None or not build.slots:
        sc = score_item(it, build.weights if build else BASE_WEIGHTS)
        return Verdict("INFO", f"Score {sc}", None, [], [], ["Capture your gear first (Build tab → Start capturing gear) to compare"])

    slots = slots_for(build, it)
    if not slots:
        return Verdict("INFO", f"{it.item_class}: not a gear slot I compare", None, [], [], [])
    if it.item_class in ("Life Flasks", "Mana Flasks", "Charms") and GAME == "poe2":
        try:
            import advisor_coach            # like-for-like charm and flask comparison
            v = advisor_coach.compare_charm_flask(it, build)
            if v:
                return v
        except Exception:
            pass
        return Verdict("INFO", "Flasks and charms aren't scored", None, [], [],
                       ["Pick these by what they do: bigger recovery, or a charm for what keeps killing you."])
    new_sc = score_item(it, build.weights)
    # compare against the weakest item among the candidate slots (e.g. worse ring)
    candidates = [(s, build.slots.get(s)) for s in slots]
    w1_ = build.slots.get("Weapon 1")
    if it.item_class in WEAPON_CLASSES and w1_ and w1_.item_class != it.item_class:
        alt = [(s, e) for s, e in build.weapon_sets.items() if e.item_class == it.item_class]
        if alt:
            candidates = alt                 # a spear is compared with your spear set, not your sword
    worst_slot, worst_item, worst_sc = None, None, None
    for s, e in candidates:
        sc = score_item(e, build.weights) if e else 0.0
        if worst_sc is None or sc < worst_sc:
            worst_slot, worst_item, worst_sc = s, e, sc

    warnings = []
    my_w = build.slots.get("Weapon 1")
    if (it.item_class in WEAPON_CLASSES and my_w and my_w.item_class and my_w.item_class != it.item_class
            and not any(e.item_class == it.item_class for e in build.weapon_sets.values())):
        warnings.append(f"Not your weapon type (you use {my_w.item_class})")
    # level/attribute requirements
    lvl_known = (build.profile or {}).get("level_source") in ("log", "entered")
    if lvl_known and it.req_level and it.req_level > build.level:
        warnings.append(f"Needs level {it.req_level} (you're {build.level})")
    # Attributes: without your character sheet, if this needs much more of an attribute
    # than anything you wear, say so (a 52 Dex bow on a character that's never needed Dex, say)
    for attr, need in it.req_attr.items():
        if build.player_stats.get(attr.title(), build.player_stats.get(attr.capitalize())) is not None:
            continue                         # you typed your attributes in: the exact check below covers it
        worn_max = max((x.req_attr.get(attr, 0) for x in build.slots.values()), default=0)
        if need >= 20 and need > worn_max + 15:
            warnings.append(f"Needs {need} {attr.title()} (nothing you wear needs more than {worn_max}): "
                            "check your character sheet before you buy or craft it")
    for a, need in it.req_attr.items():
        have = build.player_stats.get(a.title(), build.player_stats.get(a.capitalize()))
        if have is not None:
            lose = worst_item.stats.get(a, 0) if worst_item else 0
            if have - lose + it.stats.get(a, 0) < need:
                warnings.append(f"Needs {need} {a.title()} (you'd have {int(have - lose + it.stats.get(a, 0))})")
    # resistance cap checks
    for k, pob in RES_KEYS.items():
        cur = build.player_stats.get(pob)
        if cur is None:
            continue
        old = worst_item.stats.get(k, 0) if worst_item else 0
        overcap = build.player_stats.get(pob + "OverCap", 0)
        uncapped = cur + overcap
        new_total = uncapped - old + it.stats.get(k, 0)
        if cur >= ELE_CAP and new_total < ELE_CAP and k != "chaos_res":
            warnings.append(f"{STATS[k]['label']} drops to {int(new_total)}% (uncapped)")
        elif k == "chaos_res" and new_total < cur - 10:
            warnings.append(f"Chaos res drops to {int(new_total)}%")

    gains, losses = [], []
    new_st = scored_stats(it)
    old_st = scored_stats(worst_item) if worst_item else {}
    keys = set(new_st) | set(old_st)
    deltas = []
    for k in keys:
        d = new_st.get(k, 0) - old_st.get(k, 0)
        if abs(d) < 0.01:
            continue
        wd = d * stat_weight(k, build.weights) / STATS[k]["norm"]
        deltas.append((wd, k, d))
    deltas.sort(key=lambda x: -abs(x[0]))
    for wd, k, d in deltas:
        (gains if d > 0 else losses).append(_fmt(k, d))

    if worst_sc and worst_sc > 0:
        pct = round(100 * (new_sc - worst_sc) / worst_sc, 1)
    else:
        pct = 100.0 if new_sc > 0 else 0.0
    diff = new_sc - (worst_sc or 0)
    hard_block = any(w.startswith(("Needs", "Not your")) or "drops to" in w for w in warnings)
    if diff > 0.1 and pct > 5:
        label = "UPGRADE" if not hard_block else "UPGRADE*"
    elif diff < -0.1 and pct < -5:
        label = "DOWNGRADE"
    else:
        label = "SIDEGRADE"
    if (it.rarity or "").lower() == "unique" and it.unknown:
        warnings.append("Unique with special effects I can't score: read it, and price-check before selling")
    elif it.unknown:
        shown = [_TRAILING_TAG.sub("", u).strip() for u in it.unknown[:2]]
        more = f" (+{len(it.unknown) - 2} more)" if len(it.unknown) > 2 else ""
        warnings.append("Not scored, so judge it yourself: " + "; ".join(shown) + more)
    head = f"{label}  {pct:+.0f}%  vs your {worst_slot}"
    rows = []
    for wd, k, d in deltas:
        old = worst_item.stats.get(k, 0) if worst_item else 0
        rows.append((STATS[k]["label"], round(it.stats.get(k, 0), 1), round(old, 1), round(wd, 2)))
    res_after = []
    gear_res = {}
    for s_, e_ in build.slots.items():
        if not s_.startswith(("Flask", "Charm")):
            for k in RES_KEYS:
                gear_res[k] = gear_res.get(k, 0) + e_.stats.get(k, 0)
    for k, pob in RES_KEYS.items():
        cur = build.player_stats.get(pob)
        if cur is None:
            cur = gear_res.get(k, 0)        # nothing entered: show totals from your gear
            uncapped = cur
        else:
            uncapped = cur + build.player_stats.get(pob + "OverCap", 0)
        after = uncapped - (worst_item.stats.get(k, 0) if worst_item else 0) + it.stats.get(k, 0)
        res_after.append((STATS[k]["label"], int(uncapped), int(after)))
    return Verdict(label, head, pct, gains[:6], losses[:6], warnings,
                   compared_to=worst_item.display if worst_item else "(empty slot)",
                   rows=rows, res_after=res_after, new_score=new_sc, old_score=worst_sc or 0.0,
                   item_lines=it.mod_lines)


# ---------------------------------------------------------------------------
# Loot filter generation
# ---------------------------------------------------------------------------
_TIER_PREFIX = re.compile(r"^(Advanced|Expert|Exceptional)\s+", re.I)


def _base_key(base: str) -> str:
    return _TIER_PREFIX.sub("", base or "").strip().lower()


def vendor_search_string(build: Build, top_n: int = 6) -> str:
    """Words for the vendor/stash search box, most important first (used before any gear is captured)."""
    words = {
        "life": "maximum life", "fire_res": "fire res", "cold_res": "cold res",
        "lightning_res": "lightning res", "chaos_res": "chaos res", "move_speed": "movement speed",
        "spell_damage": "spell damage", "cast_speed": "cast speed", "attack_speed": "attack speed",
        "es": "energy shield", "spell_levels": "level of all", "minion_levels": "minion skills",
        "phys_damage_pct": "physical damage", "crit_chance": "critical hit chance", "spirit": "spirit",
        "minion_damage": "minions deal", "added_phys": "adds", "all_res": "all elemental",
    }
    ranked = sorted(build.weights.items(), key=lambda kv: -kv[1])
    return [words[k] for k, _ in ranked if k in words][:top_n]      # advisor_guide shortens and fits these


def save_build(b: Build, path: str):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(b.to_json(), f, indent=2)


def load_build(path: str) -> Build:
    with open(path, encoding="utf-8") as f:
        return Build.from_json(json.load(f))


# ---------------------------------------------------------------------------
# Own gear capture (no Path of Building needed)
# ---------------------------------------------------------------------------
def weakest_slot(build: Build, it: Item) -> str | None:
    """The slot a new item would replace (the weaker ring, the weaker of two weapons, etc.)."""
    slots = slots_for(build, it)
    if not slots:
        return None
    best, best_sc = None, None
    for s in slots:
        cur = build.slots.get(s)
        sc = score_item(cur, build.weights) if cur else -1
        if best_sc is None or sc < best_sc:
            best, best_sc = s, sc
    return best


WEAPON_SET_SLOTS = ["Weapon set II", "Weapon set III"]


def same_item(a, b) -> bool:
    return bool(a and b and a.name == b.name and a.base == b.base and a.mod_lines == b.mod_lines)


def is_set_weapon(build: Build, it: Item) -> bool:
    """A weapon you say you're wearing that isn't your main weapon (or its off hand): one of your other weapon
    sets. Your main weapon is never replaced by a guess; you can make any set weapon your main one."""
    if it.item_class not in WEAPON_CLASSES or build is None:
        return False
    w1, w2 = build.slots.get("Weapon 1"), build.slots.get("Weapon 2")
    if w1 is None or same_item(w1, it) or same_item(w2, it):
        return False
    if (it.item_class in ONE_HANDED_WEAPONS and w1.item_class in ONE_HANDED_WEAPONS and w2 is None):
        return False                                  # dual wielding: the off hand comes first
    return True


def capture_weapon_set(build: Build, it: Item) -> tuple:
    """Save a weapon from another weapon set: the same weapon refreshes its set, otherwise the first free set,
    otherwise the set holding the same kind of weapon (else set III). Returns (slot, what it replaced)."""
    sets = build.weapon_sets
    slot = next((s for s in WEAPON_SET_SLOTS if same_item(sets.get(s), it)), None)
    if slot is None:
        slot = next((s for s in WEAPON_SET_SLOTS if s not in sets), None)
    if slot is None:
        slot = next((s for s in WEAPON_SET_SLOTS if sets[s].item_class == it.item_class), WEAPON_SET_SLOTS[-1])
    prev = sets.get(slot)
    sets[slot] = it
    return slot, prev


WEAPON_PLACES = ["Weapon 1"] + WEAPON_SET_SLOTS      # set I (main), II, III


def swap_weapon_places(build: Build, a: str, b: str) -> bool:
    """Swap the weapons in two places (Weapon 1 = set I, or a weapon set); either can be empty."""
    if a == b or a not in WEAPON_PLACES or b not in WEAPON_PLACES:
        return False
    def get(p):
        return build.slots.get(p) if p == "Weapon 1" else build.weapon_sets.get(p)
    def put(p, it):
        box = build.slots if p == "Weapon 1" else build.weapon_sets
        if it is None:
            box.pop(p, None)
        else:
            box[p] = it
    ia, ib = get(a), get(b)
    if ia is None and ib is None:
        return False
    put(a, ib)
    put(b, ia)
    return True


def make_main_weapon(build: Build, set_slot: str) -> bool:
    """Swap a weapon set's weapon with your main weapon (set I)."""
    it = build.weapon_sets.get(set_slot)
    if it is None:
        return False
    old = build.slots.get("Weapon 1")
    build.slots["Weapon 1"] = it
    if old is not None:
        build.weapon_sets[set_slot] = old
    else:
        del build.weapon_sets[set_slot]
    return True


def capture_slot(build: Build, it: Item) -> str | None:
    """Pick the slot a Ctrl+C'd equipped item belongs to and store it."""
    slots = slots_for(build, it, wearing=True)
    if not slots:
        return None
    if "Weapon 2" in slots and it.item_class in ONE_HANDED_WEAPONS:
        # dual wielding: main hand first, then the off hand; the same weapon again just refreshes its slot
        w1 = build.slots.get("Weapon 1")
        if w1 is None:
            slot = "Weapon 1"
        elif w1.mod_lines == it.mod_lines and w1.name == it.name:
            slot = "Weapon 1"
        else:
            slot = "Weapon 2"
    elif it.item_class == "Rings":
        if "Ring 1" not in build.slots:
            slot = "Ring 1"
        elif "Ring 2" not in build.slots:
            slot = "Ring 2"
        else:
            # both filled: replace whichever isn't this exact item, ring 2 by default
            slot = "Ring 2"
            if build.slots["Ring 2"].mod_lines == it.mod_lines:
                return "Ring 2"
    elif it.item_class == "Charms":
        slot = next((s for s in slots if s not in build.slots), slots[0])
    else:
        slot = slots[0]
    build.slots[slot] = it
    return slot


def set_manual_stats(build: Build, level=None, res=None, attrs=None):
    """res: {'fire_res': 75, ...} as shown on the character sheet (use the over-cap number if shown)."""
    if level:
        build.level = int(level)
    for k, v in (res or {}).items():
        if v is None:
            continue
        pob = RES_KEYS[k]
        v = float(v)
        cap = ELE_CAP if k != "chaos_res" else 1000
        build.player_stats[pob] = min(v, cap)
        build.player_stats[pob + "OverCap"] = max(0.0, v - cap)
    for a, v in (attrs or {}).items():
        if v is not None:
            build.player_stats[a.title()] = float(v)
