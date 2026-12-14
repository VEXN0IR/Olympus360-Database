#!/usr/bin/env python3
"""BO2-SR world records: zwr.gg's Black Ops II Easter egg speedrun boards -> bo2sr/wr.txt -> an Olympus 360 package.

  bo2sr_wr.py fetch   [--previous bo2sr/wr.txt] --out wr.txt [--report report.md] [--from-dir DIR]
  bo2sr_wr.py publish --wr wr.txt --repo OWNER/REPO [--work DIR] [--dry-run]

fetch   reads https://zwr.gg/leaderboards/bo2/ee-speedrun/<map>/ for the five maps and writes one line per board:
            WR;<mapname>;<rich|maxis|->;<bank|nobank|->;<players>;<all|xbox|ps|pc>;<ms>;<holders>
        "all" is the board's first place (zwr.gg's Default tab). xbox/ps/pc are the best row marked with that
        platform, when the page marks rows (an icon or class in the Platform cell). A map whose page can't be
        read or parsed keeps its lines from --previous, so a site hiccup never wipes records. --from-dir reads
        saved pages (<map>.html) instead of the web (tests).
publish (GitHub job) packages wr.txt as the Olympus 360 ported mod "BO2-SR World Records" (installs pb\\wr.txt
        into PaP Loader's folder), makes the GitHub release bo2sr-wr-<version>, adds the manifest to the database
        (mods/415608C3, replacing the older version: Olympus offers "Update") and copies wr.txt to bo2sr/wr.txt.
Python 3 standard library only. Read by PaP Loader 1.3.1+ for the BO2-SR speedrun HUD.
"""
import argparse, base64, datetime, html.parser, json, os, re, shutil, subprocess, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MAPS = [('tranzit', 'zm_transit'), ('die-rise', 'zm_highrise'), ('buried', 'zm_buried'),
        ('mob-of-the-dead', 'zm_prison'), ('origins', 'zm_tomb')]
URL = 'https://zwr.gg/leaderboards/bo2/ee-speedrun/%s/'
UA = 'Olympus360-Database BO2-SR world-record reader (once a day; https://github.com/VEXN0IR/Olympus360-Database)'
HEADER = ('BO2-SR world records - zwr.gg Black Ops II Easter egg speedrun boards. Written by the Olympus 360 database\'s '
          'daily job (tools/bo2sr_wr.py); read by PaP Loader 1.3.1+.')
TIME_RE = re.compile(r'^(?:(\d+):)?(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?$')
PLAYERS_RE = re.compile(r'^(Solo|([234]) Players?)$', re.I)
PLAT_RE = re.compile(r'(?<![a-z])(xbox|x360|xb360|xbone|playstation|ps3|ps4|ps5|psn|pc|steam|plutonium)(?![a-z])')
PLAT_OF = {'xbox': 'xbox', 'x360': 'xbox', 'xb360': 'xbox', 'xbone': 'xbox', 'playstation': 'ps', 'ps3': 'ps', 'ps4': 'ps',
           'ps5': 'ps', 'psn': 'ps', 'pc': 'pc', 'steam': 'pc', 'plutonium': 'pc'}


def ms_of(t):
    m = TIME_RE.match(t.strip())
    if not m:
        return 0
    h, mi, s, frac = m.groups()
    ms = ((int(h or 0) * 60 + int(mi)) * 60 + int(s)) * 1000
    if frac:
        ms += int((frac + '00')[:3])
    return ms


def ascii_name(s):
    """holders as PaP Loader passes them on: ASCII letters, digits, space . _ & - only, at most 40"""
    import unicodedata
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode('ascii')
    s = re.sub(r'[^A-Za-z0-9 ._&-]', ' ', s)
    s = re.sub(r' +', ' ', s).strip()
    return s[:40].rstrip() or '?'


def holders(names):
    names = [n for n in names if n]
    return ascii_name(' & '.join(names) if names else '?')      # no commas: PaP Loader's answer uses them


class Page(html.parser.HTMLParser):
    """one zwr.gg board page: rows grouped by (subrecord from the Submit link's base64 JSON, players from the
    "Solo" / "N Player" label before the table)"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.sub, self.players = '-', 0
        self.rows = []                      # (sub, players, rank, ms, [names], platform or '')
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        href = a.get('href') or ''
        if tag == 'a' and '/submit/?' in href:
            q = href.split('?', 1)[1]
            try:
                d = json.loads(base64.b64decode(q + '=' * (-len(q) % 4)).decode('utf-8'))
                self.sub = str(d.get('subrecord') or '-').lower()
            except (ValueError, UnicodeDecodeError):
                pass
        if tag == 'tr':
            self.row = []
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = {'text': '', 'links': [], 'attrs': ''}
            self.row.append(self.cell)
        if self.cell is not None:
            self.cell['attrs'] += ' ' + ' '.join('%s=%s' % (k, v or '') for k, v in attrs if k != 'href').lower()
            if tag == 'a' and '/players/' in href:
                self.cell['links'].append('')

    def handle_data(self, data):
        t = data.strip()
        if self.cell is not None:
            self.cell['text'] += data
            if self.cell['links'] and t:
                self.cell['links'][-1] += t
        elif t:
            m = PLAYERS_RE.match(t)
            if m:
                self.players = 1 if m.group(1).lower() == 'solo' else int(m.group(2))

    def handle_endtag(self, tag):
        if tag in ('td', 'th'):
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.take(self.row)
            self.row = None

    def take(self, cells):
        if not cells or not self.players:
            return
        first = cells[0]['text'].strip()
        if not first.isdigit():
            return
        ti = next((i for i in range(1, len(cells)) if ms_of(cells[i]['text'])), 0)
        if not ti:
            return
        ms, plat = ms_of(cells[ti]['text']), ''
        names = [n.strip() for c in cells[1:ti] for n in c['links'] if n.strip()]
        if not names:                       # no profile links: the text cells between the rank and the time
            names = [c['text'].strip() for c in cells[1:ti] if c['text'].strip()]
        for c in cells[ti + 1:]:            # the Platform column (an icon, a class or a word) comes after the time
            for p in PLAT_RE.findall(c['attrs'] + ' ' + c['text'].lower()):
                plat = plat or PLAT_OF[p]
        if ms:
            self.rows.append((self.sub, self.players, int(first), ms, names, plat))


def side_bank(sub):
    if sub in ('-', '', 'default'):
        return '-', '-'
    side = 'rich' if sub.startswith('richtofen') else 'maxis' if sub.startswith('maxis') else re.sub(r'[^a-z0-9]', '', sub)[:8] or '-'
    return side, 'nobank' if sub.endswith('-nobank') or sub.endswith('nobank') else 'bank'


def lines_for(mapname, page_html):
    p = Page()
    p.feed(page_html)
    best = {}
    for sub, players, rank, ms, names, plat in p.rows:
        side, bank = side_bank(sub)
        for pk in ('all', plat) if plat else ('all',):
            k = (side, bank, players, pk)
            if k not in best or ms < best[k][0]:
                best[k] = (ms, holders(names))
    return ['WR;%s;%s;%s;%d;%s;%d;%s' % ((mapname,) + k + v) for k, v in sorted(best.items())]


def read_lines(path):
    if not path or not os.path.exists(path):
        return []
    return [l.strip() for l in open(path, encoding='ascii', errors='replace') if l.startswith('WR;')]


def fetch(a):
    prev = read_lines(a.previous)
    out, report = [], ['# BO2-SR world records - %s' % datetime.date.today().isoformat(), '']
    for slug, mapname in MAPS:
        try:
            if a.from_dir:
                page = open(os.path.join(a.from_dir, slug + '.html'), encoding='utf-8').read()
            else:
                req = urllib.request.Request(URL % slug, headers={'User-Agent': UA})
                page = urllib.request.urlopen(req, timeout=60).read().decode('utf-8', 'replace')
            got = lines_for(mapname, page)
            if not got:
                raise ValueError('no boards found on the page (has the layout changed?)')
            plats = sorted({l.split(';')[5] for l in got})
            report.append('- %s: %d boards (%s)' % (slug, len(got), ', '.join(plats)))
        except Exception as e:                                  # keep the old lines for this map
            got = [l for l in prev if l.split(';')[1] == mapname]
            report.append('- %s: NOT READ (%s) - kept %d old lines' % (slug, e, len(got)))
        out += got
    open(a.out, 'w', encoding='ascii', newline='\r\n').write('\n'.join([HEADER] + out) + '\n')
    old = set(prev)
    changed = [l for l in out if l not in old]
    report += ['', '%d records, %d new or changed:' % (len(out), len(changed))] + ['    ' + l for l in changed]
    text = '\n'.join(report) + '\n'
    if a.report:
        open(a.report, 'w', encoding='utf-8').write(text)
    print(text)
    return 0


def run(cmd, dry):
    print('+ ' + ' '.join(cmd))
    if not dry:
        subprocess.run(cmd, check=True)


def publish(a):
    work = a.work or os.path.join(os.environ.get('RUNNER_TEMP', '/tmp'), 'bo2srwr')
    shutil.rmtree(work, ignore_errors=True)
    mod, rel = os.path.join(work, 'mod'), os.path.join(work, 'release')
    os.makedirs(os.path.join(mod, 'pb'))
    shutil.copyfile(a.wr, os.path.join(mod, 'pb', 'wr.txt'))
    today = datetime.date.today().strftime('%Y.%m.%d')
    tags = subprocess.run(['git', 'tag', '--list', 'bo2sr-wr-%s*' % today], capture_output=True, text=True, cwd=ROOT).stdout.split()
    if not a.dry_run:
        tags += subprocess.run(['gh', 'release', 'list', '--repo', a.repo, '--limit', '100', '--json', 'tagName', '--jq', '.[].tagName'],
                               capture_output=True, text=True).stdout.split()
    version, n = today, 1
    while 'bo2sr-wr-' + version in tags:
        n += 1
        version = '%s.%d' % (today, n)
    tag = 'bo2sr-wr-' + version
    url = 'https://github.com/%s/releases/download/%s/' % (a.repo, tag)
    py = sys.executable
    run([py, os.path.join(HERE, 'olyport.py'), 'make', '--mod', mod, '--root', 'paploader', '--out', rel, '--release-url', url,
         '--id', 'bo2-sr-world-records', '--version', version, '--titleid', '415608C3', '--game', 'Call of Duty: Black Ops II',
         '--name', 'BO2-SR World Records', '--description',
         'zwr.gg BO2 Easter egg speedrun world records for the BO2-SR speedrun HUD. Updated daily.',
         '--source-platform', 'zwr.gg', '--tool', 'bo2sr_wr.py', '--original-author', 'zwr.gg record holders',
         '--port-author', 'V£XNØIR', '--original-link', 'https://zwr.gg/leaderboards/bo2/ee-speedrun/', '--save', 'any',
         '--warning', 'Needs BO2-SR Speedrun 2.0 and PaP Loader 1.3.1 or newer. Only a text file: pb\\wr.txt in PaP Loader\'s folder.'], False)
    zips = sorted(os.path.join(rel, f) for f in os.listdir(rel) if f.endswith('.zip'))
    run(['gh', 'release', 'create', tag, '--repo', a.repo, '--title', 'BO2-SR World Records ' + version,
         '--notes', 'zwr.gg BO2 Easter egg speedrun records as of %s, for BO2-SR (Olympus 360: Online Database > Mods and Patches > '
         'Call of Duty: Black Ops II).' % version] + zips, a.dry_run)
    run([py, os.path.join(HERE, 'check_upload.py'), 'local', '--kind', 'port', '--titleid', '415608C3', '--game', 'Call of Duty: Black Ops II',
         '--name', 'BO2-SR World Records', '--author', 'V£XNØIR', '--id', 'bo2srwr', '--add', '--download-from', rel,
         os.path.join(rel, 'manifest.json')], False)
    os.makedirs(os.path.join(ROOT, 'bo2sr'), exist_ok=True)
    shutil.copyfile(a.wr, os.path.join(ROOT, 'bo2sr', 'wr.txt'))
    open(os.path.join(work, 'version.txt'), 'w').write(version)
    print('published %s (%s)' % (version, tag))
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    f = sub.add_parser('fetch'); f.add_argument('--previous'); f.add_argument('--out', required=True); f.add_argument('--report')
    f.add_argument('--from-dir', help='read <map>.html from here instead of zwr.gg')
    p = sub.add_parser('publish'); p.add_argument('--wr', required=True); p.add_argument('--repo', required=True)
    p.add_argument('--work'); p.add_argument('--dry-run', action='store_true', help='no gh release (the database files are still written)')
    a = ap.parse_args(argv)
    return fetch(a) if a.cmd == 'fetch' else publish(a)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
