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
| file | the item's zip in the same folder; `[0-9A-F]{8}-[0-9A-Za-z]+.zip` |
| kind | `save` (only in `saves/`), `cheats`, `files` or `patch` (only in `mods/`) |
| sha1 | SHA-1 of the zip, 40 hex digits - Olympus refuses a download that doesn't match |
| bytes | size of the zip |
| author, name | at most 39 / 63 characters, no `|` |
| description | the rest of the line (may contain `|`), at most 119 characters, may be empty |

## Item zip

A zip **without compression** (method 0, "stored"), no zip64, no encryption - the console needs no
decompressor. Entries: `olympus.txt` first, then the item's files.

`olympus.txt` (key=value, CRLF):
```
olympus=1
kind=save | cheats | files | patch
titleid=5454081A
game=Bully: Scholarship Edition
file=BullyFile0          (save: the save package's file name; cheats: <TITLEID>.savepatch; patch: patch.txt)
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

