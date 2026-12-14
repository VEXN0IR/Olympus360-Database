# Element 115 Menu (test build) 1.9

**Call of Duty: Black Ops II** (415608C3) · ported mod · id `bo2-e115-test-menu` · manifest [`415608C3-bo2srmenu.json`](415608C3-bo2srmenu.json)

Mod menu for testing BO2 Zombies mods: god mode, no clip, weapons, teleports. Flags speedrun runs.

| | |
|---|---|
| Made for | Xbox 360 – Call of Duty: Black Ops II (TU18) |
| Ported to | Xbox 360 – Call of Duty: Black Ops II |
| Converted with | gsc-tool  |
| Original mod by | V£XNØIR |
| Port by | V£XNØIR |
| Saves | Works with any save. |

## Before you install

- For testing only: while it is installed, every BO2-SR speedrun run is flagged (ERR_MOD_MENU).
- Works next to BO2-SR Speedrun and Solo-EE Offline (its own script file).
- Menu 1.0-1.4 used maps\mp\_fxanim.gsc, which stops TranZit from loading. Update removes it; if you copied it by hand, delete it.
- Needs PaP Loader 1.1.4 or newer (1.3.2 for VERIFIED, the signed split log, personal bests and world records), Peer Pressure sideload, Title Update 18.
- Offline and System Link only: on Xbox Live it does nothing.

Installs into PaP Loader's folder (<drive>\PaPLoader, for GSC scripts), not the game's folder.

Needs **title update 18** of the game.

## Files it changes

| File | How | Size after |
|---|---|---|
| `scripts/maps/mp/gametypes_zm/_scoreboard.gsc` | replaced or added | 56.3 KB |

## Downloads

- [bo2-e115-test-menu-1.9.zip](https://github.com/VEXN0IR/Olympus360-Database/releases/download/bo2-sr-2.4/bo2-e115-test-menu-1.9.zip) – 56.5 KB, SHA-256 `9373aade3f7dde1dffa521cb0a71477928de9563fa36e51423a4567655f30d39`

Install it with **Olympus 360** (HDD Saves > a profile > A, or Online Database > Mods and Patches): it checks your files, backs up every file it changes and can put them all back.

## Notes

```
Element 115 Menu 1.9 (test build, patch_e115_menu) for Black Ops II Zombies on the Xbox 360 (TU18). Created by V£XNØIR.

The Element 115 mod menu, packaged so it runs next to the other BO2-SR patches. It lives in its own script (maps/mp/gametypes_zm/_scoreboard.gsc since 1.5), so it never shares a file with BO2-SR Speedrun (_clientids.gsc) or Solo-EE Offline (_zm_bot.gsc).

What's in it:
- Main: god mode, infinite ammo, no target, points, all perks, fly mode, NO CLIP (UFO: left stick moves, sprint = fast, jump/crouch = up/down), third person
- Every gun on the map, teleports, visions, players, game settings and map mods

Open it with Aim + Knife. Scroll with LT/RT, select with X, go back with Knife.

FOR TESTING ONLY: with the menu installed, every BO2-SR speedrun run is flagged:
- ERR_MOD_MENU (the speedrun patch sees the menu)
- ERR_EXTRA_GSC (PaP Loader counts it as another script)

The menu's own solo Easter egg helper stays off while Solo-EE Offline is installed.

1.2:
- The text shows: 1.1 drew up to 50 pieces per theme, more than the game sends one player, so the words were dropped. Every theme is now 18 pieces, and the text is made first.
- Smaller (about a sixth of the old size) and on the left edge of the screen, above the perks.
- Each map's theme takes details from the original designs: TranZit's burning bus sign, Die Rise's red gate and lantern, Buried's wooden sign and shovel, Nuketown's neon sign with the radiation badge, Origins' rune stone, Mob of the Dead's chains and blue neon cage.
- Toggles show ON / OFF after the name.

1.3:
- TranZit Green Run: the menu's own solo Easter egg helper is gone (the Solo-EE Offline patch does those steps, and the helper was already off whenever Solo-EE was installed). The file is 57 KB instead of 73 KB, with about 215 fewer strings. The Mob of the Dead helper bot and Die Rise's BUILD NAV TABLE stay.
- Use it with PaP Loader 1.1.4, which keeps all three BO2-SR scripts in one 128 KB block (1.1.3 took 256 KB with the menu).

1.4:
- TranZit: with only the menu installed, every TranZit mode (Green Run, Town, Farm, Bus Depot) stuck on "Waiting for other players"; every other map loaded. 1.4 does nothing while a map loads: setup waits until the players have control.
- The built-in table of 80 weapon names is gone (183 strings). The weapon pages now read the map's own weapon lists when you open them, so labels come from the weapon names (AN94, TYPE95, RAY GUN). "Assault rifles" is now "Rifles".
- If TranZit still sticks, the TranZit test kit pins down why.

1.5:
- TranZit loads: the menu moved to maps/mp/gametypes_zm/_scoreboard.gsc. The TranZit test kit showed every TranZit mode gets stuck whenever maps/mp/_fxanim.gsc is replaced, even by the game's own two lines, so the menu had to leave that file.
- If you installed an earlier menu by hand, delete PaPLoader\scripts\maps\mp\_fxanim.gsc. (Updating in Olympus 360 removes it.)

1.6:
- Reorganized: every page has 10 rows or fewer, with sub-pages for movement, points, perks, places, rounds, zombies, map tools, theme and position.
- God Mode also covers the death barriers (out of bounds, kill brushes) and anything that turns invulnerability off.
- No Clip moves with buttons: hold RB forward, LB back, A up, B down, click L3 for fast.
- Perks page: give every perk, or one perk per machine on the map.

1.7:
- Credits: the plain-ASCII name (GITHUB: VEXN0IR) under "MADE BY V£XNØIR", so the name reads right even if the console font can't draw £ or Ø.

1.9:
- Fly is the old Fly again: hold A to fly where you look.
- No Clip: hold A to go where you look, through walls (look up/down to climb or drop), hold LT as well for fast, let go to hover. Only buttons the console has already run for this menu; 1.8's left-stick version didn't move at all on the console.
- Turn On Power is always on the Game Settings page: Die Rise and Buried throw their switch; TranZit throws the built switch (or places and throws it if it isn't built yet); other maps say there's no switch.

1.8 (did not work on the console):
- No Clip works: the left stick goes where you look, through walls (A up, B down, L3 fast). It no longer rides a mover, which locked you in place on the console.
- Fly is real flight now: same controls, but walls stop you.
```
