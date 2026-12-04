#!/usr/bin/env python3
"""Olympus 360 Online Database - upload checker. Created by V£XNØIR.

Checks one upload and, when asked, adds it to the database (stored zip + index.txt + games.txt).
Python 3 standard library only.

  check_upload.py issue --event EVENT.json [--add] [--out report.md]
      GitHub Actions: reads the upload form from the issue, downloads the attached file.
  check_upload.py local --kind save|cheats|files|patch --titleid ID --game NAME --name NAME
                        [--author A] [--description D] [--id ID] [--add] FILE
      the same checks on a file you have (FILE = .zip, or a .savepatch / save package)

Exit code 0 = the upload is fine (and was added with --add), 1 = refused (report says why)."""
import argparse, hashlib, json, os, re, sys, urllib.request
from urllib.parse import urlparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olydb, olypatch
from olydb import Refused

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIND_OF_FORM = {'game save': 'save', 'cheats (.savepatch)': 'cheats', 'mod files': 'files', 'game patch (patch.txt)': 'patch'}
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
        raise Refused('Choose what you are uploading: Game save, Cheats (.savepatch), Mod files or Game patch (patch.txt).')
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
    b.add_argument('file')
    args = ap.parse_args()
    kind, meta, notes, where = '?', ('', '', '', ''), [], ''
    try:
        if args.cmd == 'issue':
            ev = json.load(open(args.event, encoding='utf-8'))
            issue = ev['issue']
            f = form_fields(issue.get('body', ''))
            kind = KIND_OF_FORM.get(field(f, 'what are you uploading').strip().lower(), '')
            url = attachment_url(field(f, 'your file'))
            name, data = download(url)
            item_id = str(int(issue['number']))
            author = field(f, 'credit') or issue.get('user', {}).get('login', '')
            z, notes, meta = check(kind, field(f, 'title id'), field(f, 'game'), field(f, 'name'), author,
                                   field(f, 'description'), files_of(name, data))
        else:
            data = open(args.file, 'rb').read()
            kind, item_id = args.kind, args.id
            z, notes, meta = check(kind, args.titleid, args.game, args.name, args.author, args.description,
                                   files_of(args.file, data))
        if args.add:
            where = add(kind, item_id, z, meta)
        text, rc = report(True, kind, meta, notes, where), 0
    except Refused as e:
        text, rc = report(False, kind, meta, notes, where, e), 1
    if args.out:
        open(args.out, 'w', encoding='utf-8').write(text)
    print(text)
    return rc


if __name__ == '__main__':
    sys.exit(main())
