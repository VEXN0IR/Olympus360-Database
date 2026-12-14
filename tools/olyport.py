#!/usr/bin/env python3
"""Olympus 360 Online Database - ported mods: manifest.json rules, checks and the maker. Created by V£XNØIR.
Python 3 standard library only. Olympus 360 reads the same manifest on the console (src/oly_port.c) and
keeps the same limits; FORMAT.md ("Ported mods") describes the format.

A ported mod (a PC/PS2 mod converted for the Xbox 360, e.g. by BullyPort360) changes several files in a
game's folder. The database repository keeps only its manifest (and a page made from it); the data lives on
GitHub Releases of another repository. Each changed file is either
  delta    a VCDIFF delta against the player's own untouched file (tools/vcdiff.py) - small downloads, and no
           game data handed out
  replace  the whole file (new files, or small ones: at most 64 MiB)

  olyport.py check MANIFEST [--download DIR]    the database checker's tests (--download fetches and checks the data)
  olyport.py make --stock DIR --mod DIR --out DIR --release-url URL --id ID --version V ...   (see make --help)
"""
import fnmatch, hashlib, io, json, os, re, shutil, struct, sys, tempfile, urllib.request, zipfile
from urllib.parse import urlparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vcdiff

SCHEMA = 1
MAX_MANIFEST = 64 << 10
MAX_REPLACE = 64 << 20                 # bigger files must be deltas
MAX_FILE = (4 << 30) - 1               # FATX / FAT32 file size limit
MAX_ASSET = (2 << 30) - 1              # GitHub Releases: each asset under 2 GiB
MAX_FILES, MAX_DOWNLOADS, MAX_WARNINGS, MAX_CREDITS, MAX_CONFLICTS = 64, 16, 16, 8, 16
MAX_PARTS, MAX_ALL_PARTS = 16, 32         # a download split into release files (each under 2 GiB); parts in one manifest
MAX_PATH, MAX_NAME = 159, 42           # whole relative path; one name (FATX allows 42 characters)
ID_RE = re.compile(r'[a-z0-9][a-z0-9-]{2,23}')
DL_ID_RE = re.compile(r'[a-z0-9_-]{1,15}')
VERSION_RE = re.compile(r'[A-Za-z0-9._-]{1,15}')
SHA_RE = re.compile(r'[0-9a-f]{64}')
URL_RE = re.compile(r'https://github\.com/[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}/releases/download/[A-Za-z0-9._%+-]{1,100}/[A-Za-z0-9._%+-]{1,200}')
FETCH_HOSTS = ('github.com', 'objects.githubusercontent.com', 'release-assets.githubusercontent.com')
SAVE_RULES = {'any': 'Works with any save.',
              'outside-mission': 'Load a save made outside a mission (or start a new game).',
              'new-game': 'Start a new game - old saves may break.'}
PROGRAMS = ('.xex', '.xbe', '.exe', '.dll', '.com', '.bat', '.cmd', '.ps1', '.sh', '.scr', '.msi', '.lnk')
BAD_CHARS = set('<>:"\\|?*')
TEXT = {'game': 63, 'name': 63, 'description': 119, 'notes': 8000}
TOP_KEYS = {'olympus_port', 'id', 'version', 'titleid', 'game', 'name', 'description', 'source', 'target', 'port',
            'credits', 'links', 'save', 'warnings', 'conflicts', 'notes', 'downloads', 'files', 'root', 'requires', 'presets'}
ROOTS = {'game': 'the game\'s folder', 'paploader': 'PaP Loader\'s folder (<drive>\\PaPLoader, for GSC scripts)'}
PRESET_RE = re.compile(r'[a-z0-9][a-z0-9-]{0,23}')
MAX_PRESETS, MAX_PRESET_FILES = 8, 8
REQUIRED = ('olympus_port', 'id', 'version', 'titleid', 'game', 'name', 'source', 'port', 'credits', 'save', 'downloads', 'files')


class Refused(Exception):
    """a manifest that can't go into the database; the message is shown to the uploader"""


# ------------------------------------------------------------------ reading
def load(text):
    """JSON text -> dict; duplicate keys refused (the console would take the first)"""
    if isinstance(text, bytes):
        if len(text) > MAX_MANIFEST:
            raise Refused('The manifest is bigger than 64 KB.')
        try:
            text = text.decode('utf-8-sig')
        except UnicodeDecodeError:
            raise Refused('The manifest must be UTF-8 text.')
    if len(text.encode('utf-8')) > MAX_MANIFEST:
        raise Refused('The manifest is bigger than 64 KB.')

    def pairs(kv):
        d = {}
        for k, v in kv:
            if k in d:
                raise Refused('The key "%s" appears twice in one object.' % k)
            d[k] = v
        return d
    try:
        m = json.loads(text, object_pairs_hook=pairs, parse_constant=lambda c: (_ for _ in ()).throw(Refused('NaN/Infinity are not JSON.')))
    except Refused:
        raise
    except ValueError as e:
        raise Refused('The manifest is not valid JSON: %s.' % e)
    if not isinstance(m, dict):
        raise Refused('The manifest must be a JSON object { ... }.')
    try:
        json.dumps(m, ensure_ascii=False).encode('utf-8')
    except UnicodeEncodeError:
        raise Refused('The manifest has a \\u escape that isn\'t a character (a lone surrogate).')
    return m


def _str(o, key, limit, where, required=True, minimum=1):
    v = o.get(key)
    if v is None and not required:
        return ''
    if not isinstance(v, str):
        raise Refused('%s"%s" must be text.' % (where, key))
    if re.search(r'[\x00-\x1f\x7f]', v):
        raise Refused('%s"%s" has control characters (line breaks are not allowed).' % (where, key))
    if len(v.strip()) < minimum:
        raise Refused('%s"%s" is empty.' % (where, key))
    if len(v.encode('utf-8')) > limit:
        raise Refused('%s"%s" is longer than %d bytes.' % (where, key, limit))
    return v


def _int(o, key, lo, hi, where):
    v = o.get(key)
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise Refused('%s"%s" must be a whole number from %d to %d.' % (where, key, lo, hi))
    return v


def _obj(o, key, where, keys, required=True):
    v = o.get(key)
    if v is None and not required:
        return None
    if not isinstance(v, dict):
        raise Refused('%s"%s" must be an object { ... }.' % (where, key))
    extra = set(v) - set(keys)
    if extra:
        raise Refused('%s"%s" has unknown keys: %s.' % (where, key, ', '.join(sorted(extra))))
    return v


def _list(o, key, where, maximum, required=True, minimum=0):
    v = o.get(key)
    if v is None and not required:
        return []
    if not isinstance(v, list) or not minimum <= len(v) <= maximum:
        raise Refused('%s"%s" must be a list of %d to %d entries.' % (where, key, minimum, maximum))
    return v


def _names(o, key, where, required, minimum=0):
    v = _list(o, key, where, MAX_CREDITS, required, minimum)
    for i, s in enumerate(v):
        if not isinstance(s, str) or not s.strip() or len(s.encode('utf-8')) > 39 or re.search(r'[\x00-\x1f\x7f|]', s):
            raise Refused('%s"%s" entry %d must be a name of 1-39 bytes.' % (where, key, i + 1))
    return v


def safe_path(p):
    """a file below the game's folder: '/' separators, plain ASCII, no '..', names FATX can hold"""
    if not isinstance(p, str) or not p or len(p) > MAX_PATH or p.startswith('/') or p.endswith('/'):
        return False
    if any(not (32 <= ord(c) < 127) or c in BAD_CHARS for c in p):
        return False
    parts = p.split('/')
    return all(x and x not in ('.', '..') and len(x) <= MAX_NAME and x == x.strip() and not x.endswith('.') for x in parts)


def _hashobj(o, key, where, required=True):
    h = _obj(o, key, where, ('size', 'sha256'), required)
    if h is None:
        return None
    _int(h, 'size', 0, MAX_FILE, where + key + '.')
    s = h.get('sha256')
    if not isinstance(s, str) or not SHA_RE.fullmatch(s):
        raise Refused('%s%s.sha256 must be 64 lowercase hex digits (SHA-256).' % (where, key))
    return h


def validate(m):
    """checks a manifest (dict). Returns notes. Raises Refused with the first problem."""
    extra = set(m) - TOP_KEYS
    if extra:
        raise Refused('Unknown keys in the manifest: %s (see FORMAT.md, Ported mods).' % ', '.join(sorted(extra)))
    for k in REQUIRED:
        if k not in m:
            raise Refused('The manifest has no "%s".' % k)
    if not isinstance(m['olympus_port'], int) or isinstance(m['olympus_port'], bool) or m['olympus_port'] != SCHEMA:
        raise Refused('"olympus_port" must be %d.' % SCHEMA)
    if not isinstance(m['id'], str) or not ID_RE.fullmatch(m['id']):
        raise Refused('"id" must be 3-24 characters a-z, 0-9 and "-", starting with a letter or digit (e.g. bully-master-mod).')
    if not isinstance(m['version'], str) or not VERSION_RE.fullmatch(m['version']):
        raise Refused('"version" must be 1-15 characters A-Z, a-z, 0-9, ".", "_" or "-".')
    if not isinstance(m['titleid'], str) or not re.fullmatch(r'[0-9A-F]{8}', m['titleid']):
        raise Refused('"titleid" must be 8 uppercase hex digits, like 5454081A.')
    for k in ('game', 'name'):
        _str(m, k, TEXT[k], '')
    _str(m, 'description', TEXT['description'], '', required=False)
    if 'notes' in m:
        if not isinstance(m['notes'], str) or len(m['notes'].encode('utf-8')) > TEXT['notes'] or '\x00' in m['notes']:
            raise Refused('"notes" must be text of at most 8000 bytes (line breaks allowed).')
    src = _obj(m, 'source', '', ('platform', 'game', 'mod_version'))
    _str(src, 'platform', 31, 'source.')
    _str(src, 'game', 63, 'source.', required=False)
    _str(src, 'mod_version', 31, 'source.', required=False)
    tgt = _obj(m, 'target', '', ('platform', 'game'), required=False)
    if tgt is not None:
        _str(tgt, 'platform', 31, 'target.', required=False)
        _str(tgt, 'game', 63, 'target.', required=False)
    port = _obj(m, 'port', '', ('tool', 'version'))
    _str(port, 'tool', 31, 'port.')
    _str(port, 'version', 15, 'port.', required=False)
    cr = _obj(m, 'credits', '', ('original', 'port', 'thanks'))
    _names(cr, 'original', 'credits.', True, 1)
    _names(cr, 'port', 'credits.', True, 1)
    _names(cr, 'thanks', 'credits.', False)
    links = _obj(m, 'links', '', ('original', 'page'), required=False)
    for k, v in (links or {}).items():
        if not isinstance(v, str) or not re.fullmatch(r'https://[\x21-\x7e]{4,300}', v):
            raise Refused('links.%s must be an https:// address.' % k)
    if m['save'] not in SAVE_RULES:
        raise Refused('"save" must be one of: %s.' % ', '.join(SAVE_RULES))
    warns = _list(m, 'warnings', '', MAX_WARNINGS, required=False)
    for i, w in enumerate(warns):
        if not isinstance(w, str) or not w.strip() or len(w.encode('utf-8')) > 199 or re.search(r'[\x00-\x1f\x7f]', w):
            raise Refused('warnings entry %d must be one line of 1-199 bytes.' % (i + 1))
    confl = _list(m, 'conflicts', '', MAX_CONFLICTS, required=False)
    for c in confl:
        if not isinstance(c, str) or not ID_RE.fullmatch(c) or c == m['id']:
            raise Refused('"conflicts" lists other ported mods by their id (like bully-other-mod).')
    if 'root' in m and m['root'] not in ROOTS:
        raise Refused('"root" must be one of: %s.' % ', '.join(ROOTS))
    req = _obj(m, 'requires', '', ('title_update',), required=False)
    if req is not None and 'title_update' in req:
        _int(req, 'title_update', 1, 99, 'requires.')
    # downloads
    dls = _list(m, 'downloads', '', MAX_DOWNLOADS, minimum=1)
    seen_dl, seen_url, nparts = {}, set(), 0
    for i, d in enumerate(dls):
        w = 'downloads[%d].' % i
        if not isinstance(d, dict):
            raise Refused('%s must be an object.' % w[:-1])
        if set(d) - {'id', 'url', 'parts', 'size', 'sha256', 'type'}:
            raise Refused('%s has unknown keys: %s.' % (w[:-1], ', '.join(sorted(set(d) - {'id', 'url', 'parts', 'size', 'sha256', 'type'}))))
        if not isinstance(d.get('id'), str) or not DL_ID_RE.fullmatch(d['id']) or d['id'] in seen_dl:
            raise Refused('%sid must be a unique name of 1-15 characters a-z, 0-9, "_" or "-".' % w)
        if ('url' in d) == ('parts' in d):
            raise Refused('%s needs either "url" (one release file) or "parts" (a file split into several), not both.' % w[:-1])
        urls = [d.get('url')] if 'url' in d else []
        if 'parts' in d:
            parts = d['parts']
            if not isinstance(parts, list) or not 2 <= len(parts) <= MAX_PARTS:
                raise Refused('%sparts must be a list of 2-%d release files.' % (w, MAX_PARTS))
            nparts += len(parts)
            if nparts > MAX_ALL_PARTS:
                raise Refused('A manifest can name at most %d parts in all.' % MAX_ALL_PARTS)
            for j, q in enumerate(parts):
                wq = '%sparts[%d].' % (w, j)
                if not isinstance(q, dict) or set(q) - {'url', 'size', 'sha256'}:
                    raise Refused('%s must be an object with url, size and sha256.' % wq[:-1])
                _int(q, 'size', 1, MAX_ASSET, wq)
                if not isinstance(q.get('sha256'), str) or not SHA_RE.fullmatch(q['sha256']):
                    raise Refused('%ssha256 must be 64 lowercase hex digits.' % wq)
                urls.append(q.get('url'))
        for u in urls:
            if not isinstance(u, str) or not URL_RE.fullmatch(u):
                raise Refused('%surl must be a GitHub Releases download: https://github.com/<owner>/<repository>/releases/download/<tag>/<file>.' % w)
            if u in seen_url:
                raise Refused('%surl is listed twice.' % w)
            seen_url.add(u)
        _int(d, 'size', 1, MAX_FILE if 'parts' in d else MAX_ASSET, w)
        if 'parts' in d and sum(q['size'] for q in d['parts']) != d['size']:
            raise Refused('%sparts add up to %d bytes, size says %d.' % (w, sum(q['size'] for q in d['parts']), d['size']))
        if not isinstance(d.get('sha256'), str) or not SHA_RE.fullmatch(d['sha256']):
            raise Refused('%ssha256 must be 64 lowercase hex digits.' % w)
        if d.get('type') not in ('file', 'zip'):
            raise Refused('%stype must be "file" (the data itself) or "zip" (a zip without compression holding several).' % w)
        if 'parts' in d and d['type'] != 'file':
            raise Refused('%s: only "file" downloads can be split into parts.' % w[:-1])
        seen_dl[d['id']] = d
    # files
    files = _list(m, 'files', '', MAX_FILES, minimum=1)
    paths, used, notes, total = set(), {}, [], 0
    for i, f in enumerate(files):
        w = 'files[%d].' % i
        if not isinstance(f, dict):
            raise Refused('%s must be an object.' % w[:-1])
        if set(f) - {'path', 'mode', 'from', 'to', 'data'}:
            raise Refused('%s has unknown keys: %s.' % (w[:-1], ', '.join(sorted(set(f) - {'path', 'mode', 'from', 'to', 'data'}))))
        p = f.get('path')
        if not safe_path(p):
            raise Refused('%spath "%s" can\'t be used: a path below the game\'s folder with "/" between folders, plain ASCII, '
                          'no "..", no < > : " \\ | ? *, names of at most 42 characters.' % (w, p))
        if p.lower().endswith(PROGRAMS):
            raise Refused('%spath: ported mods may only change data files, not programs (%s).' % (w, p))
        if p.lower() in paths:
            raise Refused('%s is listed twice.' % p)
        paths.add(p.lower())
        if f.get('mode') not in ('delta', 'replace'):
            raise Refused('%smode must be "delta" or "replace".' % w)
        frm = _hashobj(f, 'from', w, required=f['mode'] == 'delta')
        to = _hashobj(f, 'to', w)
        total += to['size']
        if f['mode'] == 'replace' and to['size'] > MAX_REPLACE:
            raise Refused('%s: "replace" files can be at most 64 MiB - make %s a delta against the untouched file '
                          '(tools/olyport.py make does). The download stays small and the database never hands out a whole game file.' % (p, p))
        if frm is not None and frm['size'] == to['size'] and frm['sha256'] == to['sha256']:
            raise Refused('%s: "from" and "to" are the same file - nothing changes.' % p)
        data = _obj(f, 'data', w, ('download', 'member'))
        dl = seen_dl.get(data.get('download'))
        if dl is None:
            raise Refused('%sdata.download must name one of the downloads.' % w)
        if dl['type'] == 'zip':
            mem = data.get('member')
            if not safe_path(mem):
                raise Refused('%sdata.member must be the file\'s path inside the zip.' % w)
            key = (dl['id'], mem.lower())
        else:
            if 'member' in data:
                raise Refused('%sdata.member is only for "zip" downloads.' % w)
            key = (dl['id'], '')
            if f['mode'] == 'replace' and (dl['size'] != to['size'] or dl['sha256'] != to['sha256']):
                raise Refused('%s: a "replace" file download is the file itself, so its size and sha256 must equal "to".' % p)
        if key in used:
            raise Refused('%s and %s use the same data.' % (used[key], p))
        used[key] = p
    # presets: whole-file variants Olympus can switch between after installing (the first one is what "files" installs)
    presets = _list(m, 'presets', '', MAX_PRESETS, required=False)
    if 'presets' in m and len(presets) < 2:
        raise Refused('"presets" needs at least 2 presets (or leave it out).')
    by_path = {f['path'].lower(): f for f in files}
    pset, pids = None, set()
    for i, pr in enumerate(presets):
        w = 'presets[%d].' % i
        if not isinstance(pr, dict) or set(pr) - {'id', 'label', 'about', 'files'}:
            raise Refused('%s must be an object with id, label, about and files.' % w[:-1])
        if not isinstance(pr.get('id'), str) or not PRESET_RE.fullmatch(pr['id']) or pr['id'] in pids:
            raise Refused('%sid must be a unique name of 1-24 characters a-z, 0-9 and "-".' % w)
        pids.add(pr['id'])
        _str(pr, 'label', 47, w)
        _str(pr, 'about', 199, w, required=False)
        pf = _list(pr, 'files', w, MAX_PRESET_FILES, minimum=1)
        paths = set()
        for j, f in enumerate(pf):
            wf = '%sfiles[%d].' % (w, j)
            if not isinstance(f, dict) or set(f) - {'path', 'to', 'data'}:
                raise Refused('%s must be an object with path, to and data.' % wf[:-1])
            base = by_path.get(f.get('path', '').lower()) if isinstance(f.get('path'), str) else None
            if base is None or base['mode'] != 'replace':
                raise Refused('%spath must be one of the "replace" files (presets swap whole files).' % wf)
            if f['path'].lower() in paths:
                raise Refused('%s lists %s twice.' % (w[:-1], f['path']))
            paths.add(f['path'].lower())
            to = _hashobj(f, 'to', wf)
            if to['size'] > MAX_REPLACE:
                raise Refused('%s: preset files can be at most 64 MiB.' % f['path'])
            data = _obj(f, 'data', wf, ('download', 'member'))
            dl = seen_dl.get(data.get('download'))
            if dl is None:
                raise Refused('%sdata.download must name one of the downloads.' % wf)
            if dl['type'] == 'zip':
                if not safe_path(data.get('member')):
                    raise Refused('%sdata.member must be the file\'s path inside the zip.' % wf)
                key = (dl['id'], data['member'].lower())
            else:
                if 'member' in data:
                    raise Refused('%sdata.member is only for "zip" downloads.' % wf)
                if dl['size'] != to['size'] or dl['sha256'] != to['sha256']:
                    raise Refused('%s: a preset\'s download of type file must be the file itself.' % wf[:-1])
                key = (dl['id'], '')
            used.setdefault(key, '(preset %s)' % pr['id'])
            if i == 0 and (base['to']['size'] != to['size'] or base['to']['sha256'] != to['sha256']):
                raise Refused('The first preset is what "files" installs, so its %s must be the same as in "files".' % f['path'])
        if pset is None:
            pset = paths
        elif paths != pset:
            raise Refused('Every preset must list the same files (%s differs from the first).' % pr['id'])
    unused = [d['id'] for d in dls if not any(k[0] == d['id'] for k in used)]
    if unused:
        raise Refused('Downloads not used by any file: %s.' % ', '.join(unused))
    nd = sum(1 for f in files if f['mode'] == 'delta')
    notes.append('%d file(s): %d delta(s), %d replaced; %s in %s afterwards; %d download(s), %s.'
                 % (len(files), nd, len(files) - nd, size_text(total), ROOTS[m.get('root', 'game')], len(dls), size_text(sum(d['size'] for d in dls))))
    if presets:
        notes.append('%d presets (%s); Olympus installs "%s" and can switch between them.' % (len(presets), ', '.join(p['id'] for p in presets), presets[0]['label']))
    if req and 'title_update' in req:
        notes.append('Needs title update %d (Olympus warns when it can\'t find it).' % req['title_update'])
    return notes


def size_text(n):
    for unit, k in (('GB', 30), ('MB', 20), ('KB', 10)):
        if n >= 1 << k:
            return '%.1f %s' % (n / (1 << k), unit)
    return '%d bytes' % n


# ------------------------------------------------------------------ the data on GitHub Releases
def fetch(url, dest, limit):
    """GET url -> file dest (streamed), redirects only to GitHub's hosts. Returns (bytes, sha256 hex)."""
    class Limited(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, hdrs, newurl):
            h = urlparse(newurl).hostname or ''
            if urlparse(newurl).scheme != 'https' or not (h in FETCH_HOSTS or h.endswith('.githubusercontent.com')):
                raise Refused('The download %s redirects to %s, which isn\'t GitHub.' % (url, h))
            return super().redirect_request(req, fp, code, msg, hdrs, newurl)
    op = urllib.request.build_opener(Limited)
    req = urllib.request.Request(url, headers={'User-Agent': 'olympus360-db-checker', 'Accept': 'application/octet-stream'})
    h, n = hashlib.sha256(), 0
    try:
        with op.open(req, timeout=120) as r, open(dest, 'wb') as o:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                n += len(b)
                if n > limit:
                    raise Refused('The download %s is bigger than the manifest says.' % url)
                h.update(b)
                o.write(b)
    except Refused:
        raise
    except Exception as e:
        raise Refused('%s could not be downloaded (%s). Is the release published (not a draft) and the repository public?' % (url, e))
    return n, h.hexdigest()


def zip_members(path):
    """{name lower: (name, data offset, size)} of a zip the console can read: stored, no encryption, no zip64"""
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise Refused('%s is not a zip file.' % os.path.basename(path))
    out = {}
    with z, open(path, 'rb') as f:
        infos = z.infolist()
        if len(infos) >= 0xFFFF:
            raise Refused('The zip has too many entries.')
        for i in infos:
            if i.is_dir():
                continue
            if i.compress_type != zipfile.ZIP_STORED:
                raise Refused('%s in the zip is compressed - the console has no decompressor. Make the zip with "store" '
                              '(7-Zip: Compression level "Store"; zip -0), or use tools/olyport.py make.' % i.filename)
            if i.flag_bits & 1:
                raise Refused('The zip is password protected.')
            if i.file_size >= 0xFFFFFFFF or i.header_offset >= 0xFFFFFFFF or i.extra and b'\x01\x00' in i.extra[:2]:
                raise Refused('The zip uses zip64 (a member or the zip over 4 GB) - split it into more downloads.')
            f.seek(i.header_offset)
            lh = f.read(30)
            if lh[:4] != b'PK\x03\x04':
                raise Refused('The zip is damaged.')
            nl, el = struct.unpack('<HH', lh[26:30])
            name = i.filename.replace('\\', '/')
            out[name.lower()] = (name, i.header_offset + 30 + nl + el, i.file_size)
    return out


def _sha_range(path, off, n):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        f.seek(off)
        left = n
        while left:
            b = f.read(min(left, 1 << 20))
            if not b:
                raise Refused('A file in the zip is cut short.')
            h.update(b)
            left -= len(b)
    return h.hexdigest()


class _Window(io.RawIOBase):
    """a range of a file as a file (a member of a stored zip)"""
    def __init__(self, path, off, n):
        self.f, self.off, self.n, self.p = open(path, 'rb'), off, n, 0
    def readable(self):
        return True
    def tell(self):
        return self.p
    def read(self, k=-1):
        if k is None or k < 0:
            k = self.n - self.p
        k = min(k, self.n - self.p)
        self.f.seek(self.off + self.p)
        b = self.f.read(k)
        self.p += len(b)
        return b
    def close(self):
        self.f.close()
        super().close()


def verify_downloads(m, workdir, fetcher=fetch, limit=8 << 30):
    """downloads every asset into workdir and checks it: size and SHA-256, zips readable on the console, every
    "replace" file's own SHA-256, every delta read through (windows, instructions, the untouched file's size).
    Returns notes."""
    notes, total = [], sum(d['size'] for d in m['downloads'])
    if total > limit:
        raise Refused('The downloads add up to %s; the checker reads at most %s.' % (size_text(total), size_text(limit)))
    got = {}
    for d in m['downloads']:
        dest = os.path.join(workdir, 'dl-' + d['id'])
        if 'parts' in d:                                      # each part checked, then the whole joined file
            whole = hashlib.sha256()
            with open(dest, 'wb') as out:
                for j, q in enumerate(d['parts']):
                    pp = dest + '.%d' % j
                    n, h = fetcher(q['url'], pp, q['size'])
                    if n != q['size'] or h != q['sha256']:
                        raise Refused('%s (part %d of %s): the file on GitHub is %d bytes with SHA-256 %s, the manifest says %d bytes / %s.'
                                      % (q['url'], j + 1, d['id'], n, h, q['size'], q['sha256']))
                    with open(pp, 'rb') as src:
                        for b in iter(lambda: src.read(1 << 20), b''):
                            whole.update(b); out.write(b)
                    os.remove(pp)
            n, h, url = d['size'], whole.hexdigest(), d['parts'][0]['url'] + ' ...'
            if h != d['sha256']:
                raise Refused('Download %s: its parts join into a file with SHA-256 %s, the manifest says %s.' % (d['id'], h, d['sha256']))
            notes.append('Download %s: %d parts joined and checked (%s).' % (d['id'], len(d['parts']), size_text(d['size'])))
        else:
            n, h = fetcher(d['url'], dest, d['size'])
        if n != d['size'] or h != d['sha256']:
            raise Refused('%s: the file on GitHub is %d bytes with SHA-256 %s, the manifest says %d bytes / %s.'
                          % (d.get('url', d['id']), n, h, d['size'], d['sha256']))
        got[d['id']] = (dest, zip_members(dest) if d['type'] == 'zip' else None)
    checks = [(f, f['mode']) for f in m['files']] + [(dict(pf, mode='replace'), 'preset %s' % pr['id']) for pr in m.get('presets', []) for pf in pr['files']]
    for f, how in checks:
        dest, mem = got[f['data']['download']]
        if mem is not None:
            k = f['data']['member'].lower()
            if k not in mem:
                raise Refused('%s: the zip has no %s.' % (f['path'], f['data']['member']))
            _, off, n = mem[k]
        else:
            off, n = 0, os.path.getsize(dest)
        if f['mode'] == 'replace':
            if n != f['to']['size'] or _sha_range(dest, off, n) != f['to']['sha256']:
                raise Refused('%s%s: the file in the download isn\'t the one "to" describes (size or SHA-256).' % (f['path'], '' if how == 'replace' else ' (%s)' % how))
            notes.append('%s: %s (%s), SHA-256 checked.' % (f['path'], 'replaced' if how == 'replace' else how, size_text(n)))
        else:
            w = _Window(dest, off, n)
            try:
                r = vcdiff.scan(w, f['from']['size'])
            except vcdiff.VcdiffError as e:
                raise Refused('%s: the delta can\'t be used: %s.' % (f['path'], e))
            finally:
                w.close()
            if r['target_size'] != f['to']['size']:
                raise Refused('%s: the delta makes %d bytes, "to" says %d.' % (f['path'], r['target_size'], f['to']['size']))
            notes.append('%s: delta (%s, %d window(s)) read through; Olympus checks the result\'s SHA-256 on the console.'
                         % (f['path'], size_text(n), r['windows']))
    return notes


# ------------------------------------------------------------------ the page on GitHub
def page(m, file_name):
    cr = m['credits']
    L = ['# %s %s' % (m['name'], m['version']), '',
         '**%s** (%s) · ported mod · id `%s` · manifest [`%s`](%s)' % (m['game'], m['titleid'], m['id'], file_name, file_name), '']
    if m.get('description'):
        L += [m['description'], '']
    src = m['source']
    tgt = m.get('target') or {}
    L += ['| | |', '|---|---|',
          '| Made for | %s%s%s |' % (src['platform'], ' – ' + src['game'] if src.get('game') else '', ' (mod ' + src['mod_version'] + ')' if src.get('mod_version') else ''),
          '| Ported to | %s%s |' % (tgt.get('platform', 'Xbox 360'), ' – ' + tgt['game'] if tgt.get('game') else ' – ' + m['game']),
          '| Converted with | %s %s |' % (m['port']['tool'], m['port'].get('version', '')),
          '| Original mod by | %s |' % ', '.join(cr['original']),
          '| Port by | %s |' % ', '.join(cr['port'])]
    if cr.get('thanks'):
        L.append('| Thanks | %s |' % ', '.join(cr['thanks']))
    L += ['| Saves | %s |' % SAVE_RULES[m['save']], '']
    for k, v in (m.get('links') or {}).items():
        L.append('- %s: <%s>' % ('Original mod' if k == 'original' else 'Page', v))
    if m.get('links'):
        L.append('')
    if m.get('warnings'):
        L += ['## Before you install', ''] + ['- ' + w for w in m['warnings']] + ['']
    if m.get('conflicts'):
        L += ['Can\'t be installed together with: ' + ', '.join('`%s`' % c for c in m['conflicts']), '']
    if m.get('root', 'game') != 'game':
        L += ['Installs into %s, not the game\'s folder.' % ROOTS[m['root']], '']
    if (m.get('requires') or {}).get('title_update'):
        L += ['Needs **title update %d** of the game.' % m['requires']['title_update'], '']
    if m.get('presets'):
        L += ['## Presets', '', 'Olympus installs the first one; switch any time in Olympus (the mod\'s screen > preset).', '']
        L += ['- **%s** (`%s`)%s' % (p['label'], p['id'], ' - ' + p['about'] if p.get('about') else '') for p in m['presets']] + ['']
    L += ['## Files it changes', '', '| File | How | Size after |', '|---|---|---|']
    for f in m['files']:
        L.append('| `%s` | %s | %s |' % (f['path'], 'delta against your untouched file' if f['mode'] == 'delta' else
                                          ('replaced' if f.get('from') else 'replaced or added'), size_text(f['to']['size'])))
    L += ['', '## Downloads', '']
    for d in m['downloads']:
        if 'parts' in d:
            L.append('- %s – %s in %d parts (joined on the console), SHA-256 `%s`:' % (d['id'], size_text(d['size']), len(d['parts']), d['sha256']))
            L += ['  - [%s](%s) – %s' % (q['url'].rsplit('/', 1)[-1], q['url'], size_text(q['size'])) for q in d['parts']]
        else:
            L.append('- [%s](%s) – %s, SHA-256 `%s`' % (d['url'].rsplit('/', 1)[-1], d['url'], size_text(d['size']), d['sha256']))
    L += ['', 'Install it with **Olympus 360** (HDD Saves > a profile > A, or Online Database > Mods and Patches): it checks your '
          'files, backs up every file it changes and can put them all back.', '']
    if m.get('notes'):
        L += ['## Notes', '', '```', m['notes'].rstrip(), '```', '']
    return '\n'.join(L)


# ------------------------------------------------------------------ make: a ported mod from two folders
DEFAULT_SKIP = ['HOW TO INSTALL*.txt', 'conversion report*.txt', 'readme*', '*.md']


def _walk(root):
    out = {}
    for d, _, fs in os.walk(root):
        for f in fs:
            full = os.path.join(d, f)
            rel = os.path.relpath(full, root).replace(os.sep, '/')
            out[rel.lower()] = (rel, full)
    return out


def _stored_zip(dest, members):
    with zipfile.ZipFile(dest, 'w', zipfile.ZIP_STORED, allowZip64=False) as z:
        for name, path in members:
            zi = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_STORED
            zi.external_attr = 0o644 << 16
            with open(path, 'rb') as s, z.open(zi, 'w') as o:
                shutil.copyfileobj(s, o, 1 << 20)


def make(a):
    stock, mod = (_walk(a.stock) if a.stock else {}), (_walk(a.mod) if a.mod else {})
    presets = a.preset or []
    if not mod and not presets:
        raise Refused('Give --mod, or --preset folders.')
    pmaps = [_walk(p[3]) for p in presets]
    for k, pm in enumerate(pmaps):
        if set(pm) != set(pmaps[0]):
            raise Refused('Preset folder %s doesn\'t hold the same files as %s.' % (presets[k][3], presets[0][3]))
    for key in (pmaps[0] if pmaps else {}):
        mod[key] = pmaps[0][key]                         # the first preset is what gets installed
    os.makedirs(a.out, exist_ok=True)
    work = os.path.join(a.out, '_work')
    os.makedirs(work, exist_ok=True)
    skip = DEFAULT_SKIP + (a.skip or [])
    files, small, big, skipped = [], [], [], []
    for key in sorted(mod):
        rel, full = mod[key]
        if '/' not in rel and any(fnmatch.fnmatch(rel.lower(), s.lower()) for s in skip):
            skipped.append(rel)
            continue
        if not safe_path(rel) or rel.lower().endswith(PROGRAMS):
            raise Refused('%s can\'t be part of a ported mod (path or program).' % rel)
        to = {'size': os.path.getsize(full), 'sha256': vcdiff.sha256_file(full)}
        st = stock.get(key)
        if st:
            frm = {'size': os.path.getsize(st[1]), 'sha256': vcdiff.sha256_file(st[1])}
            if frm == to:
                skipped.append(rel + ' (same as the untouched file)')
                continue
        if st and not a.replace_small or (st and to['size'] > MAX_REPLACE):
            name = rel + '.vcdiff'
            dpath = os.path.join(work, name.replace('/', '__'))
            r = vcdiff.make_file(st[1], full, dpath, int(a.window * (1 << 20)))
            print('  delta    %-40s %s -> delta %s (%d window(s))' % (rel, size_text(to['size']), size_text(r['size']), r['windows']))
            entry = {'path': rel, 'mode': 'delta', 'from': frm, 'to': to}
        else:
            name, dpath = rel, full
            print('  replace  %-40s %s' % (rel, size_text(to['size'])))
            entry = {'path': rel, 'mode': 'replace'}
            if st:
                entry['from'] = frm
            entry['to'] = to
        (big if os.path.getsize(dpath) > a.split << 20 else small).append((entry, name, dpath))
        files.append(entry)
    if not files:
        raise Refused('Nothing differs between the two folders.')
    preset_entries = []
    for k, (pid, label, about, pdir) in enumerate(presets):
        pe = {'id': pid, 'label': label}
        if about:
            pe['about'] = about
        pe['files'] = []
        for key in sorted(pmaps[k]):
            rel, full = pmaps[k][key]
            member = 'presets/%s/%s' % (pid, rel)
            small.append((None, member, full))
            pe['files'].append({'path': rel, 'to': {'size': os.path.getsize(full), 'sha256': vcdiff.sha256_file(full)},
                                'data': {'download': 'main', 'member': member}})
        preset_entries.append(pe)
    base = a.release_url.rstrip('/') + '/'
    downloads = []
    if small:
        zname = '%s-%s.zip' % (a.id, a.version)
        zpath = os.path.join(a.out, zname)
        _stored_zip(zpath, [(n, p) for _, n, p in small])
        downloads.append({'id': 'main', 'url': base + zname, 'size': os.path.getsize(zpath), 'sha256': vcdiff.sha256_file(zpath), 'type': 'zip'})
        for e, n, _ in small:
            if e is not None:
                e['data'] = {'download': 'main', 'member': n}
    psize = int(a.part_size * (1 << 20))
    for i, (e, n, p) in enumerate(big):
        aname = n.replace('/', '.')
        did = ('f%d' % (i + 1))
        total = os.path.getsize(p)
        if total > psize:                                   # GitHub Releases: each file under 2 GiB -> numbered parts
            parts, k = [], 0
            with open(p, 'rb') as src:
                while True:
                    chunk_name = '%s.%03d' % (aname, k + 1)
                    dest = os.path.join(a.out, chunk_name)
                    left, h = psize, hashlib.sha256()
                    with open(dest, 'wb') as o:
                        while left:
                            b = src.read(min(left, 1 << 20))
                            if not b:
                                break
                            o.write(b); h.update(b); left -= len(b)
                    sz = os.path.getsize(dest)
                    if not sz:
                        os.remove(dest)
                        break
                    parts.append({'url': base + chunk_name, 'size': sz, 'sha256': h.hexdigest()})
                    k += 1
            downloads.append({'id': did, 'parts': parts, 'size': total, 'sha256': vcdiff.sha256_file(p), 'type': 'file'})
            print('  split    %-40s %s into %d release files' % (aname, size_text(total), len(parts)))
        else:
            dest = os.path.join(a.out, aname)
            if os.path.abspath(p) != os.path.abspath(dest):
                shutil.copyfile(p, dest)
            downloads.append({'id': did, 'url': base + aname, 'size': total, 'sha256': vcdiff.sha256_file(dest), 'type': 'file'})
        e['data'] = {'download': did}
    shutil.rmtree(work, ignore_errors=True)
    m = {'olympus_port': SCHEMA, 'id': a.id, 'version': a.version, 'titleid': a.titleid.upper(), 'game': a.game, 'name': a.name}
    if a.description:
        m['description'] = a.description
    m['source'] = {'platform': a.source_platform}
    if a.source_game:
        m['source']['game'] = a.source_game
    m['target'] = {'platform': 'Xbox 360', 'game': a.game}
    m['port'] = {'tool': a.tool}
    if a.tool_version:
        m['port']['version'] = a.tool_version
    m['credits'] = {'original': a.original_author, 'port': a.port_author}
    if a.original_link:
        m['links'] = {'original': a.original_link}
    m['save'] = a.save
    if a.warning:
        m['warnings'] = a.warning
    if a.notes_file:
        m['notes'] = open(a.notes_file, encoding='utf-8', errors='replace').read()[:TEXT['notes'] - 100]
    if a.root != 'game':
        m['root'] = a.root
    if a.requires_tu:
        m['requires'] = {'title_update': a.requires_tu}
    m['downloads'] = downloads
    m['files'] = files
    if preset_entries:
        m['presets'] = preset_entries
    validate(m)
    out = os.path.join(a.out, 'manifest.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(m, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('skipped: %s' % (', '.join(skipped) or 'nothing'))
    print('\n%s written. Upload these to the release (tag in --release-url):' % out)
    for d in downloads:
        for q in d.get('parts', [d]):
            print('  %s  (%s)' % (q['url'].rsplit('/', 1)[-1], size_text(q['size'])))
    print('then paste manifest.json into the upload form (kind "Ported mod (manifest.json)").')


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('check', help='check a manifest.json')
    c.add_argument('manifest'); c.add_argument('--download', metavar='DIR', help='also download and check the data (into DIR)')
    k = sub.add_parser('make', help='make deltas, a stored zip and manifest.json from an untouched game folder and a ported one')
    k.add_argument('--stock', help='untouched copy of the Xbox 360 game folder (on your PC); leave out when every file is new')
    k.add_argument('--mod', help='the ported mod: the files as they go into the game folder (or the loader folder, --root)')
    k.add_argument('--root', default='game', choices=list(ROOTS), help='where the files go: the game\'s folder (default) or paploader (<drive>\\PaPLoader)')
    k.add_argument('--requires-tu', type=int, default=0, help='title update the mod needs (Olympus warns when it can\'t find it)')
    k.add_argument('--preset', nargs=4, action='append', metavar=('ID', 'LABEL', 'ABOUT', 'DIR'),
                   help='a preset: DIR holds its variant files laid out like --mod; the first preset is installed (repeat, at least 2)')
    k.add_argument('--out', required=True, help='where the release files and manifest.json go')
    k.add_argument('--release-url', required=True, help='https://github.com/<you>/<repo>/releases/download/<tag>/')
    k.add_argument('--id', required=True); k.add_argument('--version', required=True)
    k.add_argument('--titleid', required=True); k.add_argument('--game', required=True); k.add_argument('--name', required=True)
    k.add_argument('--description', default='')
    k.add_argument('--source-platform', required=True, help='e.g. PS2 or PC'); k.add_argument('--source-game', default='')
    k.add_argument('--tool', required=True, help='e.g. BullyPort360'); k.add_argument('--tool-version', default='')
    k.add_argument('--original-author', action='append', required=True); k.add_argument('--port-author', action='append', required=True)
    k.add_argument('--original-link', default='')
    k.add_argument('--save', default='outside-mission', choices=list(SAVE_RULES))
    k.add_argument('--warning', action='append', help='one line shown before installing (repeat for more)')
    k.add_argument('--notes-file', help='text for the GitHub page (e.g. the conversion report)')
    k.add_argument('--skip', action='append', help='more top-level files of --mod to leave out (wildcards)')
    k.add_argument('--replace-small', action='store_true', help='ship changed files up to 64 MiB whole instead of as deltas')
    k.add_argument('--window', type=float, default=4, help='delta window, MB (default 4)')
    k.add_argument('--split', type=int, default=256, help='payloads over this many MB become their own download (default 256)')
    k.add_argument('--part-size', type=float, default=1900, help='downloads over this many MB are split into numbered release files (default 1900; GitHub allows under 2 GiB each)')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'check':
            m = load(open(a.manifest, 'rb').read())
            for n in validate(m):
                print(n)
            if a.download:
                os.makedirs(a.download, exist_ok=True)
                for n in verify_downloads(m, a.download):
                    print(n)
            print('OK')
        else:
            make(a)
    except Refused as e:
        print('refused: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
