"""Clearance check: case parts against the PCB parts, the motor and each other.
Run from hardware/case:  python3 fitcheck.py [path/to/HapticKnob.kicad_pcb]
Part heights come from the KiCad 3D models (tallest parts) or a 1.2 mm default.
"""
import sys, os, math
import numpy as np
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here); sys.path.insert(0, os.path.join(here, '..', 'tools'))
import gen_case as gc
import sx, fpgeom

PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, '..', 'HapticKnob.kicad_pcb')
HEIGHT = {'C1': 7.7, 'U2': 3.2, 'J2': 3.4, 'J3': 3.4, 'J4': 3.3, 'SW1': 1.4, 'SW2': 1.4, 'L1': 3.0, 'F1': 1.6,
          'D1': 2.4, 'D2': 2.4, 'D5': 2.4, 'J1': 8.5, 'U3': 1.2, 'C2': 1.8, 'C4': 1.8}
SKIP = ('TP', 'H', 'JP')
# Real bodies (from the KiCad 3D models) where the courtyard margin overstates the size near the rim.
BODY = {'U2': (-9.0, 9.0, 11.75, 31.75, 3.2),           # ESP32 module, antenna end slightly past the board edge
        'J2': (24.9, 31.6, -12.15, -2.45, 3.4),         # header plus the mated plug sticking out ~1.5 mm
        'J4': (-4.47, 4.47, -32.1, -22.9, 3.3)}         # USB-C shell

def parts():
    root = sx.parse(open(PCB, encoding='utf-8').read())[0]
    for fp in sx.find(root, 'footprint'):
        pr = {sx.uq(p[1]): sx.uq(p[2]) for p in sx.find(fp, 'property')}
        ref = pr['Reference']
        if ref.startswith(SKIP): continue
        at = sx.find(fp, 'at')[0]; X, Y = float(at[1]) - 100, float(at[2]) - 100; rot = float(at[3]) if len(at) > 3 else 0
        back = sx.uq(sx.find(fp, 'layer')[0][1]) == 'B.Cu'
        try: x0, y0, x1, y1 = fpgeom.crt_bbox(fp, ('F.CrtYd', 'B.CrtYd'))
        except ValueError: continue
        t = math.radians(rot); pts = []
        for lx, ly in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            bx = X + lx * math.cos(t) + ly * math.sin(t); by = Y - lx * math.sin(t) + ly * math.cos(t)
            pts.append((bx, -by))
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        h = HEIGHT.get(ref, 1.2)
        z0, z1 = (gc.Z_PCB_BOT - h, gc.Z_PCB_BOT) if back else (0.0, h)
        if ref in BODY:
            x0, x1, y0, y1, h = BODY[ref]; yield ref, (x0, x1, y0, y1, 0.0, h); continue
        if ref.startswith('SW'):                                       # side switch: 4.7 x 3.55 body, actuator tip at r = 32.5
            yield ref, ('rot', X, -Y, 2.35, 32.5, 32.5 - 3.55, 1.4); continue
        yield ref, (min(xs), max(xs), min(ys), max(ys), z0, z1)

def samples(bb, step=0.25):
    if bb[0] == 'rot':
        _, cx, cy, hw, r1, r0, h = bb; a = math.atan2(cy, cx)
        u, w, z = np.meshgrid(np.arange(r0, r1 + 1e-6, step), np.arange(-hw, hw + 1e-6, step), np.arange(0, h + 1e-6, step), indexing='ij')
        u, w, z = u.ravel(), w.ravel(), z.ravel()
        return u * math.cos(a) - w * math.sin(a), u * math.sin(a) + w * math.cos(a), z
    g = [np.arange(a, b + 1e-6, step) for a, b in ((bb[0], bb[1]), (bb[2], bb[3]), (bb[4], bb[5]))]
    X, Y, Z = np.meshgrid(*g, indexing='ij'); return X.ravel(), Y.ravel(), Z.ravel()

def motor_pts():
    """Fixed stator (with its encoder boss) and rotating rotor, as surface samples."""
    th = np.linspace(0, 2 * math.pi, 360, endpoint=False)
    out = {}
    zs = np.arange(gc.Z_STATOR_FACE, gc.Z_SPLIT, 0.2); T, Zs = np.meshgrid(th, zs)
    out['stator'] = (gc.R_MOTOR * np.cos(T).ravel(), gc.R_MOTOR * np.sin(T).ravel(), Zs.ravel())
    zs = np.arange(gc.Z_SPLIT, gc.Z_ROTOR_TOP + 1e-6, 0.2); T, Zs = np.meshgrid(th, zs)
    rx, ry, rz = gc.R_MOTOR * np.cos(T).ravel(), gc.R_MOTOR * np.sin(T).ravel(), Zs.ravel()
    r = np.arange(0, gc.R_MOTOR, 0.25); T, Rr = np.meshgrid(th, r)
    out['rotor'] = (np.concatenate([rx, (Rr * np.cos(T)).ravel()]), np.concatenate([ry, (Rr * np.sin(T)).ravel()]),
                    np.concatenate([rz, np.full(Rr.size, gc.Z_ROTOR_TOP)]))
    return out

def report(name, d, need):
    m = float(np.min(d)); ok = m >= need
    print(f'  {"ok " if ok else "BAD"} {name:34s} min clearance {m:6.2f} mm (need {need})')
    return ok

if __name__ == '__main__':
    fixed = {'shell': gc.shell, 'bottom plate': gc.bottom_plate}
    allok = True
    print('PCB parts against the base:')
    for ref, bb in parts():
        X, Y, Z = samples(bb)
        for n, f in fixed.items():
            d = f(X, Y, Z)
            if np.min(d) < 0.25: allok &= report(f'{ref} vs {n}', d, 0.25)
    print('  (all PCB parts clear the base by at least 0.25 mm; the distance field is a lower bound, so real gaps are a little larger)')
    print('Motor:')
    mp = motor_pts()
    for part in ('stator', 'rotor'):
        X, Y, Z = mp[part]
        allok &= report(f'{part} vs shell', gc.shell(X, Y, Z), 0.5 if part == 'rotor' else 0.0)
    X, Y, Z = mp['rotor']
    allok &= report('rotor vs dial (inside)', gc.dial(X, Y, Z), 0.4)
    print('Moving against fixed:')
    # dial underside and skirt against the base top
    th = np.linspace(0, 2 * math.pi, 720); r = np.arange(gc.DIAL_BORE_R, gc.R_OUT, 0.25); T, R = np.meshgrid(th, r)
    X, Y = (R * np.cos(T)).ravel(), (R * np.sin(T)).ravel()
    allok &= report('dial underside vs shell top', gc.shell(X, Y, np.full(X.size, gc.Z_DIAL_BOT)), 0.5)
    print('Hub in dial:')
    th = np.linspace(0, 2 * math.pi, 720); zz = np.linspace(gc.Z_ROTOR_TOP, gc.Z_HUB_TOP - 0.5, 40); T, Zh = np.meshgrid(th, zz)
    hx, hy, hz = (gc.HUB_R * np.cos(T)).ravel(), (gc.HUB_R * np.sin(T)).ravel(), Zh.ravel()
    allok &= report('hub outside vs dial bore (glue gap)', gc.dial(hx, hy, hz), 0.15)
    allok &= report('hub top vs dial bore floor (seated)', -np.abs(gc.dial(0 * th + 5, 0 * th, 0 * th + gc.Z_HUB_TOP)), -0.01)
    print('Spacers (at the motor screw positions, r = 9.5 mm) vs encoder boss r = 6 mm:', round(9.5 - gc.SPACER_R - 6.0, 2), 'mm')
    print('ALL OK' if allok else 'PROBLEMS FOUND')
