"""Build assets/craft/poe2_craft.json: the data behind Crafting & Selling.

Sources (both MIT):
  RePoE PoE2 export (the game's own files):   git clone --depth 1 https://github.com/repoe-fork/poe2 repoe2
  Exiled Exchange 2 (trade site stat ids):     https://github.com/Kvan7/Exiled-Exchange-2  (renderer/public/data/en)

    py tools/build_craft_data.py repoe2/data ee2/renderer/public/data/en

Keeps, for every base item: its class, drop level and tags; and for every mod that can roll on gear: its
prefix/suffix side, family, text with value ranges, the item level it needs, which item tags it can roll
on, and the trade site's id for each of its stats (so a price check can search for the same mods).
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "assets", "craft", "poe2_craft.json")
GEAR_CLASSES = {
    "Body Armour", "Helmet", "Gloves", "Boots", "Shield", "Buckler", "Focus", "Ring", "Amulet", "Belt", "Quiver",
    "Bow", "Crossbow", "Wand", "Staff", "Warstaff", "Sceptre", "Spear", "Flail", "Talisman", "Claw", "Dagger",
    "One Hand Mace", "Two Hand Mace", "One Hand Sword", "Two Hand Sword", "One Hand Axe", "Two Hand Axe",
    "TowerShield", "Targe", "CrestShield", "TrapTool"}


def clean(text):
    """Game markup to plain text: '[Resistances|Fire Resistance]' -> 'Fire Resistance'."""
    text = re.sub(r"\[([^\]|]+)\|([^\]]+)\]", r"\2", text or "")
    return re.sub(r"\[([^\]]+)\]", r"\1", text)


def main(repoe, ee2):
    bases_in = json.load(open(os.path.join(repoe, "base_items.json"), encoding="utf-8"))
    mods_in = json.load(open(os.path.join(repoe, "mods.json"), encoding="utf-8"))
    # Exiled Exchange 2: game stat id -> trade site "explicit.stat_..." id
    trade = {}
    with open(os.path.join(ee2, "stats.ndjson"), encoding="utf-8") as f:
        for line in f:
            try:
                s = json.loads(line)
            except ValueError:
                continue
            ids = ((s.get("trade") or {}).get("ids") or {}).get("explicit")
            if s.get("id") and ids:
                trade.setdefault(s["id"], ids[0])
    bases = {}
    for b in bases_in.values():
        if b.get("release_state") != "released" or b.get("domain") != "item":
            continue
        if b.get("item_class") not in GEAR_CLASSES or not b.get("name"):
            continue
        bases[b["name"]] = {"class": b["item_class"], "drop": b.get("drop_level", 1), "tags": b.get("tags", [])}
    mods = []
    for mid, m in mods_in.items():
        if m.get("domain") != "item" or m.get("generation_type") not in ("prefix", "suffix"):
            continue
        if m.get("is_essence_only") or not m.get("text"):
            continue
        spawn = [[w["tag"], w["weight"]] for w in m.get("spawn_weights") or []]
        if not any(w > 0 for _, w in spawn):
            continue
        stats = [{"id": s["id"], "min": s["min"], "max": s["max"], "trade": trade.get(s["id"], "")}
                 for s in m.get("stats") or []]
        mods.append({"id": mid, "name": m.get("name", ""), "side": m["generation_type"], "type": m.get("type", ""),
                     "group": (m.get("groups") or [""])[0], "text": clean(m["text"]), "ilvl": m.get("required_level", 1),
                     "spawn": spawn, "stats": stats, "tags": m.get("implicit_tags") or []})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    version = ""
    try:
        version = open(os.path.join(repoe, "..", "version.txt"), encoding="utf-8").read().strip()
    except OSError:
        pass
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"game": "poe2", "version": version, "bases": bases, "mods": mods}, f,
                  ensure_ascii=False, separators=(",", ":"))
    with_trade = sum(1 for m in mods if all(s["trade"] for s in m["stats"]))
    print(f"{OUT}: {len(bases)} bases, {len(mods)} mods ({with_trade} with trade ids)")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
