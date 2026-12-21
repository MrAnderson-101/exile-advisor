"""Build Plan: turn a guide's Path of Building code into a short, ordered list of what to do now.

Where builds come from
    A Path of Building (PoB) code the player pastes: Exile Advisor decodes it itself (base64 + zlib +
    XML), so PoB doesn't need to be installed and nothing depends on PoB's servers. Path of Building is
    open source (MIT). Guide sites (Maxroll, Mobalytics...) are never fetched: the player copies the
    guide's PoB code and pastes it. A pobb.in link is fetched only when the player pastes one.

What it stores (build.plan, per character, in our own format)
    {"guides": [guide, guide], "active": "auto"|0|1, "switch_level": int, "mine": guide or None,
     "done": [step ids], "notnow": {step id: level when hidden}}
    A guide: {"title", "class", "ascendancy", "level", "stages": [stage...], "active_stage", "added"}
    A stage: {"title", "from_level", "skills": [{"label", "main", "gems": [{"name", "level", "kind"}]}],
              "items": {slot: {"name", "base", "rarity"}}, "points": int}
"""
import re
import time
import xml.etree.ElementTree as ET

import advisor_engine as eng
import advisor_gems as gems
import advisor_owned as owned_mod

MAX_GUIDES = 2
MAX_STEPS = 5
# Roughly the character level each PoE2 act starts at (1.0). Used only to read "Act 3"-style stage titles.
ACT_LEVEL = {1: 1, 2: 15, 3: 29, 4: 44, 5: 56, 6: 62}
ENDGAME_LEVEL = 65
GUIDE_SITES = [("Maxroll", "https://maxroll.gg/poe2/build-guides"),
               ("Mobalytics", "https://mobalytics.gg/poe-2/builds")]


# ---------------------------------------------------------------- reading a PoB code
def resolve_gem(name: str):
    """A PoB gem name -> (our name, kind 'skill'|'support'|'spirit') or (name, '') if unknown.
    PoB writes supports with or without a tier ('Brutality', 'Brutality I') and sometimes with 'Support'."""
    raw = (name or "").strip()
    tries = [raw, re.sub(r"\s+Support$", "", raw, flags=re.I)]
    tries += [t + " I" for t in list(tries)]
    for t in tries:
        n, e, kind = gems.find(t)
        if n:
            if kind == "skill" and ((e or {}).get("kind") == "spirit" or is_persistent(e)):
                return n, "spirit"
            return n, kind
    return raw, ""


def is_persistent(entry) -> bool:
    """A persistent buff (Heralds, Wind Dancer, Ghost Dance...): these reserve Spirit and are cut from Uncut
    Spirit Gems. The gem data marks meta gems as 'spirit'; buffs are 'active' with a 'While active' text."""
    d = (entry or {}).get("desc") or ""
    return d.startswith("While active")


_LINK_ID = re.compile(r"\s*\{[\d,\s]+\}\s*$")


def clean_title(t: str) -> str:
    """PoB 2's loadout titles can end in a link id ('Act 1-3 {1}'): drop it."""
    return _LINK_ID.sub("", t or "").strip()


def stage_level(title: str) -> int | None:
    """'Act 1-3' -> 1, 'Level 40+' -> 40, 'lvl 70 endgame' -> 70, 'Endgame' -> 65, 'Early maps' -> 65."""
    t = (title or "").lower()
    m = re.search(r"(?:level|lvl|lv|lvl\.)\s*(\d{1,3})", t)
    if m:
        return int(m.group(1))
    m = re.search(r"\bact\s*(\d)", t)
    if m:
        return ACT_LEVEL.get(int(m.group(1)), 1)
    if re.search(r"interlude", t):
        return ACT_LEVEL[5]
    if re.search(r"end\s*game|maps?\b|atlas|t\d+\s*maps?|red maps|pinnacle|bossing", t):
        return ENDGAME_LEVEL
    m = re.match(r"\s*(\d{1,3})\s*(?:-|–|to)\s*(\d{1,3})", t)
    if m and int(m.group(1)) <= 100:
        return int(m.group(1))
    if re.search(r"campaign|leveling|levelling|early|start", t):
        return 1
    return None


def _skills(skill_parent) -> list:
    out = []
    for i, sk in enumerate(skill_parent.findall("Skill"), 1):
        if sk.get("enabled", "true") == "false" or sk.get("removed") == "true":
            continue
        gl = []
        for ge in sk.findall("Gem"):
            if ge.get("enabled", "true") == "false":
                continue
            nm = ge.get("nameSpec") or ge.get("name") or ""
            if not nm:
                continue
            name, kind = resolve_gem(nm)
            if not kind:
                kind = "support" if "Support" in (ge.get("gemId") or ge.get("skillId") or "") else "skill"
            try:
                lvl = int(ge.get("level") or 0)
            except ValueError:
                lvl = 0
            gl.append({"name": name, "level": lvl, "kind": kind})
        if gl:
            out.append({"index": i, "label": sk.get("label") or "", "gems": gl,
                        "slot": sk.get("slot") or "", "main": False})
    return out


def parse_pob(xml_text: str) -> dict:
    """PoB XML -> a guide (our format). Raises ValueError if it isn't a PoB build."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise ValueError(f"not a Path of Building build ({e})")
    if not root.tag.startswith("PathOfBuilding"):
        raise ValueError("not a Path of Building build")
    be = root.find("Build")
    cls = asc = ""
    level = 1
    main_group = 1
    if be is not None:
        cls = be.get("className") or ""
        asc = be.get("ascendClassName") or ""
        if asc in ("None", "none"):
            asc = ""
        try:
            level = int(be.get("level") or 1)
            main_group = int(be.get("mainSocketGroup") or 1)
        except ValueError:
            pass
    # skills: one list per skill set (PoE2 PoB keeps levelling stages as sets)
    skills_el = root.find("Skills")
    skill_sets = []
    active_skill = 0
    if skills_el is not None:
        sets = skills_el.findall("SkillSet")
        if sets:
            for i, s in enumerate(sets):
                skill_sets.append((clean_title(s.get("title")), _skills(s)))
                if s.get("id") == skills_el.get("activeSkillSet"):
                    active_skill = i
        else:
            skill_sets.append(("", _skills(skills_el)))
    # items
    items_el = root.find("Items")
    item_sets = []
    active_items = 0
    if items_el is not None:
        items = {}
        for ie in items_el.findall("Item"):
            try:
                it = eng.parse_pob_item(ie.text or "")
                st = {k: round(v, 1) for k, v in eng.scored_stats(it).items() if v}
                items[ie.get("id")] = {"name": it.name or it.base, "base": eng._TIER_PREFIX.sub("", it.base).strip()
                                       if it.base else "", "rarity": it.rarity, "class": it.item_class, "stats": st}
            except Exception:
                continue
        sets = items_el.findall("ItemSet") or [items_el]
        for i, s in enumerate(sets):
            slots = {}
            for sl in s.findall("Slot"):
                iid = sl.get("itemId")
                if iid and iid != "0" and iid in items:
                    slots[sl.get("name")] = items[iid]
            item_sets.append((clean_title(s.get("title")), slots))
            if s.get("id") == items_el.get("activeItemSet"):
                active_items = i
    # passive tree specs
    tree_el = root.find("Tree")
    specs = []
    active_spec = 0
    if tree_el is not None:
        for i, sp in enumerate(tree_el.findall("Spec")):
            nodes = [n for n in (sp.get("nodes") or "").split(",") if n.strip()]
            specs.append((clean_title(sp.get("title")), len(nodes)))
            if str(i + 1) == (tree_el.get("activeSpec") or "1"):
                active_spec = i
    n = max(len(skill_sets), len(item_sets), len(specs), 1)

    def pick(lst, i, active):
        if not lst:
            return ("", {} if lst is item_sets else ([] if lst is skill_sets else 0))
        if len(lst) == n:
            return lst[i]
        return lst[active] if len(lst) == 1 or i >= len(lst) else lst[min(i, len(lst) - 1)]

    stages = []
    for i in range(n):
        st_title, sk = pick(skill_sets, i, active_skill)
        it_title, its = pick(item_sets, i, active_items)
        sp_title, pts = pick(specs, i, active_spec)
        title = st_title or sp_title or it_title or (f"Stage {i + 1}" if n > 1 else "Build")
        sk = [dict(s) for s in sk]
        if sk:
            idx = next((j for j, s in enumerate(sk) if s["index"] == main_group), None)
            if idx is None:
                idx = next((j for j, s in enumerate(sk) if any(g["kind"] == "skill" for g in s["gems"])), 0)
            sk[idx]["main"] = True
        stages.append({"title": title, "from_level": stage_level(title) or stage_level(sp_title)
                       or stage_level(it_title), "skills": sk, "items": its, "points": pts})
    # stages without a level in their title: keep PoB's order, fill gaps between known levels
    known = [s["from_level"] for s in stages if s["from_level"] is not None]
    if not known:
        for s in stages:
            s["from_level"] = None
    active = max(active_skill, active_items, active_spec) if n > 1 else 0
    main = main_skill({"stages": stages}, stages[active] if stages else None)
    name = main or "Build"
    return {"title": f"{name} {asc or cls}".strip(), "class": cls, "ascendancy": asc, "level": level,
            "stages": stages, "active_stage": active, "added": time.strftime("%Y-%m-%d")}


def guide_from_code(code: str) -> dict:
    """A PoB code (or pobb.in link) -> a guide. ValueError with a plain reason if it isn't one."""
    code = (code or "").strip()
    if not code or code.startswith("Item Class:") or len(code) < 40:
        raise ValueError("copy the guide's Path of Building code first (most guides have a Copy PoB / "
                         "Export to PoB button)")
    try:
        xml_text = eng.decode_pob_code(code)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f"that doesn't look like a Path of Building code ({e.__class__.__name__})")
    return parse_pob(xml_text)


# ---------------------------------------------------------------- picking what to follow
def ensure(build) -> dict:
    p = getattr(build, "plan", None)
    if not isinstance(p, dict):
        p = {}
    p.setdefault("guides", [])
    p.setdefault("active", "auto")
    p.setdefault("switch_level", 0)
    p.setdefault("mine", None)
    p.setdefault("done", [])
    p.setdefault("notnow", {})
    build.plan = p
    return p


def add_guide(plan: dict, guide: dict, slot: int | None = None) -> int:
    """Keep up to two guides. slot None = the first free one (or replace the second). Returns the slot."""
    gl = plan["guides"]
    if slot is None:
        slot = len(gl) if len(gl) < MAX_GUIDES else MAX_GUIDES - 1
    slot = max(0, min(MAX_GUIDES - 1, slot))
    if slot < len(gl):
        gl[slot] = guide
    else:
        gl.append(guide)
        slot = len(gl) - 1
    plan["done"], plan["notnow"] = [], {}
    plan.pop("stage_pick", None)
    if len(plan["guides"]) == 2 and not plan.get("switch_level"):
        lv = [s["from_level"] for s in plan["guides"][1]["stages"] if s.get("from_level")]
        plan["switch_level"] = min(lv) if lv and min(lv) > 1 else ENDGAME_LEVEL
    return slot


def remove_guide(plan: dict, slot: int):
    if 0 <= slot < len(plan["guides"]):
        plan["guides"].pop(slot)
    plan["active"] = "auto"
    plan["done"], plan["notnow"] = [], {}


def current_guide(plan: dict, level: int):
    """(index, guide) being followed: picked by hand, or guide 2 once you reach the switch level."""
    gl = plan.get("guides") or []
    if not gl:
        return None, None
    a = plan.get("active", "auto")
    if isinstance(a, int) and 0 <= a < len(gl):
        return a, gl[a]
    if len(gl) > 1 and plan.get("switch_level") and level >= int(plan["switch_level"]):
        return 1, gl[1]
    return 0, gl[0]


def current_stage(guide: dict, level: int, pick: int | None = None):
    """(index, stage) for your level: the last stage whose level you've reached. Stages with no level in
    their title follow PoB's own active set."""
    st = guide.get("stages") or []
    if not st:
        return None, None
    if pick is not None and 0 <= pick < len(st):
        return pick, st[pick]
    lv = [(i, s["from_level"]) for i, s in enumerate(st) if s.get("from_level") is not None]
    if lv:
        ok = [i for i, l in lv if l <= max(1, level)]
        i = ok[-1] if ok else lv[0][0]
        return i, st[i]
    i = min(guide.get("active_stage", 0), len(st) - 1)
    return i, st[i]


def main_skill(guide: dict, stage: dict | None) -> str:
    if not stage:
        return ""
    for s in stage.get("skills", []):
        if s.get("main"):
            g = next((g for g in s["gems"] if g["kind"] == "skill"), None)
            if g:
                return g["name"]
    for s in stage.get("skills", []):
        g = next((g for g in s["gems"] if g["kind"] == "skill"), None)
        if g:
            return g["name"]
    return ""


def gem_tier(name: str) -> int:
    n, e, kind = gems.find(name)
    return int((e or {}).get("tier") or 0)


# ---------------------------------------------------------------- the steps
def _step(sid, prio, text, why="", kind="tip"):
    return {"id": sid, "prio": prio, "text": text, "why": why, "kind": kind}


def all_steps(plan: dict, build, owned: dict, level: int | None = None) -> dict:
    """Everything the plan could ask for, sorted. {'now': [...], 'coming': [...], 'guide', 'stage', 'main'}.
    Steps marked Done or Not now are left out (a Not now step comes back after you gain 3 levels)."""
    level = int(level or getattr(build, "level", 1) or 1)
    gi, guide = current_guide(plan, level)
    res = {"now": [], "coming": [], "guide": guide, "guide_index": gi, "stage": None, "stage_index": None,
           "main": ""}
    if not guide:
        return res
    si, stage = current_stage(guide, level, plan.get("stage_pick"))
    res["stage"], res["stage_index"] = stage, si
    main = main_skill(guide, stage)
    res["main"] = main
    mine = set((getattr(build, "gems", {}) or {}).get("skills", []))
    steps, coming = [], []

    # 1. danger first (resistances, unspent points): the same checks as the coach
    try:
        import advisor_coach as coach
        for kind, text in coach.coach_steps(build, limit=3):
            if kind == "fix" and ("resistance" in text or "unspent" in text):
                steps.append(_step("danger:" + text.split(":")[0], 100, text, kind="danger"))
    except Exception:
        pass

    # 2. main skill, then 3. other skills and buffs: missing ones, and the gem to cut for each
    for grp in (stage or {}).get("skills", []):
        for g in grp["gems"]:
            if g["kind"] not in ("skill", "spirit"):
                continue
            name = g["name"]
            is_main = grp.get("main") and name == main
            if name in mine:
                continue
            tier = gem_tier(name)
            uk = "spirit" if g["kind"] == "spirit" else "skill"
            lo = owned_mod.GEM_ROWS[uk][1]
            have = owned_mod.gems_at_least(owned, uk, max(tier, lo)) if tier or uk == "spirit" else \
                owned_mod.best_gem(owned, uk)
            prio = 90 if is_main else (70 if uk == "spirit" else 60)
            label = "your main skill" if is_main else ("a buff" if uk == "spirit" else "a skill")
            if have:
                steps.append(_step(f"cut:{name}", prio,
                                   f"Cut your Uncut {uk.title()} Gem (level {have}) into {name}",
                                   f"the guide uses it as {label}; you have one that can make it", "do"))
            elif tier and tier > max(owned_mod.best_gem(owned, uk), 0) and tier > _drop_level_for(level, uk):
                coming.append(_step(f"wait:{name}", prio, f"{name}: needs an Uncut {uk.title()} Gem of level "
                                    f"{tier}+", f"the guide's {label}; they drop from about character level "
                                    f"{_char_level_for(tier, uk)}"))
            else:
                steps.append(_step(f"find:{name}", prio - 20,
                                   f"Get {name}: an Uncut {uk.title()} Gem of level {max(tier, lo)}+ makes it",
                                   f"the guide uses it as {label}. Ctrl+C your skill gems so I know what you have",
                                   "find"))

    # 4. supports for the main skill (we don't see your socketed supports, so list the guide's set once)
    main_grp = next((s for s in (stage or {}).get("skills", []) if s.get("main")), None)
    if main_grp:
        sups = [g["name"] for g in main_grp["gems"] if g["kind"] == "support"]
        if sups:
            best_sup = owned_mod.best_gem(owned, "support")
            need = max((gem_tier(s) for s in sups), default=0)
            extra = ""
            if best_sup:
                extra = f" You have Uncut Support Gems up to level {best_sup}" + \
                        ("." if best_sup >= need else f"; the highest one here needs level {need}.")
            steps.append(_step(f"supports:{main}:{','.join(sups)}", 50,
                               f"Supports for {main}: " + ", ".join(sups),
                               "check they're all socketed in the Skills panel." + extra, "check"))

    # 5. passive points against your own export, if you pasted one
    mine_g = plan.get("mine")
    if mine_g and stage:
        _mi, my_stage = current_stage(mine_g, level, mine_g.get("active_stage"))
        if my_stage and stage.get("points") and my_stage.get("points") is not None:
            gap = stage["points"] - my_stage["points"]
            if gap >= 3:
                steps.append(_step(f"points:{stage['points']}", 45,
                                   f"The guide's tree at this stage has about {gap} more passives than yours",
                                   "open both in PoB to see which; usually the next notables along the guide's path",
                                   "do"))

    # 6. empty sockets on worn gear -> runes you own
    try:
        import advisor_guide as guide_mod
        runes = sorted(n for n in owned.get("items", {}) if "Rune" in n)
        for tip in guide_mod.socket_tips(build)[:2]:
            have = f" You have: {', '.join(runes[:3])}." if runes else ""
            steps.append(_step("socket:" + tip[:30], 40, tip, ("free power." + have).strip(), "do"))
    except Exception:
        pass

    # 7. gear: uniques the guide wears that you don't
    worn = getattr(build, "slots", {}) or {}
    for slot, it in ((stage or {}).get("items") or {}).items():
        if (it.get("rarity") or "").lower() != "unique" or slot.startswith(("Flask", "Charm")):
            continue
        cur = worn.get(slot)
        if cur is not None and (cur.name == it["name"] or cur.display.startswith(it["name"])):
            continue
        steps.append(_step(f"gear:{slot}:{it['name']}", 30, f"{slot}: the guide uses {it['name']}",
                           f"a unique ({it.get('base') or it.get('class', '')}); check the trade site or keep "
                           "an eye out", "find"))

    # level-locked gems later in this guide
    for st in guide.get("stages", []):
        fl = st.get("from_level")
        if fl and fl > level:
            for grp in st.get("skills", []):
                for g in grp["gems"]:
                    if g["kind"] in ("skill", "spirit") and g["name"] not in mine and \
                            not any(c["id"].endswith(":" + g["name"]) for c in coming + steps):
                        coming.append(_step(f"later:{g['name']}", 10, f"Level {fl}: {g['name']}",
                                            f"from the guide's “{st['title']}” stage"))
            break

    done = set(plan.get("done", []))
    notnow = plan.get("notnow", {})
    keep = [s for s in steps if s["id"] not in done
            and not (s["id"] in notnow and level < int(notnow[s["id"]]) + 3)]
    keep.sort(key=lambda s: -s["prio"])
    seen, out = set(), []
    for s in keep:
        if s["id"] not in seen:
            seen.add(s["id"])
            out.append(s)
    res["now"] = out[:MAX_STEPS]
    res["coming"] = coming[:6]
    return res


def _drop_level_for(char_level: int, kind: str) -> int:
    """Uncut gem level that drops around this character level (normal monsters, area level ≈ character level).
    From the wiki's drop-level table up to area level 53 (skill gems 13, supports 4); above that drops are
    weighted and several levels can drop, so the later rows are rough. Only used for "Coming up" hints."""
    table = [(1, 1), (4, 2), (7, 3), (11, 4), (15, 5), (19, 6), (23, 7), (27, 8), (32, 9), (37, 10), (42, 11),
             (47, 12), (53, 13), (58, 14), (62, 15), (66, 16), (72, 17), (78, 18), (81, 19), (83, 20)]
    sup = [(1, 1), (16, 2), (33, 3), (45, 4), (65, 5)]
    rows = sup if kind == "support" else table
    lvl = 1
    for area, gl in rows:
        if char_level >= area:
            lvl = gl
    return lvl


def _char_level_for(gem_level: int, kind: str) -> int:
    """The character (area) level where uncut gems of this level start dropping."""
    for cl in range(1, 101):
        if _drop_level_for(cl, kind) >= gem_level:
            return cl
    return 83


def mark(plan: dict, step_id: str, how: str, level: int):
    """how: 'done' or 'notnow'."""
    if how == "done":
        if step_id not in plan["done"]:
            plan["done"].append(step_id)
            plan["done"] = plan["done"][-200:]
    else:
        plan["notnow"][step_id] = int(level)


def summary(guide: dict) -> str:
    if not guide:
        return ""
    st = guide.get("stages") or []
    bits = [guide.get("ascendancy") or guide.get("class") or "", f"{len(st)} stage{'s' if len(st) != 1 else ''}"]
    return " · ".join(b for b in bits if b)


# ---------------------------------------------------------------- the plan, used elsewhere
def _later_stages(guide: dict, level: int, pick=None):
    """The stage you're on and the ones after it, in order."""
    st = guide.get("stages") or []
    si, _stage = current_stage(guide, level, pick)
    return list(enumerate(st))[si or 0:]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def item_needs(plan: dict, build, item, level: int | None = None) -> list:
    """What your Build Plan says about a copied item: ['Your plan uses this: Helmet, “Act 4” stage', ...].
    Uniques match by name (this stage or a later one), rares and normals by the exact base the guide's
    item in that slot uses. Empty when there's no plan or no match."""
    if not plan or not item:
        return []
    level = int(level or getattr(build, "level", 1) or 1)
    _gi, guide = current_guide(plan, level)
    if not guide:
        return []
    worn = getattr(build, "slots", {}) or {}
    rarity = (item.rarity or "").lower()
    name, base = _norm(item.name), _norm(eng._TIER_PREFIX.sub("", item.base or "").strip())
    out, seen = [], set()
    stages = _later_stages(guide, level, plan.get("stage_pick"))
    for si, stage in stages:
        when = "for now" if si == stages[0][0] else f"from the “{stage.get('title') or 'later'}” stage"
        for slot, it in (stage.get("items") or {}).items():
            if slot.startswith(("Flask", "Charm")) or slot in seen:
                continue
            g_rar = (it.get("rarity") or "").lower()
            cur = worn.get(slot)
            if rarity == "unique" and g_rar == "unique" and name and _norm(it.get("name")) == name:
                if cur is not None and _norm(cur.name) == name:
                    continue                                       # you already wear it
                seen.add(slot)
                out.append(f"Your plan uses this unique: {slot}, {when}")
            elif rarity in ("rare", "magic", "normal") and g_rar != "unique" and base and \
                    _norm(it.get("base")) == base:
                seen.add(slot)
                out.append(f"Same base your plan uses for {slot} ({when})")
        if len(out) >= 2:
            break
    return out[:2]


def gem_needs(plan: dict, build, kind: str, gem_level: int, level: int | None = None) -> list:
    """Skills your plan wants (this stage, then the next) that an Uncut gem of this kind and level can become
    and that you don't have yet. kind: 'skill' | 'spirit' | 'support'."""
    if not plan:
        return []
    level = int(level or getattr(build, "level", 1) or 1)
    _gi, guide = current_guide(plan, level)
    if not guide:
        return []
    mine = set((getattr(build, "gems", {}) or {}).get("skills", []))
    out = []
    for _si, stage in _later_stages(guide, level, plan.get("stage_pick"))[:2]:
        for grp in stage.get("skills", []):
            for g in grp["gems"]:
                gk = g["kind"] if g["kind"] in ("skill", "spirit", "support") else "skill"
                if gk != kind or g["name"] in mine or g["name"] in out:
                    continue
                if gem_tier(g["name"]) <= int(gem_level):
                    out.append(g["name"])
    return out[:4]


def guide_weights(plan: dict, level: int) -> dict:
    """Stat weights from the gear your guide wears at this stage: a stat on 2+ of its items counts as a
    priority (1.0), on one item as a nice-to-have (0.6). Only stats the item scorer knows. Empty without a
    plan or for guides saved before 1.20 (no stats stored)."""
    if not plan:
        return {}
    _gi, guide = current_guide(plan, level)
    if not guide:
        return {}
    _si, stage = current_stage(guide, level, plan.get("stage_pick"))
    seen = {}
    for slot, it in ((stage or {}).get("items") or {}).items():
        if slot.startswith(("Flask", "Charm")):
            continue
        for k in (it.get("stats") or {}):
            if k in eng.STATS:
                seen[k] = seen.get(k, 0) + 1
    return {k: (1.0 if n >= 2 else 0.6) for k, n in seen.items()}


def level_news(plan: dict, build, owned: dict, old: int, new: int) -> list:
    """What changed in your plan going from level old to new: the guide you follow, its stage, and steps
    that are new at this level. Short lines for a toast; empty if nothing changed."""
    if not plan or not plan.get("guides") or new <= old:
        return []
    out = []
    go, gold = current_guide(plan, old)
    gn, gnew = current_guide(plan, new)
    if gn != go and gnew:
        out.append(f"Level {new}: switch to guide {gn + 1}, {gnew.get('title', '')}")
    elif gnew:
        so, _ = current_stage(gnew, old, plan.get("stage_pick"))
        sn, stn = current_stage(gnew, new, plan.get("stage_pick"))
        if sn != so and stn:
            out.append(f"Level {new}: your guide's next stage, “{stn.get('title', '')}”")
    try:
        before = {s["id"] for s in all_steps(plan, build, owned, old)["now"]}
        for s in all_steps(plan, build, owned, new)["now"]:
            if s["id"] not in before and s.get("kind") in ("do", "find"):
                out.append(s["text"])
    except Exception:
        pass
    return out[:3]


def filter_wants(plan: dict, build, owned: dict, level: int | None = None) -> dict:
    """What the loot filter should highlight for your plan: {'uniques': [base types of uniques you still
    need], 'bases': [base types of the guide's rares you don't wear], 'gems': {'skill': min level, ...}}."""
    out = {"uniques": [], "bases": [], "gems": {}}
    if not plan:
        return out
    level = int(level or getattr(build, "level", 1) or 1)
    _gi, guide = current_guide(plan, level)
    if not guide:
        return out
    worn = getattr(build, "slots", {}) or {}
    worn_bases = {_norm(eng._TIER_PREFIX.sub("", it.base or "").strip()) for it in worn.values()}
    worn_names = {_norm(it.name) for it in worn.values()}
    for _si, stage in _later_stages(guide, level, plan.get("stage_pick"))[:2]:
        for slot, it in (stage.get("items") or {}).items():
            if slot.startswith(("Flask", "Charm")) or not it.get("base"):
                continue
            if (it.get("rarity") or "").lower() == "unique":
                if _norm(it.get("name")) not in worn_names and it["base"] not in out["uniques"]:
                    out["uniques"].append(it["base"])
            elif _norm(it["base"]) not in worn_bases and it["base"] not in out["bases"]:
                out["bases"].append(it["base"])
    try:
        res = all_steps(plan, build, owned, level)
        for s in res["now"] + res["coming"]:
            m = re.match(r"(?:cut|find|wait|later):(.+)$", s["id"])
            if not m:
                continue
            name, kind = resolve_gem(m.group(1))
            kind = kind if kind in ("skill", "spirit") else "skill"
            t = max(gem_tier(name), owned_mod.GEM_ROWS[kind][1])
            if s["id"].startswith("cut:"):
                continue                                 # you already own one that makes it
            if t and (kind not in out["gems"] or t < out["gems"][kind]):
                out["gems"][kind] = t
    except Exception:
        pass
    return out
