# Changelog

All notable changes to Exile Advisor are listed here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [1.21.0-beta] - 2026-12-21

### Added
- **Christmas theme** (Settings → Theme):
  - Pine green and gold with cranberry red and snow-white text, in a **photo-real frame**: a gilt frame
    dusted with snow, wrapped in real-looking C9 bulbs on a green cord, with a Santa-hat skull top and
    bottom. The frame is cut from one picture; its rail sections repeat seamlessly so it fits any window
    size, and it comes pre-made for every UI size (no Pillow needed).
  - **The bulbs twinkle:** now and then a few switch off for a moment, and one dud never behaves. Their
    colours are shuffled each start (red, orange, gold, green, blue; never two the same in a row), so the
    repeating rail doesn't repeat its colours.
  - The window title sits just inside the frame, under the bulbs, so nothing covers it.
  - **Every page** gets its own string of lights, hung in loops along the top, using bulbs cut from the
    same picture so they match the frame.
  - **The Home banner is a Christmas picture with snow falling over it**, a different one each start: a
    snowed-in cabin under the moon, a hooded exile by a campfire in winter ruins under the northern lights,
    or the battle banner in a snowstorm. Pick them for any theme in Settings → Background picture
    (*Christmas pictures*). The drawn snowy night (stars, moon, a little house with far too many lights) is
    still there too (*Snowy night*).
  - **Holiday lines** take turns in the banner's corner, a few of them nods to a couple of holiday film
    favourites (a kid and his BB gun, a dad and his 25,000 lights). Our own words.
- Gone the moment you pick another theme. The animations pause while the window is hidden.

## [1.20.0-beta] - 2026-12-20

### Added
- **Fuzz theme** (Settings → Theme): the Steam friends list's colours, sampled from a screenshot. Charcoal body
  (#17191e), navy header (#1b232c, #263a43), gunmetal (#434953), in-game green headings (#94b82e), pale lime
  titles (#d5f4b1), blue-grey text (#b7ccd5) and code-green accents (#3be9b1). It brings its own **frame**:
  gunmetal and navy, with both skulls made of tiny green code digits (`tools/make_fuzz_frame.py`), with a few
  easter eggs hidden in the code (the top skull's bottom row reads 1984). Its four corners are equally dark (the
  bottom ones' cobwebs were catching more light than the rest of the frame). Switching themes swaps the frame
  straight away, no restart.
- **More themes:** **Synthwave** (pink headings, teal accents, purple trim, Fuzz's lime title) and **Toxic** (acid
  lime headings, hot pink titles and accents), on a gloss-black frame whose skulls are lit the way the classic
  frame lights its skull red: hot pink on Synthwave, an acid-lime glow with a pink rim on Toxic, melting into the
  black metal. Only Fuzz has the code skulls. **Obsidian**: a gloss-black frame (polished black, white highlights, plain skulls) on
  near-black. **The Void**: black glass with a blue, purple and pink sheen.
- **New default banner: a sorcerer battle** (a lightning sorcerer against glowing-eyed skeletons, a horned knight
  and ruins under an eclipse), with a soft shadow behind your character's name, on every theme but Fuzz (Grim
  Iron is the default theme, and everyone starts 1.20 on it once). Fuzz opens on falling code. Until you pick another
  picture, a small note in the banner's corner says where to change it for the first 30 seconds of each start. The spoon's falling code takes each theme's colours (Synthwave: teal and pink; Toxic: hot pink
  and lime; The Void: blue and pink). Every picture is a pick in Settings → Background picture.
- **Falling code banner:** Settings → Background picture → *Falling code (animated)*. The spoon's characters and
  font, in your theme's code colours, but calmer for the short banner: every other column, slower, short trails
  with gaps between them. It pauses while the window is hidden.

- **Your Build Plan follows you around (PoE2):**
  - **"Your plan needs this"** on the item popup when you Ctrl+C a unique your guide wears (now or at a later
    stage) or a rare on the base it uses for a slot. Such an item is never tagged to vendor or salvage.
  - **Uncut gems** say which of the guide's skills they can become.
  - **Level-up notes:** when you level and the guide's next stage starts (or your second guide takes over, or a
    new step opens), a slim note fades in at the top. Click it for the Build Plan.
  - **Guide-weighted scoring:** stats on the guide's gear at your stage count for more in item verdicts (two
    or more of its items = a priority). Weights are only raised, never lowered.
  - **Loot filter highlights:** the guide's uniques (by base type), rares on its bases, and uncut skill or spirit
    gems of the level its next skills need. Valid PoE2 filter syntax; nothing extra for PoE1.
  - Settings → Build Plan switches each of these off; the filter one is on the Loot filter tab.
- **Stash sweep totals:** a sweep now also counts the currency you Ctrl+C (orbs, shards, omens) and notices
  gear that beats what you wear. Click Done for a card with what was counted, your currency (with its value
  from GGG's hourly prices when that feed is on) and the best piece per slot.
- **Look it up:** Breach, Delirium, Ritual, Expedition and Abyss explained in our own words (with sources);
  Act 5 and Act 6 permanent bonuses (the Mysterious Vial, Gemcrust Skull, Books of Specialisation, Oriana and
  Doryani); a soul core list (what each is for in a weapon and in armour, with a link for current numbers).
  Ctrl+C a soul core in game and its card says what it's for, with an Add button for What I have.
- **PoB 2 imports read real exports better:** loadout link ids in titles ("Act 1-3 {1}") are dropped,
  item-granted skills you removed are skipped, and persistent buffs (Heralds, Wind Dancer, Ghost Dance) count
  as Spirit gems, so the plan says to cut an Uncut *Spirit* Gem for them. Tested against an export laid out
  exactly as Path of Building 2 saves it (`tests/fixtures/pob2_deadeye.xml`).

### Changed
- **Every tab scrolls when it needs to:** if a page is taller than the window (Home and Settings on a 1080p
  screen, or anything on a laptop), a scroll bar appears and the mouse wheel scrolls it. When it all fits there's
  no bar.
- **✕ closes Exile Advisor now**, straight away.
- **Fixed: "Fatal Error: alloc: invalid block".** Python's memory clean-up could run on the hotkey or download
  thread and free a piece of the window there, which Tcl (the window library) can't survive. Clean-up now
  only runs on the window's own thread, and closing saves everything and ends the program without tearing the
  window down (where Tcl 9 crashed on Windows). Before, it hid the window and kept Python running in the background, so the
  folder couldn't be deleted without Task Manager. To keep it running for the hotkeys, tick *Keep running in the
  background when I press ✕* in Settings, or use the window's minimise button.
- **Starting a copy from another folder takes over:** if an older copy is still running from somewhere else (say,
  last version's folder in Downloads), it closes itself and the new one starts, instead of showing the old window.

## [1.19.0-beta] - 2026-12-20

### Added
- **Home banner picture:** the Home tab opens with a banner showing your character, level and area over a picture.
  It ships with an example (*ruins at dusk*, original art drawn by `tools/make_example_background.py`, no game art).
  **Settings → Background picture** switches between the example, **your own picture** (PNG or GIF; with Pillow
  installed also JPG/WebP, scaled to fill) and **None**. Your picture is copied into your data folder and included
  in backups. A GGG wallpaper you downloaded yourself is fine for personal use: it stays on your PC and is never
  shipped with the tool.

## [1.18.0-beta] - 2026-12-20

### Added
- **Build Plan (PoE2):** paste a guide's Path of Building code (most Maxroll and Mobalytics guides have a Copy PoB
  button) and get **Do this now**: up to five steps that matter, best first. Low resistances, the uncut gem to cut
  for the guide's main skill and buffs, its supports, empty sockets, and the uniques it uses. Each step has
  **✔ Done** and **Not now** (back after 3 levels). **Coming up** lists skills that need a higher-level gem, and
  the guide's next stage. Guides with levelling stages ("Act 1-3", "Endgame") switch by your level, or pick a stage
  by hand. **Two guides per character** (for example levelling and endgame), switching at a level you choose.
  Optional: paste your own PoB export to compare passive trees. Quick menu → Build Plan shows the steps in game.
  The code is decoded here on your PC: PoB doesn't need to be installed, and guide sites are never fetched.
- **What I have (PoE2):** a clickable grid of your uncut gems by level (Skill 1-20, Spirit 4-20, Support 1-5),
  plus runes and soul cores. Left click adds, right click removes. **Stash sweep:** Ctrl+C each item in a stash
  tab and they're counted, until you click Done (it pauses while you're out of town). Uncut gem and rune cards
  have an **Add to What I have** button. Saved per character and included in backups.
- **Look it up (PoE2):** Ctrl+C a quest item for what it's for and where to take it (Golden Emblem, Gemrot Skull,
  Corpse-snake Venom and more). Entering an area with a permanent bonus (Acts 1-4: Spirit, resistances, passive
  points) shows a checklist you can tick off; entering Atziri's Temple explains the Temple Console. A new **Look it
  up** tab searches all of it plus every skill gem. Written in our own words, with links to the sources.
- **Value alerts you can't miss:** items worth a price check get a pulsing glow: **gold** to sell, **teal** to
  craft, **orange** for uniques. Valuable currency stacks get a gold "Valuable: don't vendor it" line.
  Settings → Value alerts: **Strict, Normal (new default) or Generous**, and an optional chime.

### Changed
- **Pop-ups never sit over a fight:** explainer cards stay until clicked only in town or your hideout. In a combat
  area you get a slim notice at the top of the screen that fades; the card opens when you click it or when you're
  back in town. Item cards (Ctrl+C) keep their timer, as before.
- **Uncut Support Gem with no skills known** now suggests supports the game recommends most for your weapon,
  instead of only "copy your skills first".
- **Uncut Spirit Gem card:** a reason every option shares ("you have no buff yet") is said once at the top.
- Normal value alerts flag rares with 2 top-tier mods and 3 good ones (Strict keeps the old rule of 3, or 2 and 4).

### Fixed
- **Quick menu:** *Currency prices* went missing from the menu when overlays weren't in move mode (the menu removed
  the wrong row). The Move overlays row is now found by name.
- A "worth a price check" item no longer shows a DISENCHANT tag under its banner.

## [1.17.3-beta] - 2026-12-19

### Fixed
- **Flask and charm comparisons:** a flask with mods shows its changed numbers as
  "Recovers 180 (augmented) Mana…", and those weren't read, so your magic flask counted as recovering
  nothing and any plain flask looked "Better than yours". Your saved flasks and charms are re-read
  automatically: nothing to redo.
- **Wrong defence type isn't a "strong base" any more:** armour boots checked against your evasion or energy
  shield boots (or the other way round) were tagged KEEP with "Strong base: 38% more defence", because their
  armour was counted as if it were your kind of defence. Now they get a warning ("Armour base: the one you
  wear is Evasion/Energy Shield"), no crafting tips and no KEEP, so they're sold or salvaged.
- **Ctrl+C in your inventory or stash no longer saves items as your gear.** A plain Ctrl+C filled any empty
  gear slot for as long as one stayed empty, so with a few slots unsaved, checking a helmet in your stash made
  it "your" helmet. Now that only happens during setup (the first 10 minutes with a new character,
  or after you click Start setup on the Gear checklist). After that, only **Ctrl+Alt+C** saves gear.
- **PoE2 1.0 ascendancies are recognised for your character:** the game log writes "Master at Arms", which
  didn't match Duelist, so the tool thought it was a different character and started an empty gear list.
  Master-at-Arms, Knight, Assassin, Infiltrator, Martial Artist and Spirit Walker now match their class.

### Added
- **Weapon sets II and III:** Ctrl+Alt+C on a weapon that isn't your main one saves it as **Weapon set II**
  (then III) instead of replacing Weapon 1. New weapons of that type are compared with that set's weapon (a spear
  with your spear set, not your sword), and aren't called "not your weapon type". The game doesn't say which set a
  weapon is in, so the card after saving has **Set I · Set II · Set III** buttons: one click puts it in the right
  set (set I makes it your main weapon). *My gear → Move weapon to set…* does the same later, and Undo works.
- **Gear checklist** (My gear tab): "Saved 6 of 9. Still need: Gloves, Belt, Ring 2", with a **Start setup /
  Done** button. Setup (a plain Ctrl+C fills empty slots) now lasts 10 minutes, plus 5 more after each save,
  and ends by itself once everything's saved.
- **Import from Path of Building:** My gear → *Import from Path of Building (paste)* saves every slot at once
  from a build code or pobb.in link (*How to import* shows the steps). Your skills are kept.
- **Conditional bonuses are read:** "20% increased Movement Speed when on Full Life" and "100% increased Evasion
  Rating when on Full Life" (Foxshade and others) now show as gains, marked "(at full life)", and count for part
  of their full value, instead of "special effects I can't score". Movement speed now counts on any slot, not
  just boots.
- **Uniques get a price check (PoE1 and PoE2):** Ctrl+C any unique, wearable or not, and a card links to the
  official trade site searching for it by name, cheapest first, in your browser. On SSF it tells you to keep
  it for another character or vendor it instead.
- A unique that isn't your weapon type no longer shows "DOWNGRADE -11%": it says "Not your weapon: bow" and
  KEEP (price-check it first).
- **Trade league and "I play SSF" are now set per game** (Settings), so a PoE1 SSF character and a PoE2 trade
  character each get the right advice. PoE1 defaults to the Covens league.

## [1.17.1-beta] - 2026-12-17

### Fixed
- **Dual wielding** (issue #1): with a one-handed weapon in each hand (two shortswords, a sword and a
  dagger…), Ctrl+Alt+C on your off-hand weapon now saves it as **Weapon 2** instead of replacing Weapon 1.
  New one-handed weapons are then compared against the weaker of your two, and Gear Goals shows weapon stats
  for your off hand. Two-handed weapons are unchanged.

## [1.17.0-beta] - 2026-12-17

### Added
- **Cosmetics tab (PoE1 and PoE2):** a checklist of what you own and what you want. Import it from your own
  account's *View microtransactions* page (Ctrl+A, Ctrl+C, *Import from clipboard*, one page at a time; only
  new items are added). Items are sorted by type (portals, pets, portraits, dodge rolls, armour, weapon effects, hideout…) and show
  where they came from (supporter pack, mystery box). *Do I own this?* answers as you type. Mark items
  wanted, add any by hand, attach your own screenshot, or open the shop with the name copied.

### Changed
- "Castle War" is capitalised everywhere.
- Quick menu → Cosmetics → *My cosmetics* opens the new tab.
- Scrollbars match the theme.
- **Backups now include everything that's yours:** every character's gear (PoE1 and PoE2, not just the
  current one), your cosmetics checklist and your flagged items, in the daily backup and in *Back up my setup*.
- Table rows and columns (prices, cosmetics) size themselves to the text, so nothing is cut off at high
  Windows display scaling or a bigger Size setting.
- **Scrollbars you can grab** on the Tips and How to tabs, the Skills & Builds details, the flagged items,
  the Castle War list and the full breakdown panel (the mouse wheel still works too).
- **Tips updated for PoE2 1.0:** the Shadow and Duelist cards now describe how they play (Stealth and traps;
  sword stances), every class card lists its ascendancies, and your class is found from the new 1.0
  ascendancies too (Master-at-Arms, Knight, Martial Artist, Spirit Walker, Disciple of Varashta).
  "After the campaign" points to crafting and the Castle War, and old "coming with 1.0" notes are gone.

## [1.16.0-beta] - 2026-12-17

### Added
- **Crafting & Trade tab (PoE2):** every Currency Exchange price from the last hour (search, sort by name,
  worth or amount traded), a converter (type 3 Divine, see it in Exalted and Chaos), and a list of the items
  flagged for crafting or selling. The list keeps your last 50 between sessions; pick one to see its tiers,
  next steps, what those orbs cost and its Price check link. The crafting guide is one click away.
- **Castle war tab (PoE2):** a map of every castle in the league, coloured by faction, sized by strength,
  with lines to neighbours (dashed where factions meet). Your castles are outlined in white, castles with
  something happening are ringed. Click a castle for its owner, strength and enemy neighbours. Refreshes
  every 3 minutes, only while the tab is open.
- **Home:** a "This session" card (time, level gained, areas, deaths, items checked) and an *All next steps*
  button.

## [1.15.0-beta] - 2026-12-17

### Added
- **Currency prices from GGG's Currency Exchange (PoE2):** *Quick menu → Currency prices* shows 1 Divine and
  1 Chaos in Exalts and the biggest markets of the last hour. Ctrl+C a currency, omen, rune or soul core to
  see what it (and your whole stack) is worth. Crafting cards show what the orbs in their steps cost now.
- **Castle war (PoE2):** *Quick menu → Castle war* shows each faction's castles, commanders and strength,
  castles with something happening, recent captures, and (with your account name in Settings) your own
  castles and their enemy neighbours.
- Settings: an off switch for GGG's public feeds, and your account name for the castle card.

### Changed
- The README's "Everything it connects to" lists both GGG feeds. Requests name Exile Advisor and link this
  repo (User-Agent), are made at most once an hour (castles only when you open the card), and wait as long
  as GGG asks if it says to slow down.
- The About page and README carry GGG's exact line: "This product isn't affiliated with or endorsed by
  Grinding Gear Games in any way."

## [1.14.0-beta] - 2026-12-17

### Added
- **Crafting & selling (PoE2):** every Ctrl+C now reads each mod's tier (T1 = best), side (prefix/suffix) and
  roll from the game's own data, no advanced copy needed. Items worth your time get a gold banner and a
  crafting card:
  - *Worth a price check:* 3+ top-tier mods buyers want.
  - *Crafting project:* strong mods with room for more, or a strong magic start.
  - *Crafting base:* a top base at item level 75+.
  The card lists each mod's tier, the open prefix/suffix slots, what to do next in order (1.0 currencies and
  omens) and a *Price check* link that opens the official trade site in your browser with a search for
  items like yours.
- Quick menu → *Crafting & selling*: the whole process, from spotting an item to selling it, plus gold
  gambling. Also on the How to page.
- Settings: turn the crafting flags off, *I play SSF* (no trade links, "keep it" instead of "sell it"), and
  the trade league (default: Conquerors of Wraeclast).
- Data: bases and mod tiers from the PoE2 1.0.0.5 game files (RePoE, MIT); trade site stat ids from
  Exiled Exchange 2 (MIT).

## [1.13.0-beta] - 2026-12-16

### Added
- **One setup per character:** each character keeps its own gear, skills and stats. It switches by itself
  when the game log shows you on another character, or by hand on *My gear → Character*. Gear saved before
  this stays with the class it was for and goes back to that character when it shows up.
- **Support Gem Capacity (PoE2 1.0):** type what the top of the game's Skills panel shows (e.g. `4/7 3/5 1/6`)
  on *My gear → Advanced*. Supports show their colour (Str/Dex/Int), and ones you have no room for are flagged
  and ranked down, on cards, build plans and Uncut Support Gem advice.

### Removed
- Everything poe.ninja: the "poe.ninja ladder builds" link and loading Path of Building links from
  poe.ninja (paste the build code instead, or use a pobb.in link). poe.ninja's builds data isn't meant for
  third-party tools, so Exile Advisor leaves it alone.

### Fixed
- Skills that come from your weapon or another item (crossed-swords icon in the Skills panel, e.g. Sword Slash,
  Warmth) can now be found and added on the Skills & Builds tab. They can't be copied in game.
- Frames: the ends of every skull piece now blend into the bar exactly where each row ends, so there's no
  line beside the skull at large sizes (seen on the quick menu). Applied to all three frame styles.

## [1.12.0-beta] - 2026-12-15

### Changed
- PoE2 frame: the red now sits on the skulls and the raised filigree only and fades out gradually, so
  there's no reddish band on the title plate or visible edge where it ends. The ends of the corner and
  skull pieces now blend into the plain edges, so there's no faint box around them.

### Added
- **Skill gems (PoE2):**
  - Ctrl+C a skill gem to get its best supports, best first, with why each fits and its trade-offs. The skill
    is added to *Skills & Builds → My skills*, and the first damage skill becomes your main skill.
  - Ctrl+C an Uncut Skill, Spirit or Support Gem before cutting it to see what to cut it into for your build
    (weapon, main skill element, missing roles like a buff or movement skill), plus better gems worth
    waiting for. Copying never cuts a gem.
  - A new **Skills & Builds** tab: look up any skill or support, pick your main skill, and plan an uncut gem by level.
  - **Plan a build around it:** pick a skill and get its supports, a skill for each missing role (buff,
    movement, mark or curse) that fits your weapon, the Spirit those buffs reserve, and gear stats to look for.
    Skills you already use are ticked.
  - **Spirit check:** buffs show whether their Spirit cost fits your spare Spirit (*My gear → Advanced*).
    *My skills* shows what your buffs reserve.
  - Click any support or skill in the Skills & Builds tab to open it. Filter the list by skills, supports,
    *Fits my weapon* or *Fits my main skill*. Double-click adds a skill to *My skills*.
  - **Trust labels:** each support shows *✔ Works* (the game's rules allow it) or *★ Game's pick* (GGG lists it
    for that skill).
  - **Read more links** on every skill: Maxroll and Mobalytics guides, poe.ninja's ladder builds, poe2db and
    Mobalytics' gem page, opened in your browser.
  - Quick menu → *My skill's supports*.
- Supports are only suggested when the game's own rules allow them on that skill. The game's own
  recommended supports come first. Data: the game files via RePoE (MIT), PoE2 1.0.0.4.

## [1.11.0-beta] - 2026-12-07

### Added
- **Path of Exile 1 support (early):** one app for both games. On *Auto* (the default) it follows the game
  whose log was written last and switches when you change games. *Settings → Game* fixes it to one game.
- Each game keeps its own gear (`build_poe1.json` for PoE1), game log, loot filter and vendor search settings.
  Size, theme, hotkeys and overlay positions are shared.
- PoE1 loot filters use NeverSink's PoE1 filter (github.com/NeverSinkDev/NeverSink-Filter) and PoE1's weapon
  classes, and leave out PoE2-only filter conditions so the game accepts the file.
- A frame per game: PoE2 keeps the bronze frame with a blood-red stain on the skulls and corners, PoE1 gets
  steel-blue with silver. The title plate shows the game. *Settings → Classic bronze frame* brings back the
  original look.

### Changed
- The frame art moved to `assets/frames/<style>/`.
- In PoE1 the coach gives the tips that hold in both games (resistances, passive points, weapon age, ring
  bases). Boss Cards, charm comparison and other-language item checks are PoE2-only for now.

## [1.10.0-beta] - 2026-12-07

### Added
- **What do I do now?** (Ctrl+Shift+E): your few most important next steps, best first. Resistance gaps
  (the next boss's elements first), unspent passive points, unused Spirit, an old weapon, a ring base that
  gives a resistance you don't need (Sapphire → Topaz, say), and empty charm slots. Home's *Next up* card
  shows the top three.
- **Boss readiness:** a Boss Card now opens with a check of your resistances against what the boss hits
  with, an old-weapon warning and the boss's weakness. First card: Jamanra, the Abomination (Act 2).
- **Charms and flasks are compared** like for like: uses before it's empty, refill speed, duration and
  recovery. A different charm tells you what it guards against.
- *My gear → Advanced* takes unspent passive points and spare Spirit for the coach.

### Changed
- Boss cards can match more than one area name and list the elements a boss hits with (`damage`) and its
  weakness (`weak`). Old `bosses.json` files still load.

## [1.9.0-beta] - 2026-12-05

### Added
- **Item checks in other game languages (experimental):** Russian, German, Portuguese, Spanish, Japanese,
  Korean and Traditional Chinese game clients. A copied item is converted to English on your PC, then
  judged as normal. Lines it can't convert show as "⚠ Not scored", never guessed.
- A warning when you copy a vendor search while playing in a non-English client (searches use English words).
- `tools/build_translations.py` rebuilds the language tables after a game patch.

### Notes
- Level, zone and death tracking still read the log in English only.
- Language data: Exiled Exchange 2 and RePoE (both MIT). See THIRD_PARTY_NOTICES.md.

## [1.8.0-beta] - 2026-12-03

### Added
- Screenshots in the README.
- A small bent spoon in the main window's title plate. Hover over it, then click (click again to wake up).
- **New look for the main window:** the same frame art as the overlays (skull crests, corner webs, title
  plate with your character and version) is now the window's border on Windows, with no Windows title bar:
  drag it by the title plate, use the – and ✕ in the plate, and resize from the grip in the bottom corner. It
  stays on the taskbar and in Alt+Tab. Settings → "Frame art as the window border" switches back to the
  classic Windows border (with a dark title bar). Home is laid
  out as cards: **Your character** with ✔/⚠ marks so problems stand out, **Quick keys** drawn as key caps,
  and **Next up**, which shows Gear Goals' fix-first items and top slots at a glance. The window sizes itself
  to fit its contents. The window fits the tab you're on (taller for Settings, snug for Home) until you resize it
  yourself. A slider on Home makes this window see-through (down to 60%), so you can keep it open
  over the game. Overlay opacity stays in Settings.
- **"A learning aid, not an oracle":** the welcome window, README and How to tab now say plainly that
  verdicts are estimates and can be wrong.
- **Current area:** the area you're in and its area level, shown at the top of Gear Goals.
- **Boss cards:** a short card when you enter a boss's area, with the attacks to watch for, what to bring
  and a link to the community wiki. Cards for the reworked campaign arrive with the 1.0 update; the Tips tab
  lists them, and you can add your own in `bosses.json` in your data folder.
- **Death hints:** after 3 deaths in one area, a short tip on what usually helps.
- **Session summary:** quick menu → This session shows time played, levels gained, areas visited, deaths,
  items checked and the best upgrade found.
- **Self-check** now reports the area read from the log.
- The frame art's outer edges are now crisp, so there's no dark speckled halo around the frames and skulls
  (most visible over light backgrounds), and no thin dark line under the bottom edge.
- Fixed a see-through line down the right side of the frame at larger display scaling (200% and up),
  and a few pinholes in the corners and skulls: some art pixels were exactly the see-through colour.
- Short messages ("Overlay armed…", "copied" and so on) now show in the title plate for a few seconds
  instead of a line above the tabs, so nothing jumps when they come and go. A newer message is never cleared
  early by an older one.
- **Exit from the quick menu:** Ctrl+Shift+E → Exit Exile Advisor, with a second click to confirm so a stray
  click can't close it.
- **The window's ✕ now hides it** instead of closing the tool, so your hotkeys and overlays keep working.
  Bring it back from the quick menu, with an optional show/hide key (Settings → More hotkeys), or by starting
  Exile Advisor again, which now shows the running copy instead of saying it's already running. Settings
  can switch ✕ back to closing.
- **One-click updates:** once a day the tool checks this project's GitHub Releases. When a newer version is
  out, a card says so once, and **Update now** waits on the Home tab and in the quick menu. Clicking it
  downloads the release from GitHub, verifies it against the SHA-256 checksum in the release notes, keeps a
  copy of your current version, installs and restarts. It never updates without your click, and refuses a
  download that can't be verified. Settings can turn the daily check off, or check right away.
- **Safety, privacy and trust:** a new README section answering the hard questions up front (bans, "is it a
  keylogger?", what it reads and writes, the complete list of sites it connects to, admin rights,
  antivirus, checking your download, uninstalling), a matching "Is this safe?" page on the How to tab, and
  SECURITY.md for private security reports.
- **Test suite in the repo:** `python tests/test_all.py` runs over 100 checks on item parsing, scoring, the loot
  filter, log reading, Boss Cards and the updater, with no extra packages.

### Fixed
- **Off-hands your weapon can't use are no longer recommended.** A shield checked by someone using a bow was
  compared with their quiver and could come out as "UPGRADE, WEAR". Now shields, bucklers and foci with a bow
  or another two-handed weapon, and quivers without a bow, say **Can't use this with your weapon** and why.
- **Vendor searches now fit the game's search box.** The box only holds about 50 characters, so longer
  searches were cut off partway through. Searches now use short pieces of item text (for example `cold r` for
  Cold Resistance and `m li` for maximum Life), so up to 7 goals fit. "bow" no longer lights up crossbows,
  and "level of all" is now your skill type (for example Projectile Skills). If a patch raises the limit,
  Loot filter tab → "The game's search box holds" lets the search use the extra room.
- **Lines the tool can't score are no longer silently ignored.** A line with no number in it (like "Always
  Hits" or "Cannot be Frozen") used to be skipped without a word. Now any line it can't score shows on the
  verdict as "⚠ Not scored, so judge it yourself", and SELL/DISENCHANT/SALVAGE advice says to check it first.
- Newly scored: "Bow Attacks fire an additional Arrow", "Gain X% of Damage as Extra Fire/Cold/Lightning/Chaos
  Damage", block chance, maximum resistances, minion life and life per hit. Minor utility lines (flask and charm
  details, stun buildup, light radius and similar) are recognised and deliberately left out of the score.
- The "worth crafting" check for plain white/blue items now also covers armour on a much newer base.
- An item that needs far more Strength, Dexterity or Intelligence than anything you wear now says so (for
  example the Dualstring Bow's 52 Dex), so you can check your character sheet before buying or crafting it.
- Bows with a chance to fire an additional arrow (like the Dualstring Bow's "+50% Surpassing chance to fire an
  additional Arrow") now get credit for it. Before, the line was ignored, so these bows scored too low.
- A plain white or blue weapon on a much newer base (for example a level 28 bow against your level 11 one) is
  now marked KEEP with a crafting note when it's already most of the way to your weapon with no mods. Before,
  it was compared only against your weapon's total damage, mods included, and could be marked SELL.
- Ctrl+C on an item you're already wearing no longer compares it with itself (which said SIDEGRADE and
  suggested disenchanting it). It now says **You're wearing this**, with a WEARING badge, where that slot ranks
  on Gear Goals and what to look for in your next upgrade there. A second copy of an item with different
  rolls is still compared normally.
- Quick menu → Exile Advisor window now brings the window up on the first click when it's open but behind
  the game (it used to hide it, so a second click was needed). It only hides the window when it's already in
  front.
- The web ornament inside the bottom corners of every panel and popup was partly covered by the window's
  contents. Windows now leave room for it, so the whole frame shows at every size.
- Copied Self-check results and `error.log` no longer show your Windows user name, so they're safe to post
  in a public bug report.
- The README said GitHub was the tool's only web access; it now lists everything, including PyPI on first
  start and Path of Building links you paste.

### Changed
- **Licence:** Exile Advisor is now free and source-available under the PolyForm Noncommercial License
  1.0.0 instead of MIT. Using, studying, changing and sharing it stays free for any noncommercial purpose,
  and playing with it on monetized streams and videos is explicitly allowed. Selling it or using it
  commercially needs the author's permission. See LICENSE.
- The game log is now followed as you play (only new lines, every few seconds) instead of only on a hotkey
  press. Settings → "Follow the game log as I play" turns this off; boss cards and death hints each have
  their own switch.

## [1.7.1-beta] - 2026-11-29

### Added
- **Cosmetics in the quick menu:** where to find the cosmetics you own in game, plus one-click links to the
  official shop and your shop watchlist (they open in your browser; Exile Advisor never handles your log-in).

## [1.7.0-beta] - 2026-11-29

First public beta, ahead of the Path of Exile 2 1.0 launch on December 11, 2026.

### Added
- **Item verdicts:** hover an item and press Ctrl+C to see UPGRADE / SIDEGRADE / DOWNGRADE against the
  item you wear in that slot, with a plain-English reason, the stat-by-stat impact and your resistances
  after the swap.
- **Automatic build detection:** class, level and area come from the game's log file; weapon type, damage
  type and defence type come from the gear you capture. No manual setup needed.
- **Gear Goals panel:** what to fix first, which slot to upgrade next and what stats to look for.
- **Action tags:** WEAR, KEEP, SALVAGE, DISENCHANT, SELL or IDENTIFY on every item.
- **Crafting hints:** which currency to use next on items worth keeping, or a warning not to spend any.
- **Rune socket potential:** what filling empty sockets would add.
- **Vendor search:** search text for the vendor and stash search box, with presets (Smart, Resistances,
  Life and defence, Damage, Weapon upgrade, Speed) and a custom search.
- **Loot filter:** built on NeverSink's filter (downloaded on request, updated daily) or on any filter you
  already use, such as Cyberion's or Pecham's, with your build's gear highlighted on top. Strictness
  follows your level.
- **Quick menu (Ctrl+Shift+E):** gear goals, full breakdown, hide overlays, vendor search, loot filter,
  undo and the main window, at your mouse.
- **Tips tab:** build-specific basics, general campaign strategy, class overviews and level reminders.
- **Welcome / About window** explaining what the tool does and how it stays within GGG's third-party
  tool policy.
- **Themes:** 11 built-in colour themes, plus your own (Make my own, Load a theme file).
- **Size setting** (80% to 150%) for TVs, monitors and laptops.
- **Self-check:** tests hotkeys, the game log, the loot filter and the frame art on your PC.
- **Backups:** daily automatic backup of your gear and settings, plus manual backup and restore.
- **Set my level:** for levels gained on another platform (cross-progression), which this PC's log can't see.

### Notes
- Windows only. Requires Python 3.10+ (see the README for setup).
- Not affiliated with or endorsed by Grinding Gear Games.

## Pre-release development (versions 1.0 to 1.6, November 2026)

Private testing builds, summarised:

- **1.0 to 1.2:** core item scoring, auto-detected profile, Gear Goals, NeverSink-based loot filter,
  crafting hints, Self-check, backups and restore.
- **1.3:** quick menu; draggable panels; hotkeys that clashed with PoE2's own keys (G, H, M, F-keys)
  moved into the menu.
- **1.4:** vendor search presets, themes, How to tab, Size setting.
- **1.5 to 1.6:** new frame art from the project's template; darker Grim Iron default theme; every window
  draggable; re-checking an item with Ctrl+C no longer counts as equipping it.
