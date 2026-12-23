"""Preview renders of the knob assembly by sphere-tracing the same distance fields.
Run from hardware/case:  python3 render.py [out_dir]   ->  assembly.png, section.png, exploded.png
"""
import sys, os, math
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_case as gc

def pcb(X, Y, Z): return gc.cyl_z(X, Y, Z, gc.R_PCB, gc.Z_PCB_BOT, 0.0)
def motor(X, Y, Z):
    m = gc.cyl_z(X, Y, Z, gc.R_MOTOR, gc.Z_STATOR_FACE, gc.Z_ROTOR_TOP)
    m = gc.U(m, gc.cyl_z(X, Y, Z, 6.0, gc.Z_STATOR_FACE - 4.5, gc.Z_STATOR_FACE))
    return gc.D(m, gc.cyl_z(X, Y, Z, 3.0, 0, 30))
def parts(X, Y, Z):
    b = [gc.box(X, Y, Z, -9, 9, 11.75, 31.75, 0, 3.2), gc.cyl_z(X, Y, Z, 3.15, 0, 7.7, 17.5, 17.5),
         gc.box(X, Y, Z, 24.9, 30.1, -12.15, -2.45, 0, 3.4), gc.box(X, Y, Z, -21.0, -10.0, -19.6, -13.4, 0, 3.4),
         gc.box(X, Y, Z, -4.47, 4.47, -32.1, -22.9, 0, 3.3), gc.box(X, Y, Z, 14.85, 22.15, -12.15, -1.85, 0, 1.2),
         gc.box(X, Y, Z, -30.6, -24.0, -3.27, 3.27, gc.Z_PCB_BOT - 8.5, gc.Z_PCB_BOT),
         gc.box(X, Y, Z, -18.5, -13.9, 9.35, 13.85, 0, 3.0)]
    out = b[0]
    for x in b[1:]: out = np.minimum(out, x)
    return out
def spacers_in_place(X, Y, Z):
    s = None
    for cx in (-9.5, 9.5):
        c = gc.D(gc.cyl_z(X, Y, Z, gc.SPACER_R, 0, gc.SPACER_H, cx, 0), gc.cyl_z(X, Y, Z, gc.SPACER_HOLE_R, -1, 9, cx, 0))
        s = c if s is None else np.minimum(s, c)
    return s

COL = {'shell': (0.82, 0.83, 0.85), 'bottom': (0.55, 0.57, 0.6), 'pcb': (0.13, 0.42, 0.22), 'motor': (0.15, 0.15, 0.17),
       'parts': (0.75, 0.72, 0.6), 'hub': (0.95, 0.55, 0.15), 'dial': (0.72, 0.5, 0.3), 'spacers': (0.95, 0.55, 0.15)}

def scene(explode=0.0, cut=False):
    objs = {'shell': (gc.shell, 0), 'bottom': (gc.bottom_plate, -1), 'pcb': (pcb, -0.5), 'parts': (parts, -0.5),
            'spacers': (spacers_in_place, -0.5), 'motor': (motor, -0.5), 'hub': (gc.hub, 0.9), 'dial': (gc.dial, 2.2)}
    def f(X, Y, Z):
        ds = []
        for name, (fn, k) in objs.items():
            d = fn(X, Y, Z - k * explode)
            if cut: d = np.maximum(d, -Y)         # remove the south half, nearest the camera
            ds.append(d)
        return np.stack(ds)
    return list(objs), f

def render(path, explode=0.0, cut=False, W=900, elev=28, azim=-60, span=105):
    names, f = scene(explode, cut)
    e, a = math.radians(elev), math.radians(azim)
    fwd = -np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])   # from camera towards the target
    right = np.cross(fwd, [0, 0, 1]); right /= np.linalg.norm(right); up = np.cross(right, fwd)
    zc = 10 + explode * 0.4
    centre = np.array([0, 0, zc]) - fwd * 120
    u, v = np.meshgrid(np.linspace(-span / 2, span / 2, W), np.linspace(span / 2, -span / 2, W))
    O = centre + u[..., None] * right + v[..., None] * up
    O = O.reshape(-1, 3); t = np.zeros(len(O)); hit = np.full(len(O), -1); alive = np.ones(len(O), bool)
    for _ in range(220):
        idx = np.where(alive)[0]
        if not len(idx): break
        P = O[idx] + t[idx, None] * fwd
        d = f(P[:, 0], P[:, 1], P[:, 2]); dm = d.min(0)
        done = dm < 0.02
        hit[idx[done]] = d[:, done].argmin(0); alive[idx[done]] = False
        t[idx] += np.maximum(dm, 0.02) * 0.9
        alive[idx[t[idx] > 260]] = False
    img = np.ones((len(O), 3)) * 0.97
    hi = np.where(hit >= 0)[0]
    P = O[hi] + t[hi, None] * fwd; eps = 0.05
    n = np.zeros_like(P)
    for k in range(3):
        dp = np.zeros(3); dp[k] = eps
        a1 = f(*(P + dp).T); a0 = f(*(P - dp).T)
        n[:, k] = a1[hit[hi], np.arange(len(hi))] - a0[hit[hi], np.arange(len(hi))]
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    L = np.array([-0.4, 0.5, 0.8]); L /= np.linalg.norm(L)
    sh = 0.35 + 0.65 * np.clip(n @ L, 0, 1) + 0.15 * np.clip(n @ -fwd, 0, 1)
    cols = np.array([COL[nm] for nm in names])
    img[hi] = np.clip(cols[hit[hi]] * sh[:, None], 0, 1)
    Image.fromarray((img.reshape(W, W, 3) * 255).astype(np.uint8)).save(path)

if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else 'preview'; os.makedirs(out, exist_ok=True)
    render(os.path.join(out, 'assembly.png'))
    render(os.path.join(out, 'section.png'), cut=True, elev=12, azim=-75, span=90)
    render(os.path.join(out, 'exploded.png'), explode=14, span=150)
    print('rendered')
