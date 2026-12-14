#!/usr/bin/env python3
"""Read-only Xbox 360 STFS (CON/LIVE/PIRS) reader: lists and reads the files inside a save package.
From Olympus 360's own reference reader (sim/stfsref.py). Created by V£XNØIR."""
import hashlib, struct
BPT, BPT2 = 0xAA, 0xAA * 0xAA
def sha1(b): return hashlib.sha1(b).digest()

def sim_layout(nblocks, male):
    """returns (data_slot[b], tables{(level, index): slot}) by growth simulation"""
    slot = 0; tables = {}; data = []; w = 2 if male else 1
    top = -1
    for b in range(nblocks):
        need_top = 0 if b < BPT else 1 if b < BPT2 else 2
        while top < need_top:                       # grow: new top table first
            top += 1
            if (top, 0) not in tables: tables[(top, 0)] = slot; slot += w
        for lvl in range(top, -1, -1):              # then any missing table on the path, top-down
            idx = b // (BPT ** (lvl + 1))
            if (lvl, idx) not in tables: tables[(lvl, idx)] = slot; slot += w
        data.append(slot); slot += 1
    return data, tables, slot, top

class Pkg:
    def __init__(self, data):
        self.d = bytearray(data); d = self.d
        assert d[:4] in (b'CON ', b'LIVE', b'PIRS')
        self.hsize = struct.unpack_from('>I', d, 0x340)[0]; self.first = (self.hsize + 0xFFF) & ~0xFFF
        self.sep = d[0x37B]; self.male = not (self.sep & 1)
        self.ftcount = int.from_bytes(d[0x37C:0x37E], 'little'); self.ftblock = int.from_bytes(d[0x37E:0x381], 'little')
        self.alloc, self.unalloc = struct.unpack_from('>II', d, 0x395)
    def layout(self, n):
        return sim_layout(max(n, 1), self.male)
    def check(self):
        """returns dict with ok flags; tries N = alloc and alloc+unalloc"""
        d = self.d; res = None
        for n in (self.alloc, self.alloc + self.unalloc):
            data_slot, tables, nslots, top = self.layout(n)
            act = {}
            w = 2 if self.male else 1
            act[(top, 0)] = (1 if self.male and (self.sep & 2) else 0)
            def addr(key): return self.first + (tables[key] + act[key]) * 0x1000
            ok = sha1(bytes(d[addr((top, 0)):addr((top, 0)) + 0x1000])) == bytes(d[0x381:0x395])
            bad = 0
            for lvl in range(top, 0, -1):
                for key in sorted(k for k in tables if k[0] == lvl - 1):
                    parent = (lvl, key[1] // BPT); e = addr(parent) + (key[1] % BPT) * 0x18
                    act[key] = (d[e + 0x14] >> 6) & 1 if self.male else 0
                    if sha1(bytes(d[addr(key):addr(key) + 0x1000])) != bytes(d[e:e + 20]): bad += 1
            if top == 0: pass
            self.data_slot, self.tables, self.act, self.top, self.addr = data_slot, tables, act, top, addr
            if ok and not bad: res = n; break
        if res is None: return dict(ok=False, why='tables')
        # blocks in use
        files = self.files()
        badb = 0
        for name, size, blocks in files:
            for b in blocks:
                e = self.entry(b)
                if sha1(bytes(d[self.blk(b):self.blk(b) + 0x1000])) != bytes(d[e:e + 20]): badb += 1
        hok = any(sha1(bytes(d[0x344:end])) == bytes(d[0x32C:0x340]) for end in (self.first, self.hsize))
        return dict(ok=badb == 0 and hok, why=f'bad blocks {badb} header {hok}', n=res, top=self.top)
    def blk(self, b): return self.first + self.data_slot[b] * 0x1000
    def entry(self, b): return self.addr((0, b // BPT)) + (b % BPT) * 0x18
    def nextb(self, b): e = self.entry(b); return int.from_bytes(self.d[e + 0x15:e + 0x18], 'big')
    def files(self):
        d = self.d; out = []; ents = []
        b = self.ftblock; ft_blocks = []
        for i in range(self.ftcount):
            ft_blocks.append(b)
            if i + 1 < self.ftcount: b = self.nextb(b)
        for fb in ft_blocks:
            for j in range(64):
                e = d[self.blk(fb) + j * 0x40: self.blk(fb) + (j + 1) * 0x40]
                if not e[0x28] & 0x3F: break
                ents.append(e)
        result = [('<filetable>', 0, ft_blocks)]
        names = []
        for e in ents:
            nl = e[0x28] & 0x3F; name = e[:nl].decode(); flags = e[0x28] & 0xC0
            start = int.from_bytes(e[0x2F:0x32], 'little'); parent, size = struct.unpack_from('>HI', e, 0x32)
            full = (names[parent] + '/' + name) if parent != 0xFFFF else name
            names.append(full)
            if flags & 0x80: continue
            blocks = []; cb = start
            for k in range((size + 0xFFF) // 0x1000):
                blocks.append(cb); cb = cb + 1 if flags & 0x40 else self.nextb(cb)
            result.append((full, size, blocks))
        return result
    def read(self, name):
        for n, size, blocks in self.files():
            if n == name: return b''.join(bytes(self.d[self.blk(b):self.blk(b) + 0x1000]) for b in blocks)[:size]
        raise KeyError(name)

def open_files(data):
    """{path: bytes} of every file inside a package (raises ValueError if it isn't one or its hashes are wrong)"""
    if data[:4] not in (b'CON ', b'LIVE', b'PIRS'):
        raise ValueError('not an Xbox 360 package')
    p = Pkg(data); c = p.check()
    if not c['ok']:
        raise ValueError('the package does not verify (%s)' % c['why'])
    return {n: p.read(n) for n, _, _ in p.files() if n != '<filetable>'}
