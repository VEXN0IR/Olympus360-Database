# Olympus 360 Online Database

Game saves, cheats, mods and game patches for **Olympus 360 Save Tool** on the Xbox 360.
Created by **V£XNØIR**.

Repository: <https://github.com/VEXN0IR/Olympus360-Database>

Olympus 360 reads this repository directly: on the console, open **Online Database** and choose
**Game saves** or **Mods and Patches**, pick a game, pick an item and download it.

| Section | What's in it | What Olympus does with it |
|---|---|---|
| **Game saves** (`saves/`) | Xbox 360 save packages | Installs the save into the profile you choose, re-signed for your console |
| **Mods and Patches** (`mods/`) | Cheats (`.savepatch`), mod files and game patches | Cheats appear under **HDD Saves > profile > X (Cheats)**; mod files are copied into the game's folder (with a backup); game patches change the game's file with the settings you pick, and come out again with **Remove** |

## Using it without the internet on the console

1. On a PC: **Code > Download ZIP** on this page, and unzip it.
2. Copy the `saves` and `mods` folders to `USB:\Olympus360\Database\` (or `Hdd1:\Olympus360\Database\`).
3. Olympus uses that copy when it can't reach GitHub.

## Uploading

Anyone with a free GitHub account can share saves, cheats, mods and game patches. No coding needed.

**Step by step**

1. **Make your file** (see *What to upload* below). For a save, Olympus makes it for you.
2. Open **[the upload form](https://github.com/VEXN0IR/Olympus360-Database/issues/new?template=upload.yml)**
   (or **Issues > New issue > Upload to the Olympus 360 Database**).
3. Fill it in:
   - **What are you uploading?** Game save, Cheats, Mod files or Game patch.
   - **Title ID**: the game's 8-character ID. In Olympus, any save of that game: **Details** shows
     "Title ID: 5454081A". Saves exported by Olympus also start with it (`5454081A-....zip`).
   - **Game**, **Name** (short - it's what the list on the console shows) and **Description** (one line).
   - **Credit**: the name shown as the author (empty = your GitHub name).
4. Drag your file into **Your file** and wait until its link appears, tick the two rules, **Create**.
5. Within a few minutes the checker robot replies on your post:
   - ✅ **checked**: it's fine and waits for a maintainer.
   - ❌ **needs-fix**: the reason is in the reply. Fix the file (or the form), then **edit your post**
     (⋯ > Edit, change anything, Update) and the checker runs again.
6. A maintainer adds the **approved** label: the robot puts it into the database and closes your post.
   It shows up in Olympus within about 5 minutes (GitHub caches the files).

The number of your post becomes the item's number (`5454081A-12.zip`); gaps between numbers are normal.

**What to upload**

- **Game save**: in Olympus, **HDD Saves > profile > Y (All saves) > the save > Export for the database**.
  That writes a ready `.zip` to `USB:\Olympus360\Uploads\`. Upload that zip.
  The checker removes your console ID, profile ID, device ID and console signature from the save;
  Olympus re-signs it for whoever downloads it.
- **Cheats**: one `.savepatch` file (the format is in [FORMAT.md](FORMAT.md#savepatch)), on its own or zipped.
  Test it on your own save first (put it in `Hdd1:\Olympus360\Patches\` and use **X (Cheats)**).
- **Mod files**: a `.zip` of the files exactly as they go into the game's folder
  (e.g. `media/textures/radar.txd`). Data files only - programs (`.xex`, `.xbe`, `.exe`, ...) are refused.
- **Game patch**: a `.zip` with `patch.txt` and the data files it uses (format: [FORMAT.md](FORMAT.md#game-patches-patchtxt)).
  It holds only what the patch puts into the game file - never the game file itself. Choose **Game patch
  (patch.txt)** in the form; the Name comes from `name=` in `patch.txt`.

**Rules**: your own work or shared with permission; no programs, no whole games, no game files you may
not share; nothing harmful. Uploads that break these are removed.

**Testing a game patch before you upload it** (for patch makers): build a local copy of the database with
your item in it, then point Olympus at it without the internet:
`python3 tools/check_upload.py local --kind patch --titleid <TITLEID> --game "<Game>" --name "<Name>" --author <you> --id 1 --add patch.zip`
adds it to `mods/` here; copy `saves` and `mods` to `USB:\Olympus360\Database\` and turn the console's
network off. Olympus uses the USB copy when it can't reach GitHub.

## How it works

- `saves/games.txt` and `mods/games.txt` list the games; `<section>/<TITLEID>/index.txt` lists a game's
  items; every item is a zip without compression holding `olympus.txt` (what it is) and its files.
  Details: [FORMAT.md](FORMAT.md).
- `tools/check_upload.py` is the checker (Python, nothing to install). `.github/workflows/check-upload.yml`
  runs it on every upload issue and, once a maintainer adds the **approved** label, commits the item.
- Maintainers can check and add a file by hand:
  `python3 tools/check_upload.py local --kind cheats --titleid 5454081A --game "Bully: Scholarship Edition" --name "Max money" --author you --id 7 --add file.savepatch`
  (game patches: `--kind patch ... patch.zip`; `tools/olypatch.py` reads and applies them like Olympus does)

## Setting up this repository (maintainer, once)

1. On GitHub: **+ > New repository**, owner **VEXN0IR**, name **Olympus360-Database**, **Public**, nothing
   else ticked (no README) > **Create repository**.
2. On the new, empty repository page click **uploading an existing file**, drag in everything from this
   folder (`README.md`, `FORMAT.md`, `saves`, `mods`, `tools` and the `.github` folder) > **Commit changes**.
   Check the `.github` folder made it: the **Actions** tab should list "Check upload". If it didn't, use
   **Add file > Create new file**, type the path `.github/workflows/check-upload.yml`, paste that file's
   text, commit, and do the same for `.github/ISSUE_TEMPLATE/upload.yml` and `config.yml`.
3. **Settings > Actions > General > Workflow permissions**: **Read and write permissions** > **Save**.
4. Try it: open the upload link above, choose Cheats, title ID `5454081A`, drag in any `.savepatch`.
   The checker replies within a few minutes; add the **approved** label to put it in the database.

Olympus reads it from `https://raw.githubusercontent.com/VEXN0IR/Olympus360-Database/main/`.

---
Olympus 360 and this database are made by V£XNØIR. Xbox and Xbox 360 are trademarks of Microsoft;
this project is not affiliated with Microsoft. Game names belong to their owners.
