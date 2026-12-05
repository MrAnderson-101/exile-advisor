"""Build assets/i18n/*.json: what lets Exile Advisor read items copied from non-English game clients.

Exile Advisor's engine understands English item text. For other client languages it first converts the
copied text to English, line by line, using these tables:
  - stat lines (each translated wording mapped to the English wording, numbers kept)
  - base item and unique names, and the item-text labels ("Rarity:", "Requires:", ...)

Sources (both open; credited in THIRD_PARTY_NOTICES.md):
  - Exiled Exchange 2 (MIT): renderer/public/data/<lang>/{stats.ndjson, items.ndjson, client_strings.js}
    https://github.com/Kvan7/Exiled-Exchange-2
  - RePoE PoE2 export: data/base_items.json and data/item_classes.json (English base -> item class)
    https://github.com/repoe-fork/poe2

Usage (after a game patch, refresh the data and re-run):
  git clone --depth 1 https://github.com/Kvan7/Exiled-Exchange-2 ee2
  git clone --depth 1 https://github.com/repoe-fork/poe2 repoe2
  py tools/build_translations.py ee2/renderer/public/data repoe2/data
"""
import json
import os
import re
import sys

LANGS = {"ru": "Russian", "de": "German", "pt": "Portuguese", "es": "Spanish",
         "ja": "Japanese", "ko": "Korean", "cmn-Hant": "Traditional Chinese"}
# labels that start a line ("Armour: 120"), mapped by key from client_strings
LABEL_KEYS = ["ITEM_CLASS", "RARITY", "ITEM_LEVEL", "GEM_LEVEL", "STACK_SIZE", "SOCKETS", "QUALITY",
              "PHYSICAL_DAMAGE", "ELEMENTAL_DAMAGE", "LIGHTNING_DAMAGE", "COLD_DAMAGE", "FIRE_DAMAGE",
              "CRIT_CHANCE", "ATTACK_SPEED", "ARMOUR", "EVASION", "ENERGY_SHIELD", "RUNIC_WARD",
              "BLOCK_CHANCE", "CHARM_SLOTS", "BASE_SPIRIT", "RELOAD_SPEED", "GRANTS_SKILL", "AREA_LEVEL",
              "WAYSTONE_TIER", "MAP_TIER", "REQUIRES"]
# whole lines ("Corrupted") and rarity values
WORD_KEYS = ["CORRUPTED", "DOUBLE_CORRUPTED", "MIRRORED", "UNMODIFIABLE", "SANCTIFIED", "FRACTURED_ITEM",
             "REQUIREMENTS", "RARITY_NORMAL", "RARITY_MAGIC", "RARITY_RARE", "RARITY_UNIQUE", "RARITY_GEM",
             "RARITY_CURRENCY", "RARITY_QUEST"]
ADV_KEYS = ["PREFIX_MODIFIER", "SUFFIX_MODIFIER", "IMPLICIT_MODIFIER", "UNIQUE_MODIFIER"]


def client_strings(path):
    """KEY: 'text' and KEY: /regex/ entries from a client_strings.js file."""
    out = {}
    for line in open(path, encoding="utf-8"):
        m = re.match(r"\s*([A-Z0-9_]+): '((?:[^'\\]|\\.)*)',?\s*$", line)
        if m:
            out[m.group(1)] = m.group(2).replace("\\'", "'")
            continue
        m = re.match(r"\s*([A-Z0-9_]+): /(.*)/([a-z]*),?\s*$", line)
        if m:
            out[m.group(1)] = re.sub(r"\(\?<([a-zA-Z_]+)>", r"(?P<\1>", m.group(2))   # JS -> Python groups
    return out


def ndjson(path):
    return [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]


def stat_pairs(en_stats, lo_stats):
    """[local wording, English wording] for every stat matcher, paired by stat and matcher kind."""
    by_ref = {s["ref"]: s for s in en_stats}
    pairs, seen = [], set()
    for s in lo_stats:
        e = by_ref.get(s["ref"])
        if not e:
            continue
        em, lm = e["matchers"], s["matchers"]
        parallel = len(em) == len(lm) and all(
            a.get("value") == b.get("value") and a.get("negate") == b.get("negate") for a, b in zip(em, lm))
        for i, m in enumerate(lm):
            if parallel:
                target = em[i]
            else:   # pair by kind (same fixed value and sign), else the stat's plain wording
                target = next((x for x in em if x.get("value") == m.get("value") and x.get("negate") == m.get("negate")
                               and not x.get("advanced")), None) or next((x for x in em if not x.get("negate")), em[0])
            loc, eng = m["string"], target["string"]
            if loc.count("#") != eng.count("#") or loc in seen:
                continue
            seen.add(loc)
            # English words some values specially ("an additional Arrow" for 1); keep those for one-number lines
            fixed = {str(x["value"]): x["string"] for x in em if "value" in x and "#" not in x["string"]
                     and x.get("negate") == m.get("negate")} if loc.count("#") == 1 else {}
            pairs.append([loc, eng, fixed] if fixed else [loc, eng])
    return pairs


def names(en_items, lo_items, namespaces=("ITEM", "UNIQUE")):
    out = {}
    for it in lo_items:
        if it.get("namespace") in namespaces and it.get("refName") and it.get("name") and it["name"] != it["refName"]:
            out.setdefault(it["name"], it["refName"])
    return out


def main(ee2_data, repoe_data, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    en_cs = client_strings(os.path.join(ee2_data, "en", "client_strings.js"))
    en_stats = ndjson(os.path.join(ee2_data, "en", "stats.ndjson"))
    en_items = ndjson(os.path.join(ee2_data, "en", "items.ndjson"))

    # English base name -> English item class ("Recurve Bow" -> "Bows"), for every language
    classes = json.load(open(os.path.join(repoe_data, "item_classes.json"), encoding="utf-8"))
    bases = json.load(open(os.path.join(repoe_data, "base_items.json"), encoding="utf-8"))
    base_class = {}
    for b in bases.values():
        cname = (classes.get(b.get("item_class")) or {}).get("name")
        if b.get("name") and cname and b.get("release_state") != "unreleased":
            base_class.setdefault(b["name"], cname)
    json.dump(base_class, open(os.path.join(out_dir, "base_classes.json"), "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"), sort_keys=True)

    for lang, label in LANGS.items():
        d = os.path.join(ee2_data, lang)
        cs = client_strings(os.path.join(d, "client_strings.js"))
        lo_items = ndjson(os.path.join(d, "items.ndjson"))
        table = {
            "language": label,
            "item_class_label": cs.get("ITEM_CLASS", ""),
            "labels": sorted(([cs[k], en_cs[k]] for k in LABEL_KEYS if cs.get(k) and en_cs.get(k)),
                             key=lambda p: -len(p[0])),
            "words": {cs[k]: en_cs[k] for k in WORD_KEYS if cs.get(k) and en_cs.get(k)},
            "advanced": {cs[k]: en_cs[k] for k in ADV_KEYS if cs.get(k) and en_cs.get(k)},
            "requires": cs.get("REQUIRES_LINE", ""),
            "stats": stat_pairs(en_stats, ndjson(os.path.join(d, "stats.ndjson"))),
            "names": names(en_items, lo_items),
        }
        path = os.path.join(out_dir, f"{lang}.json")
        json.dump(table, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print(f"{lang:9} {label:20} {len(table['stats']):5} stat lines  {len(table['names']):5} names  "
              f"{os.path.getsize(path) // 1024} KB")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    main(sys.argv[1], sys.argv[2], os.path.join(here, "assets", "i18n"))
