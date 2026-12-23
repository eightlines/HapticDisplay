"""HapticKnob case, rotor hub, motor spacers and test dial.

Run:  python3 gen_case.py [out_dir] [--voxel 0.2]
Needs numpy, plus scikit-image for meshing (fitcheck.py and render.py need numpy only). Solids are built as signed distance fields and meshed
with marching cubes, then written as 3MF (millimetres) for Bambu Studio.

Coordinates: origin = PCB centre on the PCB top surface, +Z up, +Y north (antenna),
-Y south (USB-C), -X west (power terminal). Matches the KiCad board seen from the top.

Stack (Z, mm):
  -13.6 .. -11.2  bottom plate (flat underside for VHB tape)
  -11.2 .. -1.6   cavity under the PCB (power terminal J1 hangs 8.5 below the board)
   -1.6 .. 0      PCB
    6.8           motor stator face (on 6.8 mm spacers)
   10.8           stator / rotor split; underside of the shell's top plate
   12.8           top of the printed base
   13.4           underside of the dial (0.6 mm running gap)
   21.8           rotor top face (4 x M2.5, 3 mm deep, on a 16 mm circle)
   26.8           top of the hub, glued into the dial
   31.8           top of the dial
"""
import sys, os, math, zipfile, argparse
import numpy as np

# ---------------- parameters ----------------
R_OUT = 35.0          # base and dial radius (70 mm)
R_PCB = 32.5
WALL_IN = 32.8        # inner radius of the base wall (0.3 mm around the PCB)
Z_PCB_BOT = -1.6
CAV = 9.6             # clear height under the PCB
T_PLATE_BOT = 2.4
Z_BOT = Z_PCB_BOT - CAV - T_PLATE_BOT          # -13.6
Z_STATOR_FACE = 6.8
Z_SPLIT = Z_STATOR_FACE + 4.0                  # 10.8
T_TOP = 2.0
Z_TOP = Z_SPLIT + T_TOP                        # 12.8
R_MOTOR = 34.5 / 2
R_TOP_HOLE = R_MOTOR + 0.75                    # 18.0
GAP = 0.6
Z_DIAL_BOT = Z_TOP + GAP                       # 13.4
Z_ROTOR_TOP = Z_SPLIT + 11.0                   # 21.8
HUB_T = 5.0
HUB_R = 15.0
Z_HUB_TOP = Z_ROTOR_TOP + HUB_T                # 26.8
DIAL_TOP_T = 5.0
Z_DIAL_TOP = Z_HUB_TOP + DIAL_TOP_T            # 31.8
DIAL_BORE_R = 36.5 / 2                         # clears the rotor
DIAL_BORE_TOP = Z_ROTOR_TOP + 0.5
HUB_BORE_R = HUB_R + 0.2                       # glue clearance

CASE_HOLES = [(-26.31, 9.58), (26.31, 9.58), (18.00, -21.45)]   # PCB M3 holes (H3, H4, H5)
BOSS_R = 3.25
PILOT_R = 2.8 / 2     # M3 screw cuts its own thread in PLA/PETG; 4.0 mm if using heat-set inserts
CLEAR_R = 3.4 / 2
CBORE_R = 6.4 / 2
CBORE_D = 3.4

USB = dict(x=0.0, w=14.0, z0=1.63 - 4.0, z1=1.63 + 4.0)      # USB-C plug overmold opening, south
SWITCHES = [(-10.40, -28.57), (10.40, -28.57)]               # SW1 RESET, SW2 BOOT (actuators face the rim)
SW_HOLE_R = 1.2
SW_Z = 0.7
J1_SLOT = dict(y0=-3.5, y1=3.5, z0=Z_PCB_BOT - 6.5, z1=Z_PCB_BOT)   # power wires leave west

R_RELIEF = 33.8        # wall left 1.2 mm thick for the first 4 mm above the PCB
R_J2_POCKET = 34.0     # wall left 1.0 mm thick beside the motor plug

ROTOR_BC_R = 8.0      # rotor screw circle radius (16 mm circle)
M25_CLEAR_R = 2.8 / 2
M25_HEAD_R = 5.0 / 2
M25_HEAD_D = 2.8      # leaves 2.2 mm under the head; M2.5 x 5 screws reach 2.8 mm into the rotor (max 3)
HUB_CENTRE_R = 10.0 / 2

SPACER_H = Z_STATOR_FACE
SPACER_R = 5.5 / 2
SPACER_HOLE_R = 2.8 / 2

# ---------------- SDF helpers ----------------
def cyl_z(X, Y, Z, r, z0, z1, cx=0.0, cy=0.0):
    d_r = np.hypot(X - cx, Y - cy) - r
    d_z = np.maximum(z0 - Z, Z - z1)
    return np.minimum(np.maximum(d_r, d_z), 0) + np.hypot(np.maximum(d_r, 0), np.maximum(d_z, 0))

def box(X, Y, Z, x0, x1, y0, y1, z0, z1):
    q = [np.maximum(a0 - A, A - a1) for A, a0, a1 in ((X, x0, x1), (Y, y0, y1), (Z, z0, z1))]
    out = np.sqrt(sum(np.maximum(v, 0) ** 2 for v in q))
    return out + np.minimum(np.maximum(np.maximum(q[0], q[1]), q[2]), 0)

def cyl_axis(X, Y, Z, p, d, r, half):
    """Cylinder radius r centred at p along unit direction d, half-length half."""
    vx, vy, vz = X - p[0], Y - p[1], Z - p[2]
    t = vx * d[0] + vy * d[1] + vz * d[2]
    rad = np.sqrt(np.maximum(vx * vx + vy * vy + vz * vz - t * t, 0)) - r
    ax = np.abs(t) - half
    return np.minimum(np.maximum(rad, ax), 0) + np.hypot(np.maximum(rad, 0), np.maximum(ax, 0))

U = np.minimum
def D(a, b): return np.maximum(a, -b)

# ---------------- parts ----------------
def shell(X, Y, Z):
    s = cyl_z(X, Y, Z, R_OUT, Z_BOT, Z_TOP)
    s = D(s, cyl_z(X, Y, Z, WALL_IN, Z_BOT - 1, Z_SPLIT))           # hollow under the top plate
    s = D(s, cyl_z(X, Y, Z, R_TOP_HOLE, Z_SPLIT - 1, Z_TOP + 1))      # motor opening
    for (hx, hy) in CASE_HOLES:                                       # bosses from the top plate down onto the PCB
        b = cyl_z(X, Y, Z, BOSS_R, 0.0, Z_SPLIT + 0.5, hx, hy)
        s = U(s, b)
        s = D(s, cyl_z(X, Y, Z, PILOT_R, -1, Z_SPLIT - 0.2, hx, hy))
    s = D(s, box(X, Y, Z, USB['x'] - USB['w'] / 2, USB['x'] + USB['w'] / 2, -R_OUT - 2, -WALL_IN + 0.5, USB['z0'], USB['z1']))
    for (sx, sy) in SWITCHES:
        a = math.atan2(sy, sx)
        p = ((WALL_IN + R_OUT) / 2 * math.cos(a), (WALL_IN + R_OUT) / 2 * math.sin(a), SW_Z)
        s = D(s, cyl_axis(X, Y, Z, p, (math.cos(a), math.sin(a), 0), SW_HOLE_R, 3.0))
        p2 = (R_OUT * math.cos(a), R_OUT * math.sin(a), SW_Z)       # countersink to guide a pin
        s = D(s, cyl_axis(X, Y, Z, p2, (math.cos(a), math.sin(a), 0), SW_HOLE_R + 0.8, 0.6))
    # relief in the wall just above the PCB: the ESP32 antenna end, the side switches and J2 reach the board edge
    s = D(s, D(cyl_z(X, Y, Z, R_RELIEF, -0.5, 4.0), cyl_z(X, Y, Z, WALL_IN - 0.5, -1, 5)))
    # pocket beside the motor plug J2 (east) so the plug and its wires can turn up towards the motor
    s = D(s, np.maximum(box(X, Y, Z, 28.0, R_OUT, -13.5, -1.0, -0.5, Z_SPLIT - 0.01), cyl_z(X, Y, Z, R_J2_POCKET, -20, 20)))
    s = D(s, box(X, Y, Z, -R_OUT - 2, -WALL_IN + 0.5, J1_SLOT['y0'], J1_SLOT['y1'], J1_SLOT['z0'], J1_SLOT['z1']))
    return s

def bottom_plate(X, Y, Z):
    s = cyl_z(X, Y, Z, WALL_IN - 0.25, Z_BOT, Z_BOT + T_PLATE_BOT)
    for (hx, hy) in CASE_HOLES:
        s = U(s, cyl_z(X, Y, Z, BOSS_R, Z_BOT, Z_PCB_BOT, hx, hy))
        s = D(s, cyl_z(X, Y, Z, CLEAR_R, Z_BOT - 1, Z_PCB_BOT + 1, hx, hy))
        s = D(s, cyl_z(X, Y, Z, CBORE_R, Z_BOT - 1, Z_BOT + CBORE_D, hx, hy))
    # keep clear of the power terminal J1 under the board
    s = D(s, box(X, Y, Z, -31.5, -23.0, -4.0, 4.0, Z_BOT + T_PLATE_BOT, Z_PCB_BOT + 1))
    return s

def hub(X, Y, Z):
    s = cyl_z(X, Y, Z, HUB_R, Z_ROTOR_TOP, Z_HUB_TOP)
    th = np.arctan2(Y, X); step = 2 * math.pi / 12                      # 12 shallow glue grooves, 0.5 deep
    ang = np.abs(np.mod(th + step / 2, step) - step / 2) * HUB_R
    s = D(s, np.maximum(np.hypot(X, Y) - (HUB_R - 0.5), ang - 0.6))
    s = D(s, cyl_z(X, Y, Z, HUB_CENTRE_R, Z_ROTOR_TOP - 1, Z_HUB_TOP + 1))
    for k in range(4):
        a = math.radians(90 * k)
        cx, cy = ROTOR_BC_R * math.cos(a), ROTOR_BC_R * math.sin(a)
        s = D(s, cyl_z(X, Y, Z, M25_CLEAR_R, Z_ROTOR_TOP - 1, Z_HUB_TOP + 1, cx, cy))
        s = D(s, cyl_z(X, Y, Z, M25_HEAD_R, Z_HUB_TOP - M25_HEAD_D, Z_HUB_TOP + 1, cx, cy))
    return s

def dial(X, Y, Z):
    s = cyl_z(X, Y, Z, R_OUT, Z_DIAL_BOT, Z_DIAL_TOP)
    s = D(s, cyl_z(X, Y, Z, DIAL_BORE_R, Z_DIAL_BOT - 1, DIAL_BORE_TOP))
    s = D(s, cyl_z(X, Y, Z, HUB_BORE_R, Z_DIAL_BOT - 1, Z_HUB_TOP))
    # 1 mm top edge chamfer
    s = np.maximum(s, ((np.hypot(X, Y) - R_OUT) + (Z - Z_DIAL_TOP) + 1.0) / math.sqrt(2))
    return s

def spacers(X, Y, Z):
    s = None
    for cx in (-4.5, 4.5):
        c = D(cyl_z(X, Y, Z, SPACER_R, 0, SPACER_H, cx, 0), cyl_z(X, Y, Z, SPACER_HOLE_R, -1, SPACER_H + 1, cx, 0))
        s = c if s is None else U(s, c)
    return s

PARTS = {
    # name: (sdf, bbox, print note)
    'base_shell': (shell, (-R_OUT, R_OUT, -R_OUT, R_OUT, Z_BOT, Z_TOP), 'print upside down, top face on the plate'),
    'base_bottom_plate': (bottom_plate, (-R_OUT, R_OUT, -R_OUT, R_OUT, Z_BOT, Z_PCB_BOT), 'print flat side down'),
    'rotor_hub': (hub, (-HUB_R, HUB_R, -HUB_R, HUB_R, Z_ROTOR_TOP, Z_HUB_TOP), 'print screw-head side up'),
    'motor_spacers_x2': (spacers, (-8, 8, -3, 3, 0, SPACER_H), 'print as is'),
    'dial_test_pla': (dial, (-R_OUT, R_OUT, -R_OUT, R_OUT, Z_DIAL_BOT, Z_DIAL_TOP), 'print upside down, top face on the plate'),
}

# ---------------- meshing ----------------
def mesh(fn, bb, h):
    from skimage import measure
    pad = 2 * h
    xs = np.arange(bb[0] - pad, bb[1] + pad + h, h, dtype=np.float32)
    ys = np.arange(bb[2] - pad, bb[3] + pad + h, h, dtype=np.float32)
    zs = np.arange(bb[4] - pad, bb[5] + pad + h, h, dtype=np.float32)
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing='ij')
    f = fn(X, Y, Z).astype(np.float32)
    f[0, :, :] = f[-1, :, :] = f[:, 0, :] = f[:, -1, :] = f[:, :, 0] = f[:, :, -1] = h  # close the volume
    v, t, _, _ = measure.marching_cubes(f, 0.0, spacing=(h, h, h))
    v += np.array([xs[0], ys[0], zs[0]])
    return v, t, f, (xs, ys, zs)

def write_3mf(path, parts):
    """parts: list of (name, verts, tris). One object per part, placed side by side is left to the slicer."""
    objs, items = [], []
    for i, (name, v, t) in enumerate(parts, 1):
        vs = ''.join(f'<vertex x="{a:.4f}" y="{b:.4f}" z="{c:.4f}"/>' for a, b, c in v)
        ts = ''.join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in t)
        objs.append(f'<object id="{i}" name="{name}" type="model"><mesh><vertices>{vs}</vertices><triangles>{ts}</triangles></mesh></object>')
        items.append(f'<item objectid="{i}"/>')
    model = ('<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources>' + ''.join(objs) +
             '</resources><build>' + ''.join(items) + '</build></model>')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr('3D/3dmodel.model', model)

def orient(name, v):
    """Lay each part in its print orientation with the bed at Z = 0."""
    v = v.copy()
    if name in ('base_shell', 'dial_test_pla'):
        v[:, 2] = -v[:, 2]; v[:, 1] = -v[:, 1]          # flip upside down (rotate 180 about X)
    elif name == 'rotor_hub':
        pass
    v[:, 2] -= v[:, 2].min()
    return v

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('out', nargs='?', default='print'); ap.add_argument('--voxel', type=float, default=0.2)
    ap.add_argument('--only', default='')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    for name, (fn, bb, note) in PARTS.items():
        if a.only and name not in a.only.split(','): continue
        h = a.voxel if name not in ('rotor_hub', 'motor_spacers_x2') else min(a.voxel, 0.12)
        v, t, _, _ = mesh(fn, bb, h)
        write_3mf(os.path.join(a.out, f'{name}.3mf'), [(name, orient(name, v), t)])
        print(f'{name:20s} {len(t):8d} triangles  ({note})')
