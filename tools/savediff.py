#!/usr/bin/env python3
"""savediff - make an Olympus 360 cheat (.savepatch) from two saves of the same game. Created by V£XNØIR.

Play, save (save A), change ONE thing you can see in the game - money is easiest - and save again (save B).
Then tell savediff what the value was in A and in B:

    python3 savediff.py saveA saveB --was 1250 --now 1475 --set 999999 --name "Max money" --out cheats.savepatch

saveA / saveB: the console save packages (CON files, e.g. copied with Olympus' "Export to USB"), or the files
inside them (Olympus "Extract"). savediff
  1. finds where the value is stored (32/16/8-bit, big or little endian, or a float),
  2. finds the checksum the game uses, if any, by trying every checksum Olympus can fix (crc32, crc32big,
     elfhash, adler32, add, wadd, dwadd and their variants) and keeping only one that is right in BOTH saves,
  3. writes a .savepatch: the value at its offset (or, with --search, after a search for the bytes in front of
     it - for games whose save layout moves; those bytes can be specific to your save, so test on another save),
     plus an "autofix" line for the checksum.
Test the result on a copy of your save with Olympus (Hdd1:\\Olympus360\\Patches\\<TITLEID>.savepatch, HDD Saves >
profile > X) before you share it. Without --was/--now it just lists what changed between the two saves.
"""
import argparse, os, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import stfsread  # noqa: E402

# ---------------------------------------------------------------- the checksums Olympus' autofix knows
_T = []
for i in range(256):
    c = i << 24
    for _ in range(8):
        c = ((c << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if c & 0x80000000 else (c << 1) & 0xFFFFFFFF
    _T.append(c)


def crc32big(b):
    c = 0xFFFFFFFF
    for x in b:
        c = ((c << 8) & 0xFFFFFFFF) ^ _T[((c >> 24) ^ x) & 0xFF]
    return c ^ 0xFFFFFFFF


def elfhash(b, mask=0xF0000000):
    h = 0
    for x in b:
        h = ((h << 4) + x) & 0xFFFFFFFF
        g = h & mask
        if g:
            h ^= g >> 24
        h &= ~g & 0xFFFFFFFF
    return h


def adler32(b): return zlib.adler32(b) & 0xFFFFFFFF
def add(b): return sum(b) & 0xFFFFFFFF
def wadd(b): return sum(struct.unpack('>%dH' % (len(b) // 2), b[:len(b) // 2 * 2])) & 0xFFFFFFFF
def dwadd(b): return sum(struct.unpack('>%dI' % (len(b) // 4), b[:len(b) // 4 * 4])) & 0xFFFFFFFF


ALGOS = [('crc32', lambda b: zlib.crc32(b) & 0xFFFFFFFF), ('crc32big', crc32big), ('adler32', adler32),
         ('add', add), ('wadd', wadd), ('dwadd', dwadd), ('elfhash', elfhash), ('elfhash', lambda b: elfhash(b, 0x0F000000))]


def variants(base_fwd, base_rev):
    """{variant number: value} as Olympus numbers them: 1 little-endian, 2 inverted, 4 data reversed"""
    out = {}
    for v in range(8):
        r = base_rev if v & 4 else base_fwd
        if v & 2:
            r ^= 0xFFFFFFFF
        if v & 1:
            r = struct.unpack('<I', struct.pack('>I', r))[0]
        out[v] = r
    return out


def find_checksum(a, b, skip):
    """(algo, at, start, end, variant) right in both saves, or None. skip: offsets of the value itself"""
    n = len(a)
    if n != len(b):
        return None
    diff4 = sorted({i & ~3 for i in range(n) if a[i] != b[i] and i not in skip})
    cands = []
    for pos in diff4 + [0, 4, n - 4, n - 8]:
        if 0 <= pos <= n - 4 and pos not in [c[0] for c in cands]:
            for s, e in ((pos + 4, n), (0, pos), (0, n - 4) if pos == n - 4 else (pos + 4, n)):
                if e - s >= 8 and (pos, s, e) not in cands:
                    cands.append((pos, s, e))
    for pos, s, e in cands:
        sa, sb = struct.unpack('>I', a[pos:pos + 4])[0], struct.unpack('>I', b[pos:pos + 4])[0]
        if sa == sb:
            continue                       # a checksum over data that changed must change too
        for ai, (name, f) in enumerate(ALGOS):
            va = variants(f(a[s:e]), f(a[s:e][::-1]))
            hits = [v for v, x in va.items() if x == sa]
            if not hits:
                continue
            vb = variants(f(b[s:e]), f(b[s:e][::-1]))
            for v in hits:
                if vb[v] == sb:
                    return name, pos, s, e, v | (8 if ai == 7 else 0)
    return None


def encodings(was, now):
    """[(label, bytes in A, bytes in B, struct format)] of the ways the value could be stored"""
    out = []
    whole = float(was).is_integer() and float(now).is_integer()
    was_i, now_i = int(was), int(now)
    for fmt, lab in (('>I', '32-bit big-endian'), ('<I', '32-bit little-endian'), ('>H', '16-bit big-endian'),
                     ('<H', '16-bit little-endian'), ('B', '8-bit')):
        lim = 1 << (8 * struct.calcsize(fmt))
        if whole and 0 <= was_i < lim and 0 <= now_i < lim:
            out.append((lab, struct.pack(fmt, was_i), struct.pack(fmt, now_i), fmt))
    for fmt, lab in (('>f', 'float big-endian'), ('<f', 'float little-endian')):
        out.append((lab, struct.pack(fmt, float(was)), struct.pack(fmt, float(now)), fmt))
    return out


def find_value(a, b, was, now):
    """[(offset, label, fmt)] where the value goes from was (A) to now (B)"""
    hits = []
    for lab, ba, bb, fmt in encodings(was, now):
        i = a.find(ba)
        while i >= 0:
            if b[i:i + len(bb)] == bb:
                hits.append((i, lab, fmt))
            i = a.find(ba, i + 1)
    hits.sort(key=lambda h: (h[0], -struct.calcsize(h[2])))
    out, seen = [], set()
    for h in hits:                          # a 32-bit hit beats the 16/8-bit hits inside it
        if any(h[0] >= s and h[0] < s + struct.calcsize(f) for s, _, f in out):
            continue
        if h[0] not in seen:
            out.append(h); seen.add(h[0])
    return out


def anchor(a, b, off, size=12):
    """bytes in front of off that are the same in both saves and appear once in A, else None"""
    for k in (size, 16, 24, 8):
        if off - k < 0:
            continue
        pat = a[off - k:off]
        if b[off - k:off] == pat and a.count(pat) == 1 and len(set(pat)) > 2:
            return pat
    return None


def load(path, inner):
    d = open(path, 'rb').read()
    if d[:4] in (b'CON ', b'LIVE', b'PIRS'):
        files = stfsread.open_files(d)
        if inner:
            m = [k for k in files if k.lower() == inner.lower()]
            if not m:
                sys.exit('%s has no file "%s" (it has: %s)' % (path, inner, ', '.join(files)))
            return m[0], files[m[0]]
        big = max(files, key=lambda k: len(files[k]))
        return big, files[big]
    return inner or os.path.basename(path), d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('save_a'); ap.add_argument('save_b')
    ap.add_argument('--file', help='the file inside the package (default: the biggest)')
    ap.add_argument('--was', type=float, help='the value in save A'); ap.add_argument('--now', type=float, help='the value in save B')
    ap.add_argument('--set', type=float, help='the value the cheat writes (default: --now)')
    ap.add_argument('--name', default='My cheat'); ap.add_argument('--game', default='')
    ap.add_argument('--search', action='store_true', help='find the value by the bytes in front of it instead of its offset')
    ap.add_argument('--out', help='write the .savepatch here (default: print it)')
    a = ap.parse_args(argv)
    fa, A = load(a.save_a, a.file); fb, B = load(a.save_b, a.file or fa)
    if len(A) != len(B):
        print('note: the two files have different sizes (%d / %d): the layout moved, so expect a search-based cheat or none.' % (len(A), len(B)))
    if a.was is None or a.now is None:
        runs, i, n = [], 0, min(len(A), len(B))
        while i < n:
            if A[i] != B[i]:
                j = i
                while j < n and (A[j] != B[j] or (j + 1 < n and A[j + 1] != B[j + 1])):
                    j += 1
                runs.append((i, j)); i = j
            i += 1
        print('%s: %d changed area(s)' % (fa, len(runs)))
        for s, e in runs[:60]:
            print('  0x%06X  %s -> %s' % (s, A[s:e][:16].hex().upper(), B[s:e][:16].hex().upper()))
        return 0
    hits = find_value(A, B, a.was, a.now)
    if not hits:
        print('The value %g -> %g was not found in %s. Check the numbers, or try another value (money shown as $1,250 may be stored as 125000 cents).' % (a.was, a.now, fa))
        return 1
    print('value found at: ' + ', '.join('0x%X (%s)' % (o, l) for o, l, _ in hits))
    if len(hits) > 1:
        print('more than one place changed the same way: the cheat writes all of them (often a shown value and a real one).')
    skip = set()
    for o, _, f in hits:
        skip.update(range(o, o + struct.calcsize(f)))
    ck = find_checksum(A, B, skip) if len(A) == len(B) else None
    setv = a.set if a.set is not None else a.now
    lines = ['; %s cheat made with savediff.py (Olympus 360 Online Database tools, by V£XNØIR)' % (a.game or 'Game'),
             '; Test it on a copy of your save before you share it.', '', '[%s]' % a.name, ':' + fa]
    for o, lab, fmt in hits:
        val = struct.pack(fmt, setv if fmt[-1] == 'f' else int(setv)).hex().upper()
        an = anchor(A, B, o) if a.search else None
        if an:
            lines += ['search ' + an.hex().upper(), 'write next 0x%X:%s' % (len(an), val)]
        else:
            lines.append('write at 0x%X:%s' % (o, val))
    if ck:
        name, pos, s, e, v = ck
        n = len(A)
        def num(x): return 'eof' if x == n else 'eof-%X' % (n - x) if n - x < 0x100 else '0x%X' % x
        lines.append('autofix %s at %s range 0x%X,%s' % (name, num(pos), s, num(e)))
        print('checksum: %s at 0x%X over 0x%X..0x%X (variant %d) - right in both saves' % (name, pos, s, e, v))
    elif A != B and len(A) == len(B) and any(A[i] != B[i] for i in range(len(A)) if i not in skip):
        print('warning: other bytes changed too, but no checksum Olympus knows explains them. The game may use one Olympus '
              'can\'t fix yet (or a hash over another file), so the cheat may be refused by the game.')
    text = '\r\n'.join(lines) + '\r\n'
    if a.out:
        open(a.out, 'w', encoding='utf-8', newline='').write(text)
        print('written:', a.out)
    else:
        print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
