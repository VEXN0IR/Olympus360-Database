# BO2 Solo-EE Offline 1.4

**Call of Duty: Black Ops II** (415608C3) · ported mod · id `bo2-solo-ee` · manifest [`415608C3-bo2soloee.json`](415608C3-bo2soloee.json)

Fewer-player Easter eggs offline, exactly as the PC Easter egg timer allows (HuthTV T6EE 6.4). Nothing else.

| | |
|---|---|
| Made for | Xbox 360 – Call of Duty: Black Ops II (TU18) |
| Ported to | Xbox 360 – Call of Duty: Black Ops II |
| Converted with | gsc-tool  |
| Original mod by | V£XNØIR |
| Port by | V£XNØIR |
| Saves | Works with any save. |

## Before you install

- Changes only the steps the PC timer changes, the navcard stats and the online flags. Works alone or with BO2-SR Speedrun.
- Needs PaP Loader 1.1.4 or newer (1.4.2 for VERIFIED, the signed split log, personal bests, world records and the remote-memory check), Peer Pressure or Dash Launch, Title Update 18.
- Offline and System Link only: on Xbox Live it does nothing.

Installs into PaP Loader's folder (<drive>\PaPLoader, for GSC scripts), not the game's folder.

Needs **title update 18** of the game.

## Files it changes

| File | How | Size after |
|---|---|---|
| `scripts/maps/mp/zombies/_zm_bot.gsc` | replaced or added | 15.8 KB |

## Downloads

- [bo2-solo-ee-1.4.zip](https://github.com/VEXN0IR/Olympus360-Database/releases/download/bo2-sr-2.7/bo2-solo-ee-1.4.zip) – 15.9 KB, SHA-256 `a158fcffb0cdd11a43af0faeb3fb8fac7d524ea0529b0976ef7a0380690aa5da`

Install it with **Olympus 360** (HDD Saves > a profile > A, or Online Database > Mods and Patches): it checks your files, backs up every file it changes and can put them all back.

## Notes

```
BO2 Solo-EE Offline v1.4 (patch_solo_ee) for Black Ops II Zombies on the Xbox 360 (TU18). Created by V£XNØIR.

1.4 makes exactly the fewer-player changes of the PC Easter egg timer that zwr.gg links (HuthTV's T6EE 6.4, "madeup" mode, after Hadi77KSA's any-player scripts) - no more, no less - so console and PC runs compare. "Players" = the count when the match starts.
- Navcards (TranZit, Die Rise, Buried): each player's "table built" and "navcard applied" stats for the map are put in at the start (the table spawns built, no card to swipe). If your offline profile doesn't keep them, the corner says so.
- TranZit Maxis, alone: one turbine counts for both (2+ players and Richtofen: vanilla).
- Die Rise: as many elevators held at once, floor symbols lit in order (the rest switch off lit) and Richtofen trample steams placed as there are players.
- Die Rise Maxis trample steams: under 4 players a ball may go on a pair already flinging one (2 players: 2 pads, both balls on the same pair); alone, one pad on any lion spot takes a ball; 3 players, the same once the first ball flies. The ball resets if its carrier then takes or picks up a trample steam, as in the vanilla step.
- Buried Richtofen time bomb: every player present in the area.
- Buried Maxis, 1-2 players: the bells have no 10 s limit (only a wrong bell resets) and the wisp's energy never runs out.
- Buried sharpshooter: alone the Candy Shop's 20 targets do, 2 players Candy Shop + Saloon (39); 3+ all 84.
- Origins and TranZit Richtofen: vanilla.
- Mob of the Dead, alone: a solo run ends at the audio headsets (the PC timer stops there too). After that, for the ending, a helper player joins (it spawns next round, takes no damage and zombies ignore it until the bridge): if you're the Weasel take it down, if it's the Weasel beat it. It needs a free player slot: if the corner says there's none, start from a System Link lobby.

It also sets the online flags (level.onlinegame, level.rankedmatch) once the players have control.

Nothing else changes: no zombie health, spawns, drops, points, perks, weapons or random rolls (the helper's round on Mob counts 2 players).
Black Ops II (415608C3), TU18. Dynamic: PaP Loader swaps the script in memory; no game file is changed. To revert, Remove it here (or delete PaPLoader\scripts\maps\mp\zombies\_zm_bot.gsc). Source: github.com/VEXN0IR/BO2-SR (SHA-256 6C587585...). It lives in its own file (maps/mp/zombies/_zm_bot.gsc), so it works alone or with BO2-SR Speedrun; with both, the speedrun line shows SOLO-EE. The readable source is public (scripts only).

1.4: the PC timer's rules exactly (navcards; turbines solo only; Die Rise elevators, floor symbols and lion pads; Buried bells, wisp, sharpshooter).
1.3: TranZit Richtofen vanilla again.
1.2: Die Rise Maxis pads; Mob final flight alone.
1.1: online flags no longer set while the map loads.
```
