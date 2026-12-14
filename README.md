# Olympus 360 Online Database

Game saves, cheats, mods and game patches for **Olympus 360 Save Tool** on the Xbox 360.
Created by **V£XNØIR**.

Repository: <https://github.com/VEXN0IR/Olympus360-Database>

Olympus 360 reads this repository directly: on the console, open **Online Database** and choose
**Game saves** or **Mods and Patches**, pick a game, pick an item and download it.

| Section | What's in it | What Olympus does with it |
|---|---|---|
| **Game saves** (`saves/`) | Xbox 360 save packages, and original Xbox saves (Olympus 1.5.0+) | Installs a 360 save into the profile you choose, re-signed for your console; an original Xbox save goes where the 360's backward compatibility keeps them |
| **Mods and Patches** (`mods/`) | Cheats (`.savepatch`), mod files and game patches | Cheats appear under **HDD Saves > profile > X (Cheats)**; mod files are copied into the game's folder (with a backup); game patches change the game's file with the settings you pick, and come out again with **Remove** |

## Using it without the internet on the console

1. On a PC: **Code > Download ZIP** on this page, and unzip it.
2. Copy the `saves` and `mods` folders to `USB:\Olympus360\Database\` (or `Hdd1:\Olympus360\Database\`).
3. Olympus uses that copy when it can't reach GitHub.

## Uploading

Anyone with a free GitHub account can share saves, cheats, mods, game patches and ported mods. No coding needed.

**Step by step**

1. **Make your file** (see *What to upload* below). For a save, Olympus makes it for you.
2. Open **[the upload form](https://github.com/VEXN0IR/Olympus360-Database/issues/new?template=upload.yml)**
   (or **Issues > New issue > Upload to the Olympus 360 Database**).
3. Fill it in:
   - **What are you uploading?** Game save, Original Xbox save, Cheats, Mod files, Game patch or Ported mod.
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
- **Original Xbox save** (Olympus 1.5.0+): a `.zip` of one save as the 360 keeps it in
  `Hdd1:\Compatibility\Xbox1\UDATA\<titleid>\` - the save's folder (12 letters/digits, with `SaveMeta.xbx` and
  the save data) and, if you have them, `TitleMeta.xbx`, `TitleImage.xbx` and `SaveImage.xbx` from the folder
  above it. Choose **Original Xbox save (UDATA folder)** in the form. These saves are signed with the game's own
  key and can't be re-signed, so they only work with the same release of the game (same title ID).
- **Cheats**: one `.savepatch` file (the format is in [FORMAT.md](FORMAT.md#savepatch)), on its own or zipped.
  Test it on your own save first (put it in `Hdd1:\Olympus360\Patches\` and use **X (Cheats)**).
- **Mod files**: a `.zip` of the files exactly as they go into the game's folder
  (e.g. `media/textures/radar.txd`). Data files only - programs (`.xex`, `.xbe`, `.exe`, ...) are refused.
- **Game patch**: a `.zip` with `patch.txt` and the data files it uses (format: [FORMAT.md](FORMAT.md#game-patches-patchtxt)).
  It holds only what the patch puts into the game file - never the game file itself. Choose **Game patch
  (patch.txt)** in the form; the Name comes from `name=` in `patch.txt`.

- **Ported mod** (a PC/PS2 mod converted for the 360, e.g. with BullyPort360): its files go on **GitHub
  Releases** of a repository of yours, and only a `manifest.json` goes in the form. See *Uploading a ported
  mod* below.

**Rules**: your own work or shared with permission; no programs, no whole games, no game files you may
not share; nothing harmful. Uploads that break these are removed.

**Testing a game patch before you upload it** (for patch makers): build a local copy of the database with
your item in it, then point Olympus at it without the internet:
`python3 tools/check_upload.py local --kind patch --titleid <TITLEID> --game "<Game>" --name "<Name>" --author <you> --id 1 --add patch.zip`
adds it to `mods/` here; copy `saves` and `mods` to `USB:\Olympus360\Database\` and turn the console's
network off. Olympus uses the USB copy when it can't reach GitHub.

## Uploading a ported mod

Ported mods change big game files, so their data isn't uploaded here: it goes on GitHub Releases (each file
under 2 GiB, any number of files - `make` splits bigger ones into numbered parts that Olympus joins) and the database keeps a manifest that says where it is and what it does.
You need Python 3 on your PC (nothing else to install; on Windows the command is `py`), this repository's
`tools` folder (**Code > Download ZIP**: `olyport.py` and `vcdiff.py` work together), an **untouched** copy of the
360 game folder and the ported mod's files laid out as they go into the game folder.

1. Make a public repository for your mods (e.g. `Olympus360-Mods`), then **Releases > Draft a new release**,
   pick a tag (e.g. `bully-master-mod-1.0`). Don't publish yet.
2. Make the release files and the manifest:
   ```
   py tools\olyport.py make --stock "C:\Games\Bully untouched" --mod "C:\Bully Master Mod Xbox 360" --out release ^
     --release-url https://github.com/<you>/Olympus360-Mods/releases/download/bully-master-mod-1.0/ ^
     --id bully-master-mod --version 1.0 --titleid 5454081A --game "Bully: Scholarship Edition" --name "Bully Master Mod" ^
     --description "The PS2 Bully Master Mod on Scholarship Edition" --source-platform PS2 --tool BullyPort360 --tool-version 0.2.1 ^
     --original-author "<the mod's author>" --port-author "<you>" --save outside-mission ^
     --warning "Start a new game or load a save made outside a mission." --notes-file "C:\Bully Master Mod Xbox 360\conversion report.txt"
   ```
   Every game file the mod changes becomes a small delta against your untouched copy; new files are shipped
   whole. Text files at the top of the mod folder (HOW TO INSTALL, conversion report) are left out.
3. Upload every file it lists into the release, **Publish release**.
4. Check it like the database will: `py tools\olyport.py check release\manifest.json --download tmp`.
5. Open [the upload form](https://github.com/VEXN0IR/Olympus360-Database/issues/new?template=upload.yml), choose
   **Ported mod (manifest.json)**, fill in Title ID / Game / Name, and paste `manifest.json` into **Ported mod
   manifest** (leave Your file empty). The checker downloads your release and checks every file.

Credit the original mod's author in `credits.original`, and only port mods whose author allows it. A new
version: same `--id`, a new `--version` and a new release tag; uploading it replaces the old entry.


**Black Ops II GSC mods (PaP Loader).** A script mod that PaP Loader swaps in at runtime is uploaded the same way, with `--root paploader` (files go under PaP Loader's folder, not the game's), `--requires-tu 18` (Olympus warns if Title Update 18 isn't found) and, if it has variants, `--preset ID "Label" "About" DIR` for each (2-8; the user switches between them in Olympus). Give `make` only `--mod` (no `--stock`): every file is a whole-file `replace`. Two mods can live side by side as long as they don't replace the same script; Olympus refuses the second one otherwise.

```
py tools\olyport.py make --root paploader --requires-tu 18 --mod stage\standard --preset standard "Standard" "About..." stage\standard --preset timer "Timer only" "About..." stage\timer --out release --release-url https://github.com/<you>/<repo>/releases/download/<tag>/ --id my-bo2-mod --version 1.0 --titleid 415608C3 --game "Call of Duty: Black Ops II" --name "My BO2 mod" --source-platform "Xbox 360" --tool gsc-tool --original-author <you> --port-author <you>
```

## How it works

- `saves/games.txt` and `mods/games.txt` list the games; `<section>/<TITLEID>/index.txt` lists a game's
  items; every item is a zip without compression holding `olympus.txt` (what it is) and its files.
  Details: [FORMAT.md](FORMAT.md).
- `tools/check_upload.py` is the checker (Python, nothing to install). `.github/workflows/check-upload.yml`
  runs it on every upload issue and, once a maintainer adds the **approved** label, commits the item.
- Maintainers can check and add a file by hand:
  `python3 tools/check_upload.py local --kind cheats --titleid 5454081A --game "Bully: Scholarship Edition" --name "Max money" --author you --id 7 --add file.savepatch`
  (game patches: `--kind patch ... patch.zip`; `tools/olypatch.py` reads and applies them like Olympus does;
  ported mods: `--kind port ... manifest.json`, which downloads the data from GitHub Releases - `--download-from DIR`
  takes it from a folder instead)
- Tests: `python3 tools/test_check_upload.py`, `python3 tools/test_port.py` and `python3 tools/test_add_batch.py` (no network).

## Adding many items at once (maintainers: batch uploads)

For a content update (several saves, cheats and ported mods together) there's no need to open one issue per item:

1. Make a zip with a `batch.txt` at the top and the items' files next to it. `batch.txt` has one line per item:
   `kind | title ID | game | name | credit | description | path in the zip | item id (optional)`
   - kinds: `save` (a CON save package), `xbox1save` (an original Xbox save folder), `cheats` (a `.savepatch`),
     `files` (a folder of mod files), `patch` (a folder with `patch.txt`), `port` (a folder with `manifest.json`
     and the release files it downloads - name, credit and description then come from the manifest).
     `loader` (a PaP Loader bundle zip signed by V£XNØIR - only his signed bundles pass; see FORMAT.md).
   - Lines starting with `#` are notes. The item id (letters and digits) names the file in the database; running
     the same batch again replaces its own items instead of adding copies.
2. On GitHub: open the `incoming` folder > **Add file > Upload files** > drag the zip in > **Commit changes**.
3. The **Add batch** Action (Actions tab) checks every item with the same checker as the upload form. If any one is
   refused, nothing is added and an issue named "Batch refused: ..." says which line and why - fix it and upload
   the zip again (same name). If all are fine it puts ported mods' files on this repo's **Releases** (the tag
   comes from the manifest's download addresses), downloads them back and checks every SHA-256, adds everything
   to `saves/` and `mods/`, deletes the zip from `incoming/` and lists what it did in the run's summary.

Check a batch on your PC first (no GitHub needed): `python3 tools/add_batch.py check my_batch.zip`.
Tests: `python3 tools/test_add_batch.py [batch zips]`.

## Setting up this repository (maintainer, once)

1. On GitHub: **+ > New repository**, owner **VEXN0IR**, name **Olympus360-Database**, **Public**, nothing
   else ticked (no README) > **Create repository**.
2. On the new, empty repository page click **uploading an existing file**, drag in everything from this
   folder (`README.md`, `FORMAT.md`, `saves`, `mods`, `tools`, `schema` and the `.github` folder) > **Commit changes**.
   Check the `.github` folder made it: the **Actions** tab should list "Check upload". If it didn't, use
   **Add file > Create new file**, type the path `.github/workflows/check-upload.yml`, paste that file's
   text, commit, and do the same for `.github/ISSUE_TEMPLATE/upload.yml` and `config.yml`.
3. **Settings > Actions > General > Workflow permissions**: **Read and write permissions** > **Save**.
4. Try it: open the upload link above, choose Cheats, title ID `5454081A`, drag in any `.savepatch`.
   The checker replies within a few minutes; add the **approved** label to put it in the database.

Olympus reads it from `https://raw.githubusercontent.com/VEXN0IR/Olympus360-Database/main/`.

## BO2-SR World Records (daily job)
`.github/workflows/bo2sr-wr.yml` runs `tools/bo2sr_wr.py` once a day (10:43 UTC; also Actions > BO2-SR world records > Run workflow):
1. **fetch** reads zwr.gg's five BO2 Easter egg speedrun boards (https://zwr.gg/leaderboards/bo2/ee-speedrun/) into `wr.txt`, one line per board: `WR;<mapname>;<rich|maxis|->;<bank|nobank|->;<players>;<all|xbox|ps|pc>;<ms>;<holders>`. A map whose page can't be read keeps its old lines. The run's summary lists what was read.
2. When a record changed (or there's no database entry yet), **publish** packages it as the ported mod "BO2-SR World Records" (`root: paploader`, installs `pb\wr.txt`), makes the release `bo2sr-wr-<date>`, adds `mods/415608C3/415608C3-bo2srwr.json` (replacing the older version, so Olympus 360 offers Update) and commits `bo2sr/wr.txt`.

Needs: Actions enabled, and Settings > Actions > General > Workflow permissions = "Read and write". Tests: `python3 tools/test_bo2sr_wr.py`. Read by PaP Loader 1.3.1+ for the BO2-SR speedrun HUD.

---
Olympus 360 and this database are made by V£XNØIR. Xbox and Xbox 360 are trademarks of Microsoft;
this project is not affiliated with Microsoft. Game names belong to their owners.
