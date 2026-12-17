# Third-party notices

## NeverSink's Loot Filter for PoE2
Exile Advisor can download NeverSink's PoE2 loot filter from its official GitHub repository
(https://github.com/NeverSinkDev/NeverSink-Filter-for-PoE2) when you ask it to build a loot filter.
The filter is **not bundled** with Exile Advisor. It is licensed under the MIT License; a copy of its
licence is saved next to the downloaded files as `NeverSink-LICENSE.txt`.

## keyboard (Python package)
Used to listen for Exile Advisor's hotkeys without blocking them. MIT License.
https://github.com/boppreh/keyboard

## Exiled Exchange 2 (game-language data)
`assets/i18n/*.json` (except `base_classes.json`) is built by `tools/build_translations.py` from the
translated stat, item and item-text data in Exiled Exchange 2 (https://github.com/Kvan7/Exiled-Exchange-2),
a fork of Awakened PoE Trade. Its trade site stat ids are also used in `assets/craft/poe2_craft.json` (built by
`tools/build_craft_data.py`) for Price check links. MIT License, Copyright (c) 2020 Alexander Drozdov. Full licence:
`assets/i18n/LICENSE-Exiled-Exchange-2.txt` (copy in `assets/craft/`).

## RePoE
`assets/i18n/base_classes.json`, `assets/gems/poe2_gems.json` (skill and support gem data) and
`assets/craft/poe2_craft.json` (bases and mod tiers) are built from RePoE's PoE2 data export (https://github.com/repoe-fork/poe2).
`assets/market/poe2_exchange_names.json` (the in-game names of Currency Exchange items, built by `tools/build_market_names.py`) is built from the same export.
MIT License, Copyright (c) 2016 brather1ng. Full licence: `assets/i18n/LICENSE-RePoE.txt` (copies in `assets/gems/`, `assets/craft/` and `assets/market/`).

The game text inside these tables (stat wordings, item names) is from Path of Exile 2 and belongs to
Grinding Gear Games.

## Frame art
The panel frame in `assets/` (corners with their flourishes and bottom-corner web ornament, edges,
title plate and both skull crests) is cut by `tools/extract_frame_art.py` from an AI-generated frame
template made for this project by its owner (`tools/reference/frame_template.jpg`). It is covered by
this project's licence (PolyForm Noncommercial 1.0.0, see LICENSE).

## Path of Exile
Path of Exile and Path of Exile 2 are trademarks of Grinding Gear Games. Exile Advisor is a
fan-made tool and is not affiliated with or endorsed by Grinding Gear Games.
