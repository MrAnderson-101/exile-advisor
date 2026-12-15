"""Build assets/gems/poe2_gems.json, the skill and support gem data behind the Skills tab.

Source: the RePoE PoE2 export (MIT licence), which is the game's own data files turned into JSON:
  git clone --depth 1 https://github.com/repoe-fork/poe2 repoe2
  py tools/build_gem_data.py repoe2/data

It keeps only what the Skills tab needs: each gem's name, tier (the Uncut Gem level it can be cut from),
weapon groups, tags, skill types, description, the game's own recommended supports, and for supports the
rules for which skills they work with and what they do.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "assets", "gems", "poe2_gems.json")
HIDDEN_TAGS = {"grants_active_skill", "support", "strength", "dexterity", "intelligence"}


def clean(text):
    """Game markup to plain text: '[Chain|Chaining]' -> 'Chaining', '[Lightning]' -> 'Lightning'."""
    if not text:
        return ""
    text = re.sub(r"\[([^\]|]+)\|([^\]]+)\]", r"\2", text)
    text = re.sub(r"\[([^\]]+)\]", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def stat_lines(skill):
    lines = []
    for ss in (skill.get("stat_sets") or [])[:1]:
        txt = dict((ss.get("static") or {}).get("stat_text") or {})
        lvl1 = (ss.get("per_level") or {}).get("1") or {}
        txt.update(lvl1.get("stat_text") or {})
        for v in txt.values():
            v = clean(v)
            if v and v not in lines:
                lines.append(v)
    return lines[:6]


def spirit_cost(skill):
    st = (skill.get("static") or {}).get("reservations") or {}
    if st.get("spirit"):
        return st["spirit"]
    lvl = (skill.get("per_level") or {}).get("1") or {}
    for k in ("spirit_reservation_flat", "reservation_flat_spirit"):
        if k in lvl:
            return lvl[k]
    res = lvl.get("reservations") or {}
    return res.get("spirit") or res.get("Spirit")


def main(src):
    gems = json.load(open(os.path.join(src, "skill_gems.json"), encoding="utf-8"))
    skills = json.load(open(os.path.join(src, "skills.json"), encoding="utf-8"))
    id_name = {k: (v.get("base_item") or {}).get("display_name") for k, v in gems.items()}
    out_sk, out_sup = {}, {}
    for gid, g in gems.items():
        bi = g.get("base_item") or {}
        name = bi.get("display_name")
        if not name or bi.get("release_state") != "released":
            continue
        tier = g.get("crafting_level") or 0
        granted = [skills[s] for s in g.get("grants_skills") or [] if s in skills]
        main_sk = granted[0] if granted else {}
        tags = [t for t in g.get("tags") or [] if t not in HIDDEN_TAGS]
        base = {"tier": tier, "color": g.get("color"), "weapons": g.get("crafting_types") or [], "tags": tags}
        if g["gem_type"] == "support":
            sg = main_sk.get("support_gem") or {}
            entry = dict(base, text=clean(g.get("support_text")), lines=stat_lines(main_sk),
                         allowed=sg.get("allowed_types") or [], excluded=sg.get("excluded_types") or [],
                         added=sg.get("added_types") or [], lineage=bool(g.get("is_lineage")))
            old = out_sup.get(name)
            if old is None or (tier and not old["tier"]):
                out_sup[name] = entry
        else:
            act = main_sk.get("active_skill") or {}
            types = list(act.get("types") or [])
            for extra in granted[1:]:                      # meta gems grant a second skill
                for t in (extra.get("active_skill") or {}).get("types") or []:
                    if t not in types:
                        types.append(t)
            entry = dict(base, kind=g["gem_type"], types=types, desc=clean(act.get("description")),
                         rec=[id_name[r] for r in g.get("recommended_supports") or [] if id_name.get(r)])
            cost = spirit_cost(main_sk)
            if cost:
                entry["spirit"] = cost
            old = out_sk.get(name)
            if old is None or (tier and not old["tier"]):
                out_sk[name] = entry
    version = ""
    try:
        with open(os.path.join(src, "..", "version.txt"), encoding="utf-8") as f:
            version = f.read().strip()
    except OSError:
        pass
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"game": "poe2", "version": version, "skills": out_sk, "supports": out_sup}, f,
                  ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print(f"{OUT}: {len(out_sk)} skills, {len(out_sup)} supports")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "repoe2/data")
