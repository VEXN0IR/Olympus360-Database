#!/usr/bin/env python3
"""BO2-SR world records: zwr.gg's Black Ops II Easter egg speedrun boards -> bo2sr/wr.txt -> an Olympus 360 package.

  bo2sr_wr.py fetch   [--previous bo2sr/wr.txt] --out wr.txt [--report report.md] [--from-dir DIR]
  bo2sr_wr.py publish --wr wr.txt --repo OWNER/REPO [--work DIR] [--dry-run]

fetch   reads https://zwr.gg/leaderboards/bo2/ee-speedrun/<map>/ for the five maps and writes one line per board:
            WR;<mapname>;<rich|maxis|->;<bank|nobank|->;<players>;<all|xbox|ps|pc>;<ms>;<holders>
        "all" is the board's first place (zwr.gg's Default tab). xbox/ps/pc are the best row marked with that
        platform, when the page marks rows (an icon or class in the Platform cell). Rows are found by what they hold
        (one rank, a time, the players' profile links), so <div> rows and <table> rows read the same (2026-12-14:
        zwr.gg's rows are not a <table>; the first version only read tables). A map whose page can't be
        read or parsed keeps its lines from --previous, so a site hiccup never wipes records; the report then says
        what came back (HTTP status, size, title, tables, profile links). --from-dir reads saved pages (<map>.html)
        instead of the web (tests); --save-dir keeps the pages read.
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
UA = 'Olympus360-Database BO2-SR world-record reader (4 times a day; https://github.com/VEXN0IR/Olympus360-Database)'
HEADER = ('BO2-SR world records - zwr.gg Black Ops II Easter egg speedrun boards. Written by the Olympus 360 database\'s '
          'daily job (tools/bo2sr_wr.py); read by PaP Loader 1.3.1+.')
TIME_RE = re.compile(r'^(?:(\d+):)?(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?$')
PLAYERS_RE = re.compile(r'^(Solo|1 Player|([234]) ?-?Players?)$', re.I)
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


VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr', 'path', 'use'}
SKIP = {'script', 'style', 'noscript', 'template'}
RANK_RE = re.compile(r'^#?(\d{1,4})(?:st|nd|rd|th|\.)?$', re.I)
TIME_IN_RE = re.compile(r'(?<![\d:.])((?:\d+:)?\d{1,2}:\d{2}(?:\.\d{1,3})?)(?![\d:])')


class Node:
    __slots__ = ('tag', 'attrs', 'kids', 'parent')

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.kids, self.parent = tag, attrs, [], parent


class Tree(html.parser.HTMLParser):
    """the page as a tree (elements and text), whatever its layout: <table> rows or <div> rows alike"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node('#root', {}, None)
        self.cur = self.root
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:                         # script/style/noscript/template text is never board text
            self.skip += 1
            return
        if self.skip:
            return
        n = Node(tag, dict((k, v or '') for k, v in attrs), self.cur)
        self.cur.kids.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        if not self.skip:
            self.cur.kids.append(Node(tag, dict((k, v or '') for k, v in attrs), self.cur))

    def handle_endtag(self, tag):
        if self.skip:
            if tag in SKIP:
                self.skip -= 1
            return
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:                  # close it (and anything left open inside it)
            self.cur = n.parent

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.cur.kids.append(data)


def tokens(node, in_link=None, out=None):
    """document-order tokens: ('sub', subrecord) for a Submit link, ('text', text, link href or None),
    ('player', name) for a /players/ link, ('attrs', 'k=v ...') for every element's attributes but href"""
    out = [] if out is None else out
    for k in node.kids:
        if isinstance(k, str):
            out.append(('text', k.strip(), in_link))
            continue
        href = k.attrs.get('href', '')
        if k.tag == 'a' and '/submit/?' in href:
            q = href.split('?', 1)[1]
            try:
                d = json.loads(base64.b64decode(q + '=' * (-len(q) % 4)).decode('utf-8'))
                out.append(('sub', str(d.get('subrecord') or '-').lower()))
            except (ValueError, UnicodeDecodeError):
                pass
        out.append(('attrs', ' '.join('%s=%s' % (a, v) for a, v in k.attrs.items() if a != 'href').lower()))
        if k.tag == 'a' and '/players/' in href:
            out.append(('player', ''.join(x.strip() + ' ' for x in flat_text(k)).strip()))
            continue
        tokens(k, href if k.tag == 'a' else in_link, out)
    return out


def flat_text(node):
    for k in node.kids:
        if isinstance(k, str):
            yield k
        else:
            yield from flat_text(k)


def time_of(text):
    if ms_of(text):
        return ms_of(text)
    m = TIME_IN_RE.search(text)
    return ms_of(m.group(1)) if m else 0


def row_parts(toks):
    """rank, ms, names, platform of one row's tokens, or None"""
    rank, ms, names, plat, after, other = 0, 0, [], '', False, []
    for t in toks:
        if t[0] == 'player':
            if not ms:
                names.append(t[1])
        elif t[0] == 'text':
            m = RANK_RE.match(t[1])
            if m and not rank and not ms:
                rank = int(m.group(1))
            elif not ms and time_of(t[1]):
                ms, after = time_of(t[1]), True
            elif after:
                other.append(t[1].lower())
        elif t[0] == 'attrs' and t[1]:
            other.append(t[1])
    if not rank or not ms:
        return None
    if not names:                                       # no profile links: the text between the rank and the time
        names = [t[1] for t in toks if t[0] == 'text' and not RANK_RE.match(t[1]) and not time_of(t[1])][:4]
    for p in PLAT_RE.findall(' '.join(other)):
        plat = plat or PLAT_OF[p]
        break
    return rank, ms, names, plat


def counts(node, memo):
    """(ranks, times, players) in a subtree"""
    r = t = p = 0
    for k in node.kids:
        if isinstance(k, str):
            s = k.strip()
            if RANK_RE.match(s):
                r += 1
            elif time_of(s):
                t += 1
        elif k.tag == 'a' and '/players/' in k.attrs.get('href', ''):
            p += 1
        else:
            a, b, c = counts(k, memo)
            r, t, p = r + a, t + b, p + c
    memo[id(node)] = (r, t, p)
    return r, t, p


class Page:
    """one zwr.gg board page. Rows are found by content, not by layout: the smallest element holding one rank, a time
    and a player (a <tr>, or a <div> row - zwr.gg's pages are div rows). Side and bank come from the Submit link's
    base64 JSON before each block; the player count from the "Solo" / "N Player" label before each table."""

    def __init__(self):
        self.rows = []                      # (sub, players, rank, ms, [names], platform or '')

    def feed(self, page):
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))     # unclosed <li>/<p> can nest deep
        t = Tree()
        t.feed(page)
        t.close()
        memo = {}
        counts(t.root, memo)
        state = {'sub': '-', 'players': 0}
        self._walk(t.root, memo, state)

    def _is_row(self, n, memo):
        r, t, p = memo.get(id(n), (0, 0, 0))
        if r != 1 or t < 1:
            return False
        for k in n.kids:                    # the smallest such element
            if not isinstance(k, str):
                kr, kt, kp = memo.get(id(k), (0, 0, 0))
                if kr == 1 and kt >= 1 and (kp >= 1 or p == 0):
                    return False
        return True

    def _walk(self, node, memo, state):
        for k in node.kids:
            if isinstance(k, str):
                m = PLAYERS_RE.match(k.strip())
                if m:
                    state['players'] = 1 if m.group(1).lower() in ('solo', '1 player') else int(m.group(2))
                continue
            href = k.attrs.get('href', '')
            if k.tag == 'a' and '/submit/?' in href:
                for tok in tokens(_wrap(k)):
                    if tok[0] == 'sub':
                        state['sub'] = tok[1]
                continue
            if state['players'] and self._is_row(k, memo):
                got = row_parts(tokens(_wrap(k)))       # the row's own attributes too (data-platform...)
                if got:
                    self.rows.append((state['sub'], state['players']) + got)
                continue
            self._walk(k, memo, state)


def _wrap(n):
    w = Node('#', {}, None)
    w.kids.append(n)
    return w


HINTS = (('cloudflare', 'cloudflare'), ('challenge', 'challenge'), ('captcha', 'captcha'), ('enable javascript', 'javascript'),
         ('__next_data__', 'next.js data'), ('access denied', 'access denied'))


def diagnose(page):
    """one line about a page no board was found on (for the job summary): what came back"""
    low = page.lower()
    title = re.search(r'<title[^>]*>(.*?)</title>', page, re.I | re.S)
    hints = [w for h, w in HINTS if h in low]
    return '%d bytes, title "%s", %d <table>, %d <tr>, %d "/players/" links, "Solo" x%d%s' % (
        len(page), re.sub(r'\s+', ' ', title.group(1)).strip()[:60] if title else '', low.count('<table'), low.count('<tr'),
        low.count('/players/'), page.count('Solo'), ', hints: ' + ', '.join(hints) if hints else '')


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


def get_page(url):
    """the page as text, and 'HTTP <status>, <type>, ' for the report"""
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml',
                                               'Accept-Encoding': 'gzip, deflate', 'Accept-Language': 'en'})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw, enc = r.read(), (r.headers.get('Content-Encoding') or '').lower()
        info = 'HTTP %s, %s%s, ' % (r.status, r.headers.get('Content-Type', '?'), (', ' + enc) if enc else '')
        charset = r.headers.get_content_charset() or 'utf-8'
    if enc == 'gzip':
        import gzip
        raw = gzip.decompress(raw)
    elif enc == 'deflate':
        import zlib
        raw = zlib.decompress(raw, -zlib.MAX_WBITS) if raw[:1] != b'x' else zlib.decompress(raw)
    return raw.decode(charset, 'replace'), info


def fetch(a):
    prev = read_lines(a.previous)
    out, report = [], ['# BO2-SR world records - %s' % datetime.date.today().isoformat(), '']
    for slug, mapname in MAPS:
        try:
            page, info = '', ''
            if a.from_dir:
                page = open(os.path.join(a.from_dir, slug + '.html'), encoding='utf-8').read()
            else:
                page, info = get_page(URL % slug)
            if a.save_dir:                                  # the job keeps the pages as a run artifact (7 days)
                os.makedirs(a.save_dir, exist_ok=True)
                open(os.path.join(a.save_dir, slug + '.html'), 'w', encoding='utf-8').write(page)
            got = lines_for(mapname, page)
            if not got:
                raise ValueError('no boards found on the page: %s%s' % (info, diagnose(page)))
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
    f.add_argument('--save-dir', help='also save each page read as <map>.html here (the job uploads them as an artifact)')
    p = sub.add_parser('publish'); p.add_argument('--wr', required=True); p.add_argument('--repo', required=True)
    p.add_argument('--work'); p.add_argument('--dry-run', action='store_true', help='no gh release (the database files are still written)')
    a = ap.parse_args(argv)
    return fetch(a) if a.cmd == 'fetch' else publish(a)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
