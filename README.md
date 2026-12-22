# Exile Advisor (Path of Exile 2 and Path of Exile 1)

> **Public beta.** It works end to end, but expect rough edges, especially in the first week after PoE2 1.0 (Dec 11, 2026). Bug reports help a lot: see [Troubleshooting](#troubleshooting).

The early acts are forgiving. The wall comes later: a boss that suddenly flattens you, resistances that quietly fell behind, a stash full of rares you can't tell apart. That's where a lot of players put the game down. Exile Advisor is built to get you through it.

> **A learning aid, not an oracle.** Verdicts are estimates built from the item's text and a simplified picture of your build. Exile Advisor can be wrong, especially with unusual items, uniques and right after a game patch. Use it to learn what to look for, and trust your own judgment for big decisions.

Press **Ctrl+C** on any item and get a verdict for *your* build: should you wear it, keep it, salvage it or sell it, and why, in plain English. It also builds your loot filter, tells you what to upgrade next, picks supports for your skills, tells you what to cut your Uncut Gems into and shows Boss Cards as you play. No typing, no build codes.

[![Watch the demo video on YouTube: Exile Advisor in game, with Gear Goals, an item verdict and the game's inventory](docs/video-thumb.jpg)](https://youtu.be/YGtOvv95Sd8)

<p align="center">
  <img src="docs/verdict.jpg" alt="An item verdict: UPGRADE +20% vs your Body Armour, with the reasons stat by stat and resistances after the swap" width="40%">
  &nbsp;
  <img src="docs/gear-goals.jpg" alt="Gear Goals: what to fix first and the upgrade order by slot, with what to look for" width="38%">
</p>

<p align="center">
  <img src="docs/main-window.jpg" alt="The main window and the welcome screen, which explains what the tool reads and how it stays within GGG's rules" width="70%">
</p>

**[⬇ Download the latest version](https://github.com/MrAnderson-101/exile-advisor/releases)** (pick `ExileAdvisor.zip` under Assets), then follow [Install](#install-2-minutes).

Free and source-available. Playing with it on stream or video is always fine; selling it isn't (see [License](#license)).

**Plays PoE1 too.** One app for both games: it follows whichever game you're playing (see [PoE1 and PoE2](#poe1-and-poe2)).

**New here? Read [Safety, privacy and trust](#safety-privacy-and-trust) first.** It covers what the tool can and can't see, everything it connects to, and how to check all of it yourself.

## What's new

See [CHANGELOG.md](CHANGELOG.md) for every release.

## Install (2 minutes)
Needs: Windows 10 or 11, and PoE2 running on that PC (Steam or standalone). Console and cloud gaming (GeForce NOW and similar) can't run overlays. Item checks work in the English, Russian, German, Portuguese, Spanish, Japanese, Korean and Traditional Chinese game clients (see [Game languages](#game-languages)).

1. Install **Python 3.10 or newer** (the latest from python.org is best) and tick **"Add python.exe to PATH"** in the installer.
2. Download `ExileAdvisor.zip` from [Releases](https://github.com/MrAnderson-101/exile-advisor/releases) (under Assets, not "Source code"), right-click it → **Extract All**, then double-click **Run Exile Advisor.bat**. The first start installs one small library.
3. Set PoE2 to **Windowed Fullscreen** (Options → Graphics). It looks like fullscreen, overlays draw on top, and **Ctrl+Shift+E → Exile Advisor window** brings this window up whenever you need it.
4. In game, hover each item you're wearing and press **Ctrl+C**. For the first 10 minutes with a character a plain Ctrl+C fills an empty slot (after that, **Ctrl+Alt+C** saves gear, so checking your stash never changes what you wear). *My gear → Gear checklist* shows what's still missing. That's the setup.
   - **Faster:** import every slot at once from **Path of Building**: in PoB, *Import/Export Build* → import your character from your account (it must be public) → *Generate* and copy the build code → in Exile Advisor, *My gear → Import from Path of Building (paste)*.

## Using it
| You do | You get |
|---|---|
| **Ctrl+C** on any item | Verdict (UPGRADE / SIDEGRADE / DOWNGRADE), a plain-English summary, an action badge (WEAR / KEEP / SALVAGE / DISENCHANT / SELL / IDENTIFY), and its potential with runes |
| Put something on, then **Ctrl+Alt+C** it | Saved as what you're wearing. Undo with Ctrl+Shift+Z or the *My gear* tab |
| Two one-handed weapons? **Ctrl+Alt+C** your main hand, then your off hand | They're saved as Weapon 1 and Weapon 2 |
| Swap between weapon sets? Switch to set II or III in game and **Ctrl+Alt+C** its weapon | Saved as Weapon set II / III; your main weapon stays. Wrong set? One click on the card, or *My gear → Move weapon to set…* |
| **Drag any window** | Panels, the item popup and the quick menu: grab anywhere and move. Panels remember where you put them |
| **Ctrl+Shift+Space** | Full breakdown: why, resistances after the swap, best finds in this area, recent checks |
| **Ctrl+Shift+E → What do I do now?** | Your few most important next steps, best first: resistance gaps (the next boss's elements first), unspent passive points, unused Spirit, an old weapon, ring bases working against you, empty charm slots |
| **Ctrl+C a charm or flask** | Compared with yours of the same kind: uses before it's empty, refill speed, duration, recovery. A different charm says what it guards against |
| **Ctrl+Shift+E** | Quick menu at your mouse: What do I do now?, Gear goals, Full breakdown, Boss card, Hide/show overlays, Vendor search, Update loot filter, Undo, This session, Cosmetics, Exile Advisor window |
| **Boss cards and death hints** | Enter a boss's area and a card checks you're ready (your resistances against what it hits with, an old weapon, its weakness), then what to watch for and what to bring. More bosses arrive with the 1.0 update. Three deaths in one area brings a tip |
| **Ctrl+Shift+V**, or click the 🔍 line on Gear Goals | Copies a search that follows your Gear Goals (weakest resistances first, your weapon type if it's old, then what your weakest slots want). Ctrl+V it into a vendor's search box and matching items light up on every tab. The game's box holds about 50 characters, so the search uses short codes like `cold r` and `m li` |
| **Ctrl+Shift+Z / Ctrl+Shift+F** | Undo last gear change / update loot filter |
| **Home → Make my loot filter** | NeverSink's filter + your build's gear lit up in your colour theme |

It works out by itself:
- **Your build** (bow, spells, minions or melee; element; armour type) from the gear you wear.
- **Your level, class and current area** from the game's own log file. If it isn't found: Home → *Find game log…* (`Path of Exile 2\logs\Client.txt`).
- **Your resistances** from your gear (optional: type the character sheet numbers on *My gear → Advanced* for exact ones; runes, charms and passives count there too. Add unspent passive points and spare Spirit there and *What do I do now?* uses them).

## What it judges well, and its limits
- Weapons by real DPS; armour by its actual Armour/Evasion/Energy Shield; life, resistances, damage mods, crit, speed and more.
- The score is a weighted estimate, not a full damage simulation. For a big purchase, Path of Building 2 gives exact numbers.
- Uniques with special effects it can't score get flagged "price-check before selling".
- It can't see your character sheet, so it warns when an item needs far more Strength, Dexterity or Intelligence than anything you wear. Type your attributes on *My gear → Advanced* for an exact check.
- Any other line it can't score is shown on the verdict as **⚠ Not scored, so judge it yourself**, and the SELL/DISENCHANT advice tells you to check that line first. Nothing is silently ignored.
- Lines it can't read are saved to `unknown_mods.txt` (Settings → Report a problem) so they can be added.

## Skill gems (PoE2)
Stop googling which supports go with which skill.

- **Ctrl+C a skill gem:** its best supports, best first, with why each one fits and any trade-off (like *less damage after chaining*). The skill is added to your list on the **Skills & Builds** tab. In the game's Skills panel (G), hover the gem's round icon. Skills with a crossed-swords icon come from an item, not a gem: add those on the Skills & Builds tab.
- **Ctrl+C an Uncut Gem before you cut it:** what to cut it into for *your* build (your weapon, your main skill's element, what you're missing, like a movement skill or a buff), plus anything worth waiting for at a higher level. Copying never cuts a gem.
- **Plan a build around a skill:** its supports, a buff, a movement skill and a mark or curse that fit your weapon, the Spirit they reserve, and the gear stats to look for.
- **Support Gem Capacity:** type what the top of the game's Skills panel shows (like `4/7 3/5 1/6`) and supports of a colour you're full on are flagged and ranked down.
- **Skills & Builds tab:** look up any skill or support (filter by *Fits my weapon* or *Fits my main skill*), set your main skill, or type in an uncut gem's level to plan ahead. Buffs show whether they fit your spare Spirit.

It only suggests supports the game's own rules allow on that skill, and puts the ones the game itself recommends first. Each support is labelled **✔ Works** (the game's rules allow it) or **★ Game's pick** (GGG lists it for that skill), so you know what a suggestion rests on. For proven builds, every skill links to Maxroll and Mobalytics guides, opened in your own browser (Exile Advisor doesn't download those pages). The data comes straight from the game files (via RePoE, MIT) and is updated each patch. It's a starting point, not a damage calculator: for exact numbers, use Path of Building.

## Build Plan (PoE2)
Follow a guide without alt-tabbing. Copy a guide's Path of Building code (Maxroll and Mobalytics guides have a Copy PoB button), click **Build Plan → Paste guide 1**, and you get **Do this now**: up to five steps that matter, best first. That covers low resistances, which uncut gem to cut for the guide's skills, its supports, empty sockets and the uniques it uses. Tick steps off, or say *Not now*. Levelling stages switch by your level, and you can keep two guides per character (levelling and endgame). Paste your own PoB export too and it compares passive trees.

Once a guide is in, the plan follows you around the game:
- **"Your plan needs this"** on items and uncut gems you Ctrl+C: a unique the guide wears, the base it uses for a slot, or the skills an uncut gem can become.
- **Level-up notes:** a slim note (never a pop-up you have to close) when the guide's next stage starts or a new step opens up.
- **Guide-weighted scores:** item verdicts lean toward the stats on the guide's gear for your stage.
- **Loot filter highlights:** the guide's uniques and bases, and uncut gems of the level its next skills need.

Each can be switched off in Settings (the filter one on the Loot filter tab).

**What I have** (inside Build Plan) is a clickable grid of your uncut gems by level, plus runes and soul cores, so the plan knows what you can cut. A **stash sweep** counts them as you Ctrl+C through a stash tab, and when you click Done it totals what you swept: gems and runes, your currency (with its value from GGG's hourly prices when that feed is on) and any gear you passed that beats what you wear.

The build code is decoded on your PC. Exile Advisor never opens Maxroll, Mobalytics or any guide site: you copy the code there yourself. Path of Building doesn't need to be installed.

## Look it up (PoE2)
Ctrl+C a quest item to see what it's for and where to take it. Entering an area with a permanent bonus (Spirit, resistances, passive points, Acts 1-6) shows a short checklist, and entering a league mechanic's hub explains what to do. Explained so far: Atziri's Temple, Trial of Chaos, Breach, Delirium, Ritual, Expedition, Abyss, uncut gems and sockets, plus a soul core list (what each is for; Ctrl+C one in game too). The **Look it up** tab searches all of it plus every skill gem. Notes are written in our own words and link to their sources (the PoE2 wiki and others); no wiki text is copied.

In town these cards stay until you click them. In a combat area you only get a slim notice that fades, and the card waits until you're back in town.

## Crafting & selling (PoE2)
Ctrl+C items as you loot and Exile Advisor reads every mod's **tier** (T1 = best) from the game's own data, no advanced copy needed. Items worth your time get a **pulsing banner** (gold to sell, teal to craft, orange for uniques) and a crafting card:

- **💰 Worth a price check:** top-tier mods buyers want. *Settings → Value alerts* sets how many: Strict (3), Normal (2 plus 3 good ones) or Generous (2). Don't craft on it first.
- **⚒ Crafting project:** strong mods with room for more, or a strong magic start.
- **⚒ Crafting base:** a top base at item level 75+ (81+ rolls the very best tiers).

The card lists each mod's tier and side (prefix/suffix), how well it rolled, what to do next in order (Transmutation → Augmentation → Regal → Exalted Orbs with Sinistral/Dextral omens, Annulment, Fracturing, Divine), and a **Price check** link that opens the official trade site with a search for items like yours. **Quick menu → Crafting & selling** has the whole guide, including gold gambling. Playing SSF? *Settings → I play SSF* drops the trade links and says "keep it" instead.

Exile Advisor never contacts the trade site: the Price check link opens in your own browser, where you see the prices.

## Prices and the castle war (PoE2)
Both come straight from Grinding Gear Games' own public feeds: no login, nothing about you is sent.

- **Currency prices:** *Quick menu → Currency prices* shows 1 Divine in Exalts, 1 Chaos in Exalts and the biggest markets of the last hour on the in-game Currency Exchange. **Ctrl+C any currency**, omen, rune or soul core and a card shows what it's worth, for the whole stack too. Crafting cards show what the orbs in their steps cost right now. These are each hour's average trades, so real offers can be a bit higher or lower.
- **Castle War:** *Quick menu → Castle War* shows each faction's castles, commanders and strength, castles with something happening, and the latest captures. Type your account name in Settings (`Name#1234` or just `Name`) to see your own castles and how many enemy castles border each one.

Both have their own tab in the main window too: **Crafting & Trade** (every price with search and sort, a converter, and your flagged items kept between sessions) and **Castle War** (a clickable map of every castle, yours outlined).

Prices are downloaded at most once an hour, the castle map only when you open its card or tab (then every 3 minutes while the tab stays open). Both follow your *Trade league* setting. Untick *Settings → Prices and castle war from GGG's public feeds* to turn them off.

## Cosmetics
The **Cosmetics** tab is a checklist of what you own and want, shared by PoE1 and PoE2 like your account's cosmetics. To fill it, open your account page on pathofexile.com → **View microtransactions**, click the page, press Ctrl+A then Ctrl+C, and click **Import from clipboard**. Repeat for each page; only new items are added, so do it again after a purchase. Then type in **Do I own this?** before you buy. Exile Advisor never opens that page itself: it only reads what you copy. The list is saved on your PC (`%APPDATA%\ExileAdvisor\cosmetics.json`) as soon as anything changes, kept through updates, and included in the daily backups. No GGG pictures are included (they're GGG's art); you can attach your own screenshot to any item.

## Home banner picture
The Home tab shows your character over a banner picture: a sorcerer battle by default (no game art; the Fuzz theme uses falling code), with *ruins at dusk* as another pick. **Settings → Background picture** also lets you use your own picture, falling code (animated) or none.

**Fuzz theme:** Steam friends-list colours with a gunmetal frame whose skulls are made of green code. Pick it in Settings → Theme. Synthwave (hot pink skulls) and Toxic (lime and pink skulls) are lit on a gloss-black frame; Christmas puts the window in a photo-real snowy gilt frame wrapped in twinkling C9 bulbs, with a different Christmas picture on the Home banner each start, in falling snow; Obsidian (gloss black) and The Void (rainbow black glass) sit in the same list. Your picture stays on your PC.

## Several characters
Each character keeps its own gear, skills and stats. Exile Advisor switches by itself when the game log shows you on another character, and you can switch by hand on **My gear → Character**.

## PoE1 and PoE2
One download covers both games. Exile Advisor picks the game whose log was written last, which is the one you're playing, and switches when you change games. To fix it to one game, use **Settings → Game**.

- **PoE2** is the main game and has every feature. Its window has a bronze frame with blood-red skulls.
- **PoE1 support is new (1.11.0-beta).** Gear capture, item verdicts, Gear Goals, the coach's resistance and passive-point tips, and loot filters built on [NeverSink's PoE1 filter](https://github.com/NeverSinkDev/NeverSink-Filter) all work. PoE1 item checks are still being tuned with real items, and Boss Cards and the other game languages are PoE2-only for now. Its window has a steel-blue frame with silver skulls.
- Each game keeps its **own gear, game log and loot filter settings**. Your size, theme, hotkeys and overlay positions are shared.
- Prefer the original look? Tick **Settings → Classic bronze frame**.

## Game languages
PoE2's item checks (Ctrl+C) work in the **English, Russian, German, Portuguese, Spanish, Japanese, Korean and Traditional Chinese** game clients. When you copy an item in another language, Exile Advisor converts the text to English on your PC first, then judges it exactly as it would in English. Nothing is sent anywhere.

Support for languages other than English is **new and experimental**:
- A line it can't convert is shown as **⚠ Not scored**, never guessed. If you see one, a [bug report](https://github.com/MrAnderson-101/exile-advisor/issues/new/choose) with the copied item text (Ctrl+C, then paste) helps fix it for everyone.
- **Vendor searches** use English words, so they won't light anything up in a non-English client. Exile Advisor tells you when you copy one.
- **Level, zone and death tracking** read the game's log file, which uses your client's language, so for now these work in English only. Set your level by hand on Home → Set my level….
- The translations come from [Exiled Exchange 2](https://github.com/Kvan7/Exiled-Exchange-2)'s game data (MIT licence). See [Credits](#credits).

## Loot filter
Pick the base filter on the *Loot filter* tab:
- **NeverSink's filter** for the game you're playing (default): downloaded from its official GitHub on first use and checked for updates daily, with strictness picked for your level (Regular → Semi-Strict → Strict).
- **Any filter you already use**, such as Cyberion's or Pecham's from the PoE forums, or your own: put the `.filter` file in `Documents\My Games\Path of Exile 2` (PoE1: `Documents\My Games\Path of Exile`) and it appears in the list. Exile Advisor never downloads or redistributes these; it only layers your build's rules on top, on your PC.

On top of the base, in your choice of highlight colours (Exile Magenta, Ember Gold or Frost Cyan):
1. Chase tier: top-tier rares on your exact bases (beam, star, sound).
2. Every rare of your weapon type, and rares on your bases.
3. Rare armour with your defence type, and rare jewellery.
4. White/blue crafting bases.
Optionally, it hides white/blue gear your build can't use (rares and uniques always show). It rewrites itself when you change gear: re-pick *ExileAdvisor* in Options → Game → Item Filter. Game filters can't change the font; they style size, colours, beams, map icons and sounds.

## Safety, privacy and trust
Straight answers to the questions you should ask about any tool that runs next to your game. Every claim here can be checked in the code, which is all plain Python in this repo, with a test suite in `tests/` (run `python tests/test_all.py`).

### Will I get banned?
Exile Advisor is built to follow GGG's [third-party tool policy](https://www.pathofexile.com/developer/docs#policy) (details in the next section). GGG doesn't approve or endorse any third-party tool and can change its rules, so no tool can honestly promise "100% safe". What this one does is stay well inside the published rules: it never touches the game, its memory or its files, and never presses keys or clicks for you.

### Is it a keylogger?
No. Exile Advisor uses the open-source [`keyboard`](https://github.com/boppreh/keyboard) library to notice its own hotkeys (Ctrl+C, Ctrl+Alt+C, Ctrl+Shift+E and the others in Settings). Like every global-hotkey tool on Windows, the library is shown each key press so it can spot those combinations.
- Key presses that aren't one of its hotkeys are ignored. Nothing you type is recorded, saved or sent anywhere.
- Your key presses still reach the game unchanged: the tool never blocks, changes or adds a key.
- Its hotkeys only do something while PoE2 or Exile Advisor is the active window.
- To check: search `exile_advisor.py` for `add_hotkey`. Those lines are the only places it listens, each with `suppress=False` (meaning keys are never blocked).

### What it reads
- **The clipboard:** once, right after you press Ctrl+C on an item (the game copies the item's text; the tool reads it). Never on a timer.
- **The game's log** (`Path of Exile 2\logs\Client.txt`, or `Path of Exile\logs\Client.txt` for PoE1): your level, class, current area, area level and deaths. Only new lines, every few seconds. Settings can limit it to hotkey presses.
- **Its own files** in `%APPDATA%\ExileAdvisor\`.

It never reads the game's memory, never takes screenshots or reads the screen, and never reads other programs or your other files.

### What it writes
- `%APPDATA%\ExileAdvisor\`: your captured gear (`build.json`; PoE1: `build_poe1.json`), settings, themes, daily backups, the downloaded NeverSink filter, your cosmetics checklist (`cosmetics.json`), items flagged for crafting (`flagged_poe2.json`), last hour's prices (`market_poe2.json`), and two text files you can open any time: `error.log` (crash details) and `unknown_mods.txt` (item lines it couldn't read).
- `Documents\My Games\Path of Exile 2\ExileAdvisor.filter` (PoE1: `Documents\My Games\Path of Exile\ExileAdvisor.filter`): its own loot filter, which you choose in the game's options.
- Only if you ask in Settings: a Windows start-up shortcut and a desktop shortcut.

It never changes game files or the game's settings.

### Everything it connects to
| When | Where | Why |
|---|---|---|
| First start only | PyPI (pypi.org), through Python's own `pip` | Installs the `keyboard` library |
| When you make a loot filter, then once a day (Settings can turn this off) | GitHub (github.com) | Downloads NeverSink's filter and checks for a newer version |
| Once a day (Settings can turn this off) | GitHub (api.github.com) | Checks this repo's Releases for a newer Exile Advisor and tells you if there is one |
| Only when you click **Update now** | GitHub (github.com and its download servers) | Downloads that release's zip. See [Updating](#updating) |
| Only if you paste a Path of Building link | pobb.in | Fetches that build code |
| PoE2, at most once an hour while you use it (Settings can turn this off) | Grinding Gear Games (web.poecdn.com/api/currency-exchange) | Last hour's Currency Exchange prices. A public feed: no login, nothing about you is sent |
| PoE2, only when you open the Castle War card, or every 3 minutes while its tab is open (Settings can turn this off) | Grinding Gear Games (web.poecdn.com/api/endgame-castles) | The league's castle map. A public feed: no login, nothing about you is sent |

That's the complete list. Links you click in the quick menu, on a Boss Card, on the Skills & Builds tab or on a crafting card (the PoE shop, the community wiki, build guides, the official trade site) open in your own browser; Exile Advisor doesn't handle those pages. Like any web request, the sites above see your IP address.

**No accounts, no tracking.** No analytics, no telemetry, no ads, no sign-in. It never asks for your Path of Exile password, session or `POESESSID`, and it never logs in to GGG. The only GGG addresses it opens are the two public feeds above, which anyone can open in a browser; each request names Exile Advisor and links this repo (its User-Agent), as GGG asks. Nothing leaves your PC unless you choose to share it, for example by copying Self-check results into a bug report.

### Does it need admin rights?
No. Run it as a normal user. Don't run it as administrator; it doesn't need it.

### My antivirus warned about it
New tools that listen for global hotkeys sometimes trigger antivirus warnings, especially before they're widely used. Exile Advisor ships as readable Python source (no compiled .exe), so you or anyone you trust can read exactly what runs. If you're unsure, don't run it: open an issue and ask.

### Updating
When a new version is out, a card says so once, and the Home tab and the quick menu show **Update now** until you update. Nothing happens until you click it. Then Exile Advisor:
1. Downloads the release's `ExileAdvisor.zip` from this repo's Releases page (it refuses any other site).
2. Checks it against the SHA-256 checksum published in the release notes. If the checksum is missing or doesn't match, it stops and changes nothing.
3. Checks the zip only contains the program's own folder.
4. Saves a copy of your current version in `%APPDATA%\ExileAdvisor\updates\previous-version\`, then installs the new one and restarts. If installing fails partway, it puts the old version back.

Your gear, settings and themes aren't touched. Prefer to do it by hand? Download the zip from Releases and unzip it over your old folder; that works too.

### Check your download
Download only from this repo's [Releases](https://github.com/MrAnderson-101/exile-advisor/releases) page. Each release lists the SHA-256 checksum of its zip. To check yours, open PowerShell in your Downloads folder and run:

```powershell
Get-FileHash .\ExileAdvisor.zip -Algorithm SHA256
```

The value it prints must match the one in the release notes exactly. If it doesn't, delete the file and don't run it.

### Uninstall
1. Settings → untick *Start Exile Advisor with Windows* (if you ticked it), then close Exile Advisor.
2. Delete the Exile Advisor folder you unzipped, and `%APPDATA%\ExileAdvisor\` (paste that into File Explorer's address bar).
3. Delete `Documents\My Games\Path of Exile 2\ExileAdvisor.filter`, and pick another filter in the game's options.
4. Optional: remove the hotkey library with `py -m pip uninstall keyboard`.

Nothing else is left behind: no registry entries, no services, no background tasks.

### Found a security problem?
Please report it privately; see [SECURITY.md](SECURITY.md).

## Compliance with GGG's third-party policy
Checked against https://www.pathofexile.com/developer/docs#policy

| Policy rule | What Exile Advisor does |
|---|---|
| Separate program; no interacting with the game client or its files | No memory reading, no injection, never changes game files. In the game's folders it writes only its own `.filter` file. |
| Macros: manual trigger only; one game action per key press | Sends **zero** keys or clicks. You press Ctrl+C; the game copies the item itself. |
| Screen/clipboard: one read per manual key press, user aware | Exactly one clipboard read per press, shown to you. |
| Game logs may be used by overlays when the user knows | Reads `Client.txt` for level, class, area, area level and deaths: only new lines, every few seconds (Settings can limit this to hotkey presses). Shown on Home. |
| API use needs OAuth + rate limits | Uses only GGG's two public, no-login feeds (Currency Exchange digests and the castle war), at most once an hour (castles only while you look at them, at most every 3 minutes), with a User-Agent naming the tool. If GGG asks it to slow down (HTTP 429) it waits as long as GGG says. Never uses the trade site's API, never asks for your login or session. Its full list of web access is under [Safety, privacy and trust](#safety-privacy-and-trust). |

No auto-equip, auto-buy, auto-pickup or auto-click, ever. Extra hotkeys (Ctrl+Shift+E/V/Z/F) and the quick menu only control Exile Advisor's own windows, and only react while PoE2 or Exile Advisor is the active window. Exile Advisor never changes the game's display mode or settings.

## Troubleshooting
- **No popup:** is Exile Advisor running (one copy only)? Is PoE2 in Windowed Fullscreen? Try Settings → Test with clipboard item.
- **Skulls missing on the overlays:** the `assets` folder must sit next to `exile_advisor.py`; extract the whole zip.
- **Level says "estimated":** use Home → Find game log….
- **Level is behind** (you also play on console): Home → Set my level…. It switches back to the log once you level up on this PC.
- **Something else looks off:** How to tab → Run Self-check…, then Copy results and paste them into a [bug report](https://github.com/MrAnderson-101/exile-advisor/issues/new/choose).
- **Loot filter error in game:** Loot filter tab → untick the chase tier, write it again.
- **Non-English client and a line shows ⚠ Not scored:** copy the item (Ctrl+C) and paste it into a [bug report](https://github.com/MrAnderson-101/exile-advisor/issues/new/choose).
- **Anything else:** Settings → Report a problem opens the folder with `error.log` to attach.

Your data lives in `%APPDATA%\ExileAdvisor\` (gear, settings, logs).

## Credits
Loot filter base: **NeverSink's filters**, MIT licence, (c) NeverSink. PoE2: https://github.com/NeverSinkDev/NeverSink-Filter-for-PoE2, PoE1: https://github.com/NeverSinkDev/NeverSink-Filter (its licence is saved next to it as `NeverSink-LICENSE.txt`).
Skill gem data (`assets/gems`) is built by `tools/build_gem_data.py` from **RePoE**'s PoE2 export (MIT, https://github.com/repoe-fork/poe2). Game-language tables (`assets/i18n`) are built by `tools/build_translations.py` from **Exiled Exchange 2**'s data (MIT, https://github.com/Kvan7/Exiled-Exchange-2) and **RePoE** (MIT, https://github.com/repoe-fork). Their licences are in `assets/i18n`.
Frame art is cut from the project's own frame template by `tools/extract_frame_art.py`. See THIRD_PARTY_NOTICES.md.

This product isn't affiliated with or endorsed by Grinding Gear Games in any way. It isn't affiliated with or endorsed by NeverSink either.

## License
Copyright 2026 Mike Anderson ([MrAnderson-101](https://github.com/MrAnderson-101)).

Exile Advisor is free and source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE).
- **You can:** use it, study the code, change it and share it, free, for any noncommercial purpose.
- **Streamers and creators:** playing with Exile Advisor, including on monetized streams, videos and other content, is always fine.
- **You can't, without written permission:** sell, rent or charge for it or any version of it, put it or any version of it behind a paywall or advertising, or include it in a commercial product or service.
- **Commercial licensing:** ask first by [opening an issue](https://github.com/MrAnderson-101/exile-advisor/issues).

The full terms, including this extra permission for streamers and creators, are in [LICENSE](LICENSE).
