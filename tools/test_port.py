#!/usr/bin/env python3
"""Tests for ported mods: VCDIFF, manifest rules, the data checks and the checker (no network).
usage: test_port.py"""
import copy, hashlib, io, json, os, random, shutil, struct, sys, tempfile, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vcdiff, olyport, olydb, check_upload

fails = 0
def check(name, cond):
    global fails
    print(('PASS ' if cond else 'FAIL ') + name); fails += not cond

def refused(fn, *a, **k):
    try:
        fn(*a, **k); return None
    except (olyport.Refused, olydb.Refused, vcdiff.VcdiffError) as e:
        return str(e) or 'refused'

def roundtrip(src, delta):
    o = io.BytesIO(); vcdiff.apply(io.BytesIO(src), io.BytesIO(delta), o); return o.getvalue()

rnd = random.Random(11)
def rbytes(n): return bytes(rnd.getrandbits(8) for _ in range(n))

# ------------------------------------------------------------------ VCDIFF
def img(es):
    b = bytearray()
    for e in es: b += e; b += bytes((-len(b)) % 2048)
    return bytes(b)
ents = [rbytes(rnd.randint(50, 6000)) for _ in range(120)]
src = img(ents); m = list(ents); m[3] = rbytes(9000); m[60:70] = m[60:70][::-1]; tgt = img(m)
ok = True
for win in (1 << 22, 4096, 100):
    o = io.BytesIO(); vcdiff.encode(src, tgt, o, window=win); ok &= roundtrip(src, o.getvalue()) == tgt
check('vcdiff: encoder round trip (IMG-like archive, 3 window sizes)', ok)
o = io.BytesIO(); vcdiff.encode(src, tgt, o); d = o.getvalue()
check('vcdiff: IMG delta is small (%d bytes for %d)' % (len(d), len(tgt)), len(d) < 30000)
check('vcdiff: empty source / empty target / identical', roundtrip(b'', (lambda o: (vcdiff.encode(b'', b'xyz' * 99, o), o.getvalue())[1])(io.BytesIO())) == b'xyz' * 99
      and roundtrip(b'abc', (lambda o: (vcdiff.encode(b'abc', b'', o), o.getvalue())[1])(io.BytesIO())) == b''
      and roundtrip(src, (lambda o: (vcdiff.encode(src, src, o), o.getvalue())[1])(io.BytesIO())) == src)
# RFC 3284 4.3 example
S, T = b'abcdefghijklmnop', b'abcdwxyzefghefghefghefghzzzz'
inst = bytes([20, 5, 20, 19]) + vcdiff.put_varint(12) + bytes([0]) + vcdiff.put_varint(4)
data, addr = b'wxyzz', vcdiff.put_varint(0) + vcdiff.put_varint(4) + vcdiff.put_varint(24)
body = vcdiff.put_varint(len(T)) + b'\0' + vcdiff.put_varint(len(data)) + vcdiff.put_varint(len(inst)) + vcdiff.put_varint(len(addr)) + data + inst + addr
rfc = vcdiff.MAGIC + b'\0' + b'\x01' + vcdiff.put_varint(16) + vcdiff.put_varint(0) + vcdiff.put_varint(len(body)) + body
check('vcdiff: RFC 3284 section 4.3 example (overlapping copy)', roundtrip(S, rfc) == T)
ok, used = True, set()
for seed in range(60):
    s2 = rbytes(rnd.randint(0, 9000)) + bytes(200)
    pool = [rnd.randrange(len(s2)) for _ in range(5)]
    t2 = bytearray()
    while len(t2) < rnd.randint(1, 40000):
        r = rnd.random()
        if r < 0.3: a = rnd.choice(pool); t2 += s2[a:a + rnd.choice([4, 5, 6, 50])]
        elif r < 0.5: a = rnd.randrange(len(s2)); t2 += s2[a:a + rnd.randint(1, 2000)]
        elif r < 0.65: t2 += bytes([rnd.randrange(256)]) * rnd.randint(1, 80)
        elif r < 0.85 and t2: a = rnd.randrange(len(t2)); t2 += t2[a:a + rnd.randint(1, 400)]
        else: t2 += rbytes(rnd.randint(1, 6))
    t2 = bytes(t2)
    dd = vcdiff.encode_test(s2, t2, seed, window=rnd.choice([64, 700, 1 << 16]))
    ok &= roundtrip(s2, dd) == t2 and vcdiff.scan(io.BytesIO(dd), len(s2))['target_size'] == len(t2)
check('vcdiff: 60 varied deltas (all address modes, double codes, RUN, VCD_TARGET, Adler-32, app header)', ok)
def bad(b): return refused(vcdiff.scan, io.BytesIO(b))
o = io.BytesIO(); vcdiff.encode(src, tgt, o, window=1 << 20); good = o.getvalue()
check('vcdiff: secondary compression / own code table / unknown header bits refused',
      all(bad(vcdiff.MAGIC + bytes([x]) + good[5:]) for x in (0x01, 0x02, 0x08)))
check('vcdiff: not VCDIFF / no windows / cut short refused',
      bad(b'PK\x03\x04') and bad(vcdiff.MAGIC + b'\0') and bad(good[:-7]) and bad(good[:len(good) // 2]))
huge = vcdiff.MAGIC + b'\0' + b'\0' + vcdiff.put_varint(8) + vcdiff.put_varint(17 << 20) + b'\0\0\0\0' + b'xx'
check('vcdiff: window over 16 MiB refused', bad(huge) and 'at most' in bad(huge))
w2 = bytearray(good); i = good.index(b'\x01', 5)        # first window: VCD_SOURCE; Delta_Indicator -> compressed
f = io.BytesIO(good); vcdiff.read_header(f); p0 = f.tell(); f.read(1); vcdiff._read_varint(f); vcdiff._read_varint(f); vcdiff._read_varint(f)
vcdiff._read_varint(io.BytesIO(good[f.tell():]));
check('vcdiff: reading past the untouched file refused', refused(vcdiff.scan, io.BytesIO(good), 100) is not None)
straddle_inst = bytes([19]) + vcdiff.put_varint(8)
sb = vcdiff.put_varint(8) + b'\0' + vcdiff.put_varint(0) + vcdiff.put_varint(len(straddle_inst)) + vcdiff.put_varint(1) + straddle_inst + vcdiff.put_varint(12)
strad = vcdiff.MAGIC + b'\0' + b'\x01' + vcdiff.put_varint(16) + vcdiff.put_varint(0) + vcdiff.put_varint(len(sb)) + sb
check('vcdiff: a copy from the source running into the target refused (RFC)', bad(strad) is not None)
fwd_inst = bytes([20])
fb = vcdiff.put_varint(4) + b'\0' + vcdiff.put_varint(0) + vcdiff.put_varint(1) + vcdiff.put_varint(1) + fwd_inst + vcdiff.put_varint(30)
fwd = vcdiff.MAGIC + b'\0' + b'\x01' + vcdiff.put_varint(16) + vcdiff.put_varint(0) + vcdiff.put_varint(len(fb)) + fb
check('vcdiff: copy from a place not written yet refused', bad(fwd) is not None)
ad = bytearray(vcdiff.encode_test(src[:5000], tgt[:9000], 3, window=4000))
# corrupt one data byte of the first window: Adler-32 must catch it (the window's data section follows the checksum)
f = io.BytesIO(bytes(ad)); vcdiff.read_header(f); start = f.tell(); w = vcdiff.read_window(f)
k = bytes(ad).find(w['data'][:8], start) if len(w['data']) >= 8 else -1
if k > 0: ad[k] ^= 0xFF
check('vcdiff: Adler-32 mismatch refused when applying', k < 0 or refused(roundtrip, src[:5000], bytes(ad)) is not None)

# ------------------------------------------------------------------ a ported mod made with olyport make
work = tempfile.mkdtemp()
st, md = os.path.join(work, 'stock'), os.path.join(work, 'mod')
for d in ('Act', 'Scripts', 'Config/dat', 'Stream'):
    os.makedirs(os.path.join(st, d)); os.makedirs(os.path.join(md, d), exist_ok=True)
open(os.path.join(st, 'Act/Act.img'), 'wb').write(src); open(os.path.join(md, 'Act/Act.img'), 'wb').write(tgt)
sc = rbytes(200000); open(os.path.join(st, 'Scripts/Scripts.img'), 'wb').write(sc); open(os.path.join(md, 'Scripts/Scripts.img'), 'wb').write(sc[:500] + b'PORTED' + sc[500:])
txt = b''.join(b'obj %d\r\n' % i for i in range(2000))
open(os.path.join(st, 'Config/dat/object.dat'), 'wb').write(txt); open(os.path.join(md, 'Config/dat/object.dat'), 'wb').write(txt.replace(b'obj 9\r\n', b'obj 9 ported\r\n'))
open(os.path.join(md, 'Act/extra.cat'), 'wb').write(b'new' * 700)
open(os.path.join(st, 'Stream/World.img'), 'wb').write(rbytes(5000)); shutil.copyfile(os.path.join(st, 'Stream/World.img'), os.path.join(md, 'Stream/World.img'))
open(os.path.join(md, 'HOW TO INSTALL.txt'), 'w').write('x'); open(os.path.join(md, 'conversion report.txt'), 'w').write('BullyPort360 0.2.1\nWARNINGS\n - x\n')
rel = os.path.join(work, 'release')
args = ['make', '--stock', st, '--mod', md, '--out', rel, '--release-url', 'https://github.com/VEXN0IR/Olympus360-Mods/releases/download/bmm-1.0/',
        '--id', 'bully-master-mod', '--version', '1.0', '--titleid', '5454081A', '--game', 'Bully: Scholarship Edition', '--name', 'Bully Master Mod',
        '--description', 'PS2 Bully Master Mod on Scholarship Edition', '--source-platform', 'PS2', '--tool', 'BullyPort360', '--tool-version', '0.2.1',
        '--original-author', 'Original Author', '--port-author', 'V£XNØIR', '--warning', 'Load a save made outside a mission.',
        '--notes-file', os.path.join(md, 'conversion report.txt'), '--split', '0']
sys.stdout = io.StringIO()
rc = olyport.main(args)
log = sys.stdout.getvalue(); sys.stdout = sys.__stdout__
M = json.load(open(os.path.join(rel, 'manifest.json'), encoding='utf-8'))
modes = {f['path']: f['mode'] for f in M['files']}
check('make: deltas for changed game files, replace for new ones, unchanged and text files left out',
      rc == 0 and modes == {'Act/Act.img': 'delta', 'Act/extra.cat': 'replace', 'Config/dat/object.dat': 'delta', 'Scripts/Scripts.img': 'delta'})
check('make: --split 0 gives one release file per payload', all(d['type'] == 'file' for d in M['downloads']) and len(M['downloads']) == 4)
fetch = check_upload.local_fetcher(rel)
td = tempfile.mkdtemp()
notes = olyport.verify_downloads(M, td, fetch)
check('verify: every file checked (%d notes)' % len(notes), len(notes) == 4)
# the deltas really give the modded files
ok = True
for f in M['files']:
    if f['mode'] == 'delta':
        dname = f['data']['download']; d = [x for x in M['downloads'] if x['id'] == dname][0]
        with open(os.path.join(st, f['path']), 'rb') as s, open(os.path.join(rel, d['url'].rsplit('/', 1)[-1]), 'rb') as dl, io.BytesIO() as out:
            n, h = vcdiff.apply(s, dl, out); ok &= n == f['to']['size'] and h == f['to']['sha256']
check('make: each delta applied to the untouched file gives exactly "to"', ok)
sys.stdout = io.StringIO(); rc = olyport.main(args[:-2] + ['--split', '256']); sys.stdout = sys.__stdout__
M = json.load(open(os.path.join(rel, 'manifest.json'), encoding='utf-8'))
check('make: small payloads go in one stored zip', rc == 0 and len(M['downloads']) == 1 and M['downloads'][0]['type'] == 'zip'
      and all(i.compress_type == 0 for i in zipfile.ZipFile(os.path.join(rel, 'bully-master-mod-1.0.zip')).infolist()))
check('verify: stored zip members found and checked', len(olyport.verify_downloads(M, tempfile.mkdtemp(), fetch)) == 4)

# ------------------------------------------------------------------ manifest rules
check('manifest: made one passes', olyport.validate(copy.deepcopy(M)))
def mut(fn):
    m = copy.deepcopy(M); fn(m); return refused(olyport.validate, m)
cases = {
    'unknown key': lambda m: m.update(extra=1),
    'missing credits': lambda m: m.pop('credits'),
    'no original author': lambda m: m['credits'].update(original=[]),
    'bad id': lambda m: m.update(id='Bully Master'),
    'schema 2': lambda m: m.update(olympus_port=2),
    'lower titleid': lambda m: m.update(titleid='5454081a'),
    'long description': lambda m: m.update(description='x' * 120),
    'line break in a warning': lambda m: m.update(warnings=['a\nb']),
    '17 warnings': lambda m: m.update(warnings=['w'] * 17),
    'bad save rule': lambda m: m.update(save='whenever'),
    'http url': lambda m: m['downloads'][0].update(url=m['downloads'][0]['url'].replace('https', 'http')),
    'not GitHub Releases': lambda m: m['downloads'][0].update(url='https://example.com/x.zip'),
    'raw.githubusercontent url': lambda m: m['downloads'][0].update(url='https://raw.githubusercontent.com/a/b/main/x.zip'),
    'uppercase sha': lambda m: m['downloads'][0].update(sha256=m['downloads'][0]['sha256'].upper()),
    'asset over 2 GiB': lambda m: m['downloads'][0].update(size=2 << 30),
    'path with ..': lambda m: m['files'][0].update(path='../default.xex'),
    'backslash path': lambda m: m['files'][0].update(path='Act\\Act.img'),
    'program': lambda m: m['files'][0].update(path='default.xex'),
    'name over 42': lambda m: m['files'][0].update(path='Act/' + 'a' * 43),
    'duplicate path': lambda m: m['files'][1].update(path=m['files'][0]['path'].upper()),
    'delta without from': lambda m: [f.pop('from') for f in m['files'] if f['mode'] == 'delta'][:1],
    'replace over 64 MiB': lambda m: [f['to'].update(size=65 << 20) for f in m['files'] if f['mode'] == 'replace'],
    'unknown download': lambda m: m['files'][0]['data'].update(download='nope'),
    'member missing for zip': lambda m: m['files'][0]['data'].pop('member'),
    'unused download': lambda m: m['downloads'].append(dict(m['downloads'][0], id='spare', url=m['downloads'][0]['url'] + 'x')),
    'two files, same data': lambda m: m['files'][1]['data'].update(member=m['files'][0]['data']['member']),
    'from == to': lambda m: [f.update({'from': dict(f['to'])}) for f in m['files'] if f['mode'] == 'delta'][:1],
    'bool as size': lambda m: m['files'][0]['to'].update(size=True),
    'conflict with itself': lambda m: m.update(conflicts=['bully-master-mod']),
}
res = {k: mut(fn) for k, fn in cases.items()}
check('manifest: %d broken variants refused' % len(cases), all(res.values()) or print({k: v for k, v in res.items() if not v}))
check('manifest: duplicate keys / not JSON / not an object / over 64 KB refused',
      refused(olyport.load, b'{"id": 1, "id": 2}') and refused(olyport.load, b'{nope') and refused(olyport.load, b'[1]')
      and refused(olyport.load, b' ' * (65 << 10)))

# ------------------------------------------------------------------ data checks that must fail
def vfail(m, files=None):
    return refused(olyport.verify_downloads, m, tempfile.mkdtemp(), files or fetch)
m = copy.deepcopy(M); m['downloads'][0]['sha256'] = '0' * 64
check('verify: wrong SHA-256 of a download refused', vfail(m))
m = copy.deepcopy(M); m['downloads'][0]['size'] -= 1
check('verify: download bigger than the manifest says refused', vfail(m))
def deflated_fetch(url, dest, limit):
    with zipfile.ZipFile(dest, 'w', zipfile.ZIP_DEFLATED) as z:
        for i in zipfile.ZipFile(os.path.join(rel, 'bully-master-mod-1.0.zip')).infolist():
            z.writestr(i.filename, zipfile.ZipFile(os.path.join(rel, 'bully-master-mod-1.0.zip')).read(i))
    b = open(dest, 'rb').read(); return len(b), hashlib.sha256(b).hexdigest()
m = copy.deepcopy(M)
tmpd = tempfile.mkdtemp(); deflated_fetch('', os.path.join(tmpd, 'z'), 0)
zb = open(os.path.join(tmpd, 'z'), 'rb').read(); m['downloads'][0].update(size=len(zb), sha256=hashlib.sha256(zb).hexdigest())
check('verify: a compressed zip refused (the console has no decompressor)', 'compressed' in (vfail(m, deflated_fetch) or ''))
m = copy.deepcopy(M); [f['to'].update(size=f['to']['size'] + 1) for f in m['files'] if f['path'] == 'Act/Act.img']
check('verify: delta that makes another size than "to" refused', vfail(m))
m = copy.deepcopy(M); [f['to'].update(sha256='1' * 64) for f in m['files'] if f['mode'] == 'replace']
check('verify: replace member with another SHA-256 than "to" refused', vfail(m))
m = copy.deepcopy(M); [f['from'].update(size=10) for f in m['files'] if f['path'] == 'Act/Act.img']
check('verify: delta reading past "from" size refused', vfail(m))
m = copy.deepcopy(M); m['files'][0]['data']['member'] = 'Act/missing.vcdiff'
check('verify: missing zip member refused', vfail(m))

# ------------------------------------------------------------------ downloads split into parts (GitHub: each release file under 2 GiB)
relp = os.path.join(work, 'release_parts')
sys.stdout = io.StringIO()
rc = olyport.main([a if a != rel else relp for a in args[:-2]] + ['--split', '0', '--part-size', '0.004'])     # 4 KB parts: the deltas split
sys.stdout = sys.__stdout__
MP = json.load(open(os.path.join(relp, 'manifest.json'), encoding='utf-8'))
sp = [d for d in MP['downloads'] if 'parts' in d]
check('parts: a download over --part-size is split into numbered release files (.001, .002 ...) that add up to it',
      rc == 0 and sp and all(len(d['parts']) >= 2 and sum(q['size'] for q in d['parts']) == d['size'] and d['parts'][0]['url'].endswith('.001') for d in sp))
check('parts: the checker downloads every part, checks each and the joined file', len(olyport.verify_downloads(MP, tempfile.mkdtemp(), check_upload.local_fetcher(relp))) >= 4)
def pmut(fn):
    m = copy.deepcopy(MP); fn(m); return refused(olyport.validate, m)
d0 = MP['downloads'].index(sp[0])
pcases = {
    'url and parts': lambda m: m['downloads'][d0].update(url=m['downloads'][d0]['parts'][0]['url'] + 'x'),
    'one part': lambda m: m['downloads'][d0].update(parts=m['downloads'][d0]['parts'][:1], size=m['downloads'][d0]['parts'][0]['size']),
    'parts don\'t add up': lambda m: m['downloads'][d0].update(size=m['downloads'][d0]['size'] + 1),
    'part over 2 GiB': lambda m: m['downloads'][d0]['parts'][0].update(size=2 << 30),
    'part bad url': lambda m: m['downloads'][d0]['parts'][1].update(url='https://example.com/x.002'),
    'part url twice': lambda m: m['downloads'][d0]['parts'][1].update(url=m['downloads'][d0]['parts'][0]['url']),
    'zip in parts': lambda m: m['downloads'][d0].update(type='zip'),
    '33 parts in all': lambda m: [m['downloads'].append(dict(m['downloads'][d0], id='x%d' % i, parts=[dict(q, url=q['url'] + 'y%d' % i) for q in m['downloads'][d0]['parts']])) for i in range(40)],
}
bad = {k: pmut(fn) for k, fn in pcases.items()}
check('parts: %d broken variants refused' % len(pcases), all(bad.values()) or print({k: v for k, v in bad.items() if not v}))
mbig = copy.deepcopy(MP); [q.update(size=q['size'] + (3 << 29)) for q in mbig['downloads'][d0]['parts'][:2]]; mbig['downloads'][d0]['size'] += (3 << 30)   # two parts of ~1.5 GiB
check('parts: the joined file may pass 2 GiB (up to 4 GiB, the FATX limit), a single release file may not',
      refused(olyport.validate, mbig) is None and refused(olyport.validate, dict(copy.deepcopy(M), downloads=[dict(M['downloads'][0], size=3 << 30)])) is not None)
def badpart(url, dest, limit):
    n, h = check_upload.local_fetcher(relp)(url, dest, limit)
    if url.endswith('.002'):
        b = bytearray(open(dest, 'rb').read()); b[0] ^= 1; open(dest, 'wb').write(b); h = hashlib.sha256(b).hexdigest()
    return n, h
check('parts: a damaged part is named in the refusal', 'part 2 of' in (refused(olyport.verify_downloads, MP, tempfile.mkdtemp(), badpart) or ''))

# ------------------------------------------------------------------ the checker: form, add, a new version
root = tempfile.mkdtemp()
shutil.copytree(os.path.join(HERE, '..', 'mods'), os.path.join(root, 'mods'))
check_upload.ROOT = root
mtext = open(os.path.join(rel, 'manifest.json'), encoding='utf-8').read()
body = ('### What are you uploading?\n\nPorted mod (manifest.json)\n\n### Title ID\n\n5454081A\n\n### Game\n\nBully\n\n### Name\n\nBMM\n\n'
        '### Description\n\n_No response_\n\n### Credit\n\n_No response_\n\n### Your file\n\n_No response_\n\n'
        '### Ported mod manifest\n\n```json\n%s\n```\n\n### Rules\n\n- [X] a\n' % mtext)
ev = os.path.join(root, 'ev.json'); json.dump({'issue': {'number': 41, 'body': body, 'user': {'login': 'someone'}}}, open(ev, 'w'))
real = olyport.fetch; olyport.fetch = fetch
sys.argv = ['check_upload.py', 'issue', '--event', ev, '--out', os.path.join(root, 'r.md'), '--add']
sys.stdout = io.StringIO(); rc = check_upload.main(); sys.stdout = sys.__stdout__
rep = open(os.path.join(root, 'r.md'), encoding='utf-8').read()
idx = olydb.read_index(os.path.join(root, 'mods/5454081A/index.txt'))
row = [r for r in idx if r[1] == 'port']
stored = open(os.path.join(root, 'mods/5454081A/5454081A-41.json'), 'rb').read()
check('checker: manifest pasted in the form (```json) checked and added', rc == 0 and len(row) == 1 and row[0][0] == '5454081A-41.json'
      and row[0][2] == hashlib.sha1(stored).hexdigest() and row[0][3] == str(len(stored)) and json.loads(stored)['id'] == 'bully-master-mod')
check('checker: credit defaults to the port authors, name has the version, description from the manifest',
      row[0][4] == 'V£XNØIR' and row[0][5] == 'Bully Master Mod 1.0' and row[0][6] == 'PS2 Bully Master Mod on Scholarship Edition')
check('checker: GitHub page written next to it', os.path.exists(os.path.join(root, 'mods/5454081A/5454081A-41.md'))
      and '## Files it changes' in open(os.path.join(root, 'mods/5454081A/5454081A-41.md'), encoding='utf-8').read())
check('checker: Game name/Name differences noted', 'taken from the manifest' in rep)
m2 = json.loads(mtext); m2['version'] = '1.1'
body2 = body.replace(mtext, json.dumps(m2, indent=1, ensure_ascii=False))
json.dump({'issue': {'number': 57, 'body': body2, 'user': {'login': 'someone'}}}, open(ev, 'w'))
sys.stdout = io.StringIO(); rc = check_upload.main(); sys.stdout = sys.__stdout__
idx = olydb.read_index(os.path.join(root, 'mods/5454081A/index.txt'))
check('checker: a new version of the same id replaces the old entry', rc == 0 and [r[0] for r in idx if r[1] == 'port'] == ['5454081A-57.json']
      and not os.path.exists(os.path.join(root, 'mods/5454081A/5454081A-41.json')) and 'replaces' in open(os.path.join(root, 'r.md'), encoding='utf-8').read())
check('checker: other items of the game kept', any(r[0] == '5454081A-s1.zip' for r in idx))
json.dump({'issue': {'number': 58, 'body': body.replace('5454081A\n\n### Game', '545400A3\n\n### Game'), 'user': {'login': 'x'}}}, open(ev, 'w'))
sys.argv = ['check_upload.py', 'issue', '--event', ev, '--out', os.path.join(root, 'r.md')]
sys.stdout = io.StringIO(); rc = check_upload.main(); sys.stdout = sys.__stdout__
check('checker: title ID that doesn\'t match the manifest refused', rc == 1 and 'is for title 5454081A' in open(os.path.join(root, 'r.md'), encoding='utf-8').read())
json.dump({'issue': {'number': 59, 'body': body.replace('"save": "outside-mission"', '"save": "sometimes"'), 'user': {'login': 'x'}}}, open(ev, 'w'))
sys.stdout = io.StringIO(); rc = check_upload.main(); sys.stdout = sys.__stdout__
check('checker: broken manifest refused with the reason', rc == 1 and '"save" must be one of' in open(os.path.join(root, 'r.md'), encoding='utf-8').read())
olyport.fetch = real
check('form: the manifest box is read without its ``` fence', check_upload.manifest_text('```json\n{"a": 1}\n```') == '{"a": 1}'
      and check_upload.manifest_text('{"a": 1}') == '{"a": 1}')
shutil.rmtree(work, ignore_errors=True)
print('ALL PASSED' if not fails else '%d FAILED' % fails)
sys.exit(1 if fails else 0)
