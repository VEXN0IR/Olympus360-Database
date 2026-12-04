#!/usr/bin/env python3
"""Tests for the upload checker (no network). usage: test_check_upload.py"""
import hashlib, io, json, os, shutil, struct, sys, tempfile, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import olydb, check_upload
from olydb import Refused

fails = 0
def check(name, cond):
    global fails
    print(('PASS ' if cond else 'FAIL ') + name); fails += not cond

def refused(fn, *a):
    try:
        fn(*a); return None
    except Refused as e:
        return str(e)

def fake_save(tid=0x5454081A, magic=b'CON ', hs=0x971A, end_mode=0, size=0xC000):
    b = bytearray(os.urandom(size))
    b[:4] = magic
    struct.pack_into('>I', b, 0x340, hs)
    struct.pack_into('>I', b, 0x360, tid)
    b[0x411:0x411 + 0x80] = 'Chapter 3'.encode('utf-16-be').ljust(0x80, b'\0')
    end = ((hs + 0xFFF) & ~0xFFF) if end_mode == 0 else hs
    b[0x32C:0x340] = hashlib.sha1(bytes(b[0x344:end])).digest()
    return bytes(b)

def zipped(files, method=zipfile.ZIP_DEFLATED):
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, 'w', method) as z:
        for n, d in files:
            z.writestr(n, d)
    return bio.getvalue()

# --- form
body = ('### What are you uploading?\n\nCheats (.savepatch)\n\n### Title ID\n\n5454081a\n\n### Game\n\nBully\n\n'
        '### Name\n\nMax money\n\n### Description\n\n_No response_\n\n### Credit\n\n\n\n### Your file\n\n'
        '[x.zip](https://github.com/user-attachments/files/123/x.zip)\n\n### Rules\n\n- [X] mine\n')
f = check_upload.form_fields(body)
check('form: fields read, "_No response_" = empty', f['what are you uploading?'] == 'Cheats (.savepatch)' and f['title id'] == '5454081a'
      and check_upload.field(f, 'description') == '' and check_upload.field(f, 'game') == 'Bully')
check('form: attachment link found, other hosts refused',
      check_upload.attachment_url(f['your file']) == 'https://github.com/user-attachments/files/123/x.zip'
      and refused(check_upload.attachment_url, '[x](https://evil.example/files/1/x.zip)') is not None)

# --- cheats
good = b'; Bully\r\n[Max money]\r\n:BullyFile*\r\nwrite at 0x10:0098967F\r\n[Fix]\r\nautofix elfhash at 0x0 range 0x4,eof\r\n'
check('savepatch: good file -> its patch names', olydb.lint_savepatch(good) == ['Max money', 'Fix'])
check('savepatch: bad command / empty patch / nothing before the first [ ] refused',
      all(refused(olydb.lint_savepatch, t) for t in (b'[A]\nformat c:\n', b'[A]\n[B]\nwrite at 0x0:00\n', b'write at 0x0:00\n', b'; only\n')))
z, notes, meta = check_upload.check('cheats', '5454081a', 'Bully', 'Max money', '', '', check_upload.files_of('x.zip', zipped([('cheats/x.savepatch', good)])))
zz = zipfile.ZipFile(io.BytesIO(z))
check('cheats: stored zip, olympus.txt first, file renamed <TID>.savepatch, credit defaults to anonymous',
      [i.filename for i in zz.infolist()] == ['olympus.txt', '5454081A.savepatch'] and all(i.compress_type == 0 for i in zz.infolist())
      and b'author=anonymous' in zz.read('olympus.txt') and b'titleid=5454081A' in zz.read('olympus.txt'))
check('cheats: two .savepatch files refused', refused(check_upload.check, 'cheats', '5454081A', 'B', 'n', '', '', [('a.savepatch', good), ('b.savepatch', good)]))

# --- saves
for mode in (0, 1):
    s = fake_save(end_mode=mode)
    z, notes, meta = check_upload.check('save', '5454081A', 'Bully', 'Story', 'me', 'd', check_upload.files_of('BullyFile0', s))
    out = zipfile.ZipFile(io.BytesIO(z)).read('BullyFile0')
    end = ((0x971A + 0xFFF) & ~0xFFF) if mode == 0 else 0x971A
    check('save (header hash to %s): IDs, certificate and signature zeroed, hash redone, data untouched' % ('first table' if mode == 0 else 'header size'),
          out[4:0x22C] == bytes(0x228) and out[0x36C:0x379] == bytes(13) and out[0x3FD:0x411] == bytes(20)
          and out[0x32C:0x340] == hashlib.sha1(out[0x344:end]).digest() and out[end:] == s[end:] and out[0x22C:0x32C] == s[0x22C:0x32C])
bad = bytearray(fake_save()); bad[0x500] ^= 1
check('save: damaged header, wrong title, LIVE package, two files, not a save -> refused',
      all(refused(check_upload.check, 'save', t, 'G', 'n', '', '', fl) for t, fl in
          (('5454081A', [('s', bytes(bad))]), ('41560817', [('s', fake_save())]), ('5454081A', [('s', fake_save(magic=b'LIVE'))]),
           ('5454081A', [('s', fake_save()), ('t', fake_save())]), ('5454081A', [('s', b'hello' * 10000)]))))

# --- files
check('files: programs and unsafe names refused, data files kept with their folders',
      refused(check_upload.check, 'files', '545400A3', 'GTA', 'x', '', '', [('a/b.xbe', b'x')])
      and refused(check_upload.check, 'files', '545400A3', 'GTA', 'x', '', '', [('../b.txd', b'x')])
      and zipfile.ZipFile(io.BytesIO(check_upload.check('files', '545400A3', 'GTA', 'HD radar', '', '', [('models/radar.txd', b'xyz')])[0])).namelist()
      == ['olympus.txt', 'models/radar.txd'])

# --- game patches (patch.txt, FORMAT.md)
PT = ('; test patch\r\nolympatch=1\r\nname=Test Fix\r\ngame=GTA San Andreas\r\ntitleid=545400A3\r\nfile=default.xbe\r\n'
      'original=' + 'ab' * 20 + '\r\nsize=8192\r\nabout=Testing\r\nsetting=look|Look|a=First|b=Second\r\n'
      'action=usbcopy|Copy it|Out\\data|Mine\\data|marker.txt\r\n'
      'append 1000\r\nsite 10 0102 0304\r\nwrite 20 AA if look=b\r\nblob 2000 code.bin\r\ndigests xbe\r\n').encode()
z, notes, meta = check_upload.check('patch', '545400a3', 'GTA San Andreas', 'Different name', 'me', '', check_upload.files_of('x.zip', zipped([('Test Fix/patch.txt', PT), ('Test Fix/code.bin', b'\x90' * 16)])))
zz = zipfile.ZipFile(io.BytesIO(z))
check('patch: zipped in its folder -> stored zip olympus.txt, patch.txt, data file; kind patch; name from patch.txt',
      zz.namelist() == ['olympus.txt', 'patch.txt', 'code.bin'] and b'kind=patch' in zz.read('olympus.txt') and b'name=Test Fix' in zz.read('olympus.txt')
      and meta[2] == 'Test Fix' and any('Look' in n for n in notes) and any('Copy it' in n for n in notes))
check('patch: wrong title, extra file, missing data file, broken patch.txt, write past the end, program as data -> refused',
      all(refused(check_upload.check, 'patch', t, 'G', 'n', '', '', fl) for t, fl in (
          ('41560817', [('patch.txt', PT), ('code.bin', b'x')]),
          ('545400A3', [('patch.txt', PT), ('code.bin', b'x'), ('readme.txt', b'hi')]),
          ('545400A3', [('patch.txt', PT)]),
          ('545400A3', [('patch.txt', PT.replace(b'if look=b', b'if look=c')), ('code.bin', b'x')]),
          ('545400A3', [('patch.txt', PT.replace(b'write 20 AA', b'write 3000 AA')), ('code.bin', b'x')]),
          ('545400A3', [('patch.txt', PT.replace(b'code.bin', b'code.xbe')), ('code.xbe', b'x')]),
          ('545400A3', [('notpatch.txt', PT)]))))
check('patch: the form option maps to kind patch', check_upload.KIND_OF_FORM['game patch (patch.txt)'] == 'patch')

# --- zips and fields
check('zip: not a zip, password-protected marker, too many files, title ID, missing name -> refused',
      refused(olydb.unpack, b'PK\x03\x04garbage') and refused(olydb.unpack, zipped([('f%d' % i, b'') for i in range(250)]))
      and refused(olydb.title_id, '5454081') and refused(olydb.title_id, 'GGGGGGGG')
      and refused(check_upload.check, 'cheats', '5454081A', 'Bully', '  ', '', '', [('a.savepatch', good)]))
check('text: | and control characters removed, long names shortened',
      olydb.clean('a|b\tc', 63) == 'a b c' and len(olydb.clean('x' * 200, 63)) == 63)

# --- adding to a copy of the database
T = tempfile.mkdtemp()
for d in ('saves', 'mods'):
    os.makedirs(os.path.join(T, d))
check_upload.ROOT = T
z1, _, m1 = check_upload.check('cheats', '5454081A', 'Bully: Scholarship Edition', 'Max money', 'me', 'all money', [('a.savepatch', good)])
w = check_upload.add('cheats', '7', z1, m1)
z2, _, m2 = check_upload.check('save', '41560817', 'Another Game', 'Story', 'me', '', [('save1', fake_save(tid=0x41560817))])
check_upload.add('save', '8', z2, m2)
rows = olydb.read_index(os.path.join(T, 'mods', '5454081A', 'index.txt'))
check('add: zip written, index line right, games.txt updated per part',
      w == 'mods/5454081A/5454081A-7.zip' and rows == [['5454081A-7.zip', 'cheats', hashlib.sha1(z1).hexdigest(), str(len(z1)), 'me', 'Max money', 'all money']]
      and olydb.read_games(os.path.join(T, 'mods', 'games.txt')) == {'5454081A': 'Bully: Scholarship Edition'}
      and olydb.read_games(os.path.join(T, 'saves', 'games.txt')) == {'41560817': 'Another Game'})
check('add: the same upload again is refused; the same zip bytes every time',
      refused(check_upload.add, 'cheats', '9', z1, m1) is not None
      and check_upload.check('cheats', '5454081A', 'Bully: Scholarship Edition', 'Max money', 'me', 'all money', [('a.savepatch', good)])[0] == z1)

# --- issue mode end to end (download replaced)
ev = os.path.join(T, 'ev.json')
json.dump({'issue': {'number': 12, 'body': body, 'user': {'login': 'someone'}}}, open(ev, 'w'))
check_upload.download = lambda url: ('x.zip', zipped([('x.savepatch', good)]))
sys.argv = ['check_upload.py', 'issue', '--event', ev, '--out', os.path.join(T, 'r.md'), '--add']
rc = check_upload.main()
check('issue mode: form + attachment -> added as 5454081A-12.zip, credit = GitHub name',
      rc == 0 and os.path.exists(os.path.join(T, 'mods', '5454081A', '5454081A-12.zip'))
      and olydb.read_index(os.path.join(T, 'mods', '5454081A', 'index.txt'))[-1][4] == 'someone')
shutil.rmtree(T)
print('CHECKER TESTS:', 'ALL PASS' if not fails else '%d FAILED' % fails)
sys.exit(1 if fails else 0)
