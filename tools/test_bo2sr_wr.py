#!/usr/bin/env python3
"""tests for bo2sr_wr.py: zwr.gg-style pages (saved), fallback to the previous file, the Olympus package (dry run)"""
import base64, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bo2sr_wr  # noqa: E402

FAILS = []


def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok:
        FAILS.append(name)
        print('   ', str(info)[:600])


def submit(map_, sub=None):
    d = {'game': 'bo2', 'record': 'ee-speedrun'}
    if sub:
        d['subrecord'] = sub
    d['map'] = map_
    q = base64.b64encode(json.dumps(d, separators=(',', ':')).encode()).decode()
    return '<a class="btn" href="https://zwr.gg/submit/?%s">Submit Game</a>' % q.rstrip('=') if sub == 'maxis' else \
           '<a class="btn" href="https://zwr.gg/submit/?%s">Submit Game</a>' % q


def table(label, rows):
    out = ['<h4>%s</h4>' % label, '<table><thead><tr><th>Rank</th><th>Players</th><th></th><th>Time</th><th>Platform</th></tr></thead><tbody>']
    for rank, names, t, plat in rows:
        ps = ''.join('<td><a href="/players/%s/" title="View Profile">%s</a></td>' % (base64.b64encode(n.encode()).decode(), n) for n in names)
        icon = '<img src="/static/img/platforms/%s.svg" alt="">' % plat if plat else ''
        out.append('<tr><td>%s</td>%s<td><a href="https://youtu.be/x" title="Video"></a></td><td>%s</td><td>%s</td></tr>' % (rank, ps, t, icon))
    out.append('</tbody></table>')
    return '\n'.join(out)


def block(map_, sub, label, boards):
    tabs = '<ul class="tabs"><li>Default</li><li>PC</li><li>Xbox</li><li>Playstation</li></ul>'
    return '<h3>%s</h3><div>1 2 3 4</div><a>View Rules</a>%s%s%s' % (label, submit(map_, sub), tabs, ''.join(table(l, r) for l, r in boards))


def main():
    td = tempfile.mkdtemp()
    pages = os.path.join(td, 'pages')
    os.makedirs(pages)
    tranzit = '<html><body><h1>EE Speedrun - Tranzit</h1>' + ''.join([
        block('tranzit', 'richtofen', "Richtofen's Side (With Bank)", [
            ('Solo', [(1, ['Frothy Milkshake'], '10:56.15', 'pc'), (2, ['Krule'], '11:48', 'pc'), (3, ['Xbox Guy'], '12:30.5', 'xbox')]),
            ('2 Player', [(1, ['J Dubs', 'Excosis'], '7:25', ''), (2, ['A', 'B'], '1:16:28', 'ps4')])]),
        block('tranzit', 'richtofen-nobank', "Richtofen's Side (No Bank)", [('Solo', [(1, ['SecondaryColors'], '11:50', '')])]),
        block('tranzit', 'maxis', "Maxis's Side (With Bank)", [('Solo', [(1, ['Scottydogs007'], '5:55', ''), (2, ['PCgamer'], '6:00', '')])]),
        block('tranzit', 'maxis-nobank', "Maxis's Side (No Bank)", [('3 Player', [(1, ['Excosis', 'Piiq', 'J Dubs'], '3:56', 'xbox')])]),
    ]) + '</body></html>'
    open(os.path.join(pages, 'tranzit.html'), 'w', encoding='utf-8').write(tranzit)
    motd = '<html><body>' + block('mob-of-the-dead', None, 'EE Speedrun', [
        ('Solo', [(1, ['J Dubs'], '17:46', '')]), ('4 Player', [(1, ['Frothy Milkshake', 'Emrys', 'sable', 'Zo Raptr'], '12:21', '')])]) + '</body></html>'
    open(os.path.join(pages, 'mob-of-the-dead.html'), 'w', encoding='utf-8').write(motd)
    origins = '<html><body>' + block('origins', None, 'EE Speedrun', [('2 Player', [(1, ['canceladopelamãe', 'Dank Slushie'], '29:44', '')])]) + '</body></html>'
    open(os.path.join(pages, 'origins.html'), 'w', encoding='utf-8').write(origins)
    open(os.path.join(pages, 'die-rise.html'), 'w', encoding='utf-8').write('<html><body>Maintenance</body></html>')
    prev = os.path.join(td, 'prev.txt')
    open(prev, 'w', newline='\r\n').write('header\nWR;zm_highrise;rich;bank;1;all;279000;bink\nWR;zm_buried;rich;bank;1;all;499000;JettLag\n'
                                          'WR;zm_transit;maxis;bank;1;all;999000;old\n')
    out, rep = os.path.join(td, 'wr.txt'), os.path.join(td, 'report.md')
    rc = bo2sr_wr.main(['fetch', '--previous', prev, '--out', out, '--report', rep, '--from-dir', pages])
    raw = open(out, 'rb').read()
    lines = raw.decode('ascii').split('\r\n')
    wr = [l for l in lines if l.startswith('WR;')]
    check('fetch: exit 0, CRLF ASCII file starting with the header', rc == 0 and lines[0] == bo2sr_wr.HEADER and b'\r\n' in raw, lines[:2])
    want = {
        'WR;zm_transit;rich;bank;1;all;656150;Frothy Milkshake',
        'WR;zm_transit;rich;bank;1;pc;656150;Frothy Milkshake',
        'WR;zm_transit;rich;bank;1;xbox;750500;Xbox Guy',
        'WR;zm_transit;rich;bank;2;all;445000;J Dubs & Excosis',
        'WR;zm_transit;rich;bank;2;ps;4588000;A & B',
        'WR;zm_transit;rich;nobank;1;all;710000;SecondaryColors',
        'WR;zm_transit;maxis;bank;1;all;355000;Scottydogs007',
        'WR;zm_transit;maxis;nobank;3;all;236000;Excosis & Piiq & J Dubs',
        'WR;zm_transit;maxis;nobank;3;xbox;236000;Excosis & Piiq & J Dubs',
        'WR;zm_prison;-;-;1;all;1066000;J Dubs',
        'WR;zm_prison;-;-;4;all;741000;Frothy Milkshake & Emrys & sable & Zo Ra',
        'WR;zm_tomb;-;-;2;all;1784000;canceladopelamae & Dank Slushie',
    }
    check('fetch: every board read: sides and banks from the Submit links (padded or not), players from the labels, '
          'first place = all, best Xbox/PS/PC row from the platform icon, h:mm:ss times, names cleaned to ASCII (40 max)',
          want <= set(wr), sorted(set(wr) ^ want))
    check('fetch: a player name with "PC" in it is not a platform', not any(';pc;' in l and 'Scotty' in l for l in wr), wr)
    check('fetch: a page without boards (die-rise) keeps its old lines; a missing page (buried) keeps its old lines',
          'WR;zm_highrise;rich;bank;1;all;279000;bink' in wr and 'WR;zm_buried;rich;bank;1;all;499000;JettLag' in wr, wr)
    r = open(rep, encoding='utf-8').read()
    check('fetch: the report says which maps were read and which were kept, and lists the changed records',
          'die-rise: NOT READ' in r and 'buried: NOT READ' in r and 'tranzit: 9 boards' in r and 'zm_transit;maxis;bank;1;all;355000' in r, r)
    rc = bo2sr_wr.main(['fetch', '--previous', out, '--out', out + '2', '--from-dir', pages])
    check('fetch: the same pages again give the same file byte for byte (no new release)', open(out + '2', 'rb').read() == raw)
    # PaP Loader reads 8 fields, holders without ; , / | =
    check('every line has 8 fields and nothing PaP Loader would refuse',
          all(len(l.split(';')) == 8 and not any(c in l.split(';')[7] for c in ',/|=') and int(l.split(';')[6]) > 0 for l in wr), wr)

    # publish, dry run, in a copy of the database
    db = os.path.join(td, 'db')
    shutil.copytree(os.path.dirname(HERE), db, ignore=shutil.ignore_patterns('.git', '__pycache__'))
    work = os.path.join(td, 'work')
    p = subprocess.run([sys.executable, os.path.join(db, 'tools', 'bo2sr_wr.py'), 'publish', '--wr', out, '--repo', 'VEXN0IR/Olympus360-Database',
                        '--work', work, '--dry-run'], capture_output=True, text=True, cwd=db)
    ver = open(os.path.join(work, 'version.txt')).read() if os.path.exists(os.path.join(work, 'version.txt')) else ''
    man = os.path.join(db, 'mods', '415608C3', '415608C3-bo2srwr.json')
    m = json.load(open(man, encoding='utf-8')) if os.path.exists(man) else {}
    idx = open(os.path.join(db, 'mods', '415608C3', 'index.txt'), encoding='utf-8').read() if os.path.exists(os.path.join(db, 'mods', '415608C3', 'index.txt')) else ''
    check('publish (dry run): a paploader port "BO2-SR World Records" with pb/wr.txt, release URL bo2sr-wr-<date>, in the index, wr.txt kept',
          p.returncode == 0 and m.get('root') == 'paploader' and m.get('id') == 'bo2-sr-world-records' and m.get('version') == ver
          and ('bo2sr-wr-' + ver) in json.dumps(m) and '415608C3-bo2srwr.json' in idx
          and open(os.path.join(db, 'bo2sr', 'wr.txt'), 'rb').read() == raw, (p.stdout[-1500:], p.stderr[-1500:]))
    zips = [f for f in os.listdir(os.path.join(work, 'release')) if f.endswith('.zip')] if os.path.isdir(os.path.join(work, 'release')) else []
    import zipfile
    zf = zipfile.ZipFile(os.path.join(work, 'release', zips[0])) if zips else None
    check('publish: the release zip holds pb/wr.txt, byte for byte', zf is not None and zf.read('pb/wr.txt') == raw, zips)
    shutil.rmtree(td)
    print('ALL BO2-SR WR TESTS PASSED' if not FAILS else '%d FAILED' % len(FAILS))
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
