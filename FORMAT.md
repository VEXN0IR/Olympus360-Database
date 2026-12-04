# Olympus 360 Online Database - formats

Created by V£XNØIR. Olympus 360 (`src/oly_db.c`, `src/oly_zip.c`) and the checker (`tools/olydb.py`)
both follow this file. Text files are UTF-8 (Olympus shows Latin-1; other characters become `?`).
Lines starting with `#` or `;` are comments.

## Layout

```
saves/games.txt                 Game saves: one line per game
saves/<TITLEID>/index.txt       that game's items
saves/<TITLEID>/<TITLEID>-<id>.zip
mods/games.txt                  Mods and Patches (cheats + mod files), same layout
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
| kind | `save` (only in `saves/`), `cheats` or `files` (only in `mods/`) |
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
kind=save | cheats | files
titleid=5454081A
game=Bully: Scholarship Edition
file=BullyFile0          (save: the save package's file name; cheats: <TITLEID>.savepatch)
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
