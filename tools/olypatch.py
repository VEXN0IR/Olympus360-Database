"""Olympus 360 game patches (patch.txt) - reference reader and engine. Created by V£XNØIR.

Olympus' own engine is src/oly_gpatch.c; this file does exactly the same in Python and is shared by the
Online Database's upload checker (tools/olypatch.py there is a copy) and Olympus' tests. Format:

    ; comment                       (lines starting with ; or #)
    olympatch=1                     first key
    name=360 GTA SA+                shown in Olympus (at most 63 characters)
    game=Grand Theft Auto: San Andreas
    titleid=545400A3
    file=default.xbe                the file in the game's folder it changes (1.1: or below it, data\\main.scm)
    original=<40 hex>               SHA-1 of the untouched file; Olympus refuses any other
    size=<decimal>                  its size
    about=<text>                    one line shown with the settings (optional)
    setting=<id>|<Label>|<value>=<Text>|<value>=<Text>...      the first value is the default
    action=usbcopy|<Label>|<folder on USB>|<folder in the game>|<file that must be in it>
    then the operations, in order (numbers in hex, offsets in the file):
    append <len>                    the file grows by len zero bytes
    move <from> <len> <to>          copies len bytes inside the file (as they are at that point)
    write <at> <hex bytes> [if <cond>]
    site <at> <original hex> <new hex> [if <cond>]   like write; the original bytes must be there
    blob <at> <name of a file in the patch's zip> [if <cond>]
    digests xbe                     redoes the SHA-1 of every section that was right in the untouched file,
                                    and of sections the patches added
    <cond> = <id>=<value> terms joined by & (all of them), alternatives joined by | (any of them)
"""
import hashlib, re, struct

MAX_SETTINGS, MAX_CHOICES, MAX_ACTIONS = 12, 8, 4
LIMIT_LEN = 64 << 20
ID = r'[a-z0-9_]{1,15}'
PLAIN = r'[A-Za-z0-9_.\- ]'


class PatchError(Exception):
    pass


def blen(s):
    return len(s.encode('utf-8'))


def path_ok(path):
    if not re.fullmatch(r'[A-Za-z0-9_.\- \\]{1,127}', path) or path[0] == '\\' or path[-1] == '\\':
        return False
    return all(seg not in ('', '.', '..') for seg in path.split('\\'))


def check_key(no, k, v):
    bad = {'name': 'name is longer than 63 bytes' if blen(v) > 63 else None,
           'game': 'game is longer than 63 bytes' if blen(v) > 63 else None,
           'about': 'about is longer than 199 bytes' if blen(v) > 199 else None,
           'file': None if blen(v) <= 47 and path_ok(v) else 'file must be a file in the game\'s folder, like default.xbe or data\\main.scm',
           'titleid': None if re.fullmatch(r'[0-9A-Fa-f]{8}', v) else 'titleid must be 8 hex digits',
           'original': None if re.fullmatch(r'[0-9A-Fa-f]{40}', v) else 'original must be the 40-digit SHA-1 of the untouched file',
           'size': None if re.fullmatch(r'[0-9]{1,10}', v) and 0 < int(v) < LIMIT_LEN else 'size must be the untouched file\'s size in bytes'}.get(k)
    if bad:
        raise PatchError('line %d: %s' % (no, bad))


def parse(text):
    """-> dict: keys, settings [(id, label, [(value, text)])], actions [[usbcopy, label, src, dst, marker]],
    ops [(lineno, words, cond)]. Raises PatchError. Same rules as Olympus' gp_parse (src/oly_gpatch.c)."""
    if isinstance(text, bytes):
        if len(text) > 0x100000:
            raise PatchError('patch.txt is bigger than 1 MB')
        if text.startswith(b'\xef\xbb\xbf'):
            text = text[3:]
        try:
            text = text.decode('utf-8')
        except UnicodeDecodeError:
            raise PatchError('patch.txt is not UTF-8 text')
    elif text.startswith('﻿'):
        text = text[1:]
    if blen(text) > 0x100000:
        raise PatchError('patch.txt is bigger than 1 MB')
    p = {'keys': {}, 'settings': [], 'actions': [], 'ops': []}
    for no, raw in enumerate(re.split(r'\r\n|\r|\n', text), 1):
        if re.search(r'[\x00-\x08\x0b-\x1f]', raw):
            raise PatchError('line %d: control characters in the line' % no)
        s = raw.strip(' \t')
        if not s or s[0] in ';#':
            continue
        m = re.match(r'^([a-z]+)=(.*)$', s)
        if m and not p['ops']:
            k, v = m.group(1), m.group(2).strip(' \t')
            if k == 'setting':
                f = v.split('|')
                if len(f) > MAX_CHOICES + 2:
                    raise PatchError('line %d: a setting needs 2 to %d different choices' % (no, MAX_CHOICES))
                if len(f) < 4 or not re.fullmatch(ID, f[0]) or not f[1].strip(' \t'):
                    raise PatchError('line %d: setting=<id>|<Label>|<value>=<Text>|<value>=<Text>...' % no)
                if any(sid == f[0] for sid, _, _ in p['settings']) or len(p['settings']) >= MAX_SETTINGS:
                    raise PatchError('line %d: setting "%s" twice, or too many settings' % (no, f[0]))
                if blen(f[1].strip(' \t')) > 47:
                    raise PatchError('line %d: setting label longer than 47 bytes' % no)
                ch = []
                for c in f[2:]:
                    if '=' not in c:
                        raise PatchError('line %d: a choice must look like value=Text' % no)
                    a, b = c.split('=', 1)
                    if not re.fullmatch(ID, a) or not b.strip(' \t'):
                        raise PatchError('line %d: bad choice "%s"' % (no, c))
                    if blen(b.strip(' \t')) > 39:
                        raise PatchError('line %d: choice text longer than 39 bytes' % no)
                    if any(a == x for x, _ in ch):
                        raise PatchError('line %d: a setting needs 2 to %d different choices' % (no, MAX_CHOICES))
                    ch.append((a, b.strip(' \t')))
                p['settings'].append((f[0], f[1].strip(' \t'), ch))
            elif k == 'action':
                f = v.split('|')
                if len(f) != 5 or f[0] != 'usbcopy' or not f[1].strip(' \t'):
                    raise PatchError('line %d: action=usbcopy|<Label>|<folder on USB>|<folder in the game>|<file in it>' % no)
                if not path_ok(f[2]) or not path_ok(f[3]):
                    raise PatchError('line %d: action folders must be relative, with \\' % no)
                if not re.fullmatch(PLAIN + '{1,47}', f[4]):
                    raise PatchError('line %d: action marker must be a plain file name' % no)
                if blen(f[1].strip(' \t')) > 63:
                    raise PatchError('line %d: action label longer than 63 bytes' % no)
                if len(p['actions']) >= MAX_ACTIONS:
                    raise PatchError('line %d: too many actions' % no)
                p['actions'].append([f[0], f[1].strip(' \t')] + f[2:])
            else:
                check_key(no, k, v)
                p['keys'][k] = v
            continue
        w = [x for x in re.split(r'[ \t]+', s) if x]
        if len(w) > 48:
            raise PatchError('line %d: line too long' % no)
        cond = None
        ids = {sid: {a for a, _ in ch} for sid, _, ch in p['settings']}
        if 'if' in w:
            i = w.index('if')
            if len(' '.join(w[i + 1:])) > 590:
                raise PatchError('line %d: condition too long' % no)
            cond = parse_cond(' '.join(w[i + 1:]), no, ids)
            w = w[:i]
        check_op(no, w, cond)
        p['ops'].append((no, w, cond))
    k = p['keys']
    if k.get('olympatch') != '1':
        raise PatchError('the first key must be olympatch=1')
    for need in ('name', 'game', 'titleid', 'file', 'original', 'size'):
        if not k.get(need):
            raise PatchError('%s= is missing' % need)
    if int(k['titleid'], 16) == 0:
        raise PatchError('titleid= is missing')
    if int(k['original'], 16) == 0:
        raise PatchError('original= is missing')
    if not p['ops']:
        raise PatchError('the patch has no operations')
    return p


def parse_cond(s, no, ids):
    alts = []
    for alt in s.split('|'):
        terms = []
        for t in alt.split('&'):
            t = t.strip(' ')
            m = re.fullmatch(r'([a-z0-9_]{1,15})=([a-z0-9_]{1,15})', t)
            if not m:
                raise PatchError('line %d: bad condition "%s"' % (no, t))
            if m.group(1) not in ids or m.group(2) not in ids[m.group(1)]:
                raise PatchError('line %d: condition uses %s, which no setting has' % (no, t))
            terms.append((m.group(1), m.group(2)))
        alts.append(terms)
    return alts


def hexnum(s, no):
    if not re.fullmatch(r'[0-9A-Fa-f]{1,8}', s):
        raise PatchError('line %d: "%s" is not a hex number' % (no, s))
    return int(s, 16)


def hexbytes(s, no):
    if not re.fullmatch(r'([0-9A-Fa-f]{2})+', s) or len(s) > 0x2000:
        raise PatchError('line %d: "%s..." is not a run of hex bytes' % (no, s[:16]))
    return bytes.fromhex(s)


def check_op(no, w, cond):
    shape = {'append': 2, 'move': 4, 'write': 3, 'site': 4, 'blob': 3, 'digests': 2}
    if not w or w[0] not in shape or len(w) != shape[w[0]]:
        raise PatchError('line %d: unknown or incomplete operation "%s"' % (no, ' '.join(w)[:40]))
    if w[0] in ('append', 'move', 'digests') and cond:
        raise PatchError('line %d: %s can\'t have a condition' % (no, w[0]))
    if w[0] == 'digests' and w[1] != 'xbe':
        raise PatchError('line %d: only "digests xbe" exists' % no)
    if w[0] in ('append', 'move', 'write', 'site', 'blob'):
        for x in w[1:2] + (w[2:4] if w[0] == 'move' else []):
            hexnum(x, no)
    if w[0] == 'write':
        hexbytes(w[2], no)
    if w[0] == 'site':
        if len(hexbytes(w[2], no)) != len(hexbytes(w[3], no)):
            raise PatchError('line %d: site original and new bytes differ in length' % no)
    if w[0] == 'blob' and not re.fullmatch(r'[A-Za-z0-9_.\-]{1,48}', w[2]):
        raise PatchError('line %d: blob name "%s" is not a plain file name' % (no, w[2]))


def blobs_used(p):
    return sorted({w[2] for _, w, _ in p['ops'] if w[0] == 'blob'})


def defaults(p):
    return {sid: ch[0][0] for sid, _, ch in p['settings']}


def holds(cond, vals):
    return cond is None or any(all(vals.get(a) == b for a, b in alt) for alt in cond)


# ---------------------------------------------------------------- XBE sections
def xbe_sections(b):
    if len(b) < 0x180 or b[:4] != b'XBEH':
        return None
    base, n, tbl = struct.unpack_from('<I', b, 0x104)[0], struct.unpack_from('<I', b, 0x11C)[0], struct.unpack_from('<I', b, 0x120)[0]
    off = tbl - base
    if n > 64 or off < 0 or off + n * 0x38 > min(len(b), 0x10000):
        return None
    out = []
    for i in range(n):
        h = off + i * 0x38
        raw, size = struct.unpack_from('<II', b, h + 0x0C)
        out.append((h, raw, size))
    return out


def xbe_digest(raw):
    return hashlib.sha1(struct.pack('<I', len(raw)) + raw).digest()


def xbe_digest_ok(b):
    """indexes of sections whose stored digest is right"""
    ok = set()
    for i, (h, raw, size) in enumerate(xbe_sections(b) or []):
        if raw + size <= len(b) and xbe_digest(b[raw:raw + size]) == b[h + 0x24:h + 0x38]:
            ok.add(i)
    return ok


def apply_ops(buf, p, vals, blobs, ok_digests, n_orig_sections):
    for no, w, cond in p['ops']:
        op = w[0]
        if op == 'append':
            n = hexnum(w[1], no)
            if len(buf) + n > LIMIT_LEN:
                raise PatchError('line %d: the file would get too big' % no)
            buf.extend(bytes(n))
            continue
        if op == 'move':
            a, n, t = hexnum(w[1], no), hexnum(w[2], no), hexnum(w[3], no)
            if a + n > len(buf) or t + n > len(buf):
                raise PatchError('line %d: move outside the file' % no)
            buf[t:t + n] = bytes(buf[a:a + n])
            continue
        if op == 'digests':
            secs = xbe_sections(buf)
            if secs is None:
                raise PatchError('line %d: not an XBE' % no)
            for i, (h, raw, size) in enumerate(secs):
                if (i in ok_digests or i >= n_orig_sections) and raw + size <= len(buf):
                    buf[h + 0x24:h + 0x38] = xbe_digest(bytes(buf[raw:raw + size]))
            continue
        if not holds(cond, vals):
            continue
        at = hexnum(w[1], no)
        if op == 'write':
            data = hexbytes(w[2], no)
        elif op == 'site':
            orig, data = hexbytes(w[2], no), hexbytes(w[3], no)
            if bytes(buf[at:at + len(orig)]) != orig:
                raise PatchError('line %d: the file doesn\'t have the expected bytes at %X (another patch or version?)' % (no, at))
        else:
            if w[2] not in blobs:
                raise PatchError('line %d: %s is missing from the patch' % (no, w[2]))
            data = blobs[w[2]]
        if at + len(data) > len(buf):
            raise PatchError('line %d: writes past the end of the file' % no)
        buf[at:at + len(data)] = data


def build(original, stack):
    """stack: [(parsed patch, values dict, blobs dict)], applied in order onto the untouched file"""
    for p, _, _ in stack:
        k = p['keys']
        if hashlib.sha1(original).hexdigest() != k['original'].lower() or len(original) != int(k['size']):
            raise PatchError('%s is for another version of %s' % (k['name'], k['file']))
    ok, secs = xbe_digest_ok(original), xbe_sections(original)
    buf = bytearray(original)
    for p, vals, blobs in stack:
        v = defaults(p)
        v.update(vals)
        apply_ops(buf, p, v, blobs, ok, len(secs) if secs else 0)
    return bytes(buf)


def lint(p, blobs):
    """checks a patch without the game file: every operation inside the file as it grows, every data file there.
    blobs = {name: bytes}. Raises PatchError; returns the file's final size."""
    for b in blobs_used(p):
        if b not in blobs:
            raise PatchError('patch.txt uses %s, which isn\'t in the zip' % b)
    n = int(p['keys']['size'])
    for no, w, _ in p['ops']:
        op = w[0]
        if op == 'append':
            n += hexnum(w[1], no)
            if n >= LIMIT_LEN:
                raise PatchError('line %d: the file would get bigger than 64 MB' % no)
        elif op == 'move':
            a, k, t = hexnum(w[1], no), hexnum(w[2], no), hexnum(w[3], no)
            if a + k > n or t + k > n:
                raise PatchError('line %d: move outside the file' % no)
        elif op in ('write', 'site', 'blob'):
            at = hexnum(w[1], no)
            k = len(hexbytes(w[2], no)) if op != 'blob' else len(blobs[w[2]])
            if at + k > n:
                raise PatchError('line %d: writes past the end of the file (%X + %X > %X)' % (no, at, k, n))
    return n
