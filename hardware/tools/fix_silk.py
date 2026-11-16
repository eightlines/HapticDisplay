"""Tidy silkscreen on the routed board: move visible reference labels clear of other silk,
pads and the board edge, and drop footprint silk lines that fall outside the board.

Usage: python3 fix_silk.py <board.kicad_pcb>
"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sx
path = sys.argv[1]
t = sx.parse(open(path, encoding='utf-8').read())[0]
ec = [g for g in sx.find(t, 'gr_circle') if sx.uq(sx.find(g, 'layer')[0][1]) == 'Edge.Cuts'][0]
c0, e0 = sx.find(ec, 'center')[0], sx.find(ec, 'end')[0]
BCX, BCY = float(c0[1]), float(c0[2]); BR = math.hypot(float(e0[1]) - BCX, float(e0[2]) - BCY)
def rot(x, y, a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a)); return x * c + y * s, -x * s + y * c
boxes = []    # (x0, y0, x1, y1, owner) on the top side: pads and silk graphics
labels = []   # (footprint, property node, fx, fy, fa)
removed = 0
for fp in sx.find(t, 'footprint'):
    if sx.find(fp, 'layer')[0][1] != '"F.Cu"': continue
    at = sx.find(fp, 'at')[0]; fx, fy = float(at[1]), float(at[2]); fa = float(at[3]) if len(at) > 3 else 0
    ref = [sx.uq(p[2]) for p in sx.find(fp, 'property') if sx.uq(p[1]) == 'Reference'][0]
    for p in sx.find(fp, 'pad'):
        lys = [sx.uq(l) for l in sx.find(p, 'layers')[0][1:]]
        if not any(l in ('F.Cu', '*.Cu') for l in lys): continue
        pa = sx.find(p, 'at')[0]; dx, dy = rot(float(pa[1]), float(pa[2]), fa); sz = sx.find(p, 'size')[0]
        r = max(float(sz[1]), float(sz[2])) / 2
        boxes.append((fx + dx - r, fy + dy - r, fx + dx + r, fy + dy + r, ref))
    keep = []
    for it in fp:
        if isinstance(it, list) and it[0] in ('fp_line', 'fp_arc', 'fp_rect', 'fp_circle', 'fp_poly') and sx.find(it, 'layer') and sx.uq(sx.find(it, 'layer')[0][1]) == 'F.SilkS':
            pts = [(float(s[1]), float(s[2])) for k in ('start', 'end', 'mid', 'center') for s in sx.find(it, k)]
            for pl in sx.find(it, 'pts'): pts += [(float(xy[1]), float(xy[2])) for xy in sx.find(pl, 'xy')]
            wp = [(fx + rot(x, y, fa)[0], fy + rot(x, y, fa)[1]) for x, y in pts]
            if any(math.hypot(x - BCX, y - BCY) > BR - 0.15 for x, y in wp): removed += 1; continue
            xs = [p[0] for p in wp]; ys = [p[1] for p in wp]
            boxes.append((min(xs) - 0.1, min(ys) - 0.1, max(xs) + 0.1, max(ys) + 0.1, ref))
        keep.append(it)
    fp[:] = keep
    for pr in sx.find(fp, 'property'):
        if sx.uq(pr[1]) == 'Reference' and not sx.find(pr, 'hide') and sx.uq(sx.find(pr, 'layer')[0][1]) == 'F.SilkS':
            labels.append((ref, pr, fx, fy, fa))
for g in sx.find(t, 'gr_text'):
    if sx.uq(sx.find(g, 'layer')[0][1]) != 'F.SilkS': continue
    a = sx.find(g, 'at')[0]; x, y = float(a[1]), float(a[2]); n = len(sx.uq(g[1]))
    boxes.append((x - n * 0.45, y - 0.6, x + n * 0.45, y + 0.6, 'text'))
def lbox(x, y, txt, size):
    w = len(txt) * size * 0.9 + 0.4; h = size + 0.5
    return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
def hit(b, o): return b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3]
placed = []
moved = 0
for ref, pr, fx, fy, fa in sorted(labels, key=lambda l: l[0]):
    size = float(sx.find(sx.find(sx.find(pr, 'effects')[0], 'font')[0], 'size')[0][1])
    own = [b for b in boxes if b[4] == ref]
    ox0 = min(b[0] for b in own); oy0 = min(b[1] for b in own); ox1 = max(b[2] for b in own); oy1 = max(b[3] for b in own)
    cx, cy = (ox0 + ox1) / 2, (oy0 + oy1) / 2
    g = size / 2 + 0.35
    cands = [(cx, oy0 - g), (cx, oy1 + g), (ox0 - len(ref) * size * 0.36 - 0.35, cy), (ox1 + len(ref) * size * 0.36 + 0.35, cy)]
    cands += [(cx + dx, cy + dy) for dx, dy in ((-2.2, -1.6), (2.2, -1.6), (-2.2, 1.6), (2.2, 1.6), (0, -2.4), (0, 2.4), (-3, 0), (3, 0))]
    cands += [(cx + r_ * math.cos(k * math.pi / 8), cy + r_ * math.sin(k * math.pi / 8)) for r_ in (1.8, 2.3, 2.8, 3.4) for k in range(16)]
    a0 = sx.find(pr, 'at')[0]; cur = rot(float(a0[1]), float(a0[2]), fa); cands.insert(0, (fx + cur[0], fy + cur[1]))
    for i, (x, y) in enumerate(cands):
        b = lbox(x, y, ref, size)
        if any(math.hypot(px - BCX, py - BCY) > BR - 0.3 for px in (b[0], b[2]) for py in (b[1], b[3])): continue
        if any(hit(b, o) for o in boxes) or any(hit(b, o) for o in placed): continue
        lx, ly = x - fx, y - fy
        c, s = math.cos(math.radians(fa)), math.sin(math.radians(fa))
        ux, uy = lx * c - ly * s, lx * s + ly * c        # back to footprint-local coordinates
        a0[1], a0[2] = f'{ux:.3f}', f'{uy:.3f}'
        if len(a0) > 3: a0[3] = f'{fa:g}'
        placed.append(b); moved += i > 0
        break
    else:
        print('no clear spot for', ref)
open(path, 'w', encoding='utf-8', newline='\n').write(sx.dump(t) + '\n')
print(f'silk lines removed: {removed}, labels moved: {moved}')
