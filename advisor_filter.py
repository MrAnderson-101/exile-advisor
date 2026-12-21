"""
Exile Advisor - loot filter suite.

Base: NeverSink's filter for the game in use (MIT licence: github.com/NeverSinkDev/NeverSink-Filter-for-PoE2,
and github.com/NeverSinkDev/NeverSink-Filter for PoE1),
downloaded on request from its official GitHub. On top of it go Exile Advisor's build rules:
tiered highlights for gear that fits YOUR character, in a choice of colour themes, and
(optional) hiding white/blue gear your build can't use. First matching rule wins in PoE
filters, so build rules placed above NeverSink take priority.

Filters can't change the in-game font (the game doesn't allow it); they control text size,
colours, beams, minimap icons and sounds, so that's what the themes style.
"""
from __future__ import annotations

import io
import os
import urllib.request
import zipfile

import advisor_engine as eng

REPO_ZIP = "https://codeload.github.com/NeverSinkDev/NeverSink-Filter-for-PoE2/zip/refs/heads/main"
REPO_API = "https://api.github.com/repos/NeverSinkDev/NeverSink-Filter-for-PoE2/commits?per_page=1"
NS_PREFIX = "NeverSink's filter 2"       # PoE1's files are "NeverSink's filter - ...", PoE2's "NeverSink's filter 2 - ..."
GAME = "poe2"
STRICTNESS = ["0-SOFT", "1-REGULAR", "2-SEMI-STRICT", "3-STRICT", "4-VERY-STRICT", "5-UBER-STRICT",
              "6-UBER-PLUS-STRICT"]
STRICT_LABELS = {"Auto (by my level)": None, "Soft": "0-SOFT", "Regular": "1-REGULAR",
                 "Semi-Strict": "2-SEMI-STRICT", "Strict": "3-STRICT", "Very Strict": "4-VERY-STRICT",
                 "Uber Strict": "5-UBER-STRICT", "Uber+ Strict": "6-UBER-PLUS-STRICT"}
STYLES_POE2 = ["Default", "Darkmode", "Cobalt", "Aura", "Zen", "Vaal", "Mythic"]
STYLES_POE1 = ["Default", "Abyss", "Alloy", "Azurite", "Cobalt", "Crimson", "Gaia", "Lunaris", "Necros",
               "Purple", "Tabula Rasa", "Vaal", "Velvet"]
STYLES = list(STYLES_POE2)


def set_game(game: str):
    """Point the filter maker at NeverSink's PoE1 filter (NeverSinkDev/NeverSink-Filter) or his PoE2 one."""
    global REPO_ZIP, REPO_API, NS_PREFIX, GAME
    GAME = "poe1" if game == "poe1" else "poe2"
    if GAME == "poe1":
        REPO_ZIP = "https://codeload.github.com/NeverSinkDev/NeverSink-Filter/zip/refs/heads/master"
        REPO_API = "https://api.github.com/repos/NeverSinkDev/NeverSink-Filter/commits?per_page=1"
        NS_PREFIX = "NeverSink's filter"
        STYLES[:] = STYLES_POE1
        _swap(FILTER_WEAPON_CLASSES, FILTER_WEAPON_CLASSES_POE1)
        _swap(FILTER_OFFHAND_CLASSES, FILTER_OFFHAND_CLASSES_POE1)
    else:
        REPO_ZIP = "https://codeload.github.com/NeverSinkDev/NeverSink-Filter-for-PoE2/zip/refs/heads/main"
        REPO_API = "https://api.github.com/repos/NeverSinkDev/NeverSink-Filter-for-PoE2/commits?per_page=1"
        NS_PREFIX = "NeverSink's filter 2"
        STYLES[:] = STYLES_POE2
        _swap(FILTER_WEAPON_CLASSES, FILTER_WEAPON_CLASSES_POE2)
        _swap(FILTER_OFFHAND_CLASSES, FILTER_OFFHAND_CLASSES_POE2)


def _swap(target: set, new: set):
    target.clear()
    target.update(new)


def is_neversink_file(name: str) -> bool:
    """One of NeverSink's filters for the game in use (PoE1's and PoE2's names differ by the '2')."""
    return name.startswith(NS_PREFIX + " - ") and name.endswith(".filter")

# Build-rule colour themes: (text, border, background, beam colour, icon colour) per tier
THEMES = {
    "Exile Magenta": [
        ((255, 255, 255), (255, 70, 255), (95, 0, 95, 245), "Pink", "Pink"),
        ((255, 225, 255), (225, 70, 225), (55, 8, 60, 235), "Purple", "Purple"),
        ((245, 215, 245), (175, 80, 180), (32, 10, 36, 225), "Purple", "Purple"),
        ((220, 200, 220), (130, 70, 135), (22, 10, 24, 210), None, "Purple"),
    ],
    "Ember Gold": [
        ((255, 255, 255), (255, 190, 60), (110, 50, 0, 245), "Orange", "Orange"),
        ((255, 235, 190), (230, 160, 60), (65, 32, 5, 235), "Yellow", "Yellow"),
        ((240, 220, 180), (190, 140, 70), (38, 22, 8, 225), "Yellow", "Yellow"),
        ((220, 205, 170), (140, 105, 60), (25, 16, 8, 210), None, "Yellow"),
    ],
    "Frost Cyan": [
        ((255, 255, 255), (60, 230, 255), (0, 70, 95, 245), "Cyan", "Cyan"),
        ((210, 250, 255), (60, 190, 225), (5, 45, 60, 235), "Cyan", "Cyan"),
        ((200, 235, 245), (70, 150, 175), (8, 28, 36, 225), "Blue", "Blue"),
        ((190, 215, 225), (60, 110, 130), (8, 18, 24, 210), None, "Blue"),
    ],
}


def auto_strictness(level: int) -> str:
    """Campaign: Regular. Early maps: Semi-Strict. Later: Strict."""
    if level < 45:
        return "1-REGULAR"
    if level < 70:
        return "2-SEMI-STRICT"
    return "3-STRICT"


def neversink_filename(strict: str, style: str = "Default") -> str:
    if style == "Default":
        return f"{NS_PREFIX} - {strict}.filter"
    return f"{NS_PREFIX} - {strict} ({style.lower()}) .filter"


def download_neversink(dest_dir: str, timeout: int = 60) -> list[str]:
    """Fetch NeverSink's latest filters for the game in use from GitHub and save every strictness/style.
    Returns the saved file names."""
    req = urllib.request.Request(REPO_ZIP, headers={"User-Agent": "ExileAdvisor/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    saved = []
    os.makedirs(dest_dir, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        # GitHub writes the commit id into the zip comment: remember it to spot new releases later
        try:
            sha = z.comment.decode("ascii", "ignore").strip()[:40]
            if sha:
                with open(os.path.join(dest_dir, "NeverSink-version.txt"), "w") as f:
                    f.write(sha)
        except OSError:
            pass
        for name in z.namelist():
            base = name.rsplit("/", 1)[-1]
            if is_neversink_file(base):
                with open(os.path.join(dest_dir, base), "wb") as f:
                    f.write(z.read(name))
                saved.append(base)
            elif base == "LICENSE" and name.count("/") == 1:
                with open(os.path.join(dest_dir, "NeverSink-LICENSE.txt"), "wb") as f:
                    f.write(z.read(name))
    return saved



def latest_neversink_sha(timeout: int = 15) -> str:
    """Id of NeverSink's newest commit on GitHub ('' if offline). Only talks to GitHub, never to GGG."""
    import json
    req = urllib.request.Request(REPO_API, headers={"User-Agent": "ExileAdvisor", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return (json.loads(r.read().decode()) or [{}])[0].get("sha", "")


def installed_neversink_sha(folder: str) -> str:
    try:
        with open(os.path.join(folder, "NeverSink-version.txt")) as f:
            return f.read().strip()
    except OSError:
        return ""


def find_neversink(folder: str, strict: str, style: str) -> str:
    p = os.path.join(folder, neversink_filename(strict, style))
    if os.path.isfile(p):
        return p
    p = os.path.join(folder, neversink_filename(strict, "Default"))
    return p if os.path.isfile(p) else ""


def _rgb(c):
    return " ".join(str(x) for x in c)


def _style(tier, theme, size, sound_on, sound_id=None, icon_size=None, shape="Star", temp=False):
    text, border, bg, beam, icon = THEMES.get(theme, THEMES["Exile Magenta"])[tier]
    out = [f"\tSetFontSize {size}", f"\tSetTextColor {_rgb(text)} 255", f"\tSetBorderColor {_rgb(border)} 255",
           f"\tSetBackgroundColor {_rgb(bg)}"]
    if beam:
        out.append(f"\tPlayEffect {beam}{' Temp' if temp else ''}")
    if icon_size is not None:
        out.append(f"\tMinimapIcon {icon_size} {icon} {shape}")
    if sound_on and sound_id:
        out.append(f"\tPlayAlertSound {sound_id} 300")
    return out


_DEF_COND = {"Armour": "BaseArmour", "Evasion Rating": "BaseEvasion", "Energy Shield": "BaseEnergyShield"}
ARMOUR_SLOT_CLASSES = ["Body Armours", "Boots", "Gloves", "Helmets"]
# Only class names the game's filter system is known to accept (as used by NeverSink's current filter).
FILTER_WEAPON_CLASSES_POE2 = {"Bows", "Crossbows", "One Hand Maces", "Quarterstaves", "Sceptres", "Spears", "Staves",
                              "Talismans", "Two Hand Maces", "Wands"}
FILTER_OFFHAND_CLASSES_POE2 = {"Quivers", "Shields", "Bucklers", "Foci"}
FILTER_WEAPON_CLASSES_POE1 = {"Bows", "Claws", "Daggers", "Rune Daggers", "One Hand Axes", "One Hand Maces",
                              "One Hand Swords", "Thrusting One Hand Swords", "Sceptres", "Staves", "Warstaves",
                              "Two Hand Axes", "Two Hand Maces", "Two Hand Swords", "Wands"}
FILTER_OFFHAND_CLASSES_POE1 = {"Quivers", "Shields"}
FILTER_WEAPON_CLASSES = set(FILTER_WEAPON_CLASSES_POE2)
FILTER_OFFHAND_CLASSES = set(FILTER_OFFHAND_CLASSES_POE2)


def my_defence_types(build) -> list[str]:
    """Which of Armour / Evasion / Energy Shield your worn armour pieces have."""
    found = []
    for it in build.slots.values():
        if it.item_class in ARMOUR_SLOT_CLASSES:
            for prop in _DEF_COND:
                if prop in it.props and prop not in found:
                    found.append(prop)
    return found


def plan_rules(wants: dict, theme="Exile Magenta", sounds=True) -> list:
    """Rules that make what your Build Plan is waiting for stand out: the uniques its guide wears (by base
    type: filters can't match a unique's name), rares on the guide's bases, and uncut gems of the level its
    next skills need. PoE2 only. Uncut gems: their ItemLevel is the gem level."""
    if not wants or GAME != "poe2":
        return []
    q = lambda xs: " ".join(f'"{x}"' for x in xs)  # noqa: E731
    out = []
    if wants.get("uniques"):
        out += ["# PLAN: uniques your guide wears (same base type; check the name when it drops)", "Show",
                "\tRarity Unique", f"\tBaseType {q(wants['uniques'])}"]
        out += _style(0, theme, 45, sounds, 1, 0, "Star") + [""]
    if wants.get("bases"):
        out += ["# PLAN: rares on the bases your guide uses", "Show", "\tRarity Rare",
                f"\tBaseType {q(wants['bases'])}"]
        out += _style(1, theme, 42, sounds, 2, 1, "Diamond", temp=True) + [""]
    for kind, lvl in sorted((wants.get("gems") or {}).items()):
        if kind not in ("skill", "spirit") or int(lvl) <= {"skill": 1, "spirit": 4}[kind]:
            continue                  # the lowest level drops everywhere; the base filter already shows those
        name = "Uncut Skill Gem" if kind == "skill" else "Uncut Spirit Gem"
        out += [f"# PLAN: {name}s of level {lvl}+ (your plan's next skill needs one)", "Show",
                f'\tBaseType "{name}"', f"\tItemLevel >= {int(lvl)}"]
        out += _style(1, theme, 42, sounds, 2, 1, "Triangle", temp=True) + [""]
    return out


def build_rules(build, profile: dict, theme="Exile Magenta", sounds=True, hide_offbuild=True,
                use_unid_tier=True, plan_wants=None) -> str:
    q = lambda xs: " ".join(f'"{x}"' for x in xs)  # noqa: E731
    if GAME == "poe1":
        use_unid_tier = False         # UnidentifiedItemTier is PoE2-only: PoE1 would refuse the whole filter
    bases = sorted({eng._TIER_PREFIX.sub("", it.base).strip() for s, it in build.slots.items()
                    if it.base and (it.rarity or "").lower() in ("rare", "normal")
                    and not s.startswith(("Flask", "Charm"))})
    weapon = build.slots.get("Weapon 1")
    wclass = weapon.item_class if weapon else ""
    offhand = build.slots.get("Weapon 2")
    oclass = offhand.item_class if offhand else ""
    deftypes = my_defence_types(build)
    out = ["#" + "=" * 76,
           f"# EXILE ADVISOR build rules: {build.name}",
           f"# {profile.get('style', '')} | {profile.get('element', '')} | defence: {', '.join(deftypes) or '?'}",
           f"# Theme: {theme}. These sit above the base filter, so they win.",
           "#" + "=" * 76, ""]
    out += plan_rules(plan_wants, theme, sounds)

    # Tier 1: rares on your exact bases, high unidentified tier
    if bases and use_unid_tier:
        out += ["# T1 CHASE: top-tier rares on the exact bases you wear", "Show", "\tRarity Rare",
                f"\tBaseType {q(bases)}", "\tUnidentifiedItemTier >= 4"]
        out += _style(0, theme, 45, sounds, 1, 0, "Star") + [""]
    # Tier 2: any rare of your weapon type(s)
    wcl = [c for c in (wclass, oclass) if c in FILTER_WEAPON_CLASSES | FILTER_OFFHAND_CLASSES]
    if wcl:
        out += [f"# T2 YOUR WEAPON TYPE: every rare {' / '.join(wcl)}", "Show", "\tRarity Rare",
                f"\tClass == {q(wcl)}"]
        out += _style(1, theme, 42, sounds, 2, 1, "Diamond", temp=True) + [""]
    # Tier 2b: rares on your exact bases (any tier)
    if bases:
        out += ["# T2 YOUR BASES: rares on the exact bases you wear", "Show", "\tRarity Rare", f"\tBaseType {q(bases)}"]
        out += _style(1, theme, 42, sounds, 2, 1, "Diamond", temp=True) + [""]
    # Tier 3: rare armour pieces with your defence type(s)
    for prop in deftypes:
        cond = _DEF_COND[prop]
        out += [f"# T3 YOUR DEFENCE TYPE: rare armour with {prop}", "Show", "\tRarity Rare",
                f"\tClass == {q(ARMOUR_SLOT_CLASSES)}", f"\t{cond} > 0"]
        out += _style(2, theme, 40, False, None, 2, "Circle", temp=True) + [""]
    # Tier 3: jewellery always matters (life + resistances live here)
    out += ["# T3 JEWELLERY: rare rings, amulets and belts", "Show", "\tRarity Rare",
            '\tClass == "Rings" "Amulets" "Belts"']
    out += _style(2, theme, 40, False, None, 2, "Circle", temp=True) + [""]

    # Optional hiding: white/blue gear your build can't use. Rares and uniques are never hidden.
    if hide_offbuild:
        all_weapons = sorted(FILTER_WEAPON_CLASSES - set(wcl))
        if wclass in FILTER_WEAPON_CLASSES:
            out += ["# HIDE: white/blue weapons of other types (rares and uniques still show)", "Hide",
                    "\tRarity Normal Magic", f"\tClass == {q(all_weapons)}", ""]
        if deftypes and len(deftypes) < 3:
            conds = [f"\t{_DEF_COND[p]} 0" for p in deftypes]
            out += ["# HIDE: white/blue armour with none of your defence types", "Hide", "\tRarity Normal Magic",
                    f"\tClass == {q(ARMOUR_SLOT_CLASSES)}"] + conds + [""]
    # Tier 4: white/blue on your exact bases (vendor / crafting fodder)
    if bases:
        out += ["# T4 crafting bases: white/blue items on your exact bases", "Show", "\tRarity Normal Magic",
                f"\tBaseType {q(bases)}"]
        out += _style(3, theme, 34, False) + [""]
    return "\n".join(out) + "\n"


def write_filter(out_path: str, build, profile: dict, base_text: str, base_name: str, **opts) -> str:
    header = (f"# Base filter: {base_name or 'none'}\n"
              + ("# NeverSink's filter is MIT licensed: github.com/NeverSinkDev/NeverSink-Filter\n" if GAME == "poe1" else
                 "# NeverSink's PoE2 filter is MIT licensed: github.com/NeverSinkDev/NeverSink-Filter-for-PoE2\n"))
    text = header + build_rules(build, profile, **opts) + "\n" + (base_text or "")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    return out_path


def validate(text: str) -> list[str]:
    """Light syntax check: every non-comment line inside a block must be a known keyword."""
    known = {"Show", "Hide", "Minimal", "Continue", "Rarity", "Class", "BaseType", "ItemLevel", "AreaLevel", "DropLevel",
             "Quality", "Sockets", "StackSize", "GemLevel", "Width", "Height", "Corrupted", "Mirrored",
             "Identified", "UnidentifiedItemTier", "BaseArmour", "BaseEvasion", "BaseEnergyShield", "WaystoneTier",
             "HasExplicitMod", "AnyEnchantment", "TwiceCorrupted", "IsVaalUnique", "HasVaalUniqueMod", "AlwaysShow",
             "SetFontSize", "SetTextColor", "SetBorderColor", "SetBackgroundColor", "PlayEffect", "MinimapIcon",
             "PlayAlertSound", "PlayAlertSoundPositional", "CustomAlertSound", "CustomAlertSoundOptional",
             "DisableDropSound", "EnableDropSound", "DisableDropSoundIfAlertSound", "EnableDropSoundIfAlertSound",
             "BaseDefencePercentile", "HasImplicitMod", "Scourged", "Fractured", "Synthesised", "SocketGroup",
             "LinkedSockets", "ItemClass", "Replica", "Foulborn", "Desecrated", "Sanctified", "Enchanted"}
    errs = []
    for i, line in enumerate(text.splitlines(), 1):
        ln = line.split("#", 1)[0].strip()
        if not ln:
            continue
        word = ln.split()[0]
        if word not in known:
            errs.append(f"line {i}: {ln[:60]}")
    return errs
