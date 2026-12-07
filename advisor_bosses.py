"""
Exile Advisor - boss cards.

A short card pops up when you walk into an area with a boss: what to watch for, what to bring,
and a link to the community wiki for the full fight. Matching is by the area name the game
writes to its log ("You have entered ...").

The campaign is being reworked for Path of Exile 2's 1.0 launch (Dec 11, 2026), so the cards
are filled in from the official information after launch rather than guessed now.

You can add or fix cards yourself without touching code: put a bosses.json in the Exile Advisor
data folder (Settings -> Open my data folder). Same fields as below; a card with the same boss name
replaces the built-in one.
    [{"area": "Some Area", "name": "Some Boss", "act": 1, "damage": ["fire"], "weak": ["cold"],
      "watch": ["The big slam: move out of the circle"],
      "bring": ["Fire resistance"], "wiki": ""}]
"""
from __future__ import annotations

import json
import os
import urllib.parse

WIKI = "https://www.poe2wiki.net/wiki/"

# Cards are checked against community guides and updated on 1.0 patch week, when the campaign changes.
# "damage": elements it hits with (the readiness check compares your resistances); "weak": its weakness.
BOSSES: list[dict] = [
    {"area": ["Dreadnought Vanguard", "Dreadnought"], "name": "Jamanra, the Abomination", "act": 2,
     "damage": ["fire", "lightning"], "weak": ["cold"],
     "watch": ["Sandstorm (phase 1): stand behind Asala",
               "Lightning pillars: move out the moment they appear",
               "Lots of health: be patient, don't trade hits",
               "Last quarter of his health is the busiest: save flasks for it"],
     "bring": ["Fire and lightning resistance", "Charged charms"]},
]


def _clean(c: dict) -> dict | None:
    if not isinstance(c, dict) or not c.get("area") or not c.get("name"):
        return None
    areas = c["area"] if isinstance(c["area"], list) else [c["area"]]
    return {"area": [str(a).strip() for a in areas if str(a).strip()], "name": str(c["name"]).strip(),
            "act": c.get("act"),
            "damage": [str(x).lower() for x in c.get("damage", []) if str(x).lower() in
                       ("fire", "cold", "lightning", "chaos", "physical")],
            "weak": [str(x).lower() for x in c.get("weak", [])],
            "watch": [str(x) for x in c.get("watch", [])][:4],
            "bring": [str(x) for x in c.get("bring", [])][:3],
            "wiki": str(c.get("wiki") or "")}


def load(data_dir: str = "") -> list:
    """Built-in cards plus your own bosses.json (yours win when the boss name matches)."""
    cards = {}
    for c in BOSSES:
        c = _clean(c)
        if c:
            cards[c["name"].lower()] = c
    if data_dir:
        try:
            with open(os.path.join(data_dir, "bosses.json"), encoding="utf-8") as f:
                for c in json.load(f):
                    c = _clean(c)
                    if c:
                        cards[c["name"].lower()] = c
        except (OSError, ValueError, TypeError):
            pass
    return list(cards.values())


def for_area(cards: list, area: str) -> list:
    a = (area or "").strip().lower()
    return [c for c in cards if a in (x.lower() for x in c["area"])] if a else []


def wiki_url(card: dict) -> str:
    return card.get("wiki") or WIKI + urllib.parse.quote(card["name"].replace(" ", "_"))
