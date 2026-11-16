"""Route a few leftover connections on a routed HapticKnob board with a simple grid A* router.

Usage: python3 finish_routes.py <board.kicad_pcb> <jobs.json> [--write]
jobs.json: [{"net": "/X", "a": [x, y, ["F.Cu", "B.Cu"]], "b": [x, y, ["F.Cu"]], "width": 0.2}]
Coordinates are board coordinates in mm. New tracks and vias are appended, unlocked, so they can be edited in KiCad.
"""
import sys, os, json, math, heapq, uuid
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sx
BOARD = os.environ.get('HK_BOARD') or sys.argv[1]
MAIN = __name__ == '__main__'
JOBS = json.load(open(sys.argv[2])) if MAIN else []
WRITE = '--write' in sys.argv
CLR, VIA_D, VIA_DRILL, HOLE_CLR = 0.2, 0.6, 0.3, 0.25
LAYERS = ['F.Cu', 'B.Cu']
text = open(BOARD, encoding='utf-8').read()
t = sx.parse(text)[0]
q = lambda s: '"' + s + '"'
def rot(x, y, a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return x * c + y * s, -x * s + y * c
# ---------- collect copper objects: (kind, layers, net, geometry) ----------
objs = []
for fp in sx.find(t, 'footprint'):
    at = sx.find(fp, 'at')[0]; fx, fy = float(at[1]), float(at[2]); fa = float(at[3]) if len(at) > 3 else 0
    for p in sx.find(fp, 'pad'):
        pa = sx.find(p, 'at')[0]; lx, ly = float(pa[1]), float(pa[2]); ang = float(pa[3]) if len(pa) > 3 else 0
        dx, dy = rot(lx, ly, fa); sz = sx.find(p, 'size')[0]; w, h = float(sz[1]), float(sz[2])
        lys = [sx.uq(l) for l in sx.find(p, 'layers')[0][1:]]
        cu = [L for L in LAYERS if L in lys or '*.Cu' in lys]
        net = sx.uq(sx.find(p, 'net')[0][1]) if sx.find(p, 'net') else ''
        drill = sx.find(p, 'drill')
        objs.append(('pad', cu, net, (fx + dx, fy + dy, ang, w, h), bool(drill) or p[2] == 'np_thru_hole', p[2] == 'np_thru_hole'))
    for z in sx.find(fp, 'zone'):
        if sx.find(z, 'keepout'):
            pts = [(float(a[1]), float(a[2])) for a in sx.find(sx.find(sx.find(z, 'polygon')[0], 'pts')[0], 'xy')]
            objs.append(('keepout', LAYERS, '', pts, True, False))
for s in sx.find(t, 'segment'):
    a, b = sx.find(s, 'start')[0], sx.find(s, 'end')[0]
    objs.append(('seg', [sx.uq(sx.find(s, 'layer')[0][1])], sx.uq(sx.find(s, 'net')[0][1]),
                 (float(a[1]), float(a[2]), float(b[1]), float(b[2]), float(sx.find(s, 'width')[0][1])), False, False))
for v in sx.find(t, 'via'):
    a = sx.find(v, 'at')[0]
    objs.append(('via', LAYERS, sx.uq(sx.find(v, 'net')[0][1]), (float(a[1]), float(a[2]), float(sx.find(v, 'size')[0][1])), True, False))
for z in sx.find(t, 'zone'):
    if sx.find(z, 'keepout'):
        pts = [(float(a[1]), float(a[2])) for a in sx.find(sx.find(sx.find(z, 'polygon')[0], 'pts')[0], 'xy')]
        objs.append(('keepout', LAYERS, '', pts, True, False))
ec = [g for g in sx.find(t, 'gr_circle') if sx.uq(sx.find(g, 'layer')[0][1]) == 'Edge.Cuts'][0]
c0 = sx.find(ec, 'center')[0]; e0 = sx.find(ec, 'end')[0]
BCX, BCY = float(c0[1]), float(c0[2]); BR = math.hypot(float(e0[1]) - BCX, float(e0[2]) - BCY)

def dist_field(kind, g, X, Y):
    """Distance from grid points to the object's copper edge (0 inside)."""
    if kind == 'pad':
        x, y, ang, w, h = g
        c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        lx, ly = (X - x) * c - (Y - y) * s, (X - x) * s + (Y - y) * c
        return np.hypot(np.maximum(np.abs(lx) - w / 2, 0), np.maximum(np.abs(ly) - h / 2, 0))
    if kind == 'via':
        x, y, d = g; return np.maximum(np.hypot(X - x, Y - y) - d / 2, 0)
    if kind == 'seg':
        x0, y0, x1, y1, w = g; dx, dy = x1 - x0, y1 - y0; L2 = dx * dx + dy * dy or 1e-9
        u = np.clip(((X - x0) * dx + (Y - y0) * dy) / L2, 0, 1)
        return np.maximum(np.hypot(X - x0 - u * dx, Y - y0 - u * dy) - w / 2, 0)
    if kind == 'keepout':
        from matplotlib.path import Path
        inside = Path(g).contains_points(np.c_[X.ravel(), Y.ravel()]).reshape(X.shape)
        return np.where(inside, 0.0, 99.0)
    raise ValueError(kind)

def route(job, res):
    net, w = job['net'], job.get('width', 0.2)
    (ax, ay, al), (bx, by, bl) = job['a'], job['b']
    m = job.get('margin', 6)
    x0, x1 = min(ax, bx) - m, max(ax, bx) + m; y0, y1 = min(ay, by) - m, max(ay, by) + m
    xs = np.arange(x0, x1, res); ys = np.arange(y0, y1, res); X, Y = np.meshgrid(xs, ys)
    free = {L: np.hypot(X - BCX, Y - BCY) < BR - 0.3 - w / 2 for L in LAYERS}
    via_ok = np.hypot(X - BCX, Y - BCY) < BR - 0.3 - VIA_D / 2
    for kind, lys, onet, g, drilled, npth in objs:
        same = onet == net and kind != 'keepout'
        if kind == 'seg':
            bb = (min(g[0], g[2]) - 2, max(g[0], g[2]) + 2, min(g[1], g[3]) - 2, max(g[1], g[3]) + 2)
        elif kind == 'keepout':
            bb = (min(p[0] for p in g), max(p[0] for p in g), min(p[1] for p in g), max(p[1] for p in g))
        else:
            r = max(g[2:4]) if kind == 'pad' else g[2]; bb = (g[0] - r - 2, g[0] + r + 2, g[1] - r - 2, g[1] + r + 2)
        if bb[1] < x0 or bb[0] > x1 or bb[3] < y0 or bb[2] > y1: continue
        d = dist_field(kind, g, X, Y)
        if not same:
            extra = 0.3 if npth else CLR
            for L in lys: free[L] &= d >= extra + w / 2
            if kind == 'keepout':
                for L in LAYERS: free[L] &= d > 0
            via_ok &= d >= (HOLE_CLR + VIA_D / 2 if drilled else CLR + VIA_D / 2)
            if lys == ['F.Cu'] or lys == ['B.Cu']: pass
        else:
            if drilled and kind in ('via', 'pad'): via_ok &= d >= VIA_D / 2 + 0.05   # no via on top of a same-net hole
    for L in LAYERS: via_ok &= free[L] | False
    H, W = X.shape
    def cell(x, y): return (int(round((y - y0) / res)), int(round((x - x0) / res)))
    sa, sb = cell(ax, ay), cell(bx, by)
    starts = [(L, sa) for L in al]; goals = {(L, sb) for L in bl}
    for L, c in starts + list(goals): free[L][c] = True   # endpoints sit in their own copper
    li = {L: i for i, L in enumerate(LAYERS)}
    INF = 1e18; best = {}; prev = {}; pq = []
    hfun = lambda c: math.hypot(c[0] - sb[0], c[1] - sb[1])
    for st in starts:
        best[st] = 0; heapq.heappush(pq, (hfun(st[1]), 0, st))
    VIA_COST = 25
    steps = [(-1, 0, 1), (1, 0, 1), (0, -1, 1), (0, 1, 1), (-1, -1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (1, 1, 1.414)]
    found = None
    while pq:
        f, g_, node = heapq.heappop(pq)
        if node in goals: found = node; break
        if g_ > best.get(node, INF): continue
        L, (r, c) = node
        nbrs = []
        for dr, dc, cost in steps:
            rr, cc = r + dr, c + dc
            if 0 <= rr < H and 0 <= cc < W and free[L][rr, cc]: nbrs.append(((L, (rr, cc)), cost))
        if via_ok[r, c]:
            for L2 in LAYERS:
                if L2 != L and free[L2][r, c]: nbrs.append(((L2, (r, c)), VIA_COST))
        for nb, cost in nbrs:
            ng = g_ + cost
            if ng < best.get(nb, INF):
                best[nb] = ng; prev[nb] = node; heapq.heappush(pq, (ng + hfun(nb[1]), ng, nb))
    if not found: return None
    path = [found]
    while path[-1] in prev: path.append(prev[path[-1]])
    path.reverse()
    pts = [(L, x0 + c * res, y0 + r * res) for L, (r, c) in path]
    pts[0] = (pts[0][0], ax, ay); pts[-1] = (pts[-1][0], bx, by)
    # string-pull: on each layer run, jump straight to the farthest point still in line of sight
    def clear(L, p, q_):
        n = int(math.hypot(q_[1] - p[1], q_[2] - p[2]) / (res / 2)) + 1
        for i in range(n + 1):
            x = p[1] + (q_[1] - p[1]) * i / n; y = p[2] + (q_[2] - p[2]) * i / n
            r, c = int(round((y - y0) / res)), int(round((x - x0) / res))
            if not (0 <= r < H and 0 <= c < W and free[L][r, c]): return False
        return True
    pulled = [pts[0]]; i = 0
    while i < len(pts) - 1:
        j = i + 1
        k = j
        while k < len(pts) and pts[k][0] == pts[i][0]:
            if clear(pts[i][0], pts[i], pts[k]): j = k
            k += 1
        if pts[j][0] != pts[i][0]: j = i + 1
        pulled.append(pts[j]); i = j
    pts = pulled
    # merge collinear runs
    out, vias = [], []
    run = [pts[0]]
    for p in pts[1:]:
        if p[0] != run[-1][0]:
            vias.append((p[1], p[2])); out.append(run); run = [p]; continue
        if len(run) >= 2:
            (_, x1_, y1_), (_, x2_, y2_) = run[-2], run[-1]
            if abs((x2_ - x1_) * (p[2] - y2_) - (y2_ - y1_) * (p[1] - x2_)) < 1e-9: run[-1] = p; continue
        run.append(p)
    out.append(run)
    segs = [(r_[i][0], r_[i][1], r_[i][2], r_[i + 1][1], r_[i + 1][2]) for r_ in out for i in range(len(r_) - 1)]
    return segs, vias
items = []
for job in (JOBS if MAIN else []):
    res = job.get('res', 0.05)
    r = route(job, res)
    if not r:
        for m in (8, 12):
            job['margin'] = m; r = route(job, res)
            if r: break
    if not r: print('NO ROUTE', job['net'], job['a'][:2], '->', job['b'][:2]); continue
    segs, vias = r
    w_ = job.get('width', 0.2)
    for L, xa, ya, xb, yb in segs: objs.append(('seg', [L], job['net'], (xa, ya, xb, yb, w_), False, False))
    for x, y in vias: objs.append(('via', LAYERS, job['net'], (x, y, VIA_D), True, False))
    length = sum(math.hypot(s[3] - s[1], s[4] - s[2]) for s in segs)
    print(f"routed {job['net']}: {len(segs)} segments, {len(vias)} vias, {length:.1f} mm")
    w = job.get('width', 0.2)
    for L, xa, ya, xb, yb in segs:
        items.append(f'\t(segment (start {xa:.4f} {ya:.4f}) (end {xb:.4f} {yb:.4f}) (width {w}) (layer {q(L)}) (net {q(job["net"])}) (uuid {q(str(uuid.uuid4()))}))')
    for x, y in vias:
        items.append(f'\t(via (at {x:.4f} {y:.4f}) (size {VIA_D}) (drill {VIA_DRILL}) (layers "F.Cu" "B.Cu") (net {q(job["net"])}) (uuid {q(str(uuid.uuid4()))}))')
if WRITE and items:
    i = text.rstrip().rfind(')')
    open(BOARD, 'w', encoding='utf-8', newline='\n').write(text[:i] + '\n'.join(items) + '\n)\n')
    print('wrote', len(items), 'items')
