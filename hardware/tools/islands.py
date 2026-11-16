"""Find nets whose copper is split into islands and write router jobs to join them.

Usage: python3 islands.py <board.kicad_pcb> <jobs.json> [net ...]
Plane nets (filled zones) are skipped.
"""
import sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sx
board, out = sys.argv[1], sys.argv[2]
only = set(sys.argv[3:])
t = sx.parse(open(board, encoding='utf-8').read())[0]
PLANES = {sx.uq(sx.find(z, 'net')[0][1]) for z in sx.find(t, 'zone') if sx.find(z, 'net') and not sx.find(z, 'keepout')}
POWER = {'/VIN_RAW', '/VIN_F', '/VBUCK', '/VBUS', '/MOT_U', '/MOT_V', '/MOT_W', '/BUCK_SW', '/VM'}
def rot(x, y, a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a)); return x * c + y * s, -x * s + y * c
items = {}   # net -> list of dict(kind, layers, pts, geom)
for fp in sx.find(t, 'footprint'):
    at = sx.find(fp, 'at')[0]; fx, fy = float(at[1]), float(at[2]); fa = float(at[3]) if len(at) > 3 else 0
    for p in sx.find(fp, 'pad'):
        if not sx.find(p, 'net'): continue
        n = sx.uq(sx.find(p, 'net')[0][1]); pa = sx.find(p, 'at')[0]
        dx, dy = rot(float(pa[1]), float(pa[2]), fa); sz = sx.find(p, 'size')[0]
        lys = [sx.uq(l) for l in sx.find(p, 'layers')[0][1:]]
        L = ['F.Cu', 'B.Cu'] if '*.Cu' in lys else [l for l in lys if l in ('F.Cu', 'B.Cu')]
        x, y = fx + dx, fy + dy
        items.setdefault(n, []).append(dict(kind='pad', L=L, pts=[(x, y)], g=(x, y, float(pa[3]) if len(pa) > 3 else 0, float(sz[1]), float(sz[2]))))
for s in sx.find(t, 'segment'):
    n = sx.uq(sx.find(s, 'net')[0][1]); a, b = sx.find(s, 'start')[0], sx.find(s, 'end')[0]
    p0, p1 = (float(a[1]), float(a[2])), (float(b[1]), float(b[2]))
    items.setdefault(n, []).append(dict(kind='seg', L=[sx.uq(sx.find(s, 'layer')[0][1])], pts=[p0, p1], g=(*p0, *p1, float(sx.find(s, 'width')[0][1]))))
for v in sx.find(t, 'via'):
    n = sx.uq(sx.find(v, 'net')[0][1]); a = sx.find(v, 'at')[0]
    items.setdefault(n, []).append(dict(kind='via', L=['F.Cu', 'B.Cu'], pts=[(float(a[1]), float(a[2]))], g=(float(a[1]), float(a[2]), float(sx.find(v, 'size')[0][1]))))
def dist(it, x, y):
    k, g = it['kind'], it['g']
    if k == 'pad':
        c, s = math.cos(math.radians(g[2])), math.sin(math.radians(g[2]))
        lx, ly = (x - g[0]) * c - (y - g[1]) * s, (x - g[0]) * s + (y - g[1]) * c
        return math.hypot(max(abs(lx) - g[3] / 2, 0), max(abs(ly) - g[4] / 2, 0))
    if k == 'via': return max(math.hypot(x - g[0], y - g[1]) - g[2] / 2, 0)
    x0, y0, x1, y1, w = g; dx, dy = x1 - x0, y1 - y0; L2 = dx * dx + dy * dy or 1e-12
    u = max(0, min(1, ((x - x0) * dx + (y - y0) * dy) / L2))
    return max(math.hypot(x - x0 - u * dx, y - y0 - u * dy) - w / 2, 0)
def touch(a, b):
    if not set(a['L']) & set(b['L']): return False
    return any(dist(b, *p) < 0.01 for p in a['pts']) or any(dist(a, *p) < 0.01 for p in b['pts'])
jobs = []
for net, its in sorted(items.items()):
    if net in PLANES or (only and net not in only): continue
    par = list(range(len(its)))
    def f(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for i in range(len(its)):
        for j in range(i + 1, len(its)):
            if f(i) != f(j) and touch(its[i], its[j]): par[f(i)] = f(j)
    groups = {}
    for i in range(len(its)): groups.setdefault(f(i), []).append(its[i])
    if len(groups) < 2: continue
    gl = list(groups.values())
    print(net, 'islands:', len(gl), [sorted({i['kind'] for i in g}) for g in gl])
    joined = [gl[0]]; rest = gl[1:]
    while rest:   # Prim: join the nearest island each time
        best = None
        for g in rest:
            for a in [i for j in joined for i in j]:
                for b in g:
                    for pa in a['pts']:
                        for pb in b['pts']:
                            d = math.hypot(pa[0] - pb[0], pa[1] - pb[1])
                            if best is None or d < best[0]: best = (d, g, (pa, a['L']), (pb, b['L']))
        d, g, (pa, la), (pb, lb) = best
        jobs.append(dict(net=net, a=[pa[0], pa[1], la], b=[pb[0], pb[1], lb], width=0.4 if net in POWER else 0.2,
                         margin=max(4, min(8, d / 3)), res=0.05 if d < 15 else 0.1))
        joined.append(g); rest.remove(g)
json.dump(jobs, open(out, 'w'), indent=1)
print(len(jobs), 'jobs')
