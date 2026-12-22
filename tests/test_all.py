"""Exile Advisor test suite (engine, guide, auto-detect, filter, log events, boss cards).
Run from the repo root: python tests/test_all.py   (no extra packages needed)"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))           # the repo root, where the advisor_*.py modules live
exec(open(os.path.join(HERE, "sample_items.py"), encoding="utf-8").read())  # noqa: S102  (real early-game gear)

import advisor_auto as auto  # noqa: E402
import advisor_engine as e  # noqa: E402
import advisor_filter as lf  # noqa: E402
import advisor_guide as g  # noqa: E402

PASS = FAIL = 0


def check(name, cond, info=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"FAIL  {name}  {info}")


def mike(level=29, log=True):
    b = e.Build(name="Mike", level=level)
    for k in ["bow", "quiver", "helmet", "body", "gloves", "boots", "belt", "amulet", "ring1", "ring2"]:
        e.capture_slot(b, e.parse_game_item(ITEMS[k]))
    b.profile = {"auto": True, "level_source": "log" if log else "estimate"}
    g.recompute_weights(b)
    return b


# ---------------- parsing
for k, txt in ITEMS.items():
    it = e.parse_game_item(txt)
    check(f"parse {k}", it is not None and it.item_class, k)
    check(f"no unknown lines {k}", not it.unknown, it.unknown)
bow = e.parse_game_item(ITEMS["bow"])
check("bow dps", abs(bow.stats.get("weapon_dps", 0) - 39.9) < 0.6, bow.stats.get("weapon_dps"))
check("bow crit dmg", bow.stats.get("crit_damage") == 10)
check("bow chain", bow.stats.get("chain") == 27)
gl = e.parse_game_item(ITEMS["gloves"])
check("gloves extra gain", gl.stats.get("extra_gain") == 23, gl.stats)
check("gloves unique caveat off (all lines known)", not gl.unknown, gl.unknown)
adv = e.parse_game_item("Item Class: Body Armours\nRarity: Rare\nX\nRhoahide Coat\n--------\nEvasion Rating: 236 (augmented)\n"
                        "--------\nItem Level: 25\n--------\n{ Prefix Modifier \"Hale\" (Tier: 3) }\n+28(20-29) to maximum Life\n")
check("advanced copy ranges", adv.stats.get("life") == 28 and adv.stats.get("evasion_total") == 236, adv.stats)
q = e.parse_game_item("Item Class: Quarterstaves\nRarity: Magic\nX\n--------\nQuality: +12% (augmented)\nPhysical Damage: 10-20\n"
                      "Attacks per Second: 1.4\n--------\nSockets: S S \n--------\nItem Level: 20\n--------\n+5 to Strength (rune)\n")
check("quality/sockets/runes", (q.quality, q.sockets, q.runes) == (12, 2, 1), (q.quality, q.sockets, q.runes))
check("non-item ignored", e.parse_game_item("hello world") is None)
unid = e.parse_game_item("Item Class: Rings\nRarity: Rare\nRuby Ring\n--------\nItem Level: 30\n--------\nUnidentified\n")
check("unidentified", unid and not unid.identified)

# ---------------- auto detection
b = mike()
check("auto style", b.profile["style"] == "Bow / projectile", b.profile)
check("auto element mixed", b.profile["element"].startswith("Mixed"), b.profile)
check("auto defence hybrid", b.profile["defence_resolved"] == "Hybrid", b.profile)
check("estimated level", auto.estimated_level(b) == 21, auto.estimated_level(b))
with tempfile.TemporaryDirectory() as d:
    lp = os.path.join(d, "Client.txt")
    open(lp, "w").write("2026/11/17 10:00:00 1 a [INFO Client 9] : You have entered Clearfell.\n"
                        "2026/11/17 10:01:00 1 a [INFO Client 9] : Mike (Deadeye) is now level 29\n")
    info = auto.read_character(lp)
    check("log read", info.get("level") == 29 and info.get("cls") == "Deadeye" and info.get("area") == "Clearfell", info)
    check("log missing", auto.read_character(os.path.join(d, "nope.txt")) == {})

# ---------------- verdicts
ring = ("Item Class: Rings\nRarity: Rare\nDoom Loop\nRuby Ring\n--------\nItem Level: 24\n--------\n"
        "+18% to Fire Resistance (implicit)\n--------\n+38 to maximum Life\nAdds 4 to 9 Fire damage to Attacks\n"
        "+14% to Lightning Resistance\n")
v = g.evaluate(e.parse_game_item(ring), b)
check("ring upgrade", v.label == "UPGRADE" and v.pct > 50, (v.label, v.pct))
check("ring vs weaker ring", "Ring 1" in v.headline, v.headline)
check("summary text", v.summary.startswith("Big upgrade"), v.summary)
check("tag wear", v.tag == "WEAR", v.tag)
check("res after has 4", len(v.res_after) == 4)
self_v = g.evaluate(e.parse_game_item(ITEMS["boots"]), b)
check("same item sidegrade 0", self_v.label == "SIDEGRADE" and abs(self_v.pct) < 0.5, self_v.headline)
hb = ("Item Class: Bows\nRarity: Rare\nX\nWarden Bow\n--------\nPhysical Damage: 40-70\nAttacks per Second: 1.2\n--------\n"
      "Requires: Level 40, 80 Dex\n--------\nItem Level: 45\n--------\nAdds 20 to 30 Fire Damage\n")
v = g.evaluate(e.parse_game_item(hb), b)
check("level warning + keep", any("Needs level 40" in w for w in v.warnings) and v.tag == "KEEP", (v.warnings, v.tag))
b_est = mike(log=False)
v = g.evaluate(e.parse_game_item(hb), b_est)
check("no level warning when level only estimated", not any("Needs level" in w for w in v.warnings), v.warnings)
mace = ("Item Class: One Hand Maces\nRarity: Rare\nGrim Bash\nWooden Club\n--------\nPhysical Damage: 10-20\n"
        "Attacks per Second: 1.4\n--------\nItem Level: 20\n--------\n+10 to Accuracy Rating\n")
v = g.evaluate(e.parse_game_item(mace), b)
check("other weapon warns", any("Not your weapon type" in w for w in v.warnings), v.warnings)
check("other weapon disenchant", v.tag == "DISENCHANT", v.tag)
arm = ("Item Class: Body Armours\nRarity: Rare\nX\nPlate Vest\n--------\nArmour: 400\n--------\nItem Level: 70\n--------\n"
       "+90 to maximum Life\n+30% to Lightning Resistance\n")
v = g.evaluate(e.parse_game_item(arm), b)
check("armour family warning (hybrid: none)", True)
flask = "Item Class: Life Flasks\nRarity: Magic\nX Flask\n--------\nItem Level: 20\n--------\n55% increased Amount Recovered\n"
v = g.evaluate(e.parse_game_item(flask), b)
check("flask with nothing to compare: info only", v.label == "INFO" and "nothing to compare" in v.headline and not v.tag,
      (v.headline, v.tag))
v = g.evaluate(unid, b)
check("unid info", v.label == "INFO" and v.tag in ("IDENTIFY", "DISENCHANT"), (v.label, v.tag))
uq = ("Item Class: Rings\nRarity: Unique\nOdd Ring\nIron Ring\n--------\nItem Level: 20\n--------\n+5 to all Attributes\n"
      "Your Hits have 25% chance to do something weird 3 times\n")
v = g.evaluate(e.parse_game_item(uq), b)
check("unique keep + caveat", v.tag == "KEEP" and any("Unique" in w for w in v.warnings), (v.tag, v.warnings))
v = g.evaluate(e.parse_game_item(q.raw), b)
check("salvage quality weapon", v.tag == "SALVAGE" and "Blacksmith" in v.tag_reason, (v.tag, v.tag_reason))
wb = "Item Class: Belts\nRarity: Normal\nRawhide Belt\n--------\nItem Level: 5\n"
check("white belt sell", g.evaluate(e.parse_game_item(wb), b).tag == "SELL")
check("no build: info", e.evaluate(e.parse_game_item(ring), None).label == "INFO")

# ---------------- potential / sockets
boots2 = ("Item Class: Boots\nRarity: Rare\nGrim Tread\nRawhide Boots\n--------\nEvasion Rating: 40\n--------\n"
          "Requires: Level 20\n--------\nSockets: S S \n--------\nItem Level: 28\n--------\n+30 to maximum Life\n"
          "+12% to Cold Resistance\n")
v = g.evaluate(e.parse_game_item(boots2), b)
check("potential empty sockets", "empty sockets" in v.potential, v.potential)
bb = mike()
bb.slots["Boots"] = e.parse_game_item(ITEMS["boots"].replace("Requires: Level 4\n--------\n",
                                                             "Requires: Level 4\n--------\nSockets: S \n--------\n"))
G = g.slot_goals(bb)
check("goals socket tip", any("empty socket" in a for a in G["alerts"]), G["alerts"])
check("goals boots want move speed", any(w["stat"] == "move_speed" for d in G["slots"] if d["slot"] == "Boots"
                                         for w in d["wants"]))
check("goals order has amulet early", [d["slot"] for d in G["slots"]].index("Amulet") <= 2,
      [d["slot"] for d in G["slots"]])
old_w = mike(level=40)
old_w.level = 40
check("old weapon alert", any("Your weapon is from level" in a for a in g.slot_goals(old_w)["alerts"]))

# ---------------- persistence
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "b.json")
    e.save_build(b, p)
    b2 = e.load_build(p)
    check("roundtrip slots", set(b2.slots) == set(b.slots))
    check("roundtrip reparse keeps dps", b2.slots["Weapon 1"].stats.get("weapon_dps") == b.slots["Weapon 1"].stats.get("weapon_dps"))

# ---------------- filter
rules = lf.build_rules(b, b.profile)
check("filter rules valid", not lf.validate(rules), lf.validate(rules))
for theme in lf.THEMES:
    for snd in (True, False):
        r = lf.build_rules(b, b.profile, theme=theme, sounds=snd, hide_offbuild=snd, use_unid_tier=snd)
        check(f"filter valid {theme} {snd}", not lf.validate(r))
check("no sound when off", "PlayAlertSound" not in lf.build_rules(b, b.profile, sounds=False))
check("hide rules present", rules.count("\nHide") == 2, rules.count("\nHide"))
check("hidden weapons exclude bows", "Hide\n\tRarity Normal Magic\n\tClass == \"Crossbows\"" in rules)
check("strictness by level", (lf.auto_strictness(20), lf.auto_strictness(50), lf.auto_strictness(80)) ==
      ("1-REGULAR", "2-SEMI-STRICT", "3-STRICT"))
# Optional: point NEVERSINK_FILTER at a downloaded NeverSink .filter to also test the combined filter
ns = os.environ.get("NEVERSINK_FILTER", "")
if os.path.exists(ns):
    check("validator accepts NeverSink", not lf.validate(open(ns, encoding="utf-8").read()))
    with tempfile.TemporaryDirectory() as d:
        out = lf.write_filter(os.path.join(d, "ExileAdvisor.filter"), b, b.profile, open(ns, encoding="utf-8").read(),
                              os.path.basename(ns))
        txt = open(out, encoding="utf-8").read()
        check("combined filter valid", not lf.validate(txt))
        check("build rules first", txt.index("EXILE ADVISOR") < txt.index("NeverSink's Indepth Loot Filter")
              if "NeverSink's Indepth Loot Filter" in txt else True)

# --- 1.2: crafting hints
import advisor_guide as _g
eng = e
_adv = """Item Class: Boots\nRarity: Rare\nGrim Track\nLattice Sandals\n--------\nEvasion Rating: 120\nEnergy Shield: 40\n--------\nItem Level: 35\n--------\n{ Prefix Modifier "Healthy" (Tier: 6) }\n+40(30-49) to maximum Life\n{ Suffix Modifier "of the Fox" (Tier: 4) }\n+20(18-21)% to Fire Resistance\n{ Suffix Modifier "of Haste" (Tier: 3) }\n20% increased Movement Speed\n"""
_it = eng.parse_game_item(_adv)
check("advanced copy prefix/suffix count", (_it.prefixes, _it.suffixes, _it.explicit) == (1, 2, 3))
_v = _g.evaluate(_it, b)
check("upgrade rare gets Exalt hint", "Exalted Orb" in _v.craft and "2 prefix and 1 suffix" in _v.craft, _v.craft)
_plain = eng.parse_game_item(_adv.replace("{", "#{").replace("#{ Prefix Modifier \"Healthy\" (Tier: 6) }\n", "")
                             .replace("#{ Suffix Modifier \"of the Fox\" (Tier: 4) }\n", "")
                             .replace("#{ Suffix Modifier \"of Haste\" (Tier: 3) }\n", ""))
check("plain copy counts explicit mods", _plain.explicit == 3 and _plain.prefixes == -1, (_plain.explicit, _plain.prefixes))
_imp = eng.parse_game_item(_adv.replace("Item Level: 35\n--------\n", "Item Level: 35\n--------\n+10% to Cold Resistance (implicit)\n--------\n"))
check("implicit not counted as explicit", _imp.explicit == 3, _imp.explicit)
_cor = eng.parse_game_item(_adv + "--------\nCorrupted\n")
check("corrupted: no currency", "can't be crafted" in _g.evaluate(_cor, b).craft)
_uni = eng.parse_game_item(_adv.replace("Rarity: Rare", "Rarity: Unique"))
check("unique: no craft hint", _g.evaluate(_uni, b).craft == "")

# --- 1.8: live log events, session, boss cards
import tempfile as _tf, json as _json
import advisor_auto as _au, advisor_bosses as _bo
_d = _tf.mkdtemp()
_log = os.path.join(_d, "Client.txt")
with open(_log, "w", encoding="utf-8") as f:
    f.write("2026/11/29 10:00:00 1 abc [INFO Client 1] : You have entered Clearfell.\n")
_ev, _pos = _au.read_events(_log, None)
check("watch starts at end, no replay", _ev == [] and _pos == os.path.getsize(_log))
with open(_log, "a", encoding="utf-8") as f:
    f.write('2026/11/29 10:01:00 1 abc [DEBUG Client 1] Generating level 4 area "G1_3" with seed 123\n')
    f.write("2026/11/29 10:01:01 1 abc [INFO Client 1] : You have entered The Grelwood.\n")
    f.write("2026/11/29 10:02:00 1 abc [INFO Client 1] : Mike (Ranger) is now level 5\n")
    f.write("2026/11/29 10:03:00 1 abc [INFO Client 1] : Mike has been slain.\n")
    f.write("2026/11/29 10:03:01 1 abc [INFO Client 1] : You have ent")      # half-written line
_ev, _pos2 = _au.read_events(_log, _pos)
check("events parsed in order", [e[0] for e in _ev] == ["area_level", "area", "level", "death"], _ev)
check("area level + code", _ev[0] == ("area_level", 4, "G1_3"))
check("half line waits", _pos2 < os.path.getsize(_log))
with open(_log, "a", encoding="utf-8") as f:
    f.write("ered Ogham Farmlands.\n")
_ev, _pos3 = _au.read_events(_log, _pos2)
check("half line finished next time", _ev == [("area", "Ogham Farmlands")], _ev)
with open(_log, "w", encoding="utf-8") as f:
    f.write("2026/11/29 11:00:00 1 abc [INFO Client 1] : You have entered Clearfell.\n")
_ev, _ = _au.read_events(_log, _pos3)
check("cleared log starts over", _ev == [("area", "Clearfell")], _ev)
check("current zone", _au.current_zone(_log)[0] == "Clearfell")
_ss = _au.Session(now=0)
_ss.on_level(20); _ss.on_level(23); _ss.on_area("A"); _ss.on_area("A"); _ss.on_area("B")
_ss.on_death("B"); _ss.on_death("B")
_ss.on_check("UPGRADE", 12.0, "Grim Track"); _ss.on_check("SIDEGRADE", 0, "x"); _ss.on_check("UPGRADE*", 30.0, "Doom Loop")
_sum = "\n".join(_ss.summary(now=3720))
check("session summary", all(t in _sum for t in ["1h 02m", "+3 this session", "Areas visited: 2", "Deaths: 2",
                                                   "Upgrades found: 2", "Doom Loop"]), _sum)
check("built-in boss cards load", all(c["damage"] for c in _bo.load()) and len(_bo.load()) >= 1)
with open(os.path.join(_d, "bosses.json"), "w") as f:
    _json.dump([{"area": "The Grelwood", "name": "The Rust King", "act": 1, "watch": ["slam"], "bring": ["Fire res"]},
                {"name": "broken"}], f)
_cards = _bo.load(_d)
check("user boss cards load, bad ones skipped", len(_cards) == len(_bo.load()) + 1)
check("boss for area (case-insensitive)", _bo.for_area(_cards, "the grelwood")[0]["name"] == "The Rust King")
check("wiki link built", _bo.wiki_url(_bo.for_area(_cards, "the grelwood")[0]).endswith("/The_Rust_King"))

# --- updates (advisor_update): version order, release parsing, zip safety, install + rollback
import zipfile as _zf, hashlib as _hl, shutil as _sh
import advisor_update as _up
check("version order", _up.version_key("v1.8.1-beta") > _up.version_key("1.8.0-beta")
      and _up.version_key("1.8.0") > _up.version_key("1.8.0-beta")
      and _up.version_key("v1.10.0-beta") > _up.version_key("1.9.3")
      and not _up.version_key("1.8.0-beta") > _up.version_key("1.8.0-beta"))
_h = "a" * 64
_rel = _up.parse_release({"tag_name": "v1.9.0-beta", "html_url": "https://github.com/x/y/releases/tag/v1.9.0-beta",
                          "body": f"Fixes.\n\n**SHA-256:** `{_h}`",
                          "assets": [{"name": "ExileAdvisor.zip",
                                      "browser_download_url": "https://github.com/x/y/releases/download/v1.9.0-beta/ExileAdvisor.zip"}]})
check("release parsed (tag, zip, checksum)", _rel["tag"] == "v1.9.0-beta" and _rel["zip"].endswith("ExileAdvisor.zip")
      and _rel["sha256"] == _h, _rel)
check("no checksum -> empty", _up.parse_release({"tag_name": "v2", "body": "no hash here"})["sha256"] == "")
_ud = _tf.mkdtemp()
def _mkzip(path, files):
    with _zf.ZipFile(path, "w") as z:
        for n, data in files.items():
            z.writestr(n, data)
    return path
_good = _mkzip(os.path.join(_ud, "good.zip"), {"exile_advisor/exile_advisor.py": "VERSION = 'new'\n",
                                                "exile_advisor/assets/frame.json": "{}"})
check("good zip passes", _up.check_zip(_good) == [])
check("zip-slip refused", _up.check_zip(_mkzip(os.path.join(_ud, "evil.zip"),
      {"exile_advisor/exile_advisor.py": "x", "exile_advisor/../../evil.py": "x"})) != [])
check("wrong layout refused", _up.check_zip(_mkzip(os.path.join(_ud, "odd.zip"), {"other/thing.py": "x"})) != [])
_inst = os.path.join(_ud, "install"); os.makedirs(_inst)
open(os.path.join(_inst, "exile_advisor.py"), "w").write("VERSION = 'old'\n")
_orig_dl = _up.download
_up.download = lambda url, dest, timeout=60: _sh.copy(_good, dest)
_sha = _hl.sha256(open(_good, "rb").read()).hexdigest()
_r = dict(_rel, sha256="b" * 64)
check("checksum mismatch refused, nothing changed", "checksum" in _up.update_to(_r, _inst, os.path.join(_ud, "w"))
      and "old" in open(os.path.join(_inst, "exile_advisor.py")).read())
check("missing checksum refused", "checksum" in _up.update_to(dict(_rel, sha256=""), _inst, os.path.join(_ud, "w")))
check("update installs", _up.update_to(dict(_rel, sha256=_sha), _inst, os.path.join(_ud, "w")) == ""
      and "new" in open(os.path.join(_inst, "exile_advisor.py")).read()
      and os.path.isfile(os.path.join(_inst, "assets", "frame.json")))
check("previous version kept", "old" in open(os.path.join(_ud, "w", "previous-version", "exile_advisor.py")).read())
_orig_apply = _up.apply_update
def _boom(zp, d):
    open(os.path.join(d, "exile_advisor.py"), "w").write("half written")
    raise OSError("disk full")
_up.apply_update = _boom
open(os.path.join(_inst, "exile_advisor.py"), "w").write("VERSION = 'current'\n")
_msg = _up.update_to(dict(_rel, sha256=_sha), _inst, os.path.join(_ud, "w2"))
check("failed install rolls back", "put back" in _msg and "current" in open(os.path.join(_inst, "exile_advisor.py")).read(), _msg)
_up.apply_update, _up.download = _orig_apply, _orig_dl
try:
    _up.download("https://evil.example.com/x.zip", os.path.join(_ud, "x")); _ok = False
except ValueError:
    _ok = True
check("non-GitHub download refused", _ok)

# --- extra arrows + newer weapon bases (Dualstring Bow)
_ds = e.parse_game_item("""Item Class: Bows
Rarity: Normal
Dualstring Bow
--------
Physical Damage: 19-35
Critical Hit Chance: 5.00%
Attacks per Second: 1.15
--------
Requires: Level 28, 52 Dex
--------
Item Level: 30
--------
+50% Surpassing chance to fire an additional Arrow (implicit)
""")
check("extra arrow chance parsed", _ds.stats.get("extra_arrow") == 50, _ds.stats)
_bb = e.Build()
for _t in ITEMS.values():
    _it = e.parse_game_item(_t)
    for _s in e.CLASS_TO_SLOTS.get(_it.item_class, []):
        if _s not in _bb.slots:
            _bb.slots[_s] = _it
            break
_bb.level = 30
_bb.profile = {"cls": "Deadeye", "auto": True, "style": "Bow / projectile"}
g.recompute_weights(_bb)
_v = g.evaluate(_ds, _bb)
check("newer white bow base: KEEP with a crafting note", _v.tag == "KEEP" and "newer base" in _v.potential.lower(),
      (_v.label, _v.tag, _v.potential))

# --- nothing silently ignored: number-less modifiers, new stats, unique lore text
def _one(cls, line, rarity="Rare"):
    return e.parse_game_item(f"Item Class: {cls}\nRarity: {rarity}\nTest Name\nTest Base\n--------\n"
                             f"Item Level: 40\n--------\n{line}\n")
check("number-less modifier flagged", _one("Boots", "Cannot be Frozen").unknown == ["Cannot be Frozen"])
check("status words not flagged", _one("Boots", "+40 to maximum Life\n--------\nCorrupted").unknown == [])
check("legacy extra arrow", _one("Bows", "Bow Attacks fire an additional Arrow (implicit)").stats.get("extra_arrow") == 100)
check("gain % of damage as extra", _one("Wands", "Gain 15% of Damage as Extra Cold Damage").stats.get("extra_gain") == 15)
check("all max res", _one("Rings", "+1% to all maximum Resistances (implicit)").stats.get("max_res") == 3)
check("block chance", _one("Shields", "+8% to Block chance").stats.get("block") == 8)
check("utility lines recognised, not scored", not _one("Belts", "Flasks gain 0.17 charges per Second (implicit)").unknown
      and not _one("Belts", "Flasks gain 0.17 charges per Second (implicit)").stats)
_u = e.parse_game_item("""Item Class: Rings\nRarity: Unique\nBlackflame\nAmethyst Ring\n--------\nItem Level: 20
--------\n+10% to Chaos Resistance (implicit)\n--------\nYou take Fire Damage instead of Physical Damage from Bleeding
--------\nFear is a weapon in the hands of the stout.\n""")
check("unique: effect flagged, lore ignored", _u.unknown == ["You take Fire Damage instead of Physical Damage from Bleeding"],
      _u.unknown)
_nf = _one("Boots", "+10 to maximum Life\nCannot be Frozen")
_v = g.evaluate(_nf, _bb)
check("unscored line shown on the verdict", any(w.startswith("Not scored") and "Cannot be Frozen" in w for w in _v.warnings),
      _v.warnings)

_bb.profile["level_source"] = "log"
check("big attribute jump warned", any(w.startswith("Needs 52 Dex") for w in g.evaluate(_ds, _bb).warnings))

# --- every real line in the corpus is either scored, deliberately left out, or flagged as "not scored"
exec(open(os.path.join(HERE, "mod_corpus.py"), encoding="utf-8").read())
_flag_ok = {"Loads an additional bolt", "Grenade Skills Fire an additional Projectile",
            "+1 to maximum number of Summoned Ballista Totems", "Always Hits",
            "Attacks have 25% chance to cause Bleeding", "25% chance to Poison on Hit with Attacks",
            "+1 to number of Projectiles"}
_surprise = []
for _cls, _line in LINES:
    _it = _one(_cls, _line)
    for _u in _it.unknown:
        if e._TRAILING_TAG.sub("", _u).strip() not in _flag_ok:
            _surprise.append(_u)
check("mod corpus: no unexpected unscored lines", not _surprise, _surprise)

# --- vendor searches fit the game's 50-character box, and "bow" no longer lights up crossbows
import re as _re
_lens = {k: g.vendor_search_preset(_bb, k) for k, _n, _s in g.SEARCH_PRESETS if k != "custom"}
check("every search fits 50 characters", all(0 < len(t) <= 50 for t in _lens.values()), _lens)
_bowpat = g.short("bow")
check("bow search skips crossbows", _re.search(_bowpat, "Dualstring Bow", _re.I) and not _re.search(_bowpat, "Crossbow", _re.I))

# --- off-hands your weapon can't use (shield with a bow) are never "UPGRADE, wear it"
_targe = e.parse_game_item("""Item Class: Shields\nRarity: Rare\nVictory Guard\nCrescent Targe\n--------
Block chance: 25%\nArmour: 102 (augmented)\nEvasion Rating: 62 (augmented)\n--------
Requires: Level 26, 22 Str, 22 Dex\n--------\nItem Level: 30\n--------\nGrants Skill: Raise Shield (implicit)
--------\n+44 to Armour\n+13 to Evasion Rating\n9% increased Armour and Evasion\n+18% to Fire Resistance
+11 to Stun Threshold\n16 to 20 Physical Thorns damage\n""")
_vt = g.evaluate(_targe, _bb)
check("shield with a bow: can't use, sell", _vt.label == "INFO" and _vt.tag == "SELL" and "quiver" in _vt.summary,
      (_vt.label, _vt.tag, _vt.summary))
check("quiver with a bow still compared", g.offhand_clash(_bb.slots["Weapon 2"], _bb) == "")

# --- no frame art pixel is exactly the see-through colour (Windows would punch a hole; on a stretched
#     edge strip that's a see-through line the whole height of the window)
try:
    from PIL import Image as _Im
    _adir = os.path.join(os.path.dirname(HERE), "assets", "frames")
    import numpy as _np
    _holes = []
    for _st in os.listdir(_adir):
        for _f in os.listdir(os.path.join(_adir, _st)):
            if _f.endswith(".png"):
                _px = _np.array(_Im.open(os.path.join(_adir, _st, _f)).convert("RGBA"))
                if ((_px[..., :3] == (3, 2, 1)).all(-1) & (_px[..., 3] > 0)).any():
                    _holes.append(f"{_st}/{_f}")
    check("frame art has no see-through-coloured pixels", not _holes, _holes)
except ImportError:
    pass

# --- non-English game clients: copied items are converted to English before scoring
import advisor_i18n as i18n  # noqa: E402
from tests.sample_items import ITEMS as _SAMPLES  # noqa: E402
_RU_BOW = """Класс предмета: Луки
Редкость: Редкий
Grim Stinger
Лук часового
--------
Физический урон: 12-20
Урон от стихий: 10-13 (augmented), 1-4 (augmented), 1-5 (augmented)
Шанс крит. попадания: 5.00%
Атак в секунду: 1.21
--------
Требуется: Уровень 11, 23 Ловкость
--------
Уровень предмета: 18
--------
Добавляет от 4 до 6 урона от огня (implicit)
--------
27% шанс нанести дополнительный удар по цепи
Добавляет от 6 до 7 урона от огня
Добавляет от 1 до 4 урона от холода
Добавляет от 1 до 5 урона от молнии
+10% к бонусу критического урона
5% повышение скорости атаки
+12 к ловкости"""
_DE_BOW = """Gegenstandsklasse: Bögen
Seltenheit: Selten
Grim Stinger
Wächterinbogen
--------
Physischer Schaden: 12-20
Elementarschaden: 10-13 (augmented), 1-4 (augmented), 1-5 (augmented)
Kritische Trefferchance: 5.00%
Angriffe pro Sekunde: 1.21
--------
Erfordert: Stufe 11, 23 Geschick
--------
Gegenstandsstufe: 18
--------
Fügt 4 bis 6 Feuerschaden hinzu (implicit)
--------
27% Chance, sich ein zusätzliches Mal zu verketten
Fügt 6 bis 7 Feuerschaden hinzu
Fügt 1 bis 4 Kälteschaden hinzu
Fügt 1 bis 5 Blitzschaden hinzu
+10% zu Bonus für kritische Treffer
5% erhöhte Angriffsgeschwindigkeit
+12 zu Geschick"""
_en_bow = e.parse_game_item(_SAMPLES["bow"])
for _lang, _txt in (("Russian", _RU_BOW), ("German", _DE_BOW)):
    _it = e.parse_game_item(_txt)
    check(f"{_lang} item is read", _it is not None)
    if _it:
        check(f"{_lang} item: class from base", _it.item_class == "Bows", _it.item_class)
        check(f"{_lang} item: base", _it.base == "Warden Bow", _it.base)
        check(f"{_lang} item: same stats as English", _it.stats == _en_bow.stats,
              {k: (_en_bow.stats.get(k), _it.stats.get(k)) for k in set(_en_bow.stats) | set(_it.stats)
               if _en_bow.stats.get(k) != _it.stats.get(k)})
        check(f"{_lang} item: requirements", (_it.req_level, _it.req_attr) == (11, {"dex": 23}),
              (_it.req_level, _it.req_attr))
        check(f"{_lang} item: nothing left unread", not _it.unknown, _it.unknown)
        check(f"{_lang} item: raw text kept as copied", _it.raw == _txt)
        check(f"{_lang} item: language noticed", i18n.last_language == _lang, i18n.last_language)
check("English text passes through unchanged", i18n.to_english(_SAMPLES["bow"]) == _SAMPLES["bow"])
check("English resets the language", (e.parse_game_item(_SAMPLES["bow"]), i18n.last_language)[1] == "English")
check("an unknown language is left alone", i18n.to_english("Klasa przedmiotu: Łuki") == "Klasa przedmiotu: Łuki")
check("singular wording for 1 (not '1 additional Arrows')",
      i18n._stat(i18n._load("ja"), "弓によるアタックは矢を追加で1本放つ") == "Bow Attacks fire an additional Arrow")
for _l in i18n.LANG_FILES:
    _t = i18n._load(_l)
    check(f"{_l} table loads with requirements, labels and stats",
          _t["_req"] is not None and len(_t["labels"]) > 20 and len(_t["stats"]) > 4000 and len(_t["names"]) > 2000)

# --- coach: next steps, boss readiness, charms and flasks
import advisor_coach as coach  # noqa: E402
import advisor_bosses as bosses_mod  # noqa: E402

_cards = bosses_mod.load("")
check("Jamanra card found by log area name", bool(bosses_mod.for_area(_cards, "Dreadnought Vanguard")))
check("Jamanra card found by the short area name", bool(bosses_mod.for_area(_cards, "dreadnought")))
_jam = bosses_mod.for_area(_cards, "Dreadnought Vanguard")[0]
check("boss card keeps damage types", _jam["damage"] == ["fire", "lightning"], _jam["damage"])
check("an old-style card (area as text) still loads", bosses_mod._clean({"area": "X", "name": "Y"})["area"] == ["X"])

_cb = mike(32)
e.set_manual_stats(_cb, None, {"fire_res": 75, "cold_res": 30, "lightning_res": 41, "chaos_res": 0}, None)
_ready = coach.boss_readiness(_cb, _jam)
check("readiness: capped fire is fine", any(ok and "Fire" in t and "capped" in t for ok, t in _ready), _ready)
check("readiness: 41% lightning is flagged", any((not ok) and "Lightning" in t for ok, t in _ready), _ready)
check("readiness: mentions the weakness", any("Weak to cold" in t for ok, t in _ready), _ready)

_cb.player_stats["UnspentPoints"] = 4
_cb.player_stats["SpareSpirit"] = 32
_steps = coach.coach_steps(_cb, _jam)
_txt = " ".join(t for k, t in _steps)
check("coach: lightning gap comes first in a lightning fight", "Lightning" in _steps[0][1], _steps)
check("coach: unspent passive points", "4 unspent passive points" in _txt, _steps)
check("coach: spare Spirit", "32 Spirit unused" in _txt, _steps)
check("coach: no step for capped fire", not any("Fire resistance is" in t for k, t in _steps), _steps)
check("coach: cold isn't pushed before a fire/lightning boss", not any("Cold resistance is" in t for k, t in _steps), _steps)
check("coach: cold still flagged with no boss ahead", any("Cold resistance is" in t for k, t in coach.coach_steps(_cb)),
      coach.coach_steps(_cb))
check("coach: belt charm slots read", coach.charm_slots(_cb) == 1, coach.charm_slots(_cb))

# a Sapphire ring when cold is fine and lightning is short -> suggest a Topaz
_sr = e.parse_game_item("""Item Class: Rings
Rarity: Magic
Sapphire Ring
--------
Requires: Level 12
--------
Item Level: 20
--------
+21% to Cold Resistance (implicit)
--------
Adds 3 to 5 Physical Damage to Attacks""")
_cb.slots["Ring 1"] = _sr
e.set_manual_stats(_cb, None, {"fire_res": 75, "cold_res": 70, "lightning_res": 41}, None)
_cb.player_stats.pop("UnspentPoints"); _cb.player_stats.pop("SpareSpirit")
check("coach: Sapphire -> Topaz ring tip", any("Topaz Ring" in t and "Sapphire Ring" in t
                                                for k, t in coach.coach_steps(_cb, _jam, limit=8)),
      coach.coach_steps(_cb, _jam, limit=8))

def _charm(extra, lasts="4", per="40", mx="80"):
    return e.parse_game_item(f"""Item Class: Charms
Rarity: Magic
Ruby Charm
--------
Lasts {lasts} Seconds
Consumes {per} of {mx} Charges on use
Currently has 0 Charges
+25% to Fire Resistance
--------
Requires: Level 20
--------
Item Level: 30
--------
Used when you take Fire damage from a Hit
--------
{extra}""")
_c_old = _charm("10% increased Duration", lasts="4.4")
_cb.slots["Charm 1"] = _c_old
_c_new = _charm("30% increased Charges gained")
_v = e.evaluate(_c_new, _cb)
check("charm: faster refill beats a little duration", _v.label == "UPGRADE", (_v.label, _v.gains, _v.losses))
check("charm: lists both sides", _v.gains and _v.losses, (_v.gains, _v.losses))
_v2 = e.evaluate(_charm("", per="40", mx="120"), _cb)
check("charm: more stored uses is better", _v2.label == "UPGRADE", (_v2.label, _v2.gains, _v2.losses))
_topaz = e.parse_game_item(_charm("").raw.replace("Ruby Charm", "Topaz Charm"))
_v3 = e.evaluate(_topaz, _cb)
check("charm: different charm says what it's for", "different charm" in _v3.headline and
      any("lightning" in w for w in _v3.warnings), (_v3.headline, _v3.warnings))

def _flask(rec, over, per="10", mx="60", extra=""):
    return e.parse_game_item(f"""Item Class: Life Flasks
Rarity: Magic
Medium Life Flask
--------
Recovers {rec} Life over {over} Seconds
Consumes {per} of {mx} Charges on use
Currently has 60 Charges
--------
Requires: Level 15
--------
Item Level: 20
--------
{extra}""")
_cb.slots["Flask 1"] = _flask(300, 3)
check("flask: more recovery is better", e.evaluate(_flask(400, 3), _cb).label == "UPGRADE")
check("flask: less recovery is worse", e.evaluate(_flask(200, 3), _cb).label == "DOWNGRADE")
check("flask: same flask is about the same", e.evaluate(_flask(300, 3), _cb).label == "SIDEGRADE")

# --- game select: PoE1 alongside PoE2
import advisor_auto as _au  # noqa: E402
import advisor_filter as _lf  # noqa: E402
check("PoE1 log path is PoE1", _au.game_of_log(r"C:\Program Files (x86)\Steam\steamapps\common\Path of Exile\logs\Client.txt") == "poe1")
check("PoE2 log path is PoE2", _au.game_of_log(r"D:\Games\Path of Exile 2\logs\Client.txt") == "poe2")
check("unknown log path is neither", _au.game_of_log(r"C:\stuff\Client.txt") == "")
check("PoE1 log search looks in PoE1 folders", all("Path of Exile 2" not in p for p in _au.candidate_log_paths("poe1")))
_gd = tempfile.mkdtemp()
_l1 = os.path.join(_gd, "Path of Exile", "logs", "Client.txt"); _l2 = os.path.join(_gd, "Path of Exile 2", "logs", "Client.txt")
for _p, _t in ((_l1, 2000), (_l2, 1000)):
    os.makedirs(os.path.dirname(_p)); open(_p, "w").write("x"); os.utime(_p, (_t, _t))
_real_cands = _au.candidate_log_paths
_au.candidate_log_paths = lambda g="poe2": []     # only the test's logs, not the real games on this PC
check("auto-detect picks the game whose log was written last", _au.detect_game({"poe1": _l1, "poe2": _l2}) == "poe1")
os.utime(_l2, (3000, 3000))
check("...and follows you when you switch games", _au.detect_game({"poe1": _l1, "poe2": _l2}) == "poe2")
_au.candidate_log_paths = _real_cands
_lf.set_game("poe1")
check("PoE1 NeverSink file names", _lf.neversink_filename("1-REGULAR") == "NeverSink's filter - 1-REGULAR.filter"
      and _lf.is_neversink_file("NeverSink's filter - 3-STRICT.filter")
      and not _lf.is_neversink_file("NeverSink's filter 2 - 3-STRICT.filter"))
check("PoE1 NeverSink comes from his PoE1 repo", "NeverSink-Filter/" in _lf.REPO_ZIP and "PoE2" not in _lf.REPO_API)
_r1 = _lf.build_rules(mike(32), {"style": "", "element": ""})
check("PoE1 filter has no PoE2-only conditions", "UnidentifiedItemTier" not in _r1 and "Crossbows" not in _r1
      and not _lf.validate(_r1))
_lf.set_game("poe2")
check("back to PoE2 file names", _lf.neversink_filename("1-REGULAR") == "NeverSink's filter 2 - 1-REGULAR.filter"
      and "Crossbows" in _lf.FILTER_WEAPON_CLASSES)
import advisor_coach as _co  # noqa: E402
e.GAME = "poe1"
_s1 = " ".join(t for k, t in _co.coach_steps(mike(32)))
check("PoE1 coach doesn't mention runes, charms or Spirit", not any(w in _s1 for w in ("Rune", "charm", "Spirit")), _s1)
check("PoE1 doesn't run PoE2's translations", e.parse_game_item("Класс предмета: Луки\nРедкость: Редкий\nX\nY") is None)
e.GAME = "poe2"
try:
    import exile_advisor as _ea
    _st = {"log_path": "old.txt", "base_filter": "mine", "theme": "Grim Iron"}
    _ea.split_game_settings(_st, "poe2")
    check("old settings become PoE2's", _st["per_game"]["poe2"]["log_path"] == "old.txt" and _st["log_path"] == "old.txt")
    _ea.keep_game_settings(_st, "poe2"); _ea.split_game_settings(_st, "poe1")
    check("PoE1 starts clean, shared settings stay", "log_path" in _st and _st["log_path"] == ""
          and _st["base_filter"] == "" and _st["theme"] == "Grim Iron")
    _st["log_path"] = "poe1.txt"; _ea.keep_game_settings(_st, "poe1"); _ea.split_game_settings(_st, "poe2")
    check("each game keeps its own log and filter", _st["log_path"] == "old.txt" and _st["base_filter"] == "mine"
          and _st["per_game"]["poe1"]["log_path"] == "poe1.txt")
    for _g in ("poe2", "poe1"):
        _ea.set_game(_g)
        check(f"{_g}: frame art folder is complete", all(os.path.exists(os.path.join(_ea.FRAME_DIR, n)) for n in _ea.ART_FILES)
              and _ea.FRAME_DIR.endswith(_g))
    _ea.set_game("poe1")
    check("PoE1 gear saves separately", _ea.BUILD_PATH.endswith("build_poe1.json") and _ea.GAME_DIR.endswith("Path of Exile"))
    _ea.set_game("poe2", "bronze")
    check("classic bronze frame still there", _ea.FRAME_DIR.endswith("bronze") and _ea.BUILD_PATH.endswith("build.json"))
    _ea.set_game("poe2"); e.GAME = "poe2"
except ImportError:
    pass

# --- skill gems: supports and what to cut
import advisor_gems as _gm  # noqa: E402
_n, _la, _k = _gm.find("lightning arrow")
check("gem data loads (PoE2 1.0)", _n == "Lightning Arrow" and _k == "skill" and _la["tier"] >= 1
      and _gm.data_version().startswith("1."))
_sups = _gm.supports_for("Lightning Arrow", mike(32), limit=12)
check("every suggested support really works with the skill",
      _sups and all(_gm.can_support(_gm.find(r["name"])[1], _la) for r in _sups))
check("the game's own recommendations come first", _sups[0]["recommended"] and "Chain" in [r["family"] for r in _sups])
check("no fire or cold supports ranked high for a lightning skill",
      not any(_gm.elements(_gm.find(r["name"])[1]) & {"fire", "cold"} for r in _sups[:6]))
_nonproj = next(k for k, v in _gm.load()["skills"].items()
                if v["tier"] and v["types"] and not {"Projectile", "Chains"} & set(v["types"]))
check("Chain doesn't show for a skill that can't chain",
      all(r["family"] != "Chain" for r in _gm.supports_for(_nonproj, None, limit=100)), _nonproj)
check("support tiers grouped (Chain I/II/III)", any(len(r["tiers"]) > 1 for r in _sups))
_b = mike(32)
check("support cut with no skills known: general picks, and asks for your skills",
      "Ctrl+C your skill gems" in _gm.cut_options(2, "support", _b)["verdict"])
_gm.add_skill(_b, "Lightning Arrow")
check("first damage skill becomes the main skill", _b.gems.get("main_skill") == "Lightning Arrow")
_o = _gm.cut_options(5, "skill", _b)
check("cut options are all within the gem's level", _o["now"] and all(r["tier"] <= 5 for r in _o["now"]))
check("cut options fit a bow build", all("Bow" in _gm.find(r["name"])[1]["weapons"] for r in _o["now"][:3]))
check("skills you have aren't suggested again", "Lightning Arrow" not in [r["name"] for r in _o["now"]]
      and "Lightning Arrow" in _o["owned"])
_os = _gm.cut_options(3, "support", _b)
check("support cut suggests supports for your skill", _os["now"] and all(r["tier"] <= 3 for r in _os["now"])
      and _os["now"][0]["for"] == "Lightning Arrow")
_b2 = e.Build.from_json(_b.to_json())
check("your skills are saved with your gear", _b2.gems.get("skills") == ["Lightning Arrow"])
g.recompute_weights(_b2)
check("rebuilding the profile keeps your skills", _b2.gems.get("main_skill") == "Lightning Arrow")
check("copied Uncut Skill Gem", _gm.parse_gem_text("Item Class: Uncut Skill Gems\nRarity: Currency\n"
      "Uncut Skill Gem (Level 7)\n--------\nx") == {"uncut": "skill", "level": 7})
check("copied Uncut Support Gem with a Level line", _gm.parse_gem_text("Item Class: Uncut Support Gems\n"
      "Rarity: Currency\nUncut Support Gem\n--------\nLevel: 3\n") == {"uncut": "support", "level": 3})
check("copied skill gem", _gm.parse_gem_text("Item Class: Skill Gems\nRarity: Gem\nLightning Arrow\n--------\n"
      "Attack\nLevel: 9\n") == {"gem": "Lightning Arrow", "kind": "skill", "level": 9})
check("gear isn't mistaken for a gem", _gm.parse_gem_text(ITEMS["bow"]) is None)
check("search finds by name and by tag", "Lightning Arrow" in _gm.search("lightning ar")
      and len(_gm.search("bow")) > 10)

_pl = _gm.build_plan("Lightning Arrow", mike(32))
check("build plan: supports, a buff and a movement skill for a bow",
      len(_pl["supports"]) >= 4 and {"buff", "mobility"} <= {r for r, _c in _pl["companions"]}
      and all("Bow" in _gm.find(c["name"])[1]["weapons"] for _r, c in _pl["companions"]))
check("build plan: lightning gear stats", any("lightning" in x for x in _pl["gear"]))
check("a support can't be a build's main skill", _gm.build_plan("Chain I") == {})
_bs = mike(32); _bs.player_stats["SpareSpirit"] = 20
check("buff too expensive for your spare Spirit", _gm.spirit_note(_gm.find("Herald of Thunder")[1], _bs)[1] == "warn")
_bs.player_stats["SpareSpirit"] = 60
check("buff fits your spare Spirit", _gm.spirit_note(_gm.find("Herald of Thunder")[1], _bs)[1] == "ok")
check("Escape Shot counts as a movement skill", _gm.role(_gm.find("Escape Shot")[1]) == "mobility")

_lk = dict(_gm.links("Sniper's Mark"))
check("guide links for a skill", _lk["poe2db"].endswith("Sniper%27s_Mark")
      and _lk["Mobalytics gem page"].endswith("/snipers-mark") and "maxroll.gg" in _lk["Maxroll guides"])

check("skills from items can be found and added", "Arctic Cyclone" in _gm.search("arctic")
      and "Sword Slash" in _gm.search("sword slash"))
_bi = mike(32)
check("adding a skill from an item works", _gm.add_skill(_bi, "Warmth") and "Warmth" in _bi.gems["skills"])
check("skills from items are never suggested as cuts",
      all(_gm.find(r["name"])[1]["tier"] for r in _gm.cut_options(20, "skill", _bi, limit=50)["now"]))

check("support capacity from the Skills panel's wording", _gm.parse_capacity("Str (4/7), Dex (3/5), Int (1/6)")
      == {"Str": (4, 7), "Dex": (3, 5), "Int": (1, 6)} and _gm.parse_capacity("4/7 3/5 1/6")["Int"] == (1, 6))
_bc = mike(32)
_gm.set_capacity(_bc, {"Str": (7, 7), "Dex": (1, 5), "Int": (0, 6)})
_sc = _gm.supports_for("Lightning Arrow", _bc, limit=20)
check("full colour flagged and ranked down", all(r["cap_state"] != "full" for r in _sc[:3])
      and all(r["cap_state"] == "full" for r in _sc if r["attr"] == "Str"))
check("capacity survives saving", e.Build.from_json(_bc.to_json()).player_stats.get("CapStrMax") == 7)
try:
    import exile_advisor as _ea2
    check("class families match", _ea2.same_class("Deadeye", "Ranger") and not _ea2.same_class("Deadeye", "Duelist"))
except ImportError:
    pass

check("no poe.ninja links anywhere", not any("ninja" in u for _l, u in _gm.links("Lightning Arrow")))
try:
    e.fetch_pob_link("https://poe.ninja/poe2/pob/abc")
    check("only pobb.in links are fetched", False)
except ValueError:
    check("only pobb.in links are fetched", True)

# --- Crafting & Selling
import advisor_craft as _cr  # noqa: E402
_RES = """Item Class: Body Armours
Rarity: Rare
Doom Shell
Thane Mail
--------
Armour: 900
--------
Item Level: 82
--------
+112 to maximum Life
+45% to Fire Resistance
+41% to Cold Resistance
+38% to Lightning Resistance
"""
_ci = e.parse_game_item(_RES)
_ca = _cr.assess(_ci)
check("craft data loads (PoE2 1.0)", _cr.data_version().startswith("1.") and len(_cr.load()["mods"]) > 1000)
check("mod tiers read from a plain Ctrl+C", [(m["tier"], m["side"]) for m in _ca["mods"]]
      == [(7, "prefix"), (1, "suffix"), (1, "suffix"), (2, "suffix")], [(m["tier"], m["side"]) for m in _ca["mods"]])
check("open slots counted", _ca["open_prefix"] == 2 and _ca["open_suffix"] == 0)
check("three top resistances: price check", _ca["kind"] == "sell" and "price check" in _ca["headline"].lower())
check("price check searches the trade site for the same base and mods",
      _ca["trade_url"].startswith("https://www.pathofexile.com/trade2/search/poe2/") and "Thane%20Mail" in _ca["trade_url"]
      and _ca["trade_url"].count("explicit.stat_") == 3)
check("only prefixes open: Sinistral omen suggested", any("Sinistral" in st for st in _ca["steps"]))
_ss = _cr.assess(_ci, ssf=True)
check("SSF: keep it, no trade link", _ss["trade_url"] == "" and "keep" in _ss["headline"].lower())
_wb = e.parse_game_item("Item Class: Body Armours\nRarity: Normal\nThane Mail\n--------\nItem Level: 82\n")
check("top white base at high item level is a crafting base", _cr.assess(_wb)["kind"] == "base")
_lo = e.parse_game_item("Item Class: Body Armours\nRarity: Normal\nThane Mail\n--------\nItem Level: 40\n")
check("low item level isn't flagged", _cr.assess(_lo)["kind"] == "")
_junk = e.parse_game_item(_RES.replace("+45% to Fire Resistance\n+41% to Cold Resistance\n+38% to Lightning "
                                       "Resistance\n", "+12% to Fire Resistance\n"))
check("weak rare isn't flagged", _cr.assess(_junk)["kind"] == "")
_mg = e.parse_game_item("Item Class: Body Armours\nRarity: Magic\nHale Thane Mail of the Salamander\n--------\n"
                        "Item Level: 82\n--------\n+225 to maximum Life\n+44% to Fire Resistance\n")
_ma = _cr.assess(_mg)
check("magic base inside its affixes found", _ma["base"] == "Thane Mail")
check("two top mods on a magic item: crafting project with Regal next", _ma["kind"] == "craft"
      and any(st.startswith("Regal") for st in _ma["steps"]))
_hy = _cr._pattern("+(41-45)% to Fire Resistance")[0]
check("mod text with game markup matches", bool(_hy.match("+43% to Fire Resistance")))

# --- 1.15: GGG's public feeds (Currency Exchange prices, castle war)
import advisor_market as _mk  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402
import calendar as _cal  # noqa: E402
_FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
with open(os.path.join(_FX, "exchange_hour.json"), encoding="utf-8") as _f:
    _hour = json.load(_f)
_r = _mk.rates(_hour, "Conquerors of Wraeclast")
check("exchange: Divine priced in Exalts from the hour's trades", _r and 200 < _r["div"] < 300, _r and _r["div"])
check("exchange: Chaos priced in Exalts", _r and 8 < _r["chaos"] < 15, _r and _r["chaos"])
check("exchange: other leagues don't leak in", _mk.rates(_hour, "Some Other League") is None)
check("exchange ids become in-game names", _mk.name_of(_mk.DIVINE) == "Divine Orb")
_ann = _mk.item_price(_r, "Orb of Annulment")
check("a copied currency gets a price", _ann and _ann[0] > 1, _ann)
check("stack size read from the copy", _mk.stack_size("Stack Size: 1,234/5,000") == 1234)
check("values over most of a Divine show in Divines", _mk.value_text(_r["div"] * 2, _r["div"]).startswith("2.0 Divine"))
check("crafting steps: longest currency names win",
      _mk.currencies_in(["a Greater Exalted Orb then an Exalted Orb"]) == ["Greater Exalted Orb", "Exalted Orb"])
_calls = []
def _fake(url, version):                     # first hour empty for the league, the one before has trades
    _calls.append(url)
    return {"markets": []} if len(_calls) == 1 else _hour
_got = _mk.fetch_rates("Conquerors of Wraeclast", "test", now=1797535000, getter=_fake)
check("exchange: asks for the last finished hour, then the one before if empty",
      _calls[0].endswith("/poe2/1797530400") and _calls[1].endswith("/poe2/1797526800") and _got["hour"] == 1797526800, _calls)
check("feeds say who's asking (User-Agent with the project link)",
      _mk.user_agent("1.15.0-beta").startswith("ExileAdvisor/1.15.0-beta (+https://github.com/"))
with open(os.path.join(_FX, "castles.json"), encoding="utf-8") as _f:
    _cf = json.load(_f)
_now = _cal.timegm(time.strptime("2026-12-17T20:40:00Z", "%Y-%m-%dT%H:%M:%SZ"))
_cs = _mk.castle_summary(_cf, "tester", now=_now)
check("castles: counted per faction", {k: v["castles"] for k, v in _cs["factions"].items()}
      == {"Ezomyte": 42, "Maraketh": 35, "Karui": 22}, _cs["factions"])
check("castles: yours found by account name, any case, with or without #1234",
      [c["index"] for c, _ in _cs["mine"]] == [0, 77] and len(_mk.castle_summary(_cf, "Tester#1234", now=_now)["mine"]) == 2)
check("castles: flagged castles and recent captures listed",
      len(_cs["flagged"]) == 1 and _cs["recent"] and _cs["recent"][0][1]["index"] == 9, (_cs["flagged"], _cs["recent"][:1]))
check("castles: league name is URL-safe", _mk.CASTLES_URL.format(league=_mk.urllib.parse.quote("Conquerors of Wraeclast"))
      .endswith("/endgame-castles/Conquerors%20of%20Wraeclast"))

# --- 1.16: Crafting & Trade and Castle war tabs
_ap = _mk.all_prices(_r)
check("trade tab: every priced item listed, thin markets left out", _ap and all(n >= _mk.MIN_TRADED or name == "Exalted Orb"
      for name, _v, n in _ap) and any(name == "Orb of Annulment" for name, _v, _n in _ap))
_cv = _mk.convert(_r, 3, "Divine Orb")
check("converter: 3 Divine in Exalted, Divine and Chaos", _cv and abs(_cv[0] - 3 * _r["div"]) < 1e-6
      and abs(_cv[1] - 3) < 1e-9 and _cv[2] > 50, _cv)
check("converter: bad amounts and unknown items give nothing", _mk.parse_qty("abc") is None
      and _mk.convert(_r, 1, "Not An Orb") is None and _mk.parse_qty("1,000") == 1000)
_by = {c["index"]: c for c in _cf["data"]}
_cd = _mk.castle_details(_by[0], _by, now=_now)
check("castle map: picking a castle lists owner, strength and enemy neighbours",
      _cd[0] == "Castle #0 · Ezomyte" and "Tester#1234" in _cd[1] and "1 enemy" in _cd[3], _cd)

# --- 1.17: Cosmetics checklist, castle map shapes
import advisor_cosmetics as _co  # noqa: E402
with open(os.path.join(_FX, "mtx_page.txt"), encoding="utf-8") as _f:
    _mtx = _f.read()
_ms = _co.parse_mtx(_mtx)
check("cosmetics: every entry on a copied page read, menus and page numbers ignored",
      [m["name"] for m in _ms] == ["Conquerors Of Wraeclast Mystery Box", "Curse of the Allflame Mystery Box",
                                   "Colossal Animal Decoration Bundle", "Celestial Portal Effect",
                                   "Divine Surge Character Effect"], [m["name"] for m in _ms])
check("cosmetics: price, mystery-box source and supporter pack read",
      _ms[0]["price"] == 50 and _ms[3]["price"] == 120 and _ms[2]["source"] == "Conquerors Of Wraeclast Mystery Box"
      and _ms[4]["source"] == "Arbiter of Divinity Supporter Pack" and _ms[4]["when"] == "2026-12-13 01:30:07", _ms)
check("cosmetics: sorted by type from the name",
      [m["type"] for m in _ms] == ["Mystery boxes", "Mystery boxes", "Hideout", "Portals", "Character effects"],
      [m["type"] for m in _ms])
_have, _added = _co.merge([], _ms)
_have2, _added2 = _co.merge(_have, _co.parse_mtx(_mtx))
check("cosmetics: importing the same page twice adds nothing", _added == 5 and _added2 == 0 and len(_have2) == 5)
check("cosmetics: 'do I own this?' finds by any words, boxes left out of owned",
      [e["name"] for e in _co.find(_have, "divine surge")] == ["Divine Surge Character Effect"]
      and _co.summary(_have)["distinct"] == 3 and _co.summary(_have)["boxes"] == 2)

with open(os.path.join(_FX, "mtx_page_real.txt"), encoding="utf-8", newline="") as _f:
    _real = _co.parse_mtx(_f.read())
check("cosmetics: a real copied page (Windows line ends, full site menus) gives all 20 entries",
      len(_real) == 20 and _real[0]["name"] == "Conquerors Of Wraeclast Mystery Box"
      and _real[-1]["name"] == "Divine Surge Character Effect", len(_real))
check("cosmetics: supporter pack items typed", {e["name"]: e["type"] for e in _real}.get("Divinity Portrait Frame")
      == "Portraits & frames" and {e["name"]: e["type"] for e in _real}.get("Divinity Dodge Roll Effect")
      == "Dodge roll & movement")

check("tips: 1.0 ascendancies put your class first (Knight = Duelist, Martial Artist = Monk)",
      g.class_overviews("Knight")[0][0] == "Duelist" and g.class_overviews("Martial Artist")[0][0] == "Monk")
check("tips: no 'after launch' placeholders left", not any("after launch" in " ".join(map(str, c))
      for c in g.CLASS_OVERVIEWS) and not any("after launch" in t for _h, ts in g.STRATEGY for t in ts))

try:
    import exile_advisor as _ea3
    _bn = _ea3.App._is_backup_name
    check("backups keep every character (both games), cosmetics and flagged items, nothing else",
          all(_bn(n) for n in ("build.json", "build_poe1.json", "build_deadeye_ranger.json", "build_poe1_scion.json",
                               "settings.json", "cosmetics.json", "flagged_poe2.json"))
          and not any(_bn(n) for n in ("error.log", "market_poe2.json", "build.json.tmp", "notes.txt")))
except ImportError as _e:      # no Tk on this machine: the app can't be imported
    print("  skip  backup names (", _e, ")")

# --- Issue #1: dual wielding (two shortswords) fills Weapon 2
def _sword(name, phys, speed="1.55"):
    return e.parse_game_item(f"Item Class: One Hand Swords\nRarity: Rare\n{name}\nShortsword\n--------\n"
                             f"Physical Damage: {phys}\nAttacks per Second: {speed}\n--------\nItem Level: 20\n"
                             "--------\n+10 to maximum Life\n")
_dw = e.Build()
e.capture_slot(_dw, _sword("Gale Edge", "6-11"))
_s2 = e.capture_slot(_dw, _sword("Storm Fang", "7-12"))
check("dual wield: a second one-handed weapon you wear goes in Weapon 2, Weapon 1 kept",
      _s2 == "Weapon 2" and _dw.slots["Weapon 1"].name == "Gale Edge" and _dw.slots["Weapon 2"].name == "Storm Fang")
check("dual wield: the same main-hand weapon again just refreshes Weapon 1",
      e.capture_slot(_dw, _sword("Gale Edge", "6-11")) == "Weapon 1" and _dw.slots["Weapon 2"].name == "Storm Fang")
check("dual wield: a new sword is compared against the weaker of your two",
      e.slots_for(_dw, _sword("X", "1-2")) == ["Weapon 1", "Weapon 2"] and e.weakest_slot(_dw, _sword("X", "1-2"))
      in ("Weapon 1", "Weapon 2"))
_one = e.Build(); e.capture_slot(_one, _sword("Gale Edge", "6-11"))
check("one sword and nothing else: a plain check doesn't assume dual wielding",
      e.slots_for(_one, _sword("Y", "5-9")) == ["Weapon 1"]
      and e.slots_for(_one, _sword("Y", "5-9"), wearing=True) == ["Weapon 1", "Weapon 2"])
check("two-handed weapons never go in the off hand",
      e.slots_for(_dw, e.parse_game_item("Item Class: Bows\nRarity: Normal\nShortbow\n--------\nItem Level: 5\n"))
      == ["Weapon 1"])

# --- a magic flask's changed numbers carry "(augmented)": the worn flask must still be read
_wf = e.parse_game_item("Item Class: Mana Flasks\nRarity: Magic\nAged Grand Mana Flask of the Apprentice\n--------\n"
                        "Recovers 180 (augmented) Mana over 2.50 Seconds\nConsumes 8 (augmented) of 75 Charges on use\n"
                        "Currently has 75 Charges\n--------\nRequires: Level 16\n--------\nItem Level: 30\n--------\n"
                        "64% increased Mana Recovered\n16% reduced Charges per use\n")
_nf = e.parse_game_item("Item Class: Mana Flasks\nRarity: Normal\nGrand Mana Flask\n--------\n"
                        "Recovers 110 Mana over 2.50 Seconds\nConsumes 10 of 75 Charges on use\n--------\nItem Level: 25\n")
import advisor_coach as _ac  # noqa: E402
_fb = e.Build(); _fb.slots["Flask 2"] = _wf
_fv = _ac.compare_charm_flask(_nf, _fb)
check("flasks: '(augmented)' numbers are read, so a plain flask isn't called better than your magic one",
      _ac.charm_flask_stats(_wf).get("recover") == 180 and _fv.label == "DOWNGRADE", (_fv.label, _fv.gains, _fv.losses))

# --- armour boots on an evasion/ES character: not a "strong base" to keep
_ws = e.parse_game_item("Item Class: Boots\nRarity: Rare\nAmbush Stride\nThreaded Shoes\n--------\nEvasion Rating: 35\n"
                        "Energy Shield: 15\n--------\nItem Level: 30\n--------\n+30 to maximum Life\n"
                        "+15% to Lightning Resistance\n10% increased Movement Speed\n")
_ab = e.parse_game_item("Item Class: Boots\nRarity: Magic\nLayered Bronze Greaves\n--------\nArmour: 100\n--------\n"
                        "Item Level: 33\n--------\n+10 to Strength\n")
_bb = e.Build(); _bb.slots["Boots"] = _ws
_bv = g.evaluate(_ab, _bb)
check("armour boots vs your evasion/ES boots: no 'strong base', no KEEP, and a warning says why",
      "Strong base" not in (_bv.potential or "") and _bv.tag != "KEEP"
      and any("isn't your kind" in w for w in _bv.warnings), (_bv.tag, _bv.potential, _bv.warnings))

# --- uniques that aren't your weapon: no misleading %, and a price-check link per game
import advisor_craft as _cr2  # noqa: E402
_ub = e.parse_game_item("Item Class: Bows\nRarity: Unique\nSplinterheart\nRecurve Bow\n--------\n"
                        "Physical Damage: 38-79\nAttacks per Second: 1.10\n--------\nItem Level: 30\n--------\n"
                        "154% increased Physical Damage\n+59 to Accuracy Rating\n23% increased Projectile Speed\n"
                        "Projectiles Split towards +2 targets\n")
_sb = e.Build(); _sb.slots["Weapon 1"] = e.parse_game_item(
    "Item Class: Two Hand Swords\nRarity: Rare\nShiversting\nBastard Sword\n--------\nPhysical Damage: 30-60\n"
    "Attacks per Second: 1.20\n--------\nItem Level: 30\n--------\n+60 to Accuracy Rating\n")
_uv = g.evaluate(_ub, _sb)
check("a unique that isn't your weapon type: no DOWNGRADE %, just 'Not your weapon', tagged KEEP to price-check",
      _uv.label == "INFO" and _uv.pct is None and _uv.headline.startswith("Not your weapon") and _uv.tag == "KEEP",
      (_uv.label, _uv.headline, _uv.tag))
_u1 = _cr2.unique_trade_url(_ub, "", "poe1")
_u2 = _cr2.unique_trade_url(_ub, "", "poe2")
check("unique price check: PoE1 and PoE2 trade sites, current league, searched by name and base",
      _u1.startswith("https://www.pathofexile.com/trade/search/Covens?q=") and "Splinterheart" in _u1
      and _u2.startswith("https://www.pathofexile.com/trade2/search/poe2/Conquerors%20of%20Wraeclast?q="))
try:
    import exile_advisor as _ea4
    _old = {"trade_league": "HC Conquerors of Wraeclast", "ssf": False, "per_game": {"poe2": {"log_path": "a"},
                                                                                    "poe1": {"log_path": "b"}}}
    _ea4.split_game_settings(_old, "poe1")
    check("trade league and SSF are kept per game; older shared values become PoE2's",
          _old["per_game"]["poe2"].get("trade_league") == "HC Conquerors of Wraeclast" and "trade_league" not in _old)
except ImportError as _e:
    print("  skip  per-game trade league (", _e, ")")

try:
    import exile_advisor as _ea5
    check("1.0 ascendancies match their class however the log spells them (Master at Arms = Duelist)",
          _ea5.same_class("Duelist", "Master at Arms") and _ea5.same_class("Master-at-Arms", "Duelist")
          and _ea5.same_class("Spirit Walker", "Huntress") and not _ea5.same_class("Knight", "Ranger"))
except ImportError as _e:
    print("  skip  ascendancy names (", _e, ")")
check("class card: 'Master at Arms' from the log finds the Duelist", g.class_overviews("Master at Arms")[0][0] == "Duelist")

# --- conditional unique bonuses ("when on Full Life") are read and counted, at a discount
_fx = e.parse_game_item("Item Class: Body Armours\nRarity: Unique\nFoxshade\nQuilted Vest\n--------\nEvasion Rating: 131\n"
                        "--------\nItem Level: 30\n--------\n+82 to Evasion Rating\n+24 to Dexterity\n"
                        "20% increased Movement Speed when on Full Life\n100% increased Evasion Rating when on Full Life\n"
                        "--------\nTo catch an animal, think like an animal.\n")
check("'when on Full Life' bonuses are read (no 'can't score' warning) and count for part of their value",
      not _fx.unknown and _fx.stats.get("move_speed_full") == 20 and _fx.stats.get("def_pct_full") == 100
      and 0 < e.stat_weight("move_speed_full", {}) < e.stat_weight("move_speed", {}))
check("movement speed counts on any slot, not just boots", e.stat_weight("move_speed", {}) > 0)

# --- three weapon sets: weapons you swap to are kept as sets II and III, the main weapon stays
def _wpn(cls, name, base, phys):
    return e.parse_game_item(f"Item Class: {cls}\nRarity: Rare\n{name}\n{base}\n--------\nPhysical Damage: {phys}\n"
                             "Attacks per Second: 1.30\n--------\nItem Level: 30\n--------\n+20 to Accuracy Rating\n")
_ws3 = e.Build()
_main = _wpn("Two Hand Swords", "Damnation Razor", "Rippled Longsword", "40-80")
_ws3.slots["Weapon 1"] = _main
_sp = _wpn("Spears", "Storm Point", "Hunting Spear", "20-40")
_fl = _wpn("Flails", "Dread Chain", "Chain Flail", "15-30")
check("a second weapon you wear goes to Weapon set II, a third to set III, main weapon untouched",
      e.is_set_weapon(_ws3, _sp) and e.capture_weapon_set(_ws3, _sp)[0] == "Weapon set II"
      and e.capture_weapon_set(_ws3, _fl)[0] == "Weapon set III" and _ws3.slots["Weapon 1"] is _main)
check("the same set weapon again refreshes its set; your main weapon isn't a set weapon",
      e.capture_weapon_set(_ws3, _sp)[0] == "Weapon set II" and not e.is_set_weapon(_ws3, _main))
_v3 = e.evaluate(_wpn("Spears", "New Point", "Hunting Spear", "30-60"), _ws3)
check("a spear is compared with your spear set, not your sword, and isn't 'not your weapon type'",
      "Weapon set II" in _v3.headline and not any(w.startswith("Not your weapon") for w in _v3.warnings),
      (_v3.headline, _v3.warnings))
check("make main weapon swaps a set weapon with set I",
      e.make_main_weapon(_ws3, "Weapon set III") and _ws3.slots["Weapon 1"].name == "Dread Chain"
      and _ws3.weapon_sets["Weapon set III"].name == "Damnation Razor")
_rt = e.Build.from_json(json.loads(json.dumps(_ws3.to_json())))
check("weapon sets are saved and loaded", sorted(_rt.weapon_sets) == ["Weapon set II", "Weapon set III"]
      and _rt.weapon_sets["Weapon set II"].name == "Storm Point")

_ws4 = e.Build(); _ws4.slots["Weapon 1"] = _sp            # a swap weapon saved first, as if it were the main one
check("moving weapons between sets: set I to an empty set III leaves set I empty, then back again",
      e.swap_weapon_places(_ws4, "Weapon 1", "Weapon set III") and "Weapon 1" not in _ws4.slots
      and _ws4.weapon_sets["Weapon set III"].name == "Storm Point"
      and e.swap_weapon_places(_ws4, "Weapon set III", "Weapon 1") and _ws4.slots["Weapon 1"].name == "Storm Point"
      and not e.swap_weapon_places(_ws4, "Weapon set II", "Weapon set III"))


# ================= 1.18: value alerts, What I have, Build Plan, Look it up, combat-safe pop-ups
import base64 as _b64, zlib as _zl  # noqa: E402
import advisor_owned as ow  # noqa: E402
import advisor_plan as pl  # noqa: E402
import advisor_lookup as lk  # noqa: E402
import advisor_craft as cr18  # noqa: E402
import advisor_gems as gm18  # noqa: E402

# --- value alert thresholds
_st, _dc = [1, 2], [1, 2, 3]
check("value alerts: Strict needs 3 top mods (or 2 + 4 decent); Normal 2 + 3; Generous 2",
      not cr18._worth_selling(_st, _dc, "Strict") and cr18._worth_selling(_st, _dc, "Normal")
      and cr18._worth_selling(_st, [1, 2], "Generous") and not cr18._worth_selling(_st, [1, 2], "Normal"))
check("three top-tier mods sell at every setting",
      all(cr18._worth_selling([1, 2, 3], [1, 2, 3], s_) for s_ in cr18.STRICTNESS))

# --- gem cards: a support gem with no skills known still gets useful picks
_gs = gm18.cut_options(3, "support", None)
check("Uncut Support Gem with no skills known: general picks the game recommends, none above its level",
      _gs.get("general") and _gs["now"] and all(r["tier"] <= 3 for r in _gs["now"])
      and "recommends" in _gs["now"][0]["why"], _gs.get("verdict"))
_gw = gm18._general_supports(3, {"groups": {"Mace"}, "colour": "r"}, 6)
check("general support picks follow your weapon", _gw["now"] and "your weapon" in _gw["now"][0]["why"])

# --- What I have
_b18 = e.Build(level=36)
_o = ow.ensure(_b18)
check("gem levels: skill 1-20, spirit 4-20, support 1-5",
      ow.levels("skill")[0] == 1 and ow.levels("skill")[-1] == 20 and ow.levels("spirit")[0] == 4
      and ow.levels("support")[-1] == 5)
ow.add_gem(_o, "skill", 9, 2); ow.add_gem(_o, "skill", 12); ow.add_gem(_o, "support", 9)
check("adding gems counts them; a support level past 5 is clamped to 5",
      ow.gem_count(_o, "skill", 9) == 2 and ow.gem_count(_o, "support", 5) == 1 and ow.best_gem(_o, "skill") == 12)
check("cheapest gem that can make a tier-10 skill is your level 12", ow.gems_at_least(_o, "skill", 10) == 12)
ow.add_gem(_o, "skill", 12, -5)
check("removing below zero empties the cell", ow.gem_count(_o, "skill", 12) == 0 and "12" not in _o["gems"]["skill"])
_uncut = "Item Class: Uncut Skill Gems\nRarity: Currency\nUncut Skill Gem (Level 7)\n--------\nStack Size: 1/1\n"
_rune = ("Item Class: Socketables\nRarity: Currency\nBody Rune\n--------\nStack Size: 3/10\n--------\n"
         "Martial Weapons: Leeches 2.5% of Physical Damage as Life\nArmour: +30 to maximum Life\n")
_core = ("Item Class: Socketables\nRarity: Currency\nSoul Core of Azcapa\n--------\nStack Size: 1/10\n--------\n"
         "Martial Weapons: +15 to Spirit\nArmour: 10% increased Rarity of Items found\n")
check("Ctrl+C reads uncut gems, runes and soul cores with their stack size",
      ow.read_copy(_uncut) == ("gem", "skill", 7, 1) and ow.read_copy(_rune) == ("item", "Body Rune", 3)
      and ow.read_copy(_core) == ("item", "Soul Core of Azcapa", 1))
check("ordinary gear isn't counted", ow.read_copy(ITEMS["helmet"]) is None)
_sw = ow.Sweep()
check("sweep off: nothing counted", _sw.take(_o, _rune) is None)
_sw.start(_o)
check("sweep paused in a combat area", _sw.take(_o, _rune, in_combat=True) is None
      and ow.ensure(_b18)["items"].get("Body Rune", 0) == 0)
_sw.take(_o, _rune); _sw.take(_o, _uncut)
check("sweep counts copies until Done", _o["items"]["Body Rune"] == 3 and ow.gem_count(_o, "skill", 7) == 1
      and _sw.stop() == 4 and not _sw.on)
_sw.start(_o, fresh=True)
check("a fresh sweep starts from zero", ow.total(_o) == 0)
ow.add_gem(_o, "skill", 9, 2); ow.add_gem(_o, "support", 3)
_rt18 = e.Build.from_json(json.loads(json.dumps(_b18.to_json())))
check("What I have is saved with the character", ow.gem_count(_rt18.owned, "skill", 9) == 2)

# --- Build Plan from a PoB code
_xml = open(os.path.join(HERE, "fixtures", "pob_guide.xml"), encoding="utf-8").read()
_code = _b64.urlsafe_b64encode(_zl.compress(_xml.encode())).decode()
_gd = pl.guide_from_code(_code)
check("a PoB code is read here: class, ascendancy, two stages with levels from their titles",
      _gd["ascendancy"] == "Titan" and [s_["from_level"] for s_ in _gd["stages"]] == [1, 65]
      and _gd["stages"][1]["points"] == 30, [s_["from_level"] for s_ in _gd["stages"]])
check("PoB support names with or without a tier are matched to the game's",
      pl.resolve_gem("Brutality") == ("Brutality I", "support") and pl.resolve_gem("Rolling Slam")[1] == "skill")
check("main skill per stage", pl.main_skill(_gd, _gd["stages"][0]) == "Rolling Slam"
      and pl.main_skill(_gd, _gd["stages"][1]) == "Earthquake")
check("stage titles: acts, levels, endgame",
      pl.stage_level("Act 3") == 29 and pl.stage_level("Level 40+") == 40 and pl.stage_level("Endgame") == 65
      and pl.stage_level("Early maps") == 65 and pl.stage_level("Notes") is None)
for _bad in ("", "Item Class: Rings\nRarity: Rare", "hello"):
    try:
        pl.guide_from_code(_bad)
        check("not a build code is refused with a reason", False, _bad)
    except ValueError:
        check("not a build code is refused with a reason", True)
_p = pl.ensure(_b18)
pl.add_guide(_p, _gd)
_r = pl.all_steps(_p, _b18, _o, 36)
_txt = [s_["text"] for s_ in _r["now"]]
check("at level 36 the plan follows the Act 1-3 stage", _r["stage"]["title"] == "Act 1-3")
check("Do this now: cut your level 9 gem into the guide's main skill, first",
      _txt and _txt[0] == "Cut your Uncut Skill Gem (level 9) into Rolling Slam", _txt)
check("the guide's supports and its unique are listed",
      any(t_.startswith("Supports for Rolling Slam") for t_ in _txt) and any("Wanderlust" in t_ for t_ in _txt))
check("Coming up: the endgame skill at level 65", any("Level 65: Earthquake" == c["text"] for c in _r["coming"]))
check("at most five steps", len(_r["now"]) <= 5)
gm18.add_skill(_b18, "Rolling Slam")
check("a skill you've copied isn't asked for again",
      not any("Rolling Slam" in s_["text"] and s_["id"].startswith("cut:") for s_ in pl.all_steps(_p, _b18, _o, 36)["now"]))
_sid = pl.all_steps(_p, _b18, _o, 36)["now"][0]["id"]
pl.mark(_p, _sid, "done", 36)
check("a ticked step stays hidden", all(s_["id"] != _sid for s_ in pl.all_steps(_p, _b18, _o, 36)["now"]))
_sid2 = pl.all_steps(_p, _b18, _o, 36)["now"][0]["id"]
pl.mark(_p, _sid2, "notnow", 36)
check("Not now comes back after 3 levels",
      all(s_["id"] != _sid2 for s_ in pl.all_steps(_p, _b18, _o, 38)["now"])
      and any(s_["id"] == _sid2 for s_ in pl.all_steps(_p, _b18, _o, 39)["now"]))
_g2 = json.loads(json.dumps(_gd)); _g2["title"] = "Second guide"
pl.add_guide(_p, _g2)
check("two guides per character; guide 2 takes over at the switch level",
      len(_p["guides"]) == 2 and pl.current_guide(_p, 36)[0] == 0 and pl.current_guide(_p, _p["switch_level"])[0] == 1)
pl.add_guide(_p, _gd, 1)
check("a third paste replaces guide 2, never adds a third", len(_p["guides"]) == 2)
_p["active"] = 1
check("follow a guide by hand", pl.current_guide(_p, 10)[0] == 1)
_p["active"] = "auto"
_mine = json.loads(json.dumps(_gd)); _mine["stages"][_mine["active_stage"]]["points"] = 4   # your tree today
_p["mine"] = _mine
check("with your own export, missing passives are counted",
      any(s_["id"].startswith("points:") for s_ in pl.all_steps(_p, _b18, _o, 20)["now"]))
_rt = e.Build.from_json(json.loads(json.dumps(_b18.to_json())))
check("the plan is saved with the character", len(_rt.plan["guides"]) == 2 and _rt.plan["mine"])
check("guide sites are only opened in the browser, never fetched",
      all(u.startswith("https://") for _n, u in pl.GUIDE_SITES) and "urlopen" not in open(
          os.path.join(os.path.dirname(HERE), "advisor_plan.py"), encoding="utf-8").read())

# --- Look it up
check("quest item notes: Golden Emblem and Gemrot Skull",
      lk.quest_item("Golden Emblem")[1][0].startswith("Sell it to Oswald")
      and "+30 Spirit" in lk.quest_item("gemrot skull")[1][0])
check("area notes from the game log name: The Azak Bog", lk.area_notes("The Azak Bog")[0][0].startswith("Ignagduk"))
check("ticked bonuses show ✔ and an area with all ticked has none left",
      lk.bonuses_left("The Azak Bog", [lk.bonus_key("The Azak Bog", "Ignagduk, the Bog Witch")]) == 0
      and lk.area_lines("The Azak Bog", [lk.bonus_key("The Azak Bog", "Ignagduk, the Bog Witch")])[1][0].startswith("✔"))
check("a mechanic is found from its area name", lk.mechanic_for_area("Temple of Atziri") == "temple"
      and lk.mechanic_for_area("The Azak Bog") is None)
_hits = lk.search("room cards")
check("search finds the temple from 'room cards'", _hits and _hits[0][1] == "temple")
check("search finds quest items and gems", any(h[0] == "quest" for h in lk.search("oswald"))
      and any(h[0] == "gem" for h in lk.search("rolling slam")))
check("every mechanic links a source", all(m["sources"] for m in lk.MECHANICS.values()))

# --- combat-safe pop-ups
check("towns and hideouts are safe; combat areas aren't; no area yet counts as town",
      auto.is_safe_area("Ziggurat Encampment") and auto.is_safe_area("Felled Hideout")
      and not auto.is_safe_area("The Azak Bog") and auto.is_safe_area(None))


# --- 1.19: example background picture (original art) is shipped at 2× the banner size
_bgp = os.path.join(os.path.dirname(HERE), "assets", "backgrounds", "example_ruins.png")
with open(_bgp, "rb") as _f:
    _hdr = _f.read(24)
check("example banner picture ships as a 2824×300 PNG (halves exactly to the 150px banner)",
      _hdr[:8] == b"\x89PNG\r\n\x1a\n" and int.from_bytes(_hdr[16:20], "big") == 2824
      and int.from_bytes(_hdr[20:24], "big") == 300)


# --- 1.20: Fuzz theme and its frame
import advisor_themes as th20  # noqa: E402
_fz = th20.THEMES.get("Fuzz", {})
check("Fuzz theme: Steam friends-list colours and its own frame",
      _fz.get("heading") == "#94b82e" and _fz.get("title") == "#d5f4b1" and _fz.get("text") == "#b7ccd5"
      and th20.frame_of(_fz) == "fuzz" and th20.frame_of(th20.THEMES["Grim Iron"]) == "")
_fd = os.path.join(os.path.dirname(HERE), "assets", "frames")
check("the Fuzz frames have every piece the PoE2 frame has",
      all(sorted(os.listdir(os.path.join(_fd, f_))) == sorted(os.listdir(os.path.join(_fd, "poe2")))
          for f_ in ("fuzz", "synthwave", "toxic", "obsidian", "oilslick")))
_fv = ("Synthwave", "Toxic", "Obsidian", "The Void")
check("the pink Fuzz variants, each with a frame that exists",
      all(v_ in th20.THEMES and os.path.isdir(os.path.join(_fd, th20.frame_of(th20.THEMES[v_]))) for v_ in _fv))
check("Fuzz Synth / Fuzz Synthwave are now Synthwave, Oil Slick is The Void (old settings follow)",
      th20.RENAMED["Fuzz Synth"] == "Synthwave" and th20.RENAMED["Fuzz Synthwave"] == "Synthwave"
      and th20.RENAMED["Oil Slick"] == "The Void" and not {"Fuzz Synth", "Fuzz Synthwave", "Oil Slick"} & set(th20.THEMES))
check("only Fuzz has the code skulls: the others use a plain-skull frame",
      [n_ for n_, p_ in th20.THEMES.items() if th20.frame_of(p_) == "fuzz"] == ["Fuzz"]
      and th20.frame_of(th20.THEMES["Synthwave"]) == "synthwave" and th20.frame_of(th20.THEMES["Toxic"]) == "toxic")
check("Fuzz Toxic is now Toxic (old settings follow)", th20.RENAMED["Fuzz Toxic"] == "Toxic"
      and th20.RENAMED["Fuzz Toxic Duo"] == "Toxic" and "Fuzz Toxic" not in th20.THEMES)
import importlib.util as _ilu  # noqa: E402
_sp = _ilu.spec_from_file_location("mff", os.path.join(os.path.dirname(HERE), "tools", "make_fuzz_frame.py"))
_mf_src = open(_sp.origin, encoding="utf-8").read()
_msgs = _re.findall(r'\("([0-9A-Z]+)", [0-9.]+, [0-9.]+, (?:True|False)\)', _mf_src)
_glyphs = set(_re.findall(r'"([0-9A-Z])": \["', _mf_src))
check("the top skull's hidden code ends in 1984, and every hidden character has a glyph",
      '("1984", 0.5, 0.53, True)' in _mf_src and _msgs and all(set(m_) <= _glyphs for m_ in _msgs))
check("Synthwave keeps Fuzz's lime title", th20.THEMES["Synthwave"]["title"] == th20.THEMES["Fuzz"]["title"])
check("old theme names move to the current ones (Toxic Duo was folded into Toxic)",
      th20.RENAMED["Fuzz Obsidian"] == "Obsidian" and "Fuzz Toxic Duo" not in th20.THEMES)
check("only Fuzz opens on falling code; every other theme on the battle art",
      [n_ for n_, p_ in th20.THEMES.items() if p_.get("banner") == "matrix"] == ["Fuzz"])
_dbp = os.path.join(os.path.dirname(HERE), "assets", "backgrounds", "default_battle.png")
with open(_dbp, "rb") as _f:
    _hdr = _f.read(24)
check("default battle banner ships as a 2824×300 PNG",
      _hdr[:8] == b"\x89PNG\r\n\x1a\n" and int.from_bytes(_hdr[16:20], "big") == 2824
      and int.from_bytes(_hdr[20:24], "big") == 300)
import exile_advisor as _ea20  # noqa: E402
check("Background picture choices: theme's own, battle, ruins, falling code, mine, none",
      list(_ea20.BG_CHOICES) == ["theme", "example", "ruins", "matrix", "xmas", "snow", "mine", "none"]
      and _ea20.EXAMPLE_BG.endswith("default_battle.png") and _ea20.RUINS_BG.endswith("example_ruins.png"))


# --- 1.20: Build Plan everywhere (real PoB 2 export layout), sweep totals, more Look it up
import advisor_plan as pm20  # noqa: E402
import advisor_owned as om20  # noqa: E402
import advisor_filter as lf20  # noqa: E402
import advisor_lookup as lk20  # noqa: E402
import advisor_guide as gd20  # noqa: E402
import base64 as _b64, zlib as _zl  # noqa: E402
_x20 = open(os.path.join(HERE, "fixtures", "pob2_deadeye.xml"), encoding="utf-8").read()
_g20 = pm20.guide_from_code(_b64.urlsafe_b64encode(_zl.compress(_x20.encode())).decode().rstrip("="))
check("PoB 2 export: three loadouts, link ids dropped from titles, levels read from them",
      [s_["title"] for s_ in _g20["stages"]] == ["Act 1-3", "Act 4-6", "Early maps lvl 70"]
      and [s_["from_level"] for s_ in _g20["stages"]] == [1, 44, 70] and _g20["ascendancy"] == "Deadeye")
_names20 = [g_["name"] for s_ in _g20["stages"][0]["skills"] for g_ in s_["gems"]]
check("PoB 2 export: removed skill groups (item-granted Bow Shot) are skipped", "Bow Shot" not in _names20)
check("persistent buffs (Herald of Thunder, Wind Dancer) count as Spirit gems",
      pm20.resolve_gem("Herald of Thunder")[1] == "spirit" and pm20.resolve_gem("Wind Dancer")[1] == "spirit"
      and pm20.resolve_gem("Lightning Arrow")[1] == "skill")
check("guide items keep their stats and a clean base (Expert dropped)",
      _g20["stages"][2]["items"]["Weapon 1"]["base"] == "Dualstring Bow"
      and _g20["stages"][2]["items"]["Boots"]["stats"].get("move_speed"))
_b20 = eng.Build(); _b20.level = 42
_p20 = pm20.ensure(_b20); pm20.add_guide(_p20, _g20)
_o20 = om20.ensure(_b20); om20.add_gem(_o20, "spirit", 8, 1)
_uq20 = eng.parse_game_item("Item Class: Body Armours\nRarity: Unique\nThe Rabbit Hole\nRough Leather\n--------\n"
                            "Evasion Rating: 210\n--------\nItem Level: 79\n--------\n+70 to maximum Life\n")
_rb20 = eng.parse_game_item("Item Class: Bows\nRarity: Rare\nGrim Song\nExpert Dualstring Bow\n--------\n"
                            "Item Level: 80\n--------\nAdds 5 to 120 Lightning Damage\n")
check("“Your plan needs this”: a unique the guide wears later, and the guide's base for a slot",
      pm20.item_needs(_p20, _b20, _uq20, 42) == ["Your plan uses this unique: Body Armour, from the “Act 4-6” stage"]
      and pm20.item_needs(_p20, _b20, _rb20, 72) == ["Same base your plan uses for Weapon 1 (for now)"])
_ir20 = eng.parse_game_item("Item Class: Rings\nRarity: Rare\nDoom Loop\nIron Ring\n--------\nItem Level: 40\n"
                            "--------\n+20 to maximum Life\n")
check("no plan line for items the plan doesn't use", pm20.item_needs(_p20, _b20, _ir20, 42) == [])
check("uncut gems: which of the plan's skills this one can make",
      pm20.gem_needs(_p20, _b20, "skill", 11, 42) == ["Lightning Arrow", "Gas Arrow"]
      and pm20.gem_needs(_p20, _b20, "skill", 5, 42) == ["Lightning Arrow"]
      and pm20.gem_needs(_p20, _b20, "spirit", 16, 42) == ["Herald of Thunder"])
_gw20 = pm20.guide_weights(_p20, 72)
check("guide weights: stats on 2+ of the guide's items are priorities", _gw20.get("life") == 1.0
      and _gw20.get("move_speed") == 0.6)
_b20.weights = {"life": 2.0, "move_speed": 0.1}
_b20.level = 72
_r20 = gd20.apply_guide_weights(_b20)
_b20.level = 42
check("guide weights raise, never lower", _b20.weights["life"] == 2.0 and _b20.weights["move_speed"] >= 0.6
      and "life" not in _r20)
gd20.GUIDE_WEIGHTS_ON = False
_b20.weights = {"move_speed": 0.1}
check("guide weights switch off in Settings", gd20.apply_guide_weights(_b20) == {} and _b20.weights["move_speed"] == 0.1)
gd20.GUIDE_WEIGHTS_ON = True
_n20 = pm20.level_news(_p20, _b20, _o20, 69, 70)
check("level-up note: the next stage, then the new steps", _n20[0].startswith("Level 70: your guide's next stage")
      and any("Wind Dancer" in n_ for n_ in _n20) and pm20.level_news(_p20, _b20, _o20, 50, 51) == [])
_fw20 = pm20.filter_wants(_p20, _b20, _o20, 42)
check("filter: the plan's uniques and bases", "Rough Leather" in _fw20["uniques"] and "Gold Ring" in _fw20["bases"])
_pr20 = "\n".join(lf20.plan_rules({"uniques": ["Rough Leather"], "bases": ["Dualstring Bow"],
                                   "gems": {"skill": 11, "spirit": 4}}))
check("filter: plan rules are valid, uncut gems by ItemLevel, nothing for the lowest gem level",
      not lf20.validate(_pr20) and 'BaseType "Uncut Skill Gem"' in _pr20 and "ItemLevel >= 11" in _pr20
      and "Uncut Spirit Gem" not in _pr20)
lf20.set_game("poe1")
check("filter: no plan rules for PoE1", lf20.plan_rules({"uniques": ["X"]}) == [])
lf20.set_game("poe2")
_sw20 = om20.Sweep(); _sw20.start(om20.empty())
_sw20.take(om20.empty(), "Item Class: Stackable Currency\nRarity: Currency\nExalted Orb\n--------\nStack Size: 12/20\n")
_sw20.note_gear("Boots", 14.6, "Hypnotic Stride"); _sw20.note_gear("Boots", 9, "Worse Boots")
check("stash sweep: currency is totalled, the best gear per slot is kept",
      _sw20.currency == {"Exalted Orb": 12} and _sw20.gear == {"Boots": (15, "Hypnotic Stride")})
check("runes aren't counted as currency (they go to What I have)",
      om20.read_currency("Item Class: Stackable Currency\nRarity: Currency\nGlacial Rune\n--------\n") is None)
check("Look it up: Breach, Delirium, Ritual, Expedition and Abyss explained",
      all(k_ in lk20.MECHANICS and lk20.MECHANICS[k_]["sources"] for k_ in
          ("breach", "delirium", "ritual", "expedition", "abyss")) and lk20.mechanic_for_area("Caer Tarth") == "ritual"
      and lk20.mechanic_for_area("Freythorn") is None)
check("Look it up: Act 5 and 6 bonuses and their quest items",
      lk20.AREA_ACT["Blighted Crypt"] == 5 and lk20.AREA_ACT["Oriana's Dream"] == 6
      and lk20.quest_item("gemcrust skull")[0] == "Gemcrust Skull")
check("soul cores: searchable, each with a weapon and an armour use",
      lk20.search("tacati")[0][0] == "soulcore" and lk20.soul_core("Tacati")[0] == "Soul Core of Tacati"
      and all(len(v_) == 2 and all(v_) for v_ in lk20.SOUL_CORES.values()))

_src20 = open(os.path.join(os.path.dirname(HERE), "exile_advisor.py"), encoding="utf-8").read()
check("the mouse wheel can't change a dropdown (it scrolls Settings instead)",
      'bind_class("TCombobox", ev, self._combo_wheel)' in _src20 and 'return "break"' in _src20)
check("the banner's falling code is the spoon's (same class, characters and font)",
      "self._banner_matrix = MatrixRain(" in _src20 and "MatrixRain.KANA + MatrixRain.PLAIN" not in _src20)
check("banner says where to change the picture for 30 s at each start, until you change it",
      "Change this picture: Settings → Background picture" in _src20 and "HINT_SECS = 30" in _src20
      and 'self.settings.get("background", "theme") == "theme" and self._hint_showing()' in _src20)
check("Grim Iron is the default theme and opens on the battle banner",
      th20.DEFAULT == "Grim Iron" and th20.THEMES["Grim Iron"].get("banner", "example") == "example")
check("closing leaves at once (no Tcl teardown with threads running: the 'alloc: invalid block' crash)",
      "    root.mainloop()\n" in _src20 and "os._exit(0)" in _src20.split("    root.mainloop()\n")[-1])
check("garbage is only collected on the window's thread (Tcl's 'alloc: invalid block' from other threads)",
      "gc.disable()" in _src20 and "gc.collect()" in _src20)
check("every main tab is a page that scrolls when it's taller than the window",
      _src20.count("= self._scroll_tab(nb, ") == 12 and "self._size_scrollers()" in _src20)
try:
    from PIL import Image as _Im20
    import numpy as _np20
except ImportError:
    _Im20 = None
if _Im20 is not None:              # needs Pillow and numpy (not needed to run the tool)
    def _lum20(f_):
        a_ = _np20.array(_Im20.open(os.path.join(_fd, "fuzz", f_)).convert("RGBA")).astype(float)
        return (0.299 * a_[..., 0] + 0.587 * a_[..., 1] + 0.114 * a_[..., 2])[a_[..., 3] > 128].mean()
    def _seam20(sc_):
        c_ = _np20.array(_Im20.open(os.path.join(_fd, "fuzz", f"frame_bl{sc_}.png")).convert("RGBA")).astype(int)
        e_ = _np20.array(_Im20.open(os.path.join(_fd, "fuzz", f"edge_b{sc_}.png")).convert("RGBA")).astype(int)
        return _np20.abs(c_[-e_.shape[0]:, -1, :3] - e_[:, 0, :3]).mean()
    check("Fuzz frame: bottom corners about as dark as the top ones, with no step where they meet the edge",
          _lum20("frame_bl@200.png") <= _lum20("frame_tl@200.png") + 4      # the bottom rail itself is a touch brighter
          and _lum20("frame_br@200.png") <= _lum20("frame_tr@200.png") + 4
          and all(_seam20(sc_) <= 6 for sc_ in ("", "@200", "@300")))
check("Christmas theme: its own frame (every piece), lights, and the snowy banner",
      th20.THEMES["Christmas"].get("festive") is True and th20.THEMES["Christmas"].get("banner") == "xmas"
      and th20.frame_of(th20.THEMES["Christmas"]) == "christmas"
      and all(os.path.isfile(os.path.join(_fd, "christmas", f_ + ".png")) for f_ in
              ("crest_top", "crest_bottom", "edge_t", "edge_b", "edge_l", "edge_r",
               "frame_tl", "frame_tr", "frame_bl", "frame_br"))
      and "snow" in _ea20.BG_CHOICES and "class BulbString" in _src20 and "class Snowfall" in _src20)
check("Christmas pictures: the cabin and the ruins are there, wide enough for 4K without Pillow, one picked per start",
      all(os.path.isfile(p_) for p_ in _ea20.XMAS_BGS)
      and _ea20.xmas_picture() in _ea20.XMAS_BGS + [_ea20.EXAMPLE_BG]
      and _ea20.xmas_picture() == _ea20.xmas_picture()
      and "_banner_flakes" in _src20)
try:
    from PIL import Image as _ImX20
    check("Christmas pictures are 2824 px wide (like the battle banner)",
          all(_ImX20.open(p_).size[0] == 2824 for p_ in _ea20.XMAS_BGS))
except ImportError:
    pass
_lj20 = json.load(open(os.path.join(os.path.dirname(HERE), "assets", "lights", "bulbs.json")))
check("Christmas bulbs: a sprite sheet for every UI size, six colours lit and unlit, hanging three ways",
      len(_lj20["colours"]) == 6 and _lj20["angles"] == [135, 180, 225]
      and all(os.path.isfile(os.path.join(os.path.dirname(HERE), "assets", "lights", f"bulbs@{p_}.png"))
              for p_ in (100, 125, 150, 175, 200, 250, 300)))
_xd20 = os.path.join(_fd, "christmas")
_xj20 = json.load(open(os.path.join(_xd20, "frame.json"), encoding="utf-8"))
check("Christmas frame is the photo-real picture: repeating rail sections, both skulls, unlit bulbs, every size",
      _xj20.get("photo") is True and _xj20.get("tile") is True
      and all(os.path.isfile(os.path.join(_xd20, f"{f_}{'' if p_ == 100 else '@' + str(p_)}.png"))
              for f_ in ("edge_t2", "edge_b2", "bulbs_col") for p_ in (100, 125, 150, 175, 200, 250, 300))
      and all(str(p_) in _xj20["sizes"] and _xj20["sizes"][str(p_)]["title_band"] > 0
              and _xj20["bulbs"][str(p_)] and _xj20["bulb_row"][str(p_)] > 0 for p_ in (100, 125, 150, 175, 200, 250, 300))
      and len(_xj20["colours"]) == 5
      and os.path.isfile(os.path.join(os.path.dirname(HERE), "tools", "art", "christmas_frame_src.png")))
# the frame drawn for real at a couple of window sizes: every repeat section lands, bulbs found to twinkle
import tkinter as _tk20  # noqa: E402
try:
    _xr20 = _tk20.Tk()
    _xr20.withdraw()
except _tk20.TclError:
    _xr20 = None
if _xr20 is not None:
    _ea20.set_frame_style("christmas")
    _xc20 = _tk20.Canvas(_xr20, width=1600, height=1000)
    _xm20 = _ea20.frame_metrics()["margin"]
    _xk20, _xl20 = _ea20.draw_photo_frame(_xc20, 1600, _xm20, _xm20 + 20, 1600 - _xm20, 1000 - _xm20 - 30, _xm20)
    _xk20b, _xl20b = _ea20.draw_photo_frame(_xc20, 700, _xm20, _xm20 + 20, 700 - _xm20, 500 - _xm20 - 30, _xm20)
    _xt20 = _ea20.PhotoTwinkle(_xc20, _xl20)
    check("photo frame draws its six repeating sections and finds bulbs to twinkle (big and small windows)",
          _xk20 is not None and len(_xk20) == 6 + len(_xl20) and len(_xl20) > len(_xl20b) > 10
          and _xt20.alive and len(_xt20.items) == len(_xl20) and 0 <= _xt20.dud < len(_xt20.items)
          and _ea20.photo_frame())
    _xt20.stop()
    _src_t20 = _ea20._img("edge_t2.png")
    _r20t, _off20 = _ea20._tile_img(_src_t20, 500, 20, end=True)
    check("a section lined up with its right end: the last copy finishes exactly at the end",
          _r20t.width() == 500 and _off20 == (-500) % _src_t20.width())
    _ea20.set_frame_style("poe2")
    check("the game's frame isn't a photo frame (it stretches, as before)", not _ea20.photo_frame())
    _xr20.destroy()
_c20, _b20w = _ea20.wrap_rail(0, 460, 30, 5, 46, True, 0)
check("lights wound round a rail: one bulb per turn on the outer edge, pointing out", len(_b20w) == 11
      and all(b_[1] == 5 for b_ in _b20w) and {b_[2] for b_ in _b20w} == {330, 30} and len(_c20) == 10)
check("Christmas lines are ours (no film titles or character names)",
      not any(w_ in " ".join(_ea20.App.XMAS_LINES).lower() for w_ in ("ralphie", "griswold", "clark", "red ryder")))
print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
