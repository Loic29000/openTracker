<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/hero-dark.png">
  <img src="docs/hero-light.png" alt="openTracker: free, open-source poker HUD and tracker for Winamax and other rooms" width="760">
</picture>

**A free poker HUD and tracker for Winamax, PokerStars, GGPoker, iPoker, partypoker / PMU, 888poker and WPN: cash games, Expresso, sit and go and tournaments. No account, no subscription, your hands stay on your PC.**

[![Stars](https://img.shields.io/github/stars/loic29000/openTracker?style=flat-square&labelColor=0c0e12&color=21b5a0)](https://github.com/loic29000/openTracker/stargazers)
[![Release](https://img.shields.io/github/v/release/loic29000/openTracker?style=flat-square&labelColor=0c0e12&color=21b5a0)](https://github.com/loic29000/openTracker/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/loic29000/openTracker/total?style=flat-square&labelColor=0c0e12&color=21b5a0)](https://github.com/loic29000/openTracker/releases)
[![Tests](https://img.shields.io/github/actions/workflow/status/loic29000/openTracker/tests.yml?style=flat-square&labelColor=0c0e12&label=tests)](https://github.com/loic29000/openTracker/actions/workflows/tests.yml)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-21b5a0?style=flat-square&labelColor=0c0e12)](LICENSE)

[Download](https://github.com/loic29000/openTracker/releases/latest) ·
[Quick start](#quick-start) ·
[Features](#features) ·
[Report a bug](https://github.com/loic29000/openTracker/issues/new/choose) ·
[Contributing](CONTRIBUTING.md)

</div>

<p align="center">
  <img src="docs/hud_preview.png" alt="openTracker on a 6-max table: one panel per player, and the detailed popup with stats by street, by position and the hands shown at showdown" width="820">
</p>

## Why openTracker

Trackers like PokerTracker 4 or Hand2Note are great, but they cost money and Winamax support is
often an afterthought. openTracker started with Winamax and now reads seven rooms. It does the
part most players actually use (a HUD on the tables, the same core stats, and a way to review
your game afterwards) for free, under the GPL. Everyone runs their own copy at home.

- **It reads files, nothing else.** openTracker only reads the hand histories the poker clients
  write to your disk. No screen reading, no clicks, no hooking into any poker software.
- **No help during a hand.** There is no real-time advice. The study tools (reference ranges,
  equity calculator, replayer decision figures) lock themselves as long as a poker table is
  open. [What openTracker does while you play](docs/fair-play.md) lists it feature by feature, and
  tests keep it that way.
- **Your data stays home.** No server, no account, no telemetry. Everything lives in a local
  SQLite database you can back up or delete. The only request to the internet is an optional
  daily check for a new version, off until you say yes.
- **Checked hand by hand.** Every hand is verified (winnings and pot recalculated against what
  the room wrote) and anything that doesn't add up is flagged.

## A desktop-like app

<p align="center">
  <img src="docs/app_preview.jpg" alt="The analysis app: the side menu with the My hands group open and two bookmarks, the back and forward buttons, the path My hands › Hand review, the Go to box, the hand list and the replayer" width="820">
</p>

The analysis app opens in its own window and works like a desktop program:

- a **side menu** grouped by theme (Home, My hands, Progress, Opponents, Study, Settings);
- **back and forward** through the pages you opened, with the mouse buttons too, and a path of where you are;
- **Go to…** (Ctrl K): type a few letters to jump to any page or bookmark;
- **bookmarks**: star a page and it comes back with its room and game format in one click;
- **quick access** tiles on the home page, a room and a game format picker at the top of every page.

## Features

**On the tables**

- One panel per opponent that follows the table window: VPIP, PFR, 3-bet, AF, steal, c-bet,
  WTSD, W$SD, BB/100… colour-coded by thresholds you choose.
- Double-click for the full popup: 30+ stats with sample sizes, stats by street and by position,
  fold versus bet size, and the last hands shown at showdown.
- Notes, tags and colours per player, plus an automatic profile badge (fish, nit, TAG, LAG,
  maniac) once there are enough hands.
- Automatic notes: rules you can read and edit ("folds to 3-bets", "calling station"…) label a
  player once their sample is large enough.
- Session limits: set a loss, win, duration, hand count or drop from your best point, and get a
  Windows notification when the session reaches it. openTracker never closes a table for you.
- Every game format and table size: cash games (ESCAPE included), Expresso, sit and go and
  multi-table tournaments, heads-up to 10-max. Tournament tables are found by their tournament
  number, and the HUD follows you when a multi-table tournament moves you to another table.
- Drag a panel to move it; positions are remembered per table size (3-max, 6-max, 9-max…).
- Display options: panels only on the table in front, faint panels that show on hover, stat
  descriptions on hover, "–" for stats seen too few times, panels kept inside the screen.
- Filter stats by game format (by default the HUD at an Expresso table only uses Expresso hands),
  by table size and by stakes or buy-in, from the tray menu or the **Settings** tab.
- Three ready-made HUD layouts (basic, standard, detailed), and export or import a HUD setup to
  share it: the file holds stats, colours and rules, never hands or names.

**After the session**

- A dashboard of your own game: winnings in € and in big blinds (with and without showdown),
  all-in EV, results by position, stakes, format and session, and a card for the session in
  progress that updates after each hand.
- Tournament results read from the summary files the rooms write: buy-ins, places, prizes, ROI,
  ITM, results by buy-in and the latest tournaments.
- For each regular opponent, the money that went between you, blinds and multiway pots included.
- Other rooms: PokerStars, iPoker (Betclic and the other skins), partypoker / PMU, 888poker and
  WPN (ACR) hand histories (English) are found and imported by themselves, and GGPoker hands
  downloaded from PokerCraft are read from an import folder. Each room is analysed apart, with its
  own hero, formats, money and tournament results (from the summary files of PokerStars, GGPoker
  and 888poker, the session files of iPoker and the hands of partypoker); the HUD shows on the
  tables of every room, with a seat layout kept per room.
- One game format at a time: pick cash games, Expresso, sit and go or multi-table tournaments at
  the top of the page. Tournament results are counted in chips and big blinds, never mixed with
  euros, and session limits in € or bb only count cash games.
- Hand review with filters (position, won/lost, showdown, pot size, starting hand…), a
  street-by-street replayer with pot odds, bet sizes, minimum defence and SPR at each step, and
  export as text (raw or anonymised) or as an image. Autoplay can go on with the next hand of the
  list, and hands can open on their result.
- A results calendar: every day of the month with its result, week totals, month by month, and
  the curves and hands of any day, week or month.
- **Me vs the field**: your frequencies next to those of the players you actually meet, in the
  same hands, ranked by how unlikely each gap is to be chance, with the hands behind each one.
- 13×13 range grids of what you actually played, by position and stakes.
- Leak detection against indicative 6-max cash-game ranges, goals and progress tracking, and a
  list of your regular opponents.
- Custom stats written as formulas over the counters, usable in the HUD and the popup.

<p align="center">
  <img src="docs/replayer.jpg" alt="The hand replayer: a top-down poker table with the board, the players' panels, bets and the action of the current step" width="760">
</p>

**Study, away from the tables**

- Reference preflop ranges, postflop texture guides and a review of your cash-game hands against
  them (the ranges assume deep stacks, so tournament hands are left out of the review).
- An equity calculator, and an ICM and risk premium calculator for sit and go, Expresso and final
  tables.
- A push/fold solver: the Nash equilibrium of short-stack play, from 2 to 9 players and 1 to 25 big
  blinds, as a 13 x 13 chart with the EV of each hand, in chips, with ICM (each player's stack and
  the prizes, for sit and go bubbles and final tables), with bounties (knockout tournaments, fixed or
  progressive) or with both, plus a button that draws a random table in the chosen mode, and the range in short notation, ready to copy. And a trainer that deals random short-stack
  spots, in chips, with ICM (sit and go and final tables), with bounties (knockout tables, fixed or progressive) or with both, with a random spot button too, or a random mode that mixes them spot by spot, and scores your choices against it, with your mistakes of the session one click away from their chart in the solver or to replay, and a history kept between sessions that shows your weakest spot. The study tools are **refused while a Winamax or PokerStars table,
  or the client of another room, is open**.

**Everyday comfort**

- Dark and light themes, font size and opacity, all from the tray icon.
- Daily automatic database backup, desktop and Start menu shortcuts, start with Windows.
- An anonymised diagnostic report you can attach to a public bug report.
- 14 languages: English (default), French, Spanish, German, Italian, Portuguese, Dutch, Polish,
  Russian, Turkish, Swedish, Japanese, Simplified Chinese and Korean. The language follows
  Windows and can be changed from the tray menu or the **Settings** tab.

## Quick start

1. Download `openTracker-vX.Y.Z-windows.zip` from the
   [latest release](https://github.com/loic29000/openTracker/releases/latest).
2. Unzip it anywhere (for example `Documents\openTracker`) and run `openTracker\openTracker.exe`.
   Python is not needed.
3. In your poker client's options, make sure hand history recording is turned on (and, for
   tournaments, the tournament summaries). openTracker finds the usual folders of Winamax,
   PokerStars, iPoker, partypoker / PMU, 888poker and WPN by itself and imports your past hands;
   add any other folder in **Settings › Poker rooms**. GGPoker hands are downloaded from
   PokerCraft and dropped in the import folder shown there.
4. Open a table: the HUD appears after the first hand. Everything is driven from the openTracker
   icon (a green chip) next to the clock; right-click it. **Installation** in that menu creates
   the shortcuts and can start openTracker with Windows.

> [!NOTE]
> The first time, Windows SmartScreen may say "Windows protected your PC" because the program
> isn't signed: *More info* → *Run anyway*. All the source is here, and each release is built by
> GitHub Actions from this repository ([workflow](.github/workflows/release.yml)), with its notes
> kept in [docs/releases](docs/releases).

To update, turn on **Automatic updates** in **Settings › Tools**: a new version is downloaded
from this project's GitHub releases, checked against the SHA-256 fingerprint GitHub publishes,
and installed the next time openTracker starts (or right away with **Install now and restart**,
once your tables are closed). You can also download the new release yourself and replace the
program folder. Either way your data (database, settings, notes) lives elsewhere and is kept.

**Coming from Fleur?** That was this project's old name. Quit Fleur (tray icon → Quit), then
start openTracker: your database, settings, notes, backups and shortcuts (including start with
Windows) are picked up automatically. You can then delete the old Fleur program folder.

<details>
<summary><b>Command line</b> (from the sources; with the download, use <code>openTracker.exe</code> instead of <code>python -m opentracker</code>)</summary>

```bat
python -m opentracker                      :: import the existing history, then start the HUD
python -m opentracker import               :: import only
python -m opentracker analysis             :: open the analysis window
python -m opentracker dashboard            :: hero dashboard as a local HTML page
python -m opentracker leaks                :: the hero's possible leaks, in the console
python -m opentracker stats                :: the players you meet most
python -m opentracker stats Name           :: all the stats of one player
python -m opentracker stats --list         :: the available stats
python -m opentracker stats Name --seats 6 --bb 0.02   :: filtered stats
python -m opentracker backup               :: back up the database
python -m opentracker install --startup on :: shortcuts, and start with Windows
python -m opentracker config               :: where the config, database and histories are
python -m opentracker windows              :: open window titles (diagnostic)
python -m opentracker diagnostic           :: anonymised report (zip) on the desktop
```

The French command names from earlier versions (`analyse`, `fuites`, `sauvegarde`,
`installer --demarrage oui`, `--sans-fenetre`…) still work.

If the history folder isn't found: `python -m opentracker --history "C:\path\to\history"`.
It is usually `%APPDATA%\winamax\documents\accounts\<name>\history` (current client) or
`Documents\Winamax Poker\accounts\<name>\history` (older ones).
PokerStars histories are read from `%LOCALAPPDATA%\PokerStars*\HandHistory`, iPoker ones from
`C:\Poker\<skin>\History` or `%LOCALAPPDATA%\<skin>\History`, 888poker ones from
`Documents\888poker\HandHistory`, WPN ones from `C:\ACR Poker\handHistory` and partypoker / PMU ones
from the client's `HandHistory` folder. Add any other folder in **Settings**. GGPoker files are read
from the `import` folder next to the settings (shown in **Settings › Poker rooms**).

</details>

<details>
<summary><b>Configuration reference</b> (<code>%APPDATA%\openTracker\config.json</code>)</summary>

Most of it can be edited in the **Settings** tab of the analysis app; the HUD reloads by itself
when the file changes.

| Key | What it does | Default |
|---|---|---|
| `language` | `auto` (Windows language), `en`, `fr`, `es`, `de`, `it`, `pt`, `nl`, `pl`, `ru`, `tr`, `sv`, `ja`, `zh` or `ko` | `auto` |
| `hud_lines` | The stats on each line of a panel | VPIP/PFR/3Bet/AF/hands, … |
| `popup_stats` | The stats in the detailed popup | 27 stats |
| `colors` | Colour thresholds per stat | 6-max cash ranges |
| `show_hero` | Show your own panel | `false` |
| `hud_active_table_only` | Panels only on the table in front | `false` |
| `hud_hover_only` | Faint panels, shown when the mouse is over them | `false` |
| `hud_stat_tooltips` | Name, sample and description of each stat when hovering a panel | `false` |
| `hud_min_cases` | Show "–" for a stat seen fewer times than this (`0` = off) | `0` |
| `hud_keep_on_screen` | Keep panels inside the screen | `true` |
| `hero_at_bottom` | Hero sits at the bottom of the table (Winamax default) | `true` |
| `min_hands_for_colors` | Hands before colours turn on | `10` |
| `profile_min_hands` | Hands before the profile badge shows | `50` |
| `shown_hands_count` | Showdown hands listed in the popup | `8` |
| `stats_filter` | Where the HUD stats come from: `game` (`same`, `family`, `all`), `seats` (`all`, `same`, `hu_apart`), `stakes` (`all`, `same`) | same game format |
| `player_tags` | The tags offered on right-click | fish, reg, nit, LAG, maniac |
| `custom_stats` | Your formula stats | *(none)* |
| `auto_notes`, `show_auto_notes` | Automatic note rules (`null` = the built-in ones) and whether the HUD shows them | built-in, `true` |
| `session_guard` | Session limits: `enabled`, `loss_eur`, `loss_bb`, `win_eur`, `win_bb`, `drawdown_bb`, `minutes`, `hands` | off |
| `day_start_hour` | Hour a playing day starts, for the calendar | `5` |
| `check_updates` | Daily check for a new version: `null` (not asked), `true` or `false` | `null` |
| `auto_update` | Download new versions and install them at the next start (Windows program) | `false` |
| `game_formats` | Formats to import: `cash`, `expresso`, `sng`, `mtt` | all four |
| `auto_backup`, `backup_interval_hours`, `backup_keep` | Automatic backup | on, 24, 10 |
| `font_size`, `opacity`, `history_dirs`, `database` | Appearance and paths | |

Panel positions are stored in `%APPDATA%\openTracker\layouts.json`.

</details>

## How it works

```
poker clients ──write──▶ hand history files
                                 │  watched and parsed
                                 ▼
                  openTracker ──▶ SQLite database ──▶ HUD panels on the tables
                                 │
                                 └──▶ analysis app (local page on 127.0.0.1)
```

- **`opentracker/parser.py`** reads Winamax hand histories, **`parser_stars.py`** PokerStars,
  GGPoker and WPN ones, **`parser_rooms.py`** iPoker, partypoker / PMU and 888poker ones, and
  **`tournaments.py`** the tournament summaries. **`watcher.py`** follows the files as the clients
  write them; the game formats to import are chosen in **Settings**.
- **`stats.py`** computes the PokerTracker-style stats from counters stored per player, so the HUD
  stays fast however many hands you have. **`formulas.py`** evaluates custom stats.
- **`hud/`** is the PySide6 overlay and tray icon. It finds the table windows by their title
  through the Win32 API and only draws on top of them.
- **`web/`** serves the analysis app on `127.0.0.1` with a random token per session, shown in a
  Qt WebEngine window (or your browser).
- **`i18n.py`** and **`locales/`** hold the translations.

### Your data

| Where | What |
|---|---|
| `%APPDATA%\openTracker\opentracker.db` | The hand database, notes and tags |
| `%APPDATA%\openTracker\config.json` | Your settings |
| `%APPDATA%\openTracker\config.before-import.json` | Your settings before the last HUD import |
| `%APPDATA%\openTracker\update_check.json` | When the optional update check last ran |
| `%APPDATA%\openTracker\updates\` | A downloaded update waiting to be installed, and the last install log |
| `%APPDATA%\openTracker\layouts.json` | Panel positions, per room and table size |
| `%APPDATA%\openTracker\bookmarks.json` | Your bookmarks of the analysis app (page names only) |
| `%APPDATA%\openTracker\opentracker.log` | The log |
| `%APPDATA%\openTracker\diagnostic\` | Hands that couldn't be read or don't add up |
| `Documents\openTracker\backups\` | Daily backups (10 kept) |

Delete those folders and everything is gone. The diagnostic report replaces every player name
with `Hero`, `Player1`, `Player2`… and hides your Windows user name, so it can go in a public
issue; read it through first anyway. `diagnostic --raw` keeps the names, for private use only.

## Available stats

| Key | Stat | Key | Stat |
|---|---|---|---|
| `vpip` | VPIP | `cbet` | Flop c-bet |
| `pfr` | PFR | `fcbet` | Fold to flop c-bet |
| `3bet` | 3-bet | `rcbet` | Raise flop c-bet |
| `f3bet` | Fold to 3-bet | `cbet_t` / `fcbet_t` | Turn c-bet / fold to turn c-bet |
| `4bet` | 4-bet | `donk` | Flop donk bet |
| `rfi` | Raise first in | `xr` | Flop check-raise |
| `limp` | Limp | `af` / `afq` | Aggression factor / frequency |
| `cc` | Cold call | `wtsd` | Went to showdown |
| `sqz` | Squeeze | `wsd` | Won money at showdown |
| `steal` | Attempt to steal | `wwsf` | Won when saw flop |
| `fsteal` | Fold vs steal (blinds) | `bb100` | BB/100 |
| `3bsteal` | 3-bet vs steal | `hands` / `net` | Hands / winnings |

Stats by street (`bet_f`, `fvb_t`…), fold versus bet size (`fv_small`, `fv_med`, `fv_big`) and
`overbet` are available too; `python -m opentracker stats --list` prints them all.

## Documentation

| I want to | Read |
|---|---|
| Install and get going | [Quick start](#quick-start) |
| Tune the HUD | The configuration reference under [Quick start](#quick-start), or the **Settings** tab |
| Check what runs while I play | [What openTracker does while you play](docs/fair-play.md) |
| Report a bug or suggest an idea | [Issues](https://github.com/loic29000/openTracker/issues/new/choose) |
| Contribute code or a translation | [Contributing](CONTRIBUTING.md) |
| Run it from source | [Contributing → Run from source](CONTRIBUTING.md#run-from-source) |

## Roadmap

| Release | Theme |
|---|---|
| v1.0.0 | First public release: HUD, analysis app, study tools, 14 languages |
| v1.1.0 | Every game format (Expresso, sit and go, tournaments), session limits, automatic notes, calendar |
| v1.2.0 | Automatic updates |
| v1.2.1 | Yellow dot on Settings when a new version is out |
| v1.3.0 | Tournament results (ROI, ITM), money between you and each opponent, HUD display options, session in progress, ICM calculator |
| v1.4.0 | Push/fold solver and trainer |
| v1.5.0 | ICM in the push/fold solver, a stack for each player |
| v1.6.0 | ICM in the push/fold trainer |
| v1.7.0 | Bounty spots in the push/fold trainer |
| v1.8.0 | Bounties in the push/fold solver |
| v1.9.0 | ICM and bounties together, in the solver and the trainer |
| v1.10.0 | Progressive bounties (PKO) in the push/fold solver |
| v1.11.0 | Progressive bounties (PKO) in the push/fold trainer |
| v1.12.0 | Trainer: fixed and progressive bounties mixed at random |
| v1.13.0 | Trainer: bounty type right in the ICM mode |
| v1.14.0 | Solver: bounty type right in the ICM mode |
| v1.15.0 | Solver: random spot, with fixed or PKO bounties |
| v1.16.0 | Trainer: random spot, with fixed or PKO bounties |
| v1.17.0 | Trainer: random mode mixing chips, ICM and bounties |
| v1.18.0 | Trainer spots and mistakes in the solver, range in short notation |
| v1.19.0 | Trainer: replay your mistakes, history kept between sessions |
| v1.20.0 | PokerStars and GGPoker hand histories, each room analysed apart |
| v1.21.0 | iPoker, partypoker / PMU, 888poker and WPN hands, the HUD on every room, tournament results everywhere |
| v1.22.0 | A polished interface: side menu, back and forward, Go to… (Ctrl K), bookmarks, quick access |
| next | Translations reviewed by native speakers (help welcome, see [CONTRIBUTING](CONTRIBUTING.md)) |
| later | Ideas from the community: tell us in the [issues](https://github.com/loic29000/openTracker/issues/new/choose) |

## Winamax rules and responsible gaming

- A HUD fed by your own hand histories is generally allowed on Winamax; real-time decision tools
  (solvers, live advice) are not. openTracker gives **no advice during a hand** and locks its
  study tools while a table is open. Still, check the current terms before playing for real
  money: how you use it is your responsibility.
- Other rooms have their own rules: PokerStars, GGPoker and the others publish lists of allowed
  and banned tools. Check them before importing hands from those rooms.
- openTracker is an independent project, **not affiliated with Winamax** or any other room.
- Gambling is for adults only and carries risks: debt, isolation, addiction. In France, Joueurs
  Info Service can help: 09 74 75 13 13 (free call).

## Community

- **[Issues](https://github.com/loic29000/openTracker/issues)** for bugs (attach the anonymised
  diagnostic report: tray icon → *Create a diagnostic report*) and feature ideas.
- **[Pull requests](https://github.com/loic29000/openTracker/pulls)** are welcome, translations
  included; start with [CONTRIBUTING.md](CONTRIBUTING.md).

<a href="https://github.com/loic29000/openTracker/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=loic29000/openTracker" alt="Contributors">
</a>

## How openTracker is built

Plainly: **openTracker is developed with [Claude Code](https://claude.com/claude-code)**,
Anthropic's coding agent. A large share of the code, tests and documentation is drafted in Claude
Code sessions.

- **A person decides and ships.** What goes in and every release are the maintainer's call, and
  the HUD is tried on real Winamax tables.
- **Tests hold the logic in place.** The parser, the stats and the analysis are covered by tests
  that run on Windows and Linux on every push and pull request.
- **The app doesn't need an AI.** Nothing in openTracker calls an AI service. The only internet
  requests are the optional update check and, if you turn them on, the automatic updates.

## Support

openTracker is free and stays free: GPL, no paid tier, nothing held back. A star, a bug report, a
translation or a pull request is the best way to help.

## Acknowledgements

Several ideas in openTracker come from [fpdb-3](https://github.com/jejellyroll-fr/fpdb-3), the free
poker database: session limits, the results calendar, comparing yourself with the field, the
replayer's decision figures, automatic notes, and a page that says what runs during play. They
were written again for openTracker; no fpdb code is included.

## License

openTracker is free software under the [GNU GPL v3](LICENSE): you can use, study, modify and
share it for free, as long as any version you distribute stays free, under the same license and
with its source code.
