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

## Banner pictures
`assets/backgrounds/default_battle.png` (the default banner) is AI-generated art made for this project by its
owner and retouched by hand. It contains no game art and is covered by this project's licence (PolyForm
Noncommercial 1.0.0, see LICENSE).
`assets/backgrounds/example_ruins.png` is original art drawn entirely by `tools/make_example_background.py`
(this project's code, MIT). It contains no game art. A picture you choose yourself in Settings is copied only
into your own data folder and is never part of Exile Advisor.

## Christmas frame and bulbs
`tools/art/christmas_frame_src.png` is AI-generated art made for this project by its owner. The Christmas
frame pieces (`assets/frames/christmas/`) and light bulbs (`assets/lights/`) are cut from it by
`tools/make_xmas_photo_frame.py` and `tools/make_xmas_photo_bulbs.py`. It contains no game art and is covered
by this project's licence (PolyForm Noncommercial 1.0.0, see LICENSE).
`assets/backgrounds/xmas_cabin.png` and `xmas_ruins.png` (the Christmas banners) are AI-generated art made
for this project by its owner, under the same terms, with no game art.

## Look it up notes and Build Plan
The notes in `advisor_lookup.py` are written in this project's own words from public facts and link to their
sources (the PoE2 community wiki, ConquestCapped, Maxroll). No wiki text is copied. Path of Building codes are
decoded on your PC; Path of Building Community is MIT-licensed and none of its code is included.

## Fuzz frame
`assets/frames/fuzz/` is made by `tools/make_fuzz_frame.py`, which recolours this project's own PoE2 frame
art and redraws its skulls out of code digits.
