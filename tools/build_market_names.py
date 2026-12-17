"""Build assets/market/poe2_exchange_names.json: the names of everything GGG's Currency Exchange can list.

GGG's exchange feed names items by their game id (Metadata/Items/Currency/CurrencyModValues); this maps those
ids to the names you see in game (Divine Orb). Source: RePoE's PoE2 export (MIT).

Usage:  py tools/build_market_names.py <repoe-poe2>/data
"""
import json
import os
import sys

CLASSES = {"StackableCurrency", "SoulCore", "Omen", "Support Skill Gem", "UncutSkillGemStackable",
           "UncutReservationGemStackable", "UncutSupportGemStackable", "VaultKey", "PinnacleKeyStackable",
           "PinnacleKey_OLD", "MapFragment", "AtlasCurrency", "IncubatorStackable", "Breachstone",
           "Expedition2Logbooks"}


def main(data_dir):
    with open(os.path.join(data_dir, "base_items.json"), encoding="utf-8") as f:
        bases = json.load(f)
    names = {k: v["name"] for k, v in sorted(bases.items())
             if v.get("item_class") in CLASSES and v.get("name") and not v["name"].startswith("[")}
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, "assets", "market", "poe2_exchange_names.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"source": "RePoE poe2 export (MIT)", "names": names}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(names)} names -> {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "repoe2/data")
