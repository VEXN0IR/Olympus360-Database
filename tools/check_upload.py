#!/usr/bin/env python3
"""Olympus 360 Online Database - upload checker. Created by V£XNØIR.

Checks one upload and, when asked, adds it to the database (stored zip + index.txt + games.txt).
Python 3 standard library only.

  check_upload.py issue --event EVENT.json [--add] [--out report.md]
      GitHub Actions: reads the upload form from the issue, downloads the attached file.
  check_upload.py local --kind save|cheats|files|patch|port --titleid ID --game NAME --name NAME
                        [--author A] [--description D] [--id ID] [--add] [--no-download | --download-from DIR] FILE
      the same checks on a file you have (FILE = .zip, a .savepatch / save package, or a port's manifest.json;
      --download-from takes a port's release files from a folder instead of GitHub)

Exit code 0 = the upload is fine (and was added with --add), 1 = refused (report says why)."""
import argparse, hashlib, json, os, re, sys, tempfile, urllib.request
from urllib.parse import urlparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olydb, olypatch, olyport
from olydb import Refused

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIND_OF_FORM = {'game save': 'save', 'original xbox save (udata folder)': 'xbox1save', 'cheats (.savepatch)': 'cheats',
                'mod files': 'files', 'game patch (patch.txt)': 'patch', 'ported mod (manifest.json)': 'port'}
ATTACH_HOSTS = ('github.com', 'objects.githubusercontent.com', 'private-user-images.githubusercontent.com',
                'user-images.githubusercontent.com')


# ------------------------------------------------------------------ the upload form
def form_fields(body):
    """### Heading / value pairs of a GitHub issue form"""
    out, key, buf = {}, None, []
    for line in (body or '').replace('\r\n', '\n').split('\n'):
        m = re.match(r'^### (.+?)\s*$', line)
        if m:
            if key is not None:
                out[key] = '\n'.join(buf).strip()
            key, buf = m.group(1).strip().lower(), []
        elif key is not None:
            buf.append(line)
    if key is not None:
        out[key] = '\n'.join(buf).strip()
    return {k: ('' if v == '_No response_' else v) for k, v in out.items()}


def field(f, *names):
    for n in names:
        for k, v in f.items():
            if k.startswith(n):
                return v
    return ''


def attachment_url(text):
    urls = re.findall(r'https://[^\s)\]<>"]+', text or '')
    for u in urls:
        h = urlparse(u).hostname or ''
        if h in ATTACH_HOSTS and ('/user-attachments/' in u or '/files/' in u or h.endswith('githubusercontent.com')):
            return u
    raise Refused('No attached file found. Drag your .zip (or .savepatch) into the "Your file" box of the form.')


def download(url):
    class Limited(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, hdrs, newurl):
            if (urlparse(newurl).hostname or '') not in ATTACH_HOSTS:
                raise Refused('The attachment link points somewhere else than GitHub.')
            return super().redirect_request(req, fp, code, msg, hdrs, newurl)
    op = urllib.request.build_opener(Limited)
    req = urllib.request.Request(url, headers={'User-Agent': 'olympus360-db-checker'})
    try:
        with op.open(req, timeout=60) as r:
            data = r.read(olydb.MAX_UPLOAD + 1)
    except Refused:
        raise
    except Exception as e:
        raise Refused('The attached file could not be downloaded (%s).' % e)
    name = os.path.basename(urlparse(url).path)
    return name, data


# ------------------------------------------------------------------ checks
def files_of(name, data):
    """(name, bytes) list of an upload: a zip, or a single file"""
    if data[:4] == b'PK\x03\x04' or name.lower().endswith('.zip'):
        files = olydb.unpack(data)
    else:
        files = [(os.path.basename(name), data)]
    if not files:
        raise Refused('The zip is empty.')
    return files


def check(kind, tid, game, name, author, description, files):
    """returns (zip bytes, notes, file shown in the manifest)"""
    tid = olydb.title_id(tid)
    game = olydb.clean(game, olydb.FIELD_MAX['game'])
    name = olydb.clean(name, olydb.FIELD_MAX['name'])
    author = olydb.clean(author, olydb.FIELD_MAX['author']) or 'anonymous'
    description = olydb.clean(description, olydb.FIELD_MAX['description'])
    if kind not in olydb.KINDS:
        raise Refused('Choose what you are uploading: Game save, Original Xbox save (UDATA folder), Cheats (.savepatch), '
                      'Mod files, Game patch (patch.txt) or Ported mod (manifest.json).')
    if not game:
        raise Refused('Fill in the game name.')
    if not name:
        raise Refused('Give your upload a short name (like "100% story save" or "Max money").')
    notes = []
    old = [b for n, b in files if n.split('/')[-1].lower() == 'olympus.txt']
    files = [(n, b) for n, b in files if n.split('/')[-1].lower() != 'olympus.txt']
    if old:
        m = olydb.read_manifest(old[0])
        if m.get('titleid') and m['titleid'].upper() != tid:
            raise Refused('The olympus.txt in the zip says title ID %s, the form says %s.' % (m['titleid'], tid))
        notes.append('olympus.txt from the zip replaced by the form\'s details.')
    shown = ''
    if kind == 'save':
        saves = [(n, b) for n, b in files if olydb.stfs_info(b)]
        if len(saves) != 1 or len(files) != 1:
            raise Refused('A game save upload must hold exactly one Xbox 360 save package (the file Olympus '
                          'exports, e.g. from HDD Saves > All saves > Export for the database).')
        n, b = saves[0]
        info = olydb.stfs_info(b)
        if info['title_id'] != tid:
            raise Refused('The save is for title %s, not %s.' % (info['title_id'], tid))
        if info['magic'] != 'CON ':
            raise Refused('Only console saves (CON packages) can go in the database: Olympus re-signs them '
                          'for each console.')
        if '/' in n or not olydb.safe_name(n):
            n = re.sub(r'[^A-Za-z0-9._-]', '_', n.split('/')[-1])[:60] or 'savegame'
        files = [(n, olydb.scrub(b))]
        shown = n
        notes.append('Save package "%s" (%s, %d bytes): console, profile and device IDs and the console '
                     'signature removed. Olympus re-signs it for whoever downloads it.' % (info['display_name'], n, len(b)))
    elif kind == 'xbox1save':
        folder, sname, files = olydb.xbox1_save(files, tid)
        shown = folder
        notes.append('Original Xbox save "%s" (folder %s, %d file(s)). Olympus 1.5.0+ copies it into '
                     'Hdd1:\\Compatibility\\Xbox1\\UDATA\\%s. It isn\'t re-signed: it only loads in the same release of '
                     'the game (title ID %s).' % (sname, folder, len(files), tid.lower(), tid))
    elif kind == 'cheats':
        pats = [(n, b) for n, b in files if n.lower().endswith('.savepatch')]
        if len(pats) != 1 or len(files) != 1:
            raise Refused('A cheats upload must hold exactly one .savepatch file.')
        names = olydb.lint_savepatch(pats[0][1])
        shown = tid + '.savepatch'
        files = [(shown, pats[0][1].replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))]
        notes.append('%d cheat(s): %s.' % (len(names), ', '.join(names[:12]) + (' ...' if len(names) > 12 else '')))
    elif kind == 'patch':
        name, shown, files = check_patch(tid, name, files, notes)
    elif kind == 'loader':                         # 1.5.1: PaP Loader, signed by V£XNØIR (checked in olydb)
        version, files = olydb.loader_bundle(files, tid)
        name, shown = 'PaP Loader %s' % version, 'loader.txt'
        notes.append('PaP Loader %s, signed by V£XNØIR (signature and all %d files checked). Olympus 1.5.1+ installs it for '
                     'Peer Pressure, or as a Dash Launch plugin on RGH/JTAG and BadUpdate.' % (version, len(files) - 2))
    else:
        bad = [n for n, _ in files if olydb.is_program(n)]
        if bad:
            raise Refused('Mods may only carry data files, not programs: %s.' % ', '.join(bad[:5]))
        unsafe = [n for n, _ in files if not olydb.safe_name(n)]
        if unsafe:
            raise Refused('These file names can\'t be used on the console (plain ASCII, no ".." or drive '
                          'letters): %s.' % ', '.join(unsafe[:5]))
        if sum(len(b) for _, b in files) == 0:
            raise Refused('The mod files are all empty.')
        notes.append('%d mod file(s), %d bytes, copied into the game\'s folder on install.' % (len(files), sum(len(b) for _, b in files)))
    man = olydb.manifest(kind, tid, game, name, author, description, shown)
    return olydb.stored_zip([('olympus.txt', man)] + files), notes, (tid, game, name, author, description)


def check_patch(tid, name, files, notes):
    """a game patch: patch.txt (FORMAT.md, Game patches) and the data files it uses, nothing else"""
    tops = {n.split('/')[0] for n, _ in files if '/' in n}
    if tops and len(tops) == 1 and all('/' in n for n, _ in files):          # zipped with its folder: drop the folder
        files = [(n.split('/', 1)[1], b) for n, b in files]
    pt = [b for n, b in files if n.lower() == 'patch.txt']
    if len(pt) != 1:
        raise Refused('A game patch upload is a .zip with patch.txt at the top (and the data files it uses).')
    try:
        p = olypatch.parse(pt[0])
    except olypatch.PatchError as e:
        raise Refused('patch.txt: %s.' % e)
    k = p['keys']
    if k['titleid'].upper() != tid:
        raise Refused('patch.txt is for title %s, the form says %s.' % (k['titleid'].upper(), tid))
    used = olypatch.blobs_used(p)
    blobs = {n: b for n, b in files if n in used}
    extra = [n for n, _ in files if n.lower() != 'patch.txt' and n not in used]
    if extra:
        raise Refused('The zip may only hold patch.txt and the data files it uses (blob lines). Not used: %s.' % ', '.join(extra[:5]))
    bad = [n for n in blobs if olydb.is_program(n) or not olydb.safe_name(n) or '/' in n]
    if bad:
        raise Refused('These data files can\'t be used: %s.' % ', '.join(bad[:5]))
    try:
        size = olypatch.lint(p, blobs)
    except olypatch.PatchError as e:
        raise Refused('patch.txt: %s.' % e)
    pname = olydb.clean(k['name'], olydb.FIELD_MAX['name'])
    if pname != name:
        notes.append('Name taken from patch.txt ("%s"): Olympus knows an installed patch by it.' % pname)
    conds = sum(1 for _, _, c in p['ops'] if c)
    notes.append('Game patch for %s (%s bytes, SHA-1 %s): %d setting(s)%s, %d operation(s) (%d depend on the settings), '
                 '%d data file(s); the file ends up %d bytes. Olympus keeps the untouched file and can remove it.'
                 % (k['file'], k['size'], k['original'].lower(), len(p['settings']),
                    (' (' + ', '.join(l for _, l, _ in p['settings']) + ')') if p['settings'] else '', len(p['ops']), conds, len(blobs), size))
    for a in p['actions']:
        notes.append('Action "%s": copies USB:\\...\\%s (with %s in it) into the game\'s %s.' % (a[1], a[2], a[4], a[3]))
    text = pt[0].replace(b'\r\n', b'\n').replace(b'\r', b'\n').replace(b'\n', b'\r\n')
    return pname, 'patch.txt', [('patch.txt', text)] + sorted(blobs.items())


# ------------------------------------------------------------------ ported mods (manifest.json + data on GitHub Releases)
def manifest_text(text):
    """the manifest pasted into the form (GitHub shows it in a ```json block)"""
    t = (text or '').strip()
    m = re.match(r'^```[A-Za-z]*\s*\n(.*?)\n?```\s*$', t, re.S)
    return (m.group(1) if m else t).strip()


def manifest_from_files(files):
    js = [b for n, b in files if n.lower().endswith('.json')]
    if len(js) != 1:
        raise Refused('Paste manifest.json into the "Ported mod manifest" box (or attach it, alone or in a .zip).')
    return js[0]


def check_port(tid, game, name, author, raw, fetcher=None, verify=True):
    """returns (manifest bytes as stored, notes, meta, manifest dict)"""
    tid = olydb.title_id(tid)
    try:
        m = olyport.load(raw)
        notes = olyport.validate(m)
    except olyport.Refused as e:
        raise Refused('manifest.json: %s' % e)
    if m['titleid'] != tid:
        raise Refused('manifest.json is for title %s, the form says %s.' % (m['titleid'], tid))
    if olydb.clean(game, 63) and olydb.clean(game, 63) != olydb.clean(m['game'], 63):
        notes.append('Game name taken from the manifest ("%s").' % m['game'])
    if olydb.clean(name, 63) and olydb.clean(name, 63) != olydb.clean(m['name'], 63):
        notes.append('Name taken from the manifest ("%s"): the console shows it.' % m['name'])
    tool = (m['port']['tool'] + ' ' + m['port'].get('version', '')).strip()
    notes.insert(0, '%s %s: %s mod ported with %s. Original by %s; port by %s.'
                 % (m['name'], m['version'], m['source']['platform'], tool,
                    ', '.join(m['credits']['original']), ', '.join(m['credits']['port'])))
    if m.get('warnings'):
        notes.append('Warnings shown before installing: %d. Saves: %s' % (len(m['warnings']), olyport.SAVE_RULES[m['save']]))
    if verify:
        with tempfile.TemporaryDirectory() as td:
            try:
                notes += olyport.verify_downloads(m, td, fetcher or olyport.fetch)
            except olyport.Refused as e:
                raise Refused(str(e))
    else:
        notes.append('The data on GitHub Releases was NOT downloaded and checked (--no-download).')
    stored = (json.dumps(m, indent=1, ensure_ascii=False) + '\n').encode('utf-8')
    author = olydb.clean(author, olydb.FIELD_MAX['author']) or olydb.clean(', '.join(m['credits']['port']), olydb.FIELD_MAX['author'])
    meta = (tid, olydb.clean(m['game'], 63), olydb.clean(m['name'] + ' ' + m['version'], 63), author,
            olydb.clean(m.get('description', ''), olydb.FIELD_MAX['description']))
    return stored, notes, meta, m


def add_port(item_id, stored, meta, m):
    tid, game, name, author, description = meta
    d = os.path.join(ROOT, 'mods', tid)
    os.makedirs(d, exist_ok=True)
    fn = '%s-%s.json' % (tid, item_id)
    if not re.fullmatch(r'[0-9A-F]{8}-[0-9A-Za-z]{1,20}\.json', fn):
        raise Refused('Bad item id.')
    rows, replaced = [], []
    for r in olydb.read_index(os.path.join(d, 'index.txt')):
        if r[0] == fn:
            continue
        if len(r) > 1 and r[1] == 'port' and os.path.exists(os.path.join(d, r[0])):
            try:
                old = json.loads(open(os.path.join(d, r[0]), encoding='utf-8').read())
            except ValueError:
                old = {}
            if old.get('id') == m['id']:                      # a new version of the same mod replaces the old entry
                replaced.append('%s %s' % (old.get('name', r[0]), old.get('version', '')))
                for ext in ('.json', '.md'):
                    pth = os.path.join(d, r[0][:-5] + ext)
                    if os.path.exists(pth):
                        os.remove(pth)
                continue
        rows.append(r)
    open(os.path.join(d, fn), 'wb').write(stored)
    open(os.path.join(d, fn[:-5] + '.md'), 'w', encoding='utf-8', newline='\n').write(olyport.page(m, fn))
    rows.append([fn, 'port', hashlib.sha1(stored).hexdigest(), str(len(stored)), author, name, description])
    olydb.write_index(os.path.join(d, 'index.txt'), rows)
    gp = os.path.join(ROOT, 'mods', 'games.txt')
    games = olydb.read_games(gp)
    games.setdefault(tid, game)
    olydb.write_games(gp, games, 'Mods and Patches')
    return 'mods/%s/%s' % (tid, fn) + (' (replaces %s)' % ', '.join(replaced) if replaced else '')


def local_fetcher(folder):
    """test/offline: a port's release files from a folder (by their file name)"""
    def f(url, dest, limit):
        src = os.path.join(folder, url.rsplit('/', 1)[-1])
        if not os.path.exists(src):
            raise olyport.Refused('%s could not be downloaded (not in %s).' % (url, folder))
        h = hashlib.sha256()
        with open(src, 'rb') as s, open(dest, 'wb') as o:
            n = 0
            for b in iter(lambda: s.read(1 << 20), b''):
                n += len(b)
                if n > limit:
                    raise olyport.Refused('The download %s is bigger than the manifest says.' % url)
                h.update(b); o.write(b)
        return n, h.hexdigest()
    return f


def add(kind, item_id, z, meta):
    tid, game, name, author, description = meta
    part = olydb.KINDS[kind]
    d = os.path.join(ROOT, part, tid)
    os.makedirs(d, exist_ok=True)
    fn = '%s-%s.zip' % (tid, item_id)
    if not re.fullmatch(r'[0-9A-F]{8}-[0-9A-Za-z]{1,20}\.zip', fn):
        raise Refused('Bad item id.')
    rows = [r for r in olydb.read_index(os.path.join(d, 'index.txt')) if r[0] != fn]
    if any(hashlib.sha1(open(os.path.join(d, r[0]), 'rb').read()).hexdigest() == hashlib.sha1(z).hexdigest()
           for r in rows if os.path.exists(os.path.join(d, r[0]))):
        raise Refused('Exactly the same upload is already in the database.')
    if kind in ('patch', 'loader'):   # a game patch is known by its name (Olympus too), and a game has one PaP Loader:
        old = [r for r in rows if r[1] == kind and (kind == 'loader' or r[5] == name)]   # a new version replaces the old entry
        rows = [r for r in rows if r not in old]
        for r in old:
            if os.path.exists(os.path.join(d, r[0])):
                os.remove(os.path.join(d, r[0]))
    open(os.path.join(d, fn), 'wb').write(z)
    rows.append([fn, kind, hashlib.sha1(z).hexdigest(), str(len(z)), author, name, description])
    olydb.write_index(os.path.join(d, 'index.txt'), rows)
    gp = os.path.join(ROOT, part, 'games.txt')
    games = olydb.read_games(gp)
    games.setdefault(tid, game)
    olydb.write_games(gp, games, 'Game saves' if part == 'saves' else 'Mods and Patches')
    return '%s/%s/%s' % (part, tid, fn)


def report(ok, kind, meta, notes, where, err=None):
    lines = ['## Olympus 360 Database checker', '']
    if ok:
        lines.append(':white_check_mark: **The upload is fine.**' + (' Added as `%s`.' % where if where else
                     ' A maintainer will look at it and add it (label **approved**).'))
        lines += ['', '| | |', '|---|---|', '| Kind | %s |' % kind, '| Title ID | %s |' % meta[0], '| Game | %s |' % meta[1],
                  '| Name | %s |' % meta[2], '| Credit | %s |' % meta[3]]
        if notes:
            lines += [''] + ['- ' + n for n in notes]
    else:
        lines.append(':x: **This upload can\'t go into the database yet:** ' + str(err))
        lines += ['', 'Fix it and edit the issue (or open a new one); the checker runs again.']
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('issue'); a.add_argument('--event', required=True); a.add_argument('--add', action='store_true')
    a.add_argument('--out', default='report.md')
    b = sub.add_parser('local')
    for k in ('kind', 'titleid', 'game', 'name'):
        b.add_argument('--' + k, required=True)
    b.add_argument('--author', default=''); b.add_argument('--description', default=''); b.add_argument('--id', default='local')
    b.add_argument('--add', action='store_true'); b.add_argument('--out', default='')
    b.add_argument('--no-download', action='store_true', help='port: don\'t fetch the data from GitHub Releases')
    b.add_argument('--download-from', metavar='DIR', help='port: take the release files from this folder')
    b.add_argument('file')
    args = ap.parse_args()
    kind, meta, notes, where = '?', ('', '', '', ''), [], ''
    try:
        if args.cmd == 'issue':
            ev = json.load(open(args.event, encoding='utf-8'))
            issue = ev['issue']
            f = form_fields(issue.get('body', ''))
            kind = KIND_OF_FORM.get(field(f, 'what are you uploading').strip().lower(), '')
            item_id = str(int(issue['number']))
            if kind == 'port':
                raw = manifest_text(field(f, 'ported mod manifest')).encode('utf-8')
                if not raw:
                    name, data = download(attachment_url(field(f, 'your file')))
                    raw = manifest_from_files(files_of(name, data))
                stored, notes, meta, pm = check_port(field(f, 'title id'), field(f, 'game'), field(f, 'name'), field(f, 'credit'), raw)
            else:
                url = attachment_url(field(f, 'your file'))
                name, data = download(url)
                author = field(f, 'credit') or issue.get('user', {}).get('login', '')
                z, notes, meta = check(kind, field(f, 'title id'), field(f, 'game'), field(f, 'name'), author,
                                       field(f, 'description'), files_of(name, data))
        else:
            data = open(args.file, 'rb').read()
            kind, item_id = args.kind, args.id
            if kind == 'port':
                raw = data if not args.file.lower().endswith('.zip') else manifest_from_files(files_of(args.file, data))
                stored, notes, meta, pm = check_port(args.titleid, args.game, args.name, args.author, raw,
                                                     local_fetcher(args.download_from) if args.download_from else None,
                                                     verify=not args.no_download)
            else:
                z, notes, meta = check(kind, args.titleid, args.game, args.name, args.author, args.description,
                                       files_of(args.file, data))
        if args.add:
            where = add_port(item_id, stored, meta, pm) if kind == 'port' else add(kind, item_id, z, meta)
        text, rc = report(True, kind, meta, notes, where), 0
    except Refused as e:
        text, rc = report(False, kind, meta, notes, where, e), 1
    if args.out:
        open(args.out, 'w', encoding='utf-8').write(text)
    print(text)
    return rc


if __name__ == '__main__':
    sys.exit(main())
