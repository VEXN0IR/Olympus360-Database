"""Olympus 360 Online Database - shared code for the upload checker (Python 3 standard library only).

Created by V£XNØIR. The formats are described in FORMAT.md. Everything here must agree with Olympus'
own readers (src/oly_db.c, src/oly_zip.c, src/oly_patch.c, src/oly_stfs.c)."""
import hashlib, io, re, struct, zipfile

KINDS = {'save': 'saves', 'cheats': 'mods', 'files': 'mods', 'patch': 'mods'}     # kind -> part of the database
PROGRAMS = ('.xex', '.xbe', '.exe', '.dll', '.com', '.bat', '.cmd', '.ps1', '.sh', '.scr', '.msi', '.lnk')
MAX_UPLOAD = 30 << 20          # zip as uploaded
MAX_FILES = 200
MAX_TOTAL = 64 << 20           # unpacked
MAX_PATCH = 64 << 10
FIELD_MAX = {'game': 63, 'name': 63, 'author': 39, 'description': 119}


class Refused(Exception):
    """An upload that can't go into the database; the message is shown to the uploader."""


# ------------------------------------------------------------------ text fields
def clean(s, limit):
    s = re.sub(r'[\x00-\x1f|\x7f]+', ' ', s or '').strip()
    s = re.sub(r' {2,}', ' ', s)
    if len(s) > limit:
        s = s[:limit - 1].rstrip() + '…'
    return s


def title_id(s):
    s = (s or '').strip().upper()
    if s.startswith('0X'):
        s = s[2:]
    if not re.fullmatch(r'[0-9A-F]{8}', s):
        raise Refused('The title ID must be 8 hex digits, like 5454081A (Olympus shows it in the save details).')
    return s


def safe_name(n):
    """a path that can be written below a folder on the console (same rules as zip_safe_name)"""
    return bool(n) and len(n) < 128 and not n.startswith(('/', '\\')) and '\\' not in n and ':' not in n \
        and '..' not in n.split('/') and all(32 <= ord(c) < 127 for c in n)


def is_program(n):
    return n.lower().endswith(PROGRAMS)


# ------------------------------------------------------------------ manifest (olympus.txt)
def manifest(kind, tid, game, name, author, description, file=''):
    lines = ['olympus=1', 'kind=' + kind, 'titleid=' + tid, 'game=' + game]
    if file:
        lines.append('file=' + file)
    lines += ['name=' + name, 'author=' + author]
    if description:
        lines.append('description=' + description)
    lines.append('made=Olympus 360 Database')
    return ('\r\n'.join(lines) + '\r\n').encode('utf-8')


def read_manifest(b):
    m = {}
    for line in b.decode('utf-8', 'replace').splitlines():
        line = line.strip().lstrip('﻿')
        if not line or line[0] in '#;' or '=' not in line:
            continue
        k, v = line.split('=', 1)
        m[k.strip().lower()] = v.strip()
    return m


# ------------------------------------------------------------------ zips
def unpack(data):
    """files of an uploaded zip (any compression); folders dropped"""
    if len(data) > MAX_UPLOAD:
        raise Refused('The file is bigger than %d MB.' % (MAX_UPLOAD >> 20))
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise Refused('That is not a zip file.')
    out, total = [], 0
    infos = [i for i in z.infolist() if not i.is_dir()]
    if len(infos) > MAX_FILES:
        raise Refused('Too many files in the zip (at most %d).' % MAX_FILES)
    for i in infos:
        if i.flag_bits & 1:
            raise Refused('The zip is password protected.')
        total += i.file_size
        if total > MAX_TOTAL:
            raise Refused('The zip unpacks to more than %d MB.' % (MAX_TOTAL >> 20))
        name = i.filename.replace('\\', '/')
        if name.startswith('__MACOSX/') or name.split('/')[-1] in ('.DS_Store', 'Thumbs.db', 'desktop.ini'):
            continue
        try:
            b = z.read(i)
        except Exception as e:
            raise Refused('A file in the zip could not be read (%s).' % e)
        out.append((name, b))
    return out


def stored_zip(files):
    """the zip the database keeps: stored (no compression), fixed dates, no extras - what Olympus reads"""
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, 'w', zipfile.ZIP_STORED) as z:
        for name, b in files:
            zi = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_STORED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, b)
    return bio.getvalue()


# ------------------------------------------------------------------ Xbox 360 save packages (STFS)
STFS_MAGIC = (b'CON ', b'LIVE', b'PIRS')


def stfs_info(b):
    if len(b) < 0xB000 or b[:4] not in STFS_MAGIC:
        return None
    hs = struct.unpack_from('>I', b, 0x340)[0]
    if hs < 0x971A or ((hs + 0xFFF) & ~0xFFF) >= len(b):     # same limits as oly_stfs.c
        return None
    name = b[0x411:0x411 + 0x80].decode('utf-16-be', 'replace').split('\0')[0]
    return {'magic': b[:4].decode(), 'header_size': hs, 'content_type': struct.unpack_from('>I', b, 0x344)[0],
            'title_id': '%08X' % struct.unpack_from('>I', b, 0x360)[0], 'display_name': name}


def header_hash_ends(b):
    hs = struct.unpack_from('>I', b, 0x340)[0]
    return [(hs + 0xFFF) & ~0xFFF, hs]


def header_hash_variant(b):
    """which header-hash range this package uses (Olympus' calibration: aligned end or header size)"""
    for end in header_hash_ends(b):
        if end <= len(b) and hashlib.sha1(b[0x344:end]).digest() == b[0x32C:0x340]:
            return end
    return None


def scrub(b):
    """removes who made the save: console certificate and signature, console ID, profile ID and device
    ID are zeroed and the header hash is redone. Olympus sets this console's / the chosen profile's IDs
    and signs the save again when it installs it, so nothing is lost."""
    end = header_hash_variant(b)
    if end is None:
        raise Refused('The save package is damaged (its header hash is wrong). Export it again with Olympus.')
    b = bytearray(b)
    if b[:4] == b'CON ':
        b[0x004:0x22C] = bytes(0x228)          # console certificate + package signature
    b[0x36C:0x371] = bytes(5)                  # console ID
    b[0x371:0x379] = bytes(8)                  # profile ID (XUID)
    b[0x3FD:0x411] = bytes(20)                 # device ID
    b[0x32C:0x340] = hashlib.sha1(bytes(b[0x344:end])).digest()
    return bytes(b)


# ------------------------------------------------------------------ .savepatch
_CMD = re.compile(r'(?i)^(write (at|next) |search |set pointer:|set range:|set \[hash\]:|autofix )')


def lint_savepatch(b):
    """[names] of a .savepatch, or Refused with the line that's wrong"""
    if len(b) > MAX_PATCH:
        raise Refused('The .savepatch file is bigger than 64 KB.')
    try:
        t = b.decode('utf-8')
    except UnicodeDecodeError:
        t = b.decode('latin-1')
    names, cur_has_body = [], False
    for no, line in enumerate(t.splitlines(), 1):
        s = line.strip().lstrip('﻿')
        if not s or s[0] in ';#':
            continue
        if s[0] == '[':
            if not s.endswith(']') or len(s) < 3:
                raise Refused('Line %d: a patch name must look like [Max money].' % no)
            if names and not cur_has_body:
                raise Refused('Line %d: the patch [%s] above has no lines.' % (no, names[-1]))
            names.append(s[1:-1].strip()); cur_has_body = False
            continue
        if not names:
            raise Refused('Line %d: put a [Patch name] line first.' % no)
        if s[0] == ':':
            if len(s) < 2:
                raise Refused('Line %d: ":" needs the file name inside the save.' % no)
            continue
        if not _CMD.match(s):
            raise Refused('Line %d: "%s" is not a .savepatch command (see FORMAT.md).' % (no, s[:60]))
        cur_has_body = True
    if not names:
        raise Refused('The .savepatch file has no [patches].')
    if not cur_has_body:
        raise Refused('The patch [%s] has no lines.' % names[-1])
    return names


# ------------------------------------------------------------------ the database files
def read_games(path):
    games = {}
    try:
        for line in open(path, encoding='utf-8-sig'):
            line = line.strip()
            if line and line[0] not in '#;' and '=' in line:
                k, v = line.split('=', 1)
                games[k.strip().upper()] = v.strip()
    except FileNotFoundError:
        pass
    return games


def write_games(path, games, part):
    head = '# Olympus 360 Online Database - %s. One game per line: TITLEID=Game name (see FORMAT.md)\n' % part
    rows = sorted(games.items(), key=lambda kv: (kv[1].lower(), kv[0]))
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(head + ''.join('%s=%s\n' % kv for kv in rows))


def read_index(path):
    rows = []
    try:
        for line in open(path, encoding='utf-8-sig'):
            line = line.rstrip('\r\n')
            if line.strip() and line.lstrip()[0] not in '#;':
                rows.append(line.split('|', 6))
    except FileNotFoundError:
        pass
    return rows


INDEX_HEAD = '# file|kind|sha1|bytes|author|name|description (see FORMAT.md)\n'


def write_index(path, rows):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(INDEX_HEAD + ''.join('|'.join(r) + '\n' for r in rows))
