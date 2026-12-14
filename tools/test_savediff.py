#!/usr/bin/env python3
"""tests for savediff.py on synthetic saves (no game files). Created by V£XNØIR."""
import os, struct, subprocess, sys, tempfile, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import savediff
fails = 0
def check(name, cond):
    global fails
    print(('PASS ' if cond else 'FAIL ') + name)
    fails += not cond
W = tempfile.mkdtemp()
def save(money, ck, lives=3):
    b = bytearray(os.urandom(4096)); b[100:104] = b'CASH'; struct.pack_into('>I', b, 104, money); b[300] = lives
    if ck == 'crc32':   struct.pack_into('>I', b, 0, zlib.crc32(bytes(b[4:])))
    if ck == 'add_end': struct.pack_into('>I', b, len(b) - 4, sum(b[:-4]) & 0xFFFFFFFF)
    if ck == 'elf_le':  struct.pack_into('<I', b, 8, savediff.elfhash(bytes(b[12:])))
    return bytes(b)
for ck, want in (('crc32', 'autofix crc32 at 0x0 range 0x4,eof'), ('add_end', 'autofix add at eof-4 range 0x0,eof-4'),
                 ('elf_le', 'autofix elfhash at 0x8 range 0xC,eof'), ('none', None)):
    a = save(1250, ck); b = bytearray(a); struct.pack_into('>I', b, 104, 1475)
    if ck == 'crc32':   struct.pack_into('>I', b, 0, zlib.crc32(bytes(b[4:])))
    if ck == 'add_end': struct.pack_into('>I', b, len(b) - 4, sum(b[:-4]) & 0xFFFFFFFF)
    if ck == 'elf_le':  struct.pack_into('<I', b, 8, savediff.elfhash(bytes(b[12:])))
    pa, pb, out = os.path.join(W, 'a'), os.path.join(W, 'b'), os.path.join(W, ck + '.savepatch')
    open(pa, 'wb').write(a); open(pb, 'wb').write(bytes(b))
    rc = savediff.main([pa, pb, '--was', '1250', '--now', '1475', '--set', '999999', '--name', 'Max money', '--out', out])
    t = open(out, encoding='utf-8').read() if os.path.exists(out) else ''
    check('%s: value found at 0x68, cheat writes 999999 there' % ck, rc == 0 and 'write at 0x68:000F423F' in t and '[Max money]' in t)
    check('%s: checksum %s' % (ck, want or 'none (no autofix line)'), (want in t) if want else 'autofix' not in t)
    rc = savediff.main([pa, pb, '--was', '1250', '--now', '1475', '--search', '--out', out])
    t = open(out, encoding='utf-8').read()
    check('%s: --search finds it after the bytes in front of it' % ck, 'search ' in t and 'write next 0xC:000005C3' in t)
rc = savediff.main([pa, pb, '--was', '7', '--now', '8', '--out', os.path.join(W, 'x')])
check('a value that isn\'t there: says so, writes nothing', rc == 1 and not os.path.exists(os.path.join(W, 'x')))
print('SAVEDIFF TESTS:', 'ALL PASS' if not fails else '%d FAILED' % fails)
sys.exit(1 if fails else 0)
