# BO2-SR Speedrun & Anti-Cheat 2.1

**Call of Duty: Black Ops II** (415608C3) · ported mod · id `bo2-sr-speedrun` · manifest [`415608C3-bo2srspeedrun.json`](415608C3-bo2srspeedrun.json)

Timer, splits, attempts and a live verification line with tamper checks for BO2 Zombies (offline).

| | |
|---|---|
| Made for | Xbox 360 – Call of Duty: Black Ops II (TU18) |
| Ported to | Xbox 360 – Call of Duty: Black Ops II |
| Converted with | gsc-tool  |
| Original mod by | V£XNØIR |
| Port by | V£XNØIR |
| Saves | Works with any save. |

## Before you install

- The standard preset writes your offline profile's perma-perk stats, as farming does.
- Needs PaP Loader 1.1.4 or newer (1.4.1 for VERIFIED, the signed split log, personal bests and world records), Peer Pressure or Dash Launch, Title Update 18.
- Offline and System Link only: on Xbox Live it does nothing.

Installs into PaP Loader's folder (<drive>\PaPLoader, for GSC scripts), not the game's folder.

Needs **title update 18** of the game.

## Presets

Olympus installs the first one; switch any time in Olympus (the mod's screen > preset).

- **Standard: perma-perks, bank, fridge** (`standard`) - Perma-perks by the speedrun rules (new match: all; round-1 restart: as they were). Full bank (250,000), PaP gun in the fridge, online flags. Timer, splits, verification line.
- **Timer only (no profile changes)** (`timer`) - Timer, splits, attempt counter, verification line and tamper checks. No perma-perks, bank, fridge or online flags.

## Files it changes

| File | How | Size after |
|---|---|---|
| `scripts/maps/mp/gametypes_zm/_clientids.gsc` | replaced or added | 40.3 KB |

## Downloads

- [bo2-sr-speedrun-2.1.zip](https://github.com/VEXN0IR/Olympus360-Database/releases/download/bo2-sr-2.6/bo2-sr-speedrun-2.1.zip) – 121.4 KB, SHA-256 `34bd2e6a773f114f0e8d95397fd583bba91e900123c1e040d672de55d8d2bcbf`

Install it with **Olympus 360** (HDD Saves > a profile > A, or Online Database > Mods and Patches): it checks your files, backs up every file it changes and can put them all back.

## Notes

```
BO2-SR Speedrun & Anti-Cheat v2.1 (patch_bo2_speedrun) for Black Ops II Zombies on the Xbox 360 (TU18). Created by V£XNØIR.

Everything sits in the very bottom-left corner of the screen, under the perks, so it covers nothing and the top corners stay free for face cams and LiveSplit:
- Splits: your Easter egg route step by step on TranZit, Die Rise, Buried, Mob of the Dead and Origins (2.1, below). The timer freezes when the main Easter egg is done.
- Row 2, the verification line: session ID, attempt, live frame, a 4-hex check, VANILLA or SOLO-EE, then V/U/? and the first 8 hex of this script's SHA-256.

The live frame counts server frames since the map started (20 a second) and is redrawn every frame, so a slowed or spliced video shows up. It is a number, not text, so it never fills the game's text table.

Every 0.5 s it checks for:
- sv_cheats or timescale changes
- god mode or noclip
- changed dvars
- unverified or extra scripts
- the Element 115 test menu

Any hit turns the line red, adds FLAGGED and the reason codes, and changes the session ID.

Presets:
- Standard: online flags, perma-perks, full bank and fridge. This writes your offline profile's perma-perk stats, as farming does.
- Timer only.

Perma-perks follow the speedrun rules (the T6-B2OP-PATCH way):
- A new match: every perma-perk you're missing is given at load. A new match is one started from the lobby, or a restart on round 2 or later.
- During the match nothing is protected or given back. The game's own rules take a perma-perk away (damage during an Insta-Kill, 25 body-shot kills for the headshot one, a revive started and not finished...). You finish without it, or earn it again the vanilla way.
- A restart on round 1 (the fast-restart combo, or the pause menu's Restart) gives nothing back: the perma-perks carry over exactly as they were when you restarted. This stops restart loops.
- The bank is filled to 250,000 at every load.
- Co-op: each player keeps their own perma-perks. Every player should be signed in to their own profile.

Leaderboard rules: the standard preset never touches your starting points (500) or starting gun (M1911). It only fills the bank and the fridge, and gives perma-perks by the rules above.

1.1:
- Moved to the bottom left with the live line.
- The Pack-a-Punch split only counts the machine (Mustang & Sally from last stand no longer sets it off).
- Gravity no longer false-flags (BO2's dvar is bg_gravity; now watched for changes).
- The noclip check is fixed.
- The test menu is flagged (ERR_MOD_MENU).

1.2:
- TranZit Green Run: the online flags are set once the players have control, not while the map loads (1.1 could get stuck on "Waiting for other players").
- The line sits on the real screen edge, below the perks.
- The live frame updates every frame and no longer makes new text, so the menus and the map's hint text are never wiped.
- The noclip false flag (ERR_NOCLIP on every run) is fixed.

1.3:
- Bank and fridge on TranZit work: the game opens them after the intro, and 1.2 had already given up by then.
- All perma-perks (every one the map registers, 14 on TranZit, Die Rise and Buried).
- Every new match fills the perma-perks and the bank again.

1.4:
- Perma-perks work on profiles that don't keep the stats (offline profiles): those upgrades are given for the match instead. No more restart; a line in the corner says "saved in the profile" or "for this match".

1.5:
- Perma-perks follow the speedrun rules above. 1.4 gave a lost perma-perk straight back in the same match on profiles that don't keep the stats; now losing one works the vanilla way everywhere, and so does earning it again.
- A round-1 restart carries the perma-perks over as they were (lost ones stay lost) instead of filling them again, even on offline profiles where a restart loads the profile as it was saved.
- The corner says "new match - perma-perks 14/14" or "restart on round 1 - carried over, no top-up (12/14)".

1.6:
- Co-op: each player's perma-perks stay their own. 1.5 let the host's stats decide for everyone on profiles that don't hold the stats, so a player could keep one they had lost. Now nobody keeps one they lost; if the profiles can't be told apart, the corner says "co-op perma-perks clash on these profiles".

1.7:
- Works with Solo-EE 1.2's Mob of the Dead helper: the helper gets no perma-perks or bank, doesn't affect yours, and its arrival is logged (HELPER).

2.1:
- Your Easter egg routes as the splits:
  - TranZit Richtofen: Power On, Jet Gun, 25 Explosives, EMP Grenades, 4 Lamp Posts. Maxis: Power On, Power Off, EMP Grenades, Avogadro, EMP Avogadro, Lamps.
  - Die Rise Richtofen: Power On, Trample Steam, Nav Table (optional), Sliquifier, Elevators, Floor Symbols, Dragon Orbs, Sliquify Orbs, Sacrifice. Maxis: Trample Steam, Power On, Nav Table, Elevators, Floor Symbols, Dragon Orbs, Buddha Kills, PAP Knife, 4 Tramples, 2 Orbs, Galvaknuckles, Spire (Maxis now stops at the spire).
  - Buried Richtofen: Free Arthur, Power On, Guillotine, Freeze Orbs, Lantern, Cipher Signs, Wisp + Souls, Round Infinity, Maze Levers, Sharpshooter. Maxis: Free Arthur, Power On, Gallows, Break Orbs, Lantern, Cipher Signs, Wisp Escort, Maze Bells, Sharpshooters.
  - Mob of the Dead: Key & Dogs, Plane Built, Flight 1, Spoon & Skulls, Flight 2, Flight 3, Spiral Numbers, Audio Headsets, Final Flight, Showdown.
  - Origins: 6 Generators, Gramophone, Build Staffs, Upgrade Staffs, 4 Soul Chests, G-strikes, Ascend, Rain Fire, Unleash Horde, Winged Beast, Raise Hell, Freedom.
- The side is found by itself (TranZit, Die Rise, Buried) from the first step only that side does, or at the start when the game only offers one side. The title shows it, and the PB and World Record rows switch to that side's. One PB per side (needs PaP Loader 1.4.1).
- The route's next steps are listed in grey even without a PB.
- Buried's end compares with the right side's world record.

2.0:
- The timers count during the run, for real this time: they started at 0, and the game refuses a 0 start for tenths timers ("time should be > 0"), which stopped the script there. They start at 0.05 s now. The round number counts up again (it stopped at 1 for the same reason).
- World records from zwr.gg (with PaP Loader 1.3.1 and pb\wr.txt, kept up to date by Olympus 360's "BO2-SR World Records"): a World Record row (switching to the Xbox record every 3 s when there is one) and the comparison at the Easter egg.
- With a PB, the split rows list the PB's next splits in grey with its times, and the blue bar marks the split you're on, like LiveSplit.

1.9:
- The timers count (not on the console: see 2.0). In 1.8 the big timer and the round timer stayed at 0:00.0 on the console: each got the text "0:00.0" and then was told to count. A counting timer is now always a fresh element that never had text.
- Personal bests (with PaP Loader 1.3.0): kept in PaPLoader\pb\ (one file per map, start, game type, player count and category, plus runs.txt with every finished run). Each split shows +/- against your PB run (green ahead, red behind, gold = your best ever at that split); a Personal Best row under the timer; at the Easter egg a message says NEW PB (and whose PB you beat: its session ID, and whether it was set since BO2 started or earlier), slower, or not approved.
- Only approved runs count: clean, verified scripts, nothing else in scripts\ (never with the test menu).

1.8:
- A LiveSplit-style panel in the top-right corner: map, category and attempt; the last 4 splits with the newest highlighted; a big run timer (green, gold when done, red if flagged); the round and its time.
- The HUD is up as soon as the map opens (above the intro's black screen); the timer starts when you get control.
- Restart: D-pad Down, Up, Down (each within 1 s), any time in the match. The old combo never fired on the console.
```
