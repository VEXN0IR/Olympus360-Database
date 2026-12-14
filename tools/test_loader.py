"""Olympus 360 Database - signed PaP Loader bundles (kind "loader"). Uses a TEST key, never the real one."""
import hashlib, io, os, shutil, sys, tempfile, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olydb, check_upload as cu, add_batch
from olydb import Refused
# a throwaway TEST key pair, made for these tests only
N = 0x8f21e2e81dc4db4081c9db249bcf30a8acf4437affaae3e248604c389362496eb2fd2e29b8904e2882f2b3d2d0bc803d56e3dadccc2e83c89782c7957d31c73ffeef40b9c98bdcdb8569dbad11cd3826d8b7a674bfea4f3692fe41700988286a44b14c063b38d2e73f2940a2dbcad3611d218ba5730a701a0a3b5b353b9330878bc8af84e0087405e507d5c073178f62a9cd14e68db82ba84c8f115c092c7588fafb7c9b905c36395606bbddec33b8d3af89f3fa4f5d01ceb04bdd51947231292576c8def1e96058b910d89c4706b05821136cfb72f0c610a726ec5822660518650d3e0989dd7738df483930c758d2ca4402dd4eddeb5126ffadce10d438e917
D = 0x1eef677fdc834211f89b3c9a76747ae351f23f2d73d9a7042eb9656feae6d8d12cad4ccf669d05cf7ab1e30cc2e1a2e3df064334ea8a79201f22fc690254826881fc8ae43cbbd661b9bd8de5a38dd3bf8da26fbf170598d64641deb9cccd995292833157bd70042147c4ee3be4be3b1e67b1eae138f27e151ab6067a0464c51d8be97f5482e243542c110097cb073d9df7e986a95dc73e0bf4c463cf09c12e8b3202f23a697e6ed3181ceafafb4b936fe18ce37c958c1885a8db41b7272a073faded96a11e599555de659eba57b7983ef0795a8a7fb663102e2ca311e4709021eaf64106c77a3137a0e0186f40d882399b74a59fa4a1801e2989fce25b385491
fails = 0
def check(name, ok, extra=''):
    global fails; print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '  ' + str(extra)[:400])); fails += not ok
T = tempfile.mkdtemp()
open(os.path.join(T, 'key.txt'), 'w').write('n=%x\ne=65537\n' % N)
olydb.PROGRAM_KEY = os.path.join(T, 'key.txt')
def sign(msg, d=D, n=N):
    t = olydb.DI_SHA256 + hashlib.sha256(msg).digest(); em = b'\x00\x01' + b'\xff' * (256 - len(t) - 3) + b'\x00' + t
    return pow(int.from_bytes(em, 'big'), d, n).to_bytes(256, 'big').hex().encode()
FILES = {'PaPLoader.xex': b'XEX2' + os.urandom(3000), '415608c3.ini': b'[DllConfig]\r\nTitleID = 0x415608C3\r\n',
         'PaPLoader_DL.xex': b'XEX2' + os.urandom(2000), 'PaPLoader.ini': b'[PaPLoader]\r\nEnabled = 1\r\n'}
ROLE = {v: k for k, v in olydb.LOADER_ROLES.items()}
def bundle(version='1.4.0', files=None, title='415608C3', tamper=None, key=(D, N), extra=None):
    files = dict(files or FILES)
    lines = ['kind=paploader', 'name=PaP Loader', 'version=' + version, 'title=' + title, 'author=V£XNØIR']
    lines += ['file=%s|%s|%d|%s' % (ROLE[n], n, len(b), hashlib.sha256(b).hexdigest()) for n, b in files.items()]
    txt = ('\r\n'.join(lines) + '\r\n').encode()
    sig = sign(txt, *key)
    if tamper: files[tamper] = files[tamper][:-1] + bytes([files[tamper][-1] ^ 1])
    out = [('loader.txt', txt), ('loader.sig', sig)] + list(files.items()) + (extra or [])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for n, b in out: z.writestr(n, b)
    return buf.getvalue()
def run(z, tid='415608C3'):
    return cu.check('loader', tid, 'Call of Duty: Black Ops II', 'x', 'V£XNØIR', 'PaP Loader', [('paploader.zip', z)])
def refused(z, word, tid='415608C3'):
    try: run(z, tid); return False
    except Refused as e: return word in str(e)
stored, notes, meta = run(bundle())
names = [i.filename for i in zipfile.ZipFile(io.BytesIO(stored)).infolist()]
check('a bundle signed with the program key: accepted, stored with olympus.txt and all 6 files, named "PaP Loader 1.4.0"',
      names == ['olympus.txt', 'loader.txt', 'loader.sig', 'PaPLoader.xex', '415608c3.ini', 'PaPLoader_DL.xex', 'PaPLoader.ini'] and meta[2] == 'PaP Loader 1.4.0'
      and b'kind=loader' in zipfile.ZipFile(io.BytesIO(stored)).read('olympus.txt'), (names, meta))
check('one file changed after signing: refused (size / SHA-256)', refused(bundle(tamper='PaPLoader_DL.xex'), 'SHA-256'))
other = (int.from_bytes(os.urandom(255), 'big') | 1, N)
check('signed with any other key: refused', refused(bundle(key=other), 'program-signing key'))
z = bundle(); zz = zipfile.ZipFile(io.BytesIO(z)); parts = {i.filename: zz.read(i) for i in zz.infolist()}
parts['loader.txt'] = parts['loader.txt'].replace(b'version=1.4.0', b'version=9.9.9')
buf = io.BytesIO(); w = zipfile.ZipFile(buf, 'w'); [w.writestr(n, b) for n, b in parts.items()]; w.close()
check('loader.txt edited after signing (version changed): refused', refused(buf.getvalue(), 'program-signing key'))
check('a file loader.txt doesn\'t list: refused', refused(bundle(extra=[('evil.xex', b'XEX2')]), 'doesn\'t list'))
check('a bundle for another game: refused', refused(bundle(title='545407F2'), 'Black Ops II', tid='545407F2'))
f3 = dict(FILES); del f3['PaPLoader_DL.xex']
check('a role missing (no Dash Launch plugin): refused', refused(bundle(files=f3), 'must list exactly'))
zz = zipfile.ZipFile(io.BytesIO(bundle())); buf = io.BytesIO(); w = zipfile.ZipFile(buf, 'w')
[w.writestr(i.filename, zz.read(i)) for i in zz.infolist() if i.filename != 'loader.sig']; w.close()
check('no loader.sig: refused', refused(buf.getvalue(), 'loader.sig'))
cu.ROOT = os.path.join(T, 'db'); os.makedirs(cu.ROOT)
cu.add('loader', 'paploader', stored, meta)
s2, n2, m2 = run(bundle('1.4.1'))
cu.add('loader', 'paploader141', s2, m2)
rows = olydb.read_index(os.path.join(cu.ROOT, 'mods', '415608C3', 'index.txt'))
check('a newer PaP Loader replaces the older one (one loader row, old zip deleted)',
      [r[5] for r in rows if r[1] == 'loader'] == ['PaP Loader 1.4.1'] and not os.path.exists(os.path.join(cu.ROOT, 'mods', '415608C3', '415608C3-paploader.zip')), rows)
check('the index row: kind loader, credit V£XNØIR, sha1 of the stored zip',
      rows[-1][1] == 'loader' and rows[-1][4] == 'V£XNØIR' and rows[-1][2] == hashlib.sha1(s2).hexdigest(), rows)
# through a batch, as the Add batch Action does
bz = io.BytesIO()
with zipfile.ZipFile(bz, 'w') as z:
    z.writestr('batch.txt', 'loader | 415608C3 | Call of Duty: Black Ops II | PaP Loader | V£XNØIR | The loader | loader/paploader-1.5.0.zip | paploader\n')
    z.writestr('loader/paploader-1.5.0.zip', bundle('1.5.0'))
items = add_batch.read_batch(bz.getvalue()); add_batch.check_items(items); add_batch.add_items(items)
rows = olydb.read_index(os.path.join(cu.ROOT, 'mods', '415608C3', 'index.txt'))
check('a batch with a loader item: checked and added, replacing the older one', [r[5] for r in rows if r[1] == 'loader'] == ['PaP Loader 1.5.0'], rows)
shutil.rmtree(T)
print('LOADER TESTS: ALL PASS' if not fails else '%d FAILED' % fails)
sys.exit(1 if fails else 0)
