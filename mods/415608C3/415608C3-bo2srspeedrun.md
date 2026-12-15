# BO2-SR Speedrun & Anti-Cheat 2.2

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
- Needs PaP Loader 1.1.4 or newer (1.4.2 for VERIFIED, the signed split log, personal bests, world records and the remote-memory check), Peer Pressure or Dash Launch, Title Update 18.
- Offline and System Link only: on Xbox Live it does nothing.

Installs into PaP Loader's folder (<drive>\PaPLoader, for GSC scripts), not the game's folder.

Needs **title update 18** of the game.

## Presets

Olympus installs the first one; switch any time in Olympus (the mod's screen > preset).

- **Standard: perma-perks, bank, fridge** (`standard`) - As the PC Easter egg timer: every perma-perk but Insta-Kill and a full bank (250,000) at every load, the PC fridge gun, online flags. Timer, splits, verification line.
- **Timer only (no profile changes)** (`timer`) - Timer, splits, attempt counter, verification line and tamper checks. No perma-perks, bank, fridge or online flags.

## Files it changes

| File | How | Size after |
|---|---|---|
| `scripts/maps/mp/gametypes_zm/_clientids.gsc` | replaced or added | 42.6 KB |

## Downloads

- [bo2-sr-speedrun-2.2.zip](https://github.com/VEXN0IR/Olympus360-Database/releases/download/bo2-sr-2.7/bo2-sr-speedrun-2.2.zip) – 128.3 KB, SHA-256 `0ff9ac96aab48cc93109566815775cc02a3cf65c00a6f5e6ada67dbcaec50728`

Install it with **Olympus 360** (HDD Saves > a profile > A, or Online Database > Mods and Patches): it checks your files, backs up every file it changes and can put them all back.

## Notes

```
BO2-SR Speedrun & Anti-Cheat v2.2 (patch_bo2_speedrun) for Black Ops II Zombies on the Xbox 360 (TU18). Created by V£XNØIR.

2.2 times and sets up a run exactly like the PC Easter egg timer zwr.gg links (HuthTV's T6EE 6.4), so Xbox 360 and PC times compare.

The timer:
- Starts when you get control (Mob of the Dead: or 0.45 s after the first afterlife, whichever comes first).
- Stops where the PC timer stops: TranZit at the side's last step; Die Rise (both sides) when the spire's fireball hits; Buried at the side's end; Mob of the Dead solo at the audio headsets, co-op 2 s after the showdown; Origins when the game ends after Samantha is freed.
- No round timer: zwr.gg doesn't allow in-game round timers since July 4, 2025, and the PC timer has none. The round number stays.

Bottom-left corner, under the perks (the top corners stay free for face cams and LiveSplit):
- Splits: your Easter egg route step by step on all five maps; the last split is the end above.
- The verification line: session ID, attempt, live frame (server frames, redrawn every frame, so a slowed or spliced video shows), a 4-hex check, VANILLA or SOLO-EE, then V/U/? and the first 8 hex of this script's SHA-256.
- At the start and at the end of every run the build, VERIFIED / NOT VERIFIED and the hash (and Solo-EE's) flash in big text, so a video shows them.

Flags - never silent. Every 0.5 s it checks sv_cheats, timescale, god mode, noclip, changed dvars, the PC timer's dvars at their vanilla values (gravity 800, speed 190, back 0.7 / strafe 0.8 speed, no unlimited sprint), unverified or extra scripts and the Element 115 test menu. With PaP Loader 1.4.2 it also checks for remote memory plugins: JRPC2, XRPC or XDRPC flag the run; XBDM (the debug monitor) shows a warning and goes in the signed log. A flag shows "RUN FLAGGED: <reason>" in big red letters, turns the title, timer and line red, adds FLAGGED and the reason codes, and changes the session ID.

Presets:
- Standard: online flags, perma-perks, full bank and fridge, as the PC timer gives them. This writes your offline profile's perma-perk stats, as farming does.
- Timer only.

Standard preset, the same as the PC timer:
- Perma-perks: at every load (new match or any restart) every perma-perk, all but Insta-Kill, which is taken out. During the match the game's own rules take them away and give them back, as on PC.
- Bank: 250,000 at every load.
- Fridge: the PC timer's gun at every load - TranZit the upgraded RPG, Die Rise the SVU, Buried the upgraded MTAR with MMS (solo) or the MP5 (co-op).
- Starting points (500) and gun (M1911) are never touched. Co-op: each player keeps their own stats; everyone should be on their own profile.

Fewer-player steps: install BO2 Solo-EE Offline 1.4 (the PC timer's fewer-player rules). The line then shows SOLO-EE.

Restart: D-pad Down, Up, Down (each within 1 s), any time in the match.

Personal bests (PaP Loader 1.3.0+): in PaPLoader\pb\, one per map, start, game type, players, category and side; +/- per split (green ahead, red behind, gold = best ever), a PB row, and NEW PB / slower / not approved at the end. Only approved runs count: clean, verified scripts, nothing else in scripts\.
World records from zwr.gg (PaP Loader 1.3.1+ and pb\wr.txt, kept up to date by Olympus 360's "BO2-SR World Records"): a World Record row and the comparison at the end.

Black Ops II (Title ID 415608C3), Title Update 18 (default_mp.xex 0.0.18.2), offline and System Link only.
Dynamic: PaP Loader swaps the script in memory as the game loads it; no game file is changed. To revert, Remove it here (or delete PaPLoader\scripts\maps\mp\gametypes_zm\_clientids.gsc).
Source (scripts only) and the verifier guide: github.com/VEXN0IR/BO2-SR - rebuild it with gsc-tool and compare the SHA-256 (standard 0EC64DA3..., timer 49C7F49F...).

2.2:
- The start and end points of the PC timer (Die Rise Richtofen now ends at the spire too; Mob solo at the headsets).
- Round timer removed (zwr.gg rule, PC parity).
- Perma-perks, bank and fridge as on PC: all but Insta-Kill at every load (2.1 followed the B2OP round-1 carry-over rule).
- Build + hash flash at the start and end; big red flag banner and red title; the PC timer's dvar checks; remote-memory plugin check (PaP Loader 1.4.2).

2.1:
- Your Easter egg routes as the splits, side found by itself (TranZit, Die Rise, Buried); one PB per side.

2.0:
- The timers count during the run; zwr.gg world records; LiveSplit-style PB splits.

1.8-1.9: LiveSplit-style panel, personal bests, approved runs only.
1.1-1.7: bottom-left line, live frame, tamper checks, perma-perks on offline profiles, Solo-EE helper support.
```
