"""Add ground pours on the outer layers and ground stitching vias, remove vias used on one layer only.

Usage: python3 add_pours.py <board.kicad_pcb>
Zones are written unfilled: fill them in KiCad (press B) and save.
"""
import sys, os, math, uuid
os.environ['HK_BOARD'] = sys.argv[1]
sys.argv = sys.argv[:1]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import finish_routes as fr
import sx
t, text = fr.t, fr.text
q = lambda s: '"' + s + '"'
# 1. vias that only join tracks on one layer, with no pad or plane behind them
PLANES = {sx.uq(sx.find(z, 'net')[0][1]) for z in sx.find(t, 'zone') if sx.find(z, 'net') and not sx.find(z, 'keepout')}
drop = []
for v in sx.find(t, 'via'):
    net = sx.uq(sx.find(v, 'net')[0][1])
    if net in PLANES: continue
    a = sx.find(v, 'at')[0]; x, y = float(a[1]), float(a[2])
    layers = set()
    for s in sx.find(t, 'segment'):
        if sx.uq(sx.find(s, 'net')[0][1]) != net: continue
        for e in ('start', 'end'):
            p = sx.find(s, e)[0]
            if math.hypot(float(p[1]) - x, float(p[2]) - y) < 0.01: layers.add(sx.uq(sx.find(s, 'layer')[0][1]))
    on_pad = False
    for fp in sx.find(t, 'footprint'):
        at = sx.find(fp, 'at')[0]; fx, fy = float(at[1]), float(at[2]); fa = float(at[3]) if len(at) > 3 else 0
        for pd in sx.find(fp, 'pad'):
            if sx.find(pd, 'net') and sx.uq(sx.find(pd, 'net')[0][1]) == net:
                pa = sx.find(pd, 'at')[0]; dx, dy = fr.rot(float(pa[1]), float(pa[2]), fa)
                if math.hypot(fx + dx - x, fy + dy - y) < 0.5: on_pad = True
    if len(layers) < 2 and not on_pad: drop.append(v)   # a via on a pad joins that pad to the other layer
t[:] = [i for i in t if not any(i is d for d in drop)]
print('removed single-layer vias:', len(drop))
# 2. stitching vias on a grid wherever a GND via fits
res = 0.1
xs = np.arange(fr.BCX - fr.BR, fr.BCX + fr.BR, res); ys = np.arange(fr.BCY - fr.BR, fr.BCY + fr.BR, res)
X, Y = np.meshgrid(xs, ys)
ok = np.hypot(X - fr.BCX, Y - fr.BCY) < fr.BR - 1.2
for kind, lys, onet, g, drilled, npth in fr.objs:
    d = fr.dist_field(kind, g, X, Y)
    if kind == 'keepout':
        xs_ = [a for a, b in g]; ys_ = [b for a, b in g]
        ok &= ~((X > min(xs_) - 0.9) & (X < max(xs_) + 0.9) & (Y > min(ys_) - 0.9) & (Y < max(ys_) + 0.9)); continue
    if onet == '/GND' and not drilled: continue
    need = 0.3 + (0.35 if drilled else 0.25)
    ok &= d >= need
# keep stitching out from under the motor's centre (encoder) and the module body
ok &= np.hypot(X - fr.BCX, Y - fr.BCY) > 6
# also leave room around footprints' bodies for rework: skip cells inside any courtyard
for fp in sx.find(t, 'footprint'):
    if sx.find(fp, 'layer')[0][1] != '"F.Cu"': continue
    at = sx.find(fp, 'at')[0]; fx, fy = float(at[1]), float(at[2]); fa = float(at[3]) if len(at) > 3 else 0
    pts = []
    for it in fp:
        if isinstance(it, list) and it[0].startswith('fp_') and sx.find(it, 'layer') and sx.uq(sx.find(it, 'layer')[0][1]) == 'F.CrtYd':
            for k in ('start', 'end'):
                for s in sx.find(it, k): pts.append(fr.rot(float(s[1]), float(s[2]), fa))
    if not pts: continue
    ref = [sx.uq(p[2]) for p in sx.find(fp, 'property') if sx.uq(p[1]) == 'Reference'][0]
    if ref.startswith(('H', 'TP')): continue
    x0 = fx + min(p[0] for p in pts); x1 = fx + max(p[0] for p in pts); y0 = fy + min(p[1] for p in pts); y1 = fy + max(p[1] for p in pts)
    ok &= ~((X > x0) & (X < x1) & (Y > y0) & (Y < y1))
vias = []
SP = 3.0
for r in range(ok.shape[0]):
    for c in range(ok.shape[1]):
        if not ok[r, c]: continue
        x, y = xs[c], ys[r]
        if all(math.hypot(x - a, y - b) >= SP for a, b in vias): vias.append((x, y))
print('stitching vias:', len(vias))
# 3. outer ground pours (polygon close to the board circle)
def circle_pts(r, n=72):
    return ' '.join(f'(xy {fr.BCX + r * math.cos(2 * math.pi * i / n):.3f} {fr.BCY + r * math.sin(2 * math.pi * i / n):.3f})' for i in range(n))
new = []
for L in ('F.Cu', 'B.Cu'):
    new.append(f'(zone (net "/GND") (layer {q(L)}) (uuid {q(str(uuid.uuid4()))}) (name "GND pour {L}") (hatch edge 0.5) (priority 0) '
               f'(connect_pads (clearance 0.25)) (min_thickness 0.2) (filled_areas_thickness no) '
               f'(fill (thermal_gap 0.3) (thermal_bridge_width 0.35) (island_removal_mode 0)) (polygon (pts {circle_pts(fr.BR + 1)})))')
for x, y in vias:
    new.append(f'(via (at {x:.3f} {y:.3f}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "/GND") (uuid {q(str(uuid.uuid4()))}))')
for z in sx.find(t, 'zone'):
    if sx.find(z, 'name') and sx.uq(sx.find(z, 'name')[0][1]).startswith('GND pour'): t.remove(z)
for n in new: t.append(sx.parse(n)[0])
open(sys.argv[0] if False else fr.BOARD, 'w', encoding='utf-8', newline='\n').write(sx.dump(t) + '\n')
print('added', len(new), 'items')
