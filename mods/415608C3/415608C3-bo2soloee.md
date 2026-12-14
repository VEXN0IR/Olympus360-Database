# BO2 Solo-EE Offline 1.3

**Call of Duty: Black Ops II** (415608C3) · ported mod · id `bo2-solo-ee` · manifest [`415608C3-bo2soloee.json`](415608C3-bo2soloee.json)

TranZit, Die Rise and Buried Easter eggs with fewer than 4 players, offline. Nothing else.

| | |
|---|---|
| Made for | Xbox 360 – Call of Duty: Black Ops II (TU18) |
| Ported to | Xbox 360 – Call of Duty: Black Ops II |
| Converted with | gsc-tool  |
| Original mod by | V£XNØIR |
| Port by | V£XNØIR |
| Saves | Works with any save. |

## Before you install

- Changes only the 4-player Easter egg steps and the online flags. Works alone or with BO2-SR Speedrun.
- Needs PaP Loader 1.1.4 or newer (1.3.2 for VERIFIED, the signed split log, personal bests and world records), Peer Pressure sideload, Title Update 18.
- Offline and System Link only: on Xbox Live it does nothing.

Installs into PaP Loader's folder (<drive>\PaPLoader, for GSC scripts), not the game's folder.

Needs **title update 18** of the game.

## Files it changes

| File | How | Size after |
|---|---|---|
| `scripts/maps/mp/zombies/_zm_bot.gsc` | replaced or added | 7.9 KB |

## Downloads

- [bo2-solo-ee-1.3.zip](https://github.com/VEXN0IR/Olympus360-Database/releases/download/bo2-sr-2.4/bo2-solo-ee-1.3.zip) – 8.1 KB, SHA-256 `47356f47999e778157666842c3db5c0ae077b590be9b378dbda193c74d4b1b4d`

Install it with **Olympus 360** (HDD Saves > a profile > A, or Online Database > Mods and Patches): it checks your files, backs up every file it changes and can put them all back.

## Notes

```
BO2 Solo-EE Offline v1.3 (patch_solo_ee) for Black Ops II Zombies on the Xbox 360 (TU18). Created by V£XNØIR.

With fewer than 4 players, offline or in System Link, every player present can do the part of the missing players in the Easter egg steps that can't be done with fewer players in the vanilla game:
- TranZit: Maxis' two turbines. (Richtofen's side is vanilla: 4 lamps EMP'd within 5 seconds, doable solo.)
- Die Rise: the four elevators; Richtofen's trample steams; Maxis' trample steam pairs (one pad counts for both spots of a pair; put a ball in, then take a new pad from the table for the second pair).
- Buried: Richtofen's time bomb area.
- Mob of the Dead, alone: the final flight needs a second player and the Weasel. Once the warden's audio logs are done, a helper player joins (it spawns next round), takes no damage and is ignored by zombies until the bridge. If you're the Weasel, take it down (good ending); if it's the Weasel, beat it (bad ending). It needs a free player slot: if the corner says there's none, start the game from a System Link lobby.

With this, every main Easter egg in BO2 can be done alone offline. TranZit Richtofen and Origins already could, so they're left vanilla.

It also sets the online flags (level.onlinegame, level.rankedmatch) as an online game has them, once the players have control.

Nothing else changes: no zombie health, spawns, drops, points, perks or weapons. The one exception: from the round Mob of the Dead's helper spawns, the game counts 2 players (more zombies per round). The speedrun patch logs a HELPER line when it joins. It lives in its own file (maps/mp/zombies/_zm_bot.gsc), so it works alone or next to BO2-SR Speedrun. With both installed, the speedrun watermark shows SOLO-EE.

1.1:
- The online flags are no longer set while the map loads (TranZit Green Run could get stuck on "Waiting for other players").

1.3:
- TranZit Richtofen's lamps are vanilla again (4 lamps within 5 seconds). That side is doable solo in the vanilla game, so community rules don't allow changing it; only steps that are impossible with fewer players are patched.

1.2:
- Die Rise: Maxis' trample steam pairs (the step needed 4 pads at once).
- Mob of the Dead: the final flight alone, with a helper player for the showdown.
```
