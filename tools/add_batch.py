#!/usr/bin/env python3
"""Olympus 360 Online Database - adds a whole batch of items in one go. Created by V£XNØIR.

The maintainer uploads ONE zip into the repo's incoming/ folder (GitHub: Add file > Upload files).
The "Add batch" Action then runs this script, which:
  1. reads batch.txt from the zip (one item per line, see below),
  2. checks EVERY item with the same checker the upload form uses (tools/check_upload.py),
     and stops before changing anything if one of them is refused (all or nothing),
  3. publishes the data of ported mods on this repo's GitHub Releases (the tag comes from the
     manifest's download addresses), then downloads it back and checks the SHA-256 of every file,
  4. adds the items to saves/ and mods/ (index.txt, games.txt), removes the zip from incoming/
     and writes a report (the Action's summary).

batch.txt - one line per item, fields separated by "|", lines starting with # are comments:
    kind | title ID | game | name | credit | description | path in the zip [| item id]
kind:  save       one Xbox 360 save package (CON)                 path = the file
       xbox1save  one original Xbox save (UDATA save folder)      path = the folder (with TitleMeta.xbx...)
       cheats     one .savepatch                                  path = the file
       files      mod files copied into the game folder           path = a folder (or one file)
       patch      a game patch (patch.txt + its files)            path = a folder
       port       a ported mod: manifest.json + its release files path = the folder holding them
For a port, game / name / credit / description may be left empty: they come from manifest.json.
The item id (optional) names the file in the database (letters and digits, up to 20); without one it
is b<date><line>. Re-running the same batch replaces its own items instead of adding copies.

Local use (no GitHub):  python3 tools/add_batch.py check  my_batch.zip
                        python3 tools/add_batch.py add    my_batch.zip --root <copy of the repo>
In the Action:          python3 tools/add_batch.py add incoming/<zip> --github --remove-zip
"""
import argparse, datetime, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import olydb, olyport  # noqa: E402
import check_upload as cu  # noqa: E402

Refused = cu.Refused
MAX_BATCH = 400 << 20            # the zip itself (git pushes up to 100 MB a file; the web upload up to 25 MB)
MAX_ITEMS = 200
RELEASE_URL = re.compile(r'^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/releases/download/([^/]+)/([^/]+)$')


class Item:
    def __init__(self, no, kind, tid, game, name, author, description, path, item_id):
        self.no, self.kind, self.tid, self.game, self.name = no, kind, tid, game, name
        self.author, self.description, self.path, self.item_id = author, description, path, item_id
        self.files, self.notes, self.meta, self.stored, self.pm, self.where = [], [], None, None, None, ''


def read_batch(zbytes):
    """(items, {path in zip: bytes})"""
    if len(zbytes) > MAX_BATCH:
        raise Refused('The batch zip is bigger than %d MB.' % (MAX_BATCH >> 20))
    try:
        z = zipfile.ZipFile(io.BytesIO(zbytes))
    except zipfile.BadZipFile:
        raise Refused('That isn\'t a zip file.')
    files = {}
    for zi in z.infolist():
        if zi.is_dir():
            continue
        n = zi.filename.replace('\\', '/')
        if n.startswith('/') or '..' in n.split('/') or ':' in n:
            raise Refused('Unsafe path in the zip: %s' % n)
        if n.startswith('__MACOSX/') or n.split('/')[-1] in ('.DS_Store', 'Thumbs.db', 'desktop.ini'):
            continue
        files[n] = z.read(zi)
    # batch.txt may sit at the top or inside one top folder (zips made by "Send to > Compressed folder")
    tops = [n for n in files if n.split('/')[-1].lower() == 'batch.txt']
    tops.sort(key=lambda n: n.count('/'))
    if not tops:
        raise Refused('The zip has no batch.txt.')
    base = tops[0][:-len('batch.txt')]
    if base:
        files = {n[len(base):]: b for n, b in files.items() if n.startswith(base)}
    text = files.pop('batch.txt').decode('utf-8-sig', 'replace')
    items, ids, today = [], set(), datetime.date.today().strftime('%Y%m%d')
    for no, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith('#'):
            continue
        p = [x.strip() for x in s.split('|')]
        if len(p) not in (7, 8):
            raise Refused('batch.txt line %d: needs 7 fields (kind|title ID|game|name|credit|description|path) '
                          'and an optional item id - found %d.' % (no, len(p)))
        kind = p[0].lower()
        if kind not in olydb.KINDS:
            raise Refused('batch.txt line %d: unknown kind "%s" (save, xbox1save, cheats, files, patch, port, loader).' % (no, p[0]))
        item_id = p[7] if len(p) == 8 and p[7] else 'b%s%02d' % (today, len(items) + 1)
        if not re.fullmatch(r'[0-9A-Za-z]{1,20}', item_id):
            raise Refused('batch.txt line %d: the item id may only use letters and digits (up to 20).' % no)
        if item_id in ids:
            raise Refused('batch.txt line %d: item id %s is used twice.' % (no, item_id))
        ids.add(item_id)
        path = p[6].replace('\\', '/').strip('/')
        it = Item(no, kind, p[1], p[2], p[3], p[4], p[5], path, item_id)
        if path in files:
            it.files = [(path.split('/')[-1], files[path])]
        else:
            pre = path + '/' if path else ''
            it.files = [(n[len(pre):], b) for n, b in sorted(files.items()) if n.startswith(pre)]
        if not it.files:
            raise Refused('batch.txt line %d: nothing in the zip at "%s".' % (no, path))
        items.append(it)
    if not items:
        raise Refused('batch.txt lists no items.')
    if len(items) > MAX_ITEMS:
        raise Refused('A batch can hold up to %d items.' % MAX_ITEMS)
    return items


def port_parts(it):
    """manifest bytes + {file name: bytes} of the release files, for a port item"""
    mans = [(n, b) for n, b in it.files if n.split('/')[-1] == 'manifest.json']
    if len(mans) != 1:
        raise Refused('needs exactly one manifest.json in its folder.')
    rel = {n.split('/')[-1]: b for n, b in it.files if n.split('/')[-1] != 'manifest.json'}
    return mans[0][1], rel


def release_targets(m):
    """[(owner, repo, tag, file name, url)] of a manifest's downloads"""
    out = []
    for d in m['downloads']:
        for url in ([q['url'] for q in d['parts']] if 'parts' in d else [d['url']]):
            g = RELEASE_URL.match(url)
            if not g:
                raise Refused('the download %s isn\'t a GitHub Releases address.' % url)
            out.append(g.groups() + (url,))
    return out


def check_items(items):
    """checks everything; raises Refused naming the line"""
    for it in items:
        try:
            if it.kind == 'port':
                raw, rel = port_parts(it)
                with tempfile.TemporaryDirectory() as td:
                    for n, b in rel.items():
                        open(os.path.join(td, n), 'wb').write(b)
                    it.stored, it.notes, it.meta, it.pm = cu.check_port(it.tid, it.game, it.name, it.author, raw,
                                                                       cu.local_fetcher(td))
                needed = {t[3] for t in release_targets(it.pm)}
                extra = sorted(set(rel) - needed)
                if extra:
                    raise Refused('files in the folder that the manifest doesn\'t download: %s.' % ', '.join(extra[:5]))
                it.release = rel
            else:
                it.stored, it.notes, it.meta = cu.check(it.kind, it.tid, it.game, it.name, it.author, it.description,
                                                        it.files)
        except (Refused, olyport.Refused) as e:
            raise Refused('batch.txt line %d (%s "%s"): %s' % (it.no, it.kind, it.name or it.path, e))


def gh(*args, check=True):
    r = subprocess.run(['gh'] + list(args), capture_output=True, text=True)
    if check and r.returncode:
        raise Refused('gh %s failed: %s' % (' '.join(args[:3]), (r.stderr or r.stdout).strip()[:300]))
    return r


def publish(items, repo):
    """uploads every port's release files to this repo's Releases (creating the release when needed)"""
    notes, done = [], set()
    users = {}                                         # tag -> the ports that download from it
    for it in items:
        if it.kind == 'port':
            for t in {x[2] for x in release_targets(it.pm)}:
                users.setdefault(t, []).append(it)
    for it in items:
        if it.kind != 'port':
            continue
        tags = {}
        for owner, name, tag, fn, url in release_targets(it.pm):
            if '%s/%s' % (owner, name) != repo:
                raise Refused('batch.txt line %d: the manifest downloads from %s/%s, not from this repo (%s): '
                              'upload those files there yourself or rebuild the manifest with this repo\'s address.'
                              % (it.no, owner, name, repo))
            tags.setdefault(tag, set()).add(fn)
        for tag, fns in tags.items():
            if gh('release', 'view', tag, '--repo', repo, check=False).returncode:
                us = users.get(tag, [it])
                title = '%s %s' % (it.pm['name'], it.pm['version']) if len(us) == 1 else tag
                body = '\n'.join('- %s %s (%s): original by %s, port by %s.' % (u.pm['name'], u.pm['version'], u.pm['game'],
                                  ', '.join(u.pm['credits']['original']), ', '.join(u.pm['credits']['port'])) for u in us)
                gh('release', 'create', tag, '--repo', repo, '--title', title,
                   '--notes', 'Data for ported mods in the Olympus 360 Online Database. Olympus 360 downloads it from here: '
                   'install them from Online Database > Mods and Patches in Olympus 360.\n\n' + body)
                notes.append('Release %s created.' % tag)
            with tempfile.TemporaryDirectory() as td:
                paths = []
                for fn in sorted(fns):
                    if (tag, fn) in done:
                        continue
                    pth = os.path.join(td, fn)
                    open(pth, 'wb').write(it.release[fn])
                    paths.append(pth)
                    done.add((tag, fn))
                if paths:
                    gh('release', 'upload', tag, '--repo', repo, '--clobber', *paths)
                    notes.append('Release %s: uploaded %s.' % (tag, ', '.join(os.path.basename(p) for p in paths)))
    return notes


def verify_remote(items):
    """downloads every port's data back from GitHub Releases and checks it (as Olympus will)"""
    notes = []
    for it in items:
        if it.kind == 'port':
            with tempfile.TemporaryDirectory() as td:
                try:
                    olyport.verify_downloads(it.pm, td, olyport.fetch)
                except olyport.Refused as e:
                    raise Refused('batch.txt line %d: the data on GitHub Releases is wrong: %s' % (it.no, e))
            notes.append('%s %s: the data on GitHub Releases downloads and matches.' % (it.pm['name'], it.pm['version']))
    return notes


def add_items(items):
    for it in items:
        try:
            it.where = cu.add_port(it.item_id, it.stored, it.meta, it.pm) if it.kind == 'port' \
                else cu.add(it.kind, it.item_id, it.stored, it.meta)
        except Refused as e:
            raise Refused('batch.txt line %d (%s "%s"): %s' % (it.no, it.kind, it.meta[2], e))


def report(name, items, ok, notes, err=None, added=False):
    out = ['## Batch %s' % name, '']
    if ok:
        out.append(':white_check_mark: **%d item(s) %s.**' % (len(items), 'added to the database' if added else 'checked: all fine'))
    else:
        out.append(':x: **Nothing was added:** %s' % err)
    out.append('')
    if items and items[0].meta:
        out += ['| line | kind | game | name | credit | %s |' % ('in the database' if added else 'title ID'),
                '|---|---|---|---|---|---|']
        for it in items:
            if not it.meta:
                continue
            tid, game, nm, author, _ = it.meta
            out.append('| %d | %s | %s | %s | %s | %s |' % (it.no, it.kind, game, nm, author, it.where if added else tid))
        out.append('')
    for it in items:
        if it.notes:
            out.append('**Line %d - %s**' % (it.no, it.meta[2] if it.meta else it.path))
            out += ['- ' + n.replace('\n', ' ') for n in it.notes]
            out.append('')
    if notes:
        out.append('**GitHub Releases**')
        out += ['- ' + n for n in notes]
    return '\n'.join(out) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['check', 'add'])
    ap.add_argument('zip', nargs='+')
    ap.add_argument('--root', help='the database folder (default: this repo)')
    ap.add_argument('--github', action='store_true', help='publish port data with gh and check it on GitHub Releases')
    ap.add_argument('--repo', default=os.environ.get('GITHUB_REPOSITORY', ''), help='owner/repo for --github')
    ap.add_argument('--remove-zip', action='store_true', help='delete the zip after it was added')
    ap.add_argument('--out', default='', help='also write the report (markdown) here')
    a = ap.parse_args()
    if a.root:
        cu.ROOT = os.path.abspath(a.root)
    rc, texts = 0, []
    for zp in a.zip:
        items, notes, name = [], [], os.path.basename(zp)
        try:
            items = read_batch(open(zp, 'rb').read())
            check_items(items)
            if a.cmd == 'add':
                if a.github:
                    if not a.repo:
                        raise Refused('--github needs --repo owner/repo (the Action sets GITHUB_REPOSITORY).')
                    notes += publish(items, a.repo)
                    notes += verify_remote(items)
                add_items(items)
                if a.remove_zip:
                    os.remove(zp)
            texts.append(report(name, items, True, notes, added=a.cmd == 'add'))
        except Refused as e:
            rc = 1
            texts.append(report(name, items, False, notes, e))
            if a.cmd == 'add':
                break                         # later batches might depend on this one
    text = '\n'.join(texts)
    if a.out:
        open(a.out, 'w', encoding='utf-8').write(text)
    print(text)
    return rc


if __name__ == '__main__':
    sys.exit(main())
