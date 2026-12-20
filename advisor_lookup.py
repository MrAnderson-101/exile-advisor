"""Look it up: short answers to the questions that send players to Google mid-run.

Quest items (Ctrl+C), areas (from the game log) and mechanics, plus a search box over all of it and the
skill gem data. Every note is written in our own words from public facts, checked against the sources
listed with it, and links to them. Wiki text is never copied (its CC BY-NC-SA licence doesn't fit this
project's MIT licence). Checked for PoE2 1.0 in December 2026.
"""
import re
from urllib.parse import quote_plus

SRC_PERMANENT = ("Permanent rewards list (ConquestCapped)",
                 "https://conquestcapped.com/guides/path-of-exile-2/permanent-stats/")
SRC_WIKI_REWARDS = ("Quest rewards (PoE2 wiki)", "https://www.poe2wiki.net/wiki/List_of_quest_rewards")
SRC_TEMPLE = ("Temple of Atziri (PoE2 wiki)", "https://www.poe2wiki.net/wiki/Temple_of_Atziri")
SRC_GEMS = ("Uncut gems (PoE2 wiki)", "https://www.poe2wiki.net/wiki/Uncut_gem")
SRC_SOUL = ("Soul Cores (PoE2 wiki)", "https://www.poe2wiki.net/wiki/Soul_Core")
SRC_RUNES = ("Runes and Soul Cores (Maxroll)", "https://maxroll.gg/poe2/resources/runes-and-soul-cores")


def wiki_search(text: str) -> str:
    return "https://www.poe2wiki.net/index.php?search=" + quote_plus(text)


# ---------------------------------------------------------------- quest items
# name -> (what to do with it, where, worth it?)
QUEST_ITEMS = {
    "Golden Emblem": ("Sell it to Oswald (vendor menu) for 6,000 gold.", "Ziggurat Encampment, Act 3",
                      "Yes: easy gold."),
    "Head of the Winter Wolf": ("Use it (right-click) for +10% Cold Resistance, for good.",
                                "Drops from Beira of the Rotten Pack, Clearfell (Act 1)", "Always."),
    "Gembloom Skull": ("Use it (right-click) for +30 Spirit, for good.",
                       "Drops from the King in the Mists, Freythorn (Act 1)", "Always: Spirit runs your buffs."),
    "Candlemass' Essence": ("Use it (right-click) for +20 maximum Life, for good.",
                            "Drops from Candlemass, Ogham Manor (Act 1)", "Always."),
    "Una's Lute": ("Bring it back to Una for +2 passive points.", "A hut in the Ogham Farmlands village (Act 1)",
                   "Always."),
    "Final Letter": ("Deliver it to Shambrin for +2 passive points.", "Looted from Fallen Dekhara, Deshar (Act 2)",
                     "Always."),
    "Sun Clan Relic": ("Place it on the Relic Altar with the Kabala Clan Relic: +1 Charm Slot and a choice of "
                       "more charm charges or longer charm effects.", "Relic Altar, The Valley of the Titans "
                       "(Act 2)", "Always."),
    "Kabala Clan Relic": ("Place it on the Relic Altar with the Sun Clan Relic: +1 Charm Slot and a choice of "
                          "more charm charges or longer charm effects.", "Relic Altar, The Valley of the Titans "
                          "(Act 2)", "Always."),
    "Corpse-snake Venom": ("Bring it to Servi and pick one for good: stun threshold, elemental ailment threshold, "
                           "or mana regeneration.", "Found in the Venom Crypts (Act 3)",
                           "Always. Most attack builds take stun threshold."),
    "Gemrot Skull": ("Use it (right-click) for +30 Spirit, for good.",
                     "Drops from Ignagduk, the Bog Witch, The Azak Bog (Act 3)", "Always."),
    "Small Soul Core": ("It opens Blackjaw's room. Kill him for the Flame Core.",
                        "Jiquani's Machinarium (Act 3)", "Yes: leads to +10% Fire Resistance."),
    "Flame Core": ("Use it (right-click) for +10% Fire Resistance, for good.",
                   "Drops from Blackjaw, Jiquani's Machinarium (Act 3)", "Always."),
    "Sacrificial Heart": ("Place it on the Blood Sacrifice altar for +2 passive points.",
                          "Drops from Vaal enemies; the altar is in Aggorat, in the past (Act 3)", "Always."),
    "Silver Coin": ("Give it to Navali after Yama the White's Trial of the Ancestors: +2 passive points.",
                    "Halls of the Dead (Act 4)", "Always."),
    "Shark Fin": ("Bring it to Kaimana and choose Kaom's Lesson or Rakiata's Lesson.",
                  "Drops from the Great White One, Whakapanu Island (Act 4)", "Always."),
}

# ---------------------------------------------------------------- areas
# area name (as the game log writes it) -> [(what, how, reward)]
AREAS = {
    "Clearfell": [("Beira of the Rotten Pack", "kill her and use the Head of the Winter Wolf", "+10% Cold Resistance")],
    "The Hunting Grounds": [("Crowbell", "in the side area with the pit arena", "+2 passive points")],
    "Freythorn": [("The King in the Mists", "activate the Ritual Altars, kill him, use the Gembloom Skull",
                   "+30 Spirit")],
    "Ogham Farmlands": [("Una's Lute", "in a village hut; bring it to Una", "+2 passive points")],
    "Ogham Manor": [("Candlemass", "read the Psalm of Madness, kill him, use Candlemass' Essence", "+20 maximum Life")],
    "Keth": [("Kabala, Constrictor Queen", "in her underground pit", "+2 passive points")],
    "Deshar": [("The Final Letter", "loot it from Fallen Dekhara and take it to Shambrin", "+2 passive points")],
    "The Spires of Deshar": [("Sisters of Garukhan shrine", "pray at it", "+10% Lightning Resistance")],
    "The Valley of the Titans": [("Relic Altar", "place the Sun Clan and Kabala Clan Relics",
                                  "+1 Charm Slot, plus a charm bonus of your choice")],
    "Jungle Ruins": [("Mighty Silverfist", "kill him", "+2 passive points")],
    "The Venom Crypts": [("Corpse-snake Venom", "find it and bring it to Servi",
                          "pick one: stun threshold, ailment threshold or mana regeneration")],
    "The Azak Bog": [("Ignagduk, the Bog Witch", "kill her and use the Gemrot Skull", "+30 Spirit")],
    "Jiquani's Machinarium": [("Blackjaw", "open his room with a Small Soul Core, kill him, use the Flame Core",
                               "+10% Fire Resistance")],
    "Aggorat": [("Blood Sacrifice altar", "in the past: place a Sacrificial Heart from Vaal enemies",
                 "+2 passive points")],
    "Journey's End": [("Omniphobia, Fear Manifest", "kill it, then talk to Tujen", "+2 passive points")],
    "Halls of the Dead": [("Yama the White", "kill him, do the Trial of the Ancestors, give his Silver Coin to Navali",
                           "+2 passive points"),
                          ("Three Tests of Strength", "pass all three", "a tattoo: +5 attribute or +5% resistance")],
    "Eye of Hinekora": [("The Silent Hall", "near the end of the zone", "+5% maximum Mana")],
    "Abandoned Prison": [("Goddess of Justice", "in the Chapel", "pick: 30% more Life or Mana flask recovery")],
    "Whakapanu Island": [("The Great White One", "kill it, bring the Shark Fin to Kaimana",
                          "Kaom's Lesson or Rakiata's Lesson")],
}
AREA_ACT = {"Clearfell": 1, "The Hunting Grounds": 1, "Freythorn": 1, "Ogham Farmlands": 1, "Ogham Manor": 1,
            "Keth": 2, "Deshar": 2, "The Spires of Deshar": 2, "The Valley of the Titans": 2,
            "Jungle Ruins": 3, "The Venom Crypts": 3, "The Azak Bog": 3, "Jiquani's Machinarium": 3, "Aggorat": 3,
            "Journey's End": 4, "Halls of the Dead": 4, "Eye of Hinekora": 4, "Abandoned Prison": 4,
            "Whakapanu Island": 4}

# ---------------------------------------------------------------- mechanics
# key -> {title, what, steps, goal, area (regex for the game log), words (search), sources}
MECHANICS = {
    "temple": {
        "title": "Atziri's Temple (Temple Console)",
        "what": "You build the Vaal temple yourself, room by room, on a 9×9 grid, then run it.",
        "steps": [
            "Energise the console (Energised Crystals come from Ancient Beacons): it deals 6 Room Cards; "
            "about half are Paths.",
            "Click a card, then a green square. Paths must join another path; rooms must connect in a chain.",
            "Build toward the Architect's Chamber (random square, usually the far half). Rooms beside your "
            "corridor add monsters and rewards; a Dynamo powers rooms near it.",
            "Unused cards are thrown away, so place what helps, then open the temple and run it.",
        ],
        "goal": "Beat Xipocado, the Royal Architect. His console then places special reward rooms, including the "
                "Royal Access Chamber that opens the way to Atziri.",
        "area": r"Temple of Atziri|Atziri's Temple|Vaal Temple|Temple Console",
        "words": "temple atziri vaal console room cards architect xipocado dynamo depot path medallion",
        "sources": [SRC_TEMPLE],
    },
    "trial_of_chaos": {
        "title": "Trial of Chaos",
        "what": "An endgame trial started with an Inscribed Ultimatum: survive its rounds for Soul Cores.",
        "steps": [
            "Get an Inscribed Ultimatum (dropped by enemies) and use it at the Trial of Chaos.",
            "Each round you pick a modifier that makes it harder; finish every round to collect everything.",
            "At least one Soul Core is guaranteed; higher-level Ultimatums give more.",
        ],
        "goal": "Soul Cores: strong socketables for your best gear.",
        "area": r"Trial of Chaos",
        "words": "trial chaos ultimatum inscribed soul core zalatl",
        "sources": [SRC_SOUL],
    },
    "soul_cores": {
        "title": "Soul Cores",
        "what": "Endgame runes: put one in an empty socket for fixed stats. Like runes, they can't be taken out.",
        "steps": [
            "Each core gives one bonus in a martial weapon and another in armour; read both before socketing.",
            "Most come from the Trial of Chaos; you can also buy them on the Currency Exchange.",
            "Save them for gear you'll keep a long time. Early on, runes do the job.",
        ],
        "goal": "Fill every socket on your best gear.",
        "area": "",
        "words": "soul core cores socket augment azcapa ticaba citaqualotl rune",
        "sources": [SRC_SOUL, SRC_RUNES],
    },
    "uncut_gems": {
        "title": "Uncut gems and gem levels",
        "what": "Uncut gems become any skill of their level or lower, or level up a skill you have.",
        "steps": [
            "Uncut Skill Gems drop at levels 1 to 20, Uncut Spirit Gems at 4 to 20, Uncut Support Gems at 1 to 5.",
            "The gem's level is the skill's starting level, so a higher uncut gem makes a stronger skill.",
            "Ctrl+C an uncut gem and Exile Advisor suggests what to cut it into. Copying never cuts it.",
            "Level 18–20 skill gems need character level 78, 84 and 90 to use.",
        ],
        "goal": "Cut gems for the skills your build uses, and keep high-level ones for upgrades.",
        "area": "",
        "words": "uncut gem gems level cut gemcutting skill spirit support levels max",
        "sources": [SRC_GEMS],
    },
    "sockets": {
        "title": "Sockets and runes",
        "what": "Runes (and later Soul Cores) go into empty sockets on weapons and armour for permanent stats.",
        "steps": [
            "No socket? Take gear with sockets to the Salvage Bench (from Act 1) for Artificer's Orbs, which add one.",
            "Pick runes for what you're short of: usually resistances first, then life.",
            "Once socketed, a rune can't be removed, so put good ones on gear you'll keep.",
        ],
        "goal": "No empty sockets on what you wear.",
        "area": "",
        "words": "socket sockets rune runes artificer salvage bench desert glacial storm body",
        "sources": [SRC_RUNES],
    },
}


def mechanic_for_area(area: str):
    """The mechanic key whose area pattern matches this area name, or None."""
    for key, m in MECHANICS.items():
        if m.get("area") and re.search(m["area"], area or "", re.I):
            return key
    return None


def area_notes(area: str) -> list:
    return AREAS.get(area or "", [])


def quest_item(name: str):
    """(name, (todo, where, worth)) for a quest item name, or None. Tolerates 'the', case and apostrophes."""
    if not name:
        return None
    key = _key(name)
    for n, v in QUEST_ITEMS.items():
        if _key(n) == key:
            return n, v
    return None


def _key(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (s or "").lower().replace("’", "'")).replace("the ", "").strip()


# ---------------------------------------------------------------- cards
def quest_lines(name: str, info) -> list:
    todo, where, worth = info
    return [(todo, "gold", True), (f"Where: {where}", "text"), (f"Worth it: {worth}", "dim"), "---",
            ("Sources: " + SRC_PERMANENT[0] + ", " + SRC_WIKI_REWARDS[0], "dim")]


def bonus_key(area: str, what: str) -> str:
    return f"{area}:{what}"


def area_lines(area: str, done=()) -> list:
    """Card lines for an area's permanent bonuses. done: bonus keys you've ticked (shown ✔ and dimmed)."""
    notes = area_notes(area)
    if not notes:
        return []
    done = set(done or ())
    left = sum(1 for w, _h, _r in notes if bonus_key(area, w) not in done)
    head = "Permanent bonuses here (they're easy to miss)" if left else "All done here ✔"
    out = [(head, "gold", True)]
    for what, how, reward in notes:
        got = bonus_key(area, what) in done
        out.append((f"{'✔' if got else '☐'} {what}: {how}", "dim" if got else "text"))
        out.append((f"    → {reward}", "dim" if got else "up"))
    out.append(("Missed one? Come back by waypoint any time.", "dim"))
    return out


def bonuses_left(area: str, done=()) -> int:
    done = set(done or ())
    return sum(1 for w, _h, _r in area_notes(area) if bonus_key(area, w) not in done)


def mechanic_lines(key: str) -> list:
    m = MECHANICS[key]
    out = [(m["what"], "text"), "---", ("What to do now", "gold", True)]
    for i, s in enumerate(m["steps"], 1):
        out.append((f"{i}. {s}", "text"))
    out.append("---")
    out.append(("Goal: " + m["goal"], "up", True))
    return out


# ---------------------------------------------------------------- search
def search(text: str, limit: int = 30) -> list:
    """[(kind, key, title, snippet)] for a search box: mechanics, areas, quest items, then gems.
    kind: 'mechanic' | 'area' | 'quest' | 'gem'."""
    q = (text or "").strip().lower()
    if len(q) < 2:
        return []
    words = [w for w in re.split(r"\W+", q) if w]
    out = []

    def hit(blob):
        b = blob.lower()
        return all(w in b for w in words)
    for key, m in MECHANICS.items():
        if hit(m["title"] + " " + m["words"] + " " + m["what"]):
            out.append(("mechanic", key, m["title"], m["what"]))
    for area, notes in AREAS.items():
        blob = area + " " + " ".join(" ".join(n) for n in notes) + f" act {AREA_ACT.get(area, '')}"
        if hit(blob):
            out.append(("area", area, area, "; ".join(f"{w} → {r}" for w, _h, r in notes)))
    for name, (todo, where, _w) in QUEST_ITEMS.items():
        if hit(name + " " + todo + " " + where):
            out.append(("quest", name, name, todo))
    try:
        import advisor_gems as gems
        for n in gems.search(q, "all", limit=limit):
            out.append(("gem", n, n, ""))
    except Exception:
        pass
    return out[:limit]
