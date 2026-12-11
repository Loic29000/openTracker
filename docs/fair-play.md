# What openTracker does while you play

Winamax, like most rooms, bans real-time assistance and limits which tools may run next to its
client. This page lists, feature by feature, what openTracker does during play and what it only
does afterwards, so you can check it against the rules before you play. It is also written for
anyone reviewing the tool on a room's behalf.

**The room's terms prevail.** This page describes openTracker; it does not say what Winamax
allows. Rules change: read the current terms, and ask Winamax support when a feature is not
clearly covered.

## What openTracker never does

- It never shows a recommended action: no "fold", "call" or "raise", no best play, no colour
  that means "do this".
- It never computes an equity, a range or a strategy for the hand you are playing.
- It never sends a click, a keystroke or any other input to the Winamax client, and never opens,
  closes or sits out at a table.
- It never captures the screen, never reads the client's memory or traffic, and never reads the
  table window's content. It only asks Windows for the position and the title of the table
  windows, to place the panels.
- It never sends your hands or your stats anywhere. Everything stays in a database on your PC.

These points are checked by tests that run on every change (`tests/test_fair_play.py`): a test
fails if any module gains code that sends input to another program, captures the screen or reads
another process's memory, if any module other than the optional update check talks to the
internet, or if a study route answers while a table is open.

## During play

| Feature | What it reads | What it shows |
| --- | --- | --- |
| **Import** | The hand history files Winamax writes, as they appear | Nothing at the table: the hands go into your database |
| **HUD panels and popup** | Your database; the list of windows (title and position), and which window is in front when "only on the table in front" is on | Each player's history: rates such as VPIP or 3-bet, sample sizes, your notes and tags |
| **Profile badge and automatic notes** | Your database | Labels computed from a player's past stats ("Fish", "Folds to 3-bets"…), with rules you can read and change |
| **Session limits** | Your imported hands | Your session's result, duration and hands in the icon menu, and a Windows notification when a limit you set is reached. Informational only: nothing is closed or stopped |
| **Session in progress** (dashboard) | Your imported hands | Your own result so far: hands, winnings, BB/100, with and without showdown. Nothing about the other players and nothing about the hand being played |
| **Tournament results** | The summary files Winamax writes once a tournament is over | Your buy-ins, places, prizes, ROI and ITM |
| **Analysis app** | Your database | Your results, sessions, calendar and hand review |

Everything the HUD shows is a player's *history*: what they did in hands that are already over.

## Locked while a table is open

As soon as a Winamax or PokerStars table is open, or while the client of another room runs
(GGPoker, iPoker skins, partypoker / PMU, 888poker, WPN), these are refused, and unlock by themselves
once the table (or the client) is closed. PokerStars tables are recognised by their window class
and the other clients by their program name: nothing on screen is read. When the windows can't be listed, the tools stay locked.

- the reference preflop ranges, the postflop guidelines and the review of your decisions against
  them;
- the equity calculator, and the ICM and risk premium calculator;
- the push/fold solver and the push/fold trainer;
- the GTO verdicts in the hand list;
- the decision figures in the replayer (pot odds, size of a bet as a share of the pot, minimum
  defence, SPR).

## After the session

The calendar, "Me vs the field", the leak list, goals, ranges, all-in EV and the replayer
analyse finished hands. They give you things to study; none of them looks at a hand in progress.

## Which hands are in your database

The HUD's figures come from whatever is in the database. openTracker imports the hand histories
of your own Winamax account. Winamax forbids datamining and the use of hands you didn't play
(bought or shared databases): don't import them.

## Updates

If you turn the check on (it is off until you answer the question on the Home page), openTracker
asks GitHub once a day for the number of the latest release. The request carries no identifier and
nothing about your hands.

Automatic updates are a separate switch in **Settings › Tools**, off by default. When it is on, a
new release is downloaded only from this project's GitHub releases, and only kept if its SHA-256
matches the fingerprint GitHub publishes for it. It is installed when openTracker starts, or when
you click **Install now and restart**, which is refused while a Winamax table is open so the HUD
never disappears mid-hand. The update replaces the program files only; your data is not touched.
