# Olympus 360 Online Database - formats

Created by V£XNØIR. Olympus 360 (`src/oly_db.c`, `src/oly_zip.c`) and the checker (`tools/olydb.py`)
both follow this file. Text files are UTF-8 (Olympus shows Latin-1; other characters become `?`).
Lines starting with `#` or `;` are comments.

## Layout

```
saves/games.txt                 Game saves: one line per game
saves/<TITLEID>/index.txt       that game's items
saves/<TITLEID>/<TITLEID>-<id>.zip
mods/games.txt                  Mods and Patches (cheats, mod files, game patches), same layout
mods/<TITLEID>/index.txt
mods/<TITLEID>/<TITLEID>-<id>.zip
mods/<TITLEID>/<TITLEID>-<id>.json  a ported mod's manifest (its data is on GitHub Releases, see Ported mods)
mods/<TITLEID>/<TITLEID>-<id>.md    the page GitHub shows for it (made by the checker; Olympus doesn't read it)
```

Olympus fetches `<base>saves/games.txt` etc., where `<base>` is
`https://raw.githubusercontent.com/<owner>/<repository>/main/` or a local copy
(`USB:\Olympus360\Database\`, `Hdd1:\Olympus360\Database\`).

## games.txt

```
TITLEID=Game name
5454081A=Bully: Scholarship Edition
```
`TITLEID` is 8 hex digits. Sorted by name.

## index.txt

```
file|kind|sha1|bytes|author|name|description
5454081A-12.zip|cheats|3f7a...40 hex...|1234|V£XNØIR|Max money|Money to 999,999
```

| field | |
|---|---|
| file | the item's zip in the same folder; `[0-9A-F]{8}-[0-9A-Za-z]+.zip` (a ported mod: `.json`) |
| kind | `save`, `xbox1save` (only in `saves/`), `cheats`, `files`, `patch`, `port` or `loader` (only in `mods/`) |
| sha1 | SHA-1 of the zip (or manifest), 40 hex digits - Olympus refuses a download that doesn't match |
| bytes | size of the zip (or manifest) |
| author, name | at most 39 / 63 characters, no `|` |
| description | the rest of the line (may contain `|`), at most 119 characters, may be empty |

## Item zip

A zip **without compression** (method 0, "stored"), no zip64, no encryption - the console needs no
decompressor. Entries: `olympus.txt` first, then the item's files.

`olympus.txt` (key=value, CRLF):
```
olympus=1
kind=save | xbox1save | cheats | files | patch
titleid=5454081A
game=Bully: Scholarship Edition
file=BullyFile0          (save: the save package's file name; xbox1save: the save folder; cheats: <TITLEID>.savepatch; patch: patch.txt)
name=100% story save
author=V£XNØIR
description=...
made=Olympus 360 Database
```

- **save**: exactly one Xbox 360 `CON` save package. The checker zeroes the console certificate and
  signature (0x004-0x22B), console ID (0x36C), profile ID (0x371) and device ID (0x3FD) and redoes the
  header hash (0x32C = SHA-1 of 0x344 up to the first hash table, or up to the header size - whichever the
  package used). Olympus installs it as `Hdd1:\Content\<profile>\<TITLEID>\00000001\<file>`, setting that
  profile's IDs and this console's, then rehashes and signs it.
- **xbox1save** (Olympus 1.5.0+; older versions skip it): one original Xbox save as the 360's backward
  compatibility keeps it - the save folder (12 hex digits, holding `SaveMeta.xbx` with a `Name=` line and the
  save's data files) plus, at the top, any of `TitleMeta.xbx`, `TitleImage.xbx`, `SaveImage.xbx`. Olympus copies
  it to `Hdd1:\Compatibility\Xbox1\UDATA\<titleid in lower case>\` (asking before it replaces a save folder
  with the same name). Original Xbox saves are signed with the game's own key, so they are not re-signed: they
  only load in the same release of the game (same title ID).
- **cheats**: exactly one `.savepatch`, CRLF. Olympus saves it as
  `Hdd1:\Olympus360\Patches\<TITLEID>\<item>.savepatch`.
- **files**: data files with relative paths (`/` separators, ASCII, no `..`, no drive letters, no programs).
  Olympus copies them into the game's folder and keeps a backup of anything it replaces.
- **patch**: a game patch - `patch.txt` and the data files it names in `blob` lines, nothing else (see
  Game patches below). Olympus changes the game file with it and can take it out again.

## .savepatch

```
; comment
[Patch name]                  starts a patch (a tick box in Olympus)
:file name                    which file inside the save (optional, * allowed)
write at 0x10:0098967F        write bytes (hex) at an offset
write next 0x5:63             write relative to the last search hit
search 4D4F4E4559             find bytes (or search "TEXT"); the patch fails if not found
set pointer:0x100             move the pointer (also pointer+8, eof-4)
set range:0x4,eof             range for the next checksum
set [hash]:crc32              crc32, crc32big, elfhash, adler32, add, wadd, dwadd, sha1
write at 0x0:[hash]           write the checksum (big-endian; [hash:le] for little-endian)
autofix elfhash at 0x0 range 0x4,eof
                              Olympus only: proves which checksum variant the untouched save uses,
                              refuses if none matches, and rewrites it after the other patches
```

## Game patches (patch.txt)

A game patch changes one file in a game's folder - `default.xbe` for original Xbox games, or since Olympus 360
1.1 a file in a subfolder such as `data\main.scm` - and carries no
game data of its own: only the bytes it puts in, and a few bytes of the original at each place it changes
(so Olympus can tell it is the right file). Olympus 360 keeps the untouched file next to the game file
(`<file>.olympus_original`) and a list of the patches it installed (`<file>.olympus`), and rebuilds the game
file from the untouched one with every installed patch, in the order they went in. So several patches can
share one file, and each can be changed or taken out on its own. Reference reader and engine:
`tools/olypatch.py` (Olympus: `src/oly_gpatch.c`, same rules). The first two: **360 GTA SA+** and **Weazel
Audio Injector 360**.

```
; comment                                   (lines starting with ; or #, CRLF or LF, UTF-8)
olympatch=1
name=360 GTA SA+                            at most 63 bytes - Olympus knows an installed patch by it
game=Grand Theft Auto: San Andreas
titleid=545400A3
file=default.xbe                            the file in the game's folder, or below it with \ (data\main.scm, 1.1)
original=<40 hex>                           SHA-1 of the untouched file - Olympus refuses any other
size=4018176                                its size in bytes
about=One line shown in About this patch    optional, at most 199 bytes
setting=<id>|<Label>|<value>=<Text>|...     2 to 8 choices, the first is the default; at most 12 settings
action=usbcopy|<Label>|<folder on USB>|<folder in the game>|<file in it>     at most 4
<operations, one per line>
```

Keys come first; the first operation ends them. Ids and values are `[a-z0-9_]`, 1-15 characters. Labels at
most 47 bytes, choice texts 39, action labels 63. Numbers in operations are hex, offsets are in the file:

| operation | |
|---|---|
| `append <len>` | the file grows by `len` zero bytes |
| `move <from> <len> <to>` | copies `len` bytes inside the file, as they are at that point (overlap is fine) |
| `write <at> <hex bytes> [if <cond>]` | puts bytes in |
| `site <at> <original> <new> [if <cond>]` | like write, but the original bytes must be there (same length) |
| `blob <at> <file> [if <cond>]` | puts a data file from the zip in (a plain name) |
| `digests xbe` | redoes the SHA-1 of every XBE section whose digest was right in the untouched file, and of sections added since |

`<cond>`: `<id>=<value>` terms joined by `&` (all must hold); alternatives joined by `|` (any may hold), e.g.
`if atmosphere=ps2|fullscreen=on`, `if atmosphere=ps2&fullscreen=off`. Operations run in order, each on the file as the
ones before left it. An operation may not reach past the end of the file. `append`, `move` and `digests`
have no condition.

`action=usbcopy`: a menu item that copies a folder from USB (at the top of a stick, or one or two folders
down, recognised by `<file in it>`) into the game's folder. Programs are never copied. The top-level files go
in last (the marker very last), so a game never sees half a set.

Installs made before patches existed are picked up: Olympus finds the untouched file (the game file itself,
`.olympus_original`, `.grovefix_backup` or `.btgs_radio_backup`, also with the `site` changes of downloaded
patches taken out) and which downloaded patches are in the game file, with their settings.

Upload: a .zip with `patch.txt` at the top (or in one folder) and its data files; the checker reads it like
Olympus does, checks every operation against the file's size and refuses anything else in the zip.


## Ported mods (manifest.json)

A ported mod is a PC or PS2 mod converted for an Xbox 360 game (for example with BullyPort360). It changes
several files in the game's folder - `Act\Act.img`, `Scripts\Scripts.img`, maybe the 2 GB `Stream\World.img`.
The database keeps only its **manifest** (`mods/<TITLEID>/<TITLEID>-<id>.json`, index kind `port`) and a page
made from it; the data lives on **GitHub Releases** of another repository. Olympus 360 1.2 and later download
it straight to the drive, check it, back up every file it changes and can put them all back. Older versions
of Olympus don't list ported mods. Schema: [`schema/port-manifest.schema.json`](schema/port-manifest.schema.json);
reference checks: `tools/olyport.py` (Olympus: `src/oly_port.c`, same rules).

Each file the mod changes is either:

- **delta** - a VCDIFF delta ([RFC 3284](https://www.rfc-editor.org/rfc/rfc3284)) against the player's own
  untouched file. Downloads stay small (only what the mod changed), and the database never hands out a game
  file. Olympus refuses to apply it unless the player's file is exactly `from` (size + SHA-256).
- **replace** - the whole file, at most **64 MiB** (new files, or small ones like `Config\dat\object.dat`).
  Anything bigger must be a delta. If `from` is given, Olympus asks before replacing a file that isn't it.

```json
{
 "olympus_port": 1,
 "id": "bully-master-mod",                     3-24 of a-z 0-9 -; stays the same in every version of the mod
 "version": "1.0",                             1-15 of A-Z a-z 0-9 . _ -
 "titleid": "5454081A",
 "game": "Bully: Scholarship Edition",         at most 63 bytes
 "name": "Bully Master Mod",                   at most 63 bytes
 "description": "One line, at most 119 bytes",
 "source": { "platform": "PS2", "game": "Bully (USA)", "mod_version": "..." },     platform required
 "target": { "platform": "Xbox 360", "game": "Bully: Scholarship Edition" },       optional
 "port": { "tool": "BullyPort360", "version": "0.2.1" },
 "credits": { "original": ["who made the mod"], "port": ["who ported it"], "thanks": [] },
 "links": { "original": "https://...", "page": "https://..." },                    optional, GitHub page only
 "save": "outside-mission",                    any | outside-mission | new-game
 "warnings": ["Shown on the console before installing. One line each, at most 199 bytes, at most 16."],
 "conflicts": ["other-mod-id"],                ported mods that can't be installed with this one
 "notes": "Conversion and compatibility notes for the GitHub page (line breaks allowed, 8000 bytes).",
 "downloads": [
  { "id": "main", "type": "zip",  "url": "https://github.com/<owner>/<repo>/releases/download/<tag>/bmm-1.0.zip",
    "size": 123456, "sha256": "<64 lowercase hex>" },
  { "id": "world", "type": "file", "url": "https://github.com/<owner>/<repo>/releases/download/<tag>/World.img.vcdiff",
    "size": 98765432, "sha256": "..." },
  { "id": "big", "type": "file", "size": 2600000000, "sha256": "<of the joined file>", "parts": [
    { "url": "https://github.com/<owner>/<repo>/releases/download/<tag>/Big.img.vcdiff.001", "size": 1992294400, "sha256": "..." },
    { "url": "https://github.com/<owner>/<repo>/releases/download/<tag>/Big.img.vcdiff.002", "size": 607705600, "sha256": "..." } ] }
 ],
 "files": [
  { "path": "Scripts/Scripts.img", "mode": "delta",
    "from": { "size": 6207488, "sha256": "..." }, "to": { "size": 6213632, "sha256": "..." },
    "data": { "download": "main", "member": "Scripts/Scripts.img.vcdiff" } },
  { "path": "Config/dat/object.dat", "mode": "replace", "to": { "size": 45014, "sha256": "..." },
    "data": { "download": "main", "member": "Config/dat/object.dat" } },
  { "path": "Stream/World.img", "mode": "delta", "from": { ... }, "to": { ... }, "data": { "download": "world" } }
 ]
}
```

Optional, for mods that aren't plain file changes in the game's folder:

```json
 "root": "paploader",                         files go below PaP Loader's folder (<drive>\PaPLoader) instead of the game's
 "requires": { "title_update": 18 },          Olympus looks for this title update and warns when it can't find it
 "presets": [                                 2-8 whole-file variants, switched in Olympus after installing (no internet needed)
  { "id": "zwr-perma", "label": "ZWR Vanilla + Perma-Perks", "about": "One line.",
    "files": [ { "path": "scripts/maps/mp/gametypes_zm/_clientids.gsc", "to": { "size": 81234, "sha256": "..." },
                 "data": { "download": "main", "member": "presets/zwr-perma/scripts/maps/mp/gametypes_zm/_clientids.gsc" } } ] },
  { "id": "solo-ee-perma", "label": "Solo-EE + Perma-Perks", "files": [ ... ] }
 ]
```

- `root`: `game` (default) or `paploader`. For `paploader`, Olympus installs into the first `PaPLoader` folder it finds
  on Hdd1, then USB 1-3 - the order PaP Loader itself searches - and refuses when there is none (the loader isn't
  installed). PaP Loader swaps a script the game loads for `PaPLoader\scripts\<asset path>` (compiled GSC only), so a
  BO2 GSC mod is `scripts/maps/mp/gametypes_zm/_clientids.gsc`. The game's own files are never touched.
- `presets`: each preset lists the same paths, each one of the `replace` files, with its own content (at most 64 MiB).
  The first preset must equal what `files` installs. Olympus keeps every preset's files with the install and swaps them
  in under a journal, so a power cut leaves the old or the new preset, never half of each. Remove still puts back
  whatever was there before the mod.
- `tools/olyport.py make --root paploader --requires-tu 18 --preset ID "Label" "About" DIR ...` builds all of this.

Rules (the checker and Olympus both keep them):

- JSON, UTF-8, at most 64 KB, no unknown keys, no key twice. Text fields are one line.
- `downloads`: 1-16. `url` is a GitHub Releases download (`https://github.com/<owner>/<repository>/releases/download/<tag>/<file>`,
  plain ASCII). Each is under 2 GiB (GitHub's limit per release file). Bigger data (a 2 GB+ World.img delta) is
  split into **parts** instead of one `url`: 2-16 release files, each with its own `url`, `size` and `sha256`, which
  Olympus downloads one after the other into one file (`size` and `sha256` are the joined file's; at most 4 GiB, and
  32 parts in a manifest). Only `file` downloads can be split. `tools/olyport.py make` splits anything over 1900 MB
  (`--part-size`). `type` **file** is the data itself;
  **zip** is a zip **without compression** ("stored"; 7-Zip: compression level Store, `zip -0`), no zip64, no
  password - the console has no decompressor. Every download is used by at least one file.
- `files`: 1-64. `path` is below the game's folder: `/` between folders, plain ASCII, no `..`, none of
  `< > : " \ | ? *`, each name at most 42 characters (FATX), at most 159 in all, no programs (`.xex`, `.xbe`,
  `.exe`, ...), no path twice. `to` is the file afterwards; `from` is the untouched file (needed for a delta).
  `data` names a download, and for a zip the `member` inside it. A `replace` file's download (type file) is
  the file itself, so it must equal `to`.
- Deltas: plain RFC 3284 - no secondary compression, the default code table - with a window making at most
  16 MiB and its delta at most 24 MiB. xdelta3's Adler-32 per window and application header are fine.
  `xdelta3 -e -S none -s <untouched> <modded> <out.vcdiff>` makes them; so does `tools/vcdiff.py make`.

The checker downloads every file of a manifest from GitHub Releases (every part, then the joined file), checks size and SHA-256, reads each zip
like the console does, checks every replace file's SHA-256 and reads every delta through (windows,
instructions, that it doesn't read past `from`, and that it makes `to`'s size). It can't check what a delta
makes without the game, so the console checks `to`'s SHA-256 before anything in the game folder changes. A
new upload with the same `id` replaces the older version in the database.

### On the console (Olympus 360 1.2)

1. **Before anything changes**: the manifest is checked again; the game's folder is found; every target is
   looked at - a delta's file must be exactly `from`, a file another installed mod changed is refused (remove
   that one first), and so is a mod listed in `conflicts`. Olympus shows the mod, source platform, port tool,
   credits, save rule, warnings and the files it changes, with the space it needs next to the free space on
   that drive, and asks.
2. **Download** each file straight to the drive (`<drive>\Olympus360\Ports\<TITLEID>\<id>-<hash>\dl\`), 256 KB
   at a time, with SHA-256 on the way (parts joined into one file); an interrupted download carries on where it stopped.
3. **Build** every new file beside the old ones (deltas applied from the untouched file; replace files
   copied out of the download) and check its size and SHA-256. A mismatch stops here - nothing in the game
   folder has changed.
4. **Swap** with a journal: each original is moved (renamed, not copied, so a 2 GB World.img costs no extra
   space) into `...\Ports\<TITLEID>\<id>-<hash>\backup\`, then the new file takes its place. If the console loses
   power, Olympus finishes the job the next time it starts - putting every original back. (A drive that can't move
   files between folders keeps the new file and the original beside the game's own: `<file>.olybak`.)
5. **Remove** moves each original back and deletes files the mod added.

## PaP Loader (kind `loader`, Olympus 360 1.5.1)

The only item that carries programs, and only when V£XNØIR signed it. One per game (Black Ops II, `415608C3`); a newer
one replaces the older entry.

```
olympus.txt        the usual manifest, kind=loader, file=loader.txt
loader.txt         kind=paploader / name=PaP Loader / version=1.4.0 / title=415608C3, then one line per file:
                   file=<role>|<name>|<bytes>|<sha256>     roles: pp, ppini, dl, ini
loader.sig         hex RSA-2048 PKCS#1 v1.5 SHA-256 signature over loader.txt, made with V£XNØIR's private key
PaPLoader.xex      pp: the Peer Pressure build (Hdd1:\PeerPressure\SideLoading)
415608c3.ini       ppini: Peer Pressure's sideload config for Black Ops II
PaPLoader_DL.xex   dl: the Dash Launch plugin build (RGH/JTAG, BadUpdate with XeUnshackle)
PaPLoader.ini      ini: default settings (only written if the player has none)
```

- The checker (`olydb.loader_bundle`) verifies the signature against `tools/program_key.txt` (the public half) and every
  file's size and SHA-256; anything else is refused. Olympus 1.5.1 has the same public key built in and checks it all again.
- Olympus installs it for Peer Pressure (when `Hdd1:\PeerPressure` exists) or as a Dash Launch plugin: the file goes to
  `Hdd1:\PaPLoader\PaPLoader_DL.xex` and `pluginN = Hdd:\PaPLoader\PaPLoader_DL.xex` goes into each `launch.ini` it
  finds (HDD and USB roots), each backed up to `Hdd1:\Olympus360\Backups\launch.ini` first. Remove undoes it.
- Make one with `sign_loader.py` (V£XNØIR's private tool) and add it with a batch line:
  `loader | 415608C3 | Call of Duty: Black Ops II | PaP Loader | V£XNØIR | <description> | <the bundle zip> | paploader`
