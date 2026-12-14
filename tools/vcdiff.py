#!/usr/bin/env python3
"""VCDIFF (RFC 3284) for the Olympus 360 Online Database - written from the RFC. Created by V£XNØIR.
Python 3 standard library only.

Olympus 360 applies these on the console (src/oly_vcdiff.c, same rules). The console has no decompressor,
so a delta must use the RFC's plain form: no secondary compression, the default code table.
xdelta3 makes those with  `xdelta3 -e -S none -s <untouched file> <modded file> <out.vcdiff>`
(its per-window Adler-32 extension is understood). Or use this tool:

  vcdiff.py make  <untouched file> <modded file> <out.vcdiff>   [--window MB] [--block N]
  vcdiff.py apply <untouched file> <delta> <out file>
  vcdiff.py info  <delta>                                       windows, sizes, what the console needs

Limits Olympus keeps (checked here too): a window's target at most 16 MiB, its delta at most 24 MiB.
"""
import hashlib, io, mmap, os, re, struct, sys, zlib

MAGIC = b'\xd6\xc3\xc4\x00'
MAX_TARGET_WINDOW = 16 << 20         # console buffer for one window's target
MAX_WINDOW_DELTA = 24 << 20          # console buffer for one window's sections
VCD_SOURCE, VCD_TARGET, VCD_ADLER32 = 0x01, 0x02, 0x04
NOOP, ADD, RUN, COPY = 0, 1, 2, 3
S_NEAR, S_SAME = 4, 3


class VcdiffError(Exception):
    pass


# ------------------------------------------------------------------ the default code table (RFC 3284 5.6)
def _table():
    t = [((RUN, 0, 0), (NOOP, 0, 0))]
    t += [((ADD, s, 0), (NOOP, 0, 0)) for s in range(0, 18)]
    for mode in range(9):
        t += [((COPY, s, mode), (NOOP, 0, 0)) for s in [0] + list(range(4, 19))]
    for mode in range(6):
        for a in range(1, 5):
            for c in range(4, 7):
                t.append(((ADD, a, 0), (COPY, c, mode)))
    for mode in range(6, 9):
        for a in range(1, 5):
            t.append(((ADD, a, 0), (COPY, 4, mode)))
    for mode in range(9):
        t.append(((COPY, 4, mode), (ADD, 1, 0)))
    assert len(t) == 256
    return t


TABLE = _table()


def put_varint(v):
    if v < 0:
        raise ValueError(v)
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.append(0x80 | (v & 0x7F))
        v >>= 7
    return bytes(reversed(out))


class _Buf:
    """a section being read"""
    __slots__ = ('b', 'p', 'name')

    def __init__(self, b, name):
        self.b, self.p, self.name = b, 0, name

    def byte(self):
        if self.p >= len(self.b):
            raise VcdiffError('the %s section ends too early' % self.name)
        v = self.b[self.p]
        self.p += 1
        return v

    def varint(self):
        v = 0
        for _ in range(10):
            c = self.byte()
            v = (v << 7) | (c & 0x7F)
            if not c & 0x80:
                return v
        raise VcdiffError('a number in the %s section is too long' % self.name)

    def take(self, n):
        if self.p + n > len(self.b):
            raise VcdiffError('the %s section ends too early' % self.name)
        v = self.b[self.p:self.p + n]
        self.p += n
        return v

    def done(self):
        return self.p >= len(self.b)


def _read_varint(f):
    v = 0
    for _ in range(10):
        c = f.read(1)
        if not c:
            raise VcdiffError('the delta ends in the middle of a number')
        c = c[0]
        v = (v << 7) | (c & 0x7F)
        if not c & 0x80:
            return v
    raise VcdiffError('a number in the delta is too long')


def _byte(f):
    c = f.read(1)
    if not c:
        raise VcdiffError('the delta ends too early')
    return c[0]


def read_header(f):
    """checks the file header; returns notes (list). Raises VcdiffError for what Olympus can't use."""
    if f.read(4) != MAGIC:
        raise VcdiffError('not a VCDIFF file (it must start with D6 C3 C4 00)')
    ind = _byte(f)
    if ind & ~0x07:
        raise VcdiffError('unknown header bits %02X' % ind)
    if ind & 0x01:
        raise VcdiffError('it uses secondary compression - make it again with xdelta3 -S none (the console has no decompressor)')
    if ind & 0x02:
        raise VcdiffError('it uses its own code table - only the RFC 3284 default table is supported')
    notes = []
    if ind & 0x04:
        n = _read_varint(f)
        if n > 1 << 16:
            raise VcdiffError('the application header is too long')
        app = f.read(n)
        if len(app) != n:
            raise VcdiffError('the delta ends in its application header')
        notes.append('application header %r' % app[:60])
    return notes


def read_window(f, max_target=MAX_TARGET_WINDOW, max_delta=MAX_WINDOW_DELTA):
    """next window or None at the end: dict(ind, seg_len, seg_pos, target_len, adler, data, inst, addr)"""
    c = f.read(1)
    if not c:
        return None
    ind = c[0]
    if ind & ~0x07:
        raise VcdiffError('unknown window bits %02X' % ind)
    if (ind & 3) == 3:
        raise VcdiffError('a window uses both source and target data')
    seg_len = seg_pos = 0
    if ind & 3:
        seg_len = _read_varint(f)
        seg_pos = _read_varint(f)
    dlen = _read_varint(f)
    if dlen > max_delta:
        raise VcdiffError('a window\'s delta is %d bytes; Olympus allows at most %d (use a smaller window, e.g. xdelta3 -W 8388608)' % (dlen, max_delta))
    body = f.read(dlen)
    if len(body) != dlen:
        raise VcdiffError('the delta ends in the middle of a window')
    b = _Buf(body, 'window')
    tlen = b.varint()
    if tlen > max_target:
        raise VcdiffError('a window makes %d bytes; Olympus allows at most %d per window (xdelta3 -W 16777216 or smaller)' % (tlen, max_target))
    if b.byte() != 0:
        raise VcdiffError('a window\'s sections are compressed - make it again with xdelta3 -S none')
    dl, il, al = b.varint(), b.varint(), b.varint()
    adler = None
    if ind & VCD_ADLER32:
        adler = struct.unpack('>I', b.take(4))[0]
    data, inst, addr = b.take(dl), b.take(il), b.take(al)
    if not b.done():
        raise VcdiffError('a window\'s length doesn\'t match its sections')
    return dict(ind=ind, seg_len=seg_len, seg_pos=seg_pos, target_len=tlen, adler=adler, data=data, inst=inst, addr=addr)


def _instructions(w, target_before):
    """decodes a window's instructions: yields (type, size, addr or data); checks every address and length"""
    data, inst, addr = _Buf(w['data'], 'data'), _Buf(w['inst'], 'instructions'), _Buf(w['addr'], 'addresses')
    S = w['seg_len']
    if w['ind'] & VCD_TARGET and w['seg_pos'] + S > target_before:
        raise VcdiffError('a window copies from target data that isn\'t written yet')
    near, nxt, same = [0] * S_NEAR, 0, [0] * (S_SAME * 256)
    t = 0
    while not inst.done():
        code = inst.byte()
        for typ, size, mode in TABLE[code]:
            if typ == NOOP:
                continue
            if size == 0:
                size = inst.varint()
            if t + size > w['target_len']:
                raise VcdiffError('a window makes more than its declared size')
            if typ == ADD:
                yield ADD, size, data.take(size)
            elif typ == RUN:
                yield RUN, size, data.take(1)
            else:
                here = S + t
                if mode == 0:
                    a = addr.varint()
                elif mode == 1:
                    a = here - addr.varint()
                elif mode < 2 + S_NEAR:
                    a = near[mode - 2] + addr.varint()
                else:
                    a = same[(mode - 2 - S_NEAR) * 256 + addr.byte()]
                near[nxt] = a
                nxt = (nxt + 1) % S_NEAR
                same[a % (S_SAME * 256)] = a
                if a < 0 or a >= here:
                    raise VcdiffError('a copy address is out of range')
                if a < S < a + size:
                    raise VcdiffError('a copy runs from the source segment into the target (RFC 3284 forbids it)')
                yield COPY, size, a
            t += size
    if t != w['target_len']:
        raise VcdiffError('a window makes %d bytes, not the %d it declares' % (t, w['target_len']))
    if not data.done() or not addr.done():
        raise VcdiffError('a window has unused data or addresses')


def scan(f, source_size=None, max_target=MAX_TARGET_WINDOW, max_delta=MAX_WINDOW_DELTA):
    """reads a whole delta without the source: every window and instruction checked.
    Returns dict(windows, target_size, max_window_target, max_window_delta, source_end, notes)."""
    notes = read_header(f)
    total, nw, mt, md, src_end = 0, 0, 0, 0, 0
    while True:
        pos = f.tell() if hasattr(f, 'tell') else 0
        w = read_window(f, max_target, max_delta)
        if w is None:
            break
        nw += 1
        md = max(md, (f.tell() - pos) if hasattr(f, 'tell') else len(w['data']) + len(w['inst']) + len(w['addr']))
        mt = max(mt, w['target_len'])
        if w['ind'] & VCD_SOURCE:
            src_end = max(src_end, w['seg_pos'] + w['seg_len'])
            if source_size is not None and w['seg_pos'] + w['seg_len'] > source_size:
                raise VcdiffError('a window reads past the end of the untouched file (%d bytes)' % source_size)
        for _ in _instructions(w, total):
            pass
        total += w['target_len']
    if not nw:
        raise VcdiffError('the delta has no windows')
    return dict(windows=nw, target_size=total, max_window_target=mt, max_window_delta=md, source_end=src_end, notes=notes)


def apply(src, f, out):
    """src: file object of the untouched file (seekable) or None; f: the delta; out: writable+readable file.
    Returns (bytes written, sha256 hex)."""
    read_header(f)
    h = hashlib.sha256()
    total = 0
    while True:
        w = read_window(f)
        if w is None:
            break
        S, pos = w['seg_len'], w['seg_pos']
        seg = b''
        if w['ind'] & VCD_SOURCE:
            if src is None:
                raise VcdiffError('this delta needs the untouched file')
            src.seek(pos)
            seg = src.read(S)
            if len(seg) != S:
                raise VcdiffError('the untouched file is too short for this delta')
        elif w['ind'] & VCD_TARGET:
            out.flush()
            out.seek(pos)
            seg = out.read(S)
            out.seek(total)
        tw = bytearray()
        for typ, size, v in _instructions(w, total):
            if typ == ADD:
                tw += v
            elif typ == RUN:
                tw += v * size
            else:
                a = v
                if a + size <= S:
                    tw += seg[a:a + size]
                    continue
                a -= S
                if a + size <= len(tw):
                    tw += tw[a:a + size]
                else:                                      # overlapping: repeats what was just written
                    for i in range(size):
                        tw.append(tw[a + i])
        if w['adler'] is not None and zlib.adler32(bytes(tw)) != w['adler']:
            raise VcdiffError('a window\'s Adler-32 doesn\'t match (wrong untouched file?)')
        out.seek(total)
        out.write(tw)
        h.update(tw)
        total += len(tw)
    return total, h.hexdigest()


# ------------------------------------------------------------------ encoder
def _common_prefix(a, ai, b, bi, limit):
    """length of the equal run a[ai:] / b[bi:], at most limit (chunked, then halved)"""
    n = 0
    step = 1 << 16
    while n < limit:
        k = min(step, limit - n)
        if a[ai + n:ai + n + k] == b[bi + n:bi + n + k]:
            n += k
            continue
        if k == 1:
            break
        step = max(1, k // 2)
    return n


def match(src, tgt, block=None):
    """[(COPY, src_off, len) | (ADD, tgt_off, len)] covering tgt in order"""
    ns, nt = len(src), len(tgt)
    big = nt > (64 << 20)
    B = block or (2048 if big else 32)
    step_miss = B if big else 1
    ops = []
    if ns >= B:
        index = {}
        for i in range(0, ns - B + 1, B):
            index.setdefault(hash(src[i:i + B]), i)
    else:
        index = {}
    pos = add_start = 0
    while pos + B <= nt:
        blk = tgt[pos:pos + B]
        s = index.get(hash(blk))
        if s is not None and src[s:s + B] == blk:
            back = 0
            while pos - back > add_start and s - back > 0 and src[s - back - 1] == tgt[pos - back - 1]:
                back += 1
            fwd = B + _common_prefix(tgt, pos + B, src, s + B, min(nt - pos - B, ns - s - B))
            if pos - back > add_start:
                ops.append((ADD, add_start, pos - back - add_start))
            ops.append((COPY, s - back, back + fwd))
            pos += fwd
            add_start = pos
        else:
            pos += step_miss
    if add_start < nt:
        ops.append((ADD, add_start, nt - add_start))
    return ops


_RUNS = re.compile(rb'(.)\1{23,}', re.S)


def _emit_add(tgt, off, n, data, inst):
    """ADD (and RUN for long runs of one byte, like sector padding)"""
    chunk = tgt[off:off + n]
    p = 0
    for m in _RUNS.finditer(chunk):
        if m.start() > p:
            _add(chunk[p:m.start()], data, inst)
        inst.append(0)                                    # RUN, size follows
        inst += put_varint(m.end() - m.start())
        data += chunk[m.start():m.start() + 1]
        p = m.end()
    if p < len(chunk):
        _add(chunk[p:], data, inst)


def _add(b, data, inst):
    n = len(b)
    if 1 <= n <= 17:
        inst.append(1 + n)
    else:
        inst.append(1)
        inst += put_varint(n)
    data += b


def encode(src, tgt, out, window=4 << 20, block=None):
    """src, tgt: bytes-like; out: writable binary file. Plain RFC 3284 (no secondary compression, default table,
    VCD_SELF addresses). Returns dict(windows, size)."""
    ops = match(src, tgt, block)
    out.write(MAGIC + b'\x00')
    nt, written, nw = len(tgt), 4 + 1, 0
    # split the ops at window boundaries
    wins, cur, cur_t = [], [], 0
    for typ, a, n in ops:
        while n:
            room = window - cur_t
            k = min(n, room)
            cur.append((typ, a, k))
            cur_t += k
            a += k
            n -= k
            if cur_t == window:
                wins.append(cur)
                cur, cur_t = [], 0
    if cur or not wins:
        wins.append(cur)
    for w in wins:
        copies = [(a, n) for t, a, n in w if t == COPY]
        seg_pos = min(a for a, n in copies) if copies else 0
        seg_end = max(a + n for a, n in copies) if copies else 0
        data, inst, addr = bytearray(), bytearray(), bytearray()
        tlen = 0
        for typ, a, n in w:
            if typ == ADD:
                _emit_add(tgt, a, n, data, inst)
            else:
                if 4 <= n <= 18:
                    inst.append(19 + n - 3)
                else:
                    inst.append(19)
                    inst += put_varint(n)
                addr += put_varint(a - seg_pos)
            tlen += n
        body = put_varint(tlen) + b'\x00' + put_varint(len(data)) + put_varint(len(inst)) + put_varint(len(addr)) + data + inst + addr
        head = bytes([VCD_SOURCE]) + put_varint(seg_end - seg_pos) + put_varint(seg_pos) if copies else b'\x00'
        out.write(head + put_varint(len(body)) + body)
        written += len(head) + len(put_varint(len(body))) + len(body)
        nw += 1
    return dict(windows=nw, size=written)


# ------------------------------------------------------------------ test encoder: every code, mode and window kind
def encode_test(src, tgt, seed=1, window=1 << 16, adler=True):
    """for decoder tests only: a valid but deliberately varied delta - all 256 codes where they fit, the HERE,
    NEAR and SAME address modes, RUN, overlapping copies inside the target, VCD_TARGET windows, Adler-32."""
    import random
    rnd = random.Random(seed)
    out = bytearray(MAGIC + bytes([0x04]) + put_varint(5) + b'test!')          # with an application header
    pos, nt = 0, len(tgt)
    code_of = {}
    for i, e in enumerate(TABLE):
        code_of.setdefault(e, i)
    while pos < nt or (pos == 0 and nt == 0):
        wlen = min(nt - pos, rnd.randint(1, window))
        T = tgt[pos:pos + wlen]
        kind = rnd.random()
        if pos and kind < 0.3:                                                    # copy from earlier target output
            seg_pos = rnd.randint(0, pos - 1)
            seg_len = rnd.randint(1, pos - seg_pos)
            S, ind = tgt[seg_pos:seg_pos + seg_len], VCD_TARGET
        elif src and kind < 0.85:
            seg_pos = rnd.randint(0, len(src) - 1)
            seg_len = rnd.randint(1, len(src) - seg_pos)
            if kind < 0.6:
                seg_pos, seg_len = 0, len(src)
            S, ind = src[seg_pos:seg_pos + seg_len], VCD_SOURCE
        else:
            S, ind, seg_pos, seg_len = b'', 0, 0, 0
        ops = match(S, T, 8) if S else []
        if not ops:
            ops = [(ADD, 0, len(T))] if T else []
        # inside the window: earlier target bytes (overlap allowed) for parts of ADDs
        fine = []
        for typ, a, n in ops:
            if typ == COPY:
                fine.append((COPY, a, n))
                continue
            i, end = a, a + n
            while i < end:
                j = T.rfind(T[i:i + 6], max(0, i - 4000), i + 5) if end - i >= 6 else -1
                if 0 <= j < i:
                    k = 0
                    while i + k < end and T[j + k] == T[i + k]:
                        k += 1
                    if k >= 4:
                        fine.append((COPY, len(S) + j, k))
                        i += k
                        continue
                fine.append((ADD, i, 1))
                i += 1
        # merge single ADD bytes, then cut into pieces that suit the double codes
        ops2 = []
        for o in fine:
            if ops2 and o[0] == ADD and ops2[-1][0] == ADD and ops2[-1][1] + ops2[-1][2] == o[1]:
                ops2[-1] = (ADD, ops2[-1][1], ops2[-1][2] + 1)
            else:
                ops2.append(o)
        pieces = []
        for typ, a, n in ops2:
            while n:
                k = n if rnd.random() < 0.4 else min(n, rnd.choice([1, 2, 3, 4, 5, 6, 17, 18, 19, 40]))
                if typ == COPY and k < 4 and n >= 4:
                    k = 4
                if typ == COPY and n - k and n - k < 4:
                    k = n
                pieces.append((typ, a, k))
                a += k
                n -= k
        data, inst, addr = bytearray(), bytearray(), bytearray()
        near, nxt, same = [0] * S_NEAR, 0, [0] * (S_SAME * 256)
        t = 0

        def enc_addr(a, here):
            nonlocal nxt
            opts = [(0, put_varint(a)), (1, put_varint(here - a))]
            opts += [(2 + i, put_varint(a - near[i])) for i in range(S_NEAR) if a >= near[i]]
            if same[a % 768] == a:
                opts.append((6 + (a % 768) // 256, bytes([(a % 768) % 256])))
            mode, b = rnd.choice(opts)
            near[nxt] = a
            nxt = (nxt + 1) % S_NEAR
            same[a % 768] = a
            return mode, b
        i = 0
        while i < len(pieces):
            typ, a, n = pieces[i]
            nxt_p = pieces[i + 1] if i + 1 < len(pieces) else None
            if typ == ADD:
                chunk = T[a:a + n]
                if n >= 3 and chunk == chunk[:1] * n and rnd.random() < 0.7:     # RUN
                    inst.append(0); inst += put_varint(n); data += chunk[:1]; t += n; i += 1
                    continue
                if 1 <= n <= 4 and nxt_p and nxt_p[0] == COPY and nxt_p[2] in (4, 5, 6) and rnd.random() < 0.8:
                    data += chunk
                    mode, b = enc_addr(nxt_p[1], len(S) + t + n)
                    c = (ADD, n, 0), (COPY, nxt_p[2], mode)
                    if c in code_of:
                        inst.append(code_of[c])
                    else:                                                 # SAME modes only pair with copy size 4
                        inst.append(1 + n)
                        inst.append(code_of[((COPY, nxt_p[2], mode), (NOOP, 0, 0))])
                    addr += b; t += n + nxt_p[2]; i += 2
                    continue
                data += chunk
                if 1 <= n <= 17 and rnd.random() < 0.8:
                    inst.append(1 + n)
                else:
                    inst.append(1); inst += put_varint(n)
                t += n; i += 1
                continue
            mode, b = enc_addr(a, len(S) + t)
            if n == 4 and nxt_p and nxt_p[0] == ADD and nxt_p[2] == 1 and rnd.random() < 0.8:
                inst.append(code_of[((COPY, 4, mode), (ADD, 1, 0))]); addr += b
                data += T[nxt_p[1]:nxt_p[1] + 1]; t += 5; i += 2
                continue
            single = ((COPY, n, mode), (NOOP, 0, 0))
            if single in code_of and rnd.random() < 0.8:
                inst.append(code_of[single])
            else:
                inst.append(code_of[((COPY, 0, mode), (NOOP, 0, 0))]); inst += put_varint(n)
            addr += b; t += n; i += 1
        assert t == len(T), (t, len(T))
        ck = struct.pack('>I', zlib.adler32(bytes(T))) if adler else b''
        body = put_varint(len(T)) + b'\x00' + put_varint(len(data)) + put_varint(len(inst)) + put_varint(len(addr)) + ck + data + inst + addr
        wi = ind | (VCD_ADLER32 if adler else 0)
        out += bytes([wi]) + (put_varint(seg_len) + put_varint(seg_pos) if ind else b'') + put_varint(len(body)) + body
        pos += wlen
        if nt == 0:
            break
    return bytes(out)


# ------------------------------------------------------------------ files
def _map(path):
    f = open(path, 'rb')
    if os.path.getsize(path) == 0:
        f.close()
        return b'', None
    m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    f.close()
    return m, m


def make_file(src_path, tgt_path, out_path, window=4 << 20, block=None):
    src, ms = _map(src_path) if src_path else (b'', None)
    tgt, mt = _map(tgt_path)
    try:
        with open(out_path, 'wb') as o:
            r = encode(src, tgt, o, window, block)
    finally:
        for m in (ms, mt):
            if m is not None:
                m.close()
    return r


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('make'); a.add_argument('stock'); a.add_argument('modded'); a.add_argument('out')
    a.add_argument('--window', type=float, default=4, help='target bytes per window, MB (default 4, at most 16)')
    a.add_argument('--block', type=int, default=0, help='match block size (default: 32, or 2048 above 64 MB)')
    b = sub.add_parser('apply'); b.add_argument('stock'); b.add_argument('delta'); b.add_argument('out')
    c = sub.add_parser('info'); c.add_argument('delta'); c.add_argument('--stock-size', type=int)
    args = ap.parse_args(argv)
    try:
        if args.cmd == 'make':
            win = int(args.window * (1 << 20))
            if not 0 < win <= MAX_TARGET_WINDOW:
                raise VcdiffError('--window must be at most 16')
            r = make_file(args.stock, args.modded, args.out, win, args.block or None)
            print('%s: %d window(s), %d bytes (modded file %d bytes)' % (args.out, r['windows'], r['size'], os.path.getsize(args.modded)))
        elif args.cmd == 'apply':
            with open(args.stock, 'rb') as s, open(args.delta, 'rb') as f, open(args.out, 'w+b') as o:
                n, h = apply(s, f, o)
            print('%s: %d bytes, SHA-256 %s' % (args.out, n, h))
        else:
            with open(args.delta, 'rb') as f:
                r = scan(f, args.stock_size)
            print('%d window(s), makes %d bytes; largest window %d target / %d delta bytes; reads the untouched file up to %d'
                  % (r['windows'], r['target_size'], r['max_window_target'], r['max_window_delta'], r['source_end']))
    except VcdiffError as e:
        print('error: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
