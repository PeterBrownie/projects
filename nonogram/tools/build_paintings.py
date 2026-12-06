"""Builds nonogram/paintings.json, the painting puzzles.

Usage:
    python3 nonogram/tools/build_paintings.py nonogram/paintings.json

Each painting's pixels come from a JSON file in tools/art/ saved by
tools/pixel-art.html (w, h and base64 RGB pixels). Its title, artist and year
become the puzzle's "credit", and originals/<id>.jpg, when present (made by
tools/fetch_original.py), its "original", shown by "Show the painting".

Each painting in PAINTINGS is cut into sections (cols and rows are section
widths and heights, in pixels, summing to the painting's size), and each
section gives one board. Its pixels are placed along the section's main
color contrast in OKLab (section_values: light against dark, one hue
against another, or a mix) and split at Otsu's threshold (kept to cuts
that fill 20-80% of the board when any do), the darker side filled. A
board that a line-by-line solver can't finish is nudged by flipping the
squares whose values sit closest to the threshold, favoring flips that
agree with their neighbors, until it can. So every board has one
solution, reachable without guessing, and the picture changes as little
as possible.

Output version 2: boards[section] is one hex string. (Version 1 had three,
red, green and blue; the game migrates progress from it.)
"""
import sys, os, json, base64

# Puzzle N in the game is the Nth entry. Sections run left to right, then
# top to bottom. Keep sides at 16 or less so boards fit on a phone.
# Players' progress is keyed by id and section index: give each new painting
# a new id, and never change a published painting's cuts or pixels (or the
# board rule below) without thinking about saved progress.
ART = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'art')

PAINTINGS = [
    # Johannes Wilhjelm, 1910 (public domain), from Wikimedia Commons.
    {'id': 'p9', 'name': 'Skagens gamle kirke. Nat', 'art': 'skagens-gamle-kirke.json',
     'cols': [15] * 7, 'rows': [15] * 5},
    # Vincent van Gogh, 1888 (public domain), National Gallery of Art via Wikimedia Commons.
    {'id': 'p10', 'name': 'Farmhouse in Provence', 'art': 'farmhouse-in-provence.json',
     'cols': [15] * 7, 'rows': [15, 15, 15, 15, 10, 10]},
    # Claude Monet, 1873 (public domain), National Gallery of Art; pixels from the Rawpixel copy on Commons.
    {'id': 'p11', 'name': "The Artist's Garden in Argenteuil", 'art': 'monet-garden.json',
     'cols': [15] * 6 + [10], 'rows': [15] * 5},
    # Claude Monet, 1875 (public domain), National Gallery of Art via Google Art Project on Commons.
    {'id': 'p12', 'name': 'Woman with a Parasol', 'art': 'woman-with-parasol.json',
     'cols': [15] * 4, 'rows': [15] * 5},
    # Claude Monet, 1884 (public domain), Art Institute of Chicago; Rawpixel copy on Commons.
    {'id': 'p13', 'name': 'Bordighera', 'art': 'monet-nature.json',
     'cols': [15] * 5, 'rows': [15] * 4},
    # Georges Gaudion (1885-1942, public domain), Musee du Pays rabastinois, photo on Commons.
    {'id': 'p14', 'name': 'Still Life with Apples', 'art': 'huile-sur-toile.json',
     'cols': [15] * 5, 'rows': [15] * 4},
]

# Ids of removed paintings (the Minecraft ones). Old progress under them may
# still sit in players' localStorage, so they must never be used again.
RETIRED = {'p1', 'p2', 'p3', 'p4', 'p5', 'p6', 'p7', 'p8'}

def solve_line(clue, cells):
    n, k = len(cells), len(clue)
    zeros = [0] * (n + 1)
    for i in range(n): zeros[i + 1] = zeros[i] + (1 if cells[i] == 0 else 0)
    def can_block(i, L):
        return i + L <= n and zeros[i + L] - zeros[i] == 0 and (i + L == n or cells[i + L] != 1)
    S = [[False] * (k + 1) for _ in range(n + 2)]
    S[n][k] = S[n + 1][k] = True
    for i in range(n - 1, -1, -1):
        for j in range(k, -1, -1):
            ok = cells[i] != 1 and S[i + 1][j]
            if not ok and j < k and can_block(i, clue[j]): ok = S[i + clue[j] + 1][j + 1]
            S[i][j] = ok
    if not S[0][0]: return None
    R = [[False] * (k + 1) for _ in range(n + 2)]; R[0][0] = True
    cf = [0] * n; ce = [0] * n
    for i in range(n):
        for j in range(k + 1):
            if not R[i][j] or not S[i][j]: continue
            if cells[i] != 1 and S[i + 1][j]: ce[i] = 1; R[i + 1][j] = True
            if j < k and can_block(i, clue[j]):
                e = i + clue[j]
                if S[e + 1][j + 1]:
                    for t in range(i, e): cf[t] = 1
                    if e < n: ce[e] = 1
                    R[e + 1][j + 1] = True
    return [1 if cf[i] and not ce[i] else 0 if ce[i] and not cf[i] else -1 for i in range(n)]

def clue_of(line):
    out, run = [], 0
    for v in line:
        if v: run += 1
        elif run: out.append(run); run = 0
    if run: out.append(run)
    return out

def clues(w, h, b):
    rows = [clue_of(b[r * w:(r + 1) * w]) for r in range(h)]
    cols = [clue_of([b[r * w + c] for r in range(h)]) for c in range(w)]
    return rows, cols

def unknowns(w, h, b):
    """Cells a line-by-line solver leaves undecided (empty set = solvable)."""
    rows, cols = clues(w, h, b)
    g = [-1] * (w * h); dr = [1] * h; dc = [1] * w; prog = True
    while prog:
        prog = False
        for r in range(h):
            if not dr[r]: continue
            dr[r] = 0; line = g[r * w:(r + 1) * w]; res = solve_line(rows[r], line)
            for c in range(w):
                if line[c] == -1 and res[c] != -1: g[r * w + c] = res[c]; dc[c] = 1; prog = True
        for c in range(w):
            if not dc[c]: continue
            dc[c] = 0; line = [g[r * w + c] for r in range(h)]; res = solve_line(cols[c], line)
            for r in range(h):
                if line[r] == -1 and res[r] != -1: g[r * w + c] = res[r]; dr[r] = 1; prog = True
    return [i for i in range(w * h) if g[i] == -1]

def otsu(vals):
    xs = sorted(set(vals))
    if len(xs) == 1: return None
    # Otsu's cut (most between-class variance), kept to cuts that fill
    # 20-80% of the board when any do, so one stray bright pixel can't
    # leave a board nearly empty.
    n = len(vals)
    cands = []
    for a, b in zip(xs, xs[1:]):
        t = (a + b) / 2
        lo = [v for v in vals if v <= t]; hi = [v for v in vals if v > t]
        m0 = sum(lo) / len(lo); m1 = sum(hi) / len(hi)
        cands.append((len(lo) * len(hi) / n / n * (m1 - m0) ** 2, t, len(hi) / n))
    ok = [c for c in cands if 0.2 <= c[2] <= 0.8] or cands
    return max(ok)[1]

def oklab(rgb):
    """An sRGB pixel (0-255) in OKLab."""
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def section_values(pixels):
    """Each pixel's place (0-1) along the section's main color contrast.

    The pixels go into OKLab, where distance follows how different colors
    look, and are projected onto their principal axis: the direction in
    which the section's colors differ most, whether that is light against
    dark, one hue against another, or a mix. So one board carries the
    section's lightness and color at once. None when the section is flat.
    """
    lab = [oklab(p) for p in pixels]
    n = len(lab)
    mean = [sum(c[i] for c in lab) / n for i in range(3)]
    d = [[c[i] - mean[i] for i in range(3)] for c in lab]
    cov = [[sum(v[i] * v[j] for v in d) / n for j in range(3)] for i in range(3)]
    # Power iteration from the lightness axis: deterministic, and on a
    # section with no strong color contrast it stays near light/dark.
    v = [1.0, 0.0, 0.0]
    for _ in range(100):
        u = [sum(cov[i][j] * v[j] for j in range(3)) for i in range(3)]
        norm = sum(x * x for x in u) ** 0.5
        if norm < 1e-12:
            return None
        v = [x / norm for x in u]
    proj = [sum(x[i] * v[i] for i in range(3)) for x in d]
    lo, hi = min(proj), max(proj)
    if hi - lo < 1e-6:
        return None
    return [(x - lo) / (hi - lo) for x in proj], [c[0] for c in lab]


def section_board(w, h, pixels):
    """The section's board: its pixels split in two by their main color
    contrast (section_values) at Otsu's threshold, the darker side filled."""
    sv = section_values(pixels)
    if sv is None:  # a flat section: one solid board
        return [1] * (w * h), 0
    s, light = sv
    t = otsu(s)
    b = [1 if v > t else 0 for v in s]
    on = [light[i] for i in range(w * h) if b[i]]
    off = [light[i] for i in range(w * h) if not b[i]]
    if on and off and sum(on) / len(on) > sum(off) / len(off):
        s = [1 - v for v in s]; t = 1 - t
        b = [1 - x for x in b]
    flips = 0
    def cost(i):
        r, c = divmod(i, w)
        nb = [b[j] for j in (i - w if r else None, i + w if r < h - 1 else None, i - 1 if c else None, i + 1 if c < w - 1 else None) if j is not None]
        agree_after = sum(1 for x in nb if x != b[i]) / len(nb)  # flipping makes these agree
        return abs(s[i] - t) + 0.12 * (1 - 2 * agree_after)
    unk = unknowns(w, h, b)
    while unk:
        U = len(unk)
        best = None
        for i in sorted(unk, key=cost)[:24]:
            b[i] ^= 1
            u2 = len(unknowns(w, h, b))
            b[i] ^= 1
            if u2 < U:
                score = (U - u2) / (max(cost(i), 0) + 0.05)
                if best is None or score > best[0]: best = (score, i)
        i = best[1] if best else min(unk, key=cost)
        b[i] ^= 1; flips += 1
        unk = unknowns(w, h, b)
        if flips > w * h // 3: raise SystemExit('could not make solvable')
    if sum(b) == 0: b = [1] * (w * h)
    return b, flips

def to_hex_bits(b):
    b = b + [0] * (-len(b) % 4)
    return ''.join('%x' % (b[i] << 3 | b[i + 1] << 2 | b[i + 2] << 1 | b[i + 3]) for i in range(0, len(b), 4))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def art_extras(p):
    """credit and original for a painting."""
    with open(os.path.join(ART, p['art'])) as f:
        d = json.load(f)
    credit = d.get('name') or p['name']
    if d.get('artist'): credit += ' by ' + d['artist']
    if d.get('year'): credit += ', ' + d['year']
    out = {'credit': credit}
    if os.path.exists(os.path.join(ROOT, 'originals', p['id'] + '.jpg')):
        out['original'] = 'originals/' + p['id'] + '.jpg'
    return out


def source_pixels(p):
    """(w, h, px) for a painting, px[x, y] an (r, g, b) tuple."""
    with open(os.path.join(ART, p['art'])) as f:
        d = json.load(f)
    W, H, raw = d['w'], d['h'], base64.b64decode(d['pixels'])
    if len(raw) != W * H * 3:
        raise SystemExit('%s: %d bytes of pixels for %dx%d' % (p['name'], len(raw), W, H))
    return W, H, {(i % W, i // W): tuple(raw[i * 3:i * 3 + 3]) for i in range(W * H)}


def main():
    out = sys.argv[1]
    ids = [p['id'] for p in PAINTINGS]
    if len(set(ids)) != len(ids):
        raise SystemExit('two paintings share an id')
    if RETIRED & set(ids):
        raise SystemExit('retired id reused: ' + ', '.join(sorted(RETIRED & set(ids))))
    puzzles = []
    for p in PAINTINGS:
        W, H, px = source_pixels(p)
        if sum(p['cols']) != W or sum(p['rows']) != H:
            raise SystemExit('%s is %dx%d; its sections cover %dx%d' % (p['name'], W, H, sum(p['cols']), sum(p['rows'])))
        secs, total_flips = [], 0
        y0 = 0
        for sh in p['rows']:
            x0 = 0
            for sw in p['cols']:
                b, flips = section_board(sw, sh, [px[x0 + x, y0 + y] for y in range(sh) for x in range(sw)])
                assert not unknowns(sw, sh, b)
                total_flips += flips
                secs.append(to_hex_bits(b))
                x0 += sw
            y0 += sh
        pixels = bytes(v for y in range(H) for x in range(W) for v in px[x, y])
        puzzles.append({'id': p['id'], 'source': p['name'], 'w': W, 'h': H,
                        'cols': p['cols'], 'rows': p['rows'],
                        'pixels': base64.b64encode(pixels).decode(), 'boards': secs, **art_extras(p)})
        print('%s: %dx%d, %d sections, %d squares flipped' % (p['name'], W, H, len(secs), total_flips))
    with open(out, 'w') as f:
        json.dump({'version': 2, 'puzzles': puzzles}, f, separators=(',', ':'))


main()
