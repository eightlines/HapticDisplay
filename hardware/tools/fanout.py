# Fan out every top-side SMD pad on the plane nets (GND on In1, VM motor supply on In2) to a via, before autorouting.
# Runs inside gen_pcb.py. The stubs and vias are locked so Freerouting keeps them.
import math
VIA_D, VIA_DRILL, STUB_W, CLR = 0.6, 0.3, 0.25, 0.2
PLANE_NETS = ('/GND', '/VM')
def pad_dist(px, py, p):
    """Distance from a point to the edge of a pad's copper (0 inside)."""
    dx, dy = px - p['x'], py - p['y']
    c, s = math.cos(math.radians(p['ang'])), math.sin(math.radians(p['ang']))
    lx, ly = dx * c - dy * s, dx * s + dy * c
    return math.hypot(max(abs(lx) - p['w'] / 2, 0), max(abs(ly) - p['h'] / 2, 0))
def seg_pts(x0, y0, x1, y1, step=0.05):
    n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step))
    return [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1)]
VIAS = []
# pre-routed, locked tracks: (x0, y0, x1, y1, width, net). The motor phases run straight from U3 to J2.
def _pp(ref, num): return next((q_['x'], q_['y']) for q_ in PADS if q_['ref'] == ref and q_['num'] == num)
(ux, uy), (vx_, vy_), (wx, wy) = _pp('U3', '5'), _pp('U3', '8'), _pp('U3', '9')
(jux, juy), (jvx, jvy), (jwx, jwy) = _pp('J2', '1'), _pp('J2', '2'), _pp('J2', '3')
TRACKS = [(ux, uy, jux, juy, 0.4, '/MOT_U'),
          (vx_, vy_, vx_ + 1.1, vy_, 0.4, '/MOT_V'), (vx_ + 1.1, vy_, vx_ + 1.7, jvy, 0.4, '/MOT_V'), (vx_ + 1.7, jvy, jvx, jvy, 0.4, '/MOT_V'),
          (wx, wy, jwx, jwy, 0.4, '/MOT_W')]
# charge-pump capacitors sit right beside U3 pins 1 to 4; connect them straight across
def _link(ref, num, cref, cnum, net, w):
    (x0, y0), (x1, y1) = _pp(ref, num), _pp(cref, cnum)
    return [(x0, y0, x0 + 0.45, y0, w, net), (x0 + 0.45, y0, x1, y1, w, net)]
TRACKS += _link('U3', '4', 'C16', '2', '/VM', 0.3) + _link('U3', '3', 'C16', '1', '/DRV_VCP', 0.25)
(q2x, q2y), (c52x, c52y) = _pp('U3', '2'), _pp('C15', '2')
(q1x, q1y), (c51x, c51y) = _pp('U3', '1'), _pp('C15', '1')
TRACKS += [(q2x, q2y, q2x + 0.5, q2y, 0.25, '/DRV_CP2'), (q2x + 0.5, q2y, c52x, c52y, 0.25, '/DRV_CP2'),
           (q1x, q1y, q1x + 0.25, q1y, 0.25, '/DRV_CP1'), (q1x + 0.25, q1y, q1x + 0.25, c51y, 0.25, '/DRV_CP1'), (q1x + 0.25, c51y, c51x, c51y, 0.25, '/DRV_CP1')]
def seg_dist(px, py, t):
    x0, y0, x1, y1 = t[:4]; dx, dy = x1 - x0, y1 - y0
    u = max(0, min(1, ((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(px - x0 - u * dx, py - y0 - u * dy)
def via_ok(vx, vy, net, own):
    if math.hypot(vx, vy) > R_BOARD - 0.8: return False
    if ANT[0] - 0.5 < vx < ANT[2] + 0.5 and ANT[1] - 0.5 < vy < ANT[3] + 0.5: return False
    for p in PADS:
        need = VIA_D / 2 + (0.35 if (p['npth'] or p['drill']) else CLR)
        if p is own: continue
        if p['net'] == net and not p['npth'] and not p['drill']:
            if pad_dist(vx, vy, p) < VIA_D / 2: return False   # do not put vias in same-net pads either
            continue
        if pad_dist(vx, vy, p) < need: return False
    if any(seg_dist(vx, vy, t) < VIA_D / 2 + t[4] / 2 + CLR for t in TRACKS if t[5] != net): return False
    return all(math.hypot(vx - a, vy - b) >= VIA_D + CLR for a, b, _ in VIAS)
def stub_ok(pts, net, own):
    sw = (0.4 if min(own['w'], own['h']) > 0.6 else 0.3) if net == '/VM' else STUB_W
    for (x, y) in pts:
        for p in PADS:
            if p is own or (p['net'] == net and not p['npth']): continue
            if not p['top'] and not p['drill']: continue
            if pad_dist(x, y, p) < sw / 2 + (0.3 if p['npth'] else CLR): return False
        for a, b, n in VIAS:
            if n != net and math.hypot(x - a, y - b) < VIA_D / 2 + sw / 2 + CLR: return False
        if any(seg_dist(x, y, t) < sw / 2 + t[4] / 2 + CLR for t in TRACKS if t[5] != net): return False
    return True
FANOUT, missed, done = [], [], 0
def emit(p, vx, vy, via=True):
    FANOUT.append(f'(segment (start {CX + p["x"]:.4f} {CY + p["y"]:.4f}) (end {CX + vx:.4f} {CY + vy:.4f}) (width {STUB_W if p["net"] != "/VM" else (0.4 if min(p["w"], p["h"]) > 0.6 else 0.3)}) (locked yes) (layer "F.Cu") (net {q(p["net"])}) (uuid {q(uid())}))')
    if via: FANOUT.append(f'(via (at {CX + vx:.4f} {CY + vy:.4f}) (size {VIA_D}) (drill {VIA_DRILL}) (layers "F.Cu" "B.Cu") (locked yes) (net {q(p["net"])}) (uuid {q(uid())}))')
for p in sorted(PADS, key=lambda p: p['net'] != '/VM'):   # VM first: its stubs are wider
    if p['net'] not in PLANE_NETS or not p['smd'] or not p['top']: continue
    if p['ref'] in ('U3',) and p['num'] == '29': continue      # thermal pad already has vias
    if p['ref'] == 'U2' and p['num'] == '19': continue
    want = 3 if (p['net'] == '/VM' and p['w'] * p['h'] > 2.0) else 1   # big VM pads carry motor current
    got = 0
    best = None
    reach = max(p['w'], p['h']) / 2
    for d in [reach + 0.45 + 0.15 * k for k in range(24)]:
        for k in range(32):
            th = 2 * math.pi * k / 32
            vx, vy = p['x'] + d * math.cos(th), p['y'] + d * math.sin(th)
            if not via_ok(vx, vy, p['net'], p): continue
            # start the stub at the pad edge facing the via
            if not stub_ok(seg_pts(p['x'], p['y'], vx, vy), p['net'], p): continue
            best = (vx, vy)
            VIAS.append((vx, vy, p['net'])); done += 1; got += 1
            emit(p, vx, vy)
            if got >= want: break
        if got >= want: break
    if not got:   # fall back to a stub onto a nearby via of the same net
        for vx, vy, n in sorted(VIAS, key=lambda v: math.hypot(v[0] - p['x'], v[1] - p['y'])):
            if n == p['net'] and math.hypot(vx - p['x'], vy - p['y']) < 4 and stub_ok(seg_pts(p['x'], p['y'], vx, vy), p['net'], p):
                emit(p, vx, vy, via=False); got = 1; break
    if not got: missed.append(f"{p['ref']}.{p['num']}")
# U3 pin 11 (VM) has no room for a via: run it straight out, then to C14 pin 1, which has one
def padxy(ref, num): return next((q_['x'], q_['y'], q_) for q_ in PADS if q_['ref'] == ref and q_['num'] == num)
if 'U3.11' in missed:
    x0, y0, own = padxy('U3', '11'); x2, y2, _ = padxy('C14', '1'); x1 = x0 - 1.05
    if stub_ok(seg_pts(x0, y0, x1, y0), '/VM', own) and stub_ok(seg_pts(x1, y0, x2, y2), '/VM', own):
        for (a1, b1, a2, b2) in ((x0, y0, x1, y0), (x1, y0, x2, y2)):
            FANOUT.append(f'(segment (start {CX + a1:.4f} {CY + b1:.4f}) (end {CX + a2:.4f} {CY + b2:.4f}) (width 0.3) (locked yes) (layer "F.Cu") (net "/VM") (uuid {q(uid())}))')
        missed.remove('U3.11')
for t in TRACKS:
    FANOUT.append(f'(segment (start {CX + t[0]:.4f} {CY + t[1]:.4f}) (end {CX + t[2]:.4f} {CY + t[3]:.4f}) (width {t[4]}) (locked yes) (layer "F.Cu") (net {q(t[5])}) (uuid {q(uid())}))')
# remaining U3 ground pins: a stub inward onto the exposed pad, under the chip
ux0 = next(q_['x'] for q_ in PADS if q_['ref'] == 'U3' and q_['num'] == '29' and abs(q_['y'] - P['U3'][1]) < 5)
for m in [m for m in missed if m.startswith('U3.')]:
    x0, y0, own = padxy('U3', m[3:])
    if own['net'] != '/GND': continue
    x1 = P['U3'][0] + (1.2 if x0 > P['U3'][0] else -1.2)
    FANOUT.append(f'(segment (start {CX + x0:.4f} {CY + y0:.4f}) (end {CX + x1:.4f} {CY + y0:.4f}) (width 0.25) (locked yes) (layer "F.Cu") (net "/GND") (uuid {q(uid())}))')
    missed.remove(m)
# check the locked tracks against every pad of another net
for t in TRACKS:
    for (x, y) in seg_pts(*t[:4]):
        for p in PADS:
            if p['net'] == t[5] or not (p['top'] or p['drill']): continue
            if pad_dist(x, y, p) < t[4] / 2 + CLR - 0.005: print('TRACK CLASH', t[5], 'with', p['ref'], p['num'], p['net'], round(pad_dist(x, y, p), 3)); break
        else: continue
        break
missed = [m for m in missed if m != 'U3.4']   # U3.4 reaches the VM plane through C16 and its via
print(f'fanout: {done} vias, not placed: {missed or "none"}')
# keep tracks clear of the motor slots (NPTH counts as board edge)
SLOT_KEEPOUTS = []
for h in ('H1', 'H2'):
    x, y, _ = P[h]; w, hh = 4.7 / 2 + 0.6, 3.1 / 2 + 0.6
    pts = ' '.join(f'(xy {CX + x + a:.3f} {CY + y + b:.3f})' for a, b in ((-w, -hh), (w, -hh), (w, hh), (-w, hh)))
    SLOT_KEEPOUTS.append(f'(zone (layers "F.Cu" "In1.Cu" "In2.Cu" "B.Cu") (uuid {q(uid())}) (name "slot keepout {h}") (hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.2) '
                         f'(keepout (tracks not_allowed) (vias not_allowed) (pads allowed) (copperpour allowed) (footprints allowed)) (fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) (polygon (pts {pts})))')
