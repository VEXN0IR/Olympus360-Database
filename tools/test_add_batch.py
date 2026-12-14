#!/usr/bin/env python3
"""tests for add_batch.py (no network: gh and the GitHub download are simulated). Created by V£XNØIR.
usage: python3 tools/test_add_batch.py [more batch zips to try]   (a small batch of its own is always tested)"""
import io, os, shutil, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import add_batch, olyport, check_upload as cu  # noqa: E402

ok = 0


def expect(cond, what):
    global ok
    if not cond:
        print('FAIL:', what)
        sys.exit(1)
    ok += 1
    print('PASS:', what)


def fake_github(store):
    """gh replacement: releases kept in store[tag] = {file: bytes}"""
    calls = []

    class R:
        def __init__(self, rc, out=''):
            self.returncode, self.stdout, self.stderr = rc, out, ''

    def gh(*args, check=True):
        calls.append(args)
        if args[:2] == ('release', 'view'):
            return R(0 if args[2] in store else 1)
        if args[:2] == ('release', 'create'):
            store.setdefault(args[2], {})
            return R(0)
        if args[:2] == ('release', 'upload'):
            for p in [a for a in args[3:] if os.path.isfile(a)]:
                store[args[2]][os.path.basename(p)] = open(p, 'rb').read()
            return R(0)
        raise AssertionError(args)

    def fetch(url, dest, limit):
        g = add_batch.RELEASE_URL.match(url)
        data = store.get(g.group(3), {}).get(g.group(4))
        if data is None:
            raise olyport.Refused('%s could not be downloaded (404).' % url)
        import hashlib
        open(dest, 'wb').write(data)
        return len(data), hashlib.sha256(data).hexdigest()
    return gh, fetch, calls


def run(argv):
    old = sys.argv
    sys.argv = ['add_batch.py'] + argv
    try:
        return add_batch.main()
    finally:
        sys.argv = old


def rezip(src, edit):
    """a copy of a batch zip with batch.txt changed by edit(text)"""
    zin = zipfile.ZipFile(src)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zout:
        for zi in zin.infolist():
            b = zin.read(zi)
            if zi.filename.endswith('batch.txt'):
                b = edit(b.decode('utf-8')).encode('utf-8')
            if b is not None:
                zout.writestr(zi.filename, b)
    return buf.getvalue()


def own_batch(td):
    """a small batch without ports: a save package, a .savepatch and an original Xbox save"""
    import hashlib, struct
    sv = bytearray(os.urandom(0xC000))
    sv[:4] = b'CON '
    struct.pack_into('>I', sv, 0x340, 0x971A)
    struct.pack_into('>I', sv, 0x360, 0x5454081A)
    sv[0x411:0x491] = 'Chapter 3'.encode('utf-16-be').ljust(0x80, b'\0')
    sv[0x32C:0x340] = hashlib.sha1(bytes(sv[0x344:0xA000])).digest()
    x1 = lambda t: ('\ufeff' + t + '\r\n').encode('utf-16-le')
    files = {'batch.txt': ('# test batch\n'
                           'save | 5454081A | Bully | Chapter 3 save | me | a test save | s/BullyFile0\n'
                           'cheats | 5454081A | Bully | Money | me | | c/5454081A.savepatch | money1\n'
                           'xbox1save | 5454000E | Grand Theft Auto III | Story | someone | done | x\n').encode(),
             's/BullyFile0': bytes(sv),
             'c/5454081A.savepatch': b'[Max money]\nwrite at 0x10:0098967F\n',
             'x/TitleMeta.xbx': x1('TitleName=Grand Theft Auto III'),
             'x/512AE4822CE8/SaveMeta.xbx': x1('Name=1. THE EXCHANGE'),
             'x/512AE4822CE8/Data.b': os.urandom(2000)}
    zp = os.path.join(td, 'own_batch.zip')
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in files.items():
            z.writestr('my batch/' + n, d)              # inside a top folder, like Windows' "Compressed folder"
    return zp


def main():
    keep = tempfile.mkdtemp()
    zips = [own_batch(keep)] + sys.argv[1:]
    repo_src = os.path.dirname(HERE)
    for zp in zips:
        with tempfile.TemporaryDirectory() as td:
            root = os.path.join(td, 'db')
            shutil.copytree(repo_src, root, ignore=shutil.ignore_patterns('.git', '__pycache__', 'incoming'))
            before = {p: open(os.path.join(root, p), 'rb').read() for p in ('saves/games.txt', 'mods/games.txt')
                      if os.path.exists(os.path.join(root, p))}
            # 1. check only: nothing changes
            expect(run(['check', zp, '--root', root]) == 0, '%s: check passes' % os.path.basename(zp))
            expect(all(open(os.path.join(root, p), 'rb').read() == b for p, b in before.items()), 'check changes nothing')
            # 2. a broken line refuses the whole batch and adds nothing
            bad = os.path.join(td, 'bad.zip')
            open(bad, 'wb').write(rezip(zp, lambda t: t + '\nsave | 545408A7 | Grand Theft Auto V | Wrong game | x | | saves | badid\n'))
            expect(run(['check', bad, '--root', root]) == 1, 'a wrong line refuses the batch')
            expect(run(['add', bad, '--root', root]) == 1, 'add refuses it too')
            expect(all(open(os.path.join(root, p), 'rb').read() == b for p, b in before.items()), 'nothing added after a refusal')
            def drop_field(t):
                ls = t.splitlines()
                i = next(k for k, l in enumerate(ls) if l.strip() and not l.lstrip().startswith('#'))
                ls[i] = ls[i].rsplit('|', 2)[0]
                return '\n'.join(ls) + '\n'
            open(bad, 'wb').write(rezip(zp, drop_field))
            expect(run(['check', bad, '--root', root]) == 1, 'a line with too few fields is refused')
            # 3. add with simulated GitHub: ports' data published, checked back, items added, zip removed
            store = {}
            add_batch.gh, olyport.fetch, calls = fake_github(store)
            inc = os.path.join(root, 'incoming')
            os.makedirs(inc, exist_ok=True)
            zcopy = os.path.join(inc, os.path.basename(zp))
            shutil.copy(zp, zcopy)
            rc = run(['add', zcopy, '--root', root, '--github', '--repo', 'VEXN0IR/Olympus360-Database', '--remove-zip',
                      '--out', os.path.join(td, 'report.md')])
            expect(rc == 0, 'add with GitHub releases passes')
            expect(not os.path.exists(zcopy), 'the zip is removed from incoming/')
            rep = open(os.path.join(td, 'report.md'), encoding='utf-8').read()
            items = add_batch.read_batch(open(zp, 'rb').read())
            for it in items:
                expect(('| %d |' % it.no) in rep, 'line %d is in the report' % it.no)
            ports = [it for it in items if it.kind == 'port']
            if ports:
                expect(any(c[:2] == ('release', 'create') for c in calls), 'missing releases are created')
                expect('downloads and matches' in rep, 'port data is downloaded back and checked')
            # 4. the database has every item, index rows point at real files with the right SHA-1
            import hashlib
            n = 0
            for part in ('saves', 'mods'):
                for tid in os.listdir(os.path.join(root, part)):
                    idx = os.path.join(root, part, tid, 'index.txt')
                    if not os.path.exists(idx):
                        continue
                    for r in cu.olydb.read_index(idx):
                        b = open(os.path.join(root, part, tid, r[0]), 'rb').read()
                        expect(hashlib.sha1(b).hexdigest() == r[2] and str(len(b)) == r[3], '%s/%s/%s matches its index row' % (part, tid, r[0]))
                        n += r[0].split('-', 1)[1].rsplit('.', 1)[0] in {it.item_id for it in items}
            expect(n >= len(items), 'all %d items are in the database (found %d)' % (len(items), n))
            # 5. running the same batch again replaces its own items (no copies)
            rows = sum(len(cu.olydb.read_index(os.path.join(root, p, t, 'index.txt'))) for p in ('saves', 'mods')
                       for t in os.listdir(os.path.join(root, p)) if os.path.exists(os.path.join(root, p, t, 'index.txt')))
            expect(run(['add', zp, '--root', root, '--github', '--repo', 'VEXN0IR/Olympus360-Database']) == 0, 'the same batch again passes')
            rows2 = sum(len(cu.olydb.read_index(os.path.join(root, p, t, 'index.txt'))) for p in ('saves', 'mods')
                        for t in os.listdir(os.path.join(root, p)) if os.path.exists(os.path.join(root, p, t, 'index.txt')))
            expect(rows == rows2, 'no duplicate rows (%d = %d)' % (rows, rows2))
            # 6. a port that downloads from another repo is refused for --github
            if ports:
                expect(run(['add', zp, '--root', root, '--github', '--repo', 'someone/else']) == 1, 'another repo\'s release addresses are refused')
    shutil.rmtree(keep)
    print('ALL %d ADD-BATCH TESTS PASSED' % ok)


if __name__ == '__main__':
    main()
